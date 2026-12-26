// CE host probe. Exercise the real guest allocations, counters and handle tables.
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include "../../../runtime/core/mem.h"
#include <assert.h>

static int fail_heap, fail_stream;

static uint32_t probe_heap(uint32_t size, int zero) {
    return fail_heap ? 0 : gta4_heap_alloc(size, zero);
}

static uint32_t probe_stream(uint32_t size, int zero) {
    return fail_stream ? 0 : gta4_stream_alloc(size, zero);
}

#define gta4_heap_alloc probe_heap
#define gta4_stream_alloc probe_stream
#include "../../../runtime/win32/kernel32_shim.c"
#undef gta4_heap_alloc
#undef gta4_stream_alloc

#if !defined(GTA4_FOLD8_CE) || defined(NDEBUG)
#error Build with GTA4_FOLD8_CE and assertions enabled.
#endif

// Only kernel32 owns allocations in this standalone shutdown test.
void gta4_user32_reset(void) {}
void gta4_misc_win32_reset(void) {}
void gta4_crypt_ws2_reset(void) {}
void gta4_offline_trilogy_reset(void) {}

static CPU cpus[3];
static gta4_heap_stats_t heap;
static gta4_stream_stats_t stream;

static void check_memory(void) {
    gta4_heap_stats_t h;
    gta4_stream_stats_t s;
    gta4_heap_get_stats(&h);
    gta4_stream_get_stats(&s);
    assert(h.cursor_va == heap.cursor_va && h.free_blocks == heap.free_blocks &&
           h.free_bytes == heap.free_bytes);
    assert(s.alloc_blocks == stream.alloc_blocks && s.alloc_bytes == stream.alloc_bytes);
}

static uint32_t call(CPU *cpu, void (*fn)(CPU *), const uint32_t *args, size_t count) {
    uint32_t esp = cpu->esp;
    while (count) push32(cpu, args[--count]);
    push32(cpu, 0);
    fn(cpu);
    assert(esp == cpu->esp);
    return cpu->eax;
}

static uint32_t allocate(CPU *cpu, uint32_t size) {
    uint32_t args[] = {0, size, 0x3000, 4};
    return call(cpu, k32_VirtualAlloc, args, 4);
}

static int release(uint32_t addr) {
    uint32_t args[] = {addr, 0, 0x8000};
    return call(cpus, k32_VirtualFree, args, 3);
}

static int ready;
static uint32_t result[2];

static void *contend(void *arg) {
    int index = *(int *)arg;
    __atomic_add_fetch(&ready, 1, __ATOMIC_RELEASE);
    while (__atomic_load_n(&ready, __ATOMIC_ACQUIRE) != 2) sched_yield();
    CPU *cpu = &cpus[index + 1];
    result[index] = allocate(cpu, 4096);
    if (!result[index]) assert(gta4_get_last_error(cpu) == GTA4_ERROR_NOT_ENOUGH_MEMORY);
    return NULL;
}

static uint32_t last_slot(void) {
    pthread_t threads[2];
    int indices[] = {0, 1};
    ready = 0;
    for (int i = 0; i < 2; ++i) assert(!pthread_create(&threads[i], NULL, contend, indices + i));
    for (int i = 0; i < 2; ++i) assert(!pthread_join(threads[i], NULL));
    assert(!result[0] != !result[1]);
    return result[0] ? result[0] : result[1];
}

static void check_allocations(void) {
    uint32_t addresses[4096];
    for (int i = 0; i < 4095; ++i) {
        addresses[i] = allocate(cpus, 4096);
        assert(addresses[i] && !(addresses[i] & 4095u));
        wr32(addresses[i], i);
    }
    for (int round = 0; round < 4; ++round) {
        addresses[4095] = last_slot();
        assert(!allocate(cpus, 4096) && !allocate(cpus, 65536));
        assert(gta4_get_last_error(cpus) == GTA4_ERROR_NOT_ENOUGH_MEMORY);
        uint32_t commit[] = {addresses[0], 4096, 0x1000, 4};
        assert(call(cpus, k32_VirtualAlloc, commit, 4) == addresses[0]);
        commit[1]++;
        assert(!call(cpus, k32_VirtualAlloc, commit, 4));
        assert(release(addresses[4095]) && !release(addresses[4095]));
    }
    fail_heap = fail_stream = 1;
    assert(!allocate(cpus, 4096) && !allocate(cpus, 65536));
    fail_heap = 0;
    uint32_t fallback = allocate(cpus, 65536);
    assert(fallback && fallback < GTA4_HEAP_END && release(fallback));
    fail_stream = 0;
    uint32_t large = allocate(cpus, 65536);
    assert(large >= GTA4_STREAM_POOL_BASE && release(large));
    for (int i = 4094; i >= 0; --i) {
        assert(rd32(addresses[i]) == (uint32_t)i);
        assert(release(addresses[i]));
    }
    assert(!allocate(cpus, UINT32_MAX));
    check_memory();
    uint32_t other = gta4_heap_alloc(8192, 1);
    uint32_t unknown[] = {other, 4096, 0x1000, 4};
    assert(!call(cpus, k32_VirtualAlloc, unknown, 4));
    assert(!release(other) && gta4_heap_size(other) == 8192 && gta4_heap_free(other));
    assert(allocate(cpus, 4096) && allocate(cpus, 65536));
    gta4_win32_shutdown();
    check_memory();
    puts("VirtualAlloc 4095/4096/4097, reuse, contention and shutdown passed");
}

int main(void) {
    assert(!gta4_mem_init());
    uint32_t base = gta4_heap_alloc(4096, 1);
    assert(base);
    for (int i = 0; i < 3; ++i) cpus[i].esp = base + (i + 1) * 1024;
    gta4_heap_get_stats(&heap);
    gta4_stream_get_stats(&stream);
    check_allocations();
    assert(gta4_heap_free(base));
    gta4_mem_shutdown();
    return 0;
}
