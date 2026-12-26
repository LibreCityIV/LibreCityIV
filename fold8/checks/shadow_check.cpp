// Standalone model of the DXVK calls used in fold8_shadow_check.h. No device,
// shader, game data or driver is needed. A bad INTZ row step trips ASan.
#include <algorithm>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <vector>

using UINT = unsigned;
using DWORD = uint32_t;
using D3DFORMAT = uint32_t;
using HRESULT = int;
constexpr HRESULT D3DERR_NOTFOUND = -2;
constexpr UINT side = 1024, pixels = side * side;
constexpr D3DFORMAT D3DFMT_R32F = 114, INTZ = 0x5a544e49;
constexpr DWORD D3DUSAGE_RENDERTARGET = 1, D3DUSAGE_DEPTHSTENCIL = 2,
    D3DCLEAR_ZBUFFER = 2, D3DPOOL_DEFAULT = 0, D3DPOOL_SYSTEMMEM = 2,
    D3DMULTISAMPLE_NONE = 0, D3DLOCK_READONLY = 16;
#define MAKEFOURCC(a,b,c,d) ((a) | ((b) << 8) | ((c) << 16) | ((d) << 24))
static bool FAILED(HRESULT hr) { return hr < 0; }
static bool SUCCEEDED(HRESULT hr) { return hr >= 0; }
struct D3DSURFACE_DESC {
    D3DFORMAT Format;
    UINT Width, Height, Pool, Usage, MultiSampleType;
};
struct D3DLOCKED_RECT { int Pitch; void *pBits; };
struct D3DVIEWPORT9 { int value; };
struct RECT { int value; };
struct Object {
    unsigned refs = 0;
    void AddRef() { ++refs; }
    void Release() { assert(refs); --refs; }
    ~Object() { assert(!refs); }
};
template<class T> static HRESULT get(T &src, T **out) {
    assert(!*out);
    src.AddRef();
    *out = &src;
    return 0;
}
struct IDirect3DSurface9 : Object {
    D3DSURFACE_DESC desc;
    std::vector<uint32_t> data;
    int pitch;
    bool locked = false, failLock = false, failUnlock = false;
    explicit IDirect3DSurface9(D3DFORMAT f, UINT pool = 0) :
        desc{f, side, side, pool, f == INTZ ? D3DUSAGE_DEPTHSTENCIL : D3DUSAGE_RENDERTARGET, 0},
        data(pool ? pixels + 4 * side : pixels),
        pitch(pool ? 4 * (side + 4) : (f == INTZ ? 8 * side : 4 * side)) {}
    ~IDirect3DSurface9() { assert(!locked); }
    HRESULT GetDesc(D3DSURFACE_DESC *out) { *out = desc; return 0; }
    HRESULT LockRect(D3DLOCKED_RECT *r, void *, DWORD flags) {
        assert(!locked && flags == D3DLOCK_READONLY && (desc.Pool || desc.Format == INTZ));
        if (failLock) return -1;
        locked = true;
        *r = {pitch, data.data()};
        return 0;
    }
    HRESULT UnlockRect() {
        assert(locked);
        locked = false;
        return failUnlock ? -1 : 0;
    }
};
struct IDirect3DTexture9 : Object {
    IDirect3DSurface9 level;
    explicit IDirect3DTexture9(D3DFORMAT f) : level(f) {}
    HRESULT GetSurfaceLevel(UINT mip, IDirect3DSurface9 **out) {
        assert(!mip);
        return get(level, out);
    }
};

struct IDirect3DDevice9 : Object {
    IDirect3DSurface9 color{D3DFMT_R32F}, depth{INTZ};
    IDirect3DTexture9 cloneColor{D3DFMT_R32F}, cloneDepth{INTZ};
    IDirect3DSurface9 stageA{D3DFMT_R32F, 2}, stageB{D3DFMT_R32F, 2};
    IDirect3DSurface9 *rt = &color, *ds = &depth;
    D3DVIEWPORT9 viewport{15};
    RECT scissor{71};
    bool mrt = false, failClear = false, failCopy = false, failReadState = false;
    unsigned calls = 0, failAt = 0, staging = 0;
    HRESULT GetRenderTarget(UINT i, IDirect3DSurface9 **out) {
        assert(i < 4);
        return !i || (i == 3 && mrt) ? get(*rt, out) : D3DERR_NOTFOUND;
    }
    HRESULT GetDepthStencilSurface(IDirect3DSurface9 **out) { return get(*ds, out); }
    HRESULT CreateTexture(UINT w, UINT h, UINT n, DWORD usage, D3DFORMAT f, UINT pool,
                          IDirect3DTexture9 **out, void *) {
        assert(w == side && h == side && n == 1 && !pool && usage == (f == INTZ ? 2 : 1));
        return get(f == INTZ ? cloneDepth : cloneColor, out);
    }
    HRESULT CreateOffscreenPlainSurface(UINT w, UINT h, D3DFORMAT f, UINT pool,
                                         IDirect3DSurface9 **out, void *) {
        assert(w == side && h == side && f == D3DFMT_R32F && pool == D3DPOOL_SYSTEMMEM);
        return get(staging++ % 2 ? stageB : stageA, out);
    }
    HRESULT GetRenderTargetData(IDirect3DSurface9 *src, IDirect3DSurface9 *dst) {
        if (failCopy) return -1;
        assert((src == &color || src == &cloneColor.level) && dst->desc.Pool);
        for (UINT y = 0; y < side; ++y)
            std::copy_n(&src->data[side*y], side, &dst->data[(side+4)*y]);
        return 0;
    }
    HRESULT GetViewport(D3DVIEWPORT9 *out) { *out = viewport; return 0; }
    HRESULT GetScissorRect(RECT *out) { *out = scissor; return failReadState ? -1 : 0; }
    HRESULT SetRenderTarget(UINT i, IDirect3DSurface9 *target) {
        assert(!i);
        if (++calls == failAt) return -1;
        rt = target;
        viewport = {};
        scissor = {};
        return 0;
    }
    HRESULT SetDepthStencilSurface(IDirect3DSurface9 *target) {
        if (++calls == failAt) return -1;
        ds = target;
        return 0;
    }
    HRESULT SetViewport(const D3DVIEWPORT9 *in) {
        if (++calls == failAt) return -1;
        viewport = *in;
        return 0;
    }
    HRESULT SetScissorRect(const RECT *in) {
        if (++calls == failAt) return -1;
        scissor = *in;
        return 0;
    }
    HRESULT Clear(UINT n, void *, DWORD flags, DWORD, float z, DWORD stencil) {
        assert(!n && flags == D3DCLEAR_ZBUFFER && z == 1 && stencil == 7);
        assert(rt == &cloneColor.level && ds == &cloneDepth.level);
        assert(viewport.value == 15 && scissor.value == 71);
        for (auto &v : ds->data) v = (v & 0xff000000u) | 0xffffffu;
        return failClear ? -1 : 0;
    }
    void original() const {
        assert(rt == &color && ds == &depth && viewport.value == 15 && scissor.value == 71);
    }
    void clean() const {
        original();
        assert(!refs && !color.refs && !depth.refs && !cloneColor.level.refs && !cloneDepth.level.refs);
        assert(!stageA.refs && !stageB.refs && !depth.locked && !cloneDepth.level.locked);
        assert(!stageA.locked && !stageB.locked);
    }
};
namespace fold_batch {
template<class T> struct Ref { T *p = nullptr; ~Ref() { if (p) p->Release(); } };
}
#include "fold8_shadow_check.h"

int main() {
    IDirect3DDevice9 d;
    fold_batch::ShadowCheck check;
    assert(!check.begin(nullptr) && !check.bind() && !check.restore());
    const auto reject = [&] { assert(!check.begin(&d)); d.clean(); };
    d.mrt = true; reject(); d.mrt = false;
    d.depth.desc.Format = 75; reject(); d.depth.desc.Format = INTZ;
    d.color.desc.Width = 512; reject(); d.color.desc.Width = side;
    d.depth.desc.MultiSampleType = 2; reject(); d.depth.desc.MultiSampleType = 0;
    d.failReadState = true; reject(); d.failReadState = false;
    d.failClear = true; reject(); d.failClear = false;
    for (UINT i = 1; i <= 8; ++i) {
        d.failAt = d.calls + i; // all four bind and all four restore setters
        reject();
    }
    assert(check.begin(&d) && check.bind());
    check.reset();
    d.clean();
    auto &b = d.cloneColor.level;
    auto &z = d.cloneDepth.level;
    z.pitch = side * 4;
    for (UINT test = 0; test < 11; ++test) {
        std::fill(d.depth.data.begin(), d.depth.data.end(), 0xffffffu);
        std::fill(z.data.begin(), z.data.end(), 0u);
        assert(check.begin(&d));
        d.original();
        d.viewport.value = 6;
        d.scissor.value = 7;
        assert(check.bind() && d.viewport.value == 6 && d.scissor.value == 7);
        assert(d.ds == &z && d.rt == &b);
        assert(check.restore());
        assert(d.viewport.value == 6 && d.scissor.value == 7);
        d.viewport.value = 15;
        d.scissor.value = 71;
        d.original();
        d.color.data.back() = b.data.back() = 0x3f800000;
        d.depth.data.back() = 0x07123456;
        z.data.back() = 0x00123456; // unused stencil differs
        if (test == 1) ++b.data.back();
        if (test == 2) ++z.data.back();
        if (test == 3) d.color.data.back() = b.data.back() = 0;
        if (test == 4) d.depth.data.back() = z.data.back() = 0xffffff;
        if (test == 5) d.color.data.back() = b.data.back() = 0x7fc00000;
        d.failCopy = test == 6;
        z.failLock = test == 7;
        d.depth.failUnlock = test == 8;
        d.stageB.failLock = test == 9;
        if (test == 10) z.pitch = 9;
        assert(check.finish(stdout, 30, test, 7, 2, 4) == (test == 0));
        d.clean();
    }
}
