/* Private Android microbenchmark. Run without game processes or tracing.
 * Batches include identical resets of CPU and all guest writes in all modes.
 * Empty batches report the reset + indirect call floor, never subtracted.
 */
#define _GNU_SOURCE
#include <inttypes.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include "cpu.h"

struct patch { uint32_t where, n; const uint8_t *bytes; };
struct interval { uint32_t where, n; };
struct sample {
    const char *name;
    uint32_t ecx, edx;
    gta4_lifted_fn fn[3];
    const struct patch *inputs, *outputs;
    const struct interval *reset;
    uint8_t final_cpu[0x120], final_stack[4096];
};
#include "ce_fold_inputs.h"

#define COUNT(a) (sizeof(a) / sizeof((a)[0]))
_Static_assert(offsetof(CPU, ic) == 0x120, "unexpected CPU fields");
_Static_assert(offsetof(CPU, fpu_cw_xor) == 0x118, "unexpected x87 offset");
static _Alignas(16384) uint8_t guest[STACK + 4096], fresh[STACK + 4096 - DATA], expected[ARENA];
uint8_t *g_gta4_mem_base = guest;
static _Alignas(64) CPU cpu, initial;
static const char *const modes[] = {"base", "ordered", "precise", "empty"};
static const int perms[][3] = {{0,1,2},{2,1,0},{1,2,0},{0,2,1},{2,0,1},{1,0,2}};

static void prepare(const struct sample *s) {
    memset(guest + DATA, 0, ARENA);
    memset(guest + STACK, 0, 4096);
    for (const struct patch *p = s->inputs; p->n; ++p)
        memcpy(guest + p->where, p->bytes, p->n);
    memcpy(fresh, guest + DATA, ARENA);
    memcpy(fresh + STACK - DATA, guest + STACK, 4096);
    memcpy(expected, fresh, ARENA);
    for (const struct patch *p = s->outputs; p->n; ++p)
        memcpy(expected + (p->where - DATA), p->bytes, p->n);
    initial.ecx = s->ecx;
    initial.edx = s->edx;
    initial.esp = ESP;
    initial.fpu_cw_xor = 0x0100;
}

static uint64_t ns(clockid_t type) {
    struct timespec t;
    if (clock_gettime(type, &t)) { perror("clock_gettime"); exit(2); }
    return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

struct timing { uint64_t wall, cpu; int first, last; };

static __attribute__((noinline)) void empty(CPU *p) {
    __asm__ volatile("" : : "r"(p) : "memory");
}

static __attribute__((noinline)) struct timing batch(
        const struct sample *s, gta4_lifted_fn call, int n) {
    int first = sched_getcpu();
    uint64_t begin = ns(CLOCK_MONOTONIC), start = ns(CLOCK_THREAD_CPUTIME_ID);
    for (int i = 0; i < n; ++i) {
        memcpy(&cpu, &initial, offsetof(CPU, ic));
        for (const struct interval *r = s->reset; r->n; ++r)
            memcpy(guest + r->where, fresh + (r->where - DATA), r->n);
        call(&cpu);
    }
    uint64_t ticks = ns(CLOCK_THREAD_CPUTIME_ID) - start;
    uint64_t wall = ns(CLOCK_MONOTONIC) - begin;
    return (struct timing){wall, ticks, first, sched_getcpu()};
}

static void check(const struct sample *s, int mode) {
    if (memcmp(&cpu, s->final_cpu, sizeof(s->final_cpu)) ||
        memcmp(guest + STACK, s->final_stack, 4096) ||
        memcmp(guest + DATA, expected, ARENA)) {
        fprintf(stderr, "state mismatch %s %s\n", s->name, modes[mode]);
        exit(3);
    }
}

static int pin(int argc, char **argv) {
    if (argc == 1) return -1;
    char *end;
    long id = strtol(argv[1], &end, 10);
    if (argc != 2 || end == argv[1] || *end || id < 0 || id >= CPU_SETSIZE) {
        fprintf(stderr, "usage: ce-fold-micro [cpu number]\n");
        exit(2);
    }
    cpu_set_t allowed;
    CPU_ZERO(&allowed);
    CPU_SET(id, &allowed);
    if (sched_setaffinity(0, sizeof(allowed), &allowed) || sched_getcpu() != id) {
        perror("requested CPU unavailable");
        exit(2);
    }
    return (int)id;
}

int main(int argc, char **argv) {
    int pinned = pin(argc, argv);
    uint64_t begin = ns(CLOCK_MONOTONIC);
    for (const struct patch *p = constants; p->n; ++p)
        memcpy(guest + p->where, p->bytes, p->n);

    puts("case,round,position,variant,iterations,cpu_start,cpu_end,cpu_ns,wall_ns");
    for (size_t j = 0; j < COUNT(cases); ++j) {
        const struct sample *s = cases + j;
        prepare(s);
        // Validate both the first call and repeated calls from reset inputs.
        for (int v = 0; v < 3; ++v) {
            batch(s, s->fn[v], 1);
            check(s, v);
            batch(s, s->fn[v], 128);
            check(s, v);
        }
        // Calibrate on all three. Every measured batch uses the same n per case.
        int n = 64;
        for (;;) {
            uint64_t slow = 0;
            for (int v = 0; v < 3; ++v) {
                struct timing t = batch(s, s->fn[v], n);
                if (t.cpu > slow) slow = t.cpu;
                check(s, v);
            }
            if (slow >= 900000 || n >= (1 << 17)) break;
            n *= 2;
        }
        // Each candidate occurs in each position 4 times in 12 rounds.
        for (int round = 0; round < 12; ++round) {
            struct timing row[4];
            const int *order = perms[(j + round) % COUNT(perms)];
            for (int i = 0; i < 4; ++i) {
                int v = i == 3 ? 3 : order[i];
                row[i] = batch(s, i == 3 ? empty : s->fn[v], n);
                if (v != 3) check(s, v);
                if (pinned >= 0 && (pinned != row[i].first || pinned != row[i].last)) {
                    fprintf(stderr, "unexpected CPU migration\n");
                    return 4;
                }
            }
            for (int i = 0; i < 4; ++i) {
                int v = i == 3 ? 3 : order[i];
                printf("%s,%d,%d,%s,%d,%d,%d,%" PRIu64 ",%" PRIu64 "\n",
                       s->name, round, i, modes[v], n, row[i].first, row[i].last,
                       row[i].cpu, row[i].wall);
            }
            if (ns(CLOCK_MONOTONIC) - begin > 7000000000ull) {
                fprintf(stderr, "timeout\n");
                return 5;
            }
        }
        fflush(stdout);
    }
    return 0;
}
