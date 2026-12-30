/* CE rain mist and wind debris callers, with the original evolution
 * setter. Stub the scene query, effect lookup and particle playback. */
#include "cpu.h"
#include "iv_wheel_spray.h"
#include <assert.h>
#include <stdio.h>

void L_016ED980(CPU *);
void L_016EDBC0(CPU *);
void __wrap_L_00F97490(CPU *);
uint8_t *g_gta4_mem_base;
uint32_t g_image_delta;
static CPU cpu;
enum { VIEW=0x20000, FX=0x21000, RULE=0x22000, CLOCK=0x1B035B4, RAIN=0x1C6DEAC };
#ifdef GTA4_MAC_CITY
static int missing_wind;
#endif

void L_013E23F0(CPU *c) { wr8(rd32(c->esp+16), 1); fpush(c, 0); c->esp += 4; }
void gta4_native_atStringHash(CPU *c) { c->eax = 1; c->esp += 4; }
void L_01430380(CPU *c) { c->eax = FX; c->esp += 24; }
void L_00F96F50(CPU *c) { c->esp += 8; }
void L_00F97870(CPU *c) { (void)c; assert(0); } /* An existing instance needs no play. */
void L_00FE96B0(CPU *c) {
    uint32_t name = rd32(c->esp+4);
#ifdef GTA4_MAC_CITY
    if (missing_wind && name == 0x1870F64) { c->eax = UINT32_MAX; c->esp += 8; return; }
    if (name == 0x1854E3C || name == 0x1854E48) { c->eax = 0; c->esp += 8; return; }
#endif
    if (name == 0x1878718 || name == 0x1878738 || name == 0x1870F64) c->eax = 0;
    else if (name == 0x1878720 || name == 0x1878740) c->eax = 1;
    else { assert(name == 0x1878710); c->eax = 2; }
    c->esp += 8;
}

static void pushf(float value) {
    push32(&cpu, 0);
    wrf32(cpu.esp, value);
}

#ifdef GTA4_MAC_CITY
static void jet(uint32_t fx, unsigned ms, int hit) {
    wr32(CLOCK, ms);
    cpu.ecx = fx;
    pushf(hit ? 1.f : 0.f);
    push32(&cpu, hit ? 0x1854E3C : 0x1854E48);
    push32(&cpu, hit ? 0x015A905F : 0x015A9078);
    __wrap_L_00F97490(&cpu);
    assert(cpu.esp == 0x10000 && rdf32(fx+0x1a4) == (float)hit);
}
#endif

static float camera(int mist, uint32_t ms, float wind) {
    wr32(CLOCK, ms);
    cpu.ecx = 0x20B3BB0;
    pushf(.125f);
    pushf(wind);
    if (mist) pushf(.75f);
    pushf(.875f);
    push32(&cpu, VIEW);
    push32(&cpu, mist ? 0x015B7530 : 0x015B7725);
    (mist ? L_016ED980 : L_016EDBC0)(&cpu);
    assert(cpu.esp == 0x10000 && rdf32(FX+0x1a0) == .875f);
    assert(rdf32(FX+0x1a8) == .125f && (!mist || rdf32(FX+0x1ac) == .75f));
    return rdf32(FX+0x1a4);
}

static float prop(uint32_t hash, uint32_t ms) {
    wr32(CLOCK, ms);
    wr32(RULE + 4, hash);
    cpu.esi = RULE;
    cpu.ecx = FX;
    pushf(.5f);
    push32(&cpu, 0x1870F64);
    push32(&cpu, 0x016B410C);
#ifdef GTA4_MAC_CITY
    wrf32(cpu.esp+0x4c, 32.f);
    wrf32(cpu.esp+0x50, 5.f);
    wrf32(cpu.esp+0x54, -1.f);
#endif
    __wrap_L_00F97490(&cpu);
    assert(cpu.esp == 0x10000);
    return rdf32(FX+0x1a4);
}

int main(void) {
    g_gta4_mem_base = calloc(1, 0x2400000);
    assert(g_gta4_mem_base);
    cpu.esp = 0x10000;
    wr32(FX+0x78, 0x23000); wr32(0x23100, 0x24000);
    wrf32(VIEW+0x14, 1); wrf32(0x19788e8, 1);
    wrf32(RAIN, 1);
    assert(camera(1, 2560, .5f) == .5f && camera(0, 2820, .5f) == .5f);
#ifdef GTA4_MAC_CITY
    gta4_street_fx_probe(1);
#endif
    gta4_street_gust_start(1);
    assert(camera(1, 0, .5f) == .4375f && camera(0, 0, .5f) == .4375f);
    assert(camera(1, 2560, .5f) == .75f && camera(0, 2820, .5f) == .75f);
    assert(prop(0x3FBF47D4, 2700) == .75f && prop(0x431A6FA3, 2820) == .75f);
#ifdef GTA4_MAC_CITY
    /* A stale .75 in the slot cannot prove that the setter wrote .75. */
    missing_wind = 1;
    assert(prop(0x3FBF47D4, 2700) == .75f);
    missing_wind = 0;
    wr32(0x23100, 0);
    assert(prop(0x3FBF47D4, 2700) == .75f);
    wr32(0x23100, 0x24000);
    gta4_street_fx_report(2820); /* mist=2 debris=2 steam=1 litter=1 wake=0 vent=1 */
    gta4_street_fx_probe(1);
    /* No site for an unbound wind setter. The next valid gust, not
     * the stale .75 at 2700, should locate the vent at 2560. */
    gta4_street_wake_start(1);
    missing_wind = 1;
    assert(prop(0x3FBF47D4, 2700) == .75f);
    missing_wind = 0;
#endif
    assert(prop(0x3FBF47D4, 2560) < .75f && prop(0x12345678, 2700) == .5f);
    assert(camera(0, 2820, 0) == 0 && camera(0, 2820, 1) == 1);
    assert(camera(1, 2560, 1.5f) == 1.5f);
    wr8(0x1B6923C, 1);
    assert(camera(1, 2560, .5f) == .5f);
    wr8(0x1B6923C, 0);
    wrf32(RAIN, 0);
    assert(camera(0, 2820, .5f) == .5f);
    gta4_street_gust_start(0);
    wrf32(RAIN, 1);
    assert(prop(0x3FBF47D4, 2700) == .5f);
#ifdef GTA4_MAC_CITY
    gta4_street_fx_report(3000); /* Only one manhole after reset. */
    gta4_street_fx_probe(0);
    gta4_street_fx_report(3100); /* Off. */
    gta4_street_wake_start(0);
    wrf32(FX+0xd0,934.642f); wrf32(FX+0xd4,-562.139f); wrf32(FX+0xd8,13.04f);
    jet(FX,3200,0); /* Off. */
    gta4_street_fx_probe(1);
    jet(FX,3300,1); /* hit=1 bound=1 slot=0 */
    jet(FX,3400,1); /* No change. */
    wr32(0x23100,0);
    jet(FX,3500,1); /* hit=1 bound=0 even though the old slot still holds 1. */
    wr32(0x23100,0x24000);
    jet(FX,3600,0); /* hit=0 bound=1 */
    wrf32(FX+0xd0,936.f);
    jet(FX,3700,1); /* Another site. */
    gta4_street_fx_probe(1);
    enum { SECOND = 0x25000 };
    wrf32(FX+0xd0,934.642f); wrf32(FX+0xd8,12.897f);
    wrf32(SECOND+0xd0,934.642f); wrf32(SECOND+0xd4,-562.139f); wrf32(SECOND+0xd8,12.979f);
    for (unsigned ms=3800; ms<4200; ms+=33) {
        jet(FX,ms,0);     /* Only at 3800, slot=0 bound=1. */
        jet(SECOND,ms,0); /* Only at 3800, slot=1 bound=0. */
    }
    jet(FX,4200,1); /* Real transition on slot 0. */
    gta4_street_fx_probe(0);
#endif
    /* Sample the full eight-slot cycle at an unclipped wind speed. The
     * optional gusts used to leave only .35 of the original .5 on average. */
    gta4_street_gust_start(1);
    double mist=0, steam=0, debris=0;
    for (unsigned ms=0; ms<65536; ms+=16) {
        mist+=camera(1,ms,.5f);
        steam+=prop(0x3FBF47D4,ms);
        debris+=camera(0,ms,.5f);
    }
    assert(fabs(mist/4096-.5)<.0001 && fabs(steam/4096-.5)<.0001 &&
           fabs(debris/4096-.5)<.0001);
    wrf32(RAIN,.25f);
    assert(camera(1,0,.5f)==.46875f && camera(1,2560,.5f)==.625f);
    gta4_street_gust_start(0);
    free(g_gta4_mem_base);
    puts("IV street gust: mist, steam and debris peak at 2560, 2700 and 2820 ms");
}
