#pragma once
// Host-only D3D9 subset. The queue, upload, COM reference wrapper and cache
// are the same headers as in dxvk_backend.cpp.
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <vector>

using UINT = uint32_t;
using HRESULT = int32_t;
constexpr HRESULT D3D_OK = 0, D3DERR_INVALIDCALL = -1, fault = -2;
constexpr bool FAILED(HRESULT hr) { return hr < 0; }
constexpr bool SUCCEEDED(HRESULT hr) { return hr >= 0; }
constexpr UINT D3DPT_TRIANGLELIST = 4, D3DUSAGE_WRITEONLY = 8, D3DPOOL_DEFAULT = 0;
constexpr UINT D3DFMT_INDEX16 = 101, D3DFMT_R32F = 114;

// Pass inspection uses the same getter/refcount contract as the bridge.
struct D3DSURFACE_DESC { UINT Width, Height, Format, MultiSampleType; };
struct IDirect3DSurface9 {
    D3DSURFACE_DESC desc;
    UINT refs = 1;
    void Release() { assert(refs > 1); --refs; }
    HRESULT GetDesc(D3DSURFACE_DESC *out) { *out = desc; return D3D_OK; }
};
struct IDirect3DVertexDeclaration9 {
    UINT refs = 1;
    void Release() { assert(refs > 1); --refs; }
};
struct IDirect3DVertexShader9 {
    UINT length;
    uint64_t digest;
    UINT refs = 1;
    void Release() { assert(refs > 1); --refs; }
};
// Captures keep signatures only. batch.cpp tests GetFunction and the hash.
namespace fold_batch {
inline bool matches(IDirect3DVertexShader9 *shader, UINT length, uint64_t digest) {
    return shader && shader->length == length && shader->digest == digest;
}
}
using IDirect3DPixelShader9 = IDirect3DVertexShader9;
namespace fold_trace { inline uint64_t now() { return 0; } }

enum Op { GetV, GetI, CreateV, CreateI, LockV, LockI, NullV, NullI, UnlockV, UnlockI,
          BindV, BindI, Draw, GetVS, GetPS, GetDecl, GetFreq, GetExtra, GetState, None };
struct Probe {
    UINT calls[None]{}, live = 0;
    Op fail = None;
    UINT occurrence = 1;
    bool hit(Op op) {
        ++calls[op];
        return op == fail && calls[op] == occurrence;
    }
    ~Probe() {
        assert(!live);
        assert(fail == None || calls[fail] >= occurrence);
    }
};

template<bool Vertex> struct Buffer {
    Probe &probe;
    UINT id, refs = 1;
    std::vector<uint8_t> bytes;
    bool locked = false;
    Buffer(Probe &p, UINT name, UINT size) : probe(p), id(name), bytes(size) { ++probe.live; }
    void AddRef() { ++refs; }
    void Release() {
        assert(refs && !locked);
        if (!--refs) { --probe.live; delete this; }
    }
    HRESULT Lock(UINT offset, UINT length, void **out, UINT flags) {
        assert(!locked && !offset && length == bytes.size() && !flags);
        if (probe.hit(Vertex ? LockV : LockI)) return fault;
        locked = true;
        *out = probe.hit(Vertex ? NullV : NullI) ? nullptr : bytes.data();
        return D3D_OK;
    }
    HRESULT Unlock() {
        assert(locked);
        locked = false;
        return probe.hit(Vertex ? UnlockV : UnlockI) ? fault : D3D_OK;
    }
};
using IDirect3DVertexBuffer9 = Buffer<true>;
using IDirect3DIndexBuffer9 = Buffer<false>;
struct Call {
    UINT vb, ib, vertices, triangles;
    int base = 0;
    bool clone = false;
    bool operator==(const Call &) const = default;
};
constexpr UINT packedID = 10, savedID = 11;
struct IDirect3DDevice9 {
    UINT refs = 1;
    IDirect3DSurface9 rt{{1024, 1024, D3DFMT_R32F, 0}}, ds{{1024, 1024, 0x5a544e49, 0}};
    bool extraRT = false, clone = false, replay = false;
    IDirect3DVertexDeclaration9 declaration;
    IDirect3DVertexDeclaration9 *layout = &declaration;
    IDirect3DVertexShader9 vs{448, 0xc9880dc0d7d68030ull};
    IDirect3DPixelShader9 ps{156, 0x3b27af987d770fcaull};
    UINT states[11] = {1,1,4,0,0,0,0,0,0,3,2}, frequency = 1;
    void AddRef() { ++refs; }
    void Release() { assert(refs > 1); --refs; }
    HRESULT GetRenderTarget(UINT, IDirect3DSurface9 **);
    HRESULT GetBackBuffer(UINT, UINT, UINT, IDirect3DSurface9 **);
    HRESULT GetDepthStencilSurface(IDirect3DSurface9 **);
    HRESULT GetRenderState(UINT, UINT *);
    HRESULT DrawPrimitive(UINT, UINT, UINT);
    HRESULT GetVertexShader(IDirect3DVertexShader9 **out) {
        if (probe.hit(GetVS)) return fault;
        ++vs.refs;
        *out = &vs;
        return D3D_OK;
    }
    HRESULT GetPixelShader(IDirect3DPixelShader9 **out) {
        if (probe.hit(GetPS)) return fault;
        ++ps.refs;
        *out = &ps;
        return D3D_OK;
    }
    HRESULT GetVertexDeclaration(IDirect3DVertexDeclaration9 **out) {
        if (probe.hit(GetDecl)) return fault;
        if (layout) ++layout->refs;
        *out = layout;
        return D3D_OK;
    }
    HRESULT GetStreamSourceFreq(UINT stream, UINT *out) {
        assert(stream == 0);
        if (probe.hit(GetFreq)) return fault;
        *out = frequency;
        return D3D_OK;
    }

    Probe probe;
    IDirect3DVertexBuffer9 *vb = nullptr, *extraVB = nullptr;
    IDirect3DIndexBuffer9 *ib = nullptr;
    UINT offset = 0, stride = 0;
    std::vector<Call> draws;
    ~IDirect3DDevice9() {
        assert(refs == 1 && rt.refs == 1 && ds.refs == 1);
        assert(vs.refs == 1 && ps.refs == 1 && declaration.refs == 1);
        if (vb) vb->Release();
        if (extraVB) extraVB->Release();
        if (ib) ib->Release();
    }
    HRESULT GetStreamSource(UINT stream, IDirect3DVertexBuffer9 **out, UINT *off, UINT *step) {
        if (stream) {
            assert(stream < 16);
            if (probe.hit(GetExtra)) return fault;
            *out = stream == 1 ? extraVB : nullptr;
            if (*out) (*out)->AddRef();
            *off = *step = 0;
            return D3D_OK;
        }
        if (probe.hit(GetV)) return fault;
        if (vb) vb->AddRef();
        *out = vb; *off = offset; *step = stride;
        return D3D_OK;
    }
    HRESULT GetIndices(IDirect3DIndexBuffer9 **out) {
        if (probe.hit(GetI)) return fault;
        if (ib) ib->AddRef();
        *out = ib;
        return D3D_OK;
    }
    HRESULT SetStreamSource(UINT stream, IDirect3DVertexBuffer9 *src, UINT off, UINT step) {
        assert(stream <= 1);
        if (probe.hit(BindV)) return fault;
        auto &slot = stream ? extraVB : vb;
        if (src) src->AddRef();
        if (slot) slot->Release();
        slot = src;
        if (!stream) { offset = off; stride = step; }
        return D3D_OK;
    }
    HRESULT SetIndices(IDirect3DIndexBuffer9 *src) {
        if (probe.hit(BindI)) return fault;
        if (src) src->AddRef();
        if (ib) ib->Release();
        ib = src;
        return D3D_OK;
    }
    HRESULT CreateVertexBuffer(UINT size, UINT usage, UINT fvf, UINT pool,
                               IDirect3DVertexBuffer9 **out, void *shared) {
        assert(size && usage == D3DUSAGE_WRITEONLY && !fvf && pool == D3DPOOL_DEFAULT && !shared);
        if (probe.hit(CreateV)) return fault;
        *out = new IDirect3DVertexBuffer9(probe, packedID, size);
        return D3D_OK;
    }
    HRESULT CreateIndexBuffer(UINT size, UINT usage, UINT format, UINT pool,
                              IDirect3DIndexBuffer9 **out, void *shared) {
        assert(size && usage == D3DUSAGE_WRITEONLY && format == D3DFMT_INDEX16 &&
               pool == D3DPOOL_DEFAULT && !shared);
        if (probe.hit(CreateI)) return fault;
        *out = new IDirect3DIndexBuffer9(probe, packedID, size);
        return D3D_OK;
    }
    HRESULT DrawIndexedPrimitive(UINT mode, int base, UINT min, UINT vertices, UINT start, UINT tris) {
        assert(mode == D3DPT_TRIANGLELIST && !min && !start);
        assert(replay || (!offset && stride == 36));
        assert(vb && ib && !vb->locked && !ib->locked);
        draws.push_back({vb->id, ib->id, vertices, tris, base, clone}); // Count failed submissions too.
        return probe.hit(Draw) ? fault : D3D_OK;
    }
};

#include "fold8_batch_dxvk.h"
#include "fold8_batch_draw.h"
using namespace fold_batch;

static const std::vector<Call> originals{{1,1,3,1}, {2,2,4,2}, {3,3,3,1}};
static const std::vector<Call> combined{{packedID,packedID,10,4}};
struct Scene {
    IDirect3DDevice9 dev;
    Cache cache;
    DrawQueue queue;
    bool merged = true;
    static constexpr UINT declaration = 7;

    // Drop the creator's references immediately. Only the device and queue
    // keep the input buffers alive across subsequent changes of binding.
    void select(UINT id, UINT offset = 0, UINT stride = 36) {
        auto *v = new IDirect3DVertexBuffer9(dev.probe, id, 4*36);
        auto *i = new IDirect3DIndexBuffer9(dev.probe, id, 12);
        assert(!dev.SetStreamSource(0, v, offset, stride) && !dev.SetIndices(i));
        v->Release(); i->Release();
    }
    void publish(UINT name, Kind kind, const void *ptr, const void *bytes, UINT length) {
        cache.create(name, ptr, kind, length);
        cache.lock(name, true);
        cache.upload(name, bytes, length);
        cache.unlock(name, true);
    }
    void populate() {
        cache.create(declaration, &dev.declaration, Kind::Layout, 0);
        for (auto call : originals) {
            select(call.vb);
            std::vector<uint8_t> v(4*36, uint8_t(call.vb));
            const uint16_t i[] = {2,0,1,3,1,2};
            publish(call.vb, Kind::Vertex, dev.vb, v.data(), v.size());
            publish(call.ib + 3, Kind::Index, dev.ib, i, sizeof(i));
            assert(queue.add(&dev, &dev.declaration, call.vertices, call.triangles));
        }
        select(savedID, 12, 52); // External binding may already have changed at flush.
        for (auto &n : dev.probe.calls) n = 0;
    }
    void restored() const {
        assert(dev.vb->id == savedID && dev.ib->id == savedID && dev.offset == 12 && dev.stride == 52);
        assert(dev.vb->refs == 1 && dev.ib->refs == 1);
    }
};
