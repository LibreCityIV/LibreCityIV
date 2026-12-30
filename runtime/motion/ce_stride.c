/* CE 1.2.0.59. Keep IV's stop, foot choice and root displacement. Carry
 * just the upper body's momentum into the published skinning palette. */
#include "ce_stride.h"
#include "../core/mem.h"
#if defined(GTA4_MAC_CITY) && defined(GTA4_MAC_DUEL_PROBE)
#include "../host/fold8_trial.h"
#endif

void __real_L_00DE93E0(CPU *c);

typedef struct { float x, y, z; } Vec;
static Vec point(uint32_t p) {
    return (Vec){rdf32(p), rdf32(p+4), rdf32(p+8)};
}

static Vec sub(Vec a, Vec b) {
    return (Vec){a.x-b.x, a.y-b.y, a.z-b.z};
}

/* Keep a single readable span for one traversal only. A CE query scans
 * up to 64 MiB in each direction while holding the guest map lock. */
typedef struct { uint32_t base, size; } Span;
static int contains(Span span, uint32_t p, uint32_t n) {
    return p >= span.base && p-span.base < span.size && n <= span.size-(p-span.base);
}

static Span region(uint32_t p, int access) {
    int prot;
    Span span;
    if (p && gta4_mem_query(p, &span.base, &span.size, &prot) == 1
            && (prot & access) == access) return span;
    return (Span){0};
}

static int range_ok(uint32_t p, uint32_t n, int access) {
    return contains(region(p, access), p, n);
}

static int readable(Span *span, uint32_t p, uint32_t n) {
    if (p && contains(*span, p, n)) return 1;
    *span = region(p, GTA4_PROT_READ);
    return contains(*span, p, n);
}

/* Only the game thread owns history. A render job sees the skeleton
 * address and all tilt components together. */
static uint64_t published;
static unsigned applied;

/* The low two bits of the aligned skeleton address select pose limits. */
enum { NORMAL, NECK, TURN, ARMS };
static uint64_t pack(uint32_t skel, int mode, float x, float y) {
    if ((skel & 3) || !(fabsf(x) <= .3f && fabsf(y) <= .3f)
            || x*x+y*y < .002f*.002f) return 0;
    return ((uint64_t)(skel | (uint32_t)mode) << 32)
         | ((uint32_t)(uint16_t)(int16_t)(x*1e5f) << 16)
         | (uint16_t)(int16_t)(y*1e5f);
}

/* Fit both tilts in the same atomic word. 8 bits per torso component,
 * 7 per arm component, 2 for the pose limit. With arms enabled the
 * unused driver mode selects the free hand. The low bit of its torso
 * Y distinguishes a prepared forearm, leaving seven for a turn. */
enum { OFFHAND = NECK, READY = 1u << 16 };
static uint64_t pack_arms(uint32_t skel, int mode, float x, float y, float ax, float ay) {
    float swing = hypotf(ax,ay);
    if ((skel & 3) || !(hypotf(x,y) < .18f && swing < .28f && swing >= .005f))
        return pack(skel, mode == ARMS ? TURN : mode, x, y);
    return ((uint64_t)(skel | ARMS) << 32)
         | ((uint32_t)(uint8_t)(int8_t)roundf(x*700) << 24)
         | ((uint32_t)(uint8_t)(int8_t)roundf(y*700) << 16)
         | ((uint32_t)(64+roundf(ax*220)) << 9)
         | ((uint32_t)(64+roundf(ay*220)) << 2) | mode;
}

static uint64_t ready_arm(uint32_t skel, float fx, float fy, float amount, float x, float y) {
    if (!(amount > .01f)) return pack(skel, TURN, x, y);
    uint64_t value = pack_arms(skel, OFFHAND, x, roundf(y*350.f)/350.f, fx*amount, fy*amount);
    return (value >> 32) == (skel | ARMS) ? value | READY : value;
}

unsigned gta4_stride_applied(void) {
    return __atomic_load_n(&applied, __ATOMIC_RELAXED);
}

typedef struct { float angle, rate; } Spring;

/* Exact solution for a critically damped angle during one interval of
 * constant acceleration. Return to upright when the force is gone. */
static float settle(Spring *s, float target, float dt, float decay) {
    float offset = s->angle-target, slope = s->rate + 16.f*offset;
    s->angle = target + (offset + dt*slope)*decay;
    s->rate = (s->rate - 16.f*dt*slope)*decay;
    return s->angle;
}

typedef struct {
    uint32_t ped, skel, ms, run_ms, slow_ms, stop_ms;
    Vec pos;
    float dx, dy, speed, braking, lean_x, lean_y;
    int flags, free_arms, brace, standing;
    uint32_t approach_ms, still_ms, launch_ms, target;
    float drive;
    uint32_t level_ms, step_ms;
    float step_x, step_y;
    float fx, fy, rest, ready;
    Spring bank, climb;
} Stride;

/* During a sustained uphill run the root rises and both CE foot sweeps
 * report the same grade. A single high step or a cross slope is different. */
static float uphill(const Stride *s, Vec delta, float length, float speed, float x, float y) {
    if (!(speed >= 2.6f && delta.z > .02f*length && delta.z < .22f*length &&
            x*delta.x+y*delta.y > .9f*length)) return 0;
    uint32_t ik = s->ped+0xbb0, gait = rd32(s->ped+0xb80);
    if ((gait != 3 && gait != 4) || rd32(ik+0x40) != s->ped ||
            (rd32(ik+0x30)&12) || !(rdf32(ik+0x120) > .5f)) return 0;
    Vec left = point(ik+0x100), right = point(ik+0x110);
    if (!(left.z > .97f && right.z > .97f)) return 0;
    float l = -left.x*x-left.y*y, r = -right.x*x-right.y*y;
    if (!(fabsf(l-r) < .035f && l > .04f && r > .04f && l < .22f && r < .22f)) return 0;
    return fminf(.12f, (l+r-.08f)*.9f);
}

/* 0137B5B8 -> 016277C0 -> 0162B4E0 updates the two foot offsets
 * and pelvis together. Only respond to a new one-sided descent. */
static void down_step(Stride *s, Vec delta, float length, float speed) {
    uint32_t ik = s->ped+0xbb0;
    if (rd32(ik+0x40) != s->ped || !(rdf32(ik+0x120) > .5f)) {
        s->level_ms = s->step_ms = 0;
        return;
    }
    /* A sweep crossing the lip can briefly report an oblique normal.
     * Wait for flat support on both sides before deciding. */
    if (!(rdf32(ik+0x108) > .93f && rdf32(ik+0x118) > .93f)) {
        s->step_ms = 0;
        return;
    }
    float pelvis = rdf32(ik+0x12c), floor = rdf32(ik+0x134);
    float l = rdf32(ik+0x138), r = rdf32(ik+0x13c);
    if (fabsf(l) < .035f && fabsf(r) < .035f && fabsf(pelvis) < .035f) {
        s->level_ms = s->ms;
        s->step_ms = 0;
    }
    /* The foot starts down before the pelvis. Keep just that stride
     * when the player stops translating on the first lower contact. */
    if (floor < -.015f && speed > .4f && speed < 2.6f) {
        s->step_ms = s->ms;
        s->step_x = delta.x/length;
        s->step_y = delta.y/length;
    }
    if (!s->level_ms || s->ms-s->level_ms > 200 ||
            !(pelvis < -.035f && floor < -.075f && floor > -.23f)) return;
    if (!(l < -.065f || r < -.065f)) return;
    s->level_ms = 0;
    if ((s->lean_x || s->lean_y) && s->ms-s->stop_ms < 600) return;
    if (!s->step_ms || s->ms-s->step_ms > 80 || !(speed < 2.6f && fabsf(l < r ? r : l) < .04f)) return;
    /* Project the separation of the two probes onto the lateral axis.
     * The front foot alone cannot establish the side of the transfer. */
    Vec feet = sub(point(ik+0x160), point(ik+0x150));
    float dx = s->step_x, dy = s->step_y;
    float side = dy*feet.x - dx*feet.y;
    if (!(fabsf(side) > .045f && fabsf(side) < .55f)) return;
    /* At onset the filtered height varies with the simulation tick even
     * on one identical curb. Use it for qualification, not amplitude. */
    float roll = copysignf(.077f, l < r ? -side : side);
    s->lean_x = dx*.035f + dy*roll;
    s->lean_y = dy*.035f - dx*roll;
    s->brace = 0;
    s->free_arms = 0;
    s->stop_ms = s->ms;
}

/* CE advances the player's breath clock in 0137E220, before requesting
 * PLAYER_BREATH and the cold-air effect. Let the same voice slots as
 * 0130F260 take priority. Neither the clock nor any audio is changed. */
static float exhale(Stride *s, int resting, uint32_t dt) {
    uint32_t ped = s->ped, voice = ped+0x570;
    float clock = rdf32(ped+0xb20), period = rdf32(ped+0xb24);
    if (!(period > .9f && period < 1.9f && clock >= 0 && clock <= period)) {
        s->rest = 0;
        return 0;
    }
    int quiet = !rd32(voice+0xb0) && !rd32(voice+0xb4) && !rd32(voice+0x60)
             && !rd32(voice+0x64) && !rd32(voice+0x94) && !rd32(voice+0x98);
    s->rest = resting && quiet ? fminf(1, s->rest+dt*.003f)
                               : fmaxf(0, s->rest-dt*.009f);
    float t = clock/period;
    float pulse = 4.f*t*(1.f-t);
    return .085f*(1.9f-period)*s->rest*pulse*pulse;
}

/* Smooth the incoming speed with a 120 ms time constant. A brief transition
 * between running and walking still carries momentum, a long jog does not. */
static void brake(Stride *s, Vec delta, float length, float speed, uint32_t dt) {
    if (speed >= 2.f) {
        s->braking = 0;
        if (speed >= 2.6f) {
            s->slow_ms = 0;
            if (!s->run_ms) s->speed = speed;
            if (s->run_ms < 150) s->run_ms += dt;
            s->approach_ms = s->run_ms >= 150 ? s->ms+dt : 0;
        } else {
            s->slow_ms += dt;
            if (s->run_ms < 150 || s->slow_ms > 200) {
                s->run_ms = s->approach_ms = 0;
                return;
            }
            /* LT can arrive partway through this slowdown. Keep the
             * last running timestamp without refreshing it at a jog. */
            if (delta.x*s->dx + delta.y*s->dy < .7f*length) s->approach_ms = 0;
        }
        s->dx = delta.x/length;
        s->dy = delta.y/length;
        s->speed = fmaxf(speed, s->speed+(speed-s->speed)*(dt/120.f));
        return;
    }
    s->approach_ms = 0;
    /* A rapid stop may cross 2 m/s several ticks before coming to rest.
     * Count the rest of the loss up to the peak, on the same axis. */
    if (s->run_ms >= 150) {
        s->stop_ms = s->ms;
    } else if (!s->braking || speed > s->braking || s->ms-s->stop_ms >= 120) {
        s->run_ms = 0;
        s->braking = 0;
        return;
    } else if (s->ms+dt-s->stop_ms > 120) {
        float fraction = (120-(s->ms-s->stop_ms))/(float)dt;
        speed = s->braking + fraction*(speed-s->braking);
    }
    s->run_ms = 0;
    s->braking = speed;
    s->brace = 0;
    s->free_arms = s->flags & GTA4_STRIDE_ARMS;
    float peak = fminf(.17f, .046f*(s->speed-speed));
    s->lean_x = peak*s->dx;
    s->lean_y = peak*s->dy;
}

/* Preserve the direction at the start of braking. A new stick direction
 * must not rotate the remaining motion into the next stride. */
static uint64_t advance(Stride *s, Vec delta, uint32_t dt, float length, uint32_t mat, int rival) {
    const float speed = 1000.f*length/dt;
    /* CE IS_PLAYER_TARGETTING_ANYTHING (015425D0). A lock can precede
     * the melee task by many ticks. Let the existing lean settle, without
     * opening the elbows again as the player comes to a fighting stance. */
    const uint32_t locked = rd32(s->ped+0x398);
    s->target = rival ? locked : 0;
    s->standing = s->target && speed < .5f;
    if (locked) {
        /* Carry the preceding free run only through the first stop.
         * Discard it on a new heading, strafe or target switch. */
        if (!rival || s->ms+dt-s->approach_ms > 450 ||
                (speed >= 2.f && delta.x*s->dx + delta.y*s->dy < .7f*length))
            s->approach_ms = 0;
        if (s->approach_ms && speed < 2.f) {
            float peak = fminf(.13f, .036f*(s->speed-speed));
            s->lean_x = peak*s->dx;
            s->lean_y = peak*s->dy;
            s->stop_ms = s->ms;
            s->free_arms = 0;
            s->brace = 1;
            s->approach_ms = 0;
        }
        s->run_ms = s->slow_ms = s->step_ms = s->level_ms = 0;
        s->braking = 0;
    } else {
        if (s->flags & GTA4_STRIDE_STOP) brake(s, delta, length, speed, dt);
        if (s->flags & GTA4_STRIDE_CURB) down_step(s, delta, length, speed);
    }
    float roll = 0, breath = 0, climb = 0;
    if (s->flags & (GTA4_STRIDE_TURN|GTA4_STRIDE_BREATH)) {
        /* Use change of heading, not changes of foot position. A gait
         * oscillation or an external push on a straight path is not a turn. */
        Vec f = point(mat+16);
        float norm = hypotf(f.x, f.y);
        if (norm > .96f && norm < 1.01f) {
            float x = f.x/norm, y = f.y/norm;
            if (s->flags & GTA4_STRIDE_TURN) {
                float seconds = dt*.001f, decay = expf(-16.f*seconds);
                float lateral = speed*(s->fy*x-s->fx*y)/seconds;
                if (locked || speed < 1.f || s->fx*x+s->fy*y < .85f) lateral = 0;
                float magnitude = fminf(.16f, .022f*fmaxf(0, fabsf(lateral)-.8f));
                float target = copysignf(magnitude, lateral);
                roll = settle(&s->bank, target, seconds, decay);
                /* Share the bank's limit throughout braking. Switching
                 * pose limits as the climb settles causes a second nod. */
                if (s->flags & GTA4_STRIDE_CURB) {
                    float slope = locked ? 0 : uphill(s, delta, length, speed, x, y);
                    if (slope || s->climb.angle) {
                        climb = settle(&s->climb, slope, seconds, decay);
                        if (!slope && climb < .001f) s->climb = (Spring){0};
                    }
                }
            }
            if (s->flags & GTA4_STRIDE_BREATH) breath = exhale(s, !locked && speed < .45f, dt);
            s->fx = x;
            s->fy = y;
        } else {
            s->fx = s->fy = s->rest = 0;
            s->bank = s->climb = (Spring){0};
        }
    }
    /* Critically damped response to braking. Peak at 120 ms.
     * Re-acceleration fades the residual without steering IV. */
    const uint32_t age = s->ms + dt - s->stop_ms;
    float x = 0, y = 0, ax = 0, ay = 0;
    if (age < (s->brace ? 280u : 720u) && (s->lean_x || s->lean_y)) {
        int release = s->brace ? !(locked && rival) : locked;
        if (release || speed >= 2.f) {
            const float fade = expf(-.018f*dt);
            s->lean_x *= fade;
            s->lean_y *= fade;
        }
        float t = age/120.f;
        float scale;
        if (s->brace) {
            float phase = age/280.f;
            float weight = 4.f*phase*(1.f-phase);
            scale = weight*weight;
        } else scale = t*expf(1.f-t);
        x = s->lean_x*scale;
        y = s->lean_y*scale;
        if (s->free_arms) {
            /* Undo the chest rotation at the shoulder. The extra delayed
             * swing peaks at 240 ms and dies with the same envelope. */
            float follow = -(1.f+.35f*t)*fminf(1, (720-age)/200.f);
            ax = x*follow;
            ay = y*follow;
        }
    } else {
        /* A settled stop must release the arms even if LT stays down. */
        s->lean_x = s->lean_y = 0;
        s->brace = 0;
    }
    /* Share the range with the existing stop or step response. */
    if (roll || breath || climb) {
        float remaining = fmaxf(0, 1.f-hypotf(x,y)/.17f);
        float forward = fmaxf(breath, climb*(1.f-fabsf(roll)/.16f));
        x += remaining*(s->fy*roll+s->fx*forward);
        y += remaining*(s->fy*forward-s->fx*roll);
    }
    int mode = (s->flags & GTA4_STRIDE_TURN) ? TURN : NORMAL;
    /* With LT held IV can leave both hands by the thighs for seconds.
     * Ease the free forearm forward only after a deliberate stationary
     * lock. A short lock or braking into combat keeps the previous entry. */
    if (s->standing && !s->brace && !s->lean_x && !s->lean_y && (s->fx || s->fy)) {
        s->ready = fminf(1, s->ready+dt/640.f);
    } else if (s->ready) {
        s->ready -= dt/320.f;
        if (s->ready <= .5f) s->ready = 0;
    }
    if (s->ready > .5f && (s->fx || s->fy) && !ax && !ay) {
        float u = 2*s->ready-1;
        return ready_arm(s->skel, s->fx, s->fy, .24f*u*u*(3-2*u), x, y);
    }
    if (s->flags & GTA4_STRIDE_ARMS) {
        /* At a running start IV leans before the arms pick up the stride.
         * Use actual movement, never start a cycle on the controller edge. */
        if (locked) {
            /* Never launch in a stance. Only finish the already visible
             * swing on the way into an unarmed lock on this opponent. */
            s->still_ms = s->launch_ms = 0;
            if (!rival) s->drive = 0;
        } else if (speed < .25f) {
            if (s->still_ms < 120) s->still_ms += dt;
        } else {
            if (s->still_ms >= 120) {
                s->launch_ms = s->ms;
                s->drive = 0;
            }
            s->still_ms = 0;
        }
        uint32_t elapsed = s->ms+dt-s->launch_ms;
        int starting = s->launch_ms && elapsed < 440;
        if (ax || ay) s->drive = 0;
        else if (starting || s->drive > 0) {
            /* On a cancelled first step, release through the existing
             * rate limit even if IV still reports a running gait. */
            uint32_t gait = !starting || s->still_ms ? 0 : rd32(s->ped+0xb80);
            Vec f = point(mat+16);
            float t = starting ? elapsed/440.f : 0, pulse = 4.f*t*(1.f-t);
            int running = (gait == 3 || gait == 4) && f.x*delta.x+f.y*delta.y > .85f*length;
            float target = running ? .24f*pulse*pulse : 0;
            /* The gait can change later than the first moving sample. */
            float limit = .00165f*dt;
            s->drive += fmaxf(-limit, fminf(limit, target-s->drive));
            if (s->drive > .005f) {
                /* A new stick direction need not match the feet yet. */
                float norm = hypotf(f.x, f.y);
                if (norm > .96f && norm < 1.01f)
                    return pack_arms(s->skel, ARMS, x, y, s->drive*f.x/norm, s->drive*f.y/norm);
            }
        }
    }
    uint64_t value = ax || ay ? pack_arms(s->skel, mode, x, y, ax, ay)
                              : pack(s->skel, mode, x, y);
    /* A free stop may have begun without arm swing. Release either
     * once invisible, using the same 280 ms floor as a stop under LT. */
    if (!value && s->standing && age >= 280) s->lean_x = s->lean_y = 0;
    return value;
}

typedef struct {
    uint32_t ped, car, skel, ms;
    float dx, dy, speed;
    int driver, flags;
    Spring pitch, roll, grade, bank;
} Seat;
static Stride walking;
static Seat seated;
static struct {
    uint32_t ped, ms, result, start, skel, duration;
    int flags, arm_mode;
    float x, y, torso_x, torso_y;
} guard;

/* CPed render submission at 01372E30 uses 00E4C9C0. Only a ped without a
 * fragment uses +100. For the standard ped fragment (01657580) follow
 * 00F8B8B0 to the cache, even when it has no skeleton this frame. */
static uint32_t render_skeleton(uint32_t ped) {
    uint32_t frag = rd32(ped+0x7b4);
    if (!frag) return rd32(ped+0x100);
    if (!range_ok(frag, 0x70, GTA4_PROT_READ) || rd32(frag) != GVA(0x0186994cu)) return 0;
    uint32_t link = rd32(frag+0x5c), cache = rd32(frag+0x64);
    if (link) {
        if (!range_ok(link, 12, GTA4_PROT_READ) || (rd32(link+8)&0x30000000) != 0x30000000
                || !rd32(link)) return 0;
    } else if (!rd32(frag+0x6c)) return 0;
    return range_ok(cache, 0x164, GTA4_PROT_READ) ? rd32(cache+0x160) : 0;
}

static void sample(uint32_t ped, uint32_t ms, int flags, int rival) {
    Stride s = walking;
    Span span = {0};
    guard.ped = 0;
    seated = (Seat){0};
    uint64_t value = 0;
    uint32_t skel = 0, mat = 0;
    if (flags && !(flags & ~(GTA4_STRIDE_STOP|GTA4_STRIDE_CURB|GTA4_STRIDE_TURN|
                             GTA4_STRIDE_BREATH|GTA4_STRIDE_ARMS))
            && readable(&span, ped, 0xeb0)
            && rd8(ped+0x219) && rdf32(ped+0x1f0) > 0) {
        /* A phone is not a weapon. Match CTaskComplexUseMobilePhone
         * (01573772) and CPlayerPed's model getter (013BB3A0) before
         * tilting the skin away from the prop attached by IV. */
        uint32_t held = rd32(ped+0x2c4);
        if (!held || (readable(&span, held, 0x30) &&
                      (int16_t)rd16(held+0x2e) != (int32_t)rd32(ped+0xeac))) {
            mat = rd32(ped+0x20);
            skel = render_skeleton(ped);
        }
    }
    /* A jump can stop against a wall while still ON_FOOT. Give IV the
     * flight (016D1680) and landing (016D1740), including slow frames
     * near the apex that pass the ordinary vertical displacement check. */
    if (!skel || (rd16(ped+0x26c)&0x6004) || !range_ok(mat, 64, GTA4_PROT_READ)) {
        s = (Stride){0};
    } else {
        const Vec pos = point(mat+48);
        const uint32_t dt = ms-s.ms;
        /* In free play the opponent becomes known only on lock. Keep
         * the run or its decaying stop when the caller switches from
         * sample to approach. A generic LT target may be a prop. */
        if (rival && s.flags != flags && (s.flags & GTA4_STRIDE_STOP) && rd32(ped+0x398))
            s.flags = flags;
        if (s.ped == ped && s.skel == skel && s.flags == flags && !dt) return;
        Vec delta = sub(pos, s.pos);
        float length = hypotf(delta.x, delta.y);
        if (s.ped != ped || s.skel != skel || s.flags != flags || dt > 100 || !(length <= .012f*dt)
                || !(fabsf(delta.z) < .08f))
            s = (Stride){.ped=ped, .skel=skel, .flags=flags};
        else
            value = advance(&s, delta, dt, length, mat, rival);
        s.ms = ms;
        s.pos = pos;
    }
    walking = s;
    __atomic_store_n(&published, value, __ATOMIC_RELEASE);
}

void gta4_stride_sample(uint32_t ped, uint32_t ms, int flags) {
    sample(ped, ms, flags, 0);
}

void gta4_stride_approach(uint32_t ped, uint32_t ms, int lock) {
    sample(ped, ms, GTA4_STRIDE_STOP | GTA4_STRIDE_TURN | GTA4_STRIDE_ARMS, lock);
}

/* Follow the active players like 014E5E40 without touching its iterator.
 * The 52 CE vehicle registrations share the same clip numbers. */
static float seat_room(uint32_t ped) {
    Span span = {0};
    uint32_t mixer = rd32(ped+0x78);
    if (!readable(&span, mixer, 0x1a2c)) return 0;
    uint32_t node = rd32(mixer+0x1a28);
    float room = 1;
    for (unsigned i = 0; node && room > 0; ++i) {
        if (i >= 16 || !readable(&span, node, 0x90)) return 0;
        if (rd16(node+0x48) == 1 && rd32(node+0x44)) {
            uint32_t group = rd32(node+0x14), clip = rd32(node+0x10);
            if (group >= 81 && group <= 132 &&
                    ((clip >= 0x189 && clip <= 0x18f) || /* lean, hard braking, jump */
                     (clip >= 0x179 && clip <= 0x17b) || /* shunt */
                     (clip >= 0x12d && clip <= 0x133 && (clip&1)))) {
                float weight = rdf32(node+0x5c);
                if (!(weight >= 0 && weight <= 1)) return 0;
                room -= weight;
            }
        }
        node = rd32(node+0x8c);
    }
    return fmaxf(0, room);
}

static uint64_t ride(uint32_t ped, uint32_t car, uint32_t skel, uint32_t ms,
                     float speed, int flags) {
    const uint32_t mat = rd32(car+0x20);
    if (!range_ok(mat, 64, GTA4_PROT_READ) || !(rdf32(mat+0x28) > .94f)) {
        seated = (Seat){0};
        return 0;
    }
    Vec f = point(mat+16);
    float norm = hypotf(f.x, f.y);
    float right_z = rdf32(mat+8);
    if (!(norm > .94f && norm < 1.01f && fabsf(right_z) < .35f && fabsf(f.z) < .35f)) {
        seated = (Seat){0};
        return 0;
    }
    const float dx = f.x/norm, dy = f.y/norm;
    const int driver = rd32(car+0xf50) == ped;
    const uint32_t elapsed = ms-seated.ms;
    if (seated.ped != ped || seated.skel != skel || seated.car != car
            || seated.driver != driver || seated.flags != flags || elapsed > 100) {
        seated = (Seat){.ped=ped, .car=car, .skel=skel, .ms=ms, .speed=speed,
                        .dx=dx, .dy=dy, .driver=driver, .flags=flags,
                        .grade.angle=f.z, .bank.angle=right_z};
        return 0;
    }
    if (!elapsed) return __atomic_load_n(&published, __ATOMIC_RELAXED);

    const float dt = elapsed*.001f;
    const float brake = (seated.speed-speed)/dt;
    const float outer = (seated.dx*dy-seated.dy*dx)*(.5f*(seated.speed+speed))/dt;
    if (hypotf(brake, outer) > 20.f || dx*seated.dx + dy*seated.dy < .98f) {
        seated = (Seat){0};
        return 0;
    }
    float decay = expf(-16.f*dt);
    float pitch = 0, roll = 0;
    if (flags & GTA4_SEAT_ACCEL) {
        float gain = driver ? .032f : .018f;
        pitch = settle(&seated.pitch, gain*fminf(7.f, fmaxf(0, brake-.5f)), dt, decay);
        roll = settle(&seated.roll, gain*fminf(5.f, fmaxf(-5.f, outer)), dt, decay);
    }
    if (flags & GTA4_SEAT_BUMP) {
        /* When the front rises, the cabin tips back. Counter only the
         * part that has not settled into the new road grade yet. */
        float gain = (driver ? 1.f : .8f)*fminf(speed, 1.f);
        pitch += gain*(f.z-settle(&seated.grade, f.z, dt, decay));
        roll += gain*(right_z-settle(&seated.bank, right_z, dt, decay));
        float scale = .28f/fmaxf(.28f, hypotf(pitch,roll));
        pitch *= scale;
        roll *= scale;
    }
    seated.ms = ms;
    seated.dx = dx;
    seated.dy = dy;
    seated.speed = speed;
    if (pitch*pitch+roll*roll < .002f*.002f) return 0;
    float room = seat_room(ped);
    return pack(skel, driver ? NECK : NORMAL, room*(dx*pitch+dy*roll), room*(dy*pitch-dx*roll));
}

void gta4_stride_seated(uint32_t ped, uint32_t ms, float speed, int flags) {
    /* Seat association from IS_CHAR_SITTING_IN_CAR. The caller also
     * checks the actual task. GET_DRIVER_OF_CAR reads car+0xf50. */
    walking = (Stride){0};
    guard.ped = 0;
    uint32_t car = 0, skel = 0;
    if ((flags & (GTA4_SEAT_ACCEL | GTA4_SEAT_BUMP)) && speed >= 0 && speed < 65
            && range_ok(ped, 0xb34, GTA4_PROT_READ)
            && (rd8(ped+0x26c)&4) && rdf32(ped+0x1f0) > 0) {
        car = rd32(ped+0xb30);
        skel = render_skeleton(ped);
    }
    uint64_t value = 0;
    if (skel && range_ok(car, 0xf54, GTA4_PROT_READ))
        value = ride(ped, car, skel, ms, speed, flags);
    else
        seated = (Seat){0};
    __atomic_store_n(&published, value, __ATOMIC_RELEASE);
}

static uint32_t start_guard(uint32_t ped, uint32_t result, int flags) {
    /* DAM_Block_Left_Res and DAM_Block_Right_Res, away from the contact. */
    int side = result == 0x2a8b556e ? 1 : result == 0x167cd08f ? -1 : 0;
    float back = .118f, across = .095f;
    guard.duration = 225;
    if (side) {
        if (!(flags & GTA4_GUARD_IMPACT)) return 0;
    } else {
        /* Dodge_L_Res and Dodge_R_Res. Lead with the upper body only
         * during the initial blend, before IV's full lateral excursion. */
        side = result == 0x08244132 ? -1 : result == 0x4b84d107 ? 1 : 0;
        if (!side || !(flags & GTA4_GUARD_SLIP)) return 0;
        back = 0;
        across = .108f;
        guard.duration = 165;
    }
    if (!range_ok(ped, 0x7b8, GTA4_PROT_READ)
            || !rd8(ped+0x219) || (rd8(ped+0x26c)&4) || !(rdf32(ped+0x1f0) > 0)) return 0;
    uint32_t mat = rd32(ped+0x20);
    if (!range_ok(mat, 64, GTA4_PROT_READ)) return 0;
    Vec f = point(mat+16);
    float len = hypotf(f.x,f.y);
    if (!(len > .96f && len < 1.01f)) return 0;
    guard.x = (-back*f.x + side*across*f.y)/len;
    guard.y = (-back*f.y - side*across*f.x)/len;
    return render_skeleton(ped);
}

static const uint32_t tough_jab = 0xfb079a68u, tough_cross_r = 0xf8ca225du;
static const uint32_t tough_lowblow_l = 0x14134882u;
static const uint32_t shove_tough = 0x34d37bbdu;

static int receiving_jab(uint32_t player, uint32_t actor, uint32_t opponent_result) {
    /* Hit_Jab is also used for pistol and rifle strikes. Require the
     * opponent's Tough_Jab or its own immediate recoil, never a pair. */
    return player && player == actor &&
           (opponent_result == tough_jab || opponent_result == 0x12bf2c27u) &&
           range_ok(player, 0x270, GTA4_PROT_READ) && rd8(player+0x219) &&
           !(rd8(player+0x26c)&4) && rdf32(player+0x1f0) > 99.f;
}

int gta4_stride_receive(uint32_t player, uint32_t actor, uint32_t result,
                        uint32_t clip, uint32_t opponent_result) {
    /* Existing 01664590 trial. Only the incoming player is still pending.
     * If the task already assigned 16 there is nothing to change here. */
    if (result != 0x320c2c27u || !receiving_jab(player, actor, opponent_result)) return 0;
    if (!range_ok(clip, 0x64, GTA4_PROT_RW) || rd32(clip) != GVA(0x0185b7ccu)
            || !rd32(clip+0x40) || (rd32(clip+0x44)&0x20ffffu) != 0x200001u
            || rdf32(clip+0x4c) != 0 || rdf32(clip+0x58) != 0
            || rdf32(clip+0x5c) != 1 || rdf32(clip+0x60) != 1000.f) return 0;
    wrf32(clip+0x60, 16.f);
    return 1;
}

static const uint32_t hit_cross_r = 0x027479cau;
static const uint32_t hit_hook_l = 0xbfeb0ffbu, hit_hook_r = 0x41b7e5cdu;
static const uint32_t hit_upper_l = 0xc9a8d740u, hit_upper_r = 0x94a590b3u;
static const uint32_t cross_r = 0x9c896fefu, lowblow_l = 0xe6068078u, lowblow_r = 0x5f7c662eu;
static const uint32_t hit_shove_front = 0x5ce748e1u;
static const uint32_t hit_lowblow_l = 0x93ea53dbu, hit_lowblow_r = 0x861cc089u;

static int blend_hit(uint32_t task, uint32_t attacker, uint32_t expected) {
    /* Preserve IV's authored speed, including the faster shove and hook. */
    const float playback = expected == hit_shove_front ? 1.25f : expected == hit_hook_r ? 1.2f : 1.f;
    if (!range_ok(task, 0x50, GTA4_PROT_RW) || rd32(task) != GVA(0x0186a96cu)
            || rd32(task+0x1c) != attacker || !rd8(task+0x21) || rd32(task+0x24)
            || rd32(task+0x34) == UINT32_MAX || rd32(task+0x38) == UINT32_MAX
            || rd32(task+0x3c) || rdf32(task+0x40) != 0 || rdf32(task+0x44) != playback
            || rdf32(task+0x4c) != 1000.f) return 0;
    uint32_t result = rd32(task+0x14);
    if (!range_ok(result, 4, GTA4_PROT_READ) || rd32(result) != expected) return 0;
    /* CE passes the task's rate to the mixer at 0166581A. Editing the
     * incoming clip afterwards would still drop the outgoing pose at 1000. */
    wrf32(task+0x4c, 16.f); /* Hit_stun's blend-in. */
    return 1;
}

int gta4_stride_receive_start(uint32_t player, uint32_t actor, uint32_t task,
                              uint32_t opponent, uint32_t opponent_result) {
    return opponent && player != opponent && receiving_jab(player, actor, opponent_result)
        && blend_hit(task, opponent, 0x320c2c27u);
}

int gta4_stride_jab_target(uint32_t player, uint32_t actor, uint32_t task,
                           uint32_t opponent, uint32_t player_result) {
    /* At the handoff the player's ordinary Jab may already be Jab_recoil.
     * The same recoil on a successful block has a different receiver. */
    if (!opponent || actor != opponent || !player || player == actor ||
            (player_result != 0xc43ca0e8u && player_result != 0x9f660a0bu)) return 0;
    Span span = {0};
    return readable(&span, player, 0x270) && rd8(player+0x219)
        && !(rd8(player+0x26c)&4) && rdf32(player+0x1f0) > 0
        && readable(&span, actor, 0x270) && !rd8(actor+0x219)
        && !(rd8(actor+0x26c)&4) && rdf32(actor+0x1f0) > 99.f
        && blend_hit(task, player, 0x320c2c27u);
}

/* At the next task start either fighter may already have changed clips.
 * Select the exchange before that switch, independently of update order. */
uint32_t gta4_stride_trade(uint32_t own, uint32_t other, unsigned h, unsigned k,
                           unsigned previous_h, unsigned previous_k) {
    if (h <= 99 || k <= 99 || h >= previous_h || k > previous_k) return 0;
    if (own == cross_r && other == tough_cross_r)
        return k == previous_k ? hit_cross_r : own; /* interrupted cross or both hit */
    if (k == previous_k) {
        /* Player only. Return the expected reaction, never the NPC's swing.
         * The first hit from a standing guard keeps its stock rate. */
        if (own == hit_cross_r && other == 0xe7ed0493u) return hit_hook_l;
        if (own == hit_hook_l && other == 0xec7d2427u) return hit_upper_r;
        if (own == hit_hook_r && other == 0x220ddb00u) return hit_upper_l;
        return 0;
    }
    if (own == 0x31f6bfedu && other == 0xec7d2427u) return own; /* hook vs uppercut */
    return 0;
}

/* The same reaction can also play on the player before combat. Keep
 * these opponent-only tokens distinct from all result hashes. */
enum { BODY_LEFT = 1, BODY_RIGHT, COVER_FRONT, COVER_LEFT, COMBO_UPPER_R, COMBO_UPPER_L };
uint32_t gta4_stride_body_hit(uint32_t own, uint32_t other, unsigned h, unsigned k,
                              unsigned previous_h, unsigned previous_k) {
    if (other != tough_lowblow_l || h <= 99 || h != previous_h || k <= 99 || k >= previous_k)
        return 0;
    return own == lowblow_l ? BODY_LEFT : own == lowblow_r ? BODY_RIGHT : 0;
}

uint32_t gta4_stride_cover_hit(uint32_t own, uint32_t other, unsigned h, unsigned k,
                               unsigned previous_h, unsigned previous_k) {
    /* A stale MotionCover result can survive the opponent leaving combat
     * below 125. Only take an ordinary hit on an active high guard. */
    if (other != 0x985d384au || h <= 99 || h != previous_h || k < 125 || k >= previous_k)
        return 0;
    return own == 0xc43ca0e8u ? COVER_FRONT : own == cross_r ? COVER_LEFT : 0;
}

uint32_t gta4_stride_combo_hit(uint32_t own, uint32_t other, unsigned h, unsigned k,
                               unsigned previous_h, unsigned previous_k) {
    /* A hook can still name the last task when the receiver is already
     * leaving combat. Keep the low-health transition and mutual hits. */
    if (h <= 99 || h != previous_h || k < 125 || k >= previous_k) return 0;
    if (own == 0xc4cf6699u && other == hit_hook_l) return COMBO_UPPER_R;
    if (own == 0xec87d52au && other == hit_hook_r) return COMBO_UPPER_L;
    return 0;
}

uint32_t gta4_stride_entry_hit(uint32_t own, uint32_t other, int fighting, int lock) {
    /* Outside combat the hands can go from rest to a full reaction
     * in one tick. Keep the raised guard, even when own is zero. */
    if (!own && !fighting && !lock &&
            (other == shove_tough || other == tough_jab || other == tough_cross_r)) return other;
    /* Builder C2 and jab S2: LT is down, hands still by the thighs.
     * The reaction token requires this target again at task start.
     * A gap between reactions in a live fight keeps its stock rate. */
    if (!own && !fighting && lock) {
        if (other == tough_lowblow_l) return hit_lowblow_l;
        if (other == tough_cross_r) return hit_cross_r;
    }
    return own == lowblow_r && other == shove_tough && fighting && lock ? lowblow_r : 0;
}

int gta4_stride_trade_start(uint32_t player, uint32_t actor, uint32_t task,
                            uint32_t opponent, uint32_t trade) {
    uint32_t hit, target = opponent;
    if (actor == player && (trade == shove_tough || trade == tough_jab || trade == tough_cross_r)) {
        /* Pre-combat only. The new task still has to name this attacker. */
        target = 0;
        hit = trade == shove_tough ? hit_shove_front : trade == tough_jab ? 0x320c2c27u : hit_cross_r;
    } else if (trade == cross_r) hit = hit_cross_r;
    else if (trade == 0x31f6bfedu) hit = actor == player ? hit_upper_r : hit_hook_r;
    else if (actor == opponent && trade == BODY_LEFT) hit = hit_lowblow_l;
    else if (actor == opponent && trade == BODY_RIGHT) hit = hit_lowblow_r;
    else if (actor == opponent && trade == COVER_FRONT) hit = 0xce16b555u;
    else if (actor == opponent && trade == COVER_LEFT) hit = 0x2a8b556eu;
    else if (actor == opponent && trade == COMBO_UPPER_R) hit = hit_upper_r;
    else if (actor == opponent && trade == COMBO_UPPER_L) hit = hit_upper_l;
    else if (actor == player && trade == lowblow_r) hit = hit_shove_front;
    else if (actor == player && (trade == hit_upper_r || trade == hit_upper_l ||
                                 trade == hit_cross_r || trade == hit_hook_l ||
                                 trade == hit_lowblow_l)) hit = trade;
    else return 0;
    if (!opponent || player == opponent || (actor != player && actor != opponent)) return 0;
    Span span = {0};
    return readable(&span, player, 0x39c) && rd8(player+0x219)
        && rd32(player+0x398) == target && !(rd8(player+0x26c)&4) && rdf32(player+0x1f0) > 99.f
        && readable(&span, opponent, 0x270) && !rd8(opponent+0x219)
        && !(rd8(opponent+0x26c)&4) && rdf32(opponent+0x1f0) > 99.f
        && ((trade != COVER_FRONT && trade != COVER_LEFT && trade != COMBO_UPPER_R && trade != COMBO_UPPER_L)
            || rdf32(opponent+0x1f0) >= 125.f)
        && blend_hit(task, actor == player ? opponent : player, hit);
}

void gta4_stride_guard(uint32_t ped, uint32_t ms, uint32_t result, int flags) {
    /* A task has to start while observed. A held block, a pre-existing
     * reaction or a repeated tick is not a new impact. */
    const int jab = result == 0xc43ca0e8;
    /* The long hooks can replace the straights on either button.
     * Like the body punches and Block_High_Intro, they blend at 8/s.
     * Short hooks from a dodge have a different entry. */
    const int opening = jab || result == cross_r || result == lowblow_l ||
                        result == lowblow_r || result == 0xe015df2bu ||
                        result == 0xd89a7251u || result == 0xb386984eu;
    const int first_hit = result == hit_lowblow_l || result == hit_cross_r;
    uint64_t value = 0;
    flags &= ~GTA4_GUARD_RECEIVE;
    if (!flags || flags & ~(GTA4_GUARD_IMPACT|GTA4_GUARD_SLIP|GTA4_GUARD_ENTRY)) ped = 0;
    int fresh = !ped || ped != guard.ped || ms-guard.ms > 100 || flags != guard.flags;
    if (fresh || result != guard.result) {
        guard.skel = fresh ? 0 : start_guard(ped, result, flags);
        guard.start = ms;
        guard.arm_mode = 0;
        /* Finish a visible running stop from its last sample. */
        if ((opening || first_hit) && (flags & GTA4_GUARD_ENTRY) && ped &&
                walking.ped == ped && walking.skel &&
                ms-walking.ms < 100 && range_ok(ped, 0x7b8, GTA4_PROT_READ) &&
                walking.target && rd32(ped+0x398) == walking.target &&
                render_skeleton(ped) == walking.skel) {
            uint64_t last = __atomic_load_n(&published, __ATOMIC_RELAXED);
            int launch = opening && (last & 3u) == ARMS;
            /* Keep only a running start or a prepared forearm, never
             * the wide elbows of an unlocked stop. */
            if ((last >> 32) == (walking.skel | ARMS) &&
                    (launch || (last & (READY | 3u)) == (READY | OFFHAND))) {
                /* Yield the prepared forearm to the incoming reaction
                 * on its first update after the zero-weight entry. */
                guard.skel = walking.skel;
                guard.duration = first_hit ? 1 : 125;
                guard.arm_mode = launch ? ARMS : READY;
                if (launch) {
                    /* LT already started releasing the first swing.
                     * Continue from that sample, including any bank. */
                    guard.start = walking.ms;
                    guard.torso_x = (int8_t)(last >> 24)/700.f;
                    guard.torso_y = (int8_t)(last >> 16)/700.f;
                }
                guard.x = (((last>>9)&127)-64.f)/220.f;
                guard.y = (((last>>2)&127)-64.f)/220.f;
            } else if (opening && (last >> 32) == (walking.skel | TURN) &&
                    (walking.brace ? ms-walking.stop_ms < 280 : fabsf(walking.bank.angle) >= .002f)) {
                /* The first swing can start while still turning, before
                 * the speed drops enough for a stop. Fade in world space. */
                guard.skel = walking.skel;
                guard.start = walking.ms;
                guard.duration = 100;
                guard.x = (int16_t)(last >> 16)*1e-5f;
                guard.y = (int16_t)last*1e-5f;
            } else if (jab && walking.standing && !last && !walking.brace && (walking.fx || walking.fy)) {
                /* An actual first jab from rest. The approach is consumed
                 * below, so neither another jab nor a held input re-arms it. */
                guard.skel = walking.skel;
                guard.arm_mode = OFFHAND;
                guard.duration = 165;
                guard.x = walking.fx;
                guard.y = walking.fy;
            }
        }
    }
    walking.ped = seated.ped = 0;
    /* Keep the contact frame intact, release before the manual reply. */
    uint32_t age = ms-guard.start;
    if (guard.skel && age < guard.duration) {
        float t = (float)age/guard.duration;
        if (guard.arm_mode == ARMS) {
            value = pack_arms(guard.skel, ARMS, guard.torso_x*(1-t), guard.torso_y*(1-t),
                              guard.x*(1-t), guard.y*(1-t));
        } else if (guard.arm_mode == READY) {
            value = ready_arm(guard.skel, guard.x, guard.y, 1-t, 0, 0);
        } else if (guard.arm_mode == OFFHAND) {
            float amount = t*(1-t);
            value = pack_arms(guard.skel, OFFHAND, 0, 0, guard.x*amount, guard.y*amount);
        } else if (opening) value = pack(guard.skel, TURN, guard.x*(1-t), guard.y*(1-t));
        else {
            float weight = 4.f*t*(1.f-t);
            value = pack(guard.skel, TURN, guard.x*weight*weight, guard.y*weight*weight);
        }
    }
    guard.ped = ped;
    guard.flags = flags;
    guard.ms = ms;
    guard.result = result;
    __atomic_store_n(&published, value, __ATOMIC_RELEASE);
}

typedef struct { float dx, dy, sn, cs; Vec pivot; } Tilt;

/* Rotate in the plane of travel and vertical. CE writes three rows of
 * four floats per bone with the root translation already subtracted. */
static void tilt(float m[12], Tilt t) {
    for (unsigned j = 0; j < 4; ++j) {
        float forward = m[j]*t.dx + m[4+j]*t.dy;
        float z = m[8+j];
        if (j == 3) {
            forward -= t.pivot.x*t.dx + t.pivot.y*t.dy;
            z -= t.pivot.z;
        }
        float d = forward*(t.cs-1.f) + z*t.sn;
        m[j] += d*t.dx;
        m[4+j] += d*t.dy;
        m[8+j] += z*(t.cs-1.f) - forward*t.sn;
    }
}

static int palette(uint32_t skel, uint32_t dst, uint64_t value, const uint32_t *props) {
    int mode = (value >> 32) & 3;
    const int arms = mode == ARMS;
    float x, y, ax = 0, ay = 0;
    if (arms) {
        x = (int8_t)(value >> 24)/700.f;
        y = (int8_t)(value >> 16)/700.f;
        ax = (((value>>9)&127)-64.f)/220.f;
        ay = (((value>>2)&127)-64.f)/220.f;
        mode = value & 3;
    } else {
        x = (int16_t)(value >> 16)*1e-5f;
        y = (int16_t)value*1e-5f;
    }
    const int driver = !arms && mode == NECK, launch = arms && mode == ARMS;
    const int offhand = arms && mode == OFFHAND;
    const int ready = offhand && (value & READY);
    if (ready) y = (int8_t)((value & ~READY) >> 16)/700.f;
    Span span = {0};
    if (!readable(&span, skel, 0x24)) return 0;
    const uint32_t data = rd32(skel+4), slots = rd32(skel+0x18);
    const unsigned slot = rd16(skel+0x22);
    if (!readable(&span, data, 0x26) || !(rd32(data+0x1c)&2)
            || !readable(&span, slots, slot*8+4)) return 0;
    const unsigned count = rd16(data+0x14), entries = rd16(data+0x24);
    const uint32_t tags = rd32(data+0x20), parent = rd32(data+4);
    const uint32_t bones = props ? rd32(skel+0x14) : rd32(slots+8*slot);
    if ((count != 80 && count != 90) || entries > count
            || !readable(&span, tags, entries*4)
            || !readable(&span, parent, count*4)
            || !readable(&span, bones, count*64)) return 0;
    if (props) {
        unsigned rows = (props[0] != UINT32_MAX) + (props[1] != UINT32_MAX);
        if (!rows || !range_ok(dst, rows*64, GTA4_PROT_RW)) return 0;
    } else if (!range_ok(dst, 32+count*48, GTA4_PROT_RW) || rd32(dst) != count) return 0;

    unsigned spine = 0, neck = 0, head = 0, left = 0, right = 0;
    unsigned shoulder[2] = {0}, elbow[2] = {0}, hand[2] = {0};
    for (unsigned i = 0; i < entries; ++i) {
        unsigned index = rd16(tags+4*i+2);
        if (index >= count) return 0;
        switch (rd16(tags+4*i)) {
            case 0x4b2: spine = index; break;
            case 0x4b4: neck = index; break;
            case 0x4b5: head = index; break;
            case 0x1a4: left = index; break;
            case 0x1a9: right = index; break;
            case 0x4c1: shoulder[0] = index; break;
            case 0x4c8: shoulder[1] = index; break;
            case 0x4c2: elbow[0] = index; break;
            case 0x4c9: elbow[1] = index; break;
            case 0x4c3: hand[0] = index; break;
            case 0x4d0: hand[1] = index; break;
        }
    }
    if (!spine || !head || !left || !right || (driver && !neck)) return 0;
    uint8_t group[90] = {0};
    for (unsigned i = 1; i < count; ++i) {
        unsigned p = rd32(parent+4*i);
        if (p >= i) return 0;
        group[i] = i == (driver ? neck : spine) ? 1 : group[p];
        if (i == head && group[i]) group[i] = 2;
        if (arms && group[i] == 1) {
            if (i == shoulder[0]) group[i] = 3;
            if (i == shoulder[1]) group[i] = 4;
        }
        if (launch && group[i] == 3 && i == elbow[0]) group[i] = 5;
        if ((launch || offhand) && group[i] == 4 && i == elbow[1]) group[i] = 6;
    }
    if (group[head] != 2 || group[left] || group[right]) return 0;

    /* CE subtracts the translation after applying inverse bind. A raw
     * skeleton root may differ from the origin stored in this palette. */
    Vec root = point(props ? bones+48 : dst+16);
    Vec waist = sub(point(bones+64*spine+48), root);
    Vec skull = sub(point(bones+64*head+48), root);
    Vec back = sub(skull, waist);
    if (!(fabsf(waist.x)+fabsf(waist.y)+fabsf(waist.z) < 2.f
            && back.z > .30f && back.z < .95f && hypotf(back.x, back.y) < .65f)) return 0;
    /* A long lock from rest with both hands still down. Ease into the
     * stance with the prepared forearm, yielding as either hand rises. */
    if (ready && group[hand[0]] == 3 && group[hand[1]] == 6) {
        float l = rdf32(bones+64*shoulder[0]+56) - rdf32(bones+64*hand[0]+56);
        float r = rdf32(bones+64*shoulder[1]+56) - rdf32(bones+64*hand[1]+56);
        if (l > .28f && r > .28f && l < .85f && r < .85f) {
            float shift = .33f*fminf(1, (fminf(l, r)-.28f)*5.f);
            x += shift*ax;
            y += shift*ay;
        }
    }
    float angle = hypotf(x,y);
    float requested = fmaxf(.002f, angle), dx = x/requested, dy = y/requested;
    /* Leave the authored lean alone if IV is already well forward. */
    float limit = mode == TURN || launch || ready ? .28f : .50f;
    angle = fminf(angle, limit-atan2f(dx*back.x+dy*back.y, back.z));
    if (angle < .002f) {
        if (!arms || props) return 0;
        angle = 0;
    }
    if (driver) {
        waist = sub(point(bones+64*neck+48), root);
        Vec neck_to_head = sub(skull, waist);
        if (!(neck_to_head.z > .02f && neck_to_head.z < .3f &&
              hypotf(neck_to_head.x, neck_to_head.y) < .25f)) return 0;
    }
    float counter = (driver ? -.2f : -.65f)*angle;
    Tilt chest = {dx,dy,sinf(angle),cosf(angle),waist};
    Tilt gaze = {dx,dy,sinf(counter),cosf(counter),skull};
    Tilt swing[2] = {0}, bend[2] = {0};
    if (arms) {
        float strength = hypotf(ax, ay);
        /* The delayed swing points back along the braking axis. Use that
         * line for balance even when the chest is banking into a turn. */
        float norm = fmaxf(strength, .002f), bx = -ax/norm, by = -ay/norm;
        Vec feet = sub(point(bones+64*left+48), point(bones+64*right+48));
        float width = fabsf(feet.x*by-feet.y*bx);
        float spread = strength*fminf(1, fmaxf(0, (width-.18f)*4.f));
        for (unsigned j = offhand ? 1 : 0; j < 2; ++j) {
            if (group[hand[j]] != (launch || offhand ? 5 : 3)+j || strength < .002f) continue;
            Vec socket = sub(point(bones+64*shoulder[j]+48), root);
            Vec wrist = sub(point(bones+64*hand[j]+48), root);
            float drop = socket.z-wrist.z;
            if (!(drop > .20f && drop < .85f && hypotf(socket.x, socket.y) < 1.f)) continue;
            Vec arm = sub(wrist, socket), shoulder_offset = sub(socket, waist);
            if (offhand) {
                /* Keep the right elbow back as the low hand rises. Undo
                 * the turn at the elbow to preserve wrist orientation.
                 * Jab_Res uses only the left forearm and hand for hits. */
                Vec hinge = sub(point(bones+64*elbow[j]+48), root);
                if (!(hinge.z < socket.z && socket.z-hinge.z < .5f &&
                      hypotf(hinge.x,hinge.y) < 1.f)) continue;
                if (ready) {
                    /* Flex the hanging forearm around its own elbow.
                     * The collision pose stays with IV. */
                    float a = -2.6f*strength*fminf(1, fmaxf(0, (hinge.z-wrist.z-.08f)*7.f));
                    if (a < -.002f) bend[j] = (Tilt){-bx, -by, sinf(a), cosf(a), hinge};
                    continue;
                }
                float a = strength*fminf(1, (drop-.20f)*10.f);
                if (a < .002f) continue;
                swing[j] = (Tilt){-bx, -by, sinf(a), cosf(a), socket};
                bend[j] = (Tilt){-bx, -by, -swing[j].sn, swing[j].cs, hinge};
                continue;
            }
            if (launch) {
                /* The forward foot drives the opposite arm. Release a
                 * wrist as soon as the authored swing is already up. */
                Vec hinge = sub(point(bones+64*elbow[j]+48), root);
                float fx = -bx, fy = -by;
                float across = feet.x*fy-feet.y*fx;
                float side = shoulder_offset.x*fy-shoulder_offset.y*fx;
                if (!(fabsf(side) > .06f && fabsf(across) > .06f && fabsf(across) < .75f &&
                      hinge.z > wrist.z && hinge.z < socket.z && hypotf(hinge.x,hinge.y) < 1.f)) continue;
                float step = copysignf(1, side*across)*(feet.x*fx+feet.y*fy);
                if (!(fabsf(step) < 1.4f)) continue;
                float drive = strength*fminf(1, fabsf(step)*3.f)
                            * fminf(1, (fabsf(across)-.06f)*10.f)
                            * fminf(1, fmaxf(0, (drop-.32f)*5.f));
                if (!(drive > .002f)) continue;
                float lift = -drive*(step < 0 ? 2.4f : 1.f);
                float sweep = drive*(step < 0 ? -.4f : 1.f);
                bend[j] = (Tilt){fx, fy, sinf(lift), cosf(lift), hinge};
                swing[j] = (Tilt){fx, fy, sinf(sweep), cosf(sweep), socket};
                continue;
            }
            float side = shoulder_offset.x*by-shoulder_offset.y*bx;
            float reach = copysignf(1, side)*(arm.x*by-arm.y*bx);
            float room = fminf(1, fmaxf(0, (.24f-reach)*6.f));
            float open = spread*room*fminf(1, (drop-.20f)*8.f)*fminf(1, fmaxf(-1, side*6.f));
            /* Only undo the tilt actually applied to the chest. A wide
             * braking step can still open the elbows at the lean limit. */
            float follow = fminf(1, (drop-.20f)*3.f)*(angle/requested);
            float sx = ax*follow-by*open, sy = ay*follow+bx*open;
            float a = hypotf(sx,sy);
            if (a < .002f) continue;
            swing[j] = (Tilt){sx/a, sy/a, sinf(a), cosf(a), socket};
        }
    }
    if (!angle && !swing[0].sn && !swing[1].sn && !bend[1].sn) return 0;
    for (unsigned j = props ? 0 : 1; j < (props ? 2 : count); ++j) {
        unsigned i = props ? props[j] : j;
        if (i == UINT32_MAX) continue;
        uint32_t target = props ? dst : dst+32+48*i;
        if (props) dst += 64;
        if (i >= count || !group[i] || (!angle && group[i] < 3)) continue;
        float m[12];
        if (props) {
            /* Rigid props carry four world-space vectors, each with a
             * padding lane. Leave that lane untouched, including NaNs. */
            for (unsigned k = 0; k < 4; ++k) {
                Vec v = point(target+16*k);
                if (k == 3) v = sub(v, root);
                m[k] = v.x;
                m[k+4] = v.y;
                m[k+8] = v.z;
            }
        } else memcpy(m, GTA4_PTR(target), sizeof(m));
        if (group[i] == 2) tilt(m, gaze);
        if (group[i] >= 3) {
            unsigned arm = (group[i]-3)&1;
            if (group[i] >= 5 && bend[arm].sn) tilt(m, bend[arm]);
            if (swing[arm].sn) tilt(m, swing[arm]);
        }
        if (angle) tilt(m, chest);
        if (props) {
            m[3] += root.x;
            m[7] += root.y;
            m[11] += root.z;
            for (unsigned k = 0; k < 4; ++k) {
                float v[3] = {m[k],m[k+4],m[k+8]};
                memcpy(GTA4_PTR(target+16*k), v, sizeof(v));
            }
        } else memcpy(GTA4_PTR(target), m, sizeof(m));
    }
    return 1;
}

#if defined(GTA4_MAC_CITY) && defined(GTA4_MAC_DUEL_PROBE)
/* The origin of a bone can stay in place while the basis that moves its
 * vertices changes. Observe the actual draw at the existing palette hook.
 * The render thread never follows the CPed or retains a matrix address. */
static uint64_t arm_probe, sleeve;

static uint64_t arm_target(uint32_t ped, uint32_t ms) {
    uint32_t skel = ped && range_ok(ped, 0x7b8, GTA4_PROT_READ) ? render_skeleton(ped) : 0;
    return skel ? ((uint64_t)ms << 32) | skel : 0;
}

void gta4_stride_probe_arm(uint32_t ped, uint32_t ms) {
    __atomic_store_n(&arm_probe, arm_target(ped, ms), __ATOMIC_RELEASE);
}

void gta4_stride_sleeve(uint32_t ped, uint32_t ms) {
    __atomic_store_n(&sleeve, arm_target(ped, ms), __ATOMIC_RELEASE);
}

typedef struct { uint32_t draw, skin; } ArmBone;

static float dot(Vec a, Vec b) {
    return a.x*b.x + a.y*b.y + a.z*b.z;
}

/* D has columns, S has rows. Read one row of the inverse bind D^T S
 * directly from the submitted palette, including any outfit transform. */
static Vec bind_axis(ArmBone b, unsigned axis) {
    Vec v = point(b.draw+16*axis), row;
    float m[12];
    memcpy(m, GTA4_PTR(b.skin), sizeof(m));
    row.x = v.x*m[0] + v.y*m[4] + v.z*m[8];
    row.y = v.x*m[1] + v.y*m[5] + v.z*m[9];
    row.z = v.x*m[2] + v.y*m[6] + v.z*m[10];
    return row;
}

/* S' = D_limb Rx(roll) inverse(D_helper) S. Keep this helper's own
 * inverse bind and the palette origin. Never modify the skeleton. */
static int roll_skin(ArmBone limb, ArmBone helper, Vec origin, float roll, float out[12]) {
    Vec from = sub(point(helper.draw+48), origin), to = sub(point(limb.draw+48), origin);
    float sn = sinf(roll), cs = cosf(roll);
    for (unsigned k = 0; k < 4; ++k) {
        uint32_t p = helper.skin+4*k;
        Vec v = {rdf32(p), rdf32(p+16), rdf32(p+32)};
        if (k == 3) v = sub(v, from);
        float x = dot(point(helper.draw), v), y = dot(point(helper.draw+16), v);
        float z = dot(point(helper.draw+32), v);
        v = (Vec){x, y*cs-z*sn, y*sn+z*cs};
        if (!(dot(v,v) < 9.f)) return 0;
        for (unsigned j = 0; j < 3; ++j) {
            uint32_t q = limb.draw+4*j;
            Vec row = {rdf32(q), rdf32(q+16), rdf32(q+32)};
            out[4*j+k] = dot(row, v);
        }
    }
    out[3] += to.x;
    out[7] += to.y;
    out[11] += to.z;
    return 1;
}

/* A child reset to its local bind inherits the parent's entire skin
 * transform. This also catches a straight elbow and shorter bind offsets. */
static int at_parent_bind(ArmBone child, ArmBone parent) {
    for (unsigned k = 0; k < 48; k += 4)
        if (!(fabs(rdf32(child.skin+k)-rdf32(parent.skin+k)) < .0005)) return 0;
    return 1;
}

static int restore_sleeves(uint32_t draw, uint32_t dst, unsigned count,
                           uint32_t tags, unsigned entries, uint32_t parents) {
    /* Require the reset on all four helpers, on standard CE arms only. */
    static const uint16_t wanted[] = {0x4c0,0x4c1,0x4c2,0x4c3,0x4c7,0x4c8,0x4c9,0x4d0,
                                      0x38a1,0x39a1,0x3df1,0x3e01};
    unsigned index[12], found = 0;
    for (unsigned i = 0; i < entries; ++i) {
        unsigned tag = rd16(tags+4*i);
        if (tag == 0x38a2 || tag == 0x39a2) return 0;
        if (found < 12 && tag == wanted[found]) index[found++] = rd16(tags+4*i+2);
    }
    if (found != 12 || !parents) return 0;
    ArmBone b[12];
    for (unsigned j = 0; j < 12; ++j) {
        if (!index[j] || index[j] >= count) return 0;
        for (unsigned i = 0; i < j; ++i) if (index[j] == index[i]) return 0;
        b[j] = (ArmBone){draw+64*index[j], dst+32+48*index[j]};
    }
    for (unsigned side = 0; side < 2; ++side) {
        unsigned i = 4*side;
        for (unsigned j = i+1; j <= i+3; ++j)
            if (rd32(parents+4*index[j]) != index[j-1]) return 0;
        if (rd32(parents+4*index[8+side]) != index[i+1] ||
            rd32(parents+4*index[10+side]) != index[i]) return 0;
        if (!at_parent_bind(b[8+side], b[i+1]) || !at_parent_bind(b[10+side], b[i])) return 0;
        Vec gap = sub(point(b[10+side].draw+48), point(b[i+1].draw+48));
        Vec elbow = sub(point(b[8+side].draw+48), point(b[i+2].draw+48));
        if (!(dot(gap,gap) > .002f*.002f && dot(gap,gap) < .022f*.022f &&
              dot(elbow,elbow) < .002f*.002f)) return 0;
    }
    if (!range_ok(dst, 32+48*count, GTA4_PROT_RW)) return 0;
    /* A transpose is an inverse only for an orthonormal draw basis. */
    for (unsigned i = 0; i < 12; ++i) {
        Vec x = point(b[i].draw), y = point(b[i].draw+16), z = point(b[i].draw+32);
        if (!(fabsf(dot(x,x)-1.f) < .002f && fabsf(dot(y,y)-1.f) < .002f &&
              fabsf(dot(z,z)-1.f) < .002f && fabsf(dot(x,y)) < .002f &&
              fabsf(dot(y,z)) < .002f && fabsf(dot(x,z)) < .002f)) return 0;
    }
    Vec origin = point(dst+16);
    float out[4][12];
    for (unsigned side = 0; side < 2; ++side) {
        ArmBone *arm = b+4*side;
        /* IV distributes half the wrist's local X excursion from bind
         * to FORETWIST and -1/4 of upper-arm X to ARMROLL. */
        Vec axis = point(arm[2].draw+32), bind = bind_axis(arm[2], 2);
        float y = dot(axis, point(arm[3].draw+16)), z = dot(axis, point(arm[3].draw+32));
        float by = dot(bind, bind_axis(arm[3], 1)), bz = dot(bind, bind_axis(arm[3], 2));
        Vec clav = point(arm[0].draw+32);
        float sy = dot(clav, point(arm[1].draw+16)), sz = dot(clav, point(arm[1].draw+32));
        if (!(fabsf(by) > .99f && fabsf(by) < 1.01f && fabsf(bz) < .05f &&
              y*y+z*z > .1f && sy*sy+sz*sz > .01f))
            return 0;
        if (!roll_skin(arm[2], b[8+side], origin, .5f*atan2f(y*bz-z*by, z*bz+y*by), out[side]) ||
            !roll_skin(arm[1], b[10+side], origin, -.25f*atan2f(sy, sz), out[2+side])) return 0;
    }
    for (unsigned i = 0; i < 4; ++i)
        memcpy(GTA4_PTR(b[8+i].skin), out[i], sizeof(out[i]));
    return 1;
}

static void arm_matrices(uint32_t skel, uint32_t dst, uint64_t probe, uint64_t fix, unsigned bind) {
    Span span = {0};
    if (!readable(&span, skel, 0x24)) return;
    uint32_t data = rd32(skel+4), world = rd32(skel+0x14), slots = rd32(skel+0x18);
    unsigned slot = rd16(skel+0x22);
    if (!readable(&span, data, 0x26) || !readable(&span, slots, 8*slot+4)) return;
    unsigned count = rd16(data+0x14), entries = rd16(data+0x24);
    uint32_t tags = rd32(data+0x20), draw = rd32(slots+8*slot);
    if ((count != 80 && count != 90) || !(rd32(data+0x1c)&2) || entries > count ||
            !readable(&span, world, 64*count) || !readable(&span, draw, 64*count) ||
            !readable(&span, dst, 32+48*count) || rd32(dst) != count ||
            !readable(&span, tags, 4*entries)) return;
    uint32_t parents = rd32(data+4);
    if (!readable(&span, parents, 4*count)) parents = 0;
    if (fix && bind && restore_sleeves(draw, dst, count, tags, entries, parents)) {
#ifdef GTA4_TRIAL_LOG
        GTA4_TRIAL_LOG("duel_sleeve ms=%u", (unsigned)(fix >> 32));
#endif
    }
#ifdef GTA4_TRIAL_LOG
    if (!probe) return;
    unsigned ms = probe >> 32;
    /* All three matrices in the same 3x4 order. The last translation
     * is relative to the submitted origin and may include bind offsets. */
#define ARM_ROW(p) rdf32(p),rdf32((p)+16),rdf32((p)+32),rdf32((p)+48)
#define ARM_WORLD(p) ARM_ROW(p),ARM_ROW((p)+4),ARM_ROW((p)+8)
#define ARM_SKIN(p) rdf32(p),rdf32((p)+4),rdf32((p)+8),rdf32((p)+12)
#define ARM_FMT "%.9g,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g"
    for (unsigned i = 0; i <= entries; ++i) {
        unsigned tag = i == entries ? 0 : rd16(tags+4*i);
        unsigned j = i == entries ? 0 : rd16(tags+4*i+2);
        /* CE 01406520 identifies upper-arm roll, two forearm twists and
         * arm roll on each side. Their bases can move with a fixed wrist. */
        int roll = (tag >= 0x38a0 && tag <= 0x38a2) || tag == 0x3df1 ||
                   (tag >= 0x39a0 && tag <= 0x39a2) || tag == 0x3e01;
        if (j >= count || (i < entries && !roll && tag != 0x1a1 && (tag < 0x4c0 || tag > 0x4c3)
                && (tag < 0x4c7 || tag > 0x4c9) && tag != 0x4d0)) continue;
        unsigned parent = parents ? rd32(parents+4*j) : count;
        uint32_t skin = dst+32+48*j;
        GTA4_TRIAL_LOG("duel_arm ms=%u tag=%u index=%u parent=%d slot=%u bind=%u origin=%.9g,%.9g,%.9g "
                       "world=" ARM_FMT " draw=" ARM_FMT " skin=" ARM_FMT,
                       ms,tag,j,parent < j ? (int)parent : -1,slot,bind,
                       rdf32(dst+16),rdf32(dst+20),rdf32(dst+24),
                       ARM_WORLD(world+64*j),ARM_WORLD(draw+64*j),
                       ARM_SKIN(skin),ARM_SKIN(skin+16),ARM_SKIN(skin+32));
    }
#undef ARM_FMT
#undef ARM_SKIN
#undef ARM_WORLD
#undef ARM_ROW
#else
    (void)probe;
#endif
}
#endif

void __wrap_L_00DE93E0(CPU *c) {
    const uint64_t value = __atomic_load_n(&published, __ATOMIC_ACQUIRE);
    const uint32_t dst = c->ecx;
    const uint32_t sp = STACK_BASE(c)+c->esp;
    /* Skip the alternate submission at 016F92B8 together with its props. */
    uint64_t probe = 0, fix = 0;
#if defined(GTA4_MAC_CITY) && defined(GTA4_MAC_DUEL_PROBE)
    probe = __atomic_load_n(&arm_probe, __ATOMIC_ACQUIRE);
    fix = __atomic_load_n(&sleeve, __ATOMIC_ACQUIRE);
#endif
    const uint32_t skel = (value || probe || fix) && rd32(sp) != 0x016f92bd && rd8(sp+12) ? rd32(sp+4) : 0;
#if defined(GTA4_MAC_CITY) && defined(GTA4_MAC_DUEL_PROBE)
    if (skel != (uint32_t)probe) probe = 0;
    if (skel != (uint32_t)fix || skel == ((value >> 32) & ~3u)) fix = 0;
    unsigned bind = (probe || fix) ? rd8(sp+8) : 0;
#endif
    __real_L_00DE93E0(c);
    uint32_t key = (uint32_t)(value >> 32);
    if (value && skel == (key & ~3u) && palette(skel, dst, value, NULL))
        __atomic_add_fetch(&applied, 1, __ATOMIC_RELAXED);
#if defined(GTA4_MAC_CITY) && defined(GTA4_MAC_DUEL_PROBE)
    if (probe || fix) arm_matrices(skel, dst, probe, fix, bind);
#endif
}

#ifdef GTA4_STRIDE_PROPS
void __real_L_01449BC0(CPU *c);

/* CDrawPedPropsDC submits up to two attachments outside the skin palette.
 * Only the draw-command caller, never the alternate 016F9318 path. */
void __wrap_L_01449BC0(CPU *c) {
    uint64_t value = __atomic_load_n(&published, __ATOMIC_ACQUIRE);
    uint32_t sp = STACK_BASE(c)+c->esp;
    if (!value || rd32(sp) != 0x0126b2c9 || rd32(sp+8) != ((value>>32) & ~3u)) {
        __real_L_01449BC0(c);
        return;
    }
    uint32_t dst = rd32(sp+4), skel = rd32(sp+8), indices = rd32(sp+12);
    uint32_t props[2] = {rd32(indices),rd32(indices+4)};
    __real_L_01449BC0(c);
    palette(skel, dst, value, props);
}
#endif
