/* CE 1.2.0.59. Keep the provenance of one player KO B until IV copies
 * the event's task and finishes the paired animation. No guest writes.
 * The comparison build observes the same calls without changing the gate. */
#include "../core/cpu.h"
#include "../core/mem.h"
#include "../host/fold8_trial.h"
#ifdef GTA4_MAC_DUEL_PROBE
#include <stdlib.h>
#endif

void __real_L_01659FB0(CPU *c);

/* High half: receiver. Low half: aligned task, plus two host-only bits.
 * Concurrent KOs can discard an older candidate, never combine two pairs. */
enum { COPIED = 1u, LEFT = 2u, TAGS = 3u };
static uint64_t candidate;

static int readable(uint32_t p, uint32_t n) {
    uint32_t base, size;
    int prot;
    return p && gta4_mem_query(p, &base, &size, &prot) == 1 && (prot & GTA4_PROT_READ)
        && p >= base && p - base < size && n <= size - (p - base);
}

static int same_pair(uint32_t task, uint32_t ped, unsigned side) {
    if (rd32(GVA(0x01B66FD4u)) || rd8(GVA(0x01B6923Cu))) return 0;
    uint32_t slot = rd32(GVA(0x019C6F14u));
    if (slot >= 32 || !readable(task, 0x58) || !readable(ped, 0x21a)) return 0;
    uint32_t info = rd32(GVA(0x01B38808u) + slot * 4);
    uint32_t actor = rd32(task + 0x2c);
    return actor && actor != ped && readable(info, 0x59c) && rd32(info + 0x598) == actor
        && !rd8(ped + 0x219) && rdf32(ped + 0x1f0) == 0.f && !rd8(task + 0x28)
        && rd32(task + 0x18) == 609 && rd32(task + 0x1c) == (side ? 476u : 475u);
}

static int replace(uint64_t old, uint64_t next) {
    return __atomic_compare_exchange_n(&candidate, &old, next, 0, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE);
}

void __wrap_L_01659FB0(CPU *c) {
    const uint32_t task = c->ecx, sp = STACK_BASE(c) + c->esp, bp = STACK_BASE(c) + c->ebp;
    const uint32_t caller = rd32(sp), src = c->edi, chosen = c->esi;
    uint64_t old = __atomic_load_n(&candidate, __ATOMIC_ACQUIRE);
    if (old && ((uint32_t)old & ~TAGS) == task) {
        /* Any constructor can reuse a slot before the next-child call. */
        replace(old, 0);
        old = 0;
    }
    const int paired = caller == 0x014F16A7u && readable(bp, 16)
        && rd32(bp + 4) == 0x0166472Au && readable(sp, 0x28);
    const uint32_t ped = paired ? rd32(bp + 12) : 0;
    const uint32_t action = paired ? rd32(sp + 0x24) : 0;
    __real_L_01659FB0(c);
    if (!task || (task & TAGS) || c->eax != task) return;

    if (caller == 0x0165A893u && old && ((uint32_t)old & ~TAGS) == src) {
        const uint32_t receiver = old >> 32;
        if ((old & COPIED) || !same_pair(task, receiver, old & LEFT)) {
            replace(old, 0);
            return;
        }
        uint64_t copy = ((uint64_t)receiver << 32) | task | (old & LEFT) | COPIED;
        if (replace(old, copy)) {
#ifdef GTA4_TRIAL_LOG
            GTA4_TRIAL_LOG("duel_clone ms=%u group=%u anim=%u", rd32(GVA(0x01B035B4u)),
                           rd32(task + 0x18), rd32(task + 0x1c));
#endif
        }
        return;
    }
    if (!paired || !readable(action, 0x5d) || (rd8(action + 0x5c) & 128)
        || rdf32(action + 0x54) != 200.f || rd32(action + 0x24) != chosen) return;
    uint32_t result = rd32(action + 0x14);
    if (!readable(result, 4) || !readable(chosen, 0x78)
        || !rd32(chosen + 0x40) || rd16(chosen + 0x44) != 1
        || !(rd32(chosen + 0x74) & 0x200)) return;
    uint32_t id = rd32(result);
    if (id != 0x62223371u && id != 0x0EF75F3Du) return;
    unsigned side = id == 0x62223371u ? LEFT : 0;
    if (!same_pair(task, ped, side) || rd32(action + 0x1c) != rd32(task + 0x2c)
        || rd32(chosen + 0x10) != rd32(task + 0x18) || rd32(chosen + 12) != rd32(task + 0x1c)) return;
    __atomic_store_n(&candidate, ((uint64_t)ped << 32) | task | side, __ATOMIC_RELEASE);
#ifdef GTA4_TRIAL_LOG
    GTA4_TRIAL_LOG("duel_die ms=%u result=%08x group=%u anim=%u", rd32(GVA(0x01B035B4u)),
                   id, rd32(task + 0x18), rd32(task + 0x1c));
#endif
}

#ifdef GTA4_MAC_DUEL_PROBE
int gta4_fall_tracked(uint32_t task, uint32_t ped) {
    const uint64_t old = __atomic_load_n(&candidate, __ATOMIC_ACQUIRE);
    return (old & COPIED) && ((uint32_t)old & ~TAGS) == task && old >> 32 == ped;
}
#endif

/* Called only at the reviewed episode check. Consume once, even if the
 * recipient, caller or mission changed. The normal IV guards still run. */
int gta4_paired_fall(CPU *c) {
    const uint64_t old = __atomic_load_n(&candidate, __ATOMIC_ACQUIRE);
    const uint32_t task = c->ebx, ped = c->edi;
    if (!old || ((uint32_t)old & ~TAGS) != task || !replace(old, 0)) return 0;
    int allow = (old & COPIED) && old >> 32 == ped
        && rd32(STACK_BASE(c) + c->esp + 0x1c) == 0x0151144Au
        && same_pair(task, ped, old & LEFT) && rd32(task + 8);
#ifdef GTA4_MAC_DUEL_PROBE
    /* Keep the right-hand case on stock IV while its forearm can freeze. */
    if (!(old & LEFT) && getenv("GTA4_MAC_LEFT_ONLY")) allow=0;
#endif
#ifdef GTA4_TRIAL_LOG
    GTA4_TRIAL_LOG("paired_fall ms=%u allow=%d", rd32(GVA(0x01B035B4u)), allow);
#endif
    return allow;
}
