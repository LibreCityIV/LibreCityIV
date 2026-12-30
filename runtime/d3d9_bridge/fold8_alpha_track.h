#pragma once

// A private FoldInputs observation. Never select a shader or write to a resource
// from this data. No COM call under the tracker mutex, no retained mapped pointer.
#include "fold8_alpha_columns.h"
#include "fold8_alpha_mesh.h"
#include "fold8_alpha_scan.h"
#include <algorithm>
#include <atomic>
#include <mutex>
#include <unordered_map>

namespace fold_alpha {
enum Refused : U {
    Unknown = 1, Descriptor = 2, Incomplete = 4, Unreadable = 8,
    OtherWriter = 16, MultipleLocks = 32, Nonstandard = 64, FailedUnlock = 128,
    NoSource = 256, WrongShape = 512, SourcePartial = 1024, Overlap = 2048,
    CopyFailed = 4096, Updating = 8192
};
struct Origin { U flags=0, format=0, w=0, h=0, pool=0, levels=0; };
struct Output {
    Origin origin{};
    U mesh=0, vertex=256, texture=Unknown, texel=256;
    U moves=0, source=0, sourceSeen=0, sourceDone=0;
    U seen=0, done=0, opaque=0, vg=0, ig=0, tg=0, retained=0, limited=0, lowest=256;
};
struct LevelInfo {
    const void *ptr = nullptr;
    U generation=0, width=0, height=0, format=0, refused=0;
    U begun=0, copied=0, done=0, opaque=0;
    U values[16]{};
    Origin origin{};
    U levels=0, pool=~0u, writer=0, moves=0, source=0, sourceSeen=0, sourceDone=0;
};
struct Move {
    U src=0,dst=0,sourceId=0,targetId=0,writer=0;
    LevelInfo snapshot{};
};
struct Catalog {
    Columns meshes;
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
    void describe(U va,const void *p,U pool,U levels) {
        auto it=textures.find(va);
        if (it==textures.end() || it->second.ptr!=p) return;
        auto &t=it->second;
        if (t.pool!=~0u || !levels || levels>16) { t.refused|=Descriptor; return; }
        t.pool=pool;t.levels=levels;
    }
    void invalidate(U va) {
        auto it=textures.find(va);
        if (it!=textures.end()) {
            it->second.refused|=OtherWriter;
            ++it->second.writer;
        }
    }
    void lock(U va,U level,bool normal) {
        auto it=textures.find(va);
        if (it==textures.end()) return;
        auto &t=it->second;
        ++t.writer;
        if (t.moves) t.refused|=OtherWriter;
        if (!normal || level>=16) { t.refused|=Nonstandard; return; }
        U bit=1u<<level;
        if (t.begun&bit) t.refused|=MultipleLocks;
        t.begun|=bit;
    }
    void copy(U va,U level,const uint8_t *p,U pitch,U rows,U capacity,bool full) {
        auto it=textures.find(va);
        if (it==textures.end()) return;
        auto &t=it->second;
        ++t.writer;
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
        ++t.writer;
        if (level>=16 || t.ptr!=p || !ok) {t.refused|=FailedUnlock;return;}
        U bit=1u<<level;
        if (!(t.copied&bit) || (t.done&bit)) t.refused|=FailedUnlock;
        else t.done|=bit;
    }
    // DXVK clears dirty boxes after UpdateTexture even if it copied nothing.
    // Require a new full write of mip 0 AND every lower level for each use.
    // No implicit mip shift, auto-generation or partial copy is propagated.
    Move begin(U src,U dst,const void *s,const void *d) {
        Move q{};
        auto si=textures.find(src),di=textures.find(dst);
        if (src==dst || s==d) { invalidate(src); invalidate(dst); return q; }
        if (di!=textures.end()) {
            auto &t=di->second;
            if (t.moves++ || t.begun || t.ptr!=d) t.refused|=OtherWriter;
            if (si==textures.end()) t.refused|=NoSource;
            else {
                const auto &a=si->second;
                t.source=a.generation;
                t.origin={a.refused,a.format,a.width,a.height,a.pool,a.levels};
                t.sourceSeen=a.begun; t.sourceDone=a.done;
                if (a.ptr!=s || a.pool!=2 || t.pool!=0 || !t.levels || a.levels!=t.levels ||
                    a.width!=t.width || a.height!=t.height || a.format!=t.format)
                    t.refused|=WrongShape;
                if (!a.levels || a.levels>16 || a.refused || a.done!=a.begun ||
                    a.done!=a.copied || a.done!=(1u<<a.levels)-1) t.refused|=SourcePartial;
                if (!t.refused) {
                    t.refused=Updating;
                    q={src,dst,a.generation,t.generation,a.writer+1,a};
                }
            }
        }
        // The native call consumes the dirty box *after* begin. A competing
        // upload could otherwise look complete even after its data was
        // consumed by this call. Reopen only after a matched finish.
        if (si!=textures.end()) {
            auto &a=si->second;
            ++a.writer;
            a.refused|=q.dst ? Updating : OtherWriter;
        }
        return q;
    }
    void finish(const Move &q,bool ok) {
        if (!q.dst) return;
        auto si=textures.find(q.src),di=textures.find(q.dst);
        bool clean=false;
        if (si!=textures.end() && si->second.generation==q.sourceId) {
            auto &a=si->second;
            clean=a.refused==Updating && a.writer==q.writer;
            a.refused=clean ? 0u : (a.refused&~Updating)|Overlap;
            a.begun=a.copied=a.done=a.opaque=0;
            for (auto &v:a.values) v=0;
        }
        if (di==textures.end() || di->second.generation!=q.targetId) return;
        auto &t=di->second;
        if (!clean || t.refused!=Updating || t.moves!=1) t.refused|=Overlap;
        if (!ok) t.refused|=CopyFailed;
        t.refused&=~Updating;
        if (t.refused) return;
        const auto &a=q.snapshot;
        t.begun=a.begun; t.copied=a.copied; t.done=a.done; t.opaque=a.opaque;
        std::copy_n(a.values,16,t.values);
    }
    void image(Output &y,const void *p,U w,U h,U fmt,U levels) const {
        auto it=reverse.find(p);
        if (it==reverse.end()) return;
        auto rec=textures.find(it->second);
        if (rec==textures.end()) return;
        const auto &t=rec->second;
        y.seen=t.begun; y.done=t.done; y.opaque=t.opaque; y.tg=t.generation;
        y.texture=t.refused;
        y.origin=t.origin;
        y.moves=t.moves; y.source=t.source; y.sourceSeen=t.sourceSeen; y.sourceDone=t.sourceDone;
        if (!levels || levels>16 || (t.levels && t.levels!=levels) || t.ptr!=p || t.width!=w || t.height!=h || t.format!=fmt) {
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
        else if (!a->valid || !a->vertices || a->version!=1) y.mesh|=4;
        if (!b || b->kind!=Kind::Index) y.mesh|=2;
        else if (!b->valid || !b->indices || b->version!=1) y.mesh|=8;
        if (y.mesh) return;
        y.vertex=a->minimum(*b,stride,color,v,n);
        if (y.vertex>255) y.mesh|=16;
    }
};
class Session {
    Catalog data;
    std::mutex guard;
    std::atomic<bool> enabled{false};
    std::atomic<bool> positions{false};
public:
    bool active() const { return enabled.load(std::memory_order_relaxed); }
    bool measurePositions() const { return positions.load(std::memory_order_relaxed); }
    void start(bool on,bool xyz=false) {
        std::lock_guard hold(guard);
        enabled=false;
        data.clear();
        data.meshes.stats={};
        data.meshes.positions=on && xyz;
        positions=data.meshes.positions;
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
