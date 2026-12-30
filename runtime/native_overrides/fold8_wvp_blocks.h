#pragma once
/* Private Lab3 diagnostic. Include only from the matrix override.
 * Use the existing FoldProfiler for elapsed and render-thread CPU.
 * Sample process CPU at each third Present to support aligned exclusions. */
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <ctime>
#include <cerrno>

namespace wvp_blocks {
enum { Idle, Starting, Armed, Active, Complete, Invalid };
enum { Same = 1, Pair = 2, Flip = 3, Warm = 144, Count = 5184, Total = Warm + Count };
struct Frame {
    uint32_t frame;
    uint32_t calls, paired, legacy, declined;
    bool use_pair;
    uint64_t process, span;
};
static Frame rows[Total + 1];
static std::atomic<int> stage{Idle};
static unsigned treatment;
static thread_local Frame *current;

static bool selector(unsigned arm, unsigned index) {
    // All parts contain complete groups of 12. Reverse order once in the middle.
    unsigned j = index < Warm ? index : index - Warm;
    unsigned letter = (j / 12) % 4;
    return arm != Same && ((letter == 1 || letter == 2) ^ (j >= Count/2) ^ (arm == Flip));
}
static uint64_t stamp(clockid_t clock) {
    timespec t{};
    if (clock_gettime(clock, &t) != 0) return 0;
    return uint64_t(t.tv_sec)*1000000000 + uint64_t(t.tv_nsec);
}
static inline Frame *record() {
    if (stage.load(std::memory_order_relaxed) != Active) return nullptr;
    Frame *f = current;
    // A render-thread migration invalidates the interval. Use ordinary calls
    // elsewhere. Only the original Present thread ever writes these rows.
    if (!f) {
        int expected = Active;
        stage.compare_exchange_strong(expected, Invalid);
    }
    return f;
}
static void boundary(uint32_t frame) {
    int s = stage.load(std::memory_order_acquire);
    if (s != Armed && s != Active) return;
    if (s == Armed) {
        if (!stage.compare_exchange_strong(s, Active)) {
            stage.store(Invalid);
            return;
        }
        current = rows;
    } else {
        if (!current || current >= rows + Total || current->frame + 1u != frame) {
            stage.store(Invalid);
            return;
        }
        ++current;
    }
    const unsigned i = unsigned(current - rows);
    current->frame = frame;
    current->use_pair = selector(treatment, i);
    if (i%3 == 0) {
        const int saved = errno;
        const uint64_t a = stamp(CLOCK_MONOTONIC);
        current->process = stamp(CLOCK_PROCESS_CPUTIME_ID);
        const uint64_t b = stamp(CLOCK_MONOTONIC);
        errno = saved;
        if (!a || b < a || !current->process || (i && current->process <= rows[i-3].process)) {
            stage.store(Invalid);
            return;
        }
        current->span = b - a;
    }
    if (i == Total) {
        current = nullptr;
        int expected = Active;
        stage.compare_exchange_strong(expected, Complete);
    }
}
} // namespace wvp_blocks

extern "C" bool gta4_wvp_block_start(unsigned arm) {
    using namespace wvp_blocks;
    int expected = Idle;
    if (arm < Same || arm > Flip || !stage.compare_exchange_strong(expected, Starting)) return false;
    treatment = arm;
    stage.store(Armed, std::memory_order_release);
    return true;
}
extern "C" void gta4_wvp_block_present(uint32_t frame) {
    wvp_blocks::boundary(frame);
}
extern "C" bool gta4_wvp_block_stop(FILE *out) {
    using namespace wvp_blocks;
    // Do not touch the render thread's storage until it publishes Complete.
    if (stage.exchange(Invalid) != Complete || !out) return false;
    if (fprintf(out, "blocks1,%u,%u,%u\n", treatment, Warm, Count) < 0) return false;
    for (unsigned i = 0; i <= Total; ++i) {
        const Frame &r = rows[i];
        if (fprintf(out, "%u,%u,%u,%u,%u,%u,%u,%llu,%llu\n", i, r.frame,
                    unsigned(r.use_pair), r.calls, r.paired, r.legacy, r.declined,
                    (unsigned long long)(r.process ? r.process - rows[0].process : 0),
                    (unsigned long long)r.span) < 0) return false;
    }
    return !ferror(out);
}
