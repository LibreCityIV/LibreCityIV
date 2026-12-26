/*
 * runtime/native_overrides/native_overrides.h
 *
 * Native C/C++ NEON/SIMD hot-path overrides for LibreCity IV:
 *   1. zlib-ng NEON/ARMv8-CRC32 zero-copy bridge (0x38-byte guest z_stream)
 *   2. CRT string & sort overrides (strlen, strcmp, qsort)
 *   3. RAGE atStringHash (0x00D9BA60), Matrix34/44, skinning, 6-plane frustum
 *      culling, and Bullet narrowphase / inverse-sqrt / AABB helpers
 */
#ifndef GTA4_NATIVE_OVERRIDES_H
#define GTA4_NATIVE_OVERRIDES_H

#include <stddef.h>
#include <stdint.h>
#include "../core/cpu.h"

#ifdef __cplusplus
extern "C" {
#endif

/* ---- Master dispatcher override registration (declared in dispatch.h) ---- */
void gta4_register_native_overrides(void);

/* ---- Direct-callable lifted function overrides ---- */
void gta4_crt_strlen_override(CPU *c);
void gta4_crt_strcmp_override(CPU *c);
void gta4_crt_qsort_override(CPU *c);

/*
 * Note: gta4_lift.py maps 0x010086C0/6E0/8A0/9B0 to gta4_native_inflate*
 * (strong symbols overriding the weak fallbacks in gta4_lifted_table.c), while
 * RAGE's asset decompression inflate* lives at 0x00DAA380/540/DABA40. Both
 * sets are backed by zlib-ng and registered in gta4_register_native_overrides().
 */
void gta4_native_inflateInit_(CPU *c);
void gta4_native_inflateInit2_(CPU *c);
void gta4_native_inflateEnd(CPU *c);
void gta4_native_inflate(CPU *c);

void gta4_native_real_inflateReset(CPU *c);
void gta4_native_real_inflateInit2_(CPU *c);
void gta4_native_real_inflate(CPU *c);
void gta4_native_real_inflateEnd(CPU *c);

void gta4_native_atStringHash(CPU *c);
void gta4_native_Matrix34_Set(CPU *c);
void gta4_native_Matrix34_Transform(CPU *c);
void gta4_native_Matrix34_Dot(CPU *c);
void gta4_native_Matrix34_FromQuat(CPU *c);
void gta4_native_Quat_Slerp(CPU *c);
void gta4_native_quat_unpack_comp(CPU *c);
void gta4_native_quat_unpack_1010102(CPU *c);
void gta4_native_lut_lerp4(CPU *c);
void gta4_native_grc_set_vs_const_f(CPU *c);
void gta4_native_grc_set_ps_const_f(CPU *c);
void gta4_native_grc_push_vs_const_f(CPU *c);
void gta4_native_grc_push_ps_const_f(CPU *c);
void gta4_native_libm_sse2_pow(CPU *c);
void gta4_native_rage_rsqrt_fpu(CPU *c);
void gta4_native_grc_frustum_cull_sphere(CPU *c);
void gta4_native_rage_wave_accum(CPU *c);
void gta4_native_ped_bone_xform_15(CPU *c);
void gta4_native_ped_bone_xform_10(CPU *c);
void gta4_native_grc_set_render_state(CPU *c);
void gta4_native_cr_anim_blend_add(CPU *c);
void gta4_native_cr_anim_blend_avg(CPU *c);
void gta4_native_cr_anim_blend_max(CPU *c);
void gta4_native_Matrix44_Multiply(CPU *c);
void gta4_native_grc_set_wvp_consts(CPU *c);
void gta4_native_grc_set_texture_and_samplers(CPU *c);
void gta4_native_grc_effect_set_vs(CPU *c);
void gta4_native_grc_effect_set_ps(CPU *c);
void gta4_native_grc_effect_apply_pass(CPU *c);
void gta4_native_grc_replay_cmdbuf_single(CPU *c);
void gta4_native_grc_replay_cmdbuf_multi(CPU *c);

/* ---- 1. Direct zlib-ng C helpers ---- */
int gta4_zlib_inflate_mem(const void *src, size_t src_len,
                          void *dst, size_t dst_cap, size_t *out_len,
                          int window_bits);
int gta4_zlib_deflate_mem(const void *src, size_t src_len,
                          void *dst, size_t dst_cap, size_t *out_len,
                          int level, int window_bits);
uint32_t gta4_zlib_crc32(uint32_t crc, const void *buf, size_t len);
uint32_t gta4_zlib_adler32(uint32_t adler, const void *buf, size_t len);

/* Guest 0x38-byte z_stream direct C test helpers */
int gta4_zlib_guest_inflate_init2(uint32_t strm_va, int window_bits);
int gta4_zlib_guest_inflate(uint32_t strm_va, int flush);
int gta4_zlib_guest_inflate_end(uint32_t strm_va);

/* ---- 2. Direct CRT helpers ---- */
size_t gta4_fast_strlen(const char *s);
int    gta4_fast_strcmp(const char *a, const char *b);
void   gta4_fast_qsort_guest(CPU *c, uint32_t base_va, uint32_t nmemb,
                             uint32_t size, uint32_t cmp_va);

/* ---- 3. RAGE Hash, Math, Skinning, Culling & Bullet C/NEON APIs ---- */
typedef struct GTA4_ALIGN16 {
    float m[4][4]; /* Row-major: rows 0..2 = basis/axes, row 3 = translation (Matrix34/44) */
} gta4_mat44_t;

typedef struct GTA4_ALIGN16 {
    float a[4]; /* Right / X axis (xyz, pad w) */
    float b[4]; /* Up / Y axis (xyz, pad w) */
    float c[4]; /* Forward / Z axis (xyz, pad w) */
    float d[4]; /* Translation / Pos (xyz, pad w) */
} gta4_mat34_t;

typedef struct GTA4_ALIGN16 {
    float x, y, z, w;
} gta4_vec4_t;

typedef struct GTA4_ALIGN16 {
    float min_xyz[4];
    float max_xyz[4];
} gta4_aabb_t;

typedef struct GTA4_ALIGN16 {
    float planes[6][4]; /* nx, ny, nz, d; inside iff dot(n, p) + d >= 0 */
} gta4_frustum_t;

uint32_t gta4_at_string_hash(const char *str, uint32_t init_hash);

void gta4_mat34_set(gta4_mat34_t *dst, const gta4_mat34_t *src);
void gta4_mat34_transform_vec3(const gta4_mat34_t *m, const float in_xyz[3], float out_xyz[3]);
void gta4_mat34_mul(gta4_mat34_t *out, const gta4_mat34_t *lhs, const gta4_mat34_t *rhs);
void gta4_mat44_mul(gta4_mat44_t *out, const gta4_mat44_t *lhs, const gta4_mat44_t *rhs);
void gta4_mat34_skin_palette_batch(const gta4_mat34_t *palette,
                                   const uint8_t (*indices)[4],
                                   const float (*weights)[4],
                                   const float *in_pos3,
                                   float *out_pos3,
                                   uint32_t vertex_count);
void gta4_quat_slerp_batch(const gta4_vec4_t *q0, const gta4_vec4_t *q1,
                           float t, gta4_vec4_t *out, uint32_t count);

int  gta4_frustum_cull_aabb(const gta4_frustum_t *frustum, const gta4_aabb_t *aabb);
void gta4_frustum_cull_aabb_batch(const gta4_frustum_t *frustum,
                                  const gta4_aabb_t *aabbs,
                                  uint8_t *out_visible,
                                  uint32_t count);
int  gta4_frustum_cull_sphere(const gta4_frustum_t *frustum,
                              const float center_xyz[3], float radius);

void gta4_bullet_rsqrt_batch(const float *in_vals, float *out_vals, uint32_t count);
void gta4_bullet_aabb_overlap_batch(const gta4_aabb_t *query,
                                    const gta4_aabb_t *candidates,
                                    uint8_t *out_overlap,
                                    uint32_t count);
void gta4_bullet_integrate_bodies(gta4_vec4_t *pos, gta4_vec4_t *vel,
                                  const gta4_vec4_t *accel, float dt,
                                  float linear_damping, uint32_t count);

#ifdef __cplusplus
}
#endif

#endif /* GTA4_NATIVE_OVERRIDES_H */
