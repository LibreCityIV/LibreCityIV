#ifndef GTA4_LIFTED_SSE_H
#define GTA4_LIFTED_SSE_H

#include "cpu.h"

/* Intel SDM vol. 1, 4.8.3.5. With masked invalid operations, SSE quiets
 * the first NaN in source order. Invalid arithmetic on non-NaNs produces
 * the negative indefinite. Arithmetic uses the host FP environment as in
 * cpu.h. This models result bits, not MXCSR exception flags or traps. */
static inline float gta4_sse_nan32(float a, float b) {
    uint32_t bits = 0xffc00000u;
    if (isnan(a)) memcpy(&bits, &a, sizeof(bits));
    else if (isnan(b)) memcpy(&bits, &b, sizeof(bits));
    bits |= 0x00400000u;
    float result;
    memcpy(&result, &bits, sizeof(result));
    return result;
}

static inline double gta4_sse_nan64(double a, double b) {
    uint64_t bits = UINT64_C(0xfff8000000000000);
    if (isnan(a)) memcpy(&bits, &a, sizeof(bits));
    else if (isnan(b)) memcpy(&bits, &b, sizeof(bits));
    bits |= UINT64_C(0x0008000000000000);
    double result;
    memcpy(&result, &bits, sizeof(result));
    return result;
}

/* On AArch64 Clang this gives one vector arithmetic operation and one
 * branch for the entire vector. Only the uncommon path inspects inputs. */
#if defined(__aarch64__) && defined(__clang__) && defined(GTA4_HAVE_SIMD_VEC)
#define GTA4_PACKED_RESULT(vec, lane, n, op)                      \
    r.vec = a.vec op b.vec;                                       \
    if (GTA4_LIKELY(!__builtin_reduce_or(r.vec != r.vec))) return r
#else
#define GTA4_PACKED_RESULT(vec, lane, n, op)                      \
    for (unsigned i = 0; i < (n); ++i) r.lane[i] = a.lane[i] op b.lane[i]
#endif

#define GTA4_SSE_ARITHMETIC(name, op)                             \
static inline float gta4_sse_##name##ss(float a, float b) {        \
    float r = a op b;                                              \
    return GTA4_UNLIKELY(isnan(r)) ? gta4_sse_nan32(a, b) : r;     \
}                                                                 \
static inline double gta4_sse_##name##sd(double a, double b) {     \
    double r = a op b;                                             \
    return GTA4_UNLIKELY(isnan(r)) ? gta4_sse_nan64(a, b) : r;     \
}                                                                 \
static inline XMM gta4_sse_##name##ps(XMM a, XMM b) {             \
    XMM r;                                                        \
    GTA4_PACKED_RESULT(v4f32, f32, 4, op);                         \
    for (unsigned i = 0; i < 4; ++i)                               \
        if (isnan(r.f32[i]))                                      \
            r.f32[i] = gta4_sse_nan32(a.f32[i], b.f32[i]);        \
    return r;                                                     \
}                                                                 \
static inline XMM gta4_sse_##name##pd(XMM a, XMM b) {             \
    XMM r;                                                        \
    GTA4_PACKED_RESULT(v2f64, f64, 2, op);                         \
    for (unsigned i = 0; i < 2; ++i)                               \
        if (isnan(r.f64[i]))                                      \
            r.f64[i] = gta4_sse_nan64(a.f64[i], b.f64[i]);        \
    return r;                                                     \
}

GTA4_SSE_ARITHMETIC(add, +)
GTA4_SSE_ARITHMETIC(sub, -)
GTA4_SSE_ARITHMETIC(mul, *)
GTA4_SSE_ARITHMETIC(div, /)

#undef GTA4_SSE_ARITHMETIC
#undef GTA4_PACKED_RESULT
#endif
