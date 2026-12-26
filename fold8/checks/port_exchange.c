// Compiled by port_cpu.py. Never call the split variant concurrently.
#include "cpu.h"
#include <assert.h>
#include <pthread.h>
#include <stdio.h>
#include <string.h>

static uint32_t mem[8];
uint8_t *g_gta4_mem_base = (uint8_t *)mem;
static CPU cpu[2];
// Production rejects unaligned words. The separate xchg.c fixture intercepts
// that diagnostic and checks that no guest state changed.
void gta4_recomp_todo(uint32_t address, const char *why) {
    fprintf(stderr, "%08x %s\n", address, why);
    abort();
}
#include "exchange.inc"

enum { N = 100000 };
static uint32_t seen[2][N];
static unsigned char visited[2*N+1];

static void *worker(void *arg) {
    CPU *c = arg;
    size_t i = c - cpu;
    for (unsigned j = 0; j < N; ++j) {
        c->eax = 1 + j + i*N;
        test_ecx(c);
        seen[i][j] = c->eax;
    }
    return NULL;
}

static void mark(uint32_t value) {
    assert(value <= 2*N && !visited[value]);
    visited[value] = 1;
}

int main(void) {
    void (*variants[])(CPU *) = {base_ecx, test_ecx, base_esi, test_esi, base_esp, test_esp};
    for (unsigned k = 0; k < 6; ++k) {
        for (unsigned j = 0; j < 1024; ++j) {
            CPU *c = &cpu[0];
            c->ecx = 4; c->esi = 8; c->esp = 12;
            c->eax = 0x80000000u + j;
            c->cf = j & 1; c->zf = (j >> 1) & 1;
            unsigned slot = 1 + k/2;
            mem[slot] = ~j;
            memcpy(&cpu[1], c, offsetof(CPU, ic));
            cpu[1].eax = ~j;
            variants[k](c);
            assert(mem[slot] == 0x80000000u + j);
            assert(!memcmp(c, &cpu[1], offsetof(CPU, ic)));
        }
    }
    mem[1] = 0;
    cpu[0].ecx = cpu[1].ecx = 4;
    cpu[0].eax = 1;
    cpu[1].eax = 2;
    interleaved(&cpu[0]);
    assert(cpu[0].eax == 0 && cpu[1].eax == 0 && mem[1] == 1);
    puts("SPLIT counterexample: both exchanges return zero, value 2 lost");
    uint8_t *const _gta4_m = g_gta4_mem_base;
    for (unsigned offset = 4; offset <= 16; offset += 4) {
        memset(visited, 0, sizeof(visited));
        wr32(offset, 0);
        cpu[0].ecx = cpu[1].ecx = offset;
        pthread_t threads[2];
        for (unsigned i = 0; i < 2; ++i)
            assert(!pthread_create(&threads[i], NULL, worker, &cpu[i]));
        for (unsigned i = 0; i < 2; ++i) assert(!pthread_join(threads[i], NULL));
        // Returned values and final memory must be a permutation of zero and all inputs.
        mark(rd32(offset));
        for (unsigned i = 0; i < 2; ++i)
            for (unsigned j = 0; j < N; ++j) mark(seen[i][j]);
    }
    puts("PASS: 6144 single exchanges and 800000 two-thread atomic exchanges");
}
