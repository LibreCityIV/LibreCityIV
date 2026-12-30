#pragma once
#include "fold8_shadow_span.h"

// Private Lab3 bridge/DXVK trial. No pointer to a game mapping survives a
// draw. A buffer owns a single immutable prefix until its next Lock.
namespace fold_batch::box {
using U = uint32_t;
struct Counts {
    U indexed = 0, total = 0, program = 0, layout = 0, ready = 0, triangles = 0;
    U outside = 0, culled = 0, sentEmpty = 0, scanned = 0, cold = 0, capped = 0;
};
static_assert(sizeof(Counts) == 12 * sizeof(U));

struct Cache {
    enum Phase : uint16_t { Fresh, Rejected, Writing, Ready };
    Phase phase = Fresh;
    uint16_t maximum = 0;
    U count = 0;
    float low[3]{}, high[3]{};

    // Invalidate before *any* Lock, including nested and failed calls.
    bool begin() {
        const bool first = phase == Fresh;
        phase = Rejected;
        return first;
    }
    void written(bool full) { if (full) phase = Writing; }
    // A managed PreLoad during a Lock could have consumed the dirty range
    // before the writer finished. Never trust that staging copy again.
    void unlock(U locks, U first, U end, U size) {
        phase = locks == 1 && !first && end == size && size && phase == Writing ? Ready : Rejected;
    }

    bool charge(Counts &c, U bytes) {
        constexpr U limit = 16u << 20;
        if (c.scanned > limit || bytes > limit - c.scanned) {
            ++c.capped;
            return false;
        }
        c.scanned += bytes;
        ++c.cold;
        return true;
    }

    // Only the first requested count is cached. Alternative ranges fall
    // back to the original DIP without another scan or allocation.
    template<class Mapping>
    bool indices(Counts &c, U size, U t, U vertices, Mapping mapping) {
        if (phase != Ready || !t || t > size/6 || (count && t != count)) return false;
        if (!count) {
            if (!charge(c,t*6)) return false;
            auto p = mapping();
            if (!p) return false;
            for (U k=0; k<t*6; k+=2)
                maximum = std::max(maximum,uint16_t(U(p[k]) | (U(p[k+1]) << 8)));
            count = t;
        }
        return maximum < vertices;
    }

    template<class Mapping>
    bool positions(Counts &c, U size, U v, Mapping mapping) {
        if (phase != Ready || !v || v > 65536 || v > size/36 || (count && v != count))
            return false;
        if (!count) {
            if (!charge(c,v*36)) return false;
            auto p = mapping();
            if (!p) return false;
            for (U i=0; i<v; ++i) {
                float xyz[3];
                std::memcpy(xyz,p+i*36,12);
                for (U j=0; j<3; ++j) {
                    if (!span::bounded(xyz[j])) { phase = Rejected; return false; }
                    if (!i || xyz[j] < low[j]) low[j] = xyz[j];
                    if (!i || xyz[j] > high[j]) high[j] = xyz[j];
                }
            }
            count = v;
        }
        return true;
    }

    bool outside(Counts &c, U t, const span::Transform &m) const {
        span::Projection p;
        if (phase != Ready || !count || !p.init(m)) return false;
        ++c.ready;
        c.triangles += t;
        span::Box b;
        for (U j=0; j<3; ++j) { b.lo[j] = low[j]; b.hi[j] = high[j]; }
        if (!p.mask(b)) return false;
        ++c.outside;
        c.culled += t;
        return true;
    }
};
static_assert(sizeof(Cache) == 32);

// Keep the original CS payload size and ordering. The existing pinned
// drawGeneric commits graphics state even for an empty batch.
template<class Draw> inline U compact(Draw *p, U n) {
    U out = 0;
    for (U i=0; i<n; ++i) {
        if (!p[i].indexCount && p[i].firstInstance == UINT32_MAX) continue;
        if (out != i) p[out] = p[i];
        ++out;
    }
    return out;
}

// Adjacent cycles reverse the middle two arms. Each arm gets all 36
// phases equally and the same mean ordinal over every pair of cycles.
struct Trial {
    enum Arm : U { Stock, Observe, Remove };
    static constexpr U cycle = 108, warm = cycle, total = warm + 30*cycle;
    static constexpr Arm arm(U n) {
        const U k = n % cycle;
        if (k < 18 || k >= 90) return Stock;
        return (k < 54) != bool((n / cycle) & 1) ? Observe : Remove;
    }
};
} // namespace fold_batch::box
