/* The inner return has cleared the spin word, but the outer take still
 * owns the lists. Exercise the real CE critical section and shutdown. */
#include "../../../runtime/win32/kernel32_shim.c"
#include "../../../runtime/native_overrides/ce_entity_links.c"
#include <assert.h>
#include <stdatomic.h>

static CPU owner, other;
static const uint32_t word = 0x01F88B40u, section = 0x01C8B1DCu;
static atomic_int stage;
static unsigned returns;

void gta4_pgo_flush_profile(void) { abort(); }
void gta4_tib_free(uint32_t va) { (void)va; abort(); }
void gta4_tls_set_current_cpu(CPU *c) { (void)c; abort(); }

void dispatch(CPU *c, uint32_t va) {
    assert(GTA4_ARG(c, 0) == section);
    if (va == 1) k32_EnterCriticalSection(c);
    else { assert(va == 2); k32_LeaveCriticalSection(c); }
}

void __real_L_01484820(CPU *c) {
    assert(atomic_cmpxchg32(word, 0, 1) == 0);
    ++returns;
    wr32(word, 0);
    if (c == &owner && returns == 1) {
        atomic_store(&stage, 1);
        while (atomic_load(&stage) == 1) sched_yield();
    }
    c->esp += 8;
}

void __real_L_01484710(CPU *c) {
    assert(c == &owner);
    assert(atomic_cmpxchg32(word, 0, 1) == 0);
    if (returns == 4) {
        /* Shutdown during the game's own recursive cleanup entry. */
        gta4_win32_wake_for_shutdown();
        push32(c, section);
        push32(c, 0);
        k32_EnterCriticalSection(c);
        abort();
    }
    for (unsigned i = 1; i <= 2; ++i) {
        push32(c, i);
        push32(c, 0);
        __wrap_L_01484820(c);
        assert(rd32(word) == 1 && returns == i);
    }
    wr32(word, 0);
    c->esp += 12;
}

static void *contender(void *unused) {
    (void)unused;
    while (!atomic_load(&stage)) sched_yield();
    assert(rd32(word) == 0);
    assert(pthread_mutex_trylock(&cs_get_or_create(section)->mtx) == EBUSY);
    atomic_store(&stage, 2);
    __wrap_L_01484820(&other);
    assert(!g_tls_held_cs && returns == 3);
    return NULL;
}

int main(void) {
    g_gta4_mem_base = calloc(1, word + 4);
    assert(g_gta4_mem_base);
    wr32(0x018031cc, 1);
    wr32(0x018031c8, 2);
    owner.esp = 4096;
    other.esp = 8192;
    wr32(owner.esp + 8, 123);
    pthread_t thread;
    assert(!pthread_create(&thread, NULL, contender, NULL));
    __wrap_L_01484710(&owner);
    assert(!pthread_join(thread, NULL));
    assert(!g_tls_held_cs && rd32(word) == 0 && returns == 3);
    assert(owner.esp == 4108 && other.esp == 8200 && rd32(4104) == 123);
    __wrap_L_01484820(&owner);
    assert(rd32(word) == 0 && returns == 4);
    jmp_buf exit_game;
    gta4_win32_set_main_exit_jmpbuf(&exit_game, 1);
    if (!setjmp(exit_game)) {
        __wrap_L_01484710(&owner);
        abort();
    }
    assert(g_tls_held_cs && g_tls_held_cs->depth == 2);
    gta4_win32_set_main_exit_jmpbuf(NULL, 0);
    assert(!g_tls_held_cs && !cs_get_or_create(section)->depth);
    free(g_gta4_mem_base);
}
