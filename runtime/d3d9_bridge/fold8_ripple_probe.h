#pragma once

// Include after fold8_sky.h. One real strip and two read-only copies of its
// FP16 colour target. No extra draw, render-state changes or colour restore.
#if defined(GTA4_PASS953) && (defined(__ANDROID__) || (defined(GTA4_MAC_VISUAL) && defined(GTA4_MAC_FF512)))
#include <cmath>
#include "../host/fold8_trial.h"

namespace fold_trace::ripple {
#ifdef __ANDROID__
using Surface = sky::Surface;
constexpr int width = 2040, height = 1540;
#else
using Surface = fold_batch::Ref<IDirect3DSurface9>;
constexpr int width = 960, height = 540;
#endif
constexpr size_t mask_bytes = size_t(width) * height / 8;
constexpr size_t rgb_bytes = size_t(width) * height * 3;

// Same fixed HDR curve on both sides. Linear clipping erased the entire wake.
// The mask and maxima always use the unquantized FP16 values.
inline void preview(const uint8_t *src, uint8_t *dst) {
    for (int x = 0; x < width; ++x, src += 8) {
        __fp16 pixel[4];
        std::memcpy(pixel, src, 8);
        for (int i = 0; i < 3; ++i) {
            const float value = pixel[i];
            *dst++ = !(value > 0) ? 0 : !std::isfinite(value) ? 255 :
                       uint8_t((value / (1 + value)) * 255 + .5f);
        }
    }
}

struct Changes {
    Word rgb = 0, alpha = 0, nonfinite = 0;
    int x0 = -1, y0 = -1, x1 = -1, y1 = -1;
    float max_rgb = 0, max_alpha = 0;
    float low = 0, high = 0;
    std::unique_ptr<uint8_t[]> samples;
    std::unique_ptr<uint8_t[]> mask{new (std::nothrow) uint8_t[mask_bytes]()};
    std::unique_ptr<uint8_t[]> images{new (std::nothrow) uint8_t[rgb_bytes * 2]};

    void row(const uint8_t *a, const uint8_t *b, int y) {
        const bool same = !std::memcmp(a, b, width * 8);
        if (images) {
            auto first = images.get() + size_t(y) * width * 3;
            preview(a, first);
            if (same) std::memcpy(first + rgb_bytes, first, width * 3);
            else preview(b, first + rgb_bytes);
        }
        if (same) return;
        for (int x = 0; x < width; ++x, a += 8, b += 8) {
            if (!std::memcmp(a, b, 8)) continue;
            __fp16 before[4], after[4];
            std::memcpy(before, a, 8);
            std::memcpy(after, b, 8);
            bool changed = false;
            for (int i = 0; i < 4; ++i) {
                if (!std::memcmp(a + 2*i, b + 2*i, 2)) continue;
                const float delta = std::fabs(float(after[i]) - float(before[i]));
                if (!std::isfinite(delta)) { ++nonfinite; continue; }
                if (delta == 0) continue;
                if (i == 3) {
                    ++alpha;
                    max_alpha = std::max(max_alpha, delta);
                } else {
                    if (!rgb && !changed) low = high = before[i];
                    low = std::min(low, std::min(float(before[i]), float(after[i])));
                    high = std::max(high, std::max(float(before[i]), float(after[i])));
                    changed = true;
                    max_rgb = std::max(max_rgb, delta);
                }
            }
            if (!changed) continue;
            if (!rgb) { x0 = x; y0 = y; }
            ++rgb;
            x0 = std::min(x0, x);
            x1 = std::max(x1, x);
            y1 = y;
            const size_t bit = size_t(y) * width + x;
            if (mask) mask[bit >> 3] |= uint8_t(1u << (bit & 7));
        }
    }

    // Two RGB triples of little-endian FP16 per set mask bit, in scan order.
    void collect(const D3DLOCKED_RECT &a, const D3DLOCKED_RECT &b) {
        if (!mask || !rgb) return;
        samples.reset(new (std::nothrow) uint8_t[size_t(rgb) * 12]);
        if (!samples) return;
        auto p = samples.get();
        for (int y = y0; y <= y1; ++y) {
            for (int x = x0; x <= x1; ++x) {
                const size_t bit = size_t(y) * width + x;
                if (!(mask[bit >> 3] & (1u << (bit & 7)))) continue;
                std::memcpy(p, static_cast<const uint8_t *>(a.pBits) + size_t(y) * a.Pitch + x*8, 6);
                std::memcpy(p+6, static_cast<const uint8_t *>(b.pBits) + size_t(y) * b.Pitch + x*8, 6);
                p += 12;
            }
        }
    }

    static bool save(const std::string &path, const uint8_t *bytes, size_t size, bool ppm = false) {
        if (!bytes) return false;
        FILE *file = std::fopen(path.c_str(), "wbx");
        if (!file) return false;
        const bool header = !ppm || std::fprintf(file, "P6\n%d %d\n255\n", width, height) > 0;
        const bool ok = header && std::fwrite(bytes, 1, size, file) == size;
        if (!std::fclose(file) && ok) return true;
        ::unlink(path.c_str());
        return false;
    }

    void report(Word current, Word draw, Word count) const {
        std::string stem;
        {
            std::lock_guard<std::mutex> hold(writer.mutex);
            if (!writer.commands || frame() != current) return;
            stem = writer.stem + "-" + std::to_string(draw);
        }
        // Row-major from the top left, X=0 in the low bit. RGB only.
        // An empty mask is a valid result. Report I/O failures separately.
        const bool bits = save(stem + ".mask", mask.get(), mask_bytes);
        const auto first = stem + "-pre.ppm";
        const bool pre = save(first, images.get(), rgb_bytes, true);
        const bool pair = pre && save(stem + "-A.ppm", images.get() + rgb_bytes, rgb_bytes, true);
        const bool raw = rgb && save(stem + ".f16", samples.get(), size_t(rgb) * 12);
        if (pre && !pair) ::unlink(first.c_str());
        GTA4_TRIAL_LOG(
            "event=ripple_pixels frame=%u draw=%u primitives=%u status=ok rgb=%u alpha=%u "
            "x0=%d y0=%d x1=%d y1=%d max_rgb=%.8g max_alpha=%.8g nonfinite=%u mask=%d pair=%d "
            "curve=hdr1 raw=%d low=%.8g high=%.8g",
            current, draw, count, rgb, alpha, x0, y0, x1, y1, max_rgb, max_alpha,
            nonfinite, bits, pair, raw, low, high);
    }
};

inline bool compare(IDirect3DSurface9 *a, IDirect3DSurface9 *b, Changes &out) {
    D3DLOCKED_RECT la{}, lb{};
    if (FAILED(a->LockRect(&la, nullptr, D3DLOCK_READONLY))) return false;
    if (FAILED(b->LockRect(&lb, nullptr, D3DLOCK_READONLY))) {
        a->UnlockRect();
        return false;
    }
    const bool valid = la.pBits && lb.pBits && la.Pitch >= width * 8 && lb.Pitch >= width * 8;
    if (valid) for (int y = 0; y < height; ++y)
        out.row(static_cast<const uint8_t *>(la.pBits) + size_t(y) * la.Pitch,
                static_cast<const uint8_t *>(lb.pBits) + size_t(y) * lb.Pitch, y);
    if (valid) out.collect(la, lb);
    const HRESULT rb = b->UnlockRect();
    const HRESULT ra = a->UnlockRect();
    return valid && SUCCEEDED(rb) && SUCCEEDED(ra);
}

inline bool observe(IDirect3DDevice9 *dev, Word type, Word start, Word count, Word &result) {
    if (type != D3DPT_TRIANGLESTRIP || start || count < 4 || count > 286 || (count + 2) % 6)
        return false;
    const Word current = frame(), first = writer.first953.load();
    if (!first || current - first >= 3) return false;
#ifndef __ANDROID__
    // The Mac diagnostic applies only to the isolated one-foot FF strip.
    const char *place = std::getenv("GTA4_MAC_CITY");
    if (count != 4 || !place || std::strcmp(place,"puddle") || !std::getenv("GTA4_MAC_FOOT_TRACE"))
        return false;
#endif
    draw_detail::Snapshot snap{dev, current};
    IDirect3DPixelShader9 *ps = nullptr;
    if (FAILED(dev->GetPixelShader(&ps))) return false;
    const auto p = snap.shader(ps); // consumes the Get* reference
#ifdef __ANDROID__
    if (p.bytes != 724 || p.lo != 1349591969u || p.hi != 510208360u) return false;
#else
    if (p.bytes != 588 || p.lo != 0xd5e07083u || p.hi != 0x939f99dbu) return false;
#endif
    IDirect3DVertexShader9 *vs = nullptr;
    if (FAILED(dev->GetVertexShader(&vs))) return false;
    const auto v = snap.shader(vs);
#ifdef __ANDROID__
    if (v.bytes != 5116 || v.lo != 2888178491u || v.hi != 1519714185u) return false;
#else
    if (v.bytes != 4848 || v.lo != 870222943u || v.hi != 2904463661u ||
        !snap.rs(D3DRS_ZENABLE) || snap.rs(D3DRS_ZWRITEENABLE) ||
        snap.rs(D3DRS_ZFUNC) != D3DCMP_LESSEQUAL) return false;
#endif
    if (!snap.rs(D3DRS_STENCILENABLE) || snap.rs(D3DRS_STENCILFUNC) != D3DCMP_EQUAL ||
        snap.rs(D3DRS_STENCILREF) || snap.rs(D3DRS_STENCILMASK) != 0xf0 || snap.error) return false;

    const Word draw = writer.draws.load();
    const auto failure = [&](const char *status) {
        GTA4_TRIAL_LOG(
            "event=ripple_pixels frame=%u draw=%u primitives=%u status=%s", current, draw, count, status);
    };
    Surface target, before, after;
    D3DSURFACE_DESC d{};
    const auto create = [&](Surface &s) {
        return SUCCEEDED(dev->CreateOffscreenPlainSurface(d.Width, d.Height, d.Format,
                         D3DPOOL_SYSTEMMEM, &s.p, nullptr)) && s.p;
    };
    if (FAILED(dev->GetRenderTarget(0, &target.p)) || !target.p || FAILED(target.p->GetDesc(&d)) ||
        d.Width != width || d.Height != height || d.Format != D3DFMT_A16B16G16R16F ||
        d.MultiSampleType != D3DMULTISAMPLE_NONE || !create(before) || !create(after) ||
        FAILED(dev->GetRenderTargetData(target.p, before.p))) {
        failure("before");
        return false; // caller still issues the original draw
    }
    result = Word(dev->DrawPrimitive(D3DPT_TRIANGLESTRIP, start, count));
    Changes values;
    if (FAILED(HRESULT(result))) failure("draw");
    else if (FAILED(dev->GetRenderTargetData(target.p, after.p))) failure("after");
    else if (!compare(before.p, after.p, values)) failure("lock");
    else values.report(current, draw, count);
    return true; // also on readback failure, never draw twice
}
} // namespace fold_trace::ripple
#endif
