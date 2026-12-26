/* Host-only synthetic model. Compare the CE iterator and visibility checks
 * with the ARM64 override against the same instrumented mock device. */
#include "cpu.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

uint8_t *g_gta4_mem_base;
enum {
    MODEL = 0x10000, MAP = 0x10100, BINDINGS = 0x10200, MATERIALS = 0x10300,
    PARTS = 0x10400, DRAW_VT = 0x10500, DEVICE = 0x10600, DEV_VT = 0x10700,
    DRAW = 0x10800, SET_RS = 0x10900, STATE_PAIR = 0x10A00,
    FIRST = 0x11000, STACK = 0x20000, BOUNDS = 0x22000, FRUSTUM = 0x23000,
    RAGE_ZWRITE = 2, D3DRS_ZWRITEENABLE = 14
};
typedef struct {
    int count, restores, zwrite;
    char flags[6], at_draw[6];
} Trace;
static Trace trace;
static int hidden;
static int next_part;

void L_00DEDF60(CPU *c) { abort(); }
void gta4_native_grc_portal_frustum_cull(CPU *c);

#ifdef MATERIAL_STANDALONE
/* Observe the call boundary without the CE lift, game data or a graphics API. */
void L_00DBEBE0(CPU *c) {
    while (hidden & (1 << next_part)) ++next_part;
    assert(rd32(c->esp + 4) == MODEL && rd32(c->esp + 8) == next_part);
    ++next_part;
    assert(trace.count < 5 && rd32(c->esp + 16) <= 1);
    trace.flags[trace.count++] = '0' + rd32(c->esp + 16);
    c->esp += 20;
}
#else
/* Use the original CE sphere routine instead of its native override in the reference. */
void L_00DC1F80(CPU *c);
void L_00DC1E40_orig(CPU *c);
#define gta4_native_grc_frustum_cull_sphere L_00DC1E40_orig
void L_00DBEBE0(CPU *c);
void L_00DBC8F0(CPU *c);

/* The mock effect applies only the synthetic material's declared ZWrite.
 * The restore path is the actual L_00DBC8F0 and goes through the vtable. */
void gta4_native_grc_effect_apply_pass(CPU *c) {
    if (rd16(c->ecx + 0x1C)) {
        assert(rd32(c->ecx + 0x18) == STATE_PAIR);
        trace.zwrite = rd32(STATE_PAIR + 4);
    }
    c->esp += 20;
}

void gta4_dispatch_ic_slow(CPU *c, uint32_t target, gta4_ic_slot_t *slot) {
    if (target == DRAW) {
        while (hidden & (1 << next_part)) ++next_part;
        assert(trace.count < 5 && c->ecx == rd32(PARTS + 4 * next_part));
        ++next_part;
        trace.flags[trace.count] = '0' + rd8(0x0217D94B);
        trace.at_draw[trace.count++] = '0' + trace.zwrite;
        c->esp += 4;
    } else {
        assert(target == SET_RS && rd32(c->esp + 4) == DEVICE);
        assert(rd32(c->esp + 8) == D3DRS_ZWRITEENABLE && rd32(c->esp + 12) == 1);
        trace.zwrite = 1;
        ++trace.restores;
        c->esp += 16;
    }
}

#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wparentheses-equality"
#include "material_lift.h"
#pragma clang diagnostic pop
#endif

static Trace run(void (*iterator)(CPU *), int count, int same, int filter, int pattern, int force_a) {
    CPU cpu = {0};
    trace = (Trace){.zwrite = 1};
    next_part = 0;
    g_gta4_mem_base = calloc(1, 0x02600000);
    assert(g_gta4_mem_base);
    wr32(MODEL + 4, PARTS);
    wr32(MODEL + 0x10, MAP);
    wr16(MODEL + 0x1A, count);
    wr32(BINDINGS + 8, MATERIALS);
    wr32(DRAW_VT + 8, DRAW);
    wr32(0x0217D8D8, DEVICE);
    wr32(DEVICE, DEV_VT);
    wr32(DEV_VT + 0xE4, SET_RS);
    wr32(0x01AA1978 + 4 * RAGE_ZWRITE, D3DRS_ZWRITEENABLE);
    wr32(0x019FB420 + 4 * RAGE_ZWRITE, 1);
    wr32(STATE_PAIR, RAGE_ZWRITE);
    wr32(STATE_PAIR + 4, 0);
    if (hidden) {
        /* Identity transform. A sphere crossing x=0 requires per-part tests. */
        wr32(MODEL + 0xC, BOUNDS);
        wr32(0x0218583C, FRUSTUM);
        wr8(0x021859B9, 1);
        for (int i = 0; i < 4; ++i) wrf32(FRUSTUM + 0x80 + 20*i, 1);
        wrf32(FRUSTUM + 0x300, 1);
        for (int i = 1; i < 6; ++i) wrf32(FRUSTUM + 0x30C + 16*i, 10);
        wrf32(BOUNDS, -1);
        wrf32(BOUNDS + 12, 4);
        for (int i = 0; i < count; ++i) {
            wrf32(BOUNDS + 16*(i+1), (hidden & (1 << i)) ? -2 : 2);
            wrf32(BOUNDS + 16*(i+1) + 12, 1);
        }
    }
    if (force_a) wr32(0x021859D4, FIRST);
    for (int i = 0; i < (pattern >= 0 && count < 2 ? 2 : count); ++i) {
        uint32_t node = FIRST + i * 0x500, effect = node + 0x100;
        uint32_t technique = node + 0x200, pass = node + 0x300, part = node + 0x400;
        wr16(MAP + i * 2, pattern < 0 ? i : (pattern >> i) & 1);
        wr32(PARTS + i * 4, part);
        wr32(part, DRAW_VT);
        wr32(MATERIALS + i * 4, node);
        wr8(node + 9, 2);
        wr16(node + 0xE, same ? 1 : i + 1);
        wr32(node + 0x40, node + 0x50);
        wr8(node + 0x50, 1);
        wr32(node + 0x18, effect);
        wr32(effect, technique);
        wr32(technique + 8, pass);
        wr16(technique + 0xC, 1);
        if (!i || same) {
            wr32(pass + 0x18, STATE_PAIR);
            wr16(pass + 0x1C, 1);
        }
    }
    cpu.ecx = MODEL;
    cpu.esp = STACK;
    wr32(STACK + 4, BINDINGS);
    wr32(STACK + 8, filter);
    iterator(&cpu);
    assert(cpu.esp == STACK + 16);
    free(g_gta4_mem_base);
    g_gta4_mem_base = NULL;
    return trace;
}

#ifdef MATERIAL_STANDALONE
int main(void) {
    const struct { int pattern, mask, force_a; const char *flags; } cases[] = {
        {0, 0, 0, "001"},  /* AAA */
        {2, 0, 0, "111"},  /* ABA */
        {2, 0, 1, "001"},  /* ABA with the override */
        {0, 2, 0, "11"},   /* The hidden middle part interrupts reuse. */
        {0, 2, 1, "01"},   /* An override bypasses the lookahead. */
        {0, 7, 0, ""},
    };
    for (size_t i = 0; i < sizeof(cases) / sizeof(*cases); ++i) {
        hidden = cases[i].mask;
        Trace t = run(gta4_native_grc_portal_frustum_cull, 3, 0, 2, cases[i].pattern, cases[i].force_a);
        if (strcmp(t.flags, cases[i].flags)) {
            fprintf(stderr, "case %zu: expected flags %s, got %s\n", i, cases[i].flags, t.flags);
            return 1;
        }
    }
    return 0;
}
#else
static int matches(Trace observed, Trace expected) {
    return observed.count == expected.count && observed.restores == expected.restores &&
           observed.zwrite == expected.zwrite && !strcmp(observed.flags, expected.flags) &&
           !strcmp(observed.at_draw, expected.at_draw);
}

int main(int argc, char **argv) {
    int known = argc > 1 && !strcmp(argv[1], "--expect-inversion");
    const struct { const char *name; int count, same, filter; Trace ce, inverted; } cases[] = {
        {"filtered", 2, 0, 99, {0,0,1,"",""}, {0,0,1,"",""}},
        {"single",   1, 0,  2, {1,1,1,"1","0"}, {1,1,1,"1","0"}},
        {"same",     2, 1,  2, {2,1,1,"01","00"}, {2,2,1,"11","00"}},
        {"distinct", 2, 0,  2, {2,1,1,"11","01"}, {2,0,0,"01","00"}},
    };
    int failures = 0;
    for (int i = 0; i < sizeof(cases) / sizeof(*cases); ++i) {
        Trace ref = run(L_00DD4C50_orig, cases[i].count, cases[i].same, cases[i].filter, -1, 0);
        Trace opt = run(gta4_native_grc_portal_frustum_cull, cases[i].count, cases[i].same, cases[i].filter, -1, 0);
        printf("%s CE/native flags=%s/%s restores=%d/%d ZWrite@draw=%s/%s final=%d/%d\n",
               cases[i].name, ref.flags, opt.flags, ref.restores, opt.restores,
               ref.at_draw, opt.at_draw, ref.zwrite, opt.zwrite);
        Trace expected = known ? cases[i].inverted : cases[i].ce;
        if (!matches(ref, cases[i].ce) || !matches(opt, expected)) ++failures;
    }
    if (argc > 1 && !strcmp(argv[argc-1], "--matrix")) {
        for (int force = 0; force <= 1; ++force) {
            for (int partial = 0; partial <= 1; ++partial) {
                int total = 0, mismatches = 0, wrong_depth = 0;
                for (int n = partial ? 3 : 1; n <= (partial ? 3 : 5); ++n) {
                    for (hidden = partial; hidden <= (partial ? 7 : 0); ++hidden) {
                        for (int pattern = 0; pattern < (1 << n); ++pattern) {
                            Trace ref = run(L_00DD4C50_orig, n, 0, 2, pattern, force);
                            Trace opt = run(gta4_native_grc_portal_frustum_cull, n, 0, 2, pattern, force);
                            assert(ref.count == n - __builtin_popcount(hidden));
                            total++;
                            mismatches += !matches(ref, opt);
                            wrong_depth += ref.zwrite != opt.zwrite || strcmp(ref.at_draw, opt.at_draw);
                        }
                    }
                }
                hidden = 0;
                printf("partial=%d force_a=%d mismatches=%d/%d depth differences=%d\n",
                       partial, force, mismatches, total, wrong_depth);
                if (known) {
                    const int expected_depth[2][2] = {{42, 18}, {0, 24}};
                    failures += mismatches != (partial ? 40 : 60) || wrong_depth != expected_depth[force][partial];
                } else {
                    failures += mismatches;
                }
            }
        }
    }
    printf("Expected %s, unexpected cases=%d\n", known ? "known inversion" : "CE parity", failures);
    return !!failures;
}
#endif
