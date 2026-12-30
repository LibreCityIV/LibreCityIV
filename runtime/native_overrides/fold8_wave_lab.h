#pragma once

// Private Lab3 build only. One controller, one mixer, one road interval.
// A quartet times four *different* calls. Only the next call is audited.
// Its branch mask must never be attributed to its neighbours.
#include <cstdio>
#include <ctime>
#if defined(__FAST_MATH__) || __FINITE_MATH_ONLY__
#error "The wave comparison requires IEEE signed zero, infinities and NaNs"
#endif

namespace wave_lab {
using Samples = gta4_v4f32;
struct Shape { uint32_t count, rows; };
struct Proof {
    uint32_t fixed, mask, zero, opposite, tiny_start, tiny_step, bad;
};
enum Path { control, variant, audit };
using Kernel = Shape (*)(CPU *, Proof *);

static inline uint32_t fpcr() {
#if defined(__aarch64__)
    uint64_t value;
    __asm__ volatile("mrs %0, fpcr" : "=r"(value) :: "memory");
    return uint32_t(value);
#else
    return 0; // Host fixtures only.
#endif
}

// Integer oracle on the operands at point of use. No guest reads. A row may
// have replaced a later coefficient, even in an ordinary two-channel call.
static inline void check(Proof &p, uint32_t row, uint32_t a, uint32_t step,
                         Samples gain, bool fixed) {
    uint32_t bits[4];
    std::memcpy(bits, &gain, sizeof(bits));
    const uint32_t mag = a & 0x7fffffffu, d = step & 0x7fffffffu;
    const bool normal = mag >= 0x800000u && mag < 0x7f800000u;
    const bool same = bits[0] == a && bits[1] == a && bits[2] == a && bits[3] == a;
    if (fixed != (!d && (normal || a == step) && same)) p.bad |= 1;
    p.tiny_start += mag && mag < 0x800000u;
    p.tiny_step += d && d < 0x800000u;
    p.opposite += !mag && !d && a != step;
    if (fixed) {
        ++p.fixed;
        p.zero += !mag;
        if (row < 2) p.mask |= 1u << row;
    }
}

template<Path path>
static __attribute__((noinline)) Shape mix(CPU *c, Proof *proof) {
#pragma clang fp contract(off) exceptions(strict)
    uint32_t src_va = rd32(c->esp + 4u);
    uint32_t dst_va = rd32(c->esp + 8u);
    uint32_t count  = rd32(c->esp + 12u);
    uint32_t rows   = rd32(c->esp + 16u);
    uint32_t p1_va  = rd32(c->esp + 20u);
    uint32_t p2_va  = rd32(c->esp + 24u);
    if (!rows || !count) { c->esp += 4u; return {count, rows}; }

    float inv_n = rdss(0x019788E8u) / (float)(double)count;
    float k1    = rdss(0x01978A24u);
    float k2    = rdss(0x01978A94u);
    float k4    = rdss(0x01978AB8u);
    const auto *src = static_cast<const uint8_t *>(GTA4_PTR(src_va));
    auto *dst_base = static_cast<uint8_t *>(GTA4_PTR(dst_va));
    for (uint32_t row = 0u; row < rows; ++row) {
        float a = rdss(p1_va + 4u * row);
        if (std::isnan(a)) a += a;
        const float delta = (rdss(p2_va + 4u * row) - a) * inv_n;
        const float dv = delta * k4;
        auto *dst = dst_base + size_t(row) * count * 4;
        Samples gain = {a, delta + a, delta * k1 + a, delta * k2 + a};
        const Samples flat = {a, a, a, a};
        bool eligible = false;
        if constexpr (path != control) {
            uint32_t step_bits, start_bits;
            std::memcpy(&step_bits, &dv, sizeof(step_bits));
            std::memcpy(&start_bits, &a, sizeof(start_bits));
            eligible = (step_bits << 1) == 0 && (step_bits == start_bits || std::isnormal(a)) &&
                       !std::memcmp(&gain, &flat, sizeof(gain));
            if constexpr (path == audit) check(*proof, row, start_bits, step_bits, gain, eligible);
        }
        const auto accumulate = [&](bool fixed) {
            for (size_t j = 0; j < count; j += 8) {
                Samples input[2], output[2];
                std::memcpy(input, src + j * 4, sizeof(input));
                std::memcpy(output, dst + j * 4, sizeof(output));
                for (size_t i = 0; i < 2; ++i) {
                    output[i] += input[i] * gain;
                    if (!fixed) gain += dv;
                    if constexpr (path == audit) {
                        // This is the first actual A update. With unchanged FPCR,
                        // identical bits imply the same result at every later step.
                        if (!j && !i && eligible && std::memcmp(&gain, &flat, sizeof(gain)))
                            proof->bad |= 2;
                    }
                    std::memcpy(dst + j * 4 + i * sizeof(Samples), output + i, sizeof(Samples));
                }
            }
        };
        if constexpr (path == variant) {
            if (eligible) { accumulate(true); continue; }
        }
        accumulate(false);
    }
    c->esp += 4u;
    return {count, rows};
}

struct Group {
    uint32_t ordinal, ms, timer, mode, first_b;
    Shape shape[5];
    uint32_t ns[4], fp;
    Proof proof;
};
constexpr uint32_t capacity = 32768;
static Group records[capacity];
enum Gate : uint32_t { idle, open, owned, failed, closed };
static_assert(std::atomic<uint32_t>::is_always_lock_free);
static std::atomic<uint32_t> gate{idle}, published{0};
static thread_local bool mine;
static uint64_t epoch;
static uint32_t seed;
static struct {
    uint32_t calls, rng, index, lane;
} worker;

static inline uint64_t tick() {
    timespec t;
#if defined(__APPLE__)
    if (clock_gettime(CLOCK_UPTIME_RAW, &t)) return 0;
#else
    if (clock_gettime(CLOCK_MONOTONIC, &t)) return 0;
#endif
    return uint64_t(t.tv_sec) * 1000000000 + t.tv_nsec;
}
static inline uint32_t elapsed(uint64_t a, uint64_t b) {
    return a && b >= a && b-a < UINT32_MAX ? uint32_t(b-a) : UINT32_MAX;
}
static inline uint32_t random_bits(uint32_t x) {
    x ^= x << 13;
    x ^= x >> 17;
    return x ^ (x << 5);
}

// Same call site and clocks in both orders and both sham comparisons.
static __attribute__((noinline)) void sample(CPU *c, Group &g, uint32_t i, Kernel fn) {
    const uint64_t before = tick();
    const Shape shape = fn(c, nullptr);
    const uint64_t after = tick();
    g.shape[i] = shape;
    g.ns[i] = elapsed(before, after);
}

static void reject() {
    uint32_t expected = owned;
    gate.compare_exchange_strong(expected, failed);
}

static void dispatch(CPU *c) {
    uint32_t state = gate.load(std::memory_order_acquire);
    if (state != owned && state != open) { mix<control>(c, nullptr); return; }
    if (!mine) {
        uint32_t expected = open;
        if (!gate.compare_exchange_strong(expected, owned)) {
            reject();
            mix<control>(c, nullptr);
            return;
        }
        mine = true;
        worker.rng = seed;
    }

    auto &s = worker;
    ++s.calls;
    if (!s.lane) {
        uint32_t r = s.rng = random_bits(s.rng);
        // Keep both kernels hot, with random gaps independent of voice periods.
        if (r & 255u) {
            ((r & 256u) ? mix<variant> : mix<control>)(c, nullptr);
            return;
        }
        if (s.index == capacity) {
            reject();
            mix<control>(c, nullptr);
            return;
        }
        Group &g = records[s.index];
        g.ordinal = s.calls;
        g.first_b = (r >> 8) & 1;
        uint32_t kind = (r >> 9) & 7;
        g.mode = kind < 2 ? kind + 1 : 0; // mixed, AAAA or BBBB
        uint64_t t = tick();
        g.timer = elapsed(t, tick());
        g.ms = t >= epoch ? uint32_t((t-epoch)/1000000) : UINT32_MAX;
    }
    Group &g = records[s.index];
    if (s.lane < 4) {
        bool label = bool(g.first_b) ^ (s.lane == 1 || s.lane == 2);
        bool b = g.mode ? g.mode == 2 : label;
        sample(c, g, s.lane++, b ? mix<variant> : mix<control>);
        return;
    }
    g.fp = fpcr();
    g.shape[4] = mix<audit>(c, &g.proof);
    if (fpcr() != g.fp) g.proof.bad |= 4;
    s.lane = 0;
    if (g.proof.bad) reject();
    published.store(++s.index, std::memory_order_release);
}
} // namespace wave_lab

extern "C" bool gta4_wave_lab_begin(uint32_t initial) {
    using namespace wave_lab;
    if (!initial || gate.load() != idle) return false;
    std::memset(records, 0, sizeof(records)); // Prefault on the controller.
    epoch = tick();
    if (!epoch) return false;
    seed = initial;
    gate.store(wave_lab::open, std::memory_order_release);
    return true;
}

extern "C" void gta4_native_rage_wave_accum(CPU *c) {
    wave_lab::dispatch(c);
}

// No waiting on the mixer. A single producer publishes immutable complete
// groups. Ignore the unfinished suffix. Never recycle storage in this process.
extern "C" bool gta4_wave_lab_finish(FILE *stream) {
    using namespace wave_lab;
    uint32_t state = gate.exchange(closed);
    if (!stream || (state != owned && state != failed)) return false;
    uint32_t n = published.load(std::memory_order_acquire);
    bool valid = state == owned && n && !records[n-1].proof.bad;
    if (fprintf(stream, "wave1,%u,%u,%u\n", seed, n, valid ? 1u : 0u) < 0)
        return false;
    for (uint32_t k = 0; k < n; ++k) {
        const Group &g = records[k];
        const Proof &p = g.proof;
        if (fprintf(stream, "%u,%u,%u,%u,%u", g.ordinal, g.ms, g.timer, g.mode, g.first_b) < 0)
            return false;
        for (auto shape : g.shape)
            if (fprintf(stream, ",%u,%u", shape.count, shape.rows) < 0) return false;
        if (fprintf(stream, ",%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u\n",
                    g.ns[0], g.ns[1], g.ns[2], g.ns[3], g.fp, p.fixed, p.mask, p.zero,
                    p.opposite, p.tiny_start, p.tiny_step, p.bad) < 0) return false;
    }
    return valid && !ferror(stream);
}
