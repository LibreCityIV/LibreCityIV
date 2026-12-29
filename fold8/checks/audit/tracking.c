// CE host probe. Exercise the real guest allocations, counters and handle tables.
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include "../../../runtime/core/mem.h"
#include <assert.h>
#include <errno.h>
#include <unistd.h>

static int fail_heap, fail_stream;
static int fail_dup, fail_pread, dup_calls, last_dup, reads, writes;

static int probe_dup(int fd) {
    dup_calls++;
    if (fail_dup) { errno = EMFILE; return -1; }
    return last_dup = dup(fd);
}

static ssize_t probe_pread(int fd, void *buf, size_t n, off_t off) {
    reads++;
    if (fail_pread) { errno = EIO; return -1; }
    return pread(fd, buf, n, off);
}

static ssize_t probe_pwrite(int fd, const void *buf, size_t n, off_t off) {
    writes++;
    return pwrite(fd, buf, n, off);
}

static uint32_t probe_heap(uint32_t size, int zero) {
    return fail_heap ? 0 : gta4_heap_alloc(size, zero);
}

static uint32_t probe_stream(uint32_t size, int zero) {
    return fail_stream ? 0 : gta4_stream_alloc(size, zero);
}

#define gta4_heap_alloc probe_heap
#define gta4_stream_alloc probe_stream
#define dup probe_dup
#define pread probe_pread
#define pwrite probe_pwrite
#include "../../../runtime/win32/kernel32_shim.c"
#undef pwrite
#undef pread
#undef dup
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

static uint32_t view(CPU *cpu, uint32_t mapping, uint32_t size) {
    uint32_t args[] = {mapping, 2, 0, 0, size};
    return call(cpu, k32_MapViewOfFile, args, 5);
}

static int unmap(uint32_t addr) {
    return call(cpus, k32_UnmapViewOfFile, &addr, 1);
}

static int ready;
static uint32_t result[2], contested_mapping;

static void *contend(void *arg) {
    int index = *(int *)arg;
    __atomic_add_fetch(&ready, 1, __ATOMIC_RELEASE);
    while (__atomic_load_n(&ready, __ATOMIC_ACQUIRE) != 2) sched_yield();
    CPU *cpu = &cpus[index + 1];
    result[index] = contested_mapping ? view(cpu, contested_mapping, 4096) : allocate(cpu, 4096);
    if (!result[index]) assert(gta4_get_last_error(cpu) == GTA4_ERROR_NOT_ENOUGH_MEMORY);
    return NULL;
}

static uint32_t last_slot(uint32_t mapping) {
    pthread_t threads[2];
    int indices[] = {0, 1};
    ready = 0;
    contested_mapping = mapping;
    for (int i = 0; i < 2; ++i) assert(!pthread_create(&threads[i], NULL, contend, indices + i));
    for (int i = 0; i < 2; ++i) assert(!pthread_join(threads[i], NULL));
    assert(!result[0] != !result[1]);
    return result[0] ? result[0] : result[1];
}

static uint32_t state(uint32_t address) {
    uint32_t info = cpus->esp - 128;
    uint32_t args[] = {address, info, 28};
    assert(call(cpus, k32_VirtualQuery, args, 3) == 28);
    return rd32(info + 16);
}

static void check_reservation(void) {
    uint32_t reserve[] = {0, 4096, 0x2000, 4};
    uint32_t base = call(cpus, k32_VirtualAlloc, reserve, 4);
    assert(base && state(base) == 0x2000);
    reserve[0] = base;
    assert(!call(cpus, k32_VirtualAlloc, reserve, 4) && state(base) == 0x2000);
    uint32_t commit[] = {base + 4095, 2, 0x1000, 4};
    assert(!call(cpus, k32_VirtualAlloc, commit, 4) && state(base) == 0x2000);
    commit[1] = 1;
    assert(call(cpus, k32_VirtualAlloc, commit, 4) == base && state(base) == 0x1000);
    uint32_t bad[] = {base, 1, 0x8000};
    assert(!call(cpus, k32_VirtualFree, bad, 3) && state(base) == 0x1000);
    bad[2] = 0;
    assert(!call(cpus, k32_VirtualFree, bad, 3) && state(base) == 0x1000);
    uint32_t decommit[] = {base, 4097, 0x4000};
    assert(!call(cpus, k32_VirtualFree, decommit, 3) && state(base) == 0x1000);
    decommit[1] = 4096;
    assert(call(cpus, k32_VirtualFree, decommit, 3) && state(base) == 0x2000);
    assert(call(cpus, k32_VirtualAlloc, commit, 4) == base && state(base) == 0x1000);
    assert(release(base));
}

static void check_allocations(void) {
    uint32_t addresses[4096];
    for (int i = 0; i < 4095; ++i) {
        addresses[i] = allocate(cpus, 4096);
        assert(addresses[i] && !(addresses[i] & 4095u));
        wr32(addresses[i], i);
    }
    for (int round = 0; round < 4; ++round) {
        addresses[4095] = last_slot(0);
        assert(!allocate(cpus, 4096) && !allocate(cpus, 65536));
        assert(gta4_get_last_error(cpus) == GTA4_ERROR_NOT_ENOUGH_MEMORY);
        uint32_t commit[] = {addresses[0], 4096, 0x1000, 4};
        assert(call(cpus, k32_VirtualAlloc, commit, 4) == addresses[0]);
        commit[1]++;
        assert(!call(cpus, k32_VirtualAlloc, commit, 4));
        assert(release(addresses[4095]) && !release(addresses[4095]));
    }
    check_reservation();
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

static void check_views(void) {
    uint32_t create[] = {UINT32_MAX, 0, 4, 0, 65536, 0};
    uint32_t m = call(cpus, k32_CreateFileMappingA, create, 6);
    assert(m);
    uint32_t a[512];
    for (int i = 0; i < 511; ++i) {
        a[i] = view(cpus, m, 4096);
        assert(a[i] && !(a[i] & 4095u));
        wr32(a[i], i);
    }
    for (int round = 0; round < 4; ++round) {
        a[511] = last_slot(m);
        assert(!view(cpus, m, 4096) && !view(cpus, m, 65536));
        assert(gta4_get_last_error(cpus) == GTA4_ERROR_NOT_ENOUGH_MEMORY);
        assert(unmap(a[511]) && !unmap(a[511]) && !unmap(0));
    }
    fail_heap = fail_stream = 1;
    assert(!view(cpus, m, 4096) && !view(cpus, m, 65536));
    fail_heap = 0;
    uint32_t fallback = view(cpus, m, 65536);
    assert(fallback && fallback < GTA4_HEAP_END && unmap(fallback));
    fail_stream = 0;
    uint32_t large = view(cpus, m, 0);
    assert(large >= GTA4_STREAM_POOL_BASE && unmap(large));
    assert(!view(cpus, m, 65537));
    assert(gta4_get_last_error(cpus) == GTA4_ERROR_INVALID_PARAMETER);
    assert(call(cpus, k32_CloseHandle, &m, 1));
    for (int i = 510; i >= 0; --i) {
        assert(rd32(a[i]) == (uint32_t)i && unmap(a[i]));
    }
    check_memory();
    puts("MapViewOfFile 511/512/513, reuse and contention passed");
}

static void check_file_views(void) {
    FILE *f = tmpfile();
    assert(f && pwrite(fileno(f), "A", 1, 0) == 1);
    kobj_t *file;
    uint32_t h = htbl_alloc(HOBJ_FILE, &file);
    assert(h && (file->u.file.fd = dup(fileno(f))) >= 0);
    uint32_t create[] = {h, 0, 4, 0, 65536, 0};
    fail_dup = 1;
    assert(!call(cpus, k32_CreateFileMappingA, create, 6));
    assert(gta4_get_last_error(cpus) == GTA4_ERROR_NOT_ENOUGH_MEMORY);
    fail_dup = 0;

    uint32_t handles[GTA4_MAX_HANDLES], count = 0;
    while ((handles[count] = htbl_alloc(HOBJ_FILE, NULL))) count++;
    assert(count == GTA4_MAX_HANDLES - 2);
    assert(!call(cpus, k32_CreateFileMappingA, create, 6));
    assert(last_dup >= 0 && fcntl(last_dup, F_GETFD) == -1 && errno == EBADF);
    while (count) assert(call(cpus, k32_CloseHandle, &handles[--count], 1));

    dup_calls = 0;
    uint32_t m = call(cpus, k32_CreateFileMappingA, create, 6);
    assert(m && dup_calls == 1);
    fail_dup = fail_pread = 1;
    assert(!view(cpus, m, 4096) && !view(cpus, m, 65536));
    assert(gta4_get_last_error(cpus) == GTA4_ERROR_READ_FAULT && !writes);
    fail_pread = 0;
    check_memory();

    // Overlapping ordinary resource views remain allowed. All positional
    // I/O uses the one mapping descriptor, even after both handles close.
    uint32_t a[512];
    for (int i = 0; i < 512; ++i) {
        uint32_t args[] = {m, i ? 4 : 2, 0, 0, 4096};
        a[i] = call(cpus, k32_MapViewOfFile, args, 5);
        assert(a[i] && rd8(a[i]) == 'A' && !rd8(a[i] + 4095));
    }
    int before = reads;
    assert(!view(cpus, m, 1) && reads == before && dup_calls == 1);
    assert(unmap(a[511]));
    a[511] = view(cpus, m, 1);
    assert(a[511] && rd8(a[511]) == 'A');
    assert(call(cpus, k32_CloseHandle, &h, 1) && call(cpus, k32_CloseHandle, &m, 1));
    assert(fcntl(last_dup, F_GETFD) >= 0);
    for (int i = 511; i > 0; --i) assert(unmap(a[i]));
    wr8(a[0], 'B');
    assert(unmap(a[0]) && writes == 2 && dup_calls == 1);
    assert(fcntl(last_dup, F_GETFD) == -1 && errno == EBADF);
    char ch;
    assert(pread(fileno(f), &ch, 1, 0) == 1 && ch == 'B');
    check_memory();

    fail_dup = 0;
    create[0] = htbl_alloc(HOBJ_FILE, &file);
    assert(create[0] && (file->u.file.fd = dup(fileno(f))) >= 0);
    create[3] = create[4] = UINT32_MAX;
    m = call(cpus, k32_CreateFileMappingA, create, 6);
    assert(m && !view(cpus, m, UINT32_MAX) && !view(cpus, m, 0));
    uint32_t bad[] = {m, 2, UINT32_MAX, UINT32_MAX, 1};
    assert(!call(cpus, k32_MapViewOfFile, bad, 5));
    assert(view(cpus, m, 4096) && view(cpus, m, 65536));
    gta4_win32_shutdown();
    assert(writes == 2 && fcntl(last_dup, F_GETFD) == -1 && errno == EBADF);
    assert(!fclose(f));
    check_memory();
    puts("Descriptor exhaustion, pread error, one descriptor and shutdown passed");
}

int main(void) {
    assert(!gta4_mem_init());
    uint32_t base = gta4_heap_alloc(4096, 1);
    assert(base);
    for (int i = 0; i < 3; ++i) cpus[i].esp = base + (i + 1) * 1024;
    gta4_heap_get_stats(&heap);
    gta4_stream_get_stats(&stream);
    check_allocations();
    check_views();
    check_file_views();
    assert(gta4_heap_free(base));
    gta4_mem_shutdown();
    return 0;
}
