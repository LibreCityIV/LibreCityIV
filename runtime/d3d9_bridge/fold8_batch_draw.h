#pragma once
#include <time.h>

// Called only on the rendering thread with a confirmed single-stream
// TRIANGLELIST pass. Cache keys own no input references; pending draws do.
namespace fold_batch {
// Optional, one complete B frame at a time. A phase transition shares one
// clock read between adjacent spans; no nested or overlapping intervals.
struct BatchCpu {
    uint64_t admit = 0, sources = 0, pack = 0, upload = 0, send = 0;
    uint32_t reads = 0, single = 0, rejected = 0, unpacked = 0, noUpload = 0, noBind = 0;
    bool invalid = false;

    uint64_t now() {
        timespec t{};
        ++reads;
        if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t)) invalid = true;
        return uint64_t(t.tv_sec) * 1000000000 + t.tv_nsec;
    }

    struct Span {
        using Field = uint64_t BatchCpu::*;
        BatchCpu *cpu;
        Field field;
        uint64_t start;
        Span(BatchCpu *c, Field f) : cpu(c), field(f), start(c ? c->now() : 0) {}
        void next(Field f) {
            if (!cpu) return;
            uint64_t end = cpu->now();
            if (end < start) cpu->invalid = true;
            else cpu->*field += end - start;
            start = end;
            field = f;
        }
        ~Span() { next(nullptr); }
    };
};

struct Upload {
    Ref<IDirect3DVertexBuffer9> vb;
    Ref<IDirect3DIndexBuffer9> ib;
    template<class Buffer> static bool copy(Buffer *buffer, const void *src, UINT bytes) {
        void *dst = nullptr;
        if (FAILED(buffer->Lock(0, bytes, &dst, 0))) return false;
        if (dst) std::memcpy(dst, src, bytes);
        return SUCCEEDED(buffer->Unlock()) && dst;
    }
    bool prepare(IDirect3DDevice9 *dev, const Packed &p) {
        const UINT v = 36 * p.vertexCount, i = 2 * p.indexCount;
        return SUCCEEDED(dev->CreateVertexBuffer(v, D3DUSAGE_WRITEONLY, 0, D3DPOOL_DEFAULT,
                                                 &vb.p, nullptr)) && vb.p &&
               SUCCEEDED(dev->CreateIndexBuffer(i, D3DUSAGE_WRITEONLY, D3DFMT_INDEX16,
                                                D3DPOOL_DEFAULT, &ib.p, nullptr)) && ib.p &&
               copy(vb.p, p.vertices.get(), v) && copy(ib.p, p.indices.get(), i);
    }
};
struct Sources {
    Ref<IDirect3DVertexBuffer9> vb;
    Ref<IDirect3DIndexBuffer9> ib;
    UINT offset = 0, stride = 0;
    bool read(IDirect3DDevice9 *dev) {
        return SUCCEEDED(dev->GetStreamSource(0, &vb.p, &offset, &stride)) &&
               SUCCEEDED(dev->GetIndices(&ib.p));
    }
    HRESULT bind(IDirect3DDevice9 *dev) const {
        const HRESULT v = dev->SetStreamSource(0, vb.p, offset, stride);
        const HRESULT i = dev->SetIndices(ib.p); // attempt both even on restore failure
        return FAILED(v) ? v : i;
    }
    void release() {
        if (vb.p) vb.p->Release();
        if (ib.p) ib.p->Release();
        vb.p = nullptr;
        ib.p = nullptr;
    }
};

struct DrawQueue {
    struct Item {
        Sources src;
        UINT vertices, triangles;
    };
    Item items[64]{};
    UINT count = 0, vertices = 0, triangles = 0;
    const void *layout = nullptr;
    bool fits(UINT v, UINT t) const {
        return count < 64 && v && v <= 65536 - vertices && t && t <= (16u<<20)/6 - triangles;
    }
    bool add(IDirect3DDevice9 *dev, const void *decl, UINT v, UINT t,
             IDirect3DVertexBuffer9 *vb = nullptr, IDirect3DIndexBuffer9 *ib = nullptr,
             Sources *pending = nullptr) {
        if (!fits(v, t) || !decl || (count && decl != layout)) return false;
        Item &item = items[count];
        if (pending && pending->vb.p && pending->ib.p) {
            std::swap(item.src.vb.p, pending->vb.p);
            std::swap(item.src.ib.p, pending->ib.p);
            item.src.offset = 0;
            item.src.stride = 36;
        } else if (vb && ib) {
            // Both setters just succeeded. Avoid two redundant device
            // queries, but keep the exact same ownership as Get*.
            vb->AddRef();
            ib->AddRef();
            item.src.vb.p = vb;
            item.src.ib.p = ib;
            item.src.offset = 0;
            item.src.stride = 36;
        } else if (!item.src.read(dev) || !item.src.vb.p || !item.src.ib.p ||
            item.src.offset || item.src.stride != 36) {
            item.src.release();
            return false;
        }
        layout = decl;
        item.vertices = v;
        item.triangles = t;
        vertices += v;
        triangles += t;
        ++count;
        return true;
    }
    void clear() {
        while (count) items[--count].src.release();
        vertices = triangles = 0;
        layout = nullptr;
    }
    // Call with the resource cache locked. A rejected item invalidates the
    // entire candidate, including any independently packable suffix.
    const Packed *resolve(Cache &cache, bool measure = false, BatchCpu *cpu = nullptr) const {
        if (count < 2) return nullptr;
        // Keep any recorder run separate. add() already checked one layout
        // and the aggregate limits. Reuse the locked cache's source slots
        // so a rejection never builds a partial key or touches packed data.
        if (!cache.current.parts.empty()) cache.finish();
        BatchCpu::Span span(cpu, &BatchCpu::sources);
        const auto layoutId = cache.layoutId(layout);
        bool valid = true;
        for (UINT n = 0; n < count; ++n) {
            const Item &item = items[n];
            if (!cache.validate(layoutId, item.src.vb.p, item.src.ib.p,
                                item.vertices, item.triangles, cache.sources[n]))
                valid = false; // Continue to count every missing or invalid input.
        }
        if (!valid) {
            if (cpu) ++cpu->rejected;
            return nullptr;
        }
        span.next(&BatchCpu::pack);
        for (UINT n = 0; n < count; ++n)
            cache.append(layoutId, items[n].vertices, items[n].triangles);
        const Packed *p = cache.finish(measure);
        if (p && p->vertexCount == vertices && p->indexCount == 3 * triangles) return p;
        if (cpu) ++cpu->unpacked;
        return nullptr;
    }
    HRESULT send(IDirect3DDevice9 *dev, const Packed *packed, bool &merged, bool lastBound = false,
                 BatchCpu *cpu = nullptr) const {
        merged = false;
        if (!count) return D3D_OK;
        BatchCpu::Span span(cpu, &BatchCpu::send);
        if (cpu && count == 1) ++cpu->single;
        Sources queried;
        if (!lastBound && !queried.read(dev)) return D3DERR_INVALIDCALL;
        const auto &saved = lastBound ? items[count-1].src : queried;
        if (count == 1 && saved.vb.p == items[0].src.vb.p && saved.ib.p == items[0].src.ib.p &&
            !saved.offset && saved.stride == 36)
            return dev->DrawIndexedPrimitive(D3DPT_TRIANGLELIST, 0, 0, vertices, 0, triangles);
        if (packed && !packed->upload) {
            span.next(&BatchCpu::upload);
            std::shared_ptr<Upload> candidate(new (std::nothrow) Upload);
            if (candidate && candidate->prepare(dev, *packed)) packed->upload = std::move(candidate);
            span.next(&BatchCpu::send);
        }
        HRESULT hr = D3D_OK;
        if (packed && packed->upload &&
            SUCCEEDED(dev->SetStreamSource(0, packed->upload->vb.p, 0, 36)) &&
            SUCCEEDED(dev->SetIndices(packed->upload->ib.p))) {
            // Once submitted, a failed HRESULT must never trigger replay.
            hr = dev->DrawIndexedPrimitive(D3DPT_TRIANGLELIST, 0, 0, vertices, 0, triangles);
            merged = SUCCEEDED(hr);
        } else {
            if (cpu && packed) {
                if (!packed->upload) ++cpu->noUpload;
                else ++cpu->noBind;
            }
            for (UINT n = 0; n < count && SUCCEEDED(hr); ++n) {
                const Item &item = items[n];
                hr = item.src.bind(dev);
                if (SUCCEEDED(hr))
                    hr = dev->DrawIndexedPrimitive(D3DPT_TRIANGLELIST, 0, 0, item.vertices, 0, item.triangles);
            }
        }
        const HRESULT restored = saved.bind(dev);
        return FAILED(hr) ? hr : restored;
    }
};
} // namespace fold_batch
