#pragma once
#include <android/log.h>

// The game and diagnostic builds share init. Only the diagnostic build
// exports the override and readback control.
// Never infer that a specialisation actually ran from the shader's name.
extern "C" __attribute__((weak)) int fold8_post_control(int command);
extern "C" __attribute__((weak)) void fold8_post_init_v1(int (*)(const void*, size_t, const uint8_t*));
extern "C" int gta4_sha256_matches(const void*, size_t, const uint8_t*);

namespace fold_batch {
inline bool postCompare(IDirect3DDevice9* dev, D3DPRIMITIVETYPE type,
                        UINT first, UINT count, uint32_t frame) {
    using Surface = Ref<IDirect3DSurface9>;
    Surface target, extra, clone, a, b;
    D3DSURFACE_DESC d{};
    D3DVIEWPORT9 vp{};
    RECT sc{};
    const auto state = [&](D3DRENDERSTATETYPE key, DWORD value) {
        DWORD actual = ~0u;
        return SUCCEEDED(dev->GetRenderState(key, &actual)) && actual == value;
    };
    // Only replay an opaque fullscreen draw with no side effects on game depth/stencil.
    if (FAILED(dev->GetRenderTarget(0, &target.p)) || !target.p ||
        FAILED(target.p->GetDesc(&d)) || d.Width != 2040 || d.Height != 1540 ||
        d.Format != D3DFMT_A8R8G8B8 || d.MultiSampleType != D3DMULTISAMPLE_NONE ||
        FAILED(dev->GetViewport(&vp)) || vp.X || vp.Y || vp.Width != d.Width || vp.Height != d.Height ||
        FAILED(dev->GetScissorRect(&sc)) ||
        (!state(D3DRS_SCISSORTESTENABLE, 0) &&
         (sc.left != 0 || sc.top != 0 || sc.right != LONG(d.Width) || sc.bottom != LONG(d.Height))) ||
        (SUCCEEDED(dev->GetRenderTarget(1, &extra.p)) && extra.p) ||
        !state(D3DRS_ALPHABLENDENABLE, 0) || !state(D3DRS_ALPHATESTENABLE, 0) ||
        !state(D3DRS_COLORWRITEENABLE, 15) ||
        (!state(D3DRS_ZENABLE, 0) &&
         (!state(D3DRS_ZWRITEENABLE, 0) || !state(D3DRS_ZFUNC, D3DCMP_ALWAYS))) ||
        !state(D3DRS_STENCILENABLE, 0)) return false;

    const auto create = [&](Surface& s) {
        return SUCCEEDED(dev->CreateOffscreenPlainSurface(d.Width, d.Height, d.Format,
                                                          D3DPOOL_SYSTEMMEM, &s.p, nullptr)) && s.p;
    };
    if (!create(a) || !create(b) ||
        FAILED(dev->CreateRenderTarget(d.Width, d.Height, d.Format, D3DMULTISAMPLE_NONE,
                                       0, FALSE, &clone.p, nullptr)) || !clone.p ||
        FAILED(dev->GetRenderTargetData(target.p, a.p)) ||
        FAILED(dev->SetRenderTarget(0, clone.p))) return false;

    fold8_post_control(1);
    const bool drawn = SUCCEEDED(dev->SetViewport(&vp)) && SUCCEEDED(dev->SetScissorRect(&sc)) &&
                       SUCCEEDED(dev->DrawPrimitive(type, first, count)) && !fold8_post_control(2);
    fold8_post_control(0);
    const HRESULT rt = dev->SetRenderTarget(0, target.p);
    const HRESULT viewport = dev->SetViewport(&vp);
    const HRESULT scissor = dev->SetScissorRect(&sc);
    if (!drawn || FAILED(rt) || FAILED(viewport) || FAILED(scissor) ||
        FAILED(dev->GetRenderTargetData(clone.p, b.p))) return false;
    D3DLOCKED_RECT la{}, lb{};
    if (FAILED(a.p->LockRect(&la, nullptr, D3DLOCK_READONLY))) return false;
    if (FAILED(b.p->LockRect(&lb, nullptr, D3DLOCK_READONLY))) {
        a.p->UnlockRect();
        return false;
    }
    const bool valid = la.pBits && lb.pBits && la.Pitch >= int(d.Width*4) && lb.Pitch >= int(d.Width*4);
    uint32_t diff = 0, varied = 0;
    for (UINT y = 0; valid && y < d.Height; ++y) {
        auto row = [&](const D3DLOCKED_RECT& l) {
            return reinterpret_cast<const uint32_t*>(static_cast<const uint8_t*>(l.pBits) + y*l.Pitch);
        };
        const auto* x1 = row(la);
        const auto* x2 = row(lb);
        for (UINT x = 0; x < d.Width; ++x) {
            diff += x1[x] != x2[x];
            varied += x1[x] != *static_cast<const uint32_t*>(la.pBits);
        }
    }
    const HRESULT ub = b.p->UnlockRect();
    const HRESULT ua = a.p->UnlockRect();
    if (!valid || FAILED(ua) || FAILED(ub)) return false;
    __android_log_print(ANDROID_LOG_INFO, "Fold8PostCheck",
                        "frame=%u pixels=%u diff=%u varied=%u", frame, d.Width*d.Height, diff, varied);
    return !diff && varied;
}
} // namespace fold_batch
