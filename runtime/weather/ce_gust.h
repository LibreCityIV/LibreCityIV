#pragma once

#include "../core/mem.h"
#include "rain_gusts.h"

/* CE 1.2.0.59. The rain update owns a technique handle (015B6449,
 * 00FB9211). This is a one-based index. Leave the effect, its technique
 * table, the source emitters and the other particle systems untouched. */
enum { CE_RAIN_HEIGHT = 3, CE_RAIN_GUSTS = 4 };
enum { CE_GUST_OFF, CE_GUST_ON, CE_GUST_ZERO };
typedef struct {
    uint32_t update, effect, directory, techniques, stock_pass, gust_pass, pixels;
    int active;
} CeGust;
static CeGust ce_gust;

/* The lifted renderer will dereference the same live chain immediately
 * after this copy. Query page permissions on first use and pointer changes
 * only. Repeat the layout and handle checks on every use. */
static inline int ce_gust_span(uint32_t p, uint32_t bytes, int prot, uint32_t *seen) {
    if (!p || (p & 3u) || p > UINT32_MAX - bytes) return 0;
    if (*seen == p) return 1;
    uint32_t base, size;
    int flags;
    if (gta4_mem_query(p, &base, &size, &flags) != 1 || (flags & prot) != prot ||
        p < base || size < bytes || p - base > size - bytes) return 0;
    *seen = p;
    return 1;
}

/* CE 00DB2910 / 00FB9169 / 00DC741B. Require the two stock height-map
 * passes, including the pixel program and its parameter bindings. */
static inline int ce_gust_pass(uint32_t entry, uint32_t hash, uint32_t ps,
                               uint32_t *seen) {
    uint32_t pass = rd32(entry + 8);
    return rd32(entry) == hash && rd16(entry + 0xc) == 1 &&
           ce_gust_span(pass, 0x18, GTA4_PROT_READ, seen) &&
           rd32(pass) == 0 && rd32(pass + 0xc) == ps &&
           rd32(pass + 0x10) && rd16(pass + 0x14) == (ps == 3 ? 22 : 20);
}

static inline int ce_gust_ready(uint32_t update) {
    if (!ce_gust_span(update, 0x64, GTA4_PROT_RW, &ce_gust.update) ||
        rd32(update + 8) != CE_RAIN_HEIGHT ||
        !rd32(update + 0x38) || !rd32(update + 0x40) ||  /* collision and noise */
        !rd32(update + 0x5c) || !rd32(update + 0x60)) return 0;
    uint32_t effect = rd32(update + 0xc);
    if (!ce_gust_span(effect, 0x1c, GTA4_PROT_READ, &ce_gust.effect)) return 0;
    uint32_t directory = rd32(effect + 0x18);
    if (!ce_gust_span(directory, 0x20, GTA4_PROT_READ, &ce_gust.directory) ||
        rd16(directory + 4) != 10 || rd16(directory + 0x1c) != 10) return 0;
    uint32_t table = rd32(directory), pixels = rd32(directory + 0x18);
    return ce_gust_span(table, 0x40, GTA4_PROT_READ, &ce_gust.techniques) &&
           ce_gust_pass(table + 0x20, 0xf0196d24u, 2, &ce_gust.stock_pass) && /* drawHeightMap */
           ce_gust_pass(table + 0x30, 0x6a2f8c22u, 3, &ce_gust.gust_pass) && /* drawHeightMapGusts */
           ce_gust_span(pixels, 4 * 12, GTA4_PROT_READ, &ce_gust.pixels) &&
           rd32(pixels + 2 * 12 + 8) && rd32(pixels + 3 * 12 + 8);
}

static inline void ce_gust_restore(uint32_t update) {
    if (ce_gust.active && update == ce_gust.update &&
        rd32(update + 0xc) == ce_gust.effect && rd32(update + 8) == CE_RAIN_GUSTS)
        wr32(update + 8, CE_RAIN_HEIGHT);
    ce_gust.active = 0;
}

static inline void gta4_ce_gust_reset(void) {
    if (ce_gust.active && g_gta4_mem_base) {
        uint32_t update = rd32(GVA(0x02058E4Cu)), seen = 0;
        if (update == ce_gust.update && ce_gust_span(update, 0x64, GTA4_PROT_RW, &seen))
            ce_gust_restore(update);
    }
    ce_gust = (CeGust){0};
}

/* Only at 015B6EA6, after IV has refreshed all five fields (015B5E2E).
 * Also call for A, missions and disabled frames to release our handle. */
static inline int gta4_ce_gust(uint32_t working, uint32_t ms, int mode) {
    if (working != GVA(0x02058E90u) || (!mode && !ce_gust.active)) return 0;
    uint32_t update = rd32(GVA(0x02058E4Cu));
    ce_gust_restore(update);
    if (mode != CE_GUST_ON && mode != CE_GUST_ZERO) return 0;
    float gain = mode == CE_GUST_ZERO ? 0.f : gta4_gust_gain(ms);
    if (mode == CE_GUST_ON && !(gain > 0.f)) return 0;

    /* Avoid startup's accelerated simulation (00FBB157) and custom emitters.
     * The built-in 128 x 128 noise texture is at rain + 0x78 (00FBAE5D). */
    const uint32_t rain = working - 0x80;
    const float fall = -rdf32(working + 0x48);
    if (rd32(rain + 0x178) || !rd32(rain + 0x78) || !(fall >= 20.f && fall <= 45.f) ||
        !isfinite(rdf32(working + 0x40)) || !isfinite(rdf32(working + 0x44)) ||
        rdf32(working + 0xa0) || rdf32(working + 0xa4) ||
        rdf32(working + 0xb0) || rdf32(working + 0xb4) || rdf32(working + 0xb8) ||
        !ce_gust_ready(update)) return 0;

    /* Slot 3 samples world XZ after height collision and integrates signed
     * noise * c84 * dt into velocity. Two metres per noise texel. CE takes
     * BOTH reciprocals even in the forced zero-amplitude control. */
    wrf32(working + 0xa0, 256.f);
    wrf32(working + 0xa4, 256.f);
    wrf32(working + 0xb0, 46.f * gain);
    wrf32(working + 0xb4, 32.f * gain);
    wr32(update + 8, CE_RAIN_GUSTS);
    ce_gust.active = 1;
    return CE_RAIN_GUSTS;
}
