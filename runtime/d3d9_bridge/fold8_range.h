#pragma once
#include <cmath>
#include <memory>

// Lab3 only. Observe the already submitted daylight draw on private surfaces.
// No image or shader data leaves this call.
namespace fold_batch::range {
using Word = uint32_t;
using Base = Word[1032];
using Trial = Word[746];
using Surface = Ref<IDirect3DSurface9>;
inline std::atomic<bool> fetch4{false};

// Keep the original instructions through the last addition of 12 comparisons.
// r4 is unused in this prefix. Export (centre u,v, light Z, 4*sum + cascade 1..4).
inline void rewrite(const Base &src, Trial &dst) {
    auto out = std::copy_n(src, 404, dst);
    auto emit = [&](std::initializer_list<Word> words) {
        out = std::copy(words.begin(), words.end(), out);
    };
    emit({0x03000009,0x80080004,0x80e40001,0xa0000003}); // dp4 r4.w, selector, ones
    out = std::copy(src+404, src+457, out);
    emit({0x02000001,0x80030004,0x80ee0000, 0x02000001,0x80040004,0x80aa0001});
    out = std::copy(src+457, src+720, out);
    for (int i = 0; i < 2; ++i) emit({0x03000002,0x80040000,0x80aa0000,0x80aa0000});
    emit({0x03000002,0x80080004,0x80ff0004,0x80aa0000, 0x02000001,0x800f0800,0x80e40004,0xffff});
}

struct Bounds { float lo = 65504, hi = -65504; };
struct Stats {
    unsigned pixels = 0, uniform = 0, hits = 0, errors = 0, groups = 0, full = 0;
};
constexpr int W = 2040, H = 1540, A = 4096, B = 1024;

// Shift by half a cell and combine four adjacent cells. Every eligible tap
// lies inside their union, including across cascade seams. At atlas edges fall back.
inline void build(Bounds *cells, int tile, const D3DLOCKED_RECT &atlas) {
    const int side = A/tile, rows = tile/4;
    for (int y = rows/2; y < B-rows/2; ++y) {
        auto line = static_cast<const uint8_t*>(atlas.pBits) + size_t(y)*atlas.Pitch;
        auto row = cells + ((y + rows/2)/rows)*side;
        for (int x = tile/2; x < A-tile/2; ++x) {
            __fp16 v;
            std::memcpy(&v, line+2*x, 2);
            auto &b = row[(x + tile/2)/tile];
            if (!std::isfinite(float(v))) b = {-65504,65504};
            else { b.lo = std::min(b.lo,float(v)); b.hi = std::max(b.hi,float(v)); }
        }
    }
}

inline bool analyze(uint32_t frame, int tile, const D3DLOCKED_RECT &atlas, const D3DLOCKED_RECT &screen) {
    if (!atlas.pBits || !screen.pBits || atlas.Pitch < A*2 || screen.Pitch < W*16) return false;
    const int side = A/tile;
    std::unique_ptr<Bounds[]> cells(new(std::nothrow) Bounds[side*side]);
    if (!cells) return false;
    build(cells.get(),tile,atlas);
    Stats section[4]{}, all{};
    unsigned bad = 0, pairs = 0, fullPairs = 0;
    for (int y = 0; y < H; y += 8) {
        bool previous = false;
        for (int x = 0; x < W; x += 8) {
            unsigned mask = 0, hits = 0;
            for (int j = y; j < std::min(y+8,H); ++j) {
                auto line = static_cast<const uint8_t*>(screen.pBits) + size_t(j)*screen.Pitch;
                for (int i = x; i < x+8; ++i) {
                    float v[4];
                    std::memcpy(v, line+16*i, sizeof(v));
                    if (!(v[3] >= 1 && v[3] <= 52) || int(v[3]) != v[3] ||
                        !std::isfinite(v[0]) || !std::isfinite(v[1]) || !std::isfinite(v[2])) {
                        ++bad;
                        continue;
                    }
                    const int code = int(v[3])-1, slice = code%4, sum = code/4;
                    mask |= 1u << slice;
                    int result = -1;
                    if (v[0] > 0 && v[0] < 1 && v[1] > 0 && v[1] < 1 && std::abs(v[2]) < 65000) {
                        const int u = int(v[0]*side), t = int(v[1]*side);
                        if (u && t && u+1 < side && t+1 < side) {
                            auto b = cells.get() + t*side + u;
                            if (v[2]-std::max({b[0].hi,b[1].hi,b[side].hi,b[side+1].hi}) > .00025f) result = 12;
                            if (v[2]-std::min({b[0].lo,b[1].lo,b[side].lo,b[side+1].lo}) < -.00025f) result = 0;
                        }
                    }
                    hits += result >= 0;
                    for (auto s : {&all,&section[slice]}) {
                        ++s->pixels;
                        s->uniform += sum == 0 || sum == 12;
                        s->hits += result >= 0;
                        s->errors += result >= 0 && result != sum;
                    }
                }
            }
            if (y+8 > H) continue;
            ++all.groups;
            all.full += hits == 64;
            for (int k = 0; k < 4; ++k) if (mask == (1u<<k)) {
                ++section[k].groups;
                section[k].full += hits == 64;
            }
            if ((x/8)%2) { ++pairs; fullPairs += previous && hits == 64; }
            previous = hits == 64;
        }
    }
    for (int k = 0; k < 5; ++k) {
        const Stats &s = k ? section[k-1] : all;
        __android_log_print(ANDROID_LOG_INFO,"FoldRange",
            "frame=%u tile=%dx%d section=%d pixels=%u uniform=%u hits=%u errors=%u groups=%u full=%u",
            frame,tile,tile/4,k,s.pixels,s.uniform,s.hits,s.errors,s.groups,s.full);
    }
    __android_log_print(ANDROID_LOG_INFO,"FoldRange","frame=%u pairs=%u fullPairs=%u bad=%u",
                        frame,pairs,fullPairs,bad);
    return !bad && !all.errors && all.pixels == W*H && all.uniform < all.pixels && all.hits;
}

inline bool read(IDirect3DDevice9 *dev, IDirect3DSurface9 *source, Surface &dst) {
    D3DSURFACE_DESC d{};
    return SUCCEEDED(source->GetDesc(&d)) &&
        SUCCEEDED(dev->CreateOffscreenPlainSurface(d.Width,d.Height,d.Format,D3DPOOL_SYSTEMMEM,&dst.p,nullptr)) &&
        dst.p && SUCCEEDED(dev->GetRenderTargetData(source,dst.p));
}

inline bool inputs(IDirect3DDevice9 *dev, Surface &original, Surface &shadow,
                   D3DVIEWPORT9 &vp, RECT &sc, int &tile) {
    Ref<IDirect3DBaseTexture9> texture;
    D3DSURFACE_DESC d{};
    auto state = [&](D3DRENDERSTATETYPE key, DWORD want) {
        DWORD v;
        return SUCCEEDED(dev->GetRenderState(key,&v)) && v == want;
    };
    auto sampler = [&](D3DSAMPLERSTATETYPE key, DWORD want) {
        DWORD v;
        return SUCCEEDED(dev->GetSamplerState(15,key,&v)) && v == want;
    };
    for (UINT n = 1; n < 4; ++n) {
        Surface other;
        const auto hr = dev->GetRenderTarget(n,&other.p);
        if (other.p || (FAILED(hr) && hr != D3DERR_NOTFOUND)) return false;
    }
    if (FAILED(dev->GetRenderTarget(0,&original.p)) || !original.p || FAILED(original.p->GetDesc(&d)) ||
        d.Width != W || d.Height != H || d.Format != D3DFMT_A16B16G16R16F || d.MultiSampleType ||
        FAILED(dev->GetViewport(&vp)) || vp.X || vp.Y || vp.Width != W || vp.Height != H ||
        FAILED(dev->GetScissorRect(&sc)) || (!state(D3DRS_SCISSORTESTENABLE,0) &&
            (sc.left || sc.top || sc.right != W || sc.bottom != H)) ||
        !state(D3DRS_ZENABLE,0) || !state(D3DRS_STENCILENABLE,0) || !state(D3DRS_COLORWRITEENABLE,15) ||
        !state(D3DRS_ALPHABLENDENABLE,0) || !state(D3DRS_ALPHATESTENABLE,0) ||
        FAILED(dev->GetTexture(15,&texture.p)) || !texture.p || texture.p->GetType()!=D3DRTYPE_TEXTURE ||
        texture.p->GetLevelCount()!=1 || fetch4 || !sampler(D3DSAMP_MINFILTER,D3DTEXF_POINT) ||
        !sampler(D3DSAMP_MAGFILTER,D3DTEXF_POINT) || !sampler(D3DSAMP_MAXMIPLEVEL,0) ||
        !sampler(D3DSAMP_MIPMAPLODBIAS,0) || !sampler(D3DSAMP_SRGBTEXTURE,0)) return false;

    // For this exact PS the extreme offsets at |c53.y|=1/512 are <7.70 and
    // <1.87 texels. Allow at least .06 texel margin even for the smaller tile.
    float c[4]{};
    if (FAILED(dev->GetPixelShaderConstantF(53,c,1)) ||
        !(std::abs(c[1]) > 0 && std::abs(c[1]) <= 1.f/512)) return false;
    tile = std::abs(c[1]) <= 1.f/1024 ? 8 : 16;
    if (FAILED(static_cast<IDirect3DTexture9*>(texture.p)->GetSurfaceLevel(0,&shadow.p)) || !shadow.p ||
        FAILED(shadow.p->GetDesc(&d)) || d.Width != A || d.Height != B || d.Format != D3DFMT_R16F ||
        d.MultiSampleType) return false;
    return true;
}

inline bool replay(IDirect3DDevice9 *dev, IDirect3DPixelShader9 *ps, const Trial &trial, uint32_t frame) {
    Surface original, shadow, tmp, atlas, screen;
    Ref<IDirect3DPixelShader9> probe;
    D3DVIEWPORT9 vp{};
    RECT sc{};
    int tile;
    if (!inputs(dev,original,shadow,vp,sc,tile) || !read(dev,shadow.p,atlas) ||
        FAILED(dev->CreatePixelShader(trial,&probe.p)) || !probe.p ||
        FAILED(dev->CreateRenderTarget(W,H,D3DFMT_A32B32G32R32F,D3DMULTISAMPLE_NONE,0,FALSE,&tmp.p,nullptr)) ||
        !tmp.p || FAILED(dev->ColorFill(tmp.p,nullptr,0)) || FAILED(dev->SetRenderTarget(0,tmp.p))) return false;

    const bool drawn = SUCCEEDED(dev->SetViewport(&vp)) && SUCCEEDED(dev->SetScissorRect(&sc)) &&
                       SUCCEEDED(dev->SetPixelShader(probe.p)) &&
                       SUCCEEDED(dev->DrawPrimitive(D3DPT_TRIANGLESTRIP,0,2));
    const auto shader = dev->SetPixelShader(ps);
    const auto rt = dev->SetRenderTarget(0,original.p);
    const auto viewport = dev->SetViewport(&vp);
    const auto scissor = dev->SetScissorRect(&sc);
    Ref<IDirect3DPixelShader9> restored;
    Surface back;
    if (!drawn || FAILED(shader) || FAILED(rt) || FAILED(viewport) || FAILED(scissor) ||
        FAILED(dev->GetPixelShader(&restored.p)) || restored.p != ps ||
        FAILED(dev->GetRenderTarget(0,&back.p)) || back.p != original.p ||
        !read(dev,tmp.p,screen)) return false;

    D3DLOCKED_RECT a{}, b{};
    if (FAILED(atlas.p->LockRect(&a,nullptr,D3DLOCK_READONLY))) return false;
    const bool locked = SUCCEEDED(screen.p->LockRect(&b,nullptr,D3DLOCK_READONLY));
    const bool ok = locked && analyze(frame,tile,a,b);
    const bool released = !locked || SUCCEEDED(screen.p->UnlockRect());
    return SUCCEEDED(atlas.p->UnlockRect()) && released && ok;
}

inline constexpr uint8_t before[32] = {239,135,167,69,228,32,162,120,13,136,113,113,125,118,122,101,188,118,201,40,100,117,183,200,32,152,95,160,194,151,196,190};
inline constexpr uint8_t vertex[32] = {159,187,190,188,167,54,16,235,26,240,131,136,119,64,74,210,167,0,113,214,177,125,250,122,73,87,1,71,41,253,201,106};

inline bool check(IDirect3DDevice9 *dev, uint32_t frame) {
    Ref<IDirect3DPixelShader9> ps;
    UINT size = 0;
    if (FAILED(dev->GetPixelShader(&ps.p)) || !ps.p || FAILED(ps.p->GetFunction(nullptr,&size)) ||
        size != sizeof(Base)) return true;
    static constexpr uint8_t after[32] = {204,140,245,244,170,78,45,19,148,204,19,135,137,21,184,29,170,73,77,148,73,131,196,102,129,201,153,5,112,29,138,111};
    Base src{};
    if (FAILED(ps.p->GetFunction(src,&size)) || size != sizeof(src)) return false;
    if (!gta4_sha256_matches(src,sizeof(src),before)) return true;
    gpu.postCheckFrame = 0; // one shot, including on failure
    Ref<IDirect3DVertexShader9> vs;
    Word vsCode[134];
    size = 0;
    if (FAILED(dev->GetVertexShader(&vs.p)) || !vs.p ||
        FAILED(vs.p->GetFunction(nullptr,&size)) || size != sizeof(vsCode) ||
        FAILED(vs.p->GetFunction(vsCode,&size)) || size != sizeof(vsCode) ||
        !gta4_sha256_matches(vsCode,sizeof(vsCode),vertex)) return false;
    Trial trial{};
    rewrite(src,trial);
    if (!gta4_sha256_matches(trial,sizeof(trial),after) || !replay(dev,ps.p,trial,frame)) return false;
    __android_log_print(ANDROID_LOG_INFO,"FoldRange","frame=%u verified=1",frame);
    return true;
}
} // namespace fold_batch::range
