/* Host and Android compilation probe for code emitted by xchg.py. */
#include "cpu.h"
#include <assert.h>
#include <pthread.h>
#include <sched.h>
#include <setjmp.h>
#include <stdio.h>

static uint32_t mem[32], expected[32];
uint8_t *g_gta4_mem_base = (uint8_t *)mem;
static CPU cpu[2];
#include "exchange.inc"

/* Intercept the diagnostic instead of letting the host test process abort. */
static jmp_buf rejected;
static uint32_t bad_address;
void gta4_recomp_todo(uint32_t address, const char *why) {
    assert(bad_address && address == bad_address && strstr(why, "Unaligned XCHG32"));
    longjmp(rejected, 1);
}

static void check_unaligned(uint32_t offset) {
    cpu[0].esp = bad_address = offset;
    cpu[0].eax = 123;
    memcpy(expected, mem, sizeof(mem));
    if (!setjmp(rejected)) {
        x_esp(&cpu[0]);
        assert(0 && "misaligned exchange must stop");
    }
    assert(cpu[0].eax == 123 && cpu[0].esp == offset && !memcmp(mem, expected, sizeof(mem)));
    bad_address = 0;
}

static void check_one(void (*exchange)(CPU *), unsigned slot, uint32_t input) {
    CPU *c = &cpu[0], *want = &cpu[1];
    for (unsigned flags = 0; flags < 128; flags++) {
        c->cf = flags & 1; c->zf = (flags >> 1) & 1; c->sf = (flags >> 2) & 1;
        c->of = (flags >> 3) & 1; c->pf = (flags >> 4) & 1;
        c->af = (flags >> 5) & 1; c->df = flags >> 6;
        c->ecx = 4; c->esi = 8; c->esp = 12; c->fs_base = 20;
        c->eax = input;
        for (unsigned i = 0; i < 32; ++i) mem[i] = 0x80000000u + i + 32 * flags;
        memcpy(expected, mem, sizeof(mem));
        memcpy(want, c, offsetof(CPU, ic));
        if (exchange == x_regs) {
            want->ecx = input;
            want->eax = c->ecx;
        } else if (exchange == x_bytes) {
            want->eax = 0x1234cdabu;
        } else if (exchange == x_stack) {
            expected[slot] = c->esp;
            want->esp = mem[slot];
        } else {
            expected[slot] = input;
            want->eax = mem[slot];
        }
        exchange(c);
        assert(!memcmp(expected, mem, sizeof(mem)) && !memcmp(c, want, offsetof(CPU, ic)));
    }
}

enum { N = 100000 };
static uint32_t seen[2][N], ready;
static unsigned char visited[2*N+1];

static void *worker(void *arg) {
    CPU *c = arg;
    size_t i = c - cpu;
    c->ecx = c->esi = 4;
    __atomic_fetch_add(&ready, 1, __ATOMIC_RELEASE);
    while (__atomic_load_n(&ready, __ATOMIC_ACQUIRE) != 2) sched_yield();
    for (unsigned j = 0; j < N; ++j) {
        c->eax = 1 + j + i*N;
        if (i) x_ecx(c); else x_esi(c);
        seen[i][j] = c->eax;
    }
    return NULL;
}

static void mark(uint32_t value) {
    assert(value <= 2*N && !visited[value]);
    visited[value] = 1;
}

int main(void) {
    /* Deterministically show that both operations can read zero in the old output. */
    cpu[0].ecx = cpu[1].ecx = 4;
    cpu[0].eax = 1; cpu[1].eax = 2;
    x_split(&cpu[0]);
    assert(cpu[0].eax == 0 && cpu[1].eax == 0 && mem[1] == 1);
    puts("SPLIT counterexample: both exchanges return zero, value 2 lost");
    check_one(x_ecx, 1, UINT32_MAX);
    check_one(x_esi, 2, 0);
    check_one(x_esp, 3, 0x80000000u);
    check_one(x_locked, 1, 1);
    check_one(x_base, 4, 16);
    check_one(x_index, 7, 0x80000005u); /* 12 + eax*4 - 4 wraps to 28 */
    check_one(x_stack, 3, 0);
    check_one(x_fs, 6, 1);
    check_one(x_regs, 0, 0x80000001u);
    check_one(x_bytes, 0, 0x1234abcdu);
    for (unsigned i = 1; i < 4; i++) check_unaligned(12 + i);
    mem[1] = 0;
    pthread_t threads[2];
    for (unsigned i = 0; i < 2; ++i)
        assert(!pthread_create(&threads[i], NULL, worker, &cpu[i]));
    for (unsigned i = 0; i < 2; ++i) assert(!pthread_join(threads[i], NULL));
    /* All returned values plus the final value must permute all inputs and zero. */
    mark(mem[1]);
    for (unsigned i = 0; i < 2; ++i)
        for (unsigned j = 0; j < N; ++j) mark(seen[i][j]);
    puts("PASS: 1280 single cases, three unaligned ESP refusals, 200000 threaded exchanges");
}
