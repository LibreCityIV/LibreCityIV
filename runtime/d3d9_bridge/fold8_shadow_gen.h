#pragma once
#include "fold8_shadow_box.h"

// Private replica only. Keep the 95fd62e selector and its budget independent
// of the candidate. A new complete write must never inherit either prefix.
namespace fold_batch::box {
enum class Why : U {
    Ok, Fresh, Failed, Nested, Flags, Range, Dynamic, Readback, Map, Dirty,
    Pending, Repeat, Prefix, Size, Maximum, Cap, Null, Numeric, Matrix, Untested, End
};
constexpr U reasons = U(Why::End);

struct Generation {
    Cache cache;
    Why state = Why::Fresh;
    bool again = false, armed = false;

    // Any unsupported operation poisons this allocation for the rest of
    // the experiment. No recovery from failed, partial or interleaved writes.
    void stop(Why why) {
        armed = false;
        cache = {};
        cache.phase = Cache::Rejected;
        state = why;
    }
    void begin(U locks, U flags, U offset, U bytes, U size, bool dynamic, bool readback, bool buffer) {
        armed = false;
        if (state == Why::Ok && cache.phase != Cache::Ready) stop(Why::Numeric);
        if (state != Why::Fresh && state != Why::Ok && state != Why::Pending) return;
        again = state != Why::Fresh;
        stop(locks ? Why::Nested : flags ? Why::Flags :
             offset || !size || (bytes && bytes != size) ? Why::Range :
             dynamic ? Why::Dynamic : readback ? Why::Readback :
             !buffer ? Why::Map : Why::Failed);
        armed = state == Why::Failed;
    }
    void written() {
        if (armed) {
            armed = false;
            state = Why::Pending;
            cache.written(true);
        }
    }
    void unlock(U locks, U offset, U end, U size) {
        armed = false;
        if (state == Why::Pending) {
            cache.unlock(locks,offset,end,size);
            if (cache.phase != Cache::Ready) stop(Why::Dirty);
        } else if (state == Why::Ok) stop(Why::Dirty);
    }
    void flush(U locks, U offset, U end, U size, bool readback, bool buffer) {
        if (state != Why::Pending && state != Why::Ok) return;
        if (state != Why::Pending || locks || offset || !size || end != size ||
            readback || !buffer || cache.phase != Cache::Ready) stop(Why::Dirty);
        else state = Why::Ok;
    }
    Why reason(bool baseline) const {
        return state == Why::Ok && baseline && again ? Why::Repeat : state;
    }
};

struct Volume {
    U n = 0, t = 0;
    void add(U tris) { ++n; t += tris; }
    void take(Volume v) { n += v.n; t += v.t; }
    bool is(U calls, U tris) const { return n == calls && t == tris; }
};
struct Outcome { Why i, v; bool ready, out; };
struct Audit {
    Counts prior;
    Volume layout;
    // Both eligibility reasons are visible even when the IB short-circuits.
    // Untested means the VB would require a new scan after an IB failure.
    Volume miss[reasons][reasons]{}, denied[reasons][reasons]{};
    Volume gain[4]{}, removed[4]{}, small, smallOut;
    U mismatch = 0;
    bool valid(const Counts& current) const {
        Volume m{}, d{}, g{}, r{};
        for (U i=0; i<reasons; ++i) for (U v=0; v<reasons; ++v) {
            m.take(miss[i][v]); d.take(denied[i][v]);
        }
        for (U k=1; k<4; ++k) { g.take(gain[k]); r.take(removed[k]); }
        return !mismatch && !prior.capped && !current.capped && layout.n == current.layout &&
            layout.is(m.n+prior.ready,m.t+prior.triangles) &&
            layout.is(d.n+current.ready,d.t+current.triangles) &&
            g.is(current.ready-prior.ready,current.triangles-prior.triangles) &&
            r.is(current.outside-prior.outside,current.culled-prior.culled) &&
            !gain[0].n && !removed[0].n;
    }
    template<class Buffer,class Mapping>
    static Outcome evaluate(Counts& c, bool baseline, Buffer* ib, Buffer* vb, U t, U n,
                            const span::Transform& m, Mapping data) {
        auto& i = baseline ? ib->fold8Box : ib->fold8Gen.cache;
        auto& v = baseline ? vb->fold8Box : vb->fold8Gen.cache;
        auto reason = [&](Buffer* b, Cache& z, U wanted, U stride) {
            // The baseline always uses the unmodified cache, even when
            // the new protocol refuses an allocation earlier than it does.
            if (z.phase != Cache::Ready || (!baseline && b->fold8Gen.state != Why::Ok)) {
                auto w = b->fold8Gen.reason(baseline);
                return w == Why::Ok ? Why::Numeric : w;
            }
            if (!wanted || wanted > b->Desc()->Size/stride) return Why::Size;
            if (z.count && wanted != z.count) return Why::Prefix;
            return Why::Ok;
        };
        Why a=reason(ib,i,t,6), b=reason(vb,v,n,36);
        if (a == Why::Ok) {
            U cap=c.capped;
            if (!i.indices(c,ib->Desc()->Size,t,n,[&]{return data(ib);}))
                a = c.capped!=cap ? Why::Cap : i.count ? Why::Maximum : Why::Null;
        }
        if (a != Why::Ok) {
            if (b == Why::Ok && !v.count) b=Why::Untested;
            return {a,b,false,false};
        }
        if (b == Why::Ok) {
            U cap=c.capped;
            if (!v.positions(c,vb->Desc()->Size,n,[&]{return data(vb);}))
                b = c.capped!=cap ? Why::Cap : v.phase!=Cache::Ready ? Why::Numeric : Why::Null;
        }
        if (b != Why::Ok) return {a,b,false,false};
        U ready=c.ready;
        bool out=v.outside(c,t,m);
        if (ready==c.ready) return {a,Why::Matrix,false,false};
        return {a,b,true,out};
    }

    template<class Buffer,class Mapping>
    bool compare(Counts& c, Buffer* ib, Buffer* vb, U t, U n, const span::Transform& m, Mapping data) {
        layout.add(t);
        const auto p=evaluate(prior,true,ib,vb,t,n,m,data);
        const auto q=evaluate(c,false,ib,vb,t,n,m,data);
        const U k=U(ib->fold8Gen.again) | (U(vb->fold8Gen.again)<<1);
        if (!p.ready) miss[U(p.i)][U(p.v)].add(t);
        if (!q.ready) denied[U(q.i)][U(q.v)].add(t);
        if (!p.ready && q.ready) {
            gain[k].add(t);
            if (q.out) removed[k].add(t);
        }
        if (t<96) { small.add(t); if (q.out) smallOut.add(t); }
        if ((p.ready && (!q.ready || p.out!=q.out)) || (!p.ready && q.ready && !k)) ++mismatch;
        return !mismatch && !c.capped && !prior.capped && q.out;
    }
};
static_assert(sizeof(Volume)==8 && sizeof(Audit)<8192);
} // namespace fold_batch::box
