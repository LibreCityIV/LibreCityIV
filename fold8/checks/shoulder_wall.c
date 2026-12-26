/* Compare one call to the CE sweep with two calls over the same segments.
 * The only moving probe is a shoulder. The wall is the plane x = 0.
 * A clear polyline says nothing about the unsampled animation between poses. */
#include "../../runtime/motion/ce_sweep.h"
#include <assert.h>
#include <stdio.h>

uint8_t *g_gta4_mem_base;
uint32_t g_image_delta;
enum { PED = 0x10000, TMP = 0x20000 };
static CPU cpu;
static unsigned casts;
static float margin;

void L_00E57C10(CPU *c) { c->esp += 4; }

void L_013E35E0(CPU *c) {
    uint32_t a = rd32(c->esp+4), b = rd32(c->esp+8);
    assert(rd32(c->esp+16) == PED);
    float edge = fminf(rdss(a), rdss(b)) - rdss(c->esp+12);
    margin = fminf(margin, edge);
    ++casts;
    c->eax = edge < 0;
    c->esp += 4;
}

static int check(CEPose path[3], int split) {
    casts = 0;
    margin = INFINITY;
    if (!split) return gta4_ce_sweep(&cpu, TMP, PED, path, 3, 0);
    int first = gta4_ce_sweep(&cpu, TMP, PED, path, 2, 0);
    return first == 1 ? gta4_ce_sweep(&cpu, TMP, PED, path+1, 2, 0) : first;
}

int main(void) {
    g_gta4_mem_base = calloc(1, 0x1d00000);
    assert(g_gta4_mem_base);
    wr32(0x01C49C78, 1);
    wr32(PED+0x28, 3<<6);
    wr32(PED+0x7b0, 1);
    CEPose path[3] = {0};
    for (unsigned i = 0; i < 3; ++i) {
        for (unsigned k = 0; k < CE_POSE_COUNT; ++k)
            path[i].points[k] = (IVGetupVec){.5f, 0, 1};
        path[i].points[CE_POSE_L_SHOULDER] = (IVGetupVec){.11f, 0, 1 + .1f*i};
    }
    const int bend_mm[] = {0, -15, 15, 25};
    for (unsigned i = 0; i < sizeof bend_mm / sizeof *bend_mm; ++i) {
        path[1].points[CE_POSE_L_SHOULDER].x = .11f + .001f*bend_mm[i];
        int full = check(path, 0);
        float full_margin = margin;
        unsigned full_casts = casts;
        int split = check(path, 1);
        assert(split == (bend_mm[i] != -15));
        assert(full == 0 || full == split);
        if (!bend_mm[i]) assert(full == 1);
        printf("bend=%+d mm  full clear=%d gap=%+.1f mm casts=%u  "
               "split clear=%d gap=%+.1f mm casts=%u\n", bend_mm[i],
               full, 1000*full_margin, full_casts, split, 1000*margin, casts);
    }
    free(g_gta4_mem_base);
    return 0;
}
