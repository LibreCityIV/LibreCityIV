#pragma once
#include <bit>

// Lab3, pinned DXVK only. ps_3_0 assembly for two private 512² reductions
// and one splice in the verified PS1. No game shader bytecode is embedded.
namespace fold_batch::range {
struct Code {
    Word w[1152]{};
    unsigned n = 0;
    void put(std::initializer_list<Word> words) {
        for (auto v : words) w[n++] = v;
    }
    void copy(const Word *a, const Word *b) {
        n = unsigned(std::copy(a,b,w+n) - w);
    }
    void def(unsigned c, float x, float y, float z, float t) {
        put({0x05000051,0xa00f0000u+c,std::bit_cast<Word>(x),std::bit_cast<Word>(y),
             std::bit_cast<Word>(z),std::bit_cast<Word>(t)});
    }
};

inline void reduction(Code &out, bool merge) {
    // vPos is integral at sample centres. Fetch4 adds half a texel on
    // DXVK 19ed75f. At (x,y) gather (8x-4..8x+3,2y-1..2y).
    out.put({0xffff0300});
    out.def(0,1.f/512,1.f/512,65504,-65504);
    for (int i=0; i<4; ++i) {
        if (merge) out.def(1+i,((i&1)+.5f)/512,((i>>1)+.5f)/512,0,0);
        else out.def(1+i,(-3.5f+2*i)/4096,-.5f/1024,0,0);
    }
    out.def(5,510,1,1048576,1);
    out.put({0x0200001f,0x80000000,0x90031000,   // dcl vPos.xy
             0x0200001f,0x90000000,0xa00f080f}); // dcl_2d s15
    for (Word i=0; i<4; ++i) {
        out.put({0x04000004,0x80030004,0x90e41000,0xa0e40000,0xa0e40001+i,
                 0x03000042,0x800f0000+i,0x80e40004,0xa0e4080f});
    }
    if (!merge) {
        // Reduce all sixteen values. A non-finite makes the sum non-finite.
        // Ordered comparison of limit - abs(sum) selects the wide sentinel.
        out.put({0x03000002,0x800f0004,0x80e40000,0x80e40001,
                 0x03000002,0x800f0005,0x80e40002,0x80e40003,
                 0x03000002,0x800f0004,0x80e40004,0x80e40005,
                 0x03000009,0x80010004,0x80e40004,0xa0ff0005,
                 0x03000002,0x80010004,0xa0aa0005,0x8c000004,
                 0x0300000a,0x800f0005,0x80e40000,0x80e40001,
                 0x0300000b,0x800f0006,0x80e40000,0x80e40001});
        for (Word i : {2u,3u})
            out.put({0x0300000a,0x800f0005,0x80e40005,0x80e40000+i,
                     0x0300000b,0x800f0006,0x80e40006,0x80e40000+i});
        out.put({0x0300000a,0x80030005,0x80e40005,0x80ee0005,
                 0x0300000b,0x80030006,0x80e40006,0x80ee0006,
                 0x0300000a,0x80010000,0x80000005,0x80550005,
                 0x0300000b,0x80020000,0x80000006,0x80550006,
                 0x02000001,0x80020000,0x81550000}); // (min,-max)
    } else {
        // Neighbours share the same atlas, even at internal seams.
        for (Word i : {1u,2u,3u})
            out.put({0x0300000a,0x80030000,0x80e40000,0x80e40000+i});
        // Accept only [1,510]². Clamping the map lookup also rejects
        // samples centred outside the atlas, regardless of s15 addressing.
        out.put({0x03000002,0x80030004,0xa0000005,0x91e41000,
                 0x03000002,0x80030005,0x90e41000,0xa1550005,
                 0x0300000a,0x80030004,0x80e40004,0x80e40005,
                 0x0300000a,0x80010004,0x80000004,0x80550004});
    }
    out.put({0x04000058,0x80030800,0x80000004,0x80e40000,0xa0ff0000,0xffff});
}

inline void branch(const Base &src, Code &o, bool proof) {
    // The only live result of [457,720) is r0.z. r8/r9, c16 and s3
    // are free throughout this pinned PS1. DEF overrides API constants:
    // preserve c14 for the cascade selector's DP3 at word 388.
    constexpr Word gate=16;
    constexpr Word eps=0xa0000000u+gate, limit=0xa0550000u+gate;
    constexpr Word twelve=0xa0aa0000u+gate, zero=0xa0ff0000u+gate;
    o.copy(src,src+343);
    o.def(gate,.00025f,65000,12,0);
    o.copy(src+343,src+367);
    o.put({0x0200001f,0x90000000,0xa00f0803});
    o.copy(src+367,src+457);
    o.put({0x03000042,0x800f0008,0x80ee0000,0xa0e40803, // texld r8,r0.zw,s3
           0x03000002,0x80010008,0x80000008,0x81aa0001, // lo - z
           0x03000002,0x80020008,0x80550008,0x80aa0001, // z - hi
           0x0300000b,0x80010008,0x80000008,0x80550008,
           // Do not use min/max to test NaNs. NMin can return its other operand.
           0x03000002,0x80040008,0x8baa0000,0x8bff0000,
           0x03000002,0x80040008,0x80aa0008,0x8baa0001,
           0x03000002,0x80040008,limit,0x81aa0008,
           0x04000058,0x80010008,0x80aa0008,0x80000008,zero,
           0x02010029,0x80000008,eps,                       // if_gt margin,eps
           0x04000058,0x80040000,0x80550008,twelve,zero});
    // Tag the two arms of this IF in the private HDR draw itself. PS1 only
    // writes oC0. Both values are exact in FP16 and distinct from the clear.
    if (proof) o.put({0x02000001,0x80010008,twelve}); // r8.x = +12
    o.put({0x0000002a,0x02000001,0x800f0009,zero}); // else, LOD=0
    // No implicit derivatives inside non-uniform flow. Preserve original
    // coordinate swizzles and sampler, including the first and last pairs.
    for (unsigned i=457; i<720;) {
        const unsigned end = i+1+((src[i]>>24)&15);
        if ((src[i]&65535)==66)
            o.put({0x02000001,0x80030009,src[i+2],
                   0x0300005f,src[i+1],0x80e40009,src[i+3]});
        else o.copy(src+i,src+end);
        i=end;
    }
    if (proof) o.put({0x02000001,0x80010008,twelve | 0x01000000u}); // r8.x = -12
    o.put({0x0000002b});
    if (proof) o.put({0x02000001,0x800f0801,0x80000008}); // mov oC1, r8.x
    o.copy(src+720,src+1032);
}
using Pixel = Ref<IDirect3DPixelShader9>;
using Vertex = Ref<IDirect3DVertexShader9>;
using Layout = Ref<IDirect3DVertexDeclaration9>;
using Tex = Ref<IDirect3DBaseTexture9>;

// Owned under Submitter::gate. No reference to a game texture or shader
// survives the draw. Drop all default-pool resources before Reset or release.
struct Maps {
    IDirect3DDevice9 *owner = nullptr;
    Ref<IDirect3DTexture9> tex[2];
    Surface rt[2];
    Pixel ps[2], light;
    Vertex vs;
    Layout layout;
    bool create(IDirect3DDevice9 *d, const Base &src, bool proof) {
        owner = d;
        for (int i=0; i<2; ++i) {
            Code c;
            reduction(c,i==1);
            if (FAILED(d->CreateTexture(512,512,1,D3DUSAGE_RENDERTARGET,D3DFMT_G16R16F,
                                        D3DPOOL_DEFAULT,&tex[i].p,nullptr)) || !tex[i].p ||
                FAILED(tex[i].p->GetSurfaceLevel(0,&rt[i].p)) || !rt[i].p ||
                FAILED(d->CreatePixelShader(c.w,&ps[i].p)) || !ps[i].p) return false;
        }
        // One oversized triangle. Never depend on a game's VB covering
        // every texel at a different viewport or on previous map contents.
        constexpr D3DVERTEXELEMENT9 decl[] = {{0,0,D3DDECLTYPE_FLOAT4,0,D3DDECLUSAGE_POSITION,0}, D3DDECL_END()};
        constexpr Word vertexCode[] = {0xfffe0300,0x0200001f,0x80000000,0x900f0000,
            0x0200001f,0x80000000,0xe00f0000,0x02000001,0xe00f0000,0x90e40000,0xffff};
        Code c;
        branch(src,c,proof);
        constexpr uint8_t expected[32] = {169,182,169,45,185,77,230,223,85,153,186,209,137,195,2,80,
            32,65,110,97,54,215,21,61,114,82,188,37,188,2,136,159};
        constexpr uint8_t tagged[32] = {103,101,27,174,211,46,133,134,177,26,76,146,12,161,7,74,
            244,232,234,192,41,239,195,54,198,35,97,115,90,228,55,245};
        return c.n == (proof ? 1132u : 1123u) && gta4_sha256_matches(c.w,c.n*4,proof ? tagged : expected) &&
            SUCCEEDED(d->CreateVertexDeclaration(decl,&layout.p)) && layout.p &&
            SUCCEEDED(d->CreateVertexShader(vertexCode,&vs.p)) && vs.p &&
            SUCCEEDED(d->CreatePixelShader(c.w,&light.p)) && light.p;
    }
};

// The map and HDR can both match even when every fragment fell back.
inline bool decisions(IDirect3DDevice9 *dev, Surface &tags, uint32_t frame) {
    Surface host;
    D3DLOCKED_RECT r{};
    if (!read(dev,tags.p,host) || FAILED(host.p->LockRect(&r,nullptr,D3DLOCK_READONLY))) return false;
    unsigned fast=0, fallback=0;
    if (r.pBits && r.Pitch>=W*8) {
        for (int j=0; j<H; ++j) {
            auto row=static_cast<const uint8_t*>(r.pBits)+size_t(j)*r.Pitch;
            for (int i=0; i<W; ++i) {
                uint16_t red;
                std::memcpy(&red,row+8*i,sizeof(red));
                fast += red==0x4a00;     // +12 in R16F
                fallback += red==0xca00; // -12 in R16F
            }
        }
    }
    const unsigned invalid=W*H-fast-fallback;
    __android_log_print(ANDROID_LOG_INFO,"FoldGate","frame=%u fast=%u fallback=%u invalid=%u",
                        frame,fast,fallback,invalid);
    return SUCCEEDED(host.p->UnlockRect()) && fast && !invalid;
}

inline bool compareMap(IDirect3DDevice9 *dev, Surface &shadow, Surface &map, uint32_t frame) {
    Surface atlas, packed;
    D3DLOCKED_RECT a{}, b{};
    std::unique_ptr<Bounds[]> cells(new(std::nothrow) Bounds[512*512]);
    if (!cells || !read(dev,shadow.p,atlas) || !read(dev,map.p,packed) ||
        FAILED(atlas.p->LockRect(&a,nullptr,D3DLOCK_READONLY))) return false;
    bool locked=SUCCEEDED(packed.p->LockRect(&b,nullptr,D3DLOCK_READONLY));
    bool ok=locked && a.pBits && b.pBits && a.Pitch>=A*2 && b.Pitch>=512*4;
    unsigned diff=0, usable=0;
    if (ok) {
        build(cells.get(),8,a);
        for (int y=0; y<512; ++y) {
            auto line=static_cast<const uint8_t*>(b.pBits)+size_t(y)*b.Pitch;
            for (int x=0; x<512; ++x) {
                __fp16 v[2];
                std::memcpy(v,line+x*4,4);
                float lo=-65504, hi=65504;
                if (x && y && x<511 && y<511) {
                    auto p=cells.get()+y*512+x;
                    lo=std::min({p[0].lo,p[1].lo,p[512].lo,p[513].lo});
                    hi=std::max({p[0].hi,p[1].hi,p[512].hi,p[513].hi});
                }
                usable += lo>-65504 && hi<65504;
                diff += float(v[0])!=lo || float(v[1])!=-hi;
            }
        }
        __android_log_print(ANDROID_LOG_INFO,"FoldGate","frame=%u cells=262144 diff=%u usable=%u",
                            frame,diff,usable);
    }
    const bool released=!locked || SUCCEEDED(packed.p->UnlockRect());
    return SUCCEEDED(atlas.p->UnlockRect()) && released && ok && !diff && usable;
}

inline bool compare(IDirect3DDevice9 *dev, Surface &a, Surface &b, uint32_t frame) {
    Surface left, right;
    D3DLOCKED_RECT x{}, y{};
    if (!read(dev,a.p,left) || !read(dev,b.p,right) ||
        FAILED(left.p->LockRect(&x,nullptr,D3DLOCK_READONLY))) return false;
    bool locked = SUCCEEDED(right.p->LockRect(&y,nullptr,D3DLOCK_READONLY));
    bool ok = locked && x.pBits && y.pBits && x.Pitch>=W*8 && y.Pitch>=W*8;
    unsigned diff=0, varied=0;
    if (ok) {
        for (int j=0; j<H; ++j) {
            auto p = static_cast<const uint8_t*>(x.pBits)+size_t(j)*x.Pitch;
            auto q = static_cast<const uint8_t*>(y.pBits)+size_t(j)*y.Pitch;
            for (int i=0; i<W; ++i) {
                diff += std::memcmp(p+8*i,q+8*i,8)!=0;
                varied += std::memcmp(p+8*i,x.pBits,8)!=0;
            }
        }
        __android_log_print(ANDROID_LOG_INFO,"FoldGate","frame=%u pixels=%d diff=%u varied=%u",
                            frame,W*H,diff,varied);
    }
    const bool released = !locked || SUCCEEDED(right.p->UnlockRect());
    return SUCCEEDED(left.p->UnlockRect()) && released && ok && !diff && varied;
}

struct Draw {
    IDirect3DDevice9 *d;
    uint32_t frame;
    uint32_t &hr;
    bool issued=false;
    void submit() {
        issued=true;
        hr=uint32_t(d->DrawPrimitive(D3DPT_TRIANGLESTRIP,0,2));
    }

    bool run() {
        using Mode = Submitter::Range;
        const auto mode=gpu.rangeMode.load();
        Pixel ps;
        Vertex vs;
        Base src;
        UINT size=0;
        if (mode==Mode::Off || FAILED(d->GetPixelShader(&ps.p)) || !ps.p ||
            FAILED(ps.p->GetFunction(nullptr,&size)) || size!=sizeof(src) ||
            FAILED(ps.p->GetFunction(src,&size)) || size!=sizeof(src) ||
            !gta4_sha256_matches(src,sizeof(src),before)) return true;
        gpu.postCheckFrame=0;
        Word v[134];
        size=0;
        Surface original, shadow, tmp;
        D3DVIEWPORT9 vp{};
        RECT sc{};
        int tile;
        if (FAILED(d->GetVertexShader(&vs.p)) || !vs.p ||
            FAILED(vs.p->GetFunction(nullptr,&size)) || size!=sizeof(v) ||
            FAILED(vs.p->GetFunction(v,&size)) || size!=sizeof(v) ||
            !gta4_sha256_matches(v,sizeof(v),vertex) ||
            !inputs(d,original,shadow,vp,sc,tile) || tile!=8) return false;
        if (mode==Mode::Stock) { submit(); return SUCCEEDED(HRESULT(hr)); }

        auto state=[&](D3DRENDERSTATETYPE key,DWORD value) {
            DWORD actual;
            return SUCCEEDED(d->GetRenderState(key,&actual)) && value==actual;
        };
        Tex atlas, old;
        Layout decl;
        Ref<IDirect3DVertexBuffer9> vb;
        UINT offset, stride, freq;
        if (!state(D3DRS_CULLMODE,D3DCULL_NONE) || !state(D3DRS_FILLMODE,D3DFILL_SOLID) ||
            !state(D3DRS_CLIPPLANEENABLE,0) || !state(D3DRS_SRGBWRITEENABLE,0) ||
            !state(D3DRS_MULTISAMPLEMASK,~0u) || FAILED(d->GetTexture(15,&atlas.p)) || !atlas.p ||
            FAILED(d->GetTexture(3,&old.p)) || FAILED(d->GetVertexDeclaration(&decl.p)) || !decl.p ||
            FAILED(d->GetStreamSource(0,&vb.p,&offset,&stride)) || !vb.p ||
            FAILED(d->GetStreamSourceFreq(0,&freq)) || freq!=1) return false;
        struct Param { D3DSAMPLERSTATETYPE key; DWORD value, saved=0; };
        Param params[]={{D3DSAMP_ADDRESSU,D3DTADDRESS_CLAMP},{D3DSAMP_ADDRESSV,D3DTADDRESS_CLAMP},
            {D3DSAMP_MINFILTER,D3DTEXF_POINT},{D3DSAMP_MAGFILTER,D3DTEXF_POINT},
            {D3DSAMP_MIPFILTER,D3DTEXF_NONE},{D3DSAMP_MAXMIPLEVEL,0},{D3DSAMP_SRGBTEXTURE,0}};
        for (auto &p:params) if (FAILED(d->GetSamplerState(3,p.key,&p.saved))) return false;
        const bool proof=mode==Mode::Proof;
        if (!gpu.maps || gpu.maps->owner!=d) {
            try {
                auto m=std::make_shared<Maps>();
                if (!m->create(d,src,proof)) return false;
                gpu.maps=std::move(m);
            } catch (const std::bad_alloc &) { return false; }
        }
        auto &m=*gpu.maps;
        Surface tags;
        DWORD mask=0;
        if (proof) {
            submit();
            auto clear=[&](Surface &s) {
                return SUCCEEDED(d->CreateRenderTarget(W,H,D3DFMT_A16B16G16R16F,D3DMULTISAMPLE_NONE,0,
                                                       FALSE,&s.p,nullptr)) && s.p &&
                    SUCCEEDED(d->ColorFill(s.p,nullptr,0));
            };
            if (FAILED(HRESULT(hr)) || FAILED(d->GetRenderState(D3DRS_COLORWRITEENABLE1,&mask)) ||
                !clear(tmp) || !clear(tags)) return false;
        }
        constexpr float triangle[][4]={{-2,2,.5f,1},{5,2,.5f,1},{-2,-5,.5f,1}};
        auto reduce=[&](unsigned i) {
            return SUCCEEDED(d->SetPixelShader(m.ps[i].p)) &&
                SUCCEEDED(d->DrawPrimitiveUP(D3DPT_TRIANGLELIST,1,triangle,sizeof(triangle[0])));
        };
        // RT0 resets both viewport and scissor in this DXVK. The caller has
        // validated depth/stencil off and full color writes. Leave DS bound.
        bool built=SUCCEEDED(d->SetRenderTarget(0,m.rt[0].p)) &&
            SUCCEEDED(d->SetVertexDeclaration(m.layout.p)) && SUCCEEDED(d->SetVertexShader(m.vs.p)) &&
            SUCCEEDED(d->SetSamplerState(15,D3DSAMP_MIPMAPLODBIAS,MAKEFOURCC('G','E','T','4'))) && reduce(0);
        // GET4 is sticky. A plain zero bias would leave the game in Fetch4 mode.
        bool ok=SUCCEEDED(d->SetSamplerState(15,D3DSAMP_MIPMAPLODBIAS,MAKEFOURCC('G','E','T','1')));
        ok &= SUCCEEDED(d->SetSamplerState(15,D3DSAMP_MIPMAPLODBIAS,0));
        built=built && ok && SUCCEEDED(d->SetRenderTarget(0,m.rt[1].p)) &&
            SUCCEEDED(d->SetTexture(15,m.tex[0].p)) && reduce(1);
        ok &= SUCCEEDED(d->SetTexture(15,atlas.p));
        ok &= SUCCEEDED(d->SetStreamSource(0,vb.p,offset,stride));
        ok &= SUCCEEDED(d->SetVertexDeclaration(decl.p));
        ok &= SUCCEEDED(d->SetVertexShader(vs.p));
        auto target=[&](IDirect3DSurface9 *rt) {
            bool bound=SUCCEEDED(d->SetRenderTarget(0,rt));
            bound &= SUCCEEDED(d->SetViewport(&vp));
            bound &= SUCCEEDED(d->SetScissorRect(&sc));
            return bound;
        };
        if (proof) built=built && ok && target(tmp.p);
        else ok &= target(original.p);
        bool draw=built && ok && SUCCEEDED(d->SetTexture(3,m.tex[1].p)) &&
            SUCCEEDED(d->SetPixelShader(m.light.p));
        for (auto &p:params) if (draw && p.saved!=p.value)
            draw=SUCCEEDED(d->SetSamplerState(3,p.key,p.value));
        // inputs() required RT1 to be unbound. Only the private replay may
        // touch it. Undo both setters even if the second one fails.
        const bool bindTags=proof && draw;
        if (bindTags) {
            draw=SUCCEEDED(d->SetRenderTarget(1,tags.p)) &&
                ((mask & 1u) || SUCCEEDED(d->SetRenderState(D3DRS_COLORWRITEENABLE1,1)));
        }
        if (draw) {
            if (proof) draw=SUCCEEDED(d->DrawPrimitive(D3DPT_TRIANGLESTRIP,0,2));
            else { submit(); draw=SUCCEEDED(HRESULT(hr)); }
        }
        if (bindTags) {
            ok &= SUCCEEDED(d->SetRenderTarget(1,nullptr));
            if (!(mask & 1u)) ok &= SUCCEEDED(d->SetRenderState(D3DRS_COLORWRITEENABLE1,mask));
        }
        for (auto &p:params) if (p.saved!=p.value)
            ok &= SUCCEEDED(d->SetSamplerState(3,p.key,p.saved));
        ok &= SUCCEEDED(d->SetTexture(3,old.p));
        ok &= SUCCEEDED(d->SetPixelShader(ps.p));
        if (proof) ok &= target(original.p);
        if (!ok) {
            // Never replay the guest draw into an uncertain framebuffer.
            __android_log_print(ANDROID_LOG_ERROR,"FoldGate","frame=%u restore_failed=1",frame);
            issued=true;
            hr=uint32_t(E_FAIL);
            return false;
        }
        if (!draw) return false;
        if (proof) {
            const bool active=decisions(d,tags,frame);
            const bool correct=compareMap(d,shadow,m.rt[1],frame);
            return compare(d,original,tmp,frame) && correct && active;
        }
        return true;
    }
};

inline bool apply(IDirect3DDevice9 *dev,uint32_t frame,uint32_t &hr) {
    Draw draw{dev,frame,hr};
    const bool admitted=gpu.comparePost(frame,[&] {
        const bool proof = gpu.rangeMode == Submitter::Range::Proof;
        if (!draw.run()) {
            const unsigned n = ++gpu.rangeMisses;
            if (proof || !(n & (n-1)))
                __android_log_print(ANDROID_LOG_ERROR,"FoldGate","frame=%u unverified=%u",frame,n);
        } else if (draw.issued) {
            if (proof)
                __android_log_print(ANDROID_LOG_INFO,"FoldGate","frame=%u verified=1",frame);
            else if (++gpu.rangeDraws == 1 || !(gpu.rangeDraws%512))
                __android_log_print(ANDROID_LOG_INFO,"FoldGate","frame=%u mode=%s draws=%u rejected=%u bypassed=%u",
                    frame,gpu.rangeMode == Submitter::Range::Live ? "on" : "stock",gpu.rangeDraws,
                    gpu.rangeMisses,gpu.rangeBypasses.load());
        }
        return true;
    });
    if (!admitted) {
        // No shader query while the gate is busy. Count unexamined strips
        // separately from known PS1 failures and let the bridge draw once.
        const unsigned n=++gpu.rangeBypasses;
        if (gpu.rangeMode == Submitter::Range::Proof || !(n & (n-1)))
            __android_log_print(ANDROID_LOG_INFO,"FoldGate","frame=%u bypassed=%u",frame,n);
    }
    return draw.issued;
}
} // namespace fold_batch::range
