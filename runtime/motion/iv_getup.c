#include "iv_getup.h"
#include <float.h>
#include <math.h>
#include <stddef.h>

/* Bound the work on a task transition, including bad counts from a caller. */
enum { MAX_CLIPS = 32, MAX_POSES = 64, MAX_PLANES = 32 };
static const unsigned supports = (1u << IVG_L_HAND) | (1u << IVG_R_HAND) |
                                 (1u << IVG_L_FOOT) | (1u << IVG_R_FOOT);

typedef struct { double lo, hi; } Range;

/* Both paths rank only tested placements. Express hysteresis and the
 * allowed degradation in metres, independent of the number of samples. */
static unsigned best_entry(const IVGetupEntry *entries, unsigned count,
                           double limit, unsigned preferred, double hysteresis) {
    unsigned best = count;
    double lowest = INFINITY;
    for (unsigned i = 0; i < count; ++i) {
        IVGetupEntry entry = entries[i];
        if (!isfinite(entry.error) || entry.error < 0 ||
            (entry.clear != 0 && entry.clear != 1)) return count;
        if (!entry.clear) continue;
        double cost = sqrt(entry.error);
        if (cost > limit) continue;
        if (i == preferred) cost -= hysteresis;
        if (cost < lowest) {
            lowest = cost;
            best = i;
        }
    }
    return best;
}

unsigned iv_getup_entry(const IVGetupEntry *entries, unsigned count, unsigned stock) {
    if (!entries || count < 2 || count > 4 || stock >= count || entries[stock].clear ||
        !isfinite(entries[stock].error) || entries[stock].error < 0) return stock;
    /* With only exit clearance available, cap the added RMS pose mismatch
     * at six centimetres. The full sweep path bounds each bone separately. */
    double limit = sqrt(entries[stock].error) + 0.06;
    unsigned best = best_entry(entries, count, limit, count, 0);
    return best == count ? stock : best;
}

static double dot(IVGetupVec a, IVGetupVec b) {
    return (double)a.x*b.x + (double)a.y*b.y + (double)a.z*b.z;
}

static int valid_pose(const IVGetupPose *pose) {
    if (pose->planted & ~supports) return 0;
    for (unsigned i = 0; i < IVG_BONES; ++i) {
        IVGetupVec p = pose->bone[i];
        if (!isfinite(p.x) || !isfinite(p.y) || !isfinite(p.z)) return 0;
    }
    return 1;
}

static int valid_scene(const IVGetupScene *s) {
    if (!s || !s->generation || s->free_roam != 1 || s->can_choose != 1 ||
        s->uninterrupted != 1 || s->geometry_known != 1 || !s->clips ||
        s->stock >= s->clip_count || s->clip_count > MAX_CLIPS ||
        s->plane_count > MAX_PLANES || (s->plane_count && !s->planes)) return 0;
    if (!isfinite(s->floor_min_x) || !isfinite(s->floor_max_x) ||
        !isfinite(s->floor_min_y) || !isfinite(s->floor_max_y) ||
        s->floor_min_x >= s->floor_max_x || s->floor_min_y >= s->floor_max_y ||
        !isfinite(s->max_entry_error) || s->max_entry_error < 0 ||
        !isfinite(s->max_slide) || s->max_slide < 0 ||
        !isfinite(s->contact_tolerance) || s->contact_tolerance < 0 ||
        !valid_pose(&s->pose)) return 0;
    for (unsigned i = 0; i < IVG_BONES; ++i)
        if (!isfinite(s->radius[i]) || s->radius[i] <= 0) return 0;
    for (unsigned i = 0; i < s->plane_count; ++i) {
        IVGetupPlane p = s->planes[i];
        double n2 = dot(p.inward, p.inward);
        if (!isfinite(p.distance) || !isfinite(n2) || fabs(n2 - 1) > 1e-5) return 0;
    }
    return 1;
}

/* Each body sphere clips the interval of legal lateral placements. Since
 * the free space is convex, this also covers straight sweeps between samples
 * and the tapered capsules joining pairs of spheres. */
static int clear_pose(const IVGetupScene *s, const IVGetupPose *pose, Range *x) {
    for (unsigned i = 0; i < IVG_BONES; ++i) {
        IVGetupVec p = pose->bone[i];
        double r = s->radius[i], gap = p.z - r;
        if (gap < -s->contact_tolerance) return 0;
        if (pose->planted & (1u << i)) {
            if (gap > s->contact_tolerance ||
                p.y - r < s->floor_min_y || p.y + r > s->floor_max_y) return 0;
            x->lo = fmax(x->lo, s->floor_min_x + r - p.x);
            x->hi = fmin(x->hi, s->floor_max_x - r - p.x);
        }
        for (unsigned j = 0; j < s->plane_count; ++j) {
            IVGetupPlane wall = s->planes[j];
            double need = wall.distance + r - dot(wall.inward, p);
            double nx = wall.inward.x;
            if (nx > 0) x->lo = fmax(x->lo, need / nx);
            else if (nx < 0) x->hi = fmin(x->hi, need / nx);
            else if (need > 0) return 0;
        }
        if (x->lo > x->hi) return 0;
    }
    return 1;
}

/* Solve |(p + shift) - target| <= limit along X. Placement cancels when
 * both centres are in the same clip, e.g. during a planted foot phase. */
static int constrain(Range *x, IVGetupVec p, IVGetupVec target, double limit) {
    double dx = (double)target.x - p.x, dy = (double)target.y - p.y;
    double dz = (double)target.z - p.z, remaining = limit*limit - dy*dy - dz*dz;
    if (remaining < 0) return 0;
    if (!x) return dx*dx <= remaining;
    double reach = sqrt(remaining);
    x->lo = fmax(x->lo, dx - reach);
    x->hi = fmin(x->hi, dx + reach);
    return x->lo <= x->hi;
}

static int fit(const IVGetupScene *s, const IVGetupClip *clip, Range x,
               float *shift, float *mean_square) {
    const IVGetupPose *anchor[IVG_BONES] = {0};
    double sum = 0, weight = 0;
    for (unsigned i = 0; i < IVG_BONES; ++i) {
        IVGetupVec a = s->pose.bone[i], b = clip->poses->bone[i];
        if (!constrain(&x, b, a, s->max_entry_error)) return 0;
        if (s->pose.planted & (1u << i)) anchor[i] = &s->pose;
        double w = (i == IVG_PELVIS) ? 4 : 1;
        sum += w * ((double)a.x - b.x);
        weight += w;
    }
    for (unsigned t = 0; t < clip->count; ++t) {
        const IVGetupPose *pose = &clip->poses[t];
        for (unsigned i = 0; i < IVG_BONES; ++i) {
            if (!(pose->planted & (1u << i))) anchor[i] = NULL;
            else if (!anchor[i]) anchor[i] = pose;
            else if (!constrain(anchor[i] == &s->pose ? &x : NULL, pose->bone[i],
                                anchor[i]->bone[i], s->max_slide)) return 0;
        }
    }

    /* Minimise weighted mean squared entry error + squared root correction.
     * Clamp the analytical optimum and round towards the feasible interval. */
    float dx = (float)fmax(x.lo, fmin(x.hi, sum / (2 * weight)));
    if (dx < x.lo) dx = nextafterf(dx, INFINITY);
    if (dx > x.hi) dx = nextafterf(dx, -INFINITY);
    if (dx < x.lo || dx > x.hi) return 0;
    double error = 0;
    for (unsigned i = 0; i < IVG_BONES; ++i) {
        IVGetupVec a = s->pose.bone[i], b = clip->poses->bone[i];
        double ex = (double)b.x + dx - a.x, ey = (double)b.y - a.y, ez = (double)b.z - a.z;
        error += (i == IVG_PELVIS ? 4 : 1) * (ex*ex + ey*ey + ez*ez);
    }
    error = error / weight + (double)dx * dx;
    if (error > FLT_MAX) return 0;
    *shift = dx;
    *mean_square = (float)error;
    return 1;
}

IVGetupChoice iv_getup_choose(const IVGetupScene *s, const IVGetupChoice *previous) {
    IVGetupChoice stock = {.clip = s ? s->stock : 0};
    Range fixed = {0, 0};
    if (!valid_scene(s) || !clear_pose(s, &s->pose, &fixed)) return stock;
    IVGetupEntry entries[MAX_CLIPS] = {0};
    float shifts[MAX_CLIPS];
    for (unsigned i = 0; i < s->clip_count; ++i) {
        const IVGetupClip *clip = &s->clips[i];
        Range x = {clip->min_shift_x, clip->max_shift_x};
        if (!clip->poses || !clip->count || clip->count > MAX_POSES ||
            !isfinite(x.lo) || !isfinite(x.hi) || x.lo > x.hi ||
            (i == s->stock && (x.lo > 0 || x.hi < 0))) return stock;
        unsigned planted = 0;
        int clear = 1;
        for (unsigned t = 0; t < clip->count; ++t) {
            const IVGetupPose *pose = &clip->poses[t];
            if (!valid_pose(pose)) return stock;
            planted |= pose->planted;
            if (clear) clear = clear_pose(s, pose, &x);
        }
        if (!planted) return stock;
        if (!clear) continue;
        if (i == s->stock && x.lo <= 0 && x.hi >= 0) return stock;
        entries[i].clear = fit(s, clip, x, &shifts[i], &entries[i].error);
    }
    /* Revalidate even the previous winner. Only break near ties on
     * consecutive simulation steps of the same selection. */
    unsigned preferred = s->clip_count;
    if (previous && previous->changed && previous->generation == s->generation &&
        s->tick - previous->tick <= 1u) preferred = previous->clip;
    unsigned best = best_entry(entries, s->clip_count, INFINITY, preferred, 0.1 * s->max_slide);
    if (best == s->clip_count) return stock;
    return (IVGetupChoice){s->generation, s->tick, best, shifts[best], 1};
}
