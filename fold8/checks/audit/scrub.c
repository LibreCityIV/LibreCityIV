// Mac regression for the real D3D9 cache and free list. No device or GPU.
#ifdef SCRUB_DELAY
#include <errno.h>
#include <pthread.h>
static void pause_before_publish(void);
static int observe_lock(pthread_mutex_t *lock);
#define pthread_mutex_lock observe_lock
#include "scrub_probe_shim.c" // instrumented temporary copy from scrub_delay.py
#undef pthread_mutex_lock
#else
#include "../../../runtime/d3d9_bridge/d3d9_shim.c"
#endif

static unsigned binds;
static uint32_t device_va = 1, index_va = 100;
static uint32_t bind_result = GTA4_S_OK;

static uint32_t bind_indices(uint32_t device, uint32_t buffer) {
    if (device != device_va || buffer != index_va) abort();
    ++binds;
    return bind_result;
}

#ifndef SCRUB_DELAY
// Fail the two allocation sites separately. Only this standalone variant
// stubs the allocator; SCRUB_DELAY links runtime/core/mem.c.
static uint8_t guest[256];
uint8_t *g_gta4_mem_base = guest;
static int backing_live;

uint32_t gta4_com_alloc(uint32_t size) {
    if (size != 32) abort();
    return 0;
}
uint32_t gta4_heap_alloc(uint32_t size, int zero) {
    if (!zero || backing_live) abort();
    if (size != 16) return 0;
    backing_live = 1;
    return 160;
}
int gta4_heap_free(uint32_t va) {
    if (!backing_live || va != 160) abort();
    backing_live = 0;
    return 1;
}

static int allocation_failures(void) {
    memset(guest, 0xa5, 32);
    if (alloc_d3d_res(1, 16, 0, 0, 0) || backing_live) return 1;
    for (unsigned i = 0; i < 32; ++i) if (guest[i] != 0xa5) return 1;
    gta4_d3d9_recycle_guest_obj(index_va);
    if (alloc_d3d_res(1, 32, 0, 0, 0) || g_com_freelist_cnt != 1) return 1;
    if (alloc_d3d_res(1, 0, 0, 0, 0) != index_va || g_com_freelist_cnt) return 1;
    puts("COM and backing allocation failures: no null writes, leak or lost VA");
    return 0;
}

struct burst { uint32_t first, count; };

static void *release_series(void *arg) {
    // Isolate the queue with one producer and synthetic addresses. Concurrent
    // publishers below enter through gta4_d3d9_recycle_guest_obj itself.
    const struct burst *batch = arg;
    for (uint32_t i = 0; i < batch->count; ++i)
        d3d9_sc_scrub_destroyed_obj(batch->first + i);
    return NULL;
}

static void release_off_thread(uint32_t first, uint32_t count) {
    struct burst batch = {first, count};
    pthread_t producer;
    if (pthread_create(&producer, NULL, release_series, &batch) ||
        pthread_join(producer, NULL)) abort();
}

static int repeated_overflow(void) {
    const uint32_t n = GTA4_SC_SCRUB_CAP;
    // Start a quiescent, empty ring near the unsigned cursor wrap.
    g_sc_scrub_head = g_sc_scrub_tail = UINT32_MAX - n / 2;
    d3d9_sc_invalidate_all_owner(device_va);
    binds = 0;
    if (d3d9_exec_set_indices(device_va, index_va) != GTA4_S_OK || binds != 1) return 2;
    for (unsigned lap = 0; lap < 4; ++lap) {
        unsigned before = binds;
        uint32_t start = g_sc_scrub_head;
        release_off_thread(index_va + 1, n);
        if (g_sc_scrub_head != start + n || g_sc_scrub_overflow) return 1;
        // A full ring of unrelated releases should leave the cache effective.
        if (d3d9_exec_set_indices(device_va, index_va) != GTA4_S_OK || binds != before) return 1;
        release_off_thread(index_va + 1, n);
        release_off_thread(index_va, lap + 1); // Only the dropped VA matches.
        if (g_sc_scrub_head != start + 2 * n || !g_sc_scrub_overflow) return 1;
        if (d3d9_exec_set_indices(device_va, index_va) != GTA4_S_OK || binds != before + 1) return 1;
        if (g_sc_scrub_head != g_sc_scrub_tail || g_sc_scrub_overflow) return 1;
        release_off_thread(index_va, 1);
        if (d3d9_exec_set_indices(device_va, index_va) != GTA4_S_OK || binds != before + 2) return 1;
        if (d3d9_exec_set_indices(device_va, index_va) != GTA4_S_OK || binds != before + 2) return 1;
    }
    release_off_thread(index_va, n + 1);
    __atomic_store_n(&g_sc.in_sb_recording, 1, __ATOMIC_RELEASE);
    d3d9_sc_drain_scrub_ring();
    if (!d3d9_sc_is_sb_recording() || g_sc.ib_valid) return 1;
    __atomic_store_n(&g_sc.in_sb_recording, 0, __ATOMIC_RELEASE);
    puts("4 overflow/recovery cycles, UINT32_MAX wrap and recording state: OK");
    return 0;
}

#else
static pthread_mutex_t gate = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t changed = PTHREAD_COND_INITIALIZER;
static int reserved, resume, serialized;
static _Thread_local int producer_a, producer_b;

static void pause_before_publish(void) {
    if (!producer_a) return;
    pthread_mutex_lock(&gate);
    reserved = 1;
    pthread_cond_signal(&changed);
    while (!resume) pthread_cond_wait(&changed, &gate);
    pthread_mutex_unlock(&gate);
}

static void resume_first(void) {
    pthread_mutex_lock(&gate);
    resume = 1;
    pthread_cond_signal(&changed);
    pthread_mutex_unlock(&gate);
}

// If A holds a lock needed by B, let A publish before B waits for it.
// The render thread holds no shim locks while joining B.
static int observe_lock(pthread_mutex_t *lock) {
    if (producer_b && lock == &g_com_fl_mtx) {
        int rc = pthread_mutex_trylock(lock);
        if (!rc) return 0;
        if (rc != EBUSY) abort();
        serialized = 1;
        resume_first();
    }
    return pthread_mutex_lock(lock);
}

static void *recycle(void *arg) {
    uint32_t va = *(const uint32_t *)arg;
    producer_b = va == index_va;
    producer_a = !producer_b;
    gta4_d3d9_recycle_guest_obj(va);
    return NULL;
}

static void *churn(void *arg) {
    uint32_t *va = arg;
    for (uint32_t i = 0; i <= GTA4_SC_SCRUB_CAP / 2; ++i) {
        gta4_d3d9_recycle_guest_obj(*va);
        *va = alloc_d3d_res(1, 0, 0, 0, 0);
        if (!*va) abort();
    }
    return NULL;
}

static uint32_t bind_com(uint32_t stack) {
    CPU cpu = {.esp = stack};
    push32(&cpu, index_va);
    push32(&cpu, device_va);
    push32(&cpu, 0);
    dev_SetIndices(&cpu);
    if (cpu.esp != stack) abort();
    return cpu.eax;
}

static uint32_t bind_fast(void) {
    uint32_t hr;
    if (!gta4_d3d9_try_fast_set_indices(device_va, index_va, &hr)) abort();
    return hr;
}

static uint32_t reset(uint32_t device, uint32_t pp) {
    if (device != device_va || pp) abort();
    return GTA4_S_OK;
}

void gta4_d3d9_ctab_shutdown(void) {}
void gta4_rp6_shutdown(void) {}

static int delayed_release(void) {
    if (gta4_mem_init()) return 2;
    uint32_t args = gta4_com_alloc(16);
    g_vtbl_device = gta4_com_alloc(4);
    device_va = alloc_d3d_res(g_vtbl_device, 0, 0, 0, 0);
    uint32_t other = alloc_d3d_res(1, 0, 0, 0, 0);
    index_va = alloc_d3d_res(1, 0, 0, 0, 0);
    if (!args || !g_vtbl_device || !device_va || !other || !index_va || other == index_va) return 2;
    if (bind_com(args + 16) != GTA4_S_OK || bind_fast() != GTA4_S_OK || binds != 1) return 2;

    pthread_t first, second;
    if (pthread_create(&first, NULL, recycle, &other)) abort();
    pthread_mutex_lock(&gate);
    while (!reserved) pthread_cond_wait(&changed, &gate);
    pthread_mutex_unlock(&gate);

    // An unpublished release of A must not stall or invalidate the reader.
    if (bind_fast() != GTA4_S_OK || binds != 1) return 2;
    if (pthread_create(&second, NULL, recycle, &index_va) || pthread_join(second, NULL)) abort();
    if (serialized && pthread_join(first, NULL)) abort();
    // Reuse B's exact address through the real free list.
    uint32_t reused = alloc_d3d_res(1, 0, 0, 0, 0);
    if (reused != index_va || bind_fast() != GTA4_S_OK) return 2;
    unsigned at_reuse = binds;
    printf("%s: head=%u tail=%u overflow=%u binds=%u required=2\n",
           serialized ? "B serialized" : "A stalled",
           g_sc_scrub_head, g_sc_scrub_tail, g_sc_scrub_overflow, binds);

    if (!serialized) {
        resume_first();
        if (pthread_join(first, NULL)) abort();
        if (bind_com(args + 16) != GTA4_S_OK) return 2;
        printf("A resumed: head=%u tail=%u overflow=%u binds=%u\n",
               g_sc_scrub_head, g_sc_scrub_tail, g_sc_scrub_overflow, binds);
    }
    // Keep a missed bind distinct from exit 1 on a sanitizer failure.
    if (at_reuse != 2 || g_sc_scrub_head != 2 || g_sc_scrub_tail != 2 || g_sc_scrub_overflow) return 3;
    if (alloc_d3d_res(1, 0, 0, 0, 0) != other || g_com_freelist_cnt) return 2;
    uint32_t a = other, b = index_va;
    for (unsigned lap = 0; lap < 3; ++lap) {
        uint32_t head = g_sc_scrub_head;
        if (pthread_create(&first, NULL, churn, &a) || pthread_create(&second, NULL, churn, &b)) abort();
        // Force two overflows, then exercise reads during concurrent publication.
        if (lap == 2) {
            for (uint32_t i = 0; i < GTA4_SC_SCRUB_CAP; ++i) d3d9_sc_drain_scrub_ring();
        }
        if (pthread_join(first, NULL) || pthread_join(second, NULL)) abort();
        if (!((a == other && b == index_va) || (a == index_va && b == other))) return 2;
        if (g_com_freelist_cnt) return 2;
        if (lap < 2 && (!g_sc_scrub_overflow || g_sc_scrub_head != head + GTA4_SC_SCRUB_CAP)) return 2;
        unsigned before = binds;
        bind_result = GTA4_E_FAIL;
        if (bind_com(args + 16) != GTA4_E_FAIL || binds != before + 1) return 3;
        bind_result = GTA4_S_OK;
        if (bind_fast() != GTA4_S_OK || bind_com(args + 16) != GTA4_S_OK || binds != before + 2) return 3;
        if (g_sc_scrub_tail != g_sc_scrub_head || g_sc_scrub_overflow) return 2;
    }
    unsigned before = binds;
    gta4_d3d9_recycle_guest_obj(index_va);
    if (alloc_d3d_res(1, 0, 0, 0, 0) != index_va || bind_com(args + 16) != GTA4_S_OK || binds != before + 1) return 3;
    // Reset while a release is queued, then reuse its VA and bind again.
    if (pthread_create(&first, NULL, recycle, &index_va) || pthread_join(first, NULL)) abort();
    CPU cpu = {.esp = args + 16};
    push32(&cpu, 0);
    push32(&cpu, device_va);
    push32(&cpu, 0);
    dev_Reset(&cpu);
    if (cpu.eax != GTA4_S_OK || cpu.esp != args + 16 || g_sc.ib_valid) return 2;
    if (alloc_d3d_res(1, 0, 0, 0, 0) != index_va || bind_fast() != GTA4_S_OK || binds != before + 2) return 3;
    if (pthread_create(&first, NULL, recycle, &index_va) || pthread_join(first, NULL)) abort();
    if (!g_com_freelist_cnt || g_sc_scrub_head == g_sc_scrub_tail) return 2;
    gta4_d3d9_shutdown();
    if (g_com_freelist_cnt || g_sc_scrub_head || g_sc_scrub_tail || g_sc_scrub_overflow || g_sc.ib_valid) return 2;
    gta4_mem_shutdown();
    return 0;
}
#endif

int main(void) {
    static const gta4_d3d9_backend_ops_t backend = {
        .dev_set_indices = bind_indices,
#ifdef SCRUB_DELAY
        .dev_reset = reset,
#endif
    };
    g_be = &backend;
    claim_sc_render_thread();
#ifdef SCRUB_DELAY
    return delayed_release();
#else
    int failed = allocation_failures();
    for (uint32_t n = GTA4_SC_SCRUB_CAP - 1; n <= GTA4_SC_SCRUB_CAP + 1; ++n) {
        d3d9_sc_reset_scrub_ring();
        d3d9_sc_invalidate_all_owner(1);
        release_off_thread(index_va, n);
        binds = 0;
        if (d3d9_exec_set_indices(1, 100) != GTA4_S_OK || binds != 1) return 2;
        // The first bind drained the burst. A new release of the same guest
        // address must invalidate it even if the previous burst overflowed.
        release_off_thread(index_va, 1);
        if (d3d9_exec_set_indices(1, 100) != GTA4_S_OK) return 2;
        printf("burst=%u head=%u tail=%u rebinds=%u expected=1\n",
               n, g_sc_scrub_head, g_sc_scrub_tail, binds - 1);
        if (binds != 2 || g_sc_scrub_head != g_sc_scrub_tail || g_sc_scrub_overflow) failed = 1;
    }
    return failed ? failed : repeated_overflow();
#endif
}
