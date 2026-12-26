#include "ce_pose.h"
#include "../core/mem.h"

/* 015FE970 and 01601010 assign unit weight to these 14 joints. Include
 * the unweighted upper arm origins while the full skeleton is available.
 * The forearm and calf origins are the elbow and knee respectively. */
static const uint16_t tags[CE_POSE_COUNT] = {
    0x1a1, 0x4b5, 0x4b2, 0x4b3, 0x36a0, 0x36a1,
    0x4c2, 0x4c9, 0x4c3, 0x4d0, 0x1a3, 0x1a8,
    0x1a4, 0x1a9, 0x4c1, 0x4c8
};

enum { MATCH_COUNT = CE_POSE_L_SHOULDER, MAX_BONES = 90 };
typedef struct {
    uint8_t index[CE_POSE_COUNT], order[MATCH_COUNT];
    unsigned count;
} Layout;

static int readable(uint32_t addr, uint32_t size) {
    uint32_t base, length;
    int prot;
    return addr && gta4_mem_query(addr, &base, &length, &prot) == 1 &&
           (prot & GTA4_PROT_READ) && addr >= base && addr - base < length &&
           size <= length - (addr - base);
}

/* 01025030 associates the mask with its skeleton data. 00DFE870 looks
 * up a 16-bit index by tag. 01206D30 emits positive weights in bone-index
 * order, independent of tag order or the sequence of calls setting them. */
static int layout(uint32_t mask, uint32_t active, Layout *out) {
    if (!readable(mask, 0x18)) return 0;
    uint32_t data = rd32(mask + 0x14), weights = rd32(mask + 0x0c);
    if (!readable(data, 0x26)) return 0;
    if (active && active != data) {
        /* 015FF690 shares masks across matching skeleton signatures. */
        if (!readable(active, 0x26) || rd32(active + 0x16) != rd32(data + 0x16))
            return 0;
        data = active;
    }
    unsigned n = rd16(data + 0x14), pairs = rd16(data + 0x24);
    uint32_t table = rd32(data + 0x20);
    if ((n != 80 && n != 90) || rd16(mask + 0x10) != n ||
        !(rd32(data + 0x1c) & 2) || pairs < CE_POSE_COUNT ||
        !readable(weights, n * 4) || !readable(table, pairs * 4)) return 0;

    uint8_t slots[MAX_BONES] = {0};
    for (unsigned j = 0; j < CE_POSE_COUNT; ++j) {
        unsigned lo = 0, hi = pairs;
        while (lo < hi) {
            unsigned mid = lo + (hi - lo) / 2;
            if (rd16(table + mid*4) < tags[j]) lo = mid + 1;
            else hi = mid;
        }
        if (lo == pairs || rd16(table + lo*4) != tags[j] ||
            (lo + 1 < pairs && rd16(table + lo*4 + 4) == tags[j])) return 0;
        unsigned index = rd16(table + lo*4 + 2);
        if (index >= n || slots[index]) return 0;
        slots[index] = (uint8_t)(j + 1);
        out->index[j] = (uint8_t)index;
    }
    unsigned used = 0;
    for (unsigned i = 0; i < n; ++i) {
        int weighted = slots[i] && slots[i] <= MATCH_COUNT;
        if (rdf32(weights + i*4) != (float)weighted) return 0;
        if (weighted) out->order[used++] = slots[i];
    }
    out->count = n;
    return used == MATCH_COUNT;
}

int gta4_ce_pose_compatible(uint32_t first_mask, uint32_t second_mask) {
    Layout a, b;
    return layout(first_mask, 0, &a) && layout(second_mask, 0, &b) &&
           !memcmp(a.order, b.order, sizeof(a.order));
}

static IVGetupVec vec(uint32_t p) {
    return (IVGetupVec){rdf32(p), rdf32(p + 4), rdf32(p + 8)};
}

static int finite_vec(IVGetupVec v) {
    return isfinite(v.x) && isfinite(v.y) && isfinite(v.z);
}

static float dot(IVGetupVec a, IVGetupVec b) {
    return a.x*b.x + a.y*b.y + a.z*b.z;
}

static int rotation(IVGetupVec x, IVGetupVec y, IVGetupVec z) {
    const float tolerance = 0.001f;
    IVGetupVec cross = {x.y*y.z - x.z*y.y, x.z*y.x - x.x*y.z, x.x*y.y - x.y*y.x};
    return fabsf(dot(x,x) - 1) <= tolerance && fabsf(dot(y,y) - 1) <= tolerance &&
           fabsf(dot(z,z) - 1) <= tolerance && fabsf(dot(x,y)) <= tolerance &&
           fabsf(dot(y,z)) <= tolerance && fabsf(dot(z,x)) <= tolerance &&
           dot(cross,z) > 0;
}

int gta4_ce_pose_skeleton(uint32_t skel, uint32_t mask, CEPose *out) {
    if (!out || !readable(skel, 0x18)) return 0;
    uint32_t data = rd32(skel + 4), matrices = rd32(skel + 0x14);
    Layout map;
    if (!data || !layout(mask, data, &map) || !readable(matrices, map.count * 64))
        return 0;
    if (rd32(mask + 0x14) != data) {
        Layout cached;
        if (!layout(mask, 0, &cached) || memcmp(map.order, cached.order, sizeof(map.order)))
            return 0;
    }
    CEPose result;
    for (unsigned j = 0; j < CE_POSE_COUNT; ++j) {
        result.points[j] = vec(matrices + map.index[j]*64 + 0x30);
        if (!finite_vec(result.points[j])) return 0;
    }
    *out = result;
    return 1;
}

/* 01207430 emits the fitted clip-to-world basis (0120C400) and origin.
 * Matrix rows are the three basis vectors followed by the translation.
 * Ignore the padding lane of each row. */
int gta4_ce_pose_world(const CEPose *local, uint32_t matrix, CEPose *out) {
    if (!local || !out || !readable(matrix, 60)) return 0;
    IVGetupVec x = vec(matrix), y = vec(matrix + 16), z = vec(matrix + 32);
    IVGetupVec pos = vec(matrix + 48);
    if (!rotation(x, y, z) || !finite_vec(pos)) return 0;
    CEPose result;
    for (unsigned j = 0; j < CE_POSE_COUNT; ++j) {
        IVGetupVec p = local->points[j];
        result.points[j] = (IVGetupVec){
            p.x*x.x + p.y*y.x + p.z*z.x + pos.x,
            p.x*x.y + p.y*y.y + p.z*z.y + pos.y,
            p.x*x.z + p.y*y.z + p.z*z.z + pos.z
        };
        if (!finite_vec(result.points[j])) return 0;
    }
    *out = result;
    return 1;
}
