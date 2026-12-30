/* Complete Edition 1.2.0.59. Keep the physics, weather clock, scene tasks
 * and source assets in IV's hands. Only visual outputs are adjusted. */
#include "iv_weather.h"
#include "../core/cpu.h"
#include "ce_gust.h"
#include <math.h>
#include <pthread.h>

#include "../host/fold8_trial.h"
#ifdef GTA4_TRIAL_LOG
#define WEATHER_TRIAL 1
#define WEATHER_LOG(...) GTA4_TRIAL_LOG(__VA_ARGS__)
enum { RAIN_COPY, REFLECTION_Y, WET_DIRECTIONAL, WET_DIRECTIONAL_ALT, SAMPLE_COUNT };
static uint32_t next_sample[SAMPLE_COUNT];

/* IV allocates the rain simulation at 00FBAB2B/00FBAB5A. Opening a mod's
 * visualsettings.dat alone does not establish which grid the city uses. */
#if defined(GTA4_MAC_CITY) && defined(GTA4_MAC_VISUAL)
/* The composed live emitter supplies collisionLifeModifier to the
 * particle update at 00FB9A69. A storm can change the second value. */
#define RAIN_GRID_FORMAT " grid_w=%u grid_h=%u life_x=%.7g life_y=%.7g"
#define RAIN_GRID_ARGS(base) , rd32((base) - 0x10), rd32((base) - 0x0c), \
                               rdf32((base) + 0x80), rdf32((base) + 0x84)
#else
#define RAIN_GRID_FORMAT ""
#define RAIN_GRID_ARGS(base)
#endif

/* Bound log traffic independently for each hook. Use the same game clock as
 * the effects, including the stock run, and restart on a save/time reset. */
static int sample_due(unsigned stream, uint32_t now) {
    uint32_t *slot = &next_sample[stream];
    uint32_t next = __atomic_load_n(slot, __ATOMIC_RELAXED);
    if (next - now > 0 && next - now <= 125) return 0;
    return __atomic_compare_exchange_n(slot, &next, now + 125, 0,
                                       __ATOMIC_RELAXED, __ATOMIC_RELAXED);
}
#else
#define WEATHER_TRIAL 0
#endif

void __real_L_0147FBF0(CPU *c);
void __real_L_01456AB0(CPU *c);
void __real_L_015B5D20(CPU *c);

static int gusts_enabled;
#if !defined(__ANDROID__) || defined(GTA4_PASS953)
/* The old forced-weather comparison is a laboratory control only. */
typedef struct {
    uint32_t last_ms;
    float film, retained;
    int valid, wet_pass;
} WetSurface;

static int reflection_mode;
#if WEATHER_TRIAL
/* Only reached from the isolated comparison after car playback. The surface
 * history continues evolving even when diagnostic output A bypasses it. */
static int comparison = -1;
static uint32_t trial_origin;
int gta4_trial_weather(int stage, int dry) {
    if (stage >= 0 && (stage > 7 || reflection_mode != !!dry || gusts_enabled != !dry)) return 0;
    if (stage >= 6) __atomic_store_n(&trial_origin, rd32(GVA(0x01B035B4u)), __ATOMIC_RELAXED);
    __atomic_store_n(&comparison, stage, __ATOMIC_RELEASE);
    return 1;
}
static int trial_stage(void) { return __atomic_load_n(&comparison, __ATOMIC_ACQUIRE); }
#endif
static WetSurface surface;
static pthread_mutex_t surface_lock = PTHREAD_MUTEX_INITIALIZER;

#endif

void gta4_weather_start(int wet_reflections, int rain_gusts) {
    gta4_ce_gust_reset();
    gusts_enabled = rain_gusts;
#if !defined(__ANDROID__) || defined(GTA4_PASS953)
    reflection_mode = wet_reflections;
    surface = (WetSurface){0};
#else
    (void)wet_reflections;
#endif
#if WEATHER_TRIAL
    gta4_trial_weather(-1, 0);
    for (unsigned i = 0; i < SAMPLE_COUNT; ++i) next_sample[i] = 0;
    WEATHER_LOG("weather reflections=%d gusts=%d", reflection_mode, gusts_enabled);
#endif
}

/* GET_GAME_TIMER stops in pause. The mission flag is the one returned by
 * GET_MISSION_FLAG. Leave both effects to IV while that flag is set. */
static uint32_t game_time_ms(void) { return rd32(GVA(0x01B035B4u)); }
static int mission_active(void) { return rd8(GVA(0x01B6923Cu)) != 0; }

#if !defined(__ANDROID__) || defined(GTA4_PASS953)
static float approach(float value, float target, float seconds, float half_life) {
    float next = target + (value - target) * exp2f(-seconds / half_life);
    return fabsf(next - target) < 0.0001f ? target : next;
}

/* Rain wets a thin film quickly. Water retained in surface depressions
 * builds up more slowly and persists after the last visible drops. */
static float reflectivity(WetSurface *s, uint32_t now, float wet) {
    uint32_t elapsed = now - s->last_ms;
    s->last_ms = now;
    if (!s->valid || elapsed > 2000) {
        *s = (WetSurface){now, wet, wet, 1, 0};
    } else if (elapsed) {
        float dt = elapsed * 0.001f;
        s->film = approach(s->film, wet, dt, wet > s->film ? 0.8f : 5.0f);
        s->retained = approach(s->retained, wet, dt, wet > s->retained ? 5.0f : 14.0f);
    }
    /* Rain immediately restores IV's own specular response. When it stops,
     * only the two draining reservoirs contribute, with no instant loss. */
    return fmaxf(wet, 0.5f * (s->film + s->retained));
}

/* The caller stores ST(0) in ReflectionParams.y at 0144D6C0. Run the
 * original first so all other registers, flags and stack writes survive.
 * The slot is shared by the stencil-selected deferred reflection pass. */
void __wrap_L_0147FBF0(CPU *c) {
    int adjust = (reflection_mode || WEATHER_TRIAL) && rd32(c->esp) == 0x0144D6C0u;
    __real_L_0147FBF0(c);
    if (!adjust) return;

    float wet = rdf32(GVA(0x01C6DE98u));
    float strength = rdf32(GVA(0x019CF998u)); /* raincollision.specularoffset */
    double *out = fst(c, 0);
#if WEATHER_TRIAL
    double original = *out;
    uint32_t ms = game_time_ms();
    int mission = mission_active();
    if (!reflection_mode) goto report_reflection;
#endif
    pthread_mutex_lock(&surface_lock);
    /* FADE ends with IV's wet pass. Carrying its history across a dry
     * preset change would bring the old storm back on the next shower. */
    if (mission_active() || (reflection_mode == GTA4_WET_FADE && wet <= .1f)
            || !(wet >= 0 && wet <= 1 && strength > 0 && strength <= 1)
            || *out != (double)(wet * strength)) {
        surface.valid = 0;
    } else {
        float level = reflectivity(&surface, game_time_ms(), wet);
        if (reflection_mode == GTA4_WET_FADE) {
            /* A bright residual would pop when IV switches the pass off.
             * Fade only the extra light over the last .4 -> .1 of rain. */
            if (wet < .4f) {
                float t = (wet - .1f) / .3f;
                level = wet + (level - wet) * (t*t*(3 - 2*t));
            }
        } else {
            /* Only extend a real wet period. Never initiate a wet pass from
             * a dry save, a sub-threshold drizzle or a discarded timeline. */
            surface.wet_pass = wet > 0.1f || (surface.wet_pass && level - wet > 0.01f);
        }
        if (level != wet) *out = (double)(strength * level);
    }
    pthread_mutex_unlock(&surface_lock);
#if WEATHER_TRIAL
report_reflection:
    if (trial_stage() >= 0 && !(trial_stage() & 1)) *out = original;
    if (sample_due(REFLECTION_Y, ms))
        WEATHER_LOG("reflection ms=%u mission=%d wet=%.7g strength=%.7g original=%.7g result=%.7g",
                    ms, mission, wet, strength, original, *out);
#endif
}

/* IV normally drops the masked reflection pass at wetness <= 0.1.
 * Select IV's wet variant only for the two directional lighting calls.
 * Leave the global wet flag, shader bindings and other passes alone. */
void __wrap_L_01456AB0(CPU *c) {
    uint32_t pc = (reflection_mode == GTA4_WET_EXTEND || WEATHER_TRIAL) ? rd32(c->esp) : 0;
    __real_L_01456AB0(c);
    if (pc != 0x01463580u && pc != 0x0146359Bu) return;
#if WEATHER_TRIAL
    uint32_t ms = game_time_ms();
    int mission = mission_active(), original = R8L(c->eax);
    if (reflection_mode != GTA4_WET_EXTEND || original || mission ||
        (trial_stage() >= 0 && !(trial_stage() & 1))) goto report_wet_pass;
#else
    if (R8L(c->eax) || mission_active()) return;
#endif

    pthread_mutex_lock(&surface_lock);
    int drying = surface.valid && surface.wet_pass && game_time_ms() - surface.last_ms <= 250;
    pthread_mutex_unlock(&surface_lock);
    /* Check for the deferred effect, stencil mask and paraboloid map.
     * The selected technique owns the sampler slots, which differ by pass. */
    if (drying && rdf32(GVA(0x01C6DE98u)) <= 0.1f &&
            rd32(GVA(0x01EDE190u)) && rd32(GVA(0x01EDE180u)) && rd32(GVA(0x020B0FD0u)))
        SET8L(c->eax, 1);
#if WEATHER_TRIAL
report_wet_pass:
    if (sample_due(pc == 0x01463580u ? WET_DIRECTIONAL : WET_DIRECTIONAL_ALT, ms))
        WEATHER_LOG("wetpass ms=%u mission=%d wet=%.7g original=%d result=%d resources=%d pc=%08X",
                    ms, mission, rdf32(GVA(0x01C6DE98u)), original, R8L(c->eax),
                    rd32(GVA(0x01EDE190u)) && rd32(GVA(0x01EDE180u)) && rd32(GVA(0x020B0FD0u)), pc);
#endif
}

#endif

/* IV composes rain and storm parameters on the guest stack, then adds
 * motion and copies that temporary into the working emitter. Only accept
 * this specific stack copy. Other users of the copy routine stay stock. */
void __wrap_L_015B5D20(CPU *c) {
    const uint32_t working = GVA(0x02058E90u);
    int adjust = (gusts_enabled || WEATHER_TRIAL) && c->ecx == working && rd32(c->esp) == 0x015B6EA6u
        && rd32(c->esp + 4) == c->esp + 0x48u;
    __real_L_015B5D20(c);
    if (!adjust) return;
    int mission = mission_active();
    uint32_t ms = game_time_ms();
#if WEATHER_TRIAL
    float x = rdf32(working + 0x40), y = rdf32(working + 0x44), z = rdf32(working + 0x48);
    int stage = trial_stage();
    if (stage >= 0 && gusts_enabled && !mission && z == -25.f) {
        /* Only the benchmark freezes the input. The shader receives the
         * same starting velocity on both sides of the comparison. */
        x = 4.025018f; y = 8.502787f;
        uint32_t phase_ms = stage >= 6 ? ms - __atomic_load_n(&trial_origin, __ATOMIC_RELAXED) : 2560u;
        wrf32(working + 0x40, x);
        wrf32(working + 0x44, y);
        int tech = gta4_ce_gust(working, phase_ms, (stage & 1) ? CE_GUST_ON : CE_GUST_OFF);
        if (sample_due(RAIN_COPY, ms)) {
            if ((stage & 1) && !tech && gta4_gust_gain(phase_ms) > 0) {
                WEATHER_LOG("gust_fallback ms=%u startup=%u noise=%d update=%d effect=%d directory=%d "
                            "table=%d height=%d gust=%d pixels=%d", ms,
                            rd32(working+0xf8), !!rd32(working-8), !!ce_gust.update, !!ce_gust.effect,
                            !!ce_gust.directory, !!ce_gust.techniques, !!ce_gust.stock_pass, !!ce_gust.gust_pass,
                            !!ce_gust.pixels);
            }
            WEATHER_LOG("fixed_rain ms=%u stage=%d phase_ms=%u x=4.025018 y=8.502787 z=-25 out_x=%.7g out_y=%.7g "
                        "profile=2 tech=%d spacing=%.7g spacing_y=%.7g power=%.7g power_y=%.7g power_z=%.7g",
                        ms, stage, phase_ms, x, y, tech, rdf32(working+0xa0), rdf32(working+0xa4),
                        rdf32(working+0xb0), rdf32(working+0xb4), rdf32(working+0xb8));
        }
        return;
    }
#endif
    int tech = gta4_ce_gust(working, ms, gusts_enabled && !mission ? CE_GUST_ON : CE_GUST_OFF);
#if WEATHER_TRIAL
    if (sample_due(RAIN_COPY, ms))
        WEATHER_LOG("rain ms=%u mission=%d x=%.7g y=%.7g z=%.7g out_x=%.7g out_y=%.7g out_z=%.7g tech=%d"
                    RAIN_GRID_FORMAT,
                    ms, mission, x, y, z, rdf32(working + 0x40), rdf32(working + 0x44),
                    rdf32(working + 0x48), tech RAIN_GRID_ARGS(working));
#else
    (void)tech;
#endif
}
