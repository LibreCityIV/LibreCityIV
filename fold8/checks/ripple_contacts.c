/* Run the three CE callers with synthetic guest objects. Stand in for
 * particle allocation, rendering and replay, leaving IV to build the stack. */
#include "cpu.h"
#include "iv_ripples.h"
#include "iv_street_splash.h"
#include "ce_ripple_edge.h"
#include "ripple_trial.h"
#include <assert.h>
#include <stdio.h>

void __wrap_L_015DDBC0(CPU *);
void L_015E41D0(CPU *);
void L_015E4830(CPU *);
uint8_t *g_gta4_mem_base;
uint32_t g_image_delta;
static CPU cpu;
enum { PED = 0x20000, FOOT = 0x22000, CAR = 0x24000, WHEEL = 0x26000, RULE = 0x28000,
       WATER = 0x02068DE0 + 0xC + 34 * 0x68 };
static int enabled, contacts, recorded, puddle_step, water_requests;
static uint32_t emitter = 0x30000;
#ifdef GTA4_PASS953
_Thread_local RippleTrial gta4_ripple_trial;
static int preview, dry_sole, stock_wheels;
static float passing_speed, road_wet;
RippleBounds gta4_ce_ripple_edge(CPU *c,uint32_t now,float x,float y,float z,float sx,float sy) {
    assert(!enabled && c==&cpu && now==123 && x==-4 && y==22 && z==3);
    assert(sx==-.75f && sy==0);
    ++preview;
    return dry_sole ? (RippleBounds){0} : (RippleBounds){.55f,.55f,.55f,.55f};
}
int gta4_pass953_wet(uint32_t car, float x, float y, float z) {
    assert(car == CAR && (x == 7 || isnan(x)) && (y == 22 || y == 25) && z == 3);
    ++stock_wheels;
    return isfinite(x);
}
#endif

int gta4_ripples_active(void) { return enabled; }
void gta4_ripple_contact(uint32_t ms, uint32_t source, unsigned mode, float x, float y, float z,
                         float nx, float ny, float nz, CPU *puddle_cpu) {
    assert(ms == 123 && source == PED && puddle_step && puddle_cpu == &cpu);
    assert(mode == rd32(PED + 0xb80) && mode >= 2 && mode <= 4);
    assert(x == -4 && y == 22 && z == 3);
    assert(nx == 0.6f && ny == 0 && nz == 0.8f);
    ++contacts;
}

void __real_L_012EE720(CPU *c) { ++recorded; c->esp += 4; }
void __real_L_012F0310(CPU *c) { ++recorded; c->esp += 4; }
void L_0142F2D0(CPU *c) {
    if (rd32(c->esp + 4) == 0x563982D5) ++water_requests;
    c->eax = emitter;
    c->esp += 16;
}
void L_01430380(CPU *c) { c->eax = emitter; c->esp += 24; }
void L_00E057C0(CPU *c) { c->eax = 0x31000; c->esp += 4; }
void gta4_dispatch_ic_slow(CPU *c, uint32_t target, gta4_ic_slot_t *slot) {
    (void)target; (void)slot;
    c->eax = rd32(c->esp + 4);
#ifdef GTA4_PASS953
    if (rd32(c->esp) == 0x015E45DF || rd32(c->esp) == 0x015E4C77) {
        wrf32(c->eax, rdf32(WHEEL+0x110)); wrf32(c->eax+4, passing_speed); wrf32(c->eax+8, 0);
    }
#endif
    c->esp += 8;
}
#define STUB(name, bytes) void name(CPU *c) { c->esp += 4 + bytes; }
STUB(gta4_native_Matrix34_Set, 4)
STUB(L_00DF61E0, 0)
STUB(L_00DF5600, 4)
STUB(L_00F970B0, 4)
STUB(L_00F97410, 4)
STUB(L_00F97490, 8)
STUB(L_00F97870, 0)
STUB(L_00F97BF0, 0)
STUB(L_01430850, 12)
STUB(L_015A9220, 0)
STUB(L_015A9920, 0)
STUB(L_01306E60, 4)
STUB(L_0143D000, 36)
STUB(L_00F2DB00, 0)
STUB(L_012ED4E0, 0)

static void run(void (*caller)(CPU *), uint32_t hash, int expected) {
    int foot = caller == __wrap_L_015DDBC0;
    int puddle = foot && hash <= 98;
    puddle_step = puddle;
    unsigned args = foot ? 9 : caller == L_015E41D0 ? 7 : 8;
    wr32(RULE + (foot ? 0x64 : args == 7 ? 0x3c : 0x2c), hash);
    cpu.esp = 0x10000;
    for (unsigned i = 4; i < args; ++i) push32(&cpu, 0);
#ifdef GTA4_PASS953
    if (!foot) {
        wrf32(cpu.esp, 1);
        wrf32(cpu.esp+4, road_wet);
    }
#endif
    push32(&cpu, foot ? FOOT : RULE);
    push32(&cpu, puddle ? hash : foot ? 5 : 0);
    push32(&cpu, foot ? (puddle ? WATER : RULE) : CAR);
    push32(&cpu, foot ? PED : WHEEL);
    push32(&cpu, foot ? 0x01380A75 : 0);
    recorded = contacts = water_requests = 0;
    caller(&cpu);
    int native_fx = !puddle || rd32(WATER + 0x64);
    assert(cpu.esp == 0x10000 && recorded == (native_fx && emitter) && contacts == expected);
}

#ifdef GTA4_PASS953
enum { ROAD = 0xE82A4583u, WATER_FX = 0xB6D8885Au };

static int passing(uint32_t car, uint32_t effect, float x, float z, uint32_t poll) {
    assert(!gta4_street_splash(car, 120, x, 22, z));
    /* Repeated wheel updates during one frame must collapse to one hit. */
    for (unsigned i = 0; i < 2; ++i)
        run(effect == WATER_FX ? L_015E4830 : L_015E41D0, effect, 0);
    if (!poll) assert(!gta4_street_splash(0, 125, 0, 0, 0));
    int hit = gta4_street_splash(car, poll ? poll : 140, x, 22, z);
    assert(!gta4_street_splash(car, 150, x, 22, z));
    gta4_street_splash(0, 0, 0, 0, 0);
    return hit;
}

static int approaching(unsigned effect, float x, float y, uint32_t poll) {
    float at[3] = {0};
    gta4_street_splash(0, 0, 0, 0, 0);
    assert(!gta4_street_pass(CAR, 120, x, y, 4, at));
    run(effect == ROAD ? L_015E41D0 : L_015E4830, effect, 0);
    int event = gta4_street_pass(CAR, poll, x, y, 4, at);
    if (event == GTA4_STREET_APPROACH) {
        assert(at[0] == 7 && at[1] == y+1 && at[2] == 3.35f);
    } else assert(!at[0] && !at[1] && !at[2]);
    return event;
}

static void glance(void) {
    /* A wet front wheel approaches a walker 1.5 m to the right.
     * At 10 m/s the 300 ms preview reaches y=25, then the original
     * 2.2 m radius just covers y=26.6. Friction saturates at 8 m/s. */
    wrf32(0x2a034, 20.7f);
    wr32(WHEEL+0xd8, 97);
    assert(!approaching(ROAD, 8.5f, 26.7f, 140));
    assert(approaching(ROAD, 8.5f, 26.6f, 140) == GTA4_STREET_APPROACH);
    assert(!approaching(WATER_FX, 8.5f, 26.1f, 140));
    assert(approaching(WATER_FX, 8.5f, 26, 140) == GTA4_STREET_APPROACH);
    assert(!approaching(ROAD, 8.5f, 26, 244));
    assert(!approaching(ROAD, 8.5f, 18, 140)); /* departing */
    assert(!approaching(ROAD, 5.5f, 26, 140)); /* across the car */
    assert(!approaching(ROAD, 9.3f, 25, 140)); /* parallel miss */
    wrf32(0x2a034, 23.3f);
    assert(!approaching(ROAD, 8.5f, 26, 140)); /* trailing wheel */
    wrf32(0x2a034, 20.7f);
    wrf32(WHEEL+0x110, 10);
    assert(!approaching(ROAD, 8.5f, 26, 140)); /* crosses the walker */
    wrf32(WHEEL+0x110, 0);
    road_wet = 0;
    assert(!approaching(ROAD, 8.5f, 26, 140));
    road_wet = 1;
    float at[3];
    /* Switch back to the original observer with a glance pending. */
    assert(!gta4_street_pass(CAR, 120, 8.5f, 26, 4, at));
    run(L_015E41D0, ROAD, 0);
    assert(!gta4_street_splash(CAR, 130, 8.5f, 26, 4));
    gta4_street_splash(0, 0, 0, 0, 0);
    for (int early = 0; early < 3; ++early) {
        /* Off, early, and both events reported before the next poll. */
        assert(!gta4_street_pass(CAR, 120, 8.5f, 26, 4, early ? at : NULL));
        run(L_015E41D0, ROAD, 0);
        if (early != 2) {
            assert(gta4_street_pass(CAR, 130, 8.5f, 26, 4, early ? at : NULL) ==
                   (early ? GTA4_STREET_APPROACH : 0));
            wr32(0x01B035B4, 140);
            run(L_015E41D0, ROAD, 0);
            assert(!gta4_street_pass(CAR, 145, 8.5f, 26, 4, early ? at : NULL));
        }
        wr32(0x01B035B4, 149);
        wrf32(WHEEL+0x94, 25);
        wrf32(0x2a034, 23.7f);
        run(L_015E41D0, ROAD, 0);
        assert(gta4_street_pass(CAR, 150, 8.5f, 26, 4, early ? at : NULL) == GTA4_STREET_SPLASH);
        wrf32(WHEEL+0x94, 22);
        wrf32(0x2a034, 20.7f);
        wr32(0x01B035B4, 123);
    }
    wrf32(0x2a034, 22);
}

static void witness(void) {
    wrf32(0x1978790, 1.f/12); wrf32(0x19787a4, 1.f/8);
    wr32(0x1978fa0, 0x80000000);
    /* Body centre at x=6.2, wheel at 7, near pavement at 8.5. */
    wrf32(0x2a000, 1); wrf32(0x2a014, 1);
    wrf32(0x2a030, 6.2f); wrf32(0x2a034, 22); wrf32(0x2a038, 3.25f);
    wrf32(WHEEL+0xc8, 1); wrf32(WHEEL+0x114, 10);
    passing_speed = 10; road_wet = 1;
    glance();
    assert(passing(CAR, ROAD, 8.5f, 4, 140));
    assert(!passing(CAR+256, ROAD, 8.5f, 4, 140));
    assert(!passing(CAR, ROAD, 6, 4, 140));
    assert(!passing(CAR, ROAD, 10, 4, 140));
    assert(!passing(CAR, ROAD, 8.5f, 7, 140));
    assert(!passing(CAR, ROAD, 8.5f, 4, 244)); /* expired */
    assert(!passing(CAR, ROAD, 8.5f, 4, 0));   /* cancelled */
    assert(!passing(CAR, 0x4F03554F, 8.5f, 4, 140));
    assert(!passing(CAR, 0x3F751CDB, 8.5f, 4, 140));
    wr8(0x01B6923C, 1);
    assert(!passing(CAR, ROAD, 8.5f, 4, 140));
    wr8(0x01B6923C, 0);
    passing_speed = 1;
    assert(!passing(CAR, ROAD, 8.5f, 4, 140));
    passing_speed = -8;
    road_wet = .1f;
    assert(!passing(CAR, ROAD, 8.5f, 4, 140));
    road_wet = 1;
    assert(passing(CAR, ROAD, 8.5f, 4, 140));
    for (unsigned m = 96; m <= 98; m++) {
        /* One water FX hash spans puddles and open water. The wheel
         * carries packed flags above the material byte in both cases. */
        wr32(WHEEL+0xd8, 0x120000u | m);
        assert(passing(CAR, WATER_FX, 8.5f, 4, 140) == (m != 98));
    }
    /* Front wheel 1.3 m ahead of the axle midpoint. The spray turns
     * with the slide, but the car still shields the opposite pavement. */
    wrf32(0x2a034, 20.7f);
    wr32(WHEEL+0xd8, 97);
    for (int dir = -1; dir <= 1; dir += 2) {
        passing_speed = dir * 10.f;
        wrf32(WHEEL+0x114, passing_speed);
        wrf32(WHEEL+0x110, passing_speed);
        assert(!passing(CAR, ROAD, 5, 4, 140));
        assert(passing(CAR, ROAD, 8.5f, 4, 140));
        assert(!passing(CAR, WATER_FX, 5, 4, 140));
        assert(passing(CAR, WATER_FX, 8.5f, 4, 140));
    }
    /* Turn the body 45 degrees. The same right wheel is now west of
     * the body centre, so a world X comparison would reverse the sides. */
    wrf32(0x2a000, .707107f); wrf32(0x2a004, .707107f);
    wrf32(0x2a010, -.707107f); wrf32(0x2a014, .707107f);
    wrf32(0x2a030, 7.35355f); wrf32(0x2a034, 20.51508f);
    wrf32(WHEEL+0x110, -passing_speed);
    assert(!passing(CAR, ROAD, 5, 4, 140));
    assert(passing(CAR, ROAD, 8.5f, 4, 140));
}
#endif

int main(void) {
    g_gta4_mem_base = calloc(1, 0x2200000);
    assert(g_gta4_mem_base);
    wr32(0x01B035B4, 123);
#ifdef GTA4_PASS953
    wr32(0x01B38808, 0x32000);
    wr32(0x32000 + 0x598, PED);
#endif
    wrf32(0x019788E8, 1);
    wrf32(0x01C6DE98, 1);
    wr32(PED + 0x24, 32);
    wr32(PED + 0xb80, 3);
    wrf32(RULE + 0x60, 0.3f);
    wr32(CAR + 0x24, 32);
    wr32(CAR + 0x20, 0x2a000);
    wrf32(0x2a028, 1);
    wrf32(FOOT + 0x30, -4); wrf32(FOOT + 0x34, 22); wrf32(FOOT + 0x38, 3.1f);
    wrf32(PED + 0xac0, -4.25f); wrf32(PED + 0xac4, 22); wrf32(PED + 0xac8, 3.1875f);
    wrf32(PED + 0xb00, 0.6f); wrf32(PED + 0xb08, 0.8f);
    wrf32(WHEEL + 0x90, 7); wrf32(WHEEL + 0x94, 22); wrf32(WHEEL + 0x98, 3);
    run(__wrap_L_015DDBC0, 0x563982D5, 0);
    run(__wrap_L_015DDBC0, 96, 0);
#ifdef GTA4_PASS953
    assert(preview==1);
    dry_sole=1;
    run(__wrap_L_015DDBC0, 97, 0);
    assert(preview==2);
    dry_sole=0;
#endif
    run(L_015E41D0, 0xE82A4583, 0);
    enabled = 1;
    run(__wrap_L_015DDBC0, 0x563982D5, 0);
    run(__wrap_L_015DDBC0, 0xB6D8885A, 0);
    run(__wrap_L_015DDBC0, 96, 1);
    assert(!water_requests);
    run(__wrap_L_015DDBC0, 97, 1);
    assert(!water_requests);
    run(__wrap_L_015DDBC0, 98, 0);
    /* A custom WATER rule with its own wet emitter stays stock. */
    wr32(WATER + 0x64, 0x563982D5);
    run(__wrap_L_015DDBC0, 97, 0);
    assert(water_requests == 1);
    wr32(WATER + 0x64, 0);
    /* A walk across a shallow puddle is a different case from the
     * stock emitter. Dry weather, open water and idle steps stay quiet. */
    wr32(PED + 0xb80, 2);
    run(__wrap_L_015DDBC0, 96, 1);
    run(__wrap_L_015DDBC0, 97, 1);
    run(__wrap_L_015DDBC0, 98, 0);
    wrf32(0x01C6DE98, 0);
    run(__wrap_L_015DDBC0, 97, 0);
    wrf32(0x01C6DE98, .1f);
    run(__wrap_L_015DDBC0, 97, 0);
    wrf32(0x01C6DE98, NAN);
    run(__wrap_L_015DDBC0, 97, 0);
    wrf32(0x01C6DE98, 1);
    wr32(PED + 0xb80, 1);
    run(__wrap_L_015DDBC0, 97, 0);
    wr32(PED + 0xb80, 5);
    run(__wrap_L_015DDBC0, 97, 0);
    wr32(PED + 0xb80, 4);
    run(__wrap_L_015DDBC0, 97, 1);
    wr32(PED + 0xb80, 3);
    wr8(PED + 0x29c, 4);
    run(__wrap_L_015DDBC0, 97, 0);
    wr8(PED + 0x29c, 0);
    wrf32(FOOT + 0x38, 4);
    run(__wrap_L_015DDBC0, 97, 0);
    run(__wrap_L_015DDBC0, 0x563982D5, 0);
    wrf32(FOOT + 0x38, 3.1f);
#ifdef GTA4_PASS953
    /* Actual CE emitter selection. The fixture's foot is outside the old
     * geographic filter, so a nearby ambient ped cannot count as player. */
    wr32(0x32000 + 0x598, 0);
    run(__wrap_L_015DDBC0, 0x563982D5, 0);
    wr32(0x32000 + 0x598, PED);
#endif
    wrf32(0x01C6DE98, 0.299f);
    emitter = 0;
    run(__wrap_L_015DDBC0, 0x563982D5, 0);
    assert(!water_requests);
    /* A failed allocation hides the request from the replay callback. */
    wrf32(0x01C6DE98, 0.3f);
    run(__wrap_L_015DDBC0, 0x563982D5, 0);
    assert(water_requests == 1);
    wr32(PED + 0xb80, 2);
    run(__wrap_L_015DDBC0, 0x563982D5, 0);
    assert(!water_requests);
    wr32(PED + 0xb80, 3);
    emitter = 0x30000;
    run(__wrap_L_015DDBC0, 0x563982D5, 0);
    assert(water_requests == 1);
    /* All original wheel emitters fire once, including variants outside
     * the 953 gate. None can start a local wave, in either arm. */
#ifdef GTA4_PASS953
    assert(stock_wheels == 1);
#endif
    run(L_015E41D0, 0xE82A4583, 0);
    run(L_015E41D0, 0x3F751CDB, 0);
    run(L_015E41D0, 0x4F03554F, 0);
    run(L_015E4830, 0xB6D8885A, 0);
    run(L_015E4830, 0xE82A4583, 0);
#ifdef GTA4_PASS953
    assert(stock_wheels == 5 && preview == 2);
    witness();
#endif
    wrf32(WHEEL + 0x90, NAN);
    run(L_015E4830, 0xB6D8885A, 0);
    emitter = 0;
    run(__wrap_L_015DDBC0, 0x563982D5, 0);
    free(g_gta4_mem_base);
    puts("IV contacts passed with three lifted CE callers");
}
