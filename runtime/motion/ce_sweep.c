/* Complete Edition 1.2.0.59. Probe an existing movement without applying it. */
#include "ce_sweep.h"

void L_00E57C10(CPU *c);
void L_013E35E0(CPU *c);

enum { START = 0, END = 16, HIT = 32, MAX_POSES = 8 };

static void put_point(uint32_t address, IVGetupVec p) {
    wrf32(address, p.x);
    wrf32(address + 4, p.y);
    wrf32(address + 8, p.z);
    wr32(address + 12, 0);
}

static int sweep(CPU *c, uint32_t tmp, uint32_t ped, IVGetupVec a, IVGetupVec b, float radius) {
    put_point(tmp + START, a);
    put_point(tmp + END, b);
    c->esp = tmp;
    c->ecx = tmp + HIT;
    push32(c, 0x016767C7u);
    L_00E57C10(c);
    if (c->esp != tmp) return -1;

    /* Mirror 016899F0. CE resolves the ped to its ignored physics instance
     * at 013E360D. Omit the separate overlap test at the start, so an
     * existing palm contact alone does not veto a withdrawal. */
    push32(c, 0);
    push32(c, 1);
    push32(c, UINT32_MAX);
    push32(c, 0x8e);
    push32(c, tmp + HIT);
    push32(c, ped);
    c->esp -= 4;
    wrf32(c->esp, radius);
    push32(c, tmp + END);
    push32(c, tmp + START);
    push32(c, 0x016899F5u);
    L_013E35E0(c);
    if (c->esp != tmp - 36 || R8L(c->eax) > 1) return -1;
    return !R8L(c->eax);
}

static IVGetupVec delta(IVGetupVec a, IVGetupVec b) {
    return (IVGetupVec){a.x - b.x, a.y - b.y, a.z - b.z};
}

static float dot(IVGetupVec a, IVGetupVec b) {
    return a.x*b.x + a.y*b.y + a.z*b.z;
}

/* Merge nearly straight sections into a single, slightly wider sweep.
 * The farthest sample from the finite chord bounds every linear segment
 * between samples, including turns back towards the starting point. */
static float deviation(const IVGetupVec *p, unsigned first, unsigned last) {
    IVGetupVec d = delta(p[last], p[first]);
    float length2 = dot(d, d), worst = 0;
    for (unsigned i = first + 1; i < last; ++i) {
        IVGetupVec q = delta(p[i], p[first]);
        float u = length2 > 0 ? fminf(1, fmaxf(0, dot(q, d) / length2)) : 0;
        IVGetupVec e = {q.x - u*d.x, q.y - u*d.y, q.z - u*d.z};
        worst = fmaxf(worst, dot(e, e));
    }
    return sqrtf(worst);
}

int gta4_ce_sweep(CPU *c, uint32_t tmp, uint32_t ped, const CEPose *path,
                  unsigned count, float floor_z) {
    if (!c || !tmp || (tmp & 15u) || !ped || !path || count < 2 ||
        count > MAX_POSES || !isfinite(floor_z) || !rd32(GVA(0x01C49C78u)) ||
        ((rd32(ped + 0x28) >> 6) & 15) != 3 || !rd32(ped + 0x7b0)) return -1;

    /* Probe radii in metres. Only the test centres are lifted above the
     * supporting plane, leaving room for up to 2 cm of sweep widening. */
    static const struct { unsigned bone; float radius; } probes[] = {
        {CE_POSE_PELVIS, .20f}, {CE_POSE_L_SHOULDER, .10f}, {CE_POSE_R_SHOULDER, .10f},
        {CE_POSE_L_ELBOW, .075f}, {CE_POSE_R_ELBOW, .075f},
        {CE_POSE_L_HAND, .065f}, {CE_POSE_R_HAND, .065f}, {CE_POSE_HEAD, .12f}
    };
    enum { PROBES = sizeof(probes) / sizeof(probes[0]) };
    IVGetupVec centres[PROBES][MAX_POSES];
    for (unsigned k = 0; k < PROBES; ++k) {
        float r = probes[k].radius;
        for (unsigned i = 0; i < count; ++i) {
            IVGetupVec v = path[i].points[probes[k].bone];
            if (!isfinite(v.x) || !isfinite(v.y) || !isfinite(v.z) ||
                v.z < floor_z - .08f || v.z > floor_z + 4) return -1;
            v.z = fmaxf(v.z, floor_z + r + .025f);
            centres[k][i] = v;
            IVGetupVec travel = delta(v, centres[k][0]);
            if (dot(travel, travel) > 9) return -1;
        }
    }
    for (unsigned k = 0; k < PROBES; ++k) {
        const IVGetupVec *p = centres[k];
        for (unsigned first = 0; first + 1 < count;) {
            unsigned last = count;
            float extra, length2;
            do {
                --last;
                extra = deviation(p, first, last);
                IVGetupVec d = delta(p[last], p[first]);
                length2 = dot(d, d);
                /* Never skip an out-and-back movement as stationary. */
            } while (extra > .02f || (!length2 && extra > 0));
            if (length2 > 0) {
                int clear = sweep(c, tmp, ped, p[first], p[last], probes[k].radius + extra);
                if (clear != 1) return clear;
            }
            first = last;
        }
    }
    return 1;
}
