#pragma once

// Include after fold8_trace.h in the Fold8 DXVK backend.
#include <d3d9.h>
#include <atomic>
#include <cstdint>
#include <cstring>
#include <initializer_list>
#include <memory>
#include <new>

namespace fold_trace {
namespace draw_detail {

// A new allocation may reuse an ID within this frame, including on another thread.
inline std::atomic<uint32_t> shader_generation{0};

inline uint32_t bits(float f) {
    uint32_t u;
    std::memcpy(&u, &f, sizeof(u));
    return u;
}

// Consume exactly the reference returned by a successful Get*.
inline uint32_t consume(IUnknown *object) {
    if (!object) return 0;
    const uint32_t token = id(object);
    object->Release();
    return token;
}

struct Surface {
    uint32_t token = 0;
    D3DSURFACE_DESC d{};
};

struct Signature {
    uint32_t token = 0, bytes = 0, lo = 0, hi = 0;
};

struct Snapshot {
    IDirect3DDevice9 *dev;
    uint32_t serial;
    uint32_t generation = shader_generation.load(std::memory_order_relaxed);
    uint32_t error = 0;
#ifdef GTA4_FOLD_ALPHA
    Signature lighting{}, vertex{};
#endif

    bool check(HRESULT result) {
        if (SUCCEEDED(result)) return true;
        if (!error) error = uint32_t(result);
        return false;
    }

    void emit(const char *name, std::initializer_list<uint32_t> values) {
        event(name, error, values);
        error = 0;
    }

    uint32_t rs(D3DRENDERSTATETYPE key) {
        DWORD value = 0;
        return check(dev->GetRenderState(key, &value)) ? value : 0;
    }

    Surface surface(unsigned slot) {
        Surface out;
        IDirect3DSurface9 *s = nullptr;
        const HRESULT result = slot == 4 ? dev->GetDepthStencilSurface(&s)
                                         : dev->GetRenderTarget(slot, &s);
        if (result != D3DERR_NOTFOUND && check(result) && s) {
            check(s->GetDesc(&out.d));
            out.token = consume(s);
        }
        return out;
    }

    void targets(unsigned first, const char *name) {
        constexpr D3DRENDERSTATETYPE masks[] = {D3DRS_COLORWRITEENABLE, D3DRS_COLORWRITEENABLE1,
                                                D3DRS_COLORWRITEENABLE2, D3DRS_COLORWRITEENABLE3};
        const Surface a = surface(first), b = surface(first + 1);
        emit(name, {
            a.token, a.d.Width, a.d.Height, uint32_t(a.d.Format), uint32_t(a.d.MultiSampleType),
            a.d.MultiSampleQuality, rs(masks[first]), a.d.Usage,
            b.token, b.d.Width, b.d.Height, uint32_t(b.d.Format), uint32_t(b.d.MultiSampleType),
            b.d.MultiSampleQuality, rs(masks[first + 1]), b.d.Usage});
    }

    uint32_t texture(unsigned slot) {
        IDirect3DBaseTexture9 *tex = nullptr;
        return check(dev->GetTexture(slot, &tex)) ? consume(tex) : 0;
    }

    template<typename T>
    Signature shader(T *object) {
        if (!object) return {};
        // Per shader type and thread. No retained COM reference or bytecode.
        struct Entry { uint32_t serial, generation; Signature sig; };
        static thread_local Entry cache[512]{};
        const uint32_t token = id(object);
        Entry &entry = cache[token % 512];
        if (entry.serial != serial || entry.generation != generation || entry.sig.token != token) {
            Signature sig{token};
            UINT size = 0;
            if (check(object->GetFunction(nullptr, &size)) && size) {
                const UINT capacity = size;
                std::unique_ptr<uint8_t[]> code(new (std::nothrow) uint8_t[capacity]);
                if (!code) {
                    check(E_OUTOFMEMORY);
                } else if (check(object->GetFunction(code.get(), &size)) &&
                           check(size == capacity ? S_OK : E_FAIL)) {
                    uint64_t hash = 14695981039346656037ull;
                    for (UINT i = 0; i < size; ++i)
                        hash = (hash ^ code[i]) * 1099511628211ull;
                    sig = {token, size, uint32_t(hash), uint32_t(hash >> 32)};
                }
            }
            object->Release();
            if (sig.bytes) entry = {serial, generation, sig};
            return sig;
        }
        object->Release();
        return entry.sig;
    }

    void shaders() {
        IDirect3DVertexShader9 *vs = nullptr;
        IDirect3DPixelShader9 *ps = nullptr;
        IDirect3DVertexDeclaration9 *decl = nullptr;
        IDirect3DIndexBuffer9 *ib = nullptr;
        const Signature v = check(dev->GetVertexShader(&vs)) ? shader(vs) : Signature{};
        const Signature p = check(dev->GetPixelShader(&ps)) ? shader(ps) : Signature{};
#ifdef GTA4_FOLD_ALPHA
        lighting = p;
        vertex = v;
#endif
        const uint32_t layout = check(dev->GetVertexDeclaration(&decl)) ? consume(decl) : 0;
        D3DINDEXBUFFER_DESC d{};
        uint32_t index = 0;
        if (check(dev->GetIndices(&ib)) && ib) {
            check(ib->GetDesc(&d));
            index = consume(ib);
        }
        constexpr unsigned base = D3DVERTEXTEXTURESAMPLER0;
        emit("state.shader", {v.token, v.bytes, v.lo, v.hi, p.token, p.bytes, p.lo, p.hi,
                              layout, index, d.Size, uint32_t(d.Format),
                              texture(base), texture(base + 1), texture(base + 2), texture(base + 3)});
    }

    void streams(unsigned first, const char *name) {
        struct Stream { uint32_t token; UINT offset, stride, freq; };
        Stream s[4]{};
        bool bound = false;
        for (unsigned i = 0; i < 4; ++i) {
            IDirect3DVertexBuffer9 *vb = nullptr;
            if (check(dev->GetStreamSource(first + i, &vb, &s[i].offset, &s[i].stride)) && vb) {
                s[i].token = consume(vb);
                bound = true;
            }
        }
        if (first && !bound && !error) return;
        for (unsigned i = 0; i < 4; ++i)
            check(dev->GetStreamSourceFreq(first + i, &s[i].freq));
        emit(name, {s[0].token, s[0].offset, s[0].stride, s[0].freq,
                    s[1].token, s[1].offset, s[1].stride, s[1].freq,
                    s[2].token, s[2].offset, s[2].stride, s[2].freq,
                    s[3].token, s[3].offset, s[3].stride, s[3].freq});
    }

    void record() {
        targets(0, "state.rt01");
        targets(2, "state.rt23");
        const Surface z = surface(4);
        emit("state.depth", {z.token, z.d.Width, z.d.Height, uint32_t(z.d.Format),
            uint32_t(z.d.MultiSampleType), z.d.MultiSampleQuality, rs(D3DRS_ZENABLE),
            rs(D3DRS_ZWRITEENABLE), rs(D3DRS_ZFUNC), rs(D3DRS_DEPTHBIAS), rs(D3DRS_SLOPESCALEDEPTHBIAS),
            rs(D3DRS_STENCILENABLE), rs(D3DRS_STENCILFUNC), rs(D3DRS_STENCILREF),
            rs(D3DRS_STENCILMASK), rs(D3DRS_STENCILWRITEMASK)});
        emit("state.test", {rs(D3DRS_STENCILFAIL), rs(D3DRS_STENCILZFAIL), rs(D3DRS_STENCILPASS),
            rs(D3DRS_TWOSIDEDSTENCILMODE), rs(D3DRS_CCW_STENCILFUNC), rs(D3DRS_CCW_STENCILFAIL),
            rs(D3DRS_CCW_STENCILZFAIL), rs(D3DRS_CCW_STENCILPASS), rs(D3DRS_ALPHATESTENABLE),
            rs(D3DRS_ALPHAFUNC), rs(D3DRS_ALPHAREF), rs(D3DRS_CULLMODE), rs(D3DRS_FILLMODE),
            rs(D3DRS_CLIPPING), rs(D3DRS_CLIPPLANEENABLE), rs(D3DRS_SRGBWRITEENABLE)});
        D3DVIEWPORT9 vp{};
        RECT r{};
        check(dev->GetViewport(&vp));
        check(dev->GetScissorRect(&r));
        emit("state.viewport", {vp.X, vp.Y, vp.Width, vp.Height, bits(vp.MinZ), bits(vp.MaxZ),
            rs(D3DRS_SCISSORTESTENABLE), uint32_t(r.left), uint32_t(r.top), uint32_t(r.right),
            uint32_t(r.bottom), rs(D3DRS_ALPHABLENDENABLE), rs(D3DRS_SRCBLEND), rs(D3DRS_DESTBLEND),
            rs(D3DRS_BLENDOP), rs(D3DRS_MULTISAMPLEMASK)});
        shaders();
        emit("state.tex", {texture(0), texture(1), texture(2), texture(3), texture(4), texture(5),
            texture(6), texture(7), texture(8), texture(9), texture(10), texture(11), texture(12),
            texture(13), texture(14), texture(15)});
        streams(0, "state.vb0");
        streams(4, "state.vb4");
        streams(8, "state.vb8");
        streams(12, "state.vb12");
    }
};
} // namespace draw_detail

inline void draw(IDirect3DDevice9 *dev, const char *op, uint32_t hr,
                 std::initializer_list<uint32_t> args) {
    if (!active()) return;
    event(op, hr, args);
    if (!dev) {
        event("state.missing", uint32_t(D3DERR_INVALIDCALL), {});
        return;
    }
    draw_detail::Snapshot snap{dev, frame()};
    snap.record();
#ifdef GTA4_FOLD_ALPHA
    const auto &p = snap.lighting;
    const auto &v = snap.vertex;
    if (!hr && fold_alpha::session.measurePositions() && args.size()==7 &&
        !std::strcmp(op,"dev_draw_indexed_primitive") &&
        v.bytes==448 && ((uint64_t(v.hi)<<32)|v.lo)==0xc9880dc0d7d68030ULL &&
        p.bytes==156 && ((uint64_t(p.hi)<<32)|p.lo)==0x3b27af987d770fcaULL)
        fold_alpha::shadowPositions(dev,args.begin());
    if (!hr && fold_alpha::session.active() && args.size() == 7 &&
        !std::strcmp(op, "dev_draw_indexed_primitive") &&
        fold_alpha::material(p.bytes, (uint64_t(p.hi) << 32) | p.lo))
        fold_alpha::capture(dev, args.begin());
#endif
}
} // namespace fold_trace
