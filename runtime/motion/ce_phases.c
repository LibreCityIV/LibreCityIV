/* CE 1.2.0.59 builds one reference pose per NM clip at load time. Use the
 * same temporary animation frame and root motion composition for subsequent
 * samples. Only the original frame may reach the game's pose matcher. */
#include "ce_phases.h"
#include "../core/cpu.h"
#include <pthread.h>

void __real_L_01206EB0(CPU *);
void __real_L_01206D30(CPU *);

typedef struct {
    uint32_t item, cloud, mask;
    CEGetupPhases phases;
} Clip;

static Clip clips[4];
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static int enabled;

/* The nested skeleton builder is synchronous. Keep work-in-progress private
 * to the loading thread and publish only complete sets of coordinates. */
static _Thread_local struct {
    Clip clip;
    CPU *owner;
    uint32_t sp, last_tick, index, phase;
    int captured;
} build;

void gta4_ce_phases_start(int on) {
    enabled = on;
    memset(&build, 0, sizeof build);
    memset(clips, 0, sizeof clips);
}

static uint32_t sample_tick(void) {
    /* Round each offset independently so short clips also cover the end
     * of the rise instead of losing a fraction of a tick at every step. */
    const unsigned intervals = CE_GETUP_SAMPLES - 1;
    return (build.phase * build.last_tick + intervals / 2) / intervals;
}

int gta4_ce_phases_read(uint32_t item, CEGetupPhases *out) {
    unsigned index = rd32(item + 4) - 0x5cu;
    if (index >= 4 || rd32(item) != 3 || rdss(item + 12) != 0) return 0;
    pthread_mutex_lock(&lock);
    const Clip *clip = &clips[index];
    int ok = clip->item == item && clip->cloud == rd32(item + 16) &&
             clip->mask == rd32(GVA(0x0206D634u));
    if (ok) *out = clip->phases;
    pthread_mutex_unlock(&lock);
    return ok;
}

/* 015FE420 -> 01206EB0 -> 01206D30. The full matrices are still alive
 * here, including both shoulder joints omitted by the 14-point matcher. */
void __wrap_L_01206D30(CPU *c) {
    if (enabled && build.owner == c && rd32(c->esp) == 0x01206F4Fu &&
        c->ebp + 4 == build.sp && c->ecx == build.clip.cloud) {
        uint32_t skel = rd32(c->esp + 4), mask = rd32(c->esp + 8);
        build.captured = mask == build.clip.mask &&
            gta4_ce_pose_skeleton(skel, mask, &build.clip.phases.pose[build.phase]);
        if (build.phase) {
            /* Extra frames have no CE destination. Emulate the append's
             * ret 8, leaving destruction of the temporary skeleton to CE. */
            c->esp += 12;
            return;
        }
    }
    __real_L_01206D30(c);
}

static int begin_clip(CPU *c) {
    uint32_t sp = c->esp, frame = c->ebp;
    if (c->esi != 1 || c->edi || (frame & ~15u) != sp + 0xb0u ||
        rd32(frame + 4) != 0x015FEDB5u || rd32(frame + 16) != 3 ||
        rdss(frame + 12) != 0 || rd32(sp + 4) != sp + 0x9cu ||
        c->ecx != rd32(sp + 0x24) || !c->ecx) return 0;
    unsigned index = rd32(frame + 20) - 0x5cu;
    if (index >= 4) return 0;
    pthread_mutex_lock(&lock);
    clips[index].item = 0;
    pthread_mutex_unlock(&lock);

    uint32_t anim = rd32(frame + 8), mask = rd32(sp + 12);
    if (!anim || !mask || mask != rd32(GVA(0x0206D634u)) ||
        rd32(GVA(0x019D9734u)) != 1 || rd16(anim + 8) < CE_GETUP_SAMPLES) return 0;
    float duration = rdss(anim + 12), tick = rdss(GVA(0x019D9730u));
    if (!(duration >= .25f && duration <= 4 && tick >= .03f && tick <= .035f)) return 0;
    /* Stay short of the loop boundary even with imprecise durations. */
    build.last_tick = (uint32_t)((duration - tick) / tick);
    build.index = index;
    build.phase = 0;
    build.sp = sp;
    build.clip.item = rd32(sp + 0x2c);
    build.clip.cloud = c->ecx;
    build.clip.mask = mask;
    return build.last_tick >= CE_GETUP_SAMPLES - 1 && build.clip.item;
}

void __wrap_L_01206EB0(CPU *c) {
    if (!enabled || rd32(c->esp) != 0x015FE789u || build.owner) {
        __real_L_01206EB0(c);
        return;
    }
    /* Only request another iteration after the inner hook actually ran.
     * Each extra iteration has a unique negative time index. */
    int extra = build.phase && build.phase < CE_GETUP_SAMPLES &&
        c->esp == build.sp && c->esi == 1 && c->edi == 0u - sample_tick() &&
        c->ecx == build.clip.cloud;
    if (!extra && !begin_clip(c)) {
        __real_L_01206EB0(c);
        return;
    }
    build.owner = c;
    build.captured = 0;
    __real_L_01206EB0(c);
    build.owner = NULL;
    if (!build.captured || c->esp != build.sp + 16) {
        build.phase = 0;
        return;
    }
    if (++build.phase < CE_GETUP_SAMPLES) {
        /* 015FE789 decrements ESI (remaining) and EDI (signed ticks before
         * entry). The next iteration samples entry - EDI * tick. Both are
         * local to this loop. No global sample count or clip time changes. */
        c->esi = 2;
        c->edi = 1u - sample_tick();
        return;
    }
    pthread_mutex_lock(&lock);
    clips[build.index] = build.clip;
    pthread_mutex_unlock(&lock);
    build.phase = 0;
}
