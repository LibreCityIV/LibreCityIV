/* Standalone geometry probe. Link runtime/weather/ce_ripple_edge.c, no game.
 * The two guest calls simulate a vertical query over two parallel wet planes.
 * This measures possible XY coverage, not shader visibility or frame cost. */
#include "../../runtime/weather/ce_ripple_edge.h"
#include "../../runtime/core/tls_seh.h"
#include <assert.h>
#include <stdio.h>

uint8_t *g_gta4_mem_base;
uint32_t g_image_delta;
static CPU cpu;
static unsigned queries;
static double nx, ny;
static const float sx = .12f, sy = -.10f;

CPU *gta4_tls_get_current_cpu(void) { return &cpu; }

void L_00E57C10(CPU *c) {
    assert(!(c->ecx & 15));
    c->esp += 4;
}

void L_013E4510(CPU *c) {
    uint32_t line = rd32(c->esp + 4), hit = rd32(c->esp + 16);
    float x = rdss(line), y = rdss(line + 4);
    float z = 4 + sx*x + sy*y;
    assert(fabsf(rdss(line + 8) - (z + .12f)) < .00001f);
    assert(fabsf(rdss(c->esp + 8) - (z - .12f)) < .00001f);
    wrf32(hit + 0x18, z + (nx*x + ny*y >= .30 ? .08f : 0));
    wr8(hit + 0x48, 97);
    c->eax = 1;
    c->esp += 4;
    FS_WR32(c, GTA4_TIB_OFF_LAST_ERROR, 99);
    ++queries;
}

static RippleBounds sample(unsigned degrees, unsigned high_first) {
    double angle = degrees * acos(-1.) / 180;
    nx = cos(angle);
    ny = sin(angle);
    queries = 0;
    unsigned char before[offsetof(CPU, ic)];
    memcpy(before, &cpu, sizeof before);
    uint32_t tick = 1 + 2*degrees + high_first;
    if (high_first) {
        /* Both surfaces report 97. The higher one misses the predicted
         * plane by 8 cm and must not take the lower sole's wave. */
        float x = .32f*nx, y = .32f*ny;
        RippleBounds high = gta4_ce_ripple_edge(&cpu, tick, x, y, 4 + sx*x + sy*y, sx, sy);
        assert(!high.xp && !high.xm && !high.yp && !high.ym && queries == 1);
    }
    RippleBounds b = gta4_ce_ripple_edge(&cpu, tick, 0, 0, 4, sx, sy);
    unsigned used = queries;
    RippleBounds repeat = gta4_ce_ripple_edge(&cpu, tick, 0, 0, 4, sx, sy);
    assert(!repeat.xp && !repeat.xm && !repeat.yp && !repeat.ym && queries == used);
    assert(!memcmp(before, &cpu, sizeof before));
    assert(FS_RD32(&cpu, GTA4_TIB_OFF_LAST_ERROR) == 7);
    assert(queries >= 5 && queries <= 9);
    return b;
}

int main(void) {
    g_gta4_mem_base = calloc(1, 0x2300000);
    assert(g_gta4_mem_base);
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

    /* A walk at 340 ms in iv_ripples.c gives .085 + .46 * .65 m.
     * Sample one ideal circumference. For comparison use the convex hull
     * of the same four accepted points. Only this fixture guarantees a
     * convex wet region. Real puddles may have holes or multiple edges. */
    unsigned over = 0, wet = 0, quad_over = 0, hull_over = 0, quad_lost = 0, hull_lost = 0;
    for (unsigned angle = 0; angle < 90; ++angle) {
        RippleBounds b = sample(angle, 0);
        assert(b.xp > 0 && b.xm > 0 && b.yp > 0 && b.ym > 0);
        if (!angle) {
            assert(b.xp == .275f && b.xm == .55f && b.yp == .55f && b.ym == .55f);
        }
        if (angle == 0 || angle == 45)
            printf("%u deg E/W/N/S %.4f %.4f %.4f %.4f rays=%u\n",
                   angle, b.xp, b.xm, b.yp, b.ym, queries);
        RippleBounds retry = sample(angle, 1);
        assert(retry.xp > 0 && retry.xm > 0 && retry.yp > 0 && retry.ym > 0);
        assert(retry.xp <= b.xp && retry.xm <= b.xm && retry.yp <= b.yp && retry.ym <= b.ym);
        if (!angle) {
            assert(retry.xp == .275f && retry.xm == .55f && retry.yp == .55f && retry.ym == .55f);
            assert(queries == 8);
        }
        for (unsigned i = 0; i < 360; ++i) {
            double a = i * acos(-1.) / 180;
            double x = .384*cos(a), y = .384*sin(a);
            double u = fabs(x) / (x >= 0 ? b.xp : b.xm);
            double v = fabs(y) / (y >= 0 ? b.yp : b.ym);
            int quad = u <= 1 && v <= 1, hull = u+v <= 1;
            if (nx*x + ny*y >= .30) {
                ++over;
                quad_over += quad;
                hull_over += hull;
            } else {
                ++wet;
                quad_lost += !quad;
                hull_lost += !hull;
            }
        }
    }
    printf("beyond curb admitted / %u: quad=%u hull=%u\n", over, quad_over, hull_over);
    printf("on water rejected / %u: quad=%u hull=%u\n", wet, quad_lost, hull_lost);
    assert(over && wet && over + wet == 90*360);
    assert(!hull_over && hull_lost >= quad_lost);

    free(g_gta4_mem_base);
    return 0;
}
