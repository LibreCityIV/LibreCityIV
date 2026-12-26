/* IV Complete Edition 1.2.0.59, CTaskSimpleBlendFromNM. Reuse the game's
 * own pose matcher, floor test and standing capsule. Never move a ped. */
#include "ce_getup.h"
#include "ce_phases.h"
#include "ce_sweep.h"
#include "iv_getup.h"
#include "../core/tls_seh.h"

void __real_L_016013E0(CPU *c);
void L_00E57C10(CPU *c);
void L_013E4510(CPU *c);
void L_013E8F50(CPU *c);

static int getup_enabled;

#include "../host/fold8_trial.h"
#ifdef GTA4_TRIAL_LOG
static uint32_t trial_ped(CPU *c) {
    uint32_t sp = c->esp;
    if (!c->fs_base || rd32(sp) != 0x015FF524u) return 0;
    uint32_t hi = FS_RD32(c, GTA4_TIB_OFF_STACK_BASE);
    if (sp < FS_RD32(c, GTA4_TIB_OFF_STACK_LIMIT) || hi < sp || hi - sp < 0x28) return 0;
    return rd32(sp + 0x24);
}
static int trial_player(uint32_t ped) {
    uint32_t slot = rd32(GVA(0x019C6F14u));
    if (!ped || slot >= 32) return 0;
    uint32_t info = rd32(GVA(0x01B38808u) + slot * 4);
    return info && rd32(info + 0x598) == ped;
}
#define GETUP_NOTE(format, ...) do { if (trial_player(ped)) \
    GTA4_TRIAL_LOG("getup ms=%u enabled=%d " format, \
        rd32(GVA(0x01B035B4u)), getup_enabled, __VA_ARGS__); } while (0)
#else
#define GETUP_NOTE(...) ((void)0)
#endif

void gta4_getup_start(int enabled) {
    getup_enabled = enabled;
    gta4_ce_phases_start(enabled);
#ifdef GTA4_TRIAL_LOG
    GTA4_TRIAL_LOG("getup_start enabled=%d", enabled);
#endif
}

static int free_roam(void) {
    return !rd32(GVA(0x01B66FD4u)) && !rd8(GVA(0x01B6923Cu));
}

static int allowed_ped(uint32_t ped) {
    if (rd8(ped + 0x26c) & 4) return 0;
    if (!rd8(ped + 0x219)) return rd8(ped + 0xa60) == 1;
    /* Confirm the local player through the slots used by 01543880 and
     * 015437B0. The player flag alone also admits other player peds. */
    uint32_t slot = rd32(GVA(0x019C6F14u));
    if (slot >= 32) return 0;
    uint32_t info = rd32(GVA(0x01B38808u) + slot * 4);
    return info && rd32(info + 0x598) == ped;
}

/* 01676110 -> 01671B60 -> 015FF3C0 -> 016013E0. The selector has other
 * callers. Match the return chain, saved ped/task and each output slot. */
static int ordinary_getup(CPU *c) {
    uint32_t sp = c->esp, frame = c->ebp;
    if (!c->fs_base || rd32(sp) != 0x015FF524u || !free_roam()) return 0;
    uint32_t lo = FS_RD32(c, GTA4_TIB_OFF_STACK_LIMIT);
    uint32_t hi = FS_RD32(c, GTA4_TIB_OFF_STACK_BASE);
#ifdef GTA4_TRIAL_LOG
    uint32_t ped = trial_ped(c);
#endif
    if (!lo || sp < lo || sp - lo < 0x20000u || hi < sp || hi - sp < 0x1e00u ||
        (frame & ~15u) != sp + 0xc0 || rd32(frame + 4) != 0x01671F32u) {
        GETUP_NOTE("guard=stack below=%u above=%u frame_c0=%d",
                   lo && sp >= lo ? sp-lo : 0, hi >= sp ? hi-sp : 0, (frame & ~15u) == sp + 0xc0);
        return 0;
    }
    uint32_t choose = rd32(frame);
    if (choose != frame + 0xe4 || rd32(choose + 4) != 0x01676258u) {
        GETUP_NOTE("guard=caller choose_e4=%d", choose == frame + 0xe4);
        return 0;
    }
    uint32_t task = rd32(sp + 0x20);
#ifndef GTA4_TRIAL_LOG
    uint32_t ped = rd32(sp + 0x24);
#endif
    if (!task || !ped || rd32(choose + 8) != ped ||
        rd32(sp + 4) != sp + 0x70 || rd32(sp + 8) != frame + 0x34 ||
        rd32(sp + 12) != task + 0x2c || rd32(sp + 16) != task + 0x28 ||
        rd32(sp + 20) != frame + 0x7c || rd32(sp + 24) != frame + 0x80 ||
        rd32(sp + 28) != choose + 0x70 || rd32(choose + 12) != choose + 0x70) {
        GETUP_NOTE("guard=slots task=%d ped=%d pose=%d list=%d group=%d clip=%d aux=%d err=%d mat=%d out=%d",
                   !!task, rd32(choose + 8) == ped, rd32(sp + 4) == sp + 0x70, rd32(sp + 8) == frame + 0x34,
                   rd32(sp + 12) == task + 0x2c, rd32(sp + 16) == task + 0x28,
                   rd32(sp + 20) == frame + 0x7c, rd32(sp + 24) == frame + 0x80,
                   rd32(sp + 28) == choose + 0x70, rd32(choose + 12) == choose + 0x70);
        return 0;
    }

    if (rd32(task) != GVA(0x0186D68Cu)) {
        GETUP_NOTE("guard=vtable player=%u", rd8(ped + 0x219));
        return 0;
    }
    /* 0166F4BC and the local player's ragdoll transition (task 845 at
     * 0166F562) share the ordinary list at 01671E01. Only accept the
     * latter before either output is set. Keep CE's own playback speed. */
    uint32_t mode = rd32(task + 0x24), speed = rd32(task + 0x38);
    int fresh = rd32(task + 0x28) == UINT32_MAX && rd32(task + 0x2c) == UINT32_MAX;
    int ordinary = (!mode && speed == UINT32_MAX) ||
                   (mode == 2 && speed == 0x64 && fresh && rd8(ped + 0x219));
    int ok = ordinary && !rd32(task + 0x1c) &&
           !rd32(task + 0x20) && !rd8(task + 0x3e) && rd32(task + 0x30) == UINT32_MAX &&
           !rd32(task + 0x40) && !rd32(task + 0x50) && allowed_ped(ped);
#ifdef GTA4_TRIAL_LOG
    if (ok) {
        GETUP_NOTE("eligible=1 mode=%u speed=%u fresh=%d", mode, speed, fresh);
    } else {
        GETUP_NOTE("guard=task t1c=%u t20=%d t24=%u t3e=%u t30_set=%d t38=%u fresh=%d "
                   "t40=%d t50=%d ped_ok=%d p26c_4=%d p219=%u pa60=%u",
                   rd32(task+0x1c), !!rd32(task+0x20), mode, rd8(task+0x3e),
                   rd32(task+0x30)!=UINT32_MAX, speed, fresh,
                   !!rd32(task+0x40), !!rd32(task+0x50), allowed_ped(ped),
                   !!(rd8(ped+0x26c)&4), rd8(ped+0x219), rd8(ped+0xa60));
    }
#endif
    return ok;
}

/* Local guest frame below the caller's live stack, including a one-entry
 * view of the existing candidate list. Only CE writes the actual outputs. */
enum { LIST = 0, ITEM = 8, GROUP = 12, CLIP = 16, AUX = 20, ERROR = 24,
       MATRIX = 32, HIT = 96, IGNORE = 192, FRAME_SIZE = 208 };

static int match_one(CPU *c, uint32_t sp, uint32_t tmp, uint32_t item, int commit) {
    wr32(tmp + LIST, tmp + ITEM);
    wr32(tmp + LIST + 4, 0x00010001u);
    wr32(tmp + ITEM, item);
    c->esp = tmp;
    push32(c, commit ? rd32(sp + 28) : tmp + MATRIX);
    push32(c, commit ? rd32(sp + 24) : tmp + ERROR);
    push32(c, commit ? rd32(sp + 20) : tmp + AUX);
    push32(c, commit ? rd32(sp + 16) : tmp + CLIP);
    push32(c, commit ? rd32(sp + 12) : tmp + GROUP);
    push32(c, tmp + LIST);
    push32(c, rd32(sp + 4));
    push32(c, 0x015FF524u);
    __real_L_016013E0(c);
    return c->esp == tmp - 28 && R8L(c->eax) == 1;
}

/* Mirror 0167640B and 0167649F on a scratch copy. The caller still runs
 * both checks and its own eight-direction recovery on the final result. */
static int clearance(CPU *c, uint32_t tmp, uint32_t ped, float *ground) {
    uint32_t pos = tmp + MATRIX + 0x30, hit = tmp + HIT;
    for (unsigned i = 0; i < 3; ++i)
        if (!isfinite(rdf32(pos + 4*i)) || !isfinite(rdf32(pos - 16 + 4*i))) return -1;
    c->esp = tmp;
    c->ecx = hit;
    push32(c, 0x01671D61u);
    L_00E57C10(c);
    if (c->esp != tmp) return -1;
    push32(c, 4);
    push32(c, 0x8e);
    push32(c, hit);
    push32(c, ped);
    c->esp -= 4;
    wrf32(c->esp, rdf32(pos + 8) - 1.2f);
    push32(c, pos);
    push32(c, 0x01676410u);
    L_013E4510(c);
    if (c->esp != tmp - 24 || R8L(c->eax) != 1) return -1;
    *ground = rdf32(hit + 0x18);
    if (!isfinite(*ground) || !isfinite(rdf32(hit + 16)) || !isfinite(rdf32(hit + 20)))
        return -1;
    wr32(pos, rd32(hit + 0x10));
    wr32(pos + 4, rd32(hit + 0x14));
    wrf32(pos + 8, *ground + 1.0f);
    wr32(tmp + IGNORE, ped);
    c->esp = tmp;
    push32(c, UINT32_MAX);
    push32(c, 0xae);
    push32(c, 1);
    push32(c, tmp + IGNORE);
    push32(c, tmp + MATRIX);
    push32(c, 0x016764A4u);
    L_013E8F50(c);
    if (c->esp != tmp - 20 || R8L(c->eax) > 1) return -1;
    return !R8L(c->eax);
}

/* IV has fitted the root to the current ragdoll and adjusted its height
 * to the floor. Sweep from the live pose through samples of that clip. */
static int motion_clear(CPU *c, uint32_t tmp, uint32_t ped, uint32_t item,
                        const CEPose *current, float floor_z) {
    CEGetupPhases phases;
    if (!gta4_ce_phases_read(item, &phases)) return -1;
    CEPose path[CE_GETUP_SAMPLES + 1];
    path[0] = *current;
    for (unsigned i = 0; i < CE_GETUP_SAMPLES; ++i)
        if (!gta4_ce_pose_world(&phases.pose[i], tmp + MATRIX, &path[i+1])) return -1;
    return gta4_ce_sweep(c, tmp - 128, ped, path, CE_GETUP_SAMPLES + 1, floor_z);
}

static void check_alternatives(CPU *c, uint32_t sp) {
    uint32_t list = rd32(sp + 8), task = rd32(sp + 0x20), ped = rd32(sp + 0x24);
    uint32_t clip = rd32(task + 0x28), matrix = rd32(sp + 28);
    unsigned n = rd16(list + 4);
    /* The final six entries at 01671E01..01671EAD are fixed. Only group
     * 3 / 5c..5f share the same continuation at 0167707B. */
    if (rd32(task + 0x2c) != 3 || clip < 0x5c || clip > 0x5f ||
        n < 6 || n > 9 || n > rd16(list + 6)) {
        GETUP_NOTE("skip=group-or-count count=%u", n);
        return;
    }
    uint32_t items[4];
    for (unsigned i = 0; i < 4; ++i) {
        items[i] = rd32(rd32(list) + 4 * (n - 6 + i));
        if (!items[i] || rd32(items[i]) != 3 || rd32(items[i] + 4) != 0x5c + i) {
            GETUP_NOTE("skip=item index=%u", i);
            return;
        }
    }

    CEPose current;
    if (!gta4_ce_pose_compatible(c->edi, rd32(GVA(0x0206D634u))) ||
        !gta4_ce_pose_skeleton(rd32(c->ebp + 8), c->edi, &current)) {
        GETUP_NOTE("skip=skeleton clip=%x", clip);
        return;
    }
    IVGetupEntry stock = {rdss(rd32(sp + 24)), 0};
    if (!isfinite(stock.error) || stock.error < 0) return;
    uint32_t tmp = (sp - FRAME_SIZE) & ~15u;
    float floor_z;
    memcpy(GTA4_PTR(tmp + MATRIX), GTA4_PTR(matrix), 64);
    int standing = clearance(c, tmp, ped, &floor_z);
    int sweep = standing == 1 ? motion_clear(c, tmp, ped, items[clip - 0x5c], &current, floor_z) : -1;
    GETUP_NOTE("clip=%x standing=%d sweep=%d", clip, standing, sweep);
    if (standing < 0 || (standing && sweep != 0)) return;
    uint32_t best = 0;
    float best_error = INFINITY;
    for (unsigned i = 0; i < 4; ++i) {
        if (clip == 0x5c + i) continue;
        if (!match_one(c, sp, tmp, items[i], 0)) {
            GETUP_NOTE("skip=match candidate=%x", 0x5c+i);
            return;
        }
        float error = rdss(tmp + ERROR);
        /* Don't run limb sweeps for a worse fit than a known clear path. */
        if (!isfinite(error) || error < 0) return;
        if (!(error < best_error)) continue;
        /* Keep the 20 cm limit even where IV tries a larger player step.
         * Discard steps and drops instead of forcing a new support height. */
        float x = rdf32(tmp + MATRIX + 0x30) - rdf32(matrix + 0x30);
        float y = rdf32(tmp + MATRIX + 0x34) - rdf32(matrix + 0x34);
        if (!isfinite(x) || !isfinite(y)) return;
        if (x*x + y*y > 0.20f * 0.20f) {
            GETUP_NOTE("skip=distance candidate=%x", 0x5c+i);
            continue;
        }
        /* Would this pose qualify even with a free exit? Ask before
         * touching the level. Actual floor and exit tests still follow. */
        IVGetupEntry pair[] = {stock, {error, 1}};
        if (!iv_getup_entry(pair, 2, 0)) {
            GETUP_NOTE("skip=fit candidate=%x error=%.5f", 0x5c+i, error);
            continue;
        }
        float z;
        int clear = clearance(c, tmp, ped, &z);
        if (clear != 1 || fabsf(z - floor_z) > 0.05f) {
            GETUP_NOTE("skip=exit candidate=%x standing=%d", 0x5c+i, clear);
            if (clear < 0) return;
            continue;
        }
        int clear_path = motion_clear(c, tmp, ped, items[i], &current, z);
        GETUP_NOTE("candidate=%x sweep=%d error=%.5f", 0x5c+i, clear_path, error);
        if (clear_path < 0) return;
        if (!clear_path) continue;
        best_error = error;
        best = items[i];
    }
    if (best && free_roam() && rd32(task + 0x28) == clip &&
        !match_one(c, sp, tmp, best, 1)) {
        /* On a failed match CE only touches the caller's error slot. */
        wrf32(rd32(sp + 24), stock.error);
    }
}

void __wrap_L_016013E0(CPU *c) {
    uint32_t sp = c->esp;
#ifdef GTA4_TRIAL_LOG
    /* Observe the same CE selector in A without running any clearance tests. */
    int ordinary = ordinary_getup(c);
    int eligible = getup_enabled && ordinary;
    uint32_t ped = trial_ped(c);
    uint32_t task = ordinary ? rd32(sp + 0x20) : 0;
#else
    int eligible = getup_enabled && ordinary_getup(c);
#endif
    __real_L_016013E0(c);
#ifdef GTA4_TRIAL_LOG
    if (task && R8L(c->eax) && c->esp == sp + 4) {
        GETUP_NOTE("group=%u stock=%x error=%.5f", rd32(task + 0x2c), rd32(task + 0x28),
                   rdss(rd32(sp + 24)));
    } else {
        GETUP_NOTE("skip=guard ordinary=%d free=%d matched=%d fs=%d returned=%d",
                   ordinary, free_roam(), !!R8L(c->eax), !!c->fs_base, c->esp == sp+4);
    }
#endif
    if (!eligible || R8L(c->eax) != 1 || c->esp != sp + 4) return;

    /* Preserve the original return state, including x87 and SIMD. The
     * trailing per-thread dispatch cache contains no guest registers. */
    unsigned char saved[offsetof(CPU, ic)];
    memcpy(saved, c, sizeof(saved));
    uint32_t last_error = FS_RD32(c, GTA4_TIB_OFF_LAST_ERROR);
    check_alternatives(c, sp);
    GETUP_NOTE("final=%x", rd32(task + 0x28));
    memcpy(c, saved, sizeof(saved));
    FS_WR32(c, GTA4_TIB_OFF_LAST_ERROR, last_error);
}
