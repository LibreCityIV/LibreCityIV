/* Compile the reviewed original and local-register bodies with the runtime's
 * actual memory accessors. No game data or game process is used at runtime. */
#include "leaves.c"
#include <stdio.h>
#include <string.h>

typedef void (*leaf)(CPU *);
static const struct { const char *va; leaf base, local; } pairs[] = {
#include "pairs.inc"
};
static CPU state[2];
static uint8_t memory[2][65536];
uint8_t *g_gta4_mem_base;
uint32_t g_image_delta;

static void fill(void *out, size_t count) {
    static uint32_t seed = 0x7468a5ed;
    uint8_t *p = out;
    while (count--) {
        seed = 1664525u * seed + 1013904223u;
        *p++ = seed >> 24;
    }
}

static void setup(unsigned trial) {
    g_gta4_mem_base = memory[0];
    fill(memory[0], sizeof(memory[0]));
    fill(&state[0], offsetof(CPU, ic));
    /* Only ECX and the three pointer arguments can index memory in these leaves.
     * Exercise aligned, unaligned, overlapping and identical input/output spans. */
    unsigned src = 0x1000 + (trial & 15);
    static const int offsets[] = {0x2000, 0, 1, -1, 4, -4, 16, -16};
    unsigned dst = src + offsets[(trial >> 4) & 7];
    unsigned sp = 0xf000 + (trial & 3);
    state[0].ecx = dst;
    state[0].esp = sp;
    uint8_t *const _gta4_m = memory[0];
    wr32(sp + 4, src);
    wr32(sp + 8, (trial & 128) ? src : 0x6000);
    wr32(sp + 12, dst);
    if (trial >= 256) {
        static const uint32_t bits[] = {
            0x7f800001, 0x7fc06789, 0xffc01234, 0x7f800000, 0xff800000, 0x80000000,
            0x00000000, 0x00000001, 0x7f7fffff, 0x00800000, 0x007fffff, 0x3f800000
        };
        unsigned j = trial - 256;
        for (unsigned k = 0; k < 128; ++k) {
            wr32(src + k*4, bits[(k + j) % 12]);
            wr32(dst + k*4, bits[(k + 2*j + 1) % 12]);
            wr32(0x6000 + k*4, bits[(k + j + 2) % 12]);
        }
    }
    memcpy(memory[1], memory[0], sizeof(memory[0]));
    memcpy(&state[1], &state[0], sizeof(CPU));
}

#ifdef REGISTER_TIMINGS
#include <time.h>

static uint64_t nanos(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts)) abort();
    return (uint64_t)ts.tv_sec * 1000000000 + ts.tv_nsec;
}

static void empty(CPU *c) { (void)c; }

static void reset_input(void) {
    memcpy(&state[1], &state[0], offsetof(CPU, ic));
    memcpy(memory[1] + 0x3000, memory[0] + 0x3000, 512);
    /* Include the arguments above entry ESP. 01627500 writes to its first slot. */
    memcpy(memory[1] + 0xefe0, memory[0] + 0xefe0, 64);
}

/* setup(0) uses non-overlapping storage. Writes of the reviewed functions
 * fit in the destination and stack ranges restored inside the loop.
 * The volatile indirect call also keeps the empty-control loop intact. */
static double timing(leaf volatile fn) {
    const unsigned calls = 250000;
    uint64_t begin = nanos();
    for (unsigned i = 0; i < calls; ++i) {
        reset_input();
        fn(&state[1]);
    }
    return (double)(nanos() - begin) / calls;
}

int main(void) {
    for (size_t i = 0; i < sizeof(pairs)/sizeof(pairs[0]); ++i) {
        setup(0);
        g_gta4_mem_base = memory[1];
        const leaf fn[] = {pairs[i].base, pairs[i].local};
        for (int k = 0; k < 2; ++k) {
            fn[k](&state[1]);
            reset_input();
            if (memcmp(memory[0], memory[1], sizeof(memory[0])) ||
                memcmp(&state[0], &state[1], sizeof(CPU))) {
                fprintf(stderr, "incomplete input reset for %s\n", pairs[i].va);
                return 1;
            }
        }
        timing(empty);
        timing(fn[0]);
        timing(fn[1]);
        for (unsigned j = 0; j < 12; ++j) {
            double ns[2];
            unsigned first = j & 1;
            double control = timing(empty);
            ns[first] = timing(fn[first]);
            ns[!first] = timing(fn[!first]);
            printf("%s %u %.4f %.4f %.4f\n", pairs[i].va, j, control, ns[0], ns[1]);
        }
    }
    return 0;
}
#else
int main(void) {
    size_t count = sizeof(pairs)/sizeof(pairs[0]);
    unsigned errors = 0;
    for (size_t i = 0; i < count; ++i) {
        for (unsigned j = 0; j < 512; ++j) {
            setup(j);
            pairs[i].base(&state[0]);
            g_gta4_mem_base = memory[1];
            pairs[i].local(&state[1]);
            if (memcmp(memory[0], memory[1], sizeof(memory[0])) ||
                memcmp(&state[0], &state[1], sizeof(CPU))) {
                if (!errors) fprintf(stderr, "first mismatch %s trial %u\n", pairs[i].va, j);
                ++errors;
            }
        }
    }
    printf("host: %u mismatches / %zu comparisons\n", errors, count * 512);
    return errors != 0;
}
#endif
