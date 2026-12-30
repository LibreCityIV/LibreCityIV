/* Run CE's original water draw loop and vertex writer. Simulate the GPU
 * boundary and include a native open-water node alongside the new strip. */
#include "cpu.h"
#include "tls_seh.h"
#include "iv_ripples.h"
#include "ripple_trial.h"
#include <assert.h>
#include <stdio.h>

uint8_t *g_gta4_mem_base;
uint32_t g_image_delta;
static CPU cpu;
void L_01433460(CPU *);
enum { RS = 0x02185848, M = 0x01D40EF0, VB = 0x20000, NODE = 0x30000 };
static unsigned local, ocean, last;
static unsigned queries;
static int dry_center, no_hit, reset_during_query;
static enum WetPatch { STREET, STRIP, DIAGONAL, LINE_ONLY, POCKET } narrow;
#ifdef GTA4_PASS953
void gta4_ripple_subject(int);
#endif
CPU *gta4_tls_get_current_cpu(void) { return &cpu; }
void gta4_dispatch_ic_slow(CPU *c, uint32_t target, gta4_ic_slot_t *slot) {
    (void)c; (void)target; (void)slot;
    abort();
}

/* Keep the CE hit constructor and vertical line builder. Stand in only
 * for the physics world, a puddle with dry asphalt east and a curb south. */
void L_010C8880(CPU *c) {
    uint32_t sp = c->esp, line = rd32(sp + 4), hit = rd32(sp + 8);
    assert(rd32(sp) == 0x013E458F && c->ecx == 0xD0000);
    assert(!(hit & 15) && !rd32(hit + 0x48) && rd32(hit + 0x4c) == 0xffff);
    assert(!rd32(sp + 12) && rd32(sp + 16) == 6 && rd32(sp + 20) == UINT32_MAX);
    float x = rdss(line), y = rdss(line + 4), z = 4 - (x - 2)*0.28f/0.96f;
    assert(x == rdss(line + 16) && y == rdss(line + 20));
    assert(fabsf(rdss(line + 8) - z - 0.12f) < 0.00001f);
    assert(fabsf(rdss(line + 24) - z + 0.12f) < 0.00001f);
    wrf32(hit + 0x18, z + (y < 0.65f ? 0.08f : 0));
    int dry = dry_center || x > 2.25f || (narrow == STRIP && x < 1.8f);
    if (narrow == DIAGONAL || narrow == LINE_ONLY) {
        float u = -.6f*(x-2) - .8f*(y-1), v = .8f*(x-2) - .6f*(y-1);
        dry = u < -.20f || u > .25f || v < -.35f || (narrow == LINE_ONLY && y != 1);
    }
    if (narrow == POCKET) dry = x < 1.92f || x > 2.31f || y < .82f || y > 1.10f;
    wr32(hit + 0x48, 0x1000000 | (dry ? 8 : x < 2 ? 97 : 96));
    ++queries;
    if (reset_during_query) {
        reset_during_query = 0;
        gta4_ripples_start(1);
    }
    c->eax = !no_hit;
    c->esp += 36;
    FS_WR32(c, GTA4_TIB_OFF_LAST_ERROR, 99);
}
#define STUB(fn) void fn(CPU *c) { c->esp += 4; }
STUB(L_01463040)
STUB(L_00DC2B60)
STUB(__real_L_0144F670)
STUB(L_01461A70)
STUB(L_01788AAE)
STUB(L_01461850)
void L_00DC2BE0(CPU *c) { wr32(RS, 2); c->esp += 4; }
void L_00DC2C20(CPU *c) { wr32(RS + 4*rd32(c->esp+4), rd32(c->esp+8)); c->esp += 4; }
void L_01462B40(CPU *c) { assert(rd32(c->esp+4) == 42); c->esp += 4; }
void L_01463560(CPU *c) { assert(rd32(c->esp+4) == 23 && !rd32(c->esp+8)); c->esp += 4; }
void L_00DD6280(CPU *c) {
    assert(rd32(c->esp+4) == 4);
    wr32(0x024DF718, 0);
    wr32(0x024DF71C, rd32(c->esp+8));
    wr32(0x024DF724, rd32(RS + 24*4) ? VB + 0x4000 : VB);
    c->esp += 4;
}
void L_00DC7950(CPU *c) {
    unsigned n = rd32(0x024DF718);
    assert(n == rd32(0x024DF71C));
    if (rd32(RS + 24*4)) {
        assert(rd32(RS + 24*4) == 16 && rd32(RS) == 2 && n == 20);
        ++ocean;
    } else {
        assert(!rd32(RS) && n && n % 6 == 0);
        ++local;
        last = n;
    }
    c->esp += 4;
}

static void render(unsigned ms, unsigned vertices) {
    local = ocean = last = 0;
    wr32(0x01B035B4, ms);
    cpu.esp = 0x10000;
    cpu.ecx = M;
    push32(&cpu, 0x01433B7D);
    L_01433460(&cpu);
    assert(cpu.esp == 0x10000 && !rd32(RS + 19*4));
    assert(ocean == 1 && local == !!vertices && last == vertices);
}

#ifdef GTA4_CONTACT_MOTION
/* Pass the same player step through the wrapper, projection, edge query
 * and CE water draw. The stock emitter has its own test in ripple_contacts.c. */
void __wrap_L_015DDBC0(CPU *);
void __real_L_015DDBC0(CPU *c) { c->esp+=40; }
static void check_motion(void) {
    enum { PED=0x100000, FOOT=0x102000, INFO=0x106000, WATER=0x02068DE0+12+34*0x68 };
    const struct {
        const char *name;
        unsigned on, material, mode, dry, miss, rays, vertices;
        float wet;
    } cases[]={
        {"control",     0,97,2,0,0,9,0,1},
        {"control_edge",0,97,2,1,0,1,0,1},
        {"walk",        1,97,2,0,0,9,6,1},
        {"run",         1,96,3,0,0,9,6,1},
        {"sprint",      1,97,4,0,0,9,6,1},
        {"dry_sole",    1,97,2,1,0,1,0,1},
        {"no_hit",      1,97,2,0,1,1,0,1},
        {"dry_weather", 1,97,2,0,0,0,0,0},
        {"idle",        1,97,1,0,0,0,0,1},
        {"open_water",  1,98,2,0,0,0,0,1}
    };
    wr32(0x01B38808,INFO); wr32(INFO+0x598,PED);
    wr32(PED+0x24,32);
    wrf32(PED+0xac0,2); wrf32(PED+0xac4,1); wrf32(PED+0xac8,4);
    wrf32(PED+0xb00,.28f); wrf32(PED+0xb08,.96f);
    wrf32(FOOT+0x30,2); wrf32(FOOT+0x34,1); wrf32(FOOT+0x38,4.07f);
    wrf32(WATER+0x60,.99f);
    for (unsigned i=0;i<sizeof cases/sizeof cases[0];++i) {
        unsigned before=queries, ms=1000+1000*i;
        gta4_ripples_start(cases[i].on);
        wrf32(0x01C6DE98,cases[i].wet);
        dry_center=cases[i].dry;
        no_hit=cases[i].miss;
        wr32(PED+0xb80,cases[i].mode);
        cpu.esp=0x80000;
        wr32(0x01B035B4,ms);
        for (int k=0;k<5;k++) push32(&cpu,0);
        push32(&cpu,FOOT); push32(&cpu,cases[i].material);
        push32(&cpu,WATER); push32(&cpu,PED); push32(&cpu,0x01380A75);
        __wrap_L_015DDBC0(&cpu);
        assert(cpu.esp==0x80000 && queries-before==cases[i].rays);
        render(ms+200,cases[i].vertices);
        if (cases[i].vertices) {
            /* The car scene cannot submit even a live pedestrian's wave. */
            gta4_ripple_subject(1);
            render(ms+200,0);
            gta4_ripple_subject(3);
            render(ms+200,6);
            gta4_ripple_subject(0);
        }
        printf("case=%s rays=%u vertices=%u\n",cases[i].name,queries-before,last);
    }
}
#endif

static void step(unsigned ms, unsigned source, unsigned mode) {
    gta4_ripple_contact(ms, source, mode, 2, 1, 4, .28f, 0, .96f, &cpu);
}

static void check_curb(void) {
#ifdef GTA4_PASS953
    /* A hidden pedestrian can use the centre before the player. The
     * second sole was never sampled, even though it is also on water. */
    gta4_ripples_start(1);
    gta4_ripple_subject(3);
    cpu.esp = 0x80000;
    gta4_ripple_trial.kind = 2;
    gta4_ripple_contact(9500, 2, 2, 2, 1.8f, 4, .28f, 0, .96f, &cpu);
    assert(!strcmp(gta4_ripple_trial.result, "created"));
    unsigned used = queries;
    gta4_ripple_trial.kind = 3;
    step(9500, 1, 2);
    assert(queries == used && !strcmp(gta4_ripple_trial.result, "tick_limit"));
    render(9500, 0);
    cpu.esp = 0x80000;
    dry_center = 1;
    step(9517, 1, 2);
    assert(queries == used + 1 && !strcmp(gta4_ripple_trial.result, "edge"));
    dry_center = 0;
    step(9517, 1, 2);
    assert(queries == used + 9 && !strcmp(gta4_ripple_trial.result, "created"));
    render(9517, 6);
    assert(rdss(VB+16) == 1);
    gta4_ripple_subject(0);
#endif
    /* A sole on asphalt and one in the puddle. Keep the same centre,
     * age and clip on this slope regardless of callback order. */
    for (unsigned wet_first = 0; wet_first < 2; ++wet_first) {
        unsigned ms = 10000 + wet_first*1000, before = queries;
        gta4_ripples_start(1);
        cpu.esp = 0x80000;
        if (wet_first) step(ms, 1, 2);
        gta4_ripple_contact(ms, 1, 2, 2.3f, 1, 4 - .3f*.28f/.96f, .28f, 0, .96f, &cpu);
        if (!wet_first) step(ms, 1, 2);
        render(ms, 6);
        assert(queries-before == 9 && rdss(VB+12) == 2 && rdss(VB+28) == .085f);

        /* Rejected requests must not evict a live wave, even when
         * followed by a repeat of the original contact. */
        cpu.esp = 0x80000;
        dry_center = 1;
        for (unsigned i = 0; i < 12; ++i) step(ms+33, 2+i, 2);
        dry_center = 0;
        render(ms+33, 6);
        cpu.esp = 0x80000;
        step(ms+50, 1, 2);
        assert(queries-before == 11);
        render(ms+340, 6);
        assert(fabsf(rdss(VB+28) - .384f) < 1e-5f && rdss(VB) == 2.1375f);
        assert(rdss(VB+2*36+4) == .725f);
        render(ms+680, 0);
    }

    /* A wet hit returning after a scene reset belongs to the old scene. */
    cpu.esp = 0x80000;
    reset_during_query = 1;
    step(12000, 1, 2);
    assert(!reset_during_query);
    render(12000, 0);
    cpu.esp = 0x80000;
    step(12033, 1, 2);
    render(12033, 6);

    /* Two soles in one tick. Vary the dry foot position and order.
     * On the diagonal +Y misses. In the pocket both Y half-rays miss.
     * The line control has no wet Y extent on either side. */
    static const struct { enum WetPatch shape; float x, y; } cases[] = {
        {STRIP, 2.3f, 1}, {DIAGONAL, 1.82f, .76f}, {LINE_ONLY, 1.82f, .76f}, {POCKET, 2.32f, 1}
    };
    for (unsigned n = 0; n < 2 * (sizeof cases / sizeof cases[0]); ++n) {
        unsigned ms = 13000 + n*1000, before = queries, wet_first = n % 2;
        narrow = cases[n/2].shape;
        float x = cases[n/2].x, y = cases[n/2].y;
        gta4_ripples_start(1);
        cpu.esp = 0x80000;
        if (wet_first) step(ms, 1, 2);
        gta4_ripple_contact(ms, 1, 2, x, y, 4 - (x-2)*.28f/.96f, .28f, 0, .96f, &cpu);
        if (!wet_first) step(ms, 1, 2);
        assert(queries-before == 9);
        for (unsigned dt = 0; dt <= 34; dt += 17) {
            render(ms+dt, narrow == LINE_ONLY ? 0 : 6);
            if (!last) continue;
            assert(rdss(VB+12) == 2 && rdss(VB+16) == 1);
            assert(rdss(VB) > rdss(VB+3*36) && rdss(VB+4) > rdss(VB+2*36+4));
            for (unsigned i = 0; i < 6; ++i) {
                float a = rdss(VB+i*36)-2, b = rdss(VB+i*36+4)-1;
                float u = narrow == STRIP ? a : -.6f*a - .8f*b;
                float v = narrow == STRIP ? b : .8f*a - .6f*b;
                if (narrow == POCKET) assert(a >= -.08f && a <= .31f && b >= -.18f && b <= .1f);
                else assert(u >= -.20f && u <= .25f && v >= -.35f);
            }
        }
        if (narrow == POCKET) {
            render(ms+340, 6);
            assert(rdss(VB) == 2.275f && rdss(VB+3*36) == 2);
            assert(rdss(VB+4) == 1 && rdss(VB+2*36+4) == .8625f);
        }
    }
    narrow = STREET;
}

/* Read CE's actual vertex output as one bounded, six-vertex wave ages.
 * Walking keeps its original curve. Larger impacts travel faster without
 * growing past the tested area or spending more collision queries. */
static void check_paces(void) {
    static const unsigned invisible[] = {644, 647, 650};
    float previous_radius = 0;
    unsigned previous_alpha = 0;
    for (unsigned mode = 2; mode <= 4; ++mode) {
        unsigned ms = 1000*mode + 3000, before = queries;
        gta4_ripples_start(1);
        cpu.esp = 0x80000;
        step(ms, 12, mode);
        float radius = 0;
        for (unsigned age = 0; age <= 680; ++age) {
            render(ms + age, age < invisible[mode-2] ? 6 : 0);
            if (!last) continue;
            unsigned alpha = rd8(VB+27);
            float r = rdss(VB+28);
            assert(r >= radius && r <= .545f && !rdss(VB+32));
            assert(alpha && alpha <= 120 + 24*(mode-2));
            assert((rd32(VB+24) & 0xFFFFFF) == 0xFFFF);
            radius = r;
            if (age == 164) {
                if (mode == 2) assert(alpha == 102 && radius > .24f);
                assert(radius > previous_radius && alpha > previous_alpha);
                previous_radius = radius;
                previous_alpha = alpha;
                printf("step mode=%u age=%u radius=%.3f alpha=%u rays=%u vertices=%u\n",
                       mode, age, radius, alpha, queries-before, last);
            }
        }
        assert(queries-before == 9);
    }
    /* Thirteen distinct, overlapping steps still use a single strip. */
    cpu.esp = 0x80000;
    for (unsigned i = 0; i < 13; ++i) step(8000+i, 1+i, 2);
    render(8100, 12*6);
    wr8(0x01B6923C, 1); render(8130, 0);
    wr8(0x01B6923C, 0); render(8140, 0);
}

/* Match the exposed part of the walking arc in the FF street take.
 * CE must write the same clipped strip, including its original UVs. */
static void check_contrast(void) {
    static const struct { unsigned age, base, raised; } sample[] = {
        {0, 30, 56}, {164, 102, 163}, {197, 95, 154}, {262, 80, 134},
        {359, 54, 96}, {392, 46, 83}, {427, 37, 68}, {643, 1, 1}
    };
    uint8_t reference[sizeof sample / sizeof *sample][6*36];
    for (unsigned pass = 0; pass < 2; ++pass) {
        unsigned ms = 21000 + 1000*pass, before = queries;
        gta4_ripples_start(pass ? GTA4_RIPPLE_CONTRAST : 1);
        cpu.esp = 0x80000;
        step(ms, 1, 2);
        for (unsigned i = 0; i < sizeof sample / sizeof *sample; ++i) {
            render(ms + sample[i].age, 6);
            uint8_t *v = reference[i];
            if (!pass) {
                memcpy(v, g_gta4_mem_base + VB, sizeof reference[i]);
                continue;
            }
            for (unsigned j = 27; j < sizeof reference[i]; j += 36) {
                assert(v[j] == sample[i].base);
                v[j] = sample[i].raised;
            }
            assert(!memcmp(v, g_gta4_mem_base + VB, sizeof reference[i]));
        }
        render(ms + 644, 0);
        assert(queries-before == 9);
    }
}

int main(void) {
    g_gta4_mem_base = calloc(1, 0x2500000);
    assert(g_gta4_mem_base);
    wrf32(0x01C6DE98, 1.f);
    wr32(M + 0x500c, 1); wr32(M + 0x5010, NODE);
    wrf32(NODE + 0x20, 1); wrf32(NODE + 0x30, 1); wrf32(NODE + 0x38, 0.3f);
    wr32(0x01D40EB0, 42); wr32(0x01EDE190, 1); wr32(0x01EDE194, 1); wr32(0x01EDE1D0, 1);
    render(0, 0);
    gta4_ripples_start(1);
    /* A missing CPU or an invalid movement mode cannot bypass the mask. */
    gta4_ripple_contact(100, 1, 2, 2, 1, 4, 0, 0, 1, NULL);
    step(100, 2, 1);
    step(100, 3, 5);
    render(150, 0);
    assert(!queries);
    cpu.fs_base = 0x10000;
    cpu.esp = 0x80000;
    FS_WR32(&cpu, GTA4_TIB_OFF_STACK_BASE, 0x90000);
    FS_WR32(&cpu, GTA4_TIB_OFF_STACK_LIMIT, 0x40000);
    FS_WR32(&cpu, GTA4_TIB_OFF_TID, 1);
    FS_WR32(&cpu, GTA4_TIB_OFF_LAST_ERROR, 7);
    wr32(0x01C49C78, 0xD0000);
    wr32(0x02248968, 0xB0000);
    wr32(0xB0000, 0x0186E9C4);
    wr32(0xB0014, 0xC0000);
    wr16(0xB0018, 99);
    wr16(0xC0000 + 96*60 + 32, 34);
    wr16(0xC0000 + 97*60 + 32, 34);
#ifdef GTA4_CONTACT_MOTION
    check_motion();
    free(g_gta4_mem_base);
    return 0;
#endif
    unsigned char saved[offsetof(CPU, ic)];
    memcpy(saved, &cpu, sizeof saved);
    for (unsigned ms = 1000; ms < 1002; ++ms)
        step(ms, 4, 2);
    assert(queries == 9 && !memcmp(saved, &cpu, sizeof saved));
    assert(FS_RD32(&cpu, GTA4_TIB_OFF_LAST_ERROR) == 7);
    render(1050, 6);
    float radius = rdss(VB + 28);
    unsigned alpha = rd8(VB + 27);
    render(1050, 6);
    assert(rdss(VB + 28) == radius);
    render(1300, 6);
    float r = rdss(VB + 28);
    assert(r > 0.275f && r > radius && rd8(VB + 27) < alpha);
    for (unsigned i = 0; i < 6; ++i) {
        unsigned b = VB + i*36;
        float x = rdss(b), y = rdss(b+4);
        assert(fabsf(x - (i < 3 ? 2.1375f : 2-r)) < 0.00001f);
        assert(fabsf(y - (i < 2 || i == 3 ? 1+r : 0.725f)) < 0.00001f);
        assert(fabsf(rdss(b+8) - (4.018f - (x-2)*0.28f/0.96f)) < 0.00001f);
        assert(rdss(b+12) == 2 && rdss(b+16) == 1 && rdss(b+20) == 4);
        assert(rdss(b+28) == r && !rdss(b+32));
    }
    assert(queries == 9);
    cpu.esp = 0x80000;
    dry_center = 1;
    step(2000, 5, 2);
    assert(queries == 10);
    render(2100, 0);
    cpu.esp = 0x80000;
    FS_WR32(&cpu, GTA4_TIB_OFF_TID, 2);
    step(2200, 6, 2);
    assert(queries == 10);
    render(2500, 0);
    /* Different sources at the same tick share the query budget. */
    cpu.esp = 0x80000;
    FS_WR32(&cpu, GTA4_TIB_OFF_TID, 1);
    dry_center = 0;
    for (unsigned source = 7; source <= 8; ++source)
        step(3000, source, 2);
    assert(queries == 19);
    render(3300, 6);
    assert(fabsf(rdss(VB) - 2.1375f) < 1e-5f);
    cpu.esp = 0x80000;
    no_hit = 1;
    step(4000, 9, 2);
    assert(queries == 20);
    render(4100, 0);
    /* An unavailable query cannot establish wet ground under the foot. */
    cpu.esp = 0x41000;
    step(4200, 10, 2);
    cpu.esp = 0x80000;
    wr16(0xC0000 + 96*60 + 32, 1);
    step(4201, 11, 2);
    assert(queries == 20);
    render(4300, 0);
    wr16(0xC0000 + 96*60 + 32, 34);
    no_hit = 0;
    check_paces();
    cpu.esp = 0x80000;
    step(9000, 3, 2);
    wrf32(0x01C6DE98, .2f);
    render(9164, 6);
    assert(rd8(VB+27) == 51);
    wrf32(0x01C6DE98, .1f);
    render(9165, 0);
    wrf32(0x01C6DE98, 1.f);
    render(9166, 0);
    check_curb();
    check_contrast();
    free(g_gta4_mem_base);
    puts("IV CE contact ripples and stock water draw passed");
}
