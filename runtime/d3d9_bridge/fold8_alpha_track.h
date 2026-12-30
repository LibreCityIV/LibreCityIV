#pragma once

// A private FoldInputs observation. Never select a shader or write to a resource
// from this data. No COM call under the tracker mutex, no retained mapped pointer.
#include "fold8_batch.h"
#include "fold8_alpha_mesh.h"
#include "fold8_alpha_scan.h"
#include <algorithm>
#include <atomic>
#include <mutex>
#include <unordered_map>

namespace fold_alpha {
using U = uint32_t;
enum Refused : U {
    Unknown = 1, Descriptor = 2, Incomplete = 4, Unreadable = 8,
    OtherWriter = 16, MultipleLocks = 32, Nonstandard = 64, FailedUnlock = 128
};
struct Output {
    U mesh=0, vertex=256, texture=Unknown, texel=256;
    U seen=0, done=0, opaque=0, vg=0, ig=0, tg=0, retained=0, limited=0, lowest=256;
};
struct LevelInfo {
    const void *ptr = nullptr;
    U generation=0, width=0, height=0, format=0, refused=0;
    U begun=0, copied=0, done=0, opaque=0;
    U values[16]{};
};
struct Catalog {
    fold_batch::Cache meshes;
    std::unordered_map<U,LevelInfo> textures;
    std::unordered_map<const void *,U> reverse;
    U next=0;
    void clear() {
        meshes.invalidate();
        reverse.clear();
        textures.clear();
    }
    void retire(U va) {
        meshes.retire(va);
        auto it=textures.find(va);
        if (it==textures.end()) return;
        reverse.erase(it->second.ptr);
        textures.erase(it);
    }
    void create(U va,const void *p,U w,U h,U fmt) {
        retire(va);
        if (!va || !p || !w || !h || !fmt || w>16384 || h>16384) return;
        if (const auto it=reverse.find(p); it!=reverse.end()) {
            retire(it->second);
            return;
        }
        if (textures.size()>=16384) return;
        reverse.emplace(p,va);
        textures.emplace(va,LevelInfo{p,++next,w,h,fmt});
    }
    void invalidate(U va) {
        auto it=textures.find(va);
        if (it!=textures.end()) it->second.refused |= OtherWriter;
    }
    void lock(U va,U level,bool normal) {
        auto it=textures.find(va);
        if (it==textures.end()) return;
        auto &t=it->second;
        if (!normal || level>=16) { t.refused|=Nonstandard; return; }
        U bit=1u<<level;
        if (t.begun&bit) t.refused|=MultipleLocks;
        t.begun|=bit;
    }
    void copy(U va,U level,const uint8_t *p,U pitch,U rows,U capacity,bool full) {
        auto it=textures.find(va);
        if (it==textures.end()) return;
        auto &t=it->second;
        if (t.refused) return;
        const uint64_t span=uint64_t(pitch)*rows;
        if (!full || !p || level>=16 || !span || span>capacity) {t.refused|=Nonstandard;return;}
        U bit=1u<<level;
        if (!(t.begun&bit) || (t.copied&bit)) {t.refused|=MultipleLocks;return;}
        t.copied|=bit;
        t.values[level]=minimum(p,static_cast<size_t>(span),t.format,
                                std::max(1u,t.width>>level),std::max(1u,t.height>>level),pitch);
        if (t.values[level]==255) t.opaque|=bit;
    }
    void unlock(U va,const void *p,U level,bool ok) {
        auto it=textures.find(va);
        if (it==textures.end()) return;
        auto &t=it->second;
        if (level>=16 || t.ptr!=p || !ok) {t.refused|=FailedUnlock;return;}
        U bit=1u<<level;
        if (!(t.copied&bit) || (t.done&bit)) t.refused|=FailedUnlock;
        else t.done|=bit;
    }
    void image(Output &y,const void *p,U w,U h,U fmt,U levels) const {
        auto it=reverse.find(p);
        if (it==reverse.end()) return;
        auto rec=textures.find(it->second);
        if (rec==textures.end()) return;
        const auto &t=rec->second;
        y.seen=t.begun; y.done=t.done; y.opaque=t.opaque; y.tg=t.generation;
        y.texture=t.refused;
        if (!levels || levels>16 || t.ptr!=p || t.width!=w || t.height!=h || t.format!=fmt) {
            y.texture|=Descriptor;
            return;
        }
        const U mask=(1u<<levels)-1;
        if (t.begun!=mask || t.done!=mask) y.texture|=Incomplete;
        for (U i=0;i<levels;++i) {
            if (!(t.done&(1u<<i))) continue;
            if (t.values[i]>255) y.texture|=Unreadable;
            else y.lowest=std::min(y.lowest,t.values[i]);
        }
        if (!y.texture) y.texel=y.lowest;
    }
    void geometry(Output &y,const void *vb,const void *ib,U stride,U color,U v,U n) {
        using fold_batch::Kind;
        const auto *a=meshes.observation(vb), *b=meshes.observation(ib);
        y.retained=meshes.sourceBytes(); y.limited=meshes.stats.limit;
        if (a) y.vg=U(a->creation);
        if (b) y.ig=U(b->creation);
        if (!a || a->kind!=Kind::Vertex) y.mesh|=1;
        else if (!a->valid || !a->bytes || a->version!=1) y.mesh|=4;
        if (!b || b->kind!=Kind::Index) y.mesh|=2;
        else if (!b->valid || !b->bytes || b->version!=1) y.mesh|=8;
        if (y.mesh) return;
        y.vertex=indexed(a->bytes.get(),a->length,b->bytes.get(),b->length,stride,color,v,n);
        if (y.vertex>255) y.mesh|=16;
    }
};
class Session {
    Catalog data;
    std::mutex guard;
    std::atomic<bool> enabled{false};
public:
    bool active() const { return enabled.load(std::memory_order_relaxed); }
    void start(bool on) {
        std::lock_guard hold(guard);
        enabled=false;
        data.clear();
        data.meshes.stats={};
        enabled=on;
    }
    template<class F> void update(F f) {
        if (!active()) return;
        std::lock_guard hold(guard);
        if (enabled.load()) f(data);
    }
};
inline Session session;
} // namespace fold_alpha
