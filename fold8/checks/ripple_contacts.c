/* Run the three CE callers with synthetic guest objects. Stand in for
 * particle allocation, rendering and replay, leaving IV to build the stack. */
#include "cpu.h"
#include "iv_ripples.h"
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
RippleBounds gta4_ce_ripple_edge(CPU *c,uint32_t now,float x,float y,float z,float sx,float sy) {
    assert(!enabled && c==&cpu && now==123 && x==-4 && y==22 && z==3);
    assert(sx==-.75f && sy==0);
    ++preview;
    return dry_sole ? (RippleBounds){0} : (RippleBounds){.55f,.55f,.55f,.55f};
}
int gta4_pass953_wet(uint32_t car, float x, float y, float z) {
    assert(car == CAR && (x == 7 || isnan(x)) && y == 22 && z == 3);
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
#endif
    wrf32(WHEEL + 0x90, NAN);
    run(L_015E4830, 0xB6D8885A, 0);
    emitter = 0;
    run(__wrap_L_015DDBC0, 0x563982D5, 0);
    free(g_gta4_mem_base);
    puts("IV contacts passed with three lifted CE callers");
}
