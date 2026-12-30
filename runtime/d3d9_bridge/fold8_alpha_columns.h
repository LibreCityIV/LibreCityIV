#pragma once

// Summarize allocated prefixes, never retain a vertex, triangle or mapped
// pointer. A zero-based draw must reference only vertices < NumVertices.
// Unreferenced vertices can make this bound weaker than indexed(), never higher.
#include "fold8_batch.h"
#include <algorithm>
#include <limits>
#include <memory>
#include <unordered_map>

namespace fold_alpha {
using U = uint32_t;
struct Prefix {
    using Kind=fold_batch::Kind;
    Kind kind;
    U length, creation;
    U version=0, size=0;
    bool valid=false;
    std::unique_ptr<uint8_t[]> vertices;
    std::unique_ptr<uint16_t[]> indices;
    U count(U stride) const { return std::min<U>(65536,length/stride); }
    U needed() const {
        return kind==Kind::Vertex ? count(36)+count(52) : (length/6)*2;
    }
    bool summarize(const uint8_t *p) {
        if (kind==Kind::Vertex) {
            vertices.reset(new(std::nothrow) uint8_t[needed()]);
            if (!vertices) return false;
            U offset=0;
            for (U stride : {36u,52u}) {
                uint8_t least=255;
                for (U i=0;i<count(stride);++i) {
                    least=std::min(least,p[27+i*stride]); // COLOR0 at +24 only
                    vertices[offset++]=least;
                }
            }
        } else {
            indices.reset(new(std::nothrow) uint16_t[length/6]);
            if (!indices) return false;
            U greatest=0;
            for (U i=0;i<length/6;++i) {
                for (U k=0;k<6;k+=2) {
                    const U off=i*6+k;
                    greatest=std::max(greatest,U(p[off])|(U(p[off+1])<<8));
                }
                indices[i]=uint16_t(greatest);
            }
        }
        size=needed();
        return true;
    }
    U minimum(const Prefix &ib,U stride,U color,U v,U tris) const {
        if (!vertices || !ib.indices || color!=24 || (stride!=36 && stride!=52) ||
            !v || v>count(stride) || !tris || tris>ib.length/6 ||
            ib.indices[tris-1]>=v) return 256;
        return vertices[(stride==36 ? 0 : count(36))+v-1];
    }
};

struct Columns {
    static constexpr U limit=48u<<20;
    using Kind=fold_batch::Kind;
    std::unordered_map<const void *,Prefix> data;
    std::unordered_map<U,const void *> handles;
    struct { U limit=0; } stats;
    U next=0, bytes=0;
    U sourceBytes() const { return bytes; }
    Prefix *observation(const void *p) {
        auto it=data.find(p);
        return it==data.end()?nullptr:&it->second;
    }
    Prefix *lookup(U va) {
        auto it=handles.find(va);
        return it==handles.end()?nullptr:observation(it->second);
    }
    void discard(Prefix &a) {
        bytes-=a.size;
        a.size=0;
        a.valid=false;
        a.vertices.reset();
        a.indices.reset();
    }
    void invalidate() {
        data.clear();
        handles.clear();
        bytes=0;
    }
    void retire(U va) {
        auto it=handles.find(va);
        if (it==handles.end()) return;
        if (auto *a=observation(it->second)) discard(*a);
        data.erase(it->second);
        handles.erase(it);
    }
    void create(U va,const void *ptr,Kind kind,U length) {
        retire(va);
        if (!va || !ptr || !length || (kind!=Kind::Vertex && kind!=Kind::Index)) return;
        if (observation(ptr)) { invalidate(); return; }
        if (data.size()>=32768) { ++stats.limit; return; }
        data.emplace(ptr,Prefix{kind,length,++next});
        handles.emplace(va,ptr);
    }
    void lock(U va,bool first) {
        if (auto *a=lookup(va)) {
            discard(*a);
            a->version=(first && !a->version)?1:2;
        }
    }
    void upload(U va,const void *p,U n) {
        auto *a=lookup(va);
        if (!a || a->version!=1) return;
        if (!p || a->size || n!=a->length || !a->needed()) {
            discard(*a);a->version=2;return;
        }
        if (a->needed()>limit-bytes || !a->summarize(static_cast<const uint8_t *>(p))) {
            ++stats.limit;a->version=2;return;
        }
        bytes+=a->size;
    }
    void unlock(U va,bool ok) {
        if (auto *a=lookup(va)) {
            if (ok && a->size && !a->valid && a->version==1) a->valid=true;
            else { discard(*a);a->version=2; }
        }
    }
};
} // namespace fold_alpha
