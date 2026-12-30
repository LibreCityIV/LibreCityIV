#pragma once
// Lab-only replacement for fold8_lut_lab.h at 56a885a. Keep the existing route.
// Only control A reads and writes guest samples. B consumes one borrowed quartet.
#include <cinttypes>
#include <cstdio>
#include <ctime>
#include <sched.h>

namespace lut_proof {
struct Totals {
    uint64_t calls, normal, checked, other, samples, nulls;
    uint64_t position, index, fraction, output, invalid;
    uint64_t first_cpu, last_cpu, first_wall, last_wall, intervals, clock_errors;
    uint32_t workers, rng;
};
static Totals totals{};
static std::atomic<bool> enabled{false}, busy{false}, overlap{false};
static thread_local bool seen;
static_assert(std::atomic<bool>::is_always_lock_free);

static uint32_t bits(float x) {
    uint32_t u;
    std::memcpy(&u, &x, sizeof(u));
    return u;
}

static uint64_t now(clockid_t clock) {
    timespec t;
    if (clock_gettime(clock, &t)) return 0;
    return uint64_t(t.tv_sec) * 1000000000 + t.tv_nsec;
}

static void stamp(Totals &t) {
    uint64_t wall = now(CLOCK_MONOTONIC);
    uint64_t cpu = now(CLOCK_THREAD_CPUTIME_ID);
    if (!wall || !cpu || cpu < t.last_cpu || wall < t.last_wall) ++t.clock_errors;
    if (t.calls == 1) {
        t.first_cpu = cpu;
        t.first_wall = wall;
    }
    t.last_cpu = cpu;
    t.last_wall = wall;
    t.intervals = t.calls - 1;
}

// A's four pairs, in the order actually read, including effects of earlier stores.
// These temporaries never leave this call. No guest address reaches the checker.
struct Lane {
    float position, fraction, lo, hi, result;
    uint16_t index;
};

static __attribute__((noinline)) float32x4_t shadow_start(float start, float step) {
    return {start, start + step, start + 2.0f * step, start + 3.0f * step};
}

static __attribute__((noinline)) float32x4_t verify_four(
        Totals &t, const Lane (&a)[4], float32x4_t p, float step4) {
    const int32x4_t ip = vcvtq_s32_f32(p);
    const float32x4_t frac = p - vcvtq_f32_s32(ip);
    const uint16x4_t index = vmovn_u32(vreinterpretq_u32_s32(ip));
    for (int k = 0; k < 4; ++k) {
        uint32_t u = bits(a[k].position);
        t.invalid += (u & 0x7fffffffu) >= 0x4f000000u && u != 0xcf000000u;
        t.position += u != bits(p[k]);
        t.fraction += bits(a[k].fraction) != bits(frac[k]);
        if (a[k].index != index[k]) {
            ++t.index;
            continue;  // A different pair cannot be checked without another guest read.
        }
        const float v0 = a[k].lo;
        const float v1 = a[k].hi;
        const float result = v0 + (v1 - v0) * frac[k];
        t.output += bits(a[k].result) != bits(result);
    }
    return p + step4;
}

static __attribute__((noinline)) void audited(Totals &t, int32_t count,
        float step, float start, const float *lut, float *out) {
    float pos[4] = {start, start + step, start + 2.0f * step, start + 3.0f * step};
    const float step4 = 4.0f * step;
    float32x4_t p = shadow_start(start, step);
    int32_t idx_out = 0;
    do {
        Lane a[4];
        for (int k = 0; k < 4; ++k) {
            const int32_t ipos = static_cast<int32_t>(pos[k]);
            const uint16_t idx = static_cast<uint16_t>(static_cast<int16_t>(ipos));
            const float frac = pos[k] - static_cast<float>(ipos);
            const float v0 = lut[idx];
            const float v1 = lut[static_cast<uint32_t>(idx) + 1u];
            const float result = v0 + (v1 - v0) * frac;
            out[idx_out + k] = result;
            a[k] = {pos[k], frac, v0, v1, result, idx};
            pos[k] += step4;
        }
        uint64_t flags;
        asm volatile("mrs %0, fpsr" : "=r"(flags) :: "memory");
        p = verify_four(t, a, p, step4);
        asm volatile("msr fpsr, %0" :: "r"(flags) : "memory");
        idx_out += 4;
    } while (idx_out < count);
    ++t.checked;
    t.samples += idx_out;
}

static bool select(Totals &t, int32_t count, bool valid) {
    if (!valid) {
        ++t.nulls;
        return false;
    }
    if (count != 512) {
        ++t.other;
        return true;
    }
    ++t.normal;
    uint32_t r = t.rng;
    r ^= r << 13;
    r ^= r >> 17;
    r ^= r << 5;
    t.rng = r;
    return !(r & 255u);
}
} // namespace lut_proof

static __attribute__((noinline)) uint32_t lut_control(CPU *c, lut_proof::Totals *trial) {
    uint32_t work = 0;
    int32_t count   = static_cast<int32_t>(rd32(c->esp + 4u));
    float step      = bits_to_f32_math(rd32(c->esp + 8u));
    float start     = bits_to_f32_math(rd32(c->esp + 12u));
    uint32_t lut_va = rd32(c->esp + 16u);
    uint32_t out_va = rd32(c->esp + 20u);
    if (trial && lut_proof::select(*trial, count, lut_va && out_va)) {
        lut_proof::audited(*trial, count, step, start,
                           static_cast<const float *>(GTA4_PTR(lut_va)),
                           static_cast<float *>(GTA4_PTR(out_va)));
    } else if (lut_va && out_va) {
        const float *lut = static_cast<const float *>(GTA4_PTR(lut_va));
        float *out       = static_cast<float *>(GTA4_PTR(out_va));
        float pos[4] = {
            start,
            start + step,
            start + 2.0f * step,
            start + 3.0f * step
        };
        const float step4 = 4.0f * step;
        int32_t idx_out = 0;
        do {
            for (int k = 0; k < 4; ++k) {
                int32_t ipos = static_cast<int32_t>(pos[k]);
                uint16_t idx = static_cast<uint16_t>(static_cast<int16_t>(ipos));
                float frac   = pos[k] - static_cast<float>(ipos);
                float v0     = lut[idx];
                float v1     = lut[static_cast<uint32_t>(idx) + 1u];
                out[idx_out + k] = v0 + (v1 - v0) * frac;
                pos[k] += step4;
            }
            idx_out += 4;
        } while (idx_out < count);
        work = idx_out;
    }
    c->esp += 4u; /* __cdecl ret */
    return work;
}

extern "C" bool gta4_lut_lab_begin(uint32_t seed) {
    using namespace lut_proof;
    if (!seed || enabled.load() || totals.rng) return false;
    totals.rng = seed;
    enabled.store(true);
    return true;
}

extern "C" void gta4_native_lut_lerp4(CPU *c) {
    using namespace lut_proof;
    if (!enabled.load()) {
        lut_control(c, nullptr);
        return;
    }
    if (busy.exchange(true)) {
        overlap.store(true);
        lut_control(c, nullptr);
        return;
    }
    Totals *t = nullptr;
    if (enabled.load()) {
        if (!seen) {
            seen = true;
            ++totals.workers;
        }
        if (totals.workers == 1) {
            t = &totals;
            ++t->calls;
            if ((t->calls & 4095u) == 1) stamp(*t);
        }
    }
    lut_control(c, t);
    busy.store(false);
}

// One off-thread reader. A caller that arrives after closing cannot update totals.
extern "C" bool gta4_lut_lab_finish(FILE *stream) {
    using namespace lut_proof;
    if (!enabled.exchange(false) || !stream) return false;
    for (int i=0; i<128 && busy.load(); ++i) sched_yield();
    if (busy.load()) return false;
    const Totals &t = totals;
    int n = fprintf(stream, "proof1,%u,%u"
                    ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64
                    ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64
                    ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 "\n",
                    t.workers, unsigned(overlap.load()), t.calls, t.normal, t.checked,
                    t.other, t.samples, t.nulls, t.position, t.index, t.fraction,
                    t.output, t.invalid, t.intervals, t.last_cpu-t.first_cpu,
                    t.last_wall-t.first_wall, t.clock_errors);
    return n > 0 && !ferror(stream);
}
