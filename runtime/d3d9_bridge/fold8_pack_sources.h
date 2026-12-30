#pragma once

// Private shadow diagnostic. Own only the XYZ prefix and a running index
// maximum, never a game mapping. The submitter serializes resource access.
// Resolve returns a short-lived snapshot so no COM call takes a registry lock.
#include "fold8_batch.h"
#include <algorithm>
#include <limits>

namespace fold_batch {
template<uint32_t Budget = 96u << 20> class PackSources {
    using U = uint32_t;
    struct Entry {
        Kind kind;
        U length;
        uint64_t generation;
        U size = 0;
        bool first = false, inLock = false, valid = false;
        std::shared_ptr<uint8_t[]> bytes;
        U capacity() const { return std::min<U>(65536, length / 36); }
#ifdef GTA4_FOLD_SPAN_PROOF
        U required() const {
            if (kind == Kind::Vertex) return capacity() * 12;
            // Prefix maxima as before, plus unmodified triangle-list indices.
            return length/6 > UINT32_MAX/8 ? 0 : (length/6)*8;
        }
#else
        U required() const { return kind == Kind::Vertex ? capacity() * 12 : (length / 6) * 2; }
#endif
    };
    std::unordered_map<const void *, Entry> buffers;
    std::unordered_map<U, const void *> handles;
    uint64_t serial = 0;
    U retained = 0;

    Entry *find(const void *p) {
        auto it = buffers.find(p);
        return it == buffers.end() ? nullptr : &it->second;
    }
    Entry *lookup(U va) {
        auto it = handles.find(va);
        return it == handles.end() ? nullptr : find(it->second);
    }
    void discard(Entry &e) {
        retained -= e.size;
        e.size = 0;
        e.valid = e.inLock = e.first = false;
        e.bytes.reset();
    }

public:
    U peak = 0, refused = 0;
    U held() const { return retained; }
    void invalidate() {
        buffers.clear();
        handles.clear();
        retained = 0;
    }
    void retire(U va) {
        auto it = handles.find(va);
        if (it == handles.end()) return;
        if (Entry *e = find(it->second)) discard(*e);
        buffers.erase(it->second);
        handles.erase(it);
    }
    // Any re-registration may replace a static resource by an unsupported one.
    void fresh(U va) { retire(va); }
    void create(U va, const void *p, Kind kind, U length) {
        retire(va);
        if (find(p)) { invalidate(); return; }
        if (!p || !va || !length || (kind != Kind::Vertex && kind != Kind::Index)) return;
        if (buffers.size() >= 32768 || serial == UINT64_MAX) { ++refused; return; }
        buffers.emplace(p, Entry{kind, length, ++serial, 0, true, false, false, {}});
        handles.emplace(va, p);
    }
    void lock(U va, bool ordinary) {
        if (auto *e = lookup(va)) {
            const bool allowed = ordinary && e->first;
            discard(*e);
            e->inLock = allowed;
        }
    }
    void upload(U va, const void *pointer, U size) {
        auto *e = lookup(va);
        if (!e) return;
        if (!e->inLock || e->bytes || !pointer || size != e->length || !e->required()) {
            discard(*e);
            return;
        }
        const U need = e->required();
        if (need > Budget - retained) { ++refused; discard(*e); return; }
        e->bytes.reset(new (std::nothrow) uint8_t[need]);
        if (!e->bytes) { ++refused; discard(*e); return; }
        const auto *p = static_cast<const uint8_t *>(pointer);
        if (e->kind == Kind::Vertex) {
            for (U i = 0; i < e->capacity(); ++i)
                std::memcpy(e->bytes.get() + i * 12, p + i * 36, 12);
        } else {
#ifdef GTA4_FOLD_SPAN_PROOF
            std::memcpy(e->bytes.get() + (size/6)*2, p, (size/6)*6);
#endif
            U high = 0;
            for (U i = 0; i < size / 6; ++i) {
                for (U k = 0; k < 6; k += 2) {
                    const U off = i * 6 + k;
                    high = std::max(high, U(p[off]) | U(p[off+1]) << 8);
                }
                e->bytes[2*i] = uint8_t(high);
                e->bytes[2*i+1] = uint8_t(high >> 8);
            }
        }
        e->size = need;
        retained += need;
        peak = std::max(peak, retained);
    }
    void unlock(U va, bool ok) {
        if (auto *e = lookup(va)) {
            if (ok && e->inLock && e->bytes && e->size) {
                e->valid = true;
                e->inLock = false;
            } else discard(*e);
        }
    }

    struct Stream {
        uint64_t generation = 0;
        U vertices = 0;
        std::shared_ptr<const uint8_t[]> bytes;
#ifdef GTA4_FOLD_SPAN_PROOF
        std::shared_ptr<const uint8_t[]> indices;
#endif
    };
    Stream resolve(const void *vb, const void *ib, U vertices, U triangles) {
        auto *v = find(vb), *i = find(ib);
        if (!v || !i || !v->valid || !i->valid ||
            v->kind != Kind::Vertex || i->kind != Kind::Index ||
            !vertices || vertices > v->capacity() || !triangles || triangles > i->length / 6) return {};
        const U offset = 2 * (triangles - 1);
        const U high = U(i->bytes[offset]) | U(i->bytes[offset+1]) << 8;
        if (high >= vertices) return {};
#ifdef GTA4_FOLD_SPAN_PROOF
        return {v->generation, vertices, v->bytes,
                std::shared_ptr<const uint8_t[]>(i->bytes, i->bytes.get() + (i->length/6)*2)};
#else
        return {v->generation, vertices, v->bytes};
#endif
    }
};
} // namespace fold_batch
