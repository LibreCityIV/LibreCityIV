/* CE 1.2.0.59. Local changes to existing wheel and ambient particles.
 * IV still owns contact, allocation and lifetime. */
#include "iv_wheel_spray.h"
#include "rain_gusts.h"
#include "../core/cpu.h"

void __real_L_00F97490(CPU *);
static int enabled, street_gusts, wake, plume;

void gta4_wheel_spray_start(int on) {
    enabled = on;
}

void gta4_wheel_plume_start(int mode) {
    plume = mode;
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
enum { VENTS = 8, VENT_POSITION = 0x4c };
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

enum { FX_UNCHANGED, FX_ROAD, FX_PUDDLE, FX_MIST, FX_DEBRIS, FX_STEAM, FX_LITTER, FX_VENT, FX_WAKE, FX_PLUME, FX_GROUPS };

#ifdef GTA4_MAC_CITY
#include "../host/fold8_trial.h"
#include <string.h>

static unsigned probing, changes[FX_GROUPS];
enum { JET_SLOTS = 4 };
static uint64_t jets[JET_SLOTS];

void gta4_street_fx_probe(int on) {
    if (on) {
        for (unsigned i = 0; i < JET_SLOTS; i++)
            __atomic_store_n(jets+i, 0, __ATOMIC_RELAXED);
        for (unsigned i = 0; i < FX_GROUPS; i++)
            __atomic_store_n(changes+i, 0, __ATOMIC_RELAXED);
    }
    __atomic_store_n(&probing, !!on, __ATOMIC_RELEASE);
}

static int counting(void) {
    return __atomic_load_n(&probing, __ATOMIC_ACQUIRE);
}

static unsigned changed(unsigned group) {
    return __atomic_fetch_add(changes+group, 1, __ATOMIC_RELAXED);
}

/* CE's vehicle-up callback 015A9080 already cast the ray from this
 * effect's world position. Other emitters use it too. Observe only
 * transitions at the Broker hydrant, independently of particle binding. */
static void jet_result(uint32_t fx, int hit, int bound) {
    float x = rdf32(fx+0xd0), y = rdf32(fx+0xd4), z = rdf32(fx+0xd8);
    if (!(fabsf(x-934.642f) < 1 && fabsf(y+562.139f) < 1 && fabsf(z-13.04f) < 1)) return;
    /* Two emitters can alternate at the same XY in a single frame.
     * The address is an identity token only, never followed or logged. */
    uint64_t state = ((uint64_t)fx << 32) | (unsigned)(2*hit + bound);
    for (unsigned i = 0; i < JET_SLOTS; ++i) {
        uint64_t old = __atomic_load_n(jets+i, __ATOMIC_RELAXED);
        if (old && (old >> 32) != fx) continue;
        if (old == state) return;
        if (__atomic_compare_exchange_n(jets+i, &old, state, 0, __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {
            GTA4_TRIAL_LOG("city_jet ms=%u hit=%d bound=%d x=%.3f y=%.3f z=%.3f slot=%u",
                           rd32(GVA(0x01B035B4u)), hit, bound, x, y, z, i);
            return;
        }
        if ((old >> 32) == fx) return;
    }
}

void gta4_street_fx_report(unsigned ms) {
    if (!counting()) return;
    unsigned n[FX_GROUPS];
    for (unsigned i = 0; i < FX_GROUPS; i++)
        n[i] = __atomic_load_n(changes+i, __ATOMIC_RELAXED);
    /* Steam includes vents. Wake counts vents affected by a tyre. */
    unsigned vents = n[FX_VENT]+n[FX_WAKE];
    GTA4_TRIAL_LOG("city_fx ms=%u road=%u puddle=%u mist=%u debris=%u steam=%u litter=%u wake=%u vent=%u plume=%u",
                   ms, n[FX_ROAD], n[FX_PUDDLE], n[FX_MIST], n[FX_DEBRIS],
                   n[FX_STEAM]+vents, n[FX_LITTER], n[FX_WAKE], vents, n[FX_PLUME]);
}
#endif

/* 015B7310 supplies rain mist and wind-blown debris near the camera.
 * 016B3C10 has already applied the placement's entityFx.dat gates.
 * Let the rain lead, followed by steam, then heavier street litter.
 * Share the rain envelope, leaving direction and shelter to IV. */
static unsigned street_wind(CPU *c) {
    unsigned lag, group;
    switch (rd32(c->esp)) {
        case 0x016EDB7Du: group = FX_MIST; lag = 0; break;   /* rain_mist: wind */
        case 0x016EDD64u: group = FX_DEBRIS; lag = 260; break; /* wind_debris: wind */
        case 0x016B410Cu:
            switch (rd32(c->esi + 4)) {
                case 0x3FBF47D4u: /* ambient_steam_manhole */
                    group = FX_VENT;
                    lag = 140;
                    break;
                case 0x4EE615E9u: /* ambient_steam_exhaust */
                case 0xD8FB9298u: /* ambient_hotdogstand */
                    group = FX_STEAM;
                    lag = 140;
                    break;
                case 0x431A6FA3u: /* ambient_rubbish_windy */
                case 0xB51546E6u: /* ambient_leaves_windy */
                    group = FX_LITTER;
                    lag = 260;
                    break;
                default: return FX_UNCHANGED;
            }
            break;
        default: return FX_UNCHANGED;
    }
    if (!street_gusts && group != FX_VENT) return FX_UNCHANGED;

    /* Each caller pushes a by-value copy. Keep zero exposure, abnormal
     * mod ranges and mission weather intact. Fade in with the rain. */
    float original = rdf32(c->esp + 8), wind = original, rain = rdf32(GVA(0x01C6DEACu));
    if (!(wind > 0 && wind <= 1 && rain > 0 && rain <= 1) || rd8(GVA(0x01B6923Cu))) return FX_UNCHANGED;
    uint32_t now = rd32(GVA(0x01B035B4u));
    if (street_gusts) {
        float crest = gta4_gust_gain(now - lag);
        /* Across the eight slots the crest averages .2. Keep the mean
         * wind from IV before clipping, with the same 1.5x peak. */
        float strength = 1 + (.625f*crest - .125f) * fminf(1, 2*rain);
        wind = fminf(1, wind * strength);
    }
    /* World position supplied to IV's wind grid at 016B3F49. The
     * setter's return address and two arguments add 12 bytes. */
    float gust = wind;
    if (wake && group == FX_VENT)
        wind += (1 - wind) * at_vent(c->esp + VENT_POSITION, now);
    if (wind == original) return FX_UNCHANGED;
    wrf32(c->esp + 8, wind);
    return wind != gust ? FX_WAKE : group;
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
#ifdef GTA4_MAC_CITY
    unsigned char before[48];
    int measure = counting();
    if (measure) memcpy(before, GTA4_PTR(matrix), sizeof(before));
#endif
    for (unsigned i = 0; i < 12; i += 4) {
        float x = rdf32(matrix + i), y = rdf32(matrix + 0x10 + i);
        float z = rdf32(matrix + 0x20 + i);
        float outward = c*x + yaw*y;
        wrf32(matrix + i, c*outward - s*z);
        wrf32(matrix + 0x10 + i, c*y - yaw*x);
        wrf32(matrix + 0x20 + i, c*z + s*outward);
    }
#ifdef GTA4_MAC_CITY
    if (measure && memcmp(before, GTA4_PTR(matrix), sizeof(before)))
        changed(puddle ? FX_PUDDLE : FX_ROAD);
#endif
}

/* CE and FF2 bind wet then speed. Capture the old values only between
 * these two consecutive setters. The guest address is an identity token. */
static _Thread_local struct { uint32_t fx; float wet, speed; } prior;
static const float even_scale = 2.5f, leading_scale = 1.5f, trailing_scale = 3.2f;

static float plume_size(float radius, float speed, float wet, float factor) {
    /* Blend over 4..8 m/s and road wetness .70..90. IV already mapped
     * .60..1 to 0..1. Leave both original evolution parameters intact. */
    if (!(speed > 0 && speed <= 1 && wet > .25f && wet <= 1)) return radius;
    float mps = speed * 12;
    if (mps <= 4) return radius;
    float t = fminf(1, (mps - 4) * .25f) * fminf(1, (wet - .25f) * 2);
    float large = fminf(1, radius * factor);
    return t == 1 ? large : fmaf(large - radius, t*t*(3 - 2*t), radius);
}

/* Read IV's car-local contact before the optional fan rotates the axes.
 * The travel axis reverses when backing up. Avoid guessing during a
 * sideways slide or on a centre wheel. At equal radii the squared scales
 * of the pair stay within the old budget (12.49 vs 12.5). */
static float trail_factor(uint32_t matrix) {
    float side = fabsf(rdss(matrix+0x30)), axle = rdss(matrix+0x34);
    float forward = rdss(matrix+0x14);
    if (!(side > .25f && side < 2 && fabsf(axle) > .5f && fabsf(axle) < 3.5f &&
          fabsf(forward) > .5f && fabsf(forward) <= 1.01f)) return 1;
    return axle * forward < 0 ? trailing_scale : leading_scale;
}

/* On creation IV sets scale at 015E4754..479F after the speed setter.
 * A reversal can swap the leading and trailing pairs between updates. */
static void size_plume(uint32_t fx, uint32_t wheel, int mission, float factor) {
    float radius = rdf32(wheel+8);
    if (!(radius > 0 && radius <= .5f && rdf32(wheel+0x160) > 0)) return;
    float current = rdf32(fx+0x1ec);
    if (current != radius) {
        if (plume == GTA4_WHEEL_TRAIL) {
            if (current != plume_size(radius, prior.speed, prior.wet, leading_scale) &&
                current != plume_size(radius, prior.speed, prior.wet, trailing_scale)) return;
        } else if (current != plume_size(radius, prior.speed, prior.wet, even_scale)) return;
    }
    float target = mission ? radius : plume_size(radius, rdf32(fx+0x1a8), rdf32(fx+0x1a4), factor);
    if (target != current) {
        wrf32(fx+0x1ec, target);
#ifdef GTA4_MAC_CITY
        if (counting()) changed(FX_PLUME);
#endif
    }
}

/* 0145FD10 -> 015E41D0 or 015E4830 -> "speed". Both callers have
 * already established contact and a live emitter. Water shares an
 * event name with puddles, so also check the material used at 0145FF4A. */
void __wrap_L_00F97490(CPU *c) {
    unsigned group = (street_gusts || wake) ? street_wind(c) : FX_UNCHANGED;
#ifdef GTA4_MAC_CITY
    uint32_t caller = rd32(c->esp);
    int jet = caller == 0x015A905Fu || caller == 0x015A9078u;
    if ((group || jet) && counting()) {
        /* Changing an argument isn't enough. 00F97490 skips the write
         * without a parameter table or when the effect lacks "wind".
         * 00F974B7 uses the returned index only after both checks. */
        uint32_t fx = c->ecx, rule = rd32(fx+0x78), value = rd32(c->esp+8);
        uint32_t position = c->esp + VENT_POSITION;
        int bound = rule && rd32(rule+0x100);
        __real_L_00F97490(c);
        int written = bound && (int32_t)c->eax >= 0 && rd32(fx+0x1a4+4*c->eax) == value;
        if (jet) jet_result(fx, caller == 0x015A905Fu, written);
        else if (written) {
            unsigned prior_count = changed(group);
            /* A city-wide count cannot place the camera. Reuse the
             * caller's wind sample for the first vent and first wake. */
            if (!prior_count && wake && (group==FX_VENT || group==FX_WAKE))
                GTA4_TRIAL_LOG("city_vent ms=%u wake=%d x=%.3f y=%.3f z=%.3f",
                               rd32(GVA(0x01B035B4u)), group==FX_WAKE,
                               rdf32(position), rdf32(position+4), rdf32(position+8));
        }
        return;
    }
#else
    (void)group;
#endif
    uint32_t pc = (enabled || wake || plume) ? rd32(c->esp) : 0;
    if (plume && pc == 0x015E45CAu) {
        uint32_t fx = c->ecx;
        float old = rdf32(fx+0x1a4);
        __real_L_00F97490(c);
        prior.fx = c->eax == 0 ? fx : 0;
        prior.wet = old;
        prior.speed = rdf32(fx+0x1a8);
        return;
    }
    if (pc == 0x015E463Au &&
        rd32(c->ebp + 4) == 0x0145FE44u && rd8(c->ebp + 0x20) &&
        rd32(rd32(c->ebp + 0x14) + 0x3c) == 0xE82A4583u) { /* wheel_disp_hard_w */
        float speed = rdf32(c->esp + 8), wet = rdf32(c->ebp + 0x1c);
        int mission = rd8(GVA(0x01B6923Cu));
        if (!mission && wake) pass_vent(c->edi, speed, wet, 12);
        float factor = plume == GTA4_WHEEL_TRAIL ? trail_factor(c->ecx + 0x120) : even_scale;
        if (!mission && enabled) deflect(c->ecx + 0x120, speed, wet, 0);
        if (plume) {
            uint32_t fx = c->ecx, wheel = c->edi;
            int live = !rd8(c->esp+0x1b); /* new instance flag at 015E46F1 */
            __real_L_00F97490(c);
            if (live && fx == prior.fx && c->eax == 1) size_plume(fx, wheel, mission, factor);
            prior.fx = 0;
            return;
        }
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
