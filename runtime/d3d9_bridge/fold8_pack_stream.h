#pragma once
#include "fold8_pack_sources.h"

// Replay and timed trials use the same eligibility and upload. Bindings
// captured during prepare are valid only for the current gated call.
// The index buffer and draw arguments stay intact.
namespace fold_batch {
class PackStream {
    struct Slot {
        Ref<IDirect3DVertexBuffer9> buffer;
        UINT vertices = 0, touched = 0;
        std::weak_ptr<const uint8_t[]> source;
    };
    std::unordered_map<uint64_t, Slot> slots;
    Ref<IDirect3DVertexDeclaration9> declaration;
    std::mutex &guard;
    static constexpr UINT uploadLimit = 16u << 20;
public:
    UINT resident = 0, peak = 0, stamp = 0;
    PackSources<> sources;
    struct Counts {
        UINT candidates = 0, stride36 = 0, bound = 0, triangles = 0, vertices = 0;
        UINT made = 0, bytes = 0, grown = 0, capped = 0, ready = 0, evicted = 0;
    } stats;
    explicit PackStream(std::mutex &lock): guard(lock) {}
    void reset() {
        slots.clear();
        if (declaration.p) declaration.p->Release();
        declaration.p = nullptr;
        stats = {};
        resident = peak = stamp = 0;
    }
    void advance() {
        stats = {};
        if (++stamp % 18) return;
        for (auto it = slots.begin(); it != slots.end();) {
            const Slot &slot = it->second;
            if (stamp - slot.touched > 36 || slot.source.expired()) {
                resident -= slot.vertices * 12;
                it = slots.erase(it);
                ++stats.evicted;
            } else ++it;
        }
    }
    struct Prepared {
        Ref<IDirect3DVertexBuffer9> vertex;
        Ref<IDirect3DVertexDeclaration9> layout;
        IDirect3DIndexBuffer9 *original = nullptr;
        IDirect3DVertexBuffer9 *packed = nullptr;
    };

    bool prepare(IDirect3DDevice9 *d, UINT vertices, UINT triangles, Prepared &now, bool proof) {
        ++stats.candidates;
        if (proof && !singleStream(d)) return true;
        PackSources<>::Stream copy;
        fold_alpha::positions(d, [&](const fold_alpha::Position &p) {
            if (p.reasons || p.offset || p.stride != 36 || p.type != D3DDECLTYPE_FLOAT3) return;
            ++stats.stride36;
            now.original = p.ib;
            now.vertex.p = p.vb;
            now.layout.p = p.decl;
            p.vb->AddRef();
            p.decl->AddRef();
            std::lock_guard lock(guard);
            copy = sources.resolve(p.vb, p.ib, vertices, triangles);
        });
        if (!copy.bytes) return true;
        if (!declaration.p) {
            const D3DVERTEXELEMENT9 xyz[] = {
                {0, 0, D3DDECLTYPE_FLOAT3, D3DDECLMETHOD_DEFAULT, D3DDECLUSAGE_POSITION, 0},
                {0xff, 0, D3DDECLTYPE_UNUSED, 0, 0, 0}
            };
            if (FAILED(d->CreateVertexDeclaration(xyz, &declaration.p)) || !declaration.p) return false;
        }
        auto &slot = slots[copy.generation];
        slot.touched = stamp;
        slot.source = copy.bytes;
        if (slot.vertices < vertices) {
            const UINT bytes = vertices * 12;
            Ref<IDirect3DVertexBuffer9> buffer;
            if (bytes > uploadLimit - resident || bytes > uploadLimit - stats.bytes) {
                ++stats.capped;
                return !proof;
            }
            if (FAILED(d->CreateVertexBuffer(bytes, D3DUSAGE_WRITEONLY, 0, D3DPOOL_DEFAULT,
                                             &buffer.p, nullptr)) || !buffer.p) return false;
            void *mapping = nullptr;
            if (FAILED(buffer.p->Lock(0, bytes, &mapping, 0))) return false;
            if (mapping) std::memcpy(mapping, copy.bytes.get(), bytes);
            if (FAILED(buffer.p->Unlock()) || !mapping) return false;
            if (slot.buffer.p) {
                ++stats.grown;
                resident -= slot.vertices * 12;
                slot.buffer.p->Release();
            }
            slot.buffer.p = buffer.p;
            buffer.p = nullptr;
            slot.vertices = vertices;
            ++stats.made;
            stats.bytes += bytes;
            resident += bytes;
            peak = std::max(peak, resident);
        }
        now.packed = slot.buffer.p;
        ++stats.ready;
        stats.triangles += triangles;
        stats.vertices += vertices;
        return true;
    }

    bool apply(IDirect3DDevice9 *d, Prepared &now) {
        return SUCCEEDED(d->SetVertexDeclaration(declaration.p)) &&
               SUCCEEDED(d->SetStreamSource(0, now.packed, 0, 12));
    }
    static bool restore(IDirect3DDevice9 *d, Prepared &now) {
        const auto hr = d->SetStreamSource(0, now.vertex.p, 0, 36);
        return SUCCEEDED(d->SetVertexDeclaration(now.layout.p)) && SUCCEEDED(hr);
    }
    bool bind(IDirect3DDevice9 *d, UINT vertices, UINT triangles) {
        if (!vertices || !triangles || !shadowShaders(d)) return true;
        Prepared now;
        if (!prepare(d, vertices, triangles, now, true)) return false;
        if (!now.packed) return true;
        Ref<IDirect3DVertexBuffer9> vb;
        Ref<IDirect3DIndexBuffer9> ib;
        Ref<IDirect3DVertexDeclaration9> decl;
        UINT offset = ~0u, stride = 0;
        if (!apply(d, now) ||
            FAILED(d->GetVertexDeclaration(&decl.p)) || decl.p != declaration.p ||
            FAILED(d->GetStreamSource(0, &vb.p, &offset, &stride)) ||
            vb.p != now.packed || offset || stride != 12 ||
            FAILED(d->GetIndices(&ib.p)) || ib.p != now.original) return false;
        ++stats.bound;
        return true;
    }
};
} // namespace fold_batch
