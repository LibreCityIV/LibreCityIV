/* IV CE 1.2.0.59. Taking a drawable link can evict a building both when
 * the pool is empty and when insertion into the cleanup list fails.
 * Eviction returns the old link through the same non-recursive spinlock.
 *
 * The cleanup list already has a recursive section, tracked through guest
 * shutdown. Hold it over both operations. These are the only two users of
 * the spin word, including calls through the lifted function table. */
#include "../core/cpu.h"

void __real_L_01484710(CPU *c);
void __real_L_01484820(CPU *c);

static void cleanup_section(CPU *c, uint32_t iat, uint32_t caller) {
    /* Enter/LeaveCriticalSection are void stdcall. Restore the borrowed
     * stack words, including popped arguments on the way out. */
    uint64_t saved = rd64(c->esp - 8);
    push32(c, GVA(0x01C8B1DCu));
    push32(c, caller);
    dispatch(c, rd32(iat));
    wr64(c->esp - 8, saved);
}

static void with_links(CPU *c, gta4_lifted_fn operation) {
    uint32_t caller = rd32(c->esp);
    cleanup_section(c, GVA(0x018031CCu), caller);
    /* Only the current owner can be here with the spin word already set.
     * Let the original inner call take and release it, then restore it
     * before returning to the outer list operation. */
    uint32_t lock = GVA(0x01F88B40u);
    uint32_t held = rd32(lock);
    if (held) wr32(lock, 0);
    operation(c);
    if (held) wr32(lock, held);
    cleanup_section(c, GVA(0x018031C8u), caller);
}

void __wrap_L_01484710(CPU *c) { with_links(c, __real_L_01484710); }
void __wrap_L_01484820(CPU *c) { with_links(c, __real_L_01484820); }
