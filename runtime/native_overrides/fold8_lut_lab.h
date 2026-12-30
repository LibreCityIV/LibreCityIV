#pragma once

// One opt-in comparison, using the existing scalar and NEON kernels.
static __attribute__((noinline)) uint32_t lut_control(CPU *c) {
    uint32_t work = 0;
    int32_t count   = static_cast<int32_t>(rd32(c->esp + 4u));
    float step      = bits_to_f32_math(rd32(c->esp + 8u));
    float start     = bits_to_f32_math(rd32(c->esp + 12u));
    uint32_t lut_va = rd32(c->esp + 16u);
    uint32_t out_va = rd32(c->esp + 20u);
    if (lut_va && out_va) {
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

static __attribute__((noinline)) uint32_t lut_variant(CPU *c) {
    uint32_t work = 0;
    int32_t count   = static_cast<int32_t>(rd32(c->esp + 4u));
    float step      = bits_to_f32_math(rd32(c->esp + 8u));
    float start     = bits_to_f32_math(rd32(c->esp + 12u));
    uint32_t lut_va = rd32(c->esp + 16u);
    uint32_t out_va = rd32(c->esp + 20u);
    if (lut_va && out_va) {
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
            // Only the positions are independent. An output store may change
            // the next lane's input, even within this group of four.
#if defined(__aarch64__)
            const float32x4_t p = vld1q_f32(pos);
            const int32x4_t ip = vcvtq_s32_f32(p);
            const float32x4_t frac = p - vcvtq_f32_s32(ip);
            const uint16x4_t index = vmovn_u32(vreinterpretq_u32_s32(ip));
            vst1q_f32(pos, p + step4);
#else
            float frac[4];
            uint16_t index[4];
            for (int k = 0; k < 4; ++k) {
                const int32_t ip = static_cast<int32_t>(pos[k]);
                frac[k] = pos[k] - static_cast<float>(ip);
                index[k] = static_cast<uint16_t>(ip);
                pos[k] += step4;
            }
#endif
            for (int k = 0; k < 4; ++k) {
                const float v0 = lut[index[k]];
                const float v1 = lut[index[k] + 1u];
                out[idx_out + k] = v0 + (v1 - v0) * frac[k];
            }
            idx_out += 4;
        } while (idx_out < count);
        work = idx_out;
    }
    c->esp += 4u; /* __cdecl ret */
    return work;
}

// Lab only. Run at most one trial per process. All I/O is on the caller of finish.
#include <cstdio>
#include <ctime>

namespace lut_lab {
using Kernel = uint32_t (*)(CPU *);
static_assert(std::atomic<uint32_t>::is_always_lock_free);
constexpr uint32_t capacity = 32768;
struct Block {
    std::atomic<uint32_t> ready{0};
    uint32_t ms, timer, mode, first_b;
    uint32_t n[4], ns[4];
};
struct State {
    uint32_t rng;
    uint32_t lane;
    Block *block;
};
static thread_local State local{};
static Block records[capacity];
static std::atomic<uint32_t> seed{0}, threads{0}, used{0};
static uint64_t epoch;

static inline uint64_t tick() {
    timespec t;
#if defined(__APPLE__) && !defined(LUT_COARSE_TEST)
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

// Keep one clock bracket and one dynamic call site for all marked lanes.
static __attribute__((noinline)) void sample(CPU *c, State &s, Kernel fn) {
    Block &block = *s.block;
    unsigned i = s.lane;
    if (!i) {
        uint64_t t = tick();
        uint64_t u = tick();
        block.timer = elapsed(t,u);
        block.ms = t >= epoch ? uint32_t((t-epoch)/1000000) : UINT32_MAX;
    }
    const uint64_t before = tick();
    const uint32_t work = fn(c);
    const uint64_t after = tick();
    block.n[i] = work;
    block.ns[i] = elapsed(before,after);
    if (++s.lane == 4) {
        s.lane = 0;
        s.block = nullptr;
        block.ready.store(1, std::memory_order_release);
    }
}
} // namespace lut_lab

// Call begin once, from outside the mixer. Nonzero seed is independent of the game.
extern "C" bool gta4_lut_lab_begin(uint32_t initial) {
    using namespace lut_lab;
    if (!initial || seed.load() || epoch) return false;
    for (auto &entry : records) entry.ready.store(0, std::memory_order_relaxed);
    epoch = tick();
    if (!epoch) return false;
    seed.store(initial, std::memory_order_release);
    return true;
}

extern "C" void gta4_native_lut_lerp4(CPU *c) {
    using namespace lut_lab;
    const uint32_t initial = seed.load(std::memory_order_acquire);
    if (!initial) {
        lut_control(c);
        return;
    }
    State &s = local;
    if (!s.block) {
        if (!s.rng) {
            s.rng = initial ^ (threads.fetch_add(1, std::memory_order_relaxed) * 0x9e3779b9u);
            if (!s.rng) s.rng = 1;
        }
        uint32_t r = s.rng = random_bits(s.rng);
        // Keep both kernels hot even without timers. Random gaps avoid locking to a voice period.
        if (r & 127u) {
            ((r & 128u) ? lut_control : lut_variant)(c);
            return;
        }
        // Preserve the first 24000 complete groups. After the limit, perform
        // ordinary work and defer all output to the end of the road section.
        if (used.load(std::memory_order_relaxed)>=24000) {
            lut_control(c);
            return;
        }
        uint32_t ticket = used.fetch_add(1, std::memory_order_relaxed);
        if (ticket >= capacity) {
            lut_variant(c);
            return;
        }
        s.block = &records[ticket];
        s.block->first_b = (r >> 8) & 1;
        uint32_t kind = (r >> 9) & 7;
        s.block->mode = kind < 2 ? kind + 1 : 0; // 0 mixed, 1 all A, 2 all B
    }
    bool label_b = bool(s.block->first_b) ^ (s.lane == 1 || s.lane == 2);
    bool use_b = s.block->mode ? s.block->mode == 2 : label_b;
    sample(c, s, use_b ? lut_variant : lut_control);
}

// One reader, once, outside the audio path. An in-flight group may be omitted.
// Never read a partial record, retain pointers to guest data or recycle a ticket.
extern "C" bool gta4_lut_lab_finish(FILE *stream) {
    using namespace lut_lab;
    uint32_t initial = seed.exchange(0);
    if (!initial || !stream) return false;
    uint32_t count = used.load();
    uint32_t end = count < capacity ? count : capacity;
    uint32_t full = 0;
    for (uint32_t k = 0; k < end; ++k)
        full += records[k].ready.load(std::memory_order_acquire);
    if (fprintf(stream, "v1,%u,%u,%u,%u\n", initial, threads.load(), count, full) < 0)
        return false;
    // A group can finish while the reader is active. Only emit the declared count.
    for (uint32_t k = 0, sent = 0; k < end && sent < full; ++k) {
        const Block &p = records[k];
        if (!p.ready.load(std::memory_order_acquire)) continue;
        if (fprintf(stream, "%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u\n",
                    p.ms, p.timer, p.mode, p.first_b, p.n[0], p.n[1], p.n[2], p.n[3],
                    p.ns[0], p.ns[1], p.ns[2], p.ns[3]) < 0) return false;
        ++sent;
    }
    return !ferror(stream);
}
