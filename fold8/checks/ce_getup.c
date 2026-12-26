/* CE builds the reference, composes a temporary skeleton and selects the
 * best pose. Supply synthetic animation tracks, pose errors and collisions. */
#include "tls_seh.h"
#include "ce_getup.h"
#include "ce_pose.h"
#include "ce_phases.h"
#include "ce_sweep.h"
#include <assert.h>
#include <stdio.h>

void __wrap_L_016013E0(CPU *);
uint8_t *g_gta4_mem_base;
uint32_t g_image_delta;
static CPU cpu;
enum { SP = 0x40000, FRAME = SP + 0xcc, CHOOSE = FRAME + 0xe4,
       TASK = 0x10000, PED = 0x11000, MAT = CHOOSE + 0x70, TIB = 0x12000 };

static int occupied, probes, wall, casts;
static float wall_x = -.45f, swing = .30f;
static unsigned queries, fail_at;
static int report_paths;

static void query_reply(CPU *c, int value) {
    /* A non-boolean reply means the result of the query is unknown. */
    c->eax = ++queries == fail_at ? 2 : value;
    c->esp += 4;
}
enum { LIVE = 0x50000, REF = 0x54000, MODEL = 0x58000, ANIM = 0x59000,
       ITEMS = 0x5a000, POOLS = 0x5b000, MEM_SIZE = 0x2500000 };
static unsigned slot, frames, appends;

int gta4_mem_query(uint32_t va, uint32_t *base, uint32_t *length, int *prot) {
    *base = 0x10000; *length = MEM_SIZE - *base; *prot = 3;
    return va >= *base && va < MEM_SIZE;
}

/* The first candidate swings its left shoulder past the wall between
 * identical entry and exit poses. Other clips stay inside the opening. */
static CEPose pose(float t, int local) {
    CEPose p = {0};
    float z = local ? 0 : 1;
    for (unsigned i = 0; i < CE_POSE_COUNT; ++i) p.points[i].z = z + t*.25f;
    p.points[CE_POSE_L_SHOULDER].x = -.2f - (local && !slot && t > .3f && t < .7f ? swing : 0);
    p.points[CE_POSE_R_SHOULDER].x = .2f;
    return p;
}

void L_015FE420(CPU *);
void L_012620E0(CPU *c) { c->eax = MODEL; c->esp += 4; }
void gta4_dispatch_ic_slow(CPU *c, uint32_t target, gta4_ic_slot_t *ic) {
    (void)ic; assert(target == 1); c->eax = 0; c->esp += 4;
}
void L_00D91210(CPU *c) {
    c->eax = rd32(c->esp+4) == 0x14 ? 0x14000 + slot*32 : POOLS + slot*0x80;
    c->esp += 4;
}
void L_015FF830(CPU *c) { c->eax = ITEMS + slot*4; wr16(0x0206D658, slot+1); c->esp += 8; }
void L_010109F0(CPU *c) {
    float t = rdss(c->esp+4);
    assert(c->ecx == ANIM && t >= 0 && t < 1 && (frames ? t > 0 : t == 0));
    CEPose p = pose(t, 1);
    ce_test_skeleton(REF, &p);
    ++frames;
    c->esp += 20;
}
void L_00DF68D0(CPU *c) {
    memcpy(GTA4_PTR(c->ecx), GTA4_PTR(REF+0x100), 0x18);
    c->esp += 16;
}
void __real_L_01206D30(CPU *c) {
    assert(c->ecx == POOLS + slot*0x80 && frames == 1);
    ++appends;
    c->esp += 12;
}
#define STUB(fn, args) void fn(CPU *c) { c->esp += 4 + args; }
STUB(L_01014940, 0)
STUB(L_01014E60, 20)
STUB(L_010159C0, 8)
STUB(L_015FE0C0, 0)
STUB(L_01206C00, 0)
STUB(L_010162F0, 12)
STUB(L_01016380, 12)
STUB(L_0101FAE0, 12)
STUB(gta4_native_cr_skel_update_world_mats, 8)
STUB(L_00DF6980, 0)
STUB(L_00DE1F10, 8)
STUB(gta4_native_atStringHash, 0)
STUB(L_01014AE0, 0)
void L_010162A0(CPU *c) { c->eax = 0; c->esp += 16; }
void L_01015BA0(CPU *c) { c->eax = 0; c->esp += 12; }

static void reference(unsigned i, unsigned expected) {
    slot = i; frames = appends = 0;
    cpu.esp = 0x35000;
    push32(&cpu, 0x5c+i); push32(&cpu, 3); push32(&cpu, 0); push32(&cpu, ANIM);
    push32(&cpu, 0x015FEDB5);
    L_015FE420(&cpu);
    assert(cpu.esp == 0x35000-16 && frames == expected && appends == 1);
    uint32_t item = rd32(ITEMS+i*4), cloud = rd32(item+16);
    assert(item == 0x14000 + i*32 && cloud == POOLS+i*0x80 && rdss(item+12) == 0);
    wrf32(cloud, 0.01f + 0.005f*i); wrf32(cloud + 4, 0.04f*i);
}

#ifdef FOLD8_GETUP_DEMO
/* Only getup_demo.py redirects the call site in the module under test.
 * The path comes directly from motion_clear, before the first sweep. */
static float closest, radius_at_closest;
static int hit_count;
int demo_sweep(CPU *c, uint32_t tmp, uint32_t ped, const CEPose *path, unsigned n, float floor_z) {
    closest = INFINITY;
    hit_count = 0;
    int before = casts;
    int clear = gta4_ce_sweep(c, tmp, ped, path, n, floor_z);
    if (!report_paths) return clear;
    /* Each fixture cloud has a unique fitted root translation. */
    unsigned clip = 0;
    for (unsigned i = 0; i < 4; ++i) {
        uint32_t item = rd32(ITEMS+i*4);
        if (rdss(rd32(item+16)+4) == path[1].points[CE_POSE_PELVIS].x) {
            assert(!clip);
            clip = rd32(item+4);
        }
    }
    assert(clip && n == CE_GETUP_SAMPLES+1 && isfinite(closest) && clear == !hit_count);
    printf("PATH %X %d %d %.6f %.6f %.6f", clip, clear, casts-before, wall_x, closest, radius_at_closest);
    for (unsigned i = 0; i < n; ++i) {
        IVGetupVec p = path[i].points[CE_POSE_L_SHOULDER];
        printf(" %.6f %.6f", p.x, p.z);
    }
    putchar('\n');
    return clear;
}

static void outcome(const char *scenario) {
    printf("OUTCOME %s %X %d %d\n", scenario, rd32(TASK+0x28), casts, probes);
}
#else
#define outcome(scenario) ((void)0)
#endif

void L_013E35E0(CPU *c) {
    uint32_t a = rd32(c->esp+4), b = rd32(c->esp+8);
    assert(rd32(c->esp+16) == PED && rd32(c->esp+24) == 0x8e);
    assert(rd32(c->esp+32) == 1 && rd32(c->esp+36) == 0);
    ++casts;
    float r = rdss(c->esp+12);
    /* CE's moving sphere skips initial overlaps. */
    query_reply(c, wall && rdss(a)-r >= wall_x && rdss(b)-r < wall_x);
#ifdef FOLD8_GETUP_DEMO
    float edge = fminf(rdss(a), rdss(b)) - r;
    if (edge < closest) {
        closest = edge;
        radius_at_closest = r;
    }
    hit_count += c->eax;
#endif
}

void L_01206F80(CPU *c) {
    uint32_t pose = rd32(c->esp + 4), fitted = rd32(c->esp + 8);
    wr32(fitted, rd32(pose + 4));
    fpush(c, rdf32(pose));
    c->esp += 12;
}

void L_01207430(CPU *c) {
    c->eax = rd32(c->esp + 4);
    memset(GTA4_PTR(c->eax), 0, 64);
    wrf32(c->eax, 1); wrf32(c->eax + 0x14, 1); wrf32(c->eax + 0x28, 1);
    wr32(c->eax + 0x30, rd32(c->ecx));
    wrf32(c->eax + 0x38, 0.9f);
    c->esp += 8;
}

void L_00E57C10(CPU *c) { wr32(c->ecx, 0); c->esp += 4; }

void L_013E4510(CPU *c) {
    assert(rd32(c->esp + 12) == PED && rd32(c->esp + 20) == 0x8e);
    uint32_t hit = rd32(c->esp + 16);
    wr32(hit + 16, rd32(rd32(c->esp + 4)));
    wr32(hit + 20, 0);
    wr32(hit + 24, 0);
    query_reply(c, 1);
}

void L_013E8F50(CPU *c) {
    uint32_t m = rd32(c->esp + 4);
    assert(rd32(rd32(c->esp + 8)) == PED && rd32(c->esp + 16) == 0xae);
    assert(rdf32(m + 0x38) == 1.0f);
    ++probes;
    query_reply(c, occupied == 2 || (occupied && rdf32(m + 0x30) == 0));
    c->ebx = 0xdeadbeef;
    FS_WR32(c, GTA4_TIB_OFF_LAST_ERROR, 9);
}

static unsigned choose_with(uint32_t clip, uint32_t group) {
    cpu.esp = SP;
    cpu.ebp = FRAME;
    cpu.ebx = 123;
    cpu.edi = LIVE;
    casts = probes = 0;
    queries = 0;
    wr32(TASK + 0x28, clip);
    wr32(TASK + 0x2c, group);
    __wrap_L_016013E0(&cpu);
    assert(cpu.esp == SP + 4 && cpu.ebp == FRAME && cpu.ebx == 123 && R8L(cpu.eax));
    assert(!FS_RD32(&cpu, GTA4_TIB_OFF_LAST_ERROR) && rd32(TASK + 0x2c) == 3);
    assert(rdf32(MAT + 0x38) == 0.9f);
    return rd32(TASK + 0x28);
}

static unsigned choose(void) { return choose_with(UINT32_MAX, UINT32_MAX); }

int main(void) {
    g_gta4_mem_base = calloc(1, MEM_SIZE);
    assert(g_gta4_mem_base);
    cpu.fs_base = TIB;
    FS_WR32(&cpu, GTA4_TIB_OFF_STACK_LIMIT, 0x18000);
    FS_WR32(&cpu, GTA4_TIB_OFF_STACK_BASE, 0x48000);
    uint32_t args[] = {0x015FF524, SP + 0x70, FRAME + 0x34, TASK + 0x2c,
        TASK + 0x28, FRAME + 0x7c, FRAME + 0x80, MAT, TASK, PED};
    memcpy(GTA4_PTR(SP), args, sizeof(args));
    wr32(FRAME, CHOOSE); wr32(FRAME + 4, 0x01671F32);
    wr32(CHOOSE + 4, 0x01676258); wr32(CHOOSE + 8, PED); wr32(CHOOSE + 12, MAT);
    wr32(TASK, 0x0186D68C); wr32(TASK + 0x30, UINT32_MAX); wr32(TASK + 0x38, UINT32_MAX);
    wr8(PED + 0xa60, 1);
    wr32(FRAME + 0x34, 0x13000); wr32(FRAME + 0x38, 0x100006);
    for (unsigned i = 0; i < 6; ++i) {
        uint32_t item = 0x14000 + 32*i;
        wr32(0x13000 + 4*i, item);
        wr32(item, i == 5 ? 4 : 3); wr32(item + 4, i == 5 ? 0x63 : 0x5c+i);
        wr32(item + 12, i); wr32(item + 16, item + 20);
        wrf32(item + 20, 0.01f + 0.005f*i); wrf32(item + 24, 0.04f*i);
    }
    CEPose current = pose(0, 0);
    ce_test_skeleton(LIVE, &current);
    wr32(FRAME + 8, LIVE+0x100);
    wr32(MODEL, MODEL+0x200); wr32(MODEL+0x2a0, 1); wr32(MODEL+0x100, REF+0x100);
    wr32(0x0206D634, REF); wr32(0x0206D654, ITEMS);
    wr32(0x019D9734, 1); wrf32(0x019D9730, 1.f/30);
    wr16(ANIM+8, 31); wrf32(ANIM+12, 1);
    wr32(0x01C49C78, 1); wr32(PED+0x28, 3<<6); wr32(PED+0x7b0, 1);
    reference(0, 1);
    occupied = 1;
    assert(choose() == 0x5c && !probes);
    gta4_getup_start(1);
    for (unsigned i = 0; i < 4; ++i) reference(i, CE_GETUP_SAMPLES);
    wr8(0x01B6923C, 1);
    assert(choose() == 0x5c && !probes);
    wr8(0x01B6923C, 0);
    assert(choose() == 0x5d && probes == 2 && rd32(FRAME + 0x7c) == 0);
    assert(rdf32(MAT + 0x30) == 0.04f && rdf32(FRAME + 0x80) == 0.015f);
    wr32(0x01B66FD4, 1);
    assert(choose() == 0x5c && !probes);
    wr32(0x01B66FD4, 0);
    wr8(PED + 0x219, 1);
    assert(choose() == 0x5c && !probes);
    wr32(0x01B38808, 0x15000); wr32(0x15598, PED);
    assert(choose() == 0x5d && probes == 2);
    wr32(TASK + 0x24, 2);
    assert(choose() == 0x5c && !probes);
    wr32(TASK + 0x38, 100);
    assert(choose() == 0x5d && probes == 2 && rd32(TASK + 0x38) == 100);
    assert(choose_with(0x5c, UINT32_MAX) == 0x5c && !probes);
    assert(choose_with(UINT32_MAX, 3) == 0x5c && !probes);
    wr32(0x01B66FD4, 1);
    assert(choose() == 0x5c && !probes);
    wr32(0x01B66FD4, 0);
    wr32(TASK + 0x24, 5);
    assert(choose() == 0x5c && !probes);
    wr32(TASK + 0x24, 2);
    wr32(0x15598, PED+4);
    assert(choose() == 0x5c && !probes);
    wr32(0x15598, PED);
    wr8(PED + 0x219, 0);
    assert(choose() == 0x5c && !probes);
    wr32(TASK + 0x24, 0); wr32(TASK + 0x38, UINT32_MAX);
    occupied = 2;
    assert(choose() == 0x5c && probes == 4);
    outcome("enclosed");
    occupied = 0;
    assert(choose() == 0x5c && probes == 1);
    outcome("open");
    wall = 1;
    report_paths = 1;
    assert(choose() == 0x5d && casts && probes == 2);
    report_paths = 0;
    outcome("wall");
    printf("getup shoulder=1 enabled=1 clip=%x casts=%u probes=%u\n",rd32(TASK+0x28),casts,probes);
    gta4_getup_start(0);
    assert(choose()==0x5c && !casts && !probes);
    outcome("off");
    printf("getup shoulder=1 enabled=0 clip=%x casts=%u probes=%u\n",rd32(TASK+0x28),casts,probes);
    gta4_getup_start(1); /* Previous session's phase cache is invalid. */
    assert(choose() == 0x5c && !casts);
    wall_x = -.31f;
    swing = -.015f;
    for (unsigned i = 0; i < 4; ++i) reference(i, CE_GETUP_SAMPLES);
    assert(choose() == 0x5c && probes == 1 && casts);
    swing = .015f;
    reference(0, CE_GETUP_SAMPLES);
    assert(choose() == 0x5d && probes == 2 && casts);
    unsigned complete = queries;
    for (fail_at = 1; fail_at <= complete; ++fail_at) {
        assert(choose() == 0x5c && queries == fail_at);
        assert(rdss(FRAME + 0x80) == .01f && rdss(MAT + 0x30) == 0);
    }
    /* An even better fit becomes available after a valid candidate.
     * The next floor query fails. Discard the partial decision too. */
    wrf32(POOLS + 2*0x80, .013f);
    assert(choose() == 0x5c && queries == complete + 1);
    fail_at = 0;
    assert(choose() == 0x5e);
    for (unsigned i = 1; i < 4; ++i) wrf32(POOLS + i*0x80, .03f);
    assert(choose() == 0x5c && probes == 1);
    printf("recovery: both bends and %u unknown replies checked\n", complete + 1);
    wr32(TASK + 0x24, 5);
    assert(choose() == 0x5c && !probes);
    free(g_gta4_mem_base);
    puts("IV CE get-up phases, shoulder sweep and exit selection passed");
    return 0;
}
