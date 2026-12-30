/* Standalone CE rain fixture. Add -DGTA4_GUST_LIFT and the owner's chunks
 * 010,024,105,119,130,159,230 to run the real copy, lookup and upload. */
#include "ce_gust.h"
#include "iv_weather_assets.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>

uint8_t *g_gta4_mem_base;
uint32_t g_image_delta;
enum {
    END = 0x02200000, WORK = 0x02058e90, SRC = 0x20000, UPDATE = 0x21000,
    EFFECT = 0x22000, DIR_FX = 0x23000, TABLE = 0x24000, PIXELS = 0x25000,
    HEIGHT = 0x26000, GUST = 0x27000, PARAMS = 0x28000, VALUES = 0x29000
};
static unsigned queries;
static unsigned opens;
static size_t asset_size, render_size;
static uint64_t asset_hash, render_hash;
static bool check_asset(const char *path, size_t length, uint64_t hash) {
    ++opens;
    if (!strcmp(path, "common/shaders/win32_30_nv8/gta_rmptfx_gpurender.fxc"))
        return length == render_size && hash == render_hash;
    assert(!strcmp(path, "common/shaders/win32_30_nv8/gpuptfx_update.fxc"));
    return length == asset_size && hash == asset_hash;
}

static void check_profiles(void) {
    for (int ff = 0; ff < 2; ++ff) {
        asset_size = ff ? 17335 : 24983;
        asset_hash = ff ? UINT64_C(0xedfa2317e5b964a3) : UINT64_C(0x6bbb4e474eb80684);
        render_size = ff ? 16791 : 20121;
        render_hash = ff ? UINT64_C(0x9d4a5d64dca3a224) : UINT64_C(0xb6719307a77d2133);
        assert(gta4_weather_rain_assets(ff, true, check_asset));
        assert(opens == 2);
        opens = 0;
        assert(gta4_weather_rain_assets(ff, false, check_asset) == !ff);
        assert(opens == (ff ? 0 : 2));
        opens = 0;
        render_hash ^= 1;
        assert(!gta4_weather_rain_assets(ff, true, check_asset));
        assert(opens == 2);
        opens = 0;
        assert(!gta4_weather_gust_asset(!ff, check_asset));
        ++asset_size;
        assert(!gta4_weather_gust_asset(ff, check_asset));
        --asset_size;
        asset_hash ^= 1;
        assert(!gta4_weather_gust_asset(ff, check_asset));
        assert(opens == 3); /* no fallback to another path or profile */
        opens = 0;
    }
}

static int writable = 1;
int gta4_mem_query(uint32_t p, uint32_t *base, uint32_t *size, int *prot) {
    ++queries;
    *base = 0x10000;
    *size = END - *base;
    *prot = writable ? GTA4_PROT_RW : GTA4_PROT_READ;
    return p >= *base && p < END;
}

#ifdef GTA4_GUST_LIFT
void L_015B5D20(CPU *);
void L_00FB9200(CPU *);
void L_00FB9130(CPU *);
void L_00FB98F0(CPU *);
static CPU cpu;
static uint32_t selected;
void gta4_dispatch_ic_slow(CPU *c, uint32_t target, gta4_ic_slot_t *ic) {
    (void)c; (void)target; (void)ic;
    abort();
}
void L_00D9BA60_orig(CPU *);
void gta4_native_atStringHash(CPU *c) { L_00D9BA60_orig(c); }
void gta4_native_grc_effect_apply_pass(CPU *c) { selected = c->ecx; c->esp += 20; }
static void check_lookup(const char *name, uint32_t expected) {
    strcpy(GTA4_PTR(0x40000), name);
    cpu.ecx = UPDATE;
    push32(&cpu, 0x40000);
    push32(&cpu, 0x015b644e);
    L_00FB9200(&cpu);
    assert(cpu.esp == 0x18000 && rd32(UPDATE + 8) == expected);
}
static void check_pass(uint32_t pass) {
    cpu.ecx = UPDATE;
    push32(&cpu, 0x00fb902f);
    L_00FB9130(&cpu);
    assert(cpu.esp == 0x18000 && selected == pass && R8L(cpu.eax));
    if (pass != GUST) return;
    cpu.ecx = UPDATE;
    push32(&cpu, 0);
    push32(&cpu, 0x30000);
    push32(&cpu, WORK);
    push32(&cpu, 0x00fbb2f1);
    L_00FB98F0(&cpu);
    assert(cpu.esp == 0x18000);
    assert(rdf32(VALUES + 16) == 1.f / 256.f && rdf32(VALUES + 20) == 1.f / 256.f);
    assert(rdf32(VALUES + 32) == rdf32(WORK + 0xb0) &&
           rdf32(VALUES + 36) == rdf32(WORK + 0xb4) && !rdf32(VALUES + 40));
}
#endif

static void init(void) {
    wr32(WORK - 0x44, UPDATE);
    wr32(WORK - 8, 1);
    wr32(UPDATE + 8, 3);
    wr32(UPDATE + 0xc, EFFECT);
    wr32(UPDATE + 0x38, 3);
    wr32(UPDATE + 0x40, 4);
    wr32(UPDATE + 0x5c, 1);
    wr32(UPDATE + 0x60, 2);
    wr32(EFFECT + 0x18, DIR_FX);
    wr32(DIR_FX, TABLE);
    wr16(DIR_FX + 4, 10);
    wr32(DIR_FX + 0x18, PIXELS);
    wr16(DIR_FX + 0x1c, 10);
    wr32(PIXELS + 32, 0x41000);
    wr32(PIXELS + 44, 0x42000);
    for (unsigned ps = 2; ps <= 3; ++ps) {
        uint32_t entry = TABLE + ps * 16;
        uint32_t pass = ps == 2 ? HEIGHT : GUST;
        wr32(entry, ps == 2 ? 0xf0196d24 : 0x6a2f8c22);
        wr32(entry + 8, pass);
        wr16(entry + 12, 1);
        wr32(pass + 12, ps);
        wr32(pass + 16, PARAMS);
        wr16(pass + 20, ps == 2 ? 20 : 22);
    }
    wrf32(SRC + 0x40, 4.025018f);
    wrf32(SRC + 0x44, 8.502787f);
    wrf32(SRC + 0x48, -25.f);
#ifdef GTA4_GUST_LIFT
    cpu.esp = 0x18000;
    wr32(DIR_FX + 8, PARAMS);
    wr32(EFFECT + 0x14, VALUES);
    wr32(VALUES, VALUES + 16);
    wr32(VALUES + 4, VALUES + 32);
    wr8(PARAMS, 3);
    wr8(PARAMS + 48, 4);
    wr8(0x019fb558 + 3, 1);
    wr8(0x019fb558 + 4, 1);
    wrf32(0x019788e8, 1.f);
    check_lookup("drawHeightMapGusts", 4);
    check_lookup("drawHeightMap", 3);
#endif
}

static int sample(uint32_t ms, int mode) {
#ifdef GTA4_GUST_LIFT
    cpu.ecx = WORK;
    push32(&cpu, SRC);
    push32(&cpu, 0x015b6ea6);
    L_015B5D20(&cpu);
    assert(cpu.esp == 0x18000);
#else
    memcpy(GTA4_PTR(WORK), GTA4_PTR(SRC), 0xd0);
#endif
    int technique = gta4_ce_gust(WORK, ms, mode);
    assert(!memcmp(GTA4_PTR(SRC + 0x40), GTA4_PTR(WORK + 0x40), 12));
    assert(!rd32(SRC + 0xb0) && !rd32(SRC + 0xb4));
    if (technique) {
        assert(technique == 4 && rd32(UPDATE + 8) == 4);
        assert(rdf32(WORK + 0xa0) == 256.f && rdf32(WORK + 0xa4) == 256.f);
        assert(!rd32(WORK + 0xb8));
    } else {
        assert(!memcmp(GTA4_PTR(SRC + 0xa0), GTA4_PTR(WORK + 0xa0), 8));
        assert(!memcmp(GTA4_PTR(SRC + 0xb0), GTA4_PTR(WORK + 0xb0), 12));
    }
    return technique;
}

int main(void) {
    check_profiles();
    g_gta4_mem_base = calloc(1, END);
    assert(g_gta4_mem_base);
    init();
    assert(!sample(2560, CE_GUST_OFF) && !queries);
    writable = 0;
    assert(!sample(2560, CE_GUST_ON) && rd32(UPDATE + 8) == 3);
    writable = 1;
    assert(sample(2560, CE_GUST_ZERO) && !rd32(WORK + 0xb0) && !rd32(WORK + 0xb4));
#ifdef GTA4_GUST_LIFT
    check_pass(GUST);
#endif
    assert(sample(2560, CE_GUST_ON) && rdf32(WORK + 0xb0) == 46.f && rdf32(WORK + 0xb4) == 32.f);
#ifdef GTA4_GUST_LIFT
    check_pass(GUST);
#endif
    assert(!sample(2560, CE_GUST_OFF) && rd32(UPDATE + 8) == 3);
#ifdef GTA4_GUST_LIFT
    check_pass(HEIGHT);
#endif
    unsigned cold = queries, fronts = 0;
    float last = 0;
    for (unsigned ms = 0; ms < 65536; ++ms) {
        int active = sample(ms, CE_GUST_ON);
        float force = rdf32(WORK + 0xb0);
        assert(force >= 0 && force <= 46 && fabsf(force - last) < .06f);
        assert(!!active == (force > 0) && rd32(UPDATE + 8) == (active ? 4 : 3));
        if (force && !last) ++fronts;
        last = force;
    }
    assert(fronts == 8 && !last && queries == cold);
    assert(!sample(UINT32_MAX, CE_GUST_ON) && !sample(0, CE_GUST_ON));
    assert(!gta4_ce_gust(SRC, 2560, CE_GUST_ON));
    uint32_t reject[] = {WORK - 8, UPDATE + 12, EFFECT + 0x18, DIR_FX, TABLE + 0x20,
                         TABLE + 0x30, TABLE + 0x38, GUST + 12, GUST + 20, PIXELS + 44,
                         UPDATE + 0x38, UPDATE + 0x40, UPDATE + 0x5c, UPDATE + 0x60};
    for (unsigned i = 0; i < sizeof reject / sizeof *reject; ++i) {
        uint32_t old = rd32(reject[i]);
        assert(sample(2560, CE_GUST_ON));
        wr32(reject[i], 0);
        assert(!sample(2560, CE_GUST_ON));
        wr32(reject[i], old);
        if (reject[i] == UPDATE + 12) wr32(UPDATE + 8, 3); /* new effect owns its own handle */
        assert(rd32(UPDATE + 8) == 3);
    }
    wr32(TABLE + 0x38, END - 4);
    assert(!sample(2560, CE_GUST_ON));
    wr32(TABLE + 0x38, GUST);
    wr32(WORK + 0xf8, 0x800);
    assert(!sample(2560, CE_GUST_ON));
    wr32(WORK + 0xf8, 0);
    wrf32(SRC + 0xa0, NAN);
    assert(!sample(2560, CE_GUST_ON));
    wrf32(SRC + 0xa0, 0.f);
    wrf32(SRC + 0x48, -40.f);
    assert(sample(2560, CE_GUST_ON));
    gta4_ce_gust_reset();
    assert(rd32(UPDATE + 8) == 3);
    wr32(UPDATE + 8, 4); /* a foreign override must never be claimed */
    assert(!sample(2560, CE_GUST_ON) && !sample(2560, CE_GUST_OFF) && rd32(UPDATE + 8) == 4);
    free(g_gta4_mem_base);
    puts("CE rain: stock/zero/gust/stock, 8 fronts, unchanged XYZ and fallback passed");
    return 0;
}
