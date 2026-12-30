#pragma once

// Diagnostic only. Included after fold8_batch_dxvk.h. The caller serializes
// the whole pass, duplicates its draws and handles VB/IB restoration.
#include <cstdint>
#include <cstdio>
#include <cstring>

namespace fold_batch {
template<UINT side> class ShadowPair {
    friend class PackProof;
    static constexpr D3DFORMAT intz = D3DFORMAT(MAKEFOURCC('I','N','T','Z'));
    using Surface = Ref<IDirect3DSurface9>;
    Ref<IDirect3DDevice9> dev;
    Surface color, depth, cloneColor, cloneDepth;
    D3DVIEWPORT9 viewport{};
    RECT scissor{};
    bool switched = false, failed = false;

    template<class T> static void release(Ref<T> &r) {
        if (r.p) r.p->Release();
        r.p = nullptr;
    }

    static bool valid(const Surface &s, D3DFORMAT fmt, DWORD usage) {
        D3DSURFACE_DESC d{};
        return s.p && SUCCEEDED(s.p->GetDesc(&d)) && d.Format == fmt &&
               d.Width == side && d.Height == side && d.Pool == D3DPOOL_DEFAULT &&
               (d.Usage & usage) && d.MultiSampleType == D3DMULTISAMPLE_NONE;
    }

    bool acquire() {
        if (FAILED(dev.p->GetRenderTarget(0, &color.p)) ||
            !valid(color, D3DFMT_R32F, D3DUSAGE_RENDERTARGET) ||
            FAILED(dev.p->GetDepthStencilSurface(&depth.p)) ||
            !valid(depth, intz, D3DUSAGE_DEPTHSTENCIL)) return false;
        for (DWORD i = 1; i < 4; ++i) {
            Surface extra;
            HRESULT hr = dev.p->GetRenderTarget(i, &extra.p);
            if (extra.p || (FAILED(hr) && hr != D3DERR_NOTFOUND)) return false;
        }
        return true;
    }

    bool create(Surface &dst, D3DFORMAT fmt, DWORD usage) {
        // DXVK allows a read-only lock on an INTZ texture level. A standalone
        // CreateDepthStencilSurface is not lockable, even with Discard=FALSE.
        Ref<IDirect3DTexture9> texture;
        return SUCCEEDED(dev.p->CreateTexture(side, side, 1, usage, fmt, D3DPOOL_DEFAULT,
                                              &texture.p, nullptr)) && texture.p &&
               SUCCEEDED(texture.p->GetSurfaceLevel(0, &dst.p)) && valid(dst, fmt, usage);
    }

    struct Counts {
        uint32_t a = 0, b = 0, diff = 0, stencilDiff = 0, invalidA = 0, invalidB = 0;
        bool varied = false;
    };

    // Both maps are compared in place. DXVK LockImage (19ed75f) packs
    // INTZ into contiguous D24S8 words even when D32S8 reports pitch 8*w.
    // This exception must not be used for GetRenderTargetData color rows.
    static bool compare(IDirect3DSurface9 *a, IDirect3DSurface9 *b, bool z, Counts &c) {
        D3DLOCKED_RECT left{}, right{};
        if (FAILED(a->LockRect(&left, nullptr, D3DLOCK_READONLY))) return false;
        if (FAILED(b->LockRect(&right, nullptr, D3DLOCK_READONLY))) {
            a->UnlockRect();
            return false;
        }
        const auto validLock = [z](const D3DLOCKED_RECT &r) {
            return r.pBits && (z ? r.Pitch == int(side * 4) || r.Pitch == int(side * 8)
                                 : r.Pitch >= int(side * 4));
        };
        const bool ok = validLock(left) && validLock(right);
        if (ok) {
            const auto row = [z](const D3DLOCKED_RECT &r, UINT y) {
                return static_cast<const uint8_t *>(r.pBits) + y * (z ? side * 4 : size_t(r.Pitch));
            };
            uint32_t firstA = 0, firstB = 0;
            for (UINT y = 0; y < side; ++y) {
                const auto *pa = row(left, y), *pb = row(right, y);
                for (UINT x = 0; x < side; ++x) {
                    uint32_t va, vb;
                    std::memcpy(&va, pa + 4*x, 4);
                    std::memcpy(&vb, pb + 4*x, 4);
                    if (z) {
                        c.stencilDiff += (va >> 24) != (vb >> 24);
                        va &= 0xffffffu;
                        vb &= 0xffffffu;
                    } else {
                        c.invalidA += (va & 0x7f800000u) == 0x7f800000u;
                        c.invalidB += (vb & 0x7f800000u) == 0x7f800000u;
                    }
                    c.diff += va != vb; // bit exact, including the sign of zero
                    if (!z && (va << 1) == 0) va = 0;
                    if (!z && (vb << 1) == 0) vb = 0;
                    if (!(x | y)) { firstA = va; firstB = vb; }
                    c.a += va != (z ? 0xffffffu : firstA);
                    c.b += vb != (z ? 0xffffffu : firstB);
                    c.varied |= va != firstA;
                }
            }
        }
        const HRESULT hrB = b->UnlockRect();
        const HRESULT hrA = a->UnlockRect();
        return ok && SUCCEEDED(hrA) && SUCCEEDED(hrB);
    }

    bool readColor(Counts &c) {
        Surface a, b;
        const auto copy = [&](const Surface &src, Surface &dst) {
            return SUCCEEDED(dev.p->CreateOffscreenPlainSurface(side, side, D3DFMT_R32F,
                             D3DPOOL_SYSTEMMEM, &dst.p, nullptr)) && dst.p &&
                   SUCCEEDED(dev.p->GetRenderTargetData(src.p, dst.p));
        };
        return copy(color, a) && copy(cloneColor, b) && compare(a.p, b.p, false, c);
    }

public:
    ShadowPair() = default;
    ShadowPair(const ShadowPair &) = delete;
    ShadowPair &operator=(const ShadowPair &) = delete;
    ~ShadowPair() { reset(); }

    void reset() {
        if (switched) restore();
        release(cloneDepth);
        release(cloneColor);
        release(depth);
        release(color);
        release(dev);
        switched = failed = false;
    }

    // Called at the matching successful game Clear(0,nullptr,ZBUFFER,*,1,7).
    // The following fullscreen draw supplies color. Stencil is never cleared.
    bool begin(IDirect3DDevice9 *device) {
        reset();
        if (!device) return false;
        device->AddRef();
        dev.p = device;
        if (acquire() && create(cloneColor, D3DFMT_R32F, D3DUSAGE_RENDERTARGET) &&
            create(cloneDepth, intz, D3DUSAGE_DEPTHSTENCIL) && bind()) {
            const HRESULT hr = device->Clear(0, nullptr, D3DCLEAR_ZBUFFER, 0, 1.f, 7);
            if (restore() && SUCCEEDED(hr)) return true;
        }
        reset();
        return false;
    }

    bool bind() {
        if (!dev.p || failed || switched) return false;
        // SetRenderTarget(0) resets both rectangles, including on restore.
        if (FAILED(dev.p->GetViewport(&viewport)) || FAILED(dev.p->GetScissorRect(&scissor))) {
            failed = true;
            return false;
        }
        switched = true;
        if (SUCCEEDED(dev.p->SetRenderTarget(0, cloneColor.p)) &&
            SUCCEEDED(dev.p->SetDepthStencilSurface(cloneDepth.p)) &&
            SUCCEEDED(dev.p->SetViewport(&viewport)) &&
            SUCCEEDED(dev.p->SetScissorRect(&scissor))) return true;
        failed = true;
        restore();
        return false;
    }

    bool restore() {
        if (!switched) return false;
        // Attempt every setter even if a preceding one failed. reset() will
        // retry on failure, but a failed pass can never produce a match.
        const HRESULT rt = dev.p->SetRenderTarget(0, color.p);
        const HRESULT ds = dev.p->SetDepthStencilSurface(depth.p);
        const HRESULT vp = dev.p->SetViewport(&viewport);
        const HRESULT sc = dev.p->SetScissorRect(&scissor);
        switched = FAILED(rt) || FAILED(ds) || FAILED(vp) || FAILED(sc);
        failed |= switched;
        return !switched;
    }

    bool finish(FILE *out, uint32_t frame, uint32_t pass, uint32_t draws,
                uint32_t groups, uint32_t saved) {
        Counts r{}, z{};
        if (switched) restore();
        const bool read = dev.p && !failed && readColor(r) && compare(depth.p, cloneDepth.p, true, z);
        const bool match = read && draws && r.a && r.b && z.a && z.b && z.varied &&
                           !r.diff && !z.diff && !r.invalidA && !r.invalidB;
        reset();
        return out && std::fprintf(out, "%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u\n",
            frame, pass, draws, groups, saved, unsigned(read), r.a, r.b, z.a, z.b,
            r.diff, z.diff, z.stencilDiff, r.invalidA, r.invalidB, unsigned(match)) > 0 &&
            !std::fflush(out) && !std::ferror(out) && match;
    }
};
using ShadowCheck = ShadowPair<1024>;
} // namespace fold_batch
