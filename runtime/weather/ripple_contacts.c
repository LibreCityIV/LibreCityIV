/* IV CE 1.2.0.59. Only explicit puddle footfalls without a stock
 * emitter can add a ripple. Pass 953 also observes the original particle
 * callbacks for comparison, without changing any particle setup. */
#include "iv_ripples.h"
#include "ce_ripple_edge.h"
#include <string.h>
#include "ripple_trial.h"
#include "../core/cpu.h"

void __real_L_012EE720(CPU *);
void __real_L_012F0310(CPU *);
void __real_L_015DDBC0(CPU *);
#ifdef GTA4_PASS953
#include "iv_street_splash.h"
#include <pthread.h>
#include <stdio.h>
int gta4_pass953_wet(uint32_t vehicle, float x, float y, float z);

/* atStringHash of the event names in pedFx.dat and vehicleFx.dat.
 * The sprite names in gta_core.wpfl can differ from their events. */
#define PED_FOOT_WATER        0x563982D5u
#define WHEEL_FRICTION_WATER  0xB6D8885Au
#define WHEEL_DISP_GRAVEL_W   0x3F751CDBu
#define WHEEL_DISP_LEAVES_W   0x4F03554Fu
#define WHEEL_DISP_HARD_W     0xE82A4583u

/* The replay callback can run outside the pump. Observe an actual
 * emitter update without dispatching natives or holding the FX matrix. */
static pthread_mutex_t splash_lock = PTHREAD_MUTEX_INITIALIZER;
static uint32_t watched;
static struct {
    uint32_t armed, observed;
    float x, y, z, target[3];
    int pending, anticipate, warned;
} splash;

int gta4_street_pass(uint32_t vehicle, uint32_t ms, float x, float y, float z, float glance[3]) {
    if (!isfinite(x) || !isfinite(y) || !isfinite(z)) vehicle = 0;
    pthread_mutex_lock(&splash_lock);
    int same = vehicle && vehicle == __atomic_load_n(&watched, __ATOMIC_RELAXED);
    int event = same && ms - splash.observed <= 120 ? splash.pending : 0;
    if (!same) splash.warned = 0;
    if (event == GTA4_STREET_APPROACH) {
        if (glance) {
            memcpy(glance, splash.target, sizeof(splash.target));
            splash.warned = 1;
        } else event = 0;
    }
    splash.anticipate = glance && !splash.warned;
    splash.pending = 0;
    splash.armed = ms;
    splash.x = x; splash.y = y; splash.z = z;
    __atomic_store_n(&watched, event == GTA4_STREET_SPLASH ? 0 : vehicle, __ATOMIC_RELEASE);
    pthread_mutex_unlock(&splash_lock);
    return event;
}

int gta4_street_splash(uint32_t vehicle, uint32_t ms, float x, float y, float z) {
    return gta4_street_pass(vehicle, ms, x, y, z, NULL);
}

static void near_splash(CPU *c, uint32_t matrix, uint32_t effect, unsigned material) {
    uint32_t car = __atomic_load_n(&watched, __ATOMIC_ACQUIRE);
    if (!car || car != rd32(c->esp+8) || rd8(GVA(0x01B6923Cu))) return;
    if (effect == WHEEL_FRICTION_WATER) {
        if (material != 96 && material != 97) return;
    } else if (effect != WHEEL_DISP_HARD_W) return;

    /* Replay carries normalized speed, load/friction and local wetness.
     * A slowly rolling tyre can produce the same event as a fast pass. */
    float speed = rdf32(c->esp+0x14), wet = rdf32(c->esp+0x1c);
    float mps = speed * (effect == WHEEL_DISP_HARD_W ? 12 : 8);
    if (!(speed <= 1 && mps >= 5 &&
          wet >= .25f && wet <= 1 && rdf32(c->esp+0x18) > 0)) return;
    uint32_t body = rd32(car+0x20), ms = rd32(GVA(0x01B035B4u));
    if (!body) return;
    float x = rdf32(matrix+0x30), y = rdf32(matrix+0x34), z = rdf32(matrix+0x38);
    /* A sliding tyre rotates the emitter toward its travel direction.
     * The car's right axis still separates the two pavements. */
    float ax = rdf32(body), ay = rdf32(body+4);
    float wx = x-rdf32(body+0x30), wy = y-rdf32(body+0x34);
    float side = ax*wx + ay*wy;

    pthread_mutex_lock(&splash_lock);
    float dx = splash.x-x, dy = splash.y-y, dz = splash.z-z;
    if (car == __atomic_load_n(&watched, __ATOMIC_RELAXED) && ms-splash.armed <= 120 &&
        fabsf(dz) <= 1.4f && fabsf(side) > .25f && side*(ax*dx + ay*dy) > 0) {
        if (dx*dx + dy*dy <= 2.2f*2.2f) {
            splash.observed = ms;
            splash.pending = GTA4_STREET_SPLASH;
        } else if (splash.anticipate && !splash.pending) {
            /* The car overtakes from behind. Give IV's head turn 300 ms
             * to blend in. CE points the friction effect backwards. */
            float sign = effect == WHEEL_DISP_HARD_W ? 1 : -1;
            float vx = sign*rdf32(matrix+0x10), vy = sign*rdf32(matrix+0x14);
            float along = dx*vx + dy*vy;
            float left = fmaxf(0, along - .30f*mps);
            float rx = dx-along*vx, ry = dy-along*vy;
            /* Leading wheel only. Reject tracks that cross the walker
             * or miss the near side of the original contact radius. */
            if (wx*vx + wy*vy > .25f && along > 0 && side*(ax*rx + ay*ry) > 0 &&
                left*left + rx*rx + ry*ry <= 2.2f*2.2f) {
                /* One walking stride ahead on the wet track, low on
                 * the passing door rather than up at the driver. */
                splash.target[0] = x + (along+1)*vx;
                splash.target[1] = y + (along+1)*vy;
                splash.target[2] = z + .35f;
                splash.observed = ms;
                splash.pending = GTA4_STREET_APPROACH;
            }
        }
    }
    pthread_mutex_unlock(&splash_lock);
}

#endif

static int project_contact(uint32_t source, unsigned mode, uint32_t point, CPU *puddle_cpu,
                           int preview, float *center_z) {
    float x = rdf32(point), y = rdf32(point + 4), z = rdf32(point + 8);
    if (!source || !isfinite(x) || !isfinite(y) || !isfinite(z)) return 0;

    /* Support normal at 0137F14D, supporting point at 0137F12E and
     * 0137FD27. Project the sole vertically only within a stride and
     * within 35 cm of the surface. Reject stale supports and steep edges. */
    uint32_t normal = source + 0xB00;
    float nx = rdf32(normal), ny = rdf32(normal + 4), nz = rdf32(normal + 8);
    float n2 = nx*nx + ny*ny + nz*nz;
    if (!(n2 > 0 && isfinite(n2))) return 0;
    float scale = 1 / sqrtf(n2);
    nx *= scale;
    ny *= scale;
    nz *= scale;
    float sx = x - rdf32(source + 0xAC0), sy = y - rdf32(source + 0xAC4);
    if (!(nz > 0.5f && sx*sx + sy*sy <= 1)) return 0;
    float floor_z = rdf32(source + 0xAC8) - (sx*nx + sy*ny) / nz;
    if (!(fabsf(z - floor_z) <= 0.35f)) return 0;
    z = floor_z;
    if (center_z) *center_z = z;

    uint32_t now = rd32(GVA(0x01B035B4u));
#ifdef GTA4_PASS953
    /* A control take must arm the recorder on the same foot placement.
     * Test the sole without adding anything to the render queue. */
    if (preview) {
        if (!(fabsf(x)<32768 && fabsf(y)<32768 && fabsf(z)<32768 &&
              nz>=.75f && nz<=1.01f && nx*nx+ny*ny<=.45f)) return 0;
        RippleBounds b = gta4_ce_ripple_edge(puddle_cpu,now,x,y,z,-nx/nz,-ny/nz);
        return b.xp+b.xm>0 && b.yp+b.ym>0;
    }
#else
    (void)preview;
#endif
    gta4_ripple_contact(now, source, mode, x, y, z, nx, ny, nz, puddle_cpu);
    return 1;
}

#ifdef GTA4_PASS953
/* The stock emitter callback is synchronous, including the case of two
 * feet in one tick. Keep a per-thread serial for matching it to the input. */
static _Thread_local struct ripple_step_scope {
    uint32_t ped, serial;
    unsigned material;
} player_step;
static _Thread_local uint32_t step_serial;

static void observed(uint32_t source, int wheel, uint32_t point, CPU *cpu, unsigned mode,
                     uint32_t fx, unsigned material) {
    float x = rdf32(point), y = rdf32(point + 4), z = rdf32(point + 8);
    /* A null CPU marks a stock FX observation, even in an enabled arm.
     * It must never enter the contact queue or consume an edge query. */
    int active = cpu && gta4_ripples_active();
    int player = !wheel && source && source == player_step.ped;
    if (player) material = player_step.material;
    if (!wheel && !player && !(fabsf(x - 911) < 14 && fabsf(y + 554) < 14 && fabsf(z - 14) < 3)) {
        if (active) project_contact(source, mode, point, cpu, 0, NULL);
        return;
    }
    RippleTrial saved = gta4_ripple_trial;
    gta4_ripple_trial = (RippleTrial){wheel ? 1 : player ? 3 : 2, active ? "support" : "off"};
    uint32_t ms = rd32(GVA(0x01B035B4u));
    float center_z = 0;
    if (active) project_contact(source, mode, point, cpu, 0, &center_z);
    int eligible = player && cpu && (active ? !strcmp(gta4_ripple_trial.result,"created") :
                                    project_contact(source,mode,point,cpu,1,&center_z));
    /* Keep z as the original bone position used for pairing takes.
     * The wave is centred on the support plane in both arms. */
    char projection[32] = "";
    if (eligible) snprintf(projection, sizeof projection, " center_z=%.3f", center_z);
    RIPPLE_LOG("event=ripple_contact ms=%u wheel=%d source=%u fx=%08x material=%u "
               "x=%.3f y=%.3f z=%.3f active=%d result=%s player=%d step=%u eligible=%d%s", ms, wheel, source, fx,
               material, x, y, z, active, active ? gta4_ripple_trial.result : "off",
               player, player ? player_step.serial : 0u,
               eligible, projection);
#ifdef GTA4_TRIAL_LOG
    /* A support material alone does not put the foot inside the puddle.
     * Keep edge rejections in the log and leave the recorder armed. */
    if (eligible) {
        extern void gta4_pass953_player_step(uint32_t, unsigned, unsigned, unsigned);
        gta4_pass953_player_step(ms,material,player_step.serial,mode);
    }
#endif
    gta4_ripple_trial = saved;
}
#endif

void __wrap_L_015DDBC0(CPU *c) {
    uint32_t sp = c->esp;
    /* 0130D26D/282 select one foot per step. 013809F7 maps the FX group
     * through 015DCDE0. Only POTHOLE_PUDDLE and PUDDLES use this fallback,
     * never open WATER (98) or a modded rule with its own emitter. */
    const uint32_t water = GVA(0x02068DE0u) + 0xC + 34 * 0x68;
#ifdef GTA4_PASS953
    struct ripple_step_scope saved_step = player_step;
    player_step = (struct ripple_step_scope){0};
    /* 01380A5E..6F pushes the foot selector, matrix, packed material,
     * FX rule and ped. Only count the local player's calls, including
     * ordinary road materials rejected before the ripple checks below. */
    if (rd32(sp) == 0x01380A75u) {
        uint32_t slot = rd32(GVA(0x019C6F14u)), ped = rd32(sp + 4);
        uint32_t info = slot < 32 ? rd32(GVA(0x01B38808u) + slot * 4) : 0;
        uint32_t rule = rd32(sp + 8);
        if (ped && info && rd32(info + 0x598) == ped && rule) {
            /* 015DDBF9 loads the flags into ECX. 015DDC75..015DDCAB
             * selects wet FX by wetness, locomotion, bit 27 and a global. */
            uint32_t flags = rd32(ped + 0x24);
            player_step = (struct ripple_step_scope){ped, ++step_serial, rd8(sp + 0xC)};
            RIPPLE_LOG("event=step_raw ms=%u player=1 foot=%u material=%u water=%d step=%u "
                       "wet=%.4f threshold=%.4f mode=%u bit5=%u bit27=%u block=%u "
                       "dry_fx=%08x wet_fx=%08x",
                       rd32(GVA(0x01B035B4u)), (unsigned)rd8(sp + 0x14), player_step.material,
                       rule == water, player_step.serial, rdf32(GVA(0x01C6DE98u)), rdf32(rule + 0x60),
                       rd32(ped + 0xB80), (flags >> 5) & 1u, (flags >> 27) & 1u,
                       (unsigned)rd8(GVA(0x01F6BE01u)), rd32(rule + 0x5C), rd32(rule + 0x64));
        }
    }
#endif
    if (rd32(sp) == 0x01380A75u && rd32(sp + 8) == water
#ifndef GTA4_PASS953
            && gta4_ripples_active()
#endif
    ) {
        uint32_t ped = rd32(sp + 4), matrix = rd32(sp + 0x10);
        uint8_t material = rd8(sp + 0xC);
        unsigned mode = ped ? rd32(ped + 0xB80) : 0;
        /* 015DDC87's run/sprint gate selects the stock particle. The
         * explicit puddle has no particle. Accept its walking step too,
         * but never an idle shuffle or a dry material left in the map.
         * Use IV's wet surface pass threshold, independently of drying. */
        float wet = rdf32(GVA(0x01C6DE98u));
        if ((material == 96 || material == 97) && ped && matrix && wet > .1f && wet <= 1.f &&
                rd32(GVA(0x01B87060u)) != 1 && rd32(GVA(0x01B988B4u)) == rd32(GVA(0x018AC040u)) &&
                rd32(GVA(0x019C7720u)) != 0x12 && !rd32(water + 0x5C) && !rd32(water + 0x64) &&
                (rd8(ped + 0x24) & 32) && mode - 2u <= 2u &&
                !(rd8(ped + 0x29C) & 4) && !(rd8(ped + 0x26C) & 4))
#ifdef GTA4_PASS953
            observed(ped, 0, matrix + 0x30, c, mode, 0, material);
#else
            project_contact(ped, mode, matrix + 0x30, c, 0, NULL);
#endif
    }
    __real_L_015DDBC0(c);
#ifdef GTA4_PASS953
    player_step = saved_step;
#endif
}

/* The lifted Mac archive always resolves both wrappers. On Android only
 * the diagnostic build redirects these original particle callbacks. */
#if !defined(__ANDROID__) || defined(GTA4_PASS953)
void __wrap_L_012EE720(CPU *c) {
#ifdef GTA4_PASS953
    uint32_t sp = c->esp;
    if (rd32(sp) == 0x015DDD48u && rd32(sp + 4) == PED_FOOT_WATER) {
        /* 015DDC54..6F copies the foot matrix translation into the same
         * local later used for footprints. 32 argument bytes and return PC. */
        observed(rd32(sp + 8), 0, sp + 0x24 + 0x30, NULL, 0, PED_FOOT_WATER, 0);
    }
#endif
    __real_L_012EE720(c);
}

void __wrap_L_012F0310(CPU *c) {
#ifdef GTA4_PASS953
    uint32_t sp = c->esp, pc = rd32(sp);
    if (pc == 0x015E481Bu || pc == 0x015E4EA3u) {
        uint32_t effect = rd32(sp + 4), matrix = rd32(sp + 0xC);
        int wet = pc == 0x015E481Bu
            ? effect == WHEEL_DISP_GRAVEL_W || effect == WHEEL_DISP_LEAVES_W || effect == WHEEL_DISP_HARD_W
            : effect == WHEEL_FRICTION_WATER;
        /* Both callers copy [edi+90h] to the world matrix on the stack
         * (015E44C3, 015E4B03). EDI is the wheel, argument two the car.
         * 0145FF4A passes the packed surface to IV. Puddles and open
         * water share an emitter, so keep the material byte in both arms. */
        if (wet && matrix == sp + 0x78 && c->edi) {
            unsigned material = rd8(c->edi + 0xd8);
            near_splash(c, matrix, effect, material);
            if (gta4_pass953_wet(rd32(sp+8), rdf32(matrix+0x30), rdf32(matrix+0x34), rdf32(matrix+0x38)))
                observed(c->edi, 1, matrix + 0x30, NULL, 0, effect, material);
        }
    }
#endif
    __real_L_012F0310(c);
}
#endif
