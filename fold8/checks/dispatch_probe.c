/* Standalone core. No registrars, subsystem hooks or generated game code. */
#include "dispatch.h"
#include "mem.h"
#include <assert.h>
#include <pthread.h>
#include <sched.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static size_t capacity;
void *probe_calloc(size_t n, size_t size) {
    assert(n <= 4096); /* The overflow cases must fail before allocation. */
    capacity = n;
    return calloc(n, size);
}

static void first(CPU *c) { c->eax++; }
static void second(CPU *c) { c->eax += 10; }

enum { READERS = 3, PAIRS = 512 };
static _Atomic unsigned readers, published;

static void *call_thunks(void *unused) {
    (void)unused;
    CPU *cpu = calloc(1, sizeof(*cpu));
    assert(cpu);
    atomic_fetch_add_explicit(&readers, 1, memory_order_release);
    for (unsigned i = 0; i < PAIRS; ++i) {
        /* Call existing entries while the writer appends more and rebinds
         * the first import. Each call may see either complete handler. */
        do {
            cpu->eax = 0;
            dispatch(cpu, GTA4_COM_THUNK_BASE);
            dispatch_icall(cpu, GTA4_COM_THUNK_BASE, 0);
            assert(cpu->eax == 2);
            cpu->eax = 0;
            dispatch(cpu, GTA4_IAT_THUNK_BASE);
            dispatch_icall(cpu, GTA4_IAT_THUNK_BASE, 1);
            assert(cpu->eax == 2 || cpu->eax == 11 || cpu->eax == 20);
        } while (atomic_load_explicit(&published, memory_order_acquire) <= i);

        /* Never call an unpublished address. Reuse the IC sites so every
         * new pair also exercises both slow lookups. */
        const uint32_t offset = (i + 1) * 4;
        cpu->eax = 0;
        dispatch(cpu, GTA4_COM_THUNK_BASE + offset);
        dispatch_icall(cpu, GTA4_COM_THUNK_BASE + offset, 2);
        dispatch(cpu, GTA4_IAT_THUNK_BASE + offset);
        dispatch_icall(cpu, GTA4_IAT_THUNK_BASE + offset, 3);
        assert(cpu->eax == ((i & 1) ? 40 : 4));
    }
    free(cpu);
    return NULL;
}

static void parallel_registration(void) {
    assert(!gta4_dispatch_init());
    assert(gta4_register_com_method("test", "fixed", first) == GTA4_COM_THUNK_BASE);
    assert(gta4_register_import("test", "mutable", first) == GTA4_IAT_THUNK_BASE);
    CPU cpu = {0};
    dispatch_icall(&cpu, GTA4_IAT_THUNK_BASE, 0);
    assert(cpu.eax == 1);
    pthread_t threads[READERS];
    for (unsigned i = 0; i < READERS; ++i)
        assert(!pthread_create(&threads[i], NULL, call_thunks, NULL));
    while (atomic_load_explicit(&readers, memory_order_acquire) != READERS) sched_yield();
    for (unsigned i = 0; i < PAIRS; ++i) {
        char name[24];
        snprintf(name, sizeof(name), "method%u", i);
        gta4_shim_fn fn = (i & 1) ? second : first;
        const uint32_t offset = (i + 1) * 4;
        assert(gta4_register_com_method("test", name, fn) == GTA4_COM_THUNK_BASE + offset);
        if (i & 1) {
            uint32_t thunk = 0;
            assert(!gta4_resolve_import("test", name, &thunk));
            assert(thunk == GTA4_IAT_THUNK_BASE + offset);
        }
        assert(gta4_register_import("test", name, fn) == GTA4_IAT_THUNK_BASE + offset);
        assert(gta4_register_import("test", "mutable", fn) == GTA4_IAT_THUNK_BASE);
        atomic_store_explicit(&published, i + 1, memory_order_release);
    }
    for (unsigned i = 0; i < READERS; ++i) assert(!pthread_join(threads[i], NULL));
    /* A warmed IC must not keep the old import after the final replacement. */
    dispatch_icall(&cpu, GTA4_IAT_THUNK_BASE, 0);
    assert(cpu.eax == 11 && !gta4_dispatch_registration_failed());
    gta4_dispatch_shutdown();
}

static void fill(const char *miss) {
    assert(gta4_dispatch_init() == 0);
    assert(capacity > 1 && !(capacity & (capacity - 1)));
    /* Force every key into the final Fibonacci bucket so that even the
     * second insertion must wrap. Save one extra key for full-table misses. */
    uint32_t keys[4097];
    size_t found = 0;
    for (uint32_t va = 1; found <= capacity; ++va) {
        assert(va < GTA4_IAT_THUNK_BASE);
        uint32_t hash = va * 0x9E3779B1u;
        if (((uint64_t)hash * capacity >> 32) == capacity - 1) keys[found++] = va;
    }
    const uint32_t last = keys[capacity - 1], extra = keys[capacity];
    for (size_t i = 0; i < capacity - 1; ++i)
        assert(gta4_dispatch_register_override(keys[i], first) == 0);
    assert(!gta4_dispatch_lookup(last));
    assert(gta4_dispatch_register_override(last, first) == 0);
    for (size_t i = 0; i < capacity; ++i) assert(gta4_dispatch_lookup(keys[i]) == first);
    assert(!gta4_dispatch_lookup(extra) && !gta4_dispatch_lookup(0));
    assert(gta4_dispatch_register_override(last, second) == 0);
    assert(!gta4_dispatch_registration_failed());

    CPU cpu = {0};
    dispatch(&cpu, keys[0]);
    dispatch_jmp(&cpu, last);
    dispatch_icall(&cpu, last, 0);
    dispatch_icall(&cpu, last, 0);
    assert(cpu.eax == 31);
    if (miss) {
        if (!strcmp(miss, "ic")) dispatch_icall(&cpu, extra, 0);
        else dispatch(&cpu, !strcmp(miss, "zero") ? 0 : extra);
        abort(); /* A missed call must have reported the unknown target and exited. */
    }

    assert(gta4_dispatch_register_override(extra, first) != 0);
    assert(gta4_dispatch_registration_failed() && !gta4_dispatch_lookup(extra));
    assert(gta4_dispatch_lookup(last) == second && gta4_dispatch_lookup(keys[0]) == first);
    gta4_dispatch_shutdown();
}

static void invalid_registrations(void) {
    assert(!gta4_dispatch_lookup(1) && gta4_dispatch_register_override(1, first) != 0);
    assert(gta4_dispatch_init() == 0 && !gta4_dispatch_registration_failed());
    assert(gta4_dispatch_register_override(UINT32_MAX, first) == 0);
    assert(gta4_dispatch_lookup(UINT32_MAX) == first);
    assert(gta4_dispatch_register_override(0, first) != 0 && !gta4_dispatch_lookup(0));
    assert(gta4_dispatch_register_override(UINT32_MAX, NULL) != 0);
    assert(gta4_dispatch_lookup(UINT32_MAX) == first);

    assert(gta4_dispatch_init() == 0);
    for (unsigned i = 0; i < 2048; ++i) {
        char name[16];
        snprintf(name, sizeof(name), "import%u", i);
        assert(gta4_register_import("test", name, first) == GTA4_IAT_THUNK_BASE + i * 4);
    }
    assert(gta4_register_import("TEST", "import0", second) == GTA4_IAT_THUNK_BASE);
    assert(!gta4_register_import("test", "extra", first) && gta4_dispatch_registration_failed());
    assert(gta4_dispatch_init() == 0 && !gta4_lookup_proc_address("test", "import0"));
    for (unsigned i = 0; i < 4096; ++i)
        assert(gta4_register_com_method("test", "method", first) == GTA4_COM_THUNK_BASE + i * 4);
    assert(!gta4_register_com_method("test", "extra", first) && gta4_dispatch_registration_failed());
    assert(gta4_dispatch_init() == 0);
    const gta4_shim_fn methods[] = {first};
    assert(!gta4_com_build_vtable("test", NULL, methods, UINT32_MAX));
    assert(gta4_dispatch_init() == 0);
    /* No guest memory was reserved, so allocating even one entry must fail. */
    assert(!gta4_com_build_vtable("test", NULL, methods, 1) && gta4_dispatch_registration_failed());
    gta4_dispatch_shutdown();
}

int main(int argc, char **argv) {
    if (g_gta4_lifted_count) {
        /* Deliberately malformed fixtures. No partially loaded table survives. */
        assert(gta4_dispatch_init() != 0 && !gta4_dispatch_lookup(1));
        assert(gta4_dispatch_registration_failed());
        if (g_gta4_lifted_count > 2) assert(!capacity);
    } else if (argc == 2 && !strcmp(argv[1], "parallel")) {
        parallel_registration();
    } else {
        fill(argc > 1 ? argv[1] : NULL);
        invalid_registrations();
    }
    return 0;
}
