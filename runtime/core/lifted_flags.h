#ifndef GTA4_LIFTED_FLAGS_H
#define GTA4_LIFTED_FLAGS_H

#include "cpu.h"

/* Flag fields remain independent SSA values. Keep a pending arithmetic
 * result for PF, including across jumps. A direct PF assignment replaces
 * that result. Bit 32 distinguishes a result from a raw CPU field. */
typedef struct {
    uint32_t cf, zf, sf, of, af, df;
    uint64_t pf;
} gta4_flags;

static inline gta4_flags gta4_get_flags(const CPU *c) {
    return (gta4_flags){c->cf, c->zf, c->sf, c->of, c->af, c->df, c->pf};
}
static inline uint32_t gta4_get_pf(gta4_flags f) {
    return f.pf >> 32 ? parity8((uint8_t)f.pf) : (uint32_t)f.pf;
}
static inline void gta4_put_flags(CPU *c, gta4_flags f) {
    c->cf = f.cf; c->zf = f.zf; c->sf = f.sf; c->of = f.of;
    c->af = f.af; c->df = f.df; c->pf = gta4_get_pf(f);
}

/* Mirror the exact partial writes selected by EFLAGS liveness in cpu.h.
 * The mask and operation are compile-time constants at every call. */
enum {
    GF_C = 1, GF_Z = 2, GF_S = 4, GF_O = 8, GF_PA = 16,
    GF_CZ = GF_C | GF_Z, GF_FAST = GF_CZ | GF_S | GF_O,
    GF_ALL = GF_FAST | GF_PA
};
static inline uint32_t gta4_flag_arith(gta4_flags *f, int subtract, int mask,
                                       uint32_t a, uint32_t b, int sz) {
    uint32_t m = mask_sz(sz), s = sign_sz(sz);
    a &= m; b &= m;
    uint32_t r = (subtract ? a - b : a + b) & m;
    if (mask & GF_C) f->cf = subtract ? a < b : r < a;
    if (mask & GF_Z) f->zf = r == 0;
    if (mask & GF_S) f->sf = (r & s) != 0;
    if (mask & GF_O) f->of = (((subtract ? a ^ b : ~(a ^ b)) & (a ^ r)) & s) != 0;
    if (mask & GF_PA) {
        f->pf = (UINT64_C(1) << 32) | r;
        f->af = ((a ^ b ^ r) & 16) != 0;
    }
    return r;
}
static inline uint32_t gta4_flag_step(gta4_flags *f, int subtract, int mask, uint32_t a, int sz) {
    return gta4_flag_arith(f, subtract, mask & ~GF_C, a, 1, sz);
}
static inline uint32_t gta4_flag_logic(gta4_flags *f, int mask, uint32_t r, int sz) {
    r &= mask_sz(sz);
    if (mask & GF_C) f->cf = 0;
    f->zf = r == 0;
    if (mask & GF_S) f->sf = (r & sign_sz(sz)) != 0;
    if (mask & GF_O) f->of = 0;
    if (mask & GF_PA) f->pf = (UINT64_C(1) << 32) | r;
    return r;
}
static inline void gta4_local_sse_compare(gta4_flags *f, double a, double b) {
    f->af = f->sf = f->of = 0;
    f->pf = a != a || b != b;
    f->cf = !(a >= b);
    f->zf = a == b || f->pf;
}
#endif
