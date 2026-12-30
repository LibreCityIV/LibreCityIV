/* CE wet rule -> displacement or friction -> matrix and parameter setters.
 * Redirect 00F97490, 00F97870 and 012F0310 in chunks 161 and 205 only. */
#include "cpu.h"
#include "iv_wheel_spray.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

void L_0145FEE0(CPU *);
void __wrap_L_00F97490(CPU *);
uint8_t *g_gta4_mem_base;
uint32_t g_image_delta;
static CPU cpu;
enum { CAR=0x24000, WHEEL=0x26000, RULE=0x28000, BODY=0x2a000, FX=0x30000 };
static const uint32_t hard_wet = 0xE82A4583u, water = 0xB6D8885Au;
static int requested, played, recorded, live, swapped;
static float velocity, replay_scale;

void gta4_dispatch_ic_slow(CPU *c, uint32_t target, gta4_ic_slot_t *slot) {
    (void)target; (void)slot;
    if (rd32(c->esp) == 0x0145FF55) {
        assert(rd32(c->esp+4) == rd32(WHEEL+0xd8));
        c->eax = 0x33000; /* wet material group */
    } else {
        assert(rd32(c->esp) == 0x015E45DF || rd32(c->esp) == 0x015E4C77);
        c->eax = rd32(c->esp + 4);
        wrf32(c->eax, 0); wrf32(c->eax+4, velocity); wrf32(c->eax+8, 0);
    }
    c->esp += 8;
}

void L_015E0630(CPU *c) {
    assert(rd32(c->esp + 4) == 2);
    c->eax = RULE;
    c->esp += 12;
}
void L_01430380(CPU *c) {
    ++requested;
    wr8(rd32(c->esp + 12), !live);
    c->eax = FX;
    c->esp += 24;
}
void L_00FE96B0(CPU *c) {
    uint32_t name = rd32(c->esp + 4);
    if (name == 0x1870F64) { c->eax = 0; c->esp += 8; return; }
    /* gta_core.wpfl binds wet + speed for hard displacement and
     * friction + speed for water. The setter ignores missing names. */
    switch (name) {
        case 0x185A81C: case 0x185A844: c->eax = swapped; break;
        case 0x185A834: case 0x185A848: c->eax = !swapped; break;
        case 0x185A828: case 0x185A82C: case 0x185A83C: c->eax = UINT32_MAX; break;
        default: assert(0);
    }
    c->esp += 8;
}
void L_00E057C0(CPU *c) { c->eax = 0x31000; c->esp += 4; }
void L_00F97BF0(CPU *c) { c->esp += 4; }
void L_01430850(CPU *c) { c->esp += 16; }
void L_015A9220(CPU *c) { c->esp += 4; }
void L_015A9920(CPU *c) { c->esp += 4; }
void wheel_play(CPU *c) { ++played; c->esp += 4; }
void wheel_record(CPU *c) {
    assert(rd32(c->esp + 4) == rd32(RULE + (rd32(c->esp) == 0x015E481B ? 0x3c : 0x2c)));
    assert(rd32(c->esp + 8) == CAR);
    replay_scale = rdf32(c->esp+0x20);
    ++recorded;
    c->esp += 4;
}

typedef struct { float axis[3][4], point[4]; } Matrix;
static Matrix run(int on, float x, float speed, float wet, uint32_t hash) {
    gta4_wheel_spray_start(on);
    requested = played = recorded = 0;
    velocity = speed;
    wrf32(WHEEL + 0x90, 32 + x);
    wrf32(WHEEL + 0x114, speed);
    wr32(RULE + 0x3c, hash == water ? 0 : hash);
    wr32(RULE + 0x2c, hash == water ? hash : 0);
    cpu.ecx = WHEEL;
    cpu.esp = 0x10000;
    push32(&cpu, 0); push32(&cpu, 0); push32(&cpu, 0);
    wrf32(cpu.esp, wet);
    push32(&cpu, CAR); push32(&cpu, 0);
    L_0145FEE0(&cpu);
    int active = wet >= .6f && fabsf(speed) > .1f && (hash != water || rdf32(WHEEL+0x130) > .1f);
    assert(cpu.esp == 0x10000 && requested == active && recorded == active);
    assert(played == (active && !live));
    live = active;
    if (active) {
        float control = hash == water ? (rdf32(WHEEL+0x130)-.1f)/7.9f : (wet-.6f)/.4f;
        assert(fabs(rdf32(FX+0x1a4+4*swapped) - control) < 1e-5f);
        assert(fabs(rdf32(FX+0x1a8-4*swapped) - fminf(1, fabsf(speed)/(hash == water ? 8 : 12))) < 1e-5f);
    }
    Matrix result;
    memcpy(&result, GTA4_PTR(FX + 0x120), sizeof(result));
    return result;
}

static void plume(void) {
    wrf32(0x1978830, .5f);
    wrf32(WHEEL+8, .33f);
    live = 0;
    Matrix stock = run(0, .8f, 11.36f, 1, hard_wet);
    run(0, .8f, 11.36f, 1, hard_wet);
    assert(replay_scale == .33f);
    gta4_wheel_plume_start(1);
    live = 0;
    run(0, .8f, 11.36f, 1, hard_wet);
    assert(replay_scale == .33f); /* IV owns the initial play. */
    for (int i = 0; i < 10; i++) {
        Matrix large = run(0, .8f, 11.36f, 1, hard_wet);
        assert(!memcmp(&stock, &large, sizeof(stock)));
        assert(fabsf(replay_scale-.825f) < 1e-6f && !played);
    }
    run(0, .8f, 6, 1, hard_wet);
    float half = replay_scale;
    assert(half > .5f && half < .65f);
    run(0, .8f, 4, 1, hard_wet);
    assert(replay_scale == .33f);
    run(0, .8f, 6, 1, hard_wet);
    assert(replay_scale == half); /* same speed, either direction */
    run(1, .8f, -10, 1, hard_wet);
    assert(replay_scale > .8f);
    wr8(0x1b6923c, 1);
    run(0, .8f, 10, 1, hard_wet);
    assert(replay_scale == .33f);
    wr8(0x1b6923c, 0);
    run(0, .8f, 10, .7f, hard_wet);
    assert(replay_scale == .33f);
    run(0, .8f, 10, .799f, hard_wet);
    float before = replay_scale;
    run(0, .8f, 10, .801f, hard_wet);
    assert(replay_scale > before && replay_scale - before < .01f);
    for (int i = 0; i <= 80; ++i) {
        run(0, .8f, 8 - i*.05f, 1, hard_wet);
        if (i) assert(!played && replay_scale <= before && before - replay_scale < .01f);
        before = replay_scale;
    }
    assert(replay_scale == .33f);
    wrf32(FX+0x1ec, .33f*2.5f); /* another effect at the old maximum */
    run(0, .8f, 3, 1, hard_wet);
    assert(replay_scale == .33f*2.5f);
    wrf32(FX+0x1ec, .42f);
    run(0, .8f, 10, 1, hard_wet);
    assert(replay_scale == .42f);
    swapped = 1;
    live = 0;
    run(0, .8f, 10, 1, hard_wet);
    run(0, .8f, 10, 1, hard_wet);
    assert(!played && replay_scale == .33f);
    swapped = 0;
    gta4_wheel_plume_start(0);
}

static void trail(void) {
    wrf32(0x1978830,.5f);
    wrf32(WHEEL+8,.33f);
    gta4_wheel_plume_start(GTA4_WHEEL_TRAIL);
    for (int fan=0; fan<=1; ++fan) for (int side=-1; side<=1; side+=2) {
        float x=side*.8f;
        for (int axle=-1; axle<=1; axle+=2) {
            wrf32(WHEEL+0x94,axle*1.3f);
            live=0;
            Matrix initial=run(fan,x,11.f,1,hard_wet);
            assert(replay_scale==.33f && played);
            Matrix forward=run(fan,x,11.f,1,hard_wet);
            assert(!memcmp(&initial,&forward,sizeof initial) && !played);
            assert(fabsf(replay_scale-(axle<0 ? 1.f : .495f))<1e-6f);
            run(fan,x,-11.f,1,hard_wet);
            assert(!played && fabsf(replay_scale-(axle>0 ? 1.f : .495f))<1e-6f);
            run(fan,x,-3.f,1,hard_wet);
            assert(replay_scale==.33f);
            run(fan,x,11.f,1,hard_wet);
            wr8(0x1b6923c,1);
            run(fan,x,11.f,1,hard_wet);
            assert(replay_scale==.33f);
            wr8(0x1b6923c,0);
        }
    }
    /* A centred contact and a side-on slide give no clear trailing pair. */
    wrf32(WHEEL+0x94,0);
    run(1,.8f,11,1,hard_wet);
    assert(replay_scale==.33f);
    wrf32(WHEEL+0x94,-1.3f);
    run(0,.8f,11,1,hard_wet);
    assert(replay_scale==1);
    wrf32(BODY,0); wrf32(BODY+4,1);
    wrf32(BODY+0x10,-1); wrf32(BODY+0x14,0);
    Matrix sideways=run(0,.8f,11,1,hard_wet);
    assert(sideways.axis[1][1]==0 && replay_scale==.33f);
    wrf32(BODY,1); wrf32(BODY+4,0);
    wrf32(BODY+0x10,0); wrf32(BODY+0x14,1);
    /* A custom scale belongs to the mod. */
    wrf32(FX+0x1ec,.42f);
    run(1,.8f,11,1,hard_wet);
    assert(replay_scale==.42f);
    gta4_wheel_plume_start(0);
}

static void puddle(void) {
    wrf32(0x19787a4, 1.f/8);
    wrf32(RULE+0x20, .1f); wrf32(RULE+0x28, 1.f/7.9f);
    wrf32(WHEEL+0x130, 4.f);
    for (int side = -1; side <= 1; side += 2) {
        for (int dir = -1; dir <= 1; dir += 2) {
            float x = side*.8f, speed = dir*8.f;
            wr32(WHEEL+0xd8, 0x120061);
            Matrix stock = run(0, x, speed, 1, water);
            Matrix surge = run(1, x, speed, 1, water);
            assert(stock.axis[1][1] == -dir && stock.axis[2][2] == 1);
            assert(side*surge.axis[1][0] > .55f && side*surge.axis[2][0] > .45f);
            assert(!memcmp(stock.point, surge.point, sizeof(surge.point)));
            wr32(WHEEL+0xd8, 96);
            Matrix pothole = run(1, x, speed, 1, water);
            assert(!memcmp(&surge, &pothole, sizeof(surge)));
            wr32(WHEEL+0xd8, 98);
            Matrix open = run(1, x, speed, 1, water);
            assert(!memcmp(&stock, &open, sizeof(stock)));
        }
    }
    wr32(WHEEL+0xd8, 97);
    wrf32(WHEEL+0x130, 0);
    run(1, .8f, 10, 1, water);
    wr32(WHEEL+0xd8, 8);
}

/* Model the ambient caller's stack at the wind setter. The moving
 * wheel still runs the original CE wet rule and displacement code. */
static float steam(float y, float z) {
    cpu.esi = 0x37000;
    wr32(cpu.esi + 4, 0x3FBF47D4);
    cpu.ecx = 0x38000;
    wr32(cpu.ecx + 0x78, 0x35000);
    push32(&cpu, 0x3f000000);
    push32(&cpu, 0x1870F64);
    push32(&cpu, 0x016B410C);
    wrf32(cpu.esp+0x4c, 32.75f);
    wrf32(cpu.esp+0x50, y);
    wrf32(cpu.esp+0x54, z);
    __wrap_L_00F97490(&cpu);
    assert(cpu.esp == 0x10000);
    return rdf32(0x381a4);
}

static void two_vents(void) {
    gta4_street_wake_start(1);
    wrf32(0x1C6DEAC, 1);
    for (unsigned ms = 0; ms <= 1600; ms += 20) {
        wr32(0x1B035B4, 1000 + ms);
        wrf32(WHEEL+0x94, .01f*ms - 2);
        run(0, .75f, 10, 1, hard_wet);
        float a = steam(0, -.25f), b = steam(5.8f, -.25f);
        assert(steam(0, .5f) == .5f); /* above the car */
        if (ms == 200) assert(a == 1 && b == .5f);
        if (ms == 780) assert(a < .55f && b > .999f);
        if (ms == 1600) assert(a == .5f && b == .5f);
    }
    wrf32(WHEEL+0x94, 0);
    run(0, .75f, 2, 1, hard_wet);
    assert(steam(0, -.25f) == .5f);
    /* The WATER group has only friction FX. Pass within 13 cm of
     * the vent with deflection off, as on a straight 10 m/s pass. */
    wrf32(WHEEL+0x130, 4.f);
    wr32(WHEEL+0xd8, 98);
    run(0, .88f, 10, 1, water);
    assert(steam(0, -.25f) == .5f);
    wr32(WHEEL+0xd8, 97);
    run(0, .88f, 2.5f, 1, water);
    assert(steam(0, -.25f) == .5f);
    run(0, .88f, 10, 1, water);
    assert(steam(0, -.25f) > .9f);
    gta4_street_wake_start(0);
    run(1, .88f, 10, 1, water);
    assert(steam(0, -.25f) == .5f);
    wr32(WHEEL+0xd8, 8);
    run(0, .75f, 10, 1, hard_wet);
    assert(steam(0, -.25f) == .5f);
}

int main(void) {
    g_gta4_mem_base = calloc(1, 0x2400000);
    assert(g_gta4_mem_base);
    wrf32(0x19788e8, 1); wrf32(0x197870c, .01f); wrf32(0x1978790, 1.f/12);
    wrf32(0x1978654, 3.6e-7f); wr32(0x1978f80, 0x7fffffff); wr32(0x1978fa0, 0x80000000);
    wrf32(0x185a7f4, .6f);
    wr32(0x2248968, 0x34000);
    wr32(CAR+0x24, 32); wr32(CAR+0x20, BODY);
    wr32(FX+0x78, 0x35000); wr32(0x35100, 0x36000);
    for (int i = 0; i < 3; i++) wrf32(BODY+i*20, 1);
    wrf32(BODY+0x30, 32); /* Both wheel contacts have positive world X. */
    wrf32(WHEEL+0x94, 1.3f); wrf32(WHEEL+0x98, -.25f);
    wrf32(WHEEL+0xc8, 1); wr32(WHEEL+0xd8, 8); wrf32(WHEEL+0x160, 1);
    wrf32(RULE+0x30, .1f); wrf32(RULE+0x38, 1.f/9.9f);
#ifdef GTA4_MAC_CITY
    gta4_street_fx_probe(1);
#endif
    for (int side = -1; side <= 1; side += 2) {
        for (int dir = -1; dir <= 1; dir += 2) {
            float x = side*.8f, speed = dir*10.f;
            live = 0;
            Matrix stock = run(0, x, speed, 1, hard_wet);
            live = 0;
            Matrix fan = run(1, x, speed, 1, hard_wet);
            assert(stock.axis[1][0] == 0 && stock.axis[2][0] == 0);
            assert(-side*fan.axis[1][0] > .4f && side*fan.axis[2][0] > .35f);
            assert(fabsf(fan.point[0]-x) < 1e-5f && !memcmp(stock.point, fan.point, sizeof(fan.point)));
            for (int i = 0; i < 3; i++) for (int j = 0; j < 3; j++) {
                float dot = 0;
                for (int k = 0; k < 3; k++) dot += fan.axis[i][k] * fan.axis[j][k];
                assert(fabsf(dot - (i == j)) < 1e-5f);
            }
            Matrix repeat = run(1, x, speed, 1, hard_wet);
            assert(!memcmp(&fan, &repeat, sizeof(fan)));
            Matrix light = run(1, x, speed, .8f, hard_wet);
            assert(-side*light.axis[1][0] > .2f && -side*light.axis[1][0] < .3f);
            Matrix creep = run(1, x, dir, 1, hard_wet);
            Matrix mod = run(1, x, speed, 1, 0x12345678);
            wr8(0x1b6923c, 1);
            Matrix mission = run(1, x, speed, 1, hard_wet);
            wr8(0x1b6923c, 0);
            assert(!memcmp(&stock, &creep, sizeof(stock)));
            assert(!memcmp(&stock, &mod, sizeof(stock)));
            assert(!memcmp(&stock, &mission, sizeof(stock)));
        }
    }
    run(1, .8f, 10, .5f, hard_wet);
    run(1, .8f, 0, 1, hard_wet);
    puddle();
    two_vents();
#ifdef GTA4_MAC_CITY
    gta4_street_fx_report(2600);
#endif
    plume();
    trail();
    free(g_gta4_mem_base);
    puts("IV wheel spray: road, puddle, open water and passing two vents");
}
