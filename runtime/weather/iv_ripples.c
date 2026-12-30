/* Local, short-lived ripples for CE 1.2.0.59. Keep the samples independent
 * of IV's open-water simulation, which re-samples the sea height each tick. */
#include "iv_ripples.h"
#include "ripple_trial.h"
#include "ce_ripple_edge.h"
#include <math.h>
#include <pthread.h>
#include <stddef.h>

#ifdef GTA4_PASS953
_Thread_local RippleTrial gta4_ripple_trial;
/* Diagnostic isolation at submission only. All live contacts are still
 * evaluated and expire normally. Zero preserves the full batch. */
static int subject;
void gta4_ripple_subject(int value) { __atomic_store_n(&subject,value,__ATOMIC_RELEASE); }
#endif

typedef struct {
    uint32_t born, source;
    float x, y, z, slope_x, slope_y;
    RippleBounds bounds;
    uint8_t mode;
#ifdef GTA4_PASS953
    int trial;
#endif
} Ripple;

enum { MAX_RIPPLES = 12 };
static Ripple rings[MAX_RIPPLES];
static unsigned step_next, generation;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static int ripple_mode;

static void clear_rings(void) {
    pthread_mutex_lock(&lock);
    ++generation;
    memset(rings, 0, sizeof rings);
    step_next = 0;
    pthread_mutex_unlock(&lock);
}

void gta4_ripples_start(int mode) {
    ripple_mode = mode;
    clear_rings();
    RIPPLE_LOG("event=ripple_start enabled=%d steps_only=1%s", !!mode,
               mode == GTA4_RIPPLE_CONTRAST ? " contrast=1" : "");
}

int gta4_ripples_active(void) {
    return ripple_mode && !rd8(GVA(0x01B6923Cu)) && !rd32(GVA(0x01B66FD4u));
}

void gta4_ripple_contact(uint32_t now, uint32_t source, unsigned mode,
                         float x, float y, float z, float nx, float ny, float nz,
                         CPU *puddle_cpu) {
    RIPPLE_RESULT("slope");
    if (!puddle_cpu || !source || mode - 2u > 2u ||
        !(fabsf(x) < 32768 && fabsf(y) < 32768 && fabsf(z) < 32768 &&
          nz >= 0.75f && nz <= 1.01f && nx*nx + ny*ny <= 0.45f)) return;
    /* Deduplicate before spending a material query. Only an opaque key
     * survives the callback, never a borrowed pedestrian pointer. */
    pthread_mutex_lock(&lock);
    for (unsigned i = 0; i < MAX_RIPPLES; ++i) {
        const Ripple *p = rings + i;
        if (p->source != source) continue;
        uint32_t age = now - p->born;
        float a = x - p->x, b = y - p->y, h = z - p->z;
        if (age < 110u && (age < 60u || a*a + b*b + h*h < .01f)) {
            pthread_mutex_unlock(&lock);
            RIPPLE_RESULT("duplicate");
            return;
        }
    }
    unsigned batch = generation;
    pthread_mutex_unlock(&lock);

    /* Only the main thread can pass the edge check. Keep live rings
     * available to the renderer until we have a wet replacement. */
    float sx = -nx/nz, sy = -ny/nz;
    RIPPLE_RESULT("edge");
    RippleBounds bounds = gta4_ce_ripple_edge(puddle_cpu, now, x, y, z, sx, sy);
    if (!(bounds.xp + bounds.xm > 0 && bounds.yp + bounds.ym > 0)) return;
    RIPPLE_RESULT("discarded");
    pthread_mutex_lock(&lock);
    /* A scene reset during collision also cancels this contact. */
    if (batch == generation) {
        Ripple *p = rings + step_next++ % MAX_RIPPLES;
        *p = (Ripple){now, source, x, y, z, sx, sy, bounds, .mode=mode};
#ifdef GTA4_PASS953
        p->trial = gta4_ripple_trial.kind;
#endif
        RIPPLE_RESULT("created");
    }
    pthread_mutex_unlock(&lock);
}

/* Enter just after IV establishes the ripple target, depth texture, camera
 * and read-only stencil, before it walks the boat and pedestrian lists. */
void __real_L_0144F670(CPU *);
void L_00DC2C20(CPU *); /* set RAGE render state */
void L_01462B40(CPU *); /* deferred texture */
void L_01463560(CPU *); /* begin technique and pass */
void L_00DD6280(CPU *); /* begin immediate primitive */
void L_00DD62E0(CPU *); /* position, centre, ARGB, texture axis */
void L_00DC7950(CPU *); /* submit */
void L_01461850(CPU *); /* end pass and technique */

static void state(CPU *c, uint32_t id, uint32_t value) {
    push32(c, value);
    push32(c, id);
    push32(c, 0x014334B1u);
    L_00DC2C20(c);
    c->esp += 8;
}

typedef struct {
    Ripple contact;
    float radius;
    uint32_t color;
} Wave;

static unsigned waves(Wave *out) {
    unsigned count = 0;
    pthread_mutex_lock(&lock);
    uint32_t now = rd32(GVA(0x01B035B4u));
    /* Use the same instantaneous input as the stock wet pass. Fade the
     * last shallow puddles instead of popping at its 0.1 cutoff. */
    float wet = rdf32(GVA(0x01C6DE98u));
    float depth = wet > .1f && wet <= 1.f ? fminf(1.f, (wet-.1f)*5.f) : 0;
    for (unsigned i = 0; i < MAX_RIPPLES; ++i) {
        Ripple *p = rings + i;
        if (!p->source) continue;
        uint32_t age = now - p->born, life = 680u;
        if (!depth || age >= life) {
            p->source = 0;
            continue;
        }
        float t = (float)age / life;
        /* A harder footfall sends the same front out faster and raises
         * its initial contrast. Keep the walking curve, lifetime and the
         * 54.5 cm radius limit inside the 55 cm material probes. */
        unsigned impact = p->mode - 2u;
        float fade = (1 - t) * (1 - t) * (1 + 2*t) * fminf(1, (age + 8) / 32.f);
        unsigned alpha = (unsigned)((120 + 24*impact) * fade * depth);
        if (!alpha) continue;
        /* 1 - (1 - a)^2 lifts the faint arc as the heel leaves the
         * water. Apply it after quantization so no extra frame draws. */
        if (ripple_mode == GTA4_RIPPLE_CONTRAST)
            alpha += alpha * (255u - alpha) / 255u;
        float spread = t * (1.6f - .6f*t);
        spread += .5f * impact * spread * (1 - spread);
        float radius = .085f + .46f * spread;
        out[count++] = (Wave){*p, radius, (alpha << 24) | 0xFFFFu};
    }
    pthread_mutex_unlock(&lock);
    return count;
}

/* waterFx reconstructs world XY from scene depth. Its TEXCOORD0 is a
 * radius vector, not UV corners. Clip the footprint to the contact plane
 * instead of projecting a tall ocean volume onto the street and curb. */
static void draw_wave(CPU *c, const Wave *wave) {
    const Ripple *p = &wave->contact;
    /* The clipped quad follows world X/Y. Keep the original radius
     * and centre so clipping never rescales the wave. Duplicate endpoints
     * join unrelated strips with zero-area triangles. */
    float xp = fminf(wave->radius, p->bounds.xp), xm = fminf(wave->radius, p->bounds.xm);
    float yp = fminf(wave->radius, p->bounds.yp), ym = fminf(wave->radius, p->bounds.ym);
    static const int8_t corners[6][2] = {{1,1},{1,1},{1,-1},{-1,1},{-1,-1},{-1,-1}};
    for (unsigned i = 0; i < 6; ++i) {
        float x = corners[i][0] > 0 ? xp : -xm;
        float y = corners[i][1] > 0 ? yp : -ym;
        c->esp -= 36;
        wrf32(c->esp, p->x + x);
        wrf32(c->esp + 4, p->y + y);
        wrf32(c->esp + 8, p->z + p->slope_x*x + p->slope_y*y + 0.018f);
        wrf32(c->esp + 12, p->x);
        wrf32(c->esp + 16, p->y);
        wrf32(c->esp + 20, p->z);
        wr32(c->esp + 24, wave->color);
        wrf32(c->esp + 28, wave->radius);
        wrf32(c->esp + 32, 0);
        push32(c, 0x01433A89u);
        L_00DD62E0(c);
        c->esp += 36;
    }
}

void __wrap_L_0144F670(CPU *c) {
    const uint32_t rs = GVA(0x02185848u);
    int scene = ripple_mode && rd32(c->esp) == 0x014334F6u && c->esi == GVA(0x01D40EF0u)
        && rd32(rs + 24*4) == 0x10;
    __real_L_0144F670(c);
    if (!scene) return;
    if (!gta4_ripples_active()) {
        clear_rings();
        return;
    }
    Wave batch[MAX_RIPPLES];
    unsigned count = waves(batch);
    if (!count) return;
#ifdef GTA4_PASS953
    unsigned feet = 0, player = 0;
    int selected = __atomic_load_n(&subject,__ATOMIC_ACQUIRE);
    if (selected) {
        unsigned kept = 0;
        for (unsigned i = 0; i < count; ++i)
            if (batch[i].contact.trial == selected) batch[kept++] = batch[i];
        count = kept;
        if (!count) return;
    }
    uint32_t ms = rd32(GVA(0x01B035B4u));
    for (unsigned i = 0; i < count; ++i) {
        feet += batch[i].contact.trial >= 2;
        player += batch[i].contact.trial == 3;
    }
#endif
    uint32_t texture = rd32(GVA(0x01D40EB0u)); /* IV ped_ripple_a */
    if (!texture || !rd32(GVA(0x01EDE190u)) || !rd32(GVA(0x01EDE194u)) ||
        !rd32(GVA(0x01EDE1D0u)) || rd32(rs + 19*4) != 1 || rd32(rs + 23*4) != 4 ||
        rd32(rs + 25*4) != 0xF0) {
#ifdef GTA4_PASS953
        if (feet)
            RIPPLE_LOG("event=ripple_skip ms=%u wheels=0 feet=%u total=%u texture=%d rs19=%u rs23=%u rs25=%u",
                       ms, feet, count, !!texture, rd32(rs+19*4), rd32(rs+23*4), rd32(rs+25*4));
#endif
        return;
    }

    /* Only the extra strip uses the non-water stencil group and two-sided
     * rasterization. IV owns Z testing, lighting and the subsequent draws. */
    uint8_t saved[offsetof(CPU, ic)];
    memcpy(saved, c, sizeof saved);
    /* The deferred setup in 01457050 can refine the original reference. */
    uint32_t cull = rd32(rs), reference = rd32(rs + 24*4);
    state(c, 24, 0);
    state(c, 0, 0);
    push32(c, texture);
    push32(c, 0x01433535u);
    L_01462B40(c);
    push32(c, 0);
    push32(c, 23); /* waterFx */
    push32(c, 0x0143353Eu);
    L_01463560(c);
    c->esp += 12;
    push32(c, count * 6);
    push32(c, 4); /* triangle strip */
    push32(c, 0x01433658u);
    L_00DD6280(c);
    c->esp += 8;
    for (unsigned i = 0; i < count; ++i) draw_wave(c, batch + i);
#ifdef GTA4_PASS953
    uint32_t vertices = rd32(GVA(0x024DF718u));
#endif
    push32(c, 0x01433AB6u);
    L_00DC7950(c);
    push32(c, 0x01433ACFu);
    L_01461850(c);
    state(c, 0, cull);
    state(c, 24, reference);
    memcpy(c, saved, sizeof saved);
#ifdef GTA4_PASS953
    if (feet)
        RIPPLE_LOG("event=ripple_submit ms=%u wheels=0 feet=%u total=%u vertices=%u player=%u subject=%d",
                   ms, feet, count, vertices, player, selected);
#endif
}
