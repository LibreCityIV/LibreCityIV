#pragma once

// A diagnostic replay inside ONE frame. Only the two identified sky shaders
// qualify. They do not update depth or stencil. Restore color before each
// repetition. The caller gets the result of the original draw in all cases.
#if defined(__ANDROID__)
#include <dlfcn.h>
#include <cmath>

namespace fold_trace::sky {
using Marker = void (*)(uint32_t, uint32_t);
inline Marker marker() {
    static Marker fn = [] {
        auto handle = dlopen("libdxvk_d3d9.so", RTLD_NOW | RTLD_NOLOAD);
        return handle ? reinterpret_cast<Marker>(dlsym(handle, "fold8_dxvk_marker")) : nullptr;
    }();
    return fn;
}
struct Surface {
    IDirect3DSurface9 *p = nullptr;
    ~Surface() { if (p) p->Release(); }
    Surface() = default;
    Surface(const Surface &) = delete;
    Surface &operator=(const Surface &) = delete;
};

} // namespace fold_trace::sky
#include "fold8_inputs.h"

namespace fold_trace::sky {
// Preserve every component for pixelwise comparison. The preview is linear
// RGB clamped to 0..1. No exposure correction or game post-processing.
inline bool save(Surface &source, const std::string &name, Word w, Word h,
                 std::vector<uint64_t> &pixels) {
    D3DLOCKED_RECT lock{};
    if (FAILED(source.p->LockRect(&lock, nullptr, D3DLOCK_READONLY))) return false;
    pixels.resize(size_t(w) * h);
    for (Word y = 0; y < h; ++y)
        std::memcpy(&pixels[size_t(y)*w], static_cast<const uint8_t *>(lock.pBits) + y*lock.Pitch, w*8u);
    if (FAILED(source.p->UnlockRect())) return false;
    FILE *f = std::fopen((name + ".ppm").c_str(), "wb");
    if (!f) return false;
    std::fprintf(f, "P6\n%u %u\n255\n", w/2, h/2);
    std::vector<uint8_t> rgb(w/2*3);
    for (Word y = 0; y < h; y += 2) {
        for (Word x = 0; x < w; x += 2) {
            __fp16 rgba[4];
            std::memcpy(rgba, &pixels[size_t(y)*w+x], 8);
            for (Word c=0; c<3; ++c) {
                const float v = rgba[c];
                rgb[(x/2)*3+c] = !(v > 0) ? 0 : v >= 1 ? 255 : uint8_t(v*255 + 0.5f);
            }
        }
        std::fwrite(rgb.data(), 1, rgb.size(), f);
    }
    const bool ok = !std::ferror(f);
    return std::fclose(f) == 0 && ok;
}

inline bool replay(IDirect3DDevice9 *dev, Word type, Word start, Word count, Word &result) {
    if (!writer.probe || type != D3DPT_TRIANGLELIST || start || (count != 992 && count != 2)) return false;
    const Word current = frame(), ordinal = writer.draws.load();
    if (!current) return false;
    draw_detail::Snapshot snap{dev, current};
    IDirect3DPixelShader9 *ps = nullptr;
    if (FAILED(dev->GetPixelShader(&ps)) || !ps) return false;
    const auto sig = snap.shader(ps);
    const uint64_t hash = (uint64_t(sig.hi) << 32) | sig.lo;
    const bool sky = count == 992 && (hash == 0xe56e46a8cb815841ULL || hash == 0x43e562dda49be3daULL);
    const bool backdrop = count == 2 && hash == 0x9cc79ab9b9aa4e2bULL;
    const bool light = count == 2 && hash == 0xd02a4b4231b3ca54ULL;
    const bool copy = writer.inspect && count == 2 && hash == 0xe8de5aa0947a5e98ULL;
    if (!(sky || backdrop || light || copy)) return false;
    Surface target, before, readout;
    D3DSURFACE_DESC d{};
    if (FAILED(dev->GetRenderTarget(0, &target.p)) || !target.p || FAILED(target.p->GetDesc(&d)) ||
        d.Format != D3DFMT_A16B16G16R16F || d.Width != 2040 || d.Height != 1540 ||
        d.MultiSampleType != D3DMULTISAMPLE_NONE) return false;
    if (copy || (writer.inspect && backdrop)) {
        inputs(dev, ordinal);
        depth(dev, ordinal, copy ? 0 : 2);
    }
    if (copy) {
        auto mark = marker();
        if (mark) mark(current, ordinal);
        result = Word(dev->DrawPrimitive(D3DPT_TRIANGLELIST, start, count));
        if (mark) mark(0, 0);
        depth(dev, ordinal, 1);
        if (writer.literal && SUCCEEDED(HRESULT(result))) control(dev,current,ordinal);
        return true;
    }
    if (!light && (snap.rs(D3DRS_ZENABLE) != D3DZB_TRUE || snap.rs(D3DRS_ZWRITEENABLE) ||
        snap.rs(D3DRS_ZFUNC) != D3DCMP_LESSEQUAL || snap.rs(D3DRS_STENCILENABLE) ||
        snap.rs(D3DRS_ALPHABLENDENABLE) || snap.rs(D3DRS_COLORWRITEENABLE) != 15 ||
        snap.surface(1).token || snap.surface(2).token || snap.surface(3).token || snap.error)) return false;
    const auto create = [&](Surface &s) {
        return SUCCEEDED(dev->CreateOffscreenPlainSurface(d.Width,d.Height,d.Format,
                         D3DPOOL_SYSTEMMEM,&s.p,nullptr)) && s.p;
    };
    if (!create(before) || !create(readout) || FAILED(dev->GetRenderTargetData(target.p,before.p)))
        return false;
    auto mark = marker();
    const auto draw = [&](Word phase) {
        DWORD comparison = 0;
        dev->GetRenderState(D3DRS_ZFUNC, &comparison);
        if (mark) mark(current, ordinal);
        const HRESULT hr = dev->DrawPrimitive(D3DPT_TRIANGLELIST, start, count);
        if (mark) mark(0, 0);
        event("probe.draw", Word(hr), {ordinal, phase, comparison, sig.lo, sig.hi, mark != nullptr});
        return hr;
    };
    std::vector<uint64_t> initial, baseline, sample;
    const std::string prefix = writer.stem + "-" + std::to_string(ordinal);
    if (!save(before,prefix + "-pre",d.Width,d.Height,initial)) return false;
    result = Word(draw(1));
    if (FAILED(HRESULT(result)) || FAILED(dev->GetRenderTargetData(target.p,readout.p)) ||
        !save(readout,prefix + "-A",d.Width,d.Height,baseline)) return true;
    const auto difference = [](const auto &a, const auto &b) {
        Word total = 0;
        for (size_t i = 0; i < a.size(); ++i) total += a[i] != b[i];
        return total;
    };
    Word changed = difference(initial, baseline);
    event("probe.color", 0, {ordinal,changed});
    if (light || !changed || writer.inspect) return true;
    // Keep an untouched copy of A for recovery if any later operation fails.
    Surface repeat;
    if (!create(repeat)) return true;
    const auto reset = [&] {
        HRESULT hr = dev->UpdateSurface(before.p,nullptr,target.p,nullptr);
        if (FAILED(hr)) event("probe.reset", Word(hr), {ordinal});
        return SUCCEEDED(hr);
    };
    Word modified = 0, control = 0, b_vs_pre = 0;
    bool ok = reset();
    if (ok) {
        const DWORD comparison = writer.strict ? D3DCMP_LESS : D3DCMP_NEVER;
        ok = SUCCEEDED(dev->SetRenderState(D3DRS_ZFUNC,comparison)) && SUCCEEDED(draw(2)) &&
             SUCCEEDED(dev->GetRenderTargetData(target.p,repeat.p)) &&
             save(repeat,prefix + "-B",d.Width,d.Height,sample);
        if (ok) {
            modified = difference(baseline, sample);
            b_vs_pre = difference(initial, sample);
        }
        const HRESULT restore = dev->SetRenderState(D3DRS_ZFUNC,D3DCMP_LESSEQUAL);
        ok = SUCCEEDED(restore) && ok && reset() && SUCCEEDED(draw(3)) &&
             SUCCEEDED(dev->GetRenderTargetData(target.p,repeat.p)) &&
             save(repeat,prefix + "-C",d.Width,d.Height,sample);
        if (ok) control = difference(baseline, sample);
    }
    if (!ok || control) {
        const HRESULT hr = dev->UpdateSurface(readout.p,nullptr,target.p,nullptr);
        event("probe.recover", Word(hr), {ordinal});
    }
    event("probe.aba", ok ? 0 : Word(E_FAIL), {ordinal,changed,modified,b_vs_pre,control});
    std::fprintf(stderr,"[FoldProbe] frame=%u draw=%u ok=%d pre_A=%u A_B=%u pre_B=%u A_C=%u\n",
                 current,ordinal,int(ok),changed,modified,b_vs_pre,control);
    return true;
}
} // namespace fold_trace::sky
#endif
