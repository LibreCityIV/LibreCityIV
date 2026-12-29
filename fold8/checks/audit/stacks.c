// Fail a real stack or TIB commit without exhausting host memory.
#include <assert.h>
#include <errno.h>
#include <sys/mman.h>

#if !defined(GTA4_FOLD8_CE) || defined(NDEBUG)
#error Build with GTA4_FOLD8_CE and assertions enabled.
#endif

static int fail_commit;
static int probe_protect(void *p, size_t n, int prot) {
    if (fail_commit) {
        fail_commit = 0;
        errno = ENOMEM;
        return -1;
    }
    return mprotect(p, n, prot);
}

#define mprotect probe_protect
#include "../../../runtime/core/mem.c"
#undef mprotect
#include "../../../runtime/core/tls_seh.h"

static void expect_failure(uint32_t size) {
    uint32_t bottom = 123;
    assert(!gta4_stack_alloc(size, &bottom) && !bottom);
}

static void check_tib_retry(const uint32_t *pool) {
    assert(!gta4_tls_init());
    const uint32_t last = GTA4_TIB_MAX_SLOTS - 1;
    const uint32_t offset = GTA4_MIN_THREAD_STACK_SIZE - GTA4_PAGE_SIZE;
    for (unsigned i = 0; i < last; i++)
        assert(gta4_tib_alloc(i + 1, pool[i] + offset, pool[i]) == GTA4_TIB_BASE + i * GTA4_TIB_STRIDE);

    uint32_t bottom = pool[last], top = bottom + offset;
    fail_commit = 1;
    assert(!gta4_tib_alloc(500, top, bottom) && !fail_commit);
    assert(!gta4_mem_query(GTA4_TIB_END - 1, NULL, NULL, NULL));
    uint32_t va = gta4_tib_alloc(501, top, bottom);
    assert(va == GTA4_TIB_END - GTA4_TIB_STRIDE);
    assert(!gta4_tib_alloc(502, top, bottom));

    CPU cpu = {.fs_base = va};
    uint32_t slot = gta4_tls_alloc();
    assert(gta4_tls_set_value(&cpu, slot, 123, NULL));
    assert(gta4_tls_get_value(&cpu, slot, NULL) == 123);
    gta4_tib_free(va);
    assert(gta4_tib_alloc(503, top, bottom) == va);
    assert(rd32(va + GTA4_TIB_OFF_TID) == 503 && !gta4_tls_get_value(&cpu, slot, NULL));
    assert(gta4_tls_free(slot));
    gta4_tib_free(va);
    for (unsigned i = 0; i < last; i++) {
        va = GTA4_TIB_BASE + i * GTA4_TIB_STRIDE;
        assert(rd32(va + GTA4_TIB_OFF_TID) == i + 1 && rd32(va + GTA4_TIB_OFF_STACK_LIMIT) == pool[i]);
        gta4_tib_free(va);
    }
    gta4_tls_shutdown();
}

int main(void) {
    assert(gta4_mem_init() == 0);
    const uint32_t ps = (uint32_t)sysconf(_SC_PAGESIZE);
    const uint32_t min = GTA4_MIN_THREAD_STACK_SIZE;
    const uint32_t count = (GTA4_STACK_END - GTA4_STACK_BASE) / (min + ps);
    uint32_t pool[count], heap[256], bottom;
    expect_failure(UINT32_MAX);
    fail_commit = 1;
    expect_failure(min);
    assert(!fail_commit);

    // Recycle the entire pool, including more than 256 ranges. Keep all live.
    for (unsigned pass = 0; pass < 2; pass++) {
        for (unsigned i = 0; i < count; i++) {
            uint32_t top = gta4_stack_alloc(pass ? min : 0, &pool[i]);
            assert(top && top == pool[i] + min - 4096);
            assert(pool[i] >= GTA4_STACK_BASE + ps && pool[i] < GTA4_STACK_END);
            assert(!gta4_mem_query(pool[i] - 1, NULL, NULL, NULL));
            wr32(pool[i], i + 1);
        }
        for (unsigned i = 0; i < count; i++) {
            assert(rd32(pool[i]) == i + 1);
            if (!pass) gta4_stack_free(pool[i], min);
        }
    }
    gta4_stack_free(pool[0] + ps, min);
    gta4_stack_free(pool[0], min + 1);
    gta4_stack_free(pool[1], min);
    gta4_stack_free(pool[1], min);
    assert(gta4_stack_alloc(min, &bottom) && bottom == pool[1]);
    wr32(bottom, 2);
    fail_commit = 1;
    expect_failure(min); // First heap commit.
    assert(!fail_commit && rd32(pool[0]) == 1);

    for (unsigned i = 0; i < 256; i++) {
        uint32_t top = gta4_stack_alloc(min + 1, &heap[i]);
        assert(heap[i] >= GTA4_HEAP_BASE && !(heap[i] % ps));
        assert(top == heap[i] + min + ps - 4096);
        wr32(heap[i], i + 1);
    }
    gta4_stack_free(heap[0], min);
    expect_failure(min + 1);
    gta4_stack_free(heap[42], min + 1);
    assert(gta4_stack_alloc(min + 1, &bottom) && bottom == heap[42]);
    wr32(bottom, 43);
    expect_failure(min + 1);
    for (unsigned i = 0; i < 256; i++) {
        assert(rd32(heap[i]) == i + 1);
        gta4_stack_free(heap[i], min + 1);
    }
    gta4_heap_stats_t stats;
    gta4_heap_get_stats(&stats);
    assert(stats.cursor_va == GTA4_HEAP_BASE && !stats.free_blocks);
    assert(count >= GTA4_TIB_MAX_SLOTS);
    check_tib_retry(pool);
    for (unsigned i = 0; i < count; i++) {
        assert(rd32(pool[i]) == i + 1);
        gta4_stack_free(pool[i], min);
    }
    gta4_mem_shutdown();
    printf("Guest stacks returned: %u pool, 256 heap, host page %u\n", count, ps);
    return 0;
}
