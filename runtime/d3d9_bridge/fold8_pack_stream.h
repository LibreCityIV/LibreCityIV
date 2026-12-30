#pragma once
#include "fold8_pack_sources.h"

// Used only for private replays. Every source binding comes from the
// just-applied state block. The index buffer and draw arguments stay intact.
namespace fold_batch {
class PackStream {
    struct Slot {
        Ref<IDirect3DVertexBuffer9> buffer;
        UINT vertices = 0;
    };
    std::unordered_map<uint64_t, Slot> slots;
    Ref<IDirect3DVertexDeclaration9> declaration;
    std::mutex &guard;
    static constexpr UINT uploadLimit = 16u << 20;
public:
    PackSources<> sources;
    struct Counts {
        UINT candidates = 0, stride36 = 0, bound = 0, triangles = 0, vertices = 0;
        UINT made = 0, bytes = 0, grown = 0;
    } stats;
    explicit PackStream(std::mutex &lock): guard(lock) {}
    void reset() {
        slots.clear();
        if (declaration.p) declaration.p->Release();
        declaration.p = nullptr;
        stats = {};
    }

    bool bind(IDirect3DDevice9 *d, UINT vertices, UINT triangles) {
        if (!vertices || !triangles || !shadowShaders(d)) return true;
        ++stats.candidates;
        if (!singleStream(d)) return true;
        PackSources<>::Stream copy;
        IDirect3DIndexBuffer9 *original = nullptr;
        fold_alpha::positions(d, [&](const fold_alpha::Position &p) {
            if (p.reasons || p.offset || p.stride != 36 || p.type != D3DDECLTYPE_FLOAT3) return;
            ++stats.stride36;
            original = p.ib;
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
        if (slot.vertices < vertices) {
            const UINT bytes = vertices * 12;
            Ref<IDirect3DVertexBuffer9> buffer;
            if (bytes > uploadLimit - stats.bytes ||
                FAILED(d->CreateVertexBuffer(bytes, D3DUSAGE_WRITEONLY, 0, D3DPOOL_DEFAULT,
                                             &buffer.p, nullptr)) || !buffer.p) return false;
            void *mapping = nullptr;
            if (FAILED(buffer.p->Lock(0, bytes, &mapping, 0))) return false;
            if (mapping) std::memcpy(mapping, copy.bytes.get(), bytes);
            if (FAILED(buffer.p->Unlock()) || !mapping) return false;
            if (slot.buffer.p) {
                ++stats.grown;
                slot.buffer.p->Release();
            }
            slot.buffer.p = buffer.p;
            buffer.p = nullptr;
            slot.vertices = vertices;
            ++stats.made;
            stats.bytes += bytes;
        }
        Ref<IDirect3DVertexBuffer9> vb;
        Ref<IDirect3DIndexBuffer9> ib;
        Ref<IDirect3DVertexDeclaration9> decl;
        UINT offset = ~0u, stride = 0;
        if (FAILED(d->SetVertexDeclaration(declaration.p)) ||
            FAILED(d->SetStreamSource(0, slot.buffer.p, 0, 12)) ||
            FAILED(d->GetVertexDeclaration(&decl.p)) || decl.p != declaration.p ||
            FAILED(d->GetStreamSource(0, &vb.p, &offset, &stride)) ||
            vb.p != slot.buffer.p || offset || stride != 12 ||
            FAILED(d->GetIndices(&ib.p)) || ib.p != original) return false;
        ++stats.bound;
        stats.triangles += triangles;
        stats.vertices += vertices;
        return true;
    }
};
} // namespace fold_batch
