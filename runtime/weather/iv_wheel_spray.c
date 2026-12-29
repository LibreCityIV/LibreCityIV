/* CE 1.2.0.59. Turn the stock wet-road displacement spray away from
 * the car. IV still owns contact, allocation, intensity and lifetime. */
#include "iv_wheel_spray.h"
#include "../core/cpu.h"
#include <math.h>

void __real_L_00F97490(CPU *);
static int enabled;

void gta4_wheel_spray_start(int on) {
    enabled = on;
}

static void deflect(uint32_t matrix, float speed, float wet) {
    /* 00F97410 has already stored the emitter relative to the car.
     * The contact's local X identifies the side even in a bend. The
     * transverse axis reverses when backing up. Fade through a slide. */
    float side = rdf32(matrix + 0x30), across = rdf32(matrix);
    if (!(fabsf(side) > .25f && fabsf(side) < 2.f && fabsf(across) <= 1.01f &&
          speed > 1.f/6 && speed <= 1 && wet > 0 && wet <= 1)) return;

    /* CE passes min(m/s / 12, 1) and the wet branch's own blend.
     * Open the fan from 2 to 9 m/s. At full strength the rear jet
     * yaws out 27 degrees and the upright mist leans the same way.
     * Half-angle form keeps both rotations rigid without trig. */
    float gain = fminf(1, (12*speed - 2) / 7) * wet;
    float t = copysignf(.24f, side) * across * gain;
    float s = (2*t) / (1 + t*t), c = 1 - s*t;
    for (unsigned i = 0; i < 12; i += 4) {
        float x = rdf32(matrix + i), y = rdf32(matrix + 0x10 + i);
        float z = rdf32(matrix + 0x20 + i);
        float outward = c*x + s*y;
        wrf32(matrix + i, c*outward - s*z);
        wrf32(matrix + 0x10 + i, c*y - s*x);
        wrf32(matrix + 0x20 + i, c*z + s*outward);
    }
}

/* 0145FD10 -> 015E41D0 -> setter for "speed". Load and wet have
 * already been set. Leave the separate friction and open-water paths,
 * dry wheel rules and events with other names alone. */
void __wrap_L_00F97490(CPU *c) {
    if (enabled && rd32(c->esp) == 0x015E463Au &&
        rd32(c->ebp + 4) == 0x0145FE44u && rd8(c->ebp + 0x20) &&
        rd32(rd32(c->ebp + 0x14) + 0x3c) == 0xE82A4583u && /* wheel_disp_hard_w */
        !rd8(GVA(0x01B6923Cu))) {
        deflect(c->ecx + 0x120, rdf32(c->esp + 8), rdf32(c->ebp + 0x1c));
    }
    __real_L_00F97490(c);
}
