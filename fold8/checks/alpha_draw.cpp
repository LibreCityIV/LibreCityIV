// Standalone C++20 check. These objects expose only getters and Release.
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <limits>

using UINT = uint32_t;
using DWORD = uint32_t;
#define FAILED(hr) ((hr) < 0)
#define SUCCEEDED(hr) ((hr) >= 0)
enum {
    D3DFMT_UNKNOWN = 0, D3DFMT_INDEX16 = 101, D3DRTYPE_TEXTURE = 3,
    D3DDECLMETHOD_DEFAULT = 0, D3DDECLTYPE_D3DCOLOR = 4, D3DDECLTYPE_UNUSED = 17,
    D3DDECLUSAGE_COLOR = 10, MAXD3DDECLLENGTH = 64,
    D3DDECLUSAGE_POSITION = 0, D3DDECLTYPE_FLOAT3 = 2
};
enum D3DSAMPLERSTATETYPE {
    D3DSAMP_ADDRESSU = 1, D3DSAMP_ADDRESSV, D3DSAMP_ADDRESSW,
    D3DSAMP_MAGFILTER = 5, D3DSAMP_MINFILTER, D3DSAMP_MIPFILTER
};
struct D3DVERTEXELEMENT9 {
    uint16_t Stream, Offset;
    uint8_t Type, Method, Usage, UsageIndex;
};
struct D3DINDEXBUFFER_DESC { UINT Format; };
struct D3DSURFACE_DESC { UINT Format, Width, Height, Usage; };
struct Object {
    int refs = 1;
    void Release() { assert(refs > 1); --refs; }
};
struct IDirect3DVertexBuffer9 : Object {};
struct IDirect3DIndexBuffer9 : Object {
    UINT format = D3DFMT_INDEX16;
    int GetDesc(D3DINDEXBUFFER_DESC *d) { d->Format = format; return format ? 0 : -1; }
};
struct IDirect3DVertexDeclaration9 : Object {
    UINT count = 3;
    D3DVERTEXELEMENT9 first{0, 0, 2, 0, 0, 0}, color{0, 12, 4, 0, 10, 0};
    bool badEnd = false, failCopy = false, shortCopy = false;
    int GetDeclaration(D3DVERTEXELEMENT9 *e, UINT *n) {
        if (e) {
            assert(*n == count && count >= 3 && count <= MAXD3DDECLLENGTH + 1);
            if (failCopy) return -1;
            e[0] = first;
            e[count - 2] = color;
            if (!badEnd) e[count - 1] = {0xff, 0, D3DDECLTYPE_UNUSED, 0, 0, 0};
        }
        *n = count - (e && shortCopy);
        return 0;
    }
};
struct IDirect3DBaseTexture9 : Object {
    UINT type = D3DRTYPE_TEXTURE, levels = 9;
    UINT GetType() { return type; }
    UINT GetLevelCount() { return levels; }
};
struct IDirect3DTexture9 : IDirect3DBaseTexture9 {
    bool fail = false;
    int GetLevelDesc(UINT i, D3DSURFACE_DESC *d) {
        assert(!i && type == D3DRTYPE_TEXTURE);
        *d = {22, 256, 64, 0x200};
        return fail ? -1 : 0;
    }
};
struct IDirect3DDevice9 {
    IDirect3DVertexBuffer9 vb;
    IDirect3DIndexBuffer9 ib;
    IDirect3DVertexDeclaration9 decl;
    IDirect3DTexture9 tex;
    UINT offset = 0, stride = 36, freq = 1;
    float fade = 0.75f;
    bool missing = false, fail = false;
    DWORD state[8] = {0, 1, 3, 4, 0, 2, 3, 0};
    template<class T> int get(T *obj, T **out) {
        if (fail) return -1;
        if (!missing) { ++obj->refs; *out = obj; }
        return 0;
    }
    int GetStreamSource(UINT i, IDirect3DVertexBuffer9 **p, UINT *o, UINT *s) {
        assert(!i); *o = offset; *s = stride;
        return get(&vb, p);
    }
    int GetStreamSourceFreq(UINT i, UINT *f) { assert(!i); *f = freq; return fail ? -1 : 0; }
    int GetIndices(IDirect3DIndexBuffer9 **p) { return get(&ib, p); }
    int GetVertexDeclaration(IDirect3DVertexDeclaration9 **p) { return get(&decl, p); }
    int GetTexture(UINT i, IDirect3DBaseTexture9 **p) {
        assert(!i); return get<IDirect3DBaseTexture9>(&tex, p);
    }
    int GetSamplerState(UINT i, D3DSAMPLERSTATETYPE key, DWORD *v) {
        assert(!i); *v = state[key]; return *v == UINT32_MAX ? -1 : 0;
    }
    int GetPixelShaderConstantF(UINT i, float *v, UINT n) {
        assert(i == 39 && n == 1); v[0] = fade; v[3] = 1;
        return fail ? -1 : 0;
    }
};

#include "../../runtime/d3d9_bridge/fold8_alpha_draw.h"
#include "../../runtime/d3d9_bridge/fold8_xyz.h"
using namespace fold_alpha;

static Sample check(IDirect3DDevice9 &d, uint32_t reasons) {
    Sample result{};
    int calls = 0;
    observe(&d, [&](const Sample &s) {
        ++calls;
        const bool bound = !d.missing && !d.fail;
        assert(s.reasons == reasons);
        assert(s.vb == (bound ? &d.vb : nullptr) && s.ib == (bound ? &d.ib : nullptr));
        assert(s.s0 == (bound ? &d.tex : nullptr));
        assert(d.vb.refs == 1 + bound && d.ib.refs == 1 + bound && d.tex.refs == 1 + bound);
        result = s;
    });
    assert(calls == 1 && d.vb.refs == 1 && d.ib.refs == 1 && d.tex.refs == 1 && d.decl.refs == 1);
    return result;
}

static void check_position() {
    positions(nullptr,[](const Position &p){ assert(p.reasons==NoDevice); });
    auto check=[](IDirect3DDevice9 d,uint32_t expected) {
        int calls=0;
        positions(&d,[&](const Position &s){
            ++calls;
            assert(s.reasons==expected);
            if (!expected)
                assert(s.vb==&d.vb && s.ib==&d.ib && s.decl==&d.decl &&
                       s.stride==d.stride && s.type==2 && s.offset==d.decl.first.Offset &&
                       d.vb.refs==2 && d.ib.refs==2 && d.decl.refs==2 && d.tex.refs==1);
        });
        assert(calls==1 && d.vb.refs==1 && d.ib.refs==1 && d.decl.refs==1);
    };
    IDirect3DDevice9 d;
    check(d,0);
    d.stride=76; d.decl.first.Offset=64; check(d,0);
    d.decl.first.Offset=68; check(d,BadDeclaration);
    d.decl.first.Offset=3; check(d,BadDeclaration);
    d={}; d.decl.color=d.decl.first; check(d,BadDeclaration);
    d={}; d.decl.first.Stream=1; check(d,BadDeclaration);
    d={}; d.decl.first.Method=1; check(d,BadDeclaration);
    d={}; d.decl.first.Type=3; check(d,BadDeclaration);
    d={}; d.decl.first.UsageIndex=1; check(d,BadDeclaration);
    d={}; d.decl.count=MAXD3DDECLLENGTH+2; check(d,BadDeclaration);
    d={}; d.decl.badEnd=true; check(d,BadDeclaration);
    d={}; d.decl.shortCopy=true; check(d,BadDeclaration);
    d={}; d.decl.failCopy=true; check(d,BadDeclaration);
    d={}; d.freq=0; d.offset=1; d.stride=44; d.ib.format=102;
    check(d,BadFrequency|BadOffset|BadStride|BadIndexFormat);
    d={}; d.missing=true; check(d,NoVertexBuffer|NoIndexBuffer|BadDeclaration);
    d={}; d.fail=true; check(d,NoVertexBuffer|NoIndexBuffer|BadDeclaration|BadFrequency);
}

int main() {
    check_position();
    int calls = 0;
    observe(nullptr, [&](const Sample &s) {
        ++calls;
        assert(s.reasons == NoDevice && !s.vb && !s.ib && !s.s0);
    });
    assert(calls == 1);
    IDirect3DDevice9 d;
    auto s = check(d, 0);
    assert(s.stride == 36 && s.color_offset == 12 && s.color_type == D3DDECLTYPE_D3DCOLOR);
    assert(s.format == 22 && s.width == 256 && s.height == 64 && s.levels == 9 && s.usage == 0x200);
    assert(s.address == 0x040301 && s.filters == 0x000203 && s.fade == 0.75f);
    d.stride = 52;
    d.decl.count = MAXD3DDECLLENGTH + 1;
    d.decl.color.Offset = 48;
    d.fade = 0;
    s = check(d, 0);
    assert(s.stride == 52 && s.color_offset == 48 && s.fade == 0);
    d.decl.color.Offset = 49;
    assert(check(d, BadColor).color_offset == 49);
    d.decl.color.Offset = 0;
    d.decl.first.Usage = D3DDECLUSAGE_COLOR;
    check(d, BadColor);
    d.decl.first.UsageIndex = 1;
    check(d, 0);
    d.decl.color.UsageIndex = 1;
    check(d, BadColor);
    d.decl.color.UsageIndex = 0;
    d.decl.color.Stream = 1;
    check(d, BadColor);
    d.decl.color.Stream = 0;
    d.decl.color.Method = 1;
    check(d, BadColor);

    d = {};
    d.decl.count = MAXD3DDECLLENGTH + 2;
    assert(check(d, BadDeclaration).format == 22);
    d.decl.count = 0;
    check(d, BadDeclaration);
    d.decl.count = 3;
    d.decl.badEnd = true;
    check(d, BadDeclaration);
    d.decl.badEnd = false;
    d.decl.shortCopy = true;
    check(d, BadDeclaration);
    d.decl.failCopy = true;
    check(d, BadDeclaration);

    d = {};
    d.offset = 4;
    d.freq = 0x40000001;
    d.stride = 44;
    d.ib.format = 102;
    d.decl.color.Type = 8;
    d.state[D3DSAMP_ADDRESSV] = UINT32_MAX;
    d.state[D3DSAMP_MINFILTER] = 0x101;
    s = check(d, BadOffset | BadFrequency | BadStride | BadIndexFormat | BadColor | BadAddress | BadFilter);
    assert(s.stride == 44 && s.color_offset == 12 && s.color_type == 8);
    assert(s.width == 256 && s.address == 0x04ff01 && s.filters == 0x0002ff && s.fade == 0.75f);

    d = {};
    d.tex.type = 5;
    s = check(d, Not2D);
    assert(s.levels == 9 && !s.width && s.color_offset == 12);
    d.tex.type = D3DRTYPE_TEXTURE;
    d.tex.fail = true;
    s = check(d, BadLevel);
    assert(s.levels == 9 && !s.format && s.fade == 0.75f);
    d.tex.fail = false;
    d.tex.levels = 0;
    d.ib.format = 0;
    d.fade = std::numeric_limits<float>::quiet_NaN();
    assert(check(d, BadLevel | BadIndexFormat | BadFade).width == 256);

    d = {};
    constexpr uint32_t absent = NoVertexBuffer | NoIndexBuffer | BadDeclaration | NoTexture;
    d.missing = true;
    assert(check(d, absent).fade == 0.75f);
    d.fail = true;
    assert(check(d, absent | BadFrequency | BadFade).address == 0x040301);
    std::puts("PASS: FoldInputs alpha metadata, partial failures and COM lifetimes");
}
