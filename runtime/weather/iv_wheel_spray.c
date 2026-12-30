/* CE 1.2.0.59. Local changes to existing wheel and ambient particles.
 * IV still owns contact, allocation and lifetime. */
#include "iv_wheel_spray.h"
#include "rain_gusts.h"
#include "../core/cpu.h"

void __real_L_00F97490(CPU *);
static int enabled, street_gusts, wake;

void gta4_wheel_spray_start(int on) {
    enabled = on;
}

void gta4_street_gust_start(int on) {
    street_gusts = on;
}

/* Only remember stationary vents already emitting on this guest thread.
 * No references to guest objects survive a call. If the two updates are
 * on different threads, IV keeps its ordinary local wind. */
typedef struct {
    float x, y, z, peak;
    uint32_t seen, hit;
} Vent;
enum { VENTS = 8 };
static _Thread_local Vent vents[VENTS];

void gta4_street_wake_start(int on) {
    wake = on;
    for (unsigned i = 0; i < VENTS; i++) vents[i] = (Vent){0};
}

static float impulse(const Vent *v, uint32_t now) {
    uint32_t age = now - v->hit;
    if (age >= 640) return 0;
    float t = 1 - age * (1.f / 640);
    return v->peak * t*t*(3 - 2*t);
}

static float at_vent(uint32_t position, uint32_t now) {
    float x = rdf32(position), y = rdf32(position+4), z = rdf32(position+8);
    Vent *empty = NULL;
    for (unsigned i = 0; i < VENTS; i++) {
        Vent *v = vents+i;
        if (now - v->seen > 250 || !v->seen) {
            empty = v;
        } else if (v->x == x && v->y == y && v->z == z) {
            v->seen = now;
            return impulse(v, now);
        }
    }
    if (empty) *empty = (Vent){x, y, z, 0, now, 0};
    return 0;
}

static void pass_vent(uint32_t wheel, float speed, float wet, float scale) {
    /* IV reports 1 at 12 m/s for hard roads, but at 8 m/s in a puddle.
     * Keep the same 3 m/s threshold when a tyre crosses the boundary. */
    float mps = speed * scale;
    if (!(mps > 3 && speed <= 1 && wet > 0 && wet <= 1)) return;
    float strength = wet * fminf(1, (mps-3)*(1.f/6));
    uint32_t now = rd32(GVA(0x01B035B4u));
    float x = rdf32(wheel+0x90), y = rdf32(wheel+0x94), z = rdf32(wheel+0x98);
    for (unsigned i = 0; i < VENTS; i++) {
        Vent *v = vents+i;
        if (!v->seen || now - v->seen > 250) continue;
        float dx = x - v->x, dy = y - v->y, dz = z - v->z;
        /* Ellipsoid with 2 m reach on the road and 0.5 m vertically.
         * Take the strongest tyre instead of stacking repeated calls. */
        float near = 1 - .25f*(dx*dx + dy*dy) - 4*dz*dz;
        float kick = near * strength;
        if (kick > 0 && kick > impulse(v, now)) {
            v->peak = kick;
            v->hit = now;
        }
    }
}

/* 015B7310 supplies rain mist and wind-blown debris near the camera.
 * 016B3C10 has already applied the placement's entityFx.dat gates.
 * Let the rain lead, followed by steam, then heavier street litter.
 * Share the rain envelope, leaving direction and shelter to IV. */
static void street_wind(CPU *c) {
    unsigned lag;
    int manhole = 0;
    switch (rd32(c->esp)) {
        case 0x016EDB7Du: lag = 0; break;   /* rain_mist: wind */
        case 0x016EDD64u: lag = 260; break; /* wind_debris: wind */
        case 0x016B410Cu:
            switch (rd32(c->esi + 4)) {
                case 0x3FBF47D4u: /* ambient_steam_manhole */
                    manhole = 1;
                    lag = 140;
                    break;
                case 0x4EE615E9u: /* ambient_steam_exhaust */
                case 0xD8FB9298u: /* ambient_hotdogstand */
                    lag = 140;
                    break;
                case 0x431A6FA3u: /* ambient_rubbish_windy */
                case 0xB51546E6u: /* ambient_leaves_windy */
                    lag = 260;
                    break;
                default: return;
            }
            break;
        default: return;
    }
    if (!street_gusts && !manhole) return;

    /* Each caller pushes a by-value copy. Keep zero exposure, abnormal
     * mod ranges and mission weather intact. Fade in with the rain. */
    float wind = rdf32(c->esp + 8), rain = rdf32(GVA(0x01C6DEACu));
    if (!(wind > 0 && wind <= 1 && rain > 0 && rain <= 1) || rd8(GVA(0x01B6923Cu))) return;
    uint32_t now = rd32(GVA(0x01B035B4u));
    if (street_gusts) {
        float crest = gta4_gust_gain(now - lag);
        float strength = 1 + (crest - .5f) * fminf(1, 2*rain);
        wind = fminf(1, wind * strength);
    }
    /* World position supplied to IV's wind grid at 016B3F49. The
     * setter's return address and two arguments add 12 bytes. */
    if (wake && manhole)
        wind += (1 - wind) * at_vent(c->esp + 0x4c, now);
    wrf32(c->esp + 8, wind);
}

static void deflect(uint32_t matrix, float speed, float wet, int puddle) {
    /* 00F97410 has already stored the emitter relative to the car.
     * The contact's local X identifies the side even in a bend. The
     * transverse axis reverses when backing up. Fade through a slide. */
    float side = rdf32(matrix + 0x30), across = rdf32(matrix);
    if (!(fabsf(side) > .25f && fabsf(side) < 2.f && fabsf(across) <= 1.01f &&
          speed > 0 && speed <= 1 && wet > 0 && wet <= 1)) return;

    /* IV saturates speed at 12 m/s for displacement and 8 for friction.
     * The puddle plume opens more sharply, to 38 degrees instead of 27.
     * Its local Y points back, opposite the road emitter's Y. */
    float mps = speed * (puddle ? 8 : 12);
    if (mps <= 2) return;
    float gain = fminf(1, (mps - 2) / (puddle ? 6 : 7)) * wet;
    float t = copysignf(puddle ? .34f : .24f, side) * across * gain;
    float s = (2*t) / (1 + t*t), c = 1 - s*t;
    float yaw = puddle ? -s : s;
    for (unsigned i = 0; i < 12; i += 4) {
        float x = rdf32(matrix + i), y = rdf32(matrix + 0x10 + i);
        float z = rdf32(matrix + 0x20 + i);
        float outward = c*x + yaw*y;
        wrf32(matrix + i, c*outward - s*z);
        wrf32(matrix + 0x10 + i, c*y - yaw*x);
        wrf32(matrix + 0x20 + i, c*z + s*outward);
    }
}

/* 0145FD10 -> 015E41D0 or 015E4830 -> "speed". Both callers have
 * already established contact and a live emitter. Water shares an
 * event name with puddles, so also check the material used at 0145FF4A. */
void __wrap_L_00F97490(CPU *c) {
    if (street_gusts || wake) street_wind(c);
    uint32_t pc = (enabled || wake) ? rd32(c->esp) : 0;
    if (pc == 0x015E463Au &&
        rd32(c->ebp + 4) == 0x0145FE44u && rd8(c->ebp + 0x20) &&
        rd32(rd32(c->ebp + 0x14) + 0x3c) == 0xE82A4583u && /* wheel_disp_hard_w */
        !rd8(GVA(0x01B6923Cu))) {
        float speed = rdf32(c->esp + 8), wet = rdf32(c->ebp + 0x1c);
        if (wake) pass_vent(c->edi, speed, wet, 12);
        if (enabled) deflect(c->ecx + 0x120, speed, wet, 0);
    } else if (pc == 0x015E4CD2u &&
               rd32(c->ebp + 4) == 0x0145FDBCu && rd8(c->ebp + 0x24) &&
               rd32(rd32(c->ebp + 0x14) + 0x2c) == 0xB6D8885Au && /* wheel_friction_water */
               !rd8(GVA(0x01B6923Cu))) {
        unsigned material = rd8(c->edi + 0xd8);
        if (material == 96 || material == 97) {
            float speed = rdf32(c->esp + 8), wet = rdf32(c->ebp + 0x1c);
            if (wake) pass_vent(c->edi, speed, wet, 8);
            if (enabled) deflect(c->ecx + 0x120, speed, wet, 1);
        }
    }
    __real_L_00F97490(c);
}
