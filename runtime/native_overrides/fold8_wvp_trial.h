#pragma once
// Private Lab3 only. One controller, one interval per process. No guest pointers
// or source values in the report. Never time the scalar oracle.
#include <cinttypes>
#include <ctime>
#include <sched.h>

namespace fold_wvp {
enum Path : uint32_t { NoDevice, Dispatch, Direct, Wrapped, Declined, Paths };
enum Issue : uint32_t { Ineligible = 8, BadDelta = 16, BadEpoch = 32 };
constexpr unsigned warm = 256, capacity = 32768;

struct Group {
    uint32_t ms, timer, mode, first_b;
    uint32_t path[4], changed[4], ns[4];
};
struct Session {
    uint64_t start, epoch, calls, preflight, checks, refused, wrapped, split, repeats;
    uint64_t routes[2][Paths];
    uint32_t seed, rng, errors, count, lane;
};
static Session s;
static Group records[capacity];
static std::atomic<bool> enabled{false}, busy{false}, overlap{false};
static_assert(std::atomic<bool>::is_always_lock_free);

static inline uint64_t now() {
    timespec t;
#if defined(__APPLE__)
    constexpr auto clock = CLOCK_UPTIME_RAW;
#else
    constexpr auto clock = CLOCK_MONOTONIC;
#endif
    if (clock_gettime(clock, &t)) return 0;
    return uint64_t(t.tv_sec) * 1000000000 + t.tv_nsec;
}

static uint32_t elapsed(uint64_t a, uint64_t b) {
    return a && b >= a && b - a < UINT32_MAX ? uint32_t(b - a) : UINT32_MAX;
}

static inline bool legacy(uint32_t raw, const float *src) {
    return gta4_d3d9_try_fast_set_const_f &&
           gta4_d3d9_try_fast_set_const_f(0, raw, 0u, src, 16u) &&
           gta4_d3d9_try_fast_set_const_f(1, raw, 0u, src, 16u);
}

static inline void copy_mirrors(const float *src) {
    std::memcpy(GTA4_PTR(0x02183DE8u), src, 256u);
    std::memcpy(GTA4_PTR(0x02182DE8u), src, 256u);
}

template<bool pair>
static __attribute__((noinline)) Path execute(uint32_t dev, const float *src) {
    uint32_t raw = unwrap_immediate_d3d9_dev(dev);
    if (!raw) return NoDevice;
    bool accepted = pair && gta4_d3d9_try_fast_set_wvp(raw, src);
    if (!accepted && !legacy(raw, src)) return Dispatch;
    if (raw != dev) copy_mirrors(src);
    if (pair && !accepted) return Declined;
    return raw == dev ? Direct : Wrapped;
}

static bool overlaps(uintptr_t a, uintptr_t b) {
    return a >= b ? a - b < 256u : b - a < 256u;
}

// Invoke B on this call only. On refusal run the unchanged path once. The
// previous guest callback already ran before we reached this point.
static bool prove(uint32_t dev, const float *src) {
    const uint32_t raw = unwrap_immediate_d3d9_dev(dev);
    const auto stamp = gta4_wvp_lab_stamp();
    const void *vs = GTA4_PTR(0x02183DE8u), *ps = GTA4_PTR(0x02182DE8u);
    bool wrapped = raw != dev;
    if (stamp.epoch && s.epoch && stamp.epoch != s.epoch) s.errors |= WVP_OWNER;
    if (raw && wrapped && (overlaps(uintptr_t(src), uintptr_t(vs)) ||
                          overlaps(uintptr_t(src), uintptr_t(ps)))) s.errors |= WVP_ALIAS;
    fold_wvp_check result{};
    if (!raw || s.errors || !stamp.epoch || !gta4_wvp_lab_check(raw, src, &result)) {
        ++s.refused;
        if (!raw || !legacy(raw, src)) return false;
        if (wrapped) copy_mirrors(src);
        return true;
    }
    s.epoch = stamp.epoch;
    if (++s.checks > warm) {
        s.split += result.changed_vs != result.changed_ps;
        s.repeats += !(result.changed_vs | result.changed_ps);
        s.wrapped += wrapped;
    }
    if (wrapped) {
        copy_mirrors(src);
        if (std::memcmp(vs, src, 256) || std::memcmp(ps, src, 256)) result.errors |= WVP_COPIES;
    }
    s.errors |= result.errors;
    return true;
}

// One dynamically selected call per bracket. A callback, recording or lost
// ownership must not turn a rejected pair into an apparent speedup.
using Kernel = Path (*)(uint32_t, const float *);
static __attribute__((noinline)) Path timed(uint32_t dev, const float *src, Kernel fn, Group &g) {
    const unsigned i = s.lane;
    const auto before = gta4_wvp_lab_stamp();
    const uint64_t t = now();
    const Path path = fn(dev, src);
    const uint64_t u = now();
    const auto after = gta4_wvp_lab_stamp();
    g.ns[i] = elapsed(t, u);
    g.path[i] = path;
    uint64_t skipped = after.skipped - before.skipped;
    if (!before.epoch || !after.epoch) g.path[i] |= Ineligible;
    if (before.epoch != after.epoch || (before.epoch && before.epoch != s.epoch)) {
        g.path[i] |= BadEpoch;
        s.errors |= WVP_OWNER;
    }
    if (after.writes - before.writes != 32 || skipped > 32 || after.flushes != before.flushes) {
        g.path[i] |= BadDelta;
        if (path == Direct || path == Wrapped) {
            if (!(g.path[i] & Ineligible)) s.errors |= WVP_STATS;
        }
    }
    g.changed[i] = skipped <= 32 ? 32u - uint32_t(skipped) : 0u;
    if (++s.lane == 4) {
        s.lane = 0;
        ++s.count;
    }
    return path;
}

static inline bool active_call(uint32_t dev, const float *src) {
    ++s.calls;
    if (s.errors || overlap.load(std::memory_order_relaxed)) return execute<false>(dev, src) >= Direct;
    if (s.checks < warm) {
        ++s.preflight;
        if (s.preflight > 2048) {
            s.errors |= WVP_OWNER;
            return execute<false>(dev, src) >= Direct;
        }
        return prove(dev, src);
    }
    // Random gaps break synchrony with draw order. Never skip a lane on refusal.
    bool measure = s.lane != 0;
    bool b;
    if (!measure) {
        uint32_t r = s.rng;
        r ^= r << 13;
        r ^= r >> 17;
        r ^= r << 5;
        s.rng = r;
        if ((r & 4095u) == 1) return prove(dev, src);
        measure = !(r & 2047u) && s.count < capacity;
        if (measure) {
            Group &g = records[s.count];
            uint64_t t = now();
            uint64_t u = now();
            g.ms = t >= s.start ? uint32_t((t - s.start) / 1000000) : UINT32_MAX;
            g.timer = elapsed(t, u);
            g.first_b = (r >> 11) & 1;
            unsigned kind = (r >> 12) & 7;
            g.mode = kind < 2 ? kind + 1 : 0; // 0 mixed, 1 both A, 2 both B
        }
        b = (r >> 16) & 1;
    }
    Path path;
    if (measure) {
        Group &g = records[s.count];
        const bool label = bool(g.first_b) ^ (s.lane == 1 || s.lane == 2);
        b = g.mode ? g.mode == 2 : label;
        path = timed(dev, src, b ? execute<true> : execute<false>, g);
    } else {
        path = b ? execute<true>(dev, src) : execute<false>(dev, src);
    }
    ++s.routes[b][path];
    return path >= Direct;
}

static inline bool apply(uint32_t dev, const float *src) {
    if (!enabled.load()) return execute<false>(dev, src) >= Direct;
    if (busy.exchange(true)) {
        overlap.store(true);
        return execute<false>(dev, src) >= Direct;
    }
    const bool ok = enabled.load() ? active_call(dev, src) : execute<false>(dev, src) >= Direct;
    busy.store(false);
    return ok;
}
} // namespace fold_wvp

extern "C" bool gta4_wvp_lab_begin(uint32_t seed) {
    using namespace fold_wvp;
    if (!seed || enabled.load() || s.seed) return false;
    std::memset(records, 0, sizeof(records));
    s.start = now();
    if (!s.start) return false;
    s.seed = s.rng = seed;
    enabled.store(true);
    return true;
}

extern "C" bool gta4_wvp_lab_finish(FILE *stream) {
    using namespace fold_wvp;
    if (!enabled.exchange(false) || !stream) return false;
    for (unsigned i = 0; i < 128 && busy.load(); ++i) sched_yield();
    if (busy.load()) return false;
    const uint64_t stop = now();
    if (stop <= s.start) return false;
    if (s.epoch && gta4_wvp_lab_epoch() != s.epoch) s.errors |= WVP_OWNER;
    if (fprintf(stream, "wvp1,%u,%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64
                ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%u,%u,%u,%u\n",
                s.seed, stop-s.start, s.calls, s.preflight, s.checks, s.refused, s.wrapped,
                s.split, s.repeats, s.errors, unsigned(overlap.load()), s.count, s.lane) < 0) return false;
    for (unsigned b = 0; b < 2; ++b) {
        const auto *r = s.routes[b];
        if (fprintf(stream, "arm,%u,%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 "\n",
                    b, r[0], r[1], r[2], r[3], r[4]) < 0) return false;
    }
    for (unsigned k = 0; k < s.count; ++k) {
        const Group &g = records[k];
        if (fprintf(stream, "%u,%u,%u,%u", g.ms, g.timer, g.mode, g.first_b) < 0) return false;
        for (unsigned i = 0; i < 4; ++i) {
            if (fprintf(stream, ",%u,%u,%u", g.path[i], g.changed[i], g.ns[i]) < 0) return false;
        }
        if (fputc('\n', stream) == EOF) return false;
    }
    return !ferror(stream);
}
