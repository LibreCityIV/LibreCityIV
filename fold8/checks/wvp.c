/* Compare the paired WVP update to the original two calls on the real shim. */
#include "../../runtime/d3d9_bridge/d3d9_shim.c"
#include <assert.h>

static _Alignas(16) uint8_t memory[4096];
uint8_t *g_gta4_mem_base = memory;
static uint32_t seed = 0x5ca218;

static uint32_t next_bits(void) {
    seed ^= seed << 13;
    seed ^= seed >> 17;
    seed ^= seed << 5;
    return seed;
}

static void fill(void *p, size_t bytes) {
    for (size_t i = 0; i < bytes; i += 4) {
        uint32_t bits = next_bits();
        memcpy((uint8_t *)p + i, &bits, sizeof(bits));
    }
}

static void compare(const float *src) {
    gta4_shader_const_cache_t before = g_cc;
    g_stat_const_writes = 100;
    g_stat_const_skipped = 42;
    assert(gta4_d3d9_try_fast_set_const_f(0, 4, 0, src, 16));
    assert(gta4_d3d9_try_fast_set_const_f(1, 4, 0, src, 16));
    gta4_shader_const_cache_t expected = g_cc;
    uint64_t writes = g_stat_const_writes, hits = g_stat_const_skipped;

    g_cc = before;
    g_stat_const_writes = 100;
    g_stat_const_skipped = 42;
    assert(gta4_d3d9_try_fast_set_wvp(4, src));
    assert(!memcmp(&g_cc, &expected, sizeof(g_cc)));
    assert(g_stat_const_writes == writes && g_stat_const_skipped == hits);
}

int main(void) {
    g_vtbl_device = 64;
    wr32(4, g_vtbl_device);
    claim_sc_render_thread();
    float *src = (float *)(memory + 260);

    // VS c8 is invalid but has matching bytes. Only PS c3 contains -0.
    g_cc.vs_valid_f[0] = 0xfeff;
    g_cc.ps_valid_f[0] = 0xffff;
    g_cc.ps_f[3][0] = -0.0f;
    g_cc.ps_dirty_f[0] = 1u << 7;
    compare(src);
    assert(g_cc.vs_dirty_f[0] == (1u << 8));
    assert(g_cc.ps_dirty_f[0] == ((1u << 7) | (1u << 3)));
    assert(g_stat_const_skipped == 42 + 30);

    for (int k = 0; k < 20000; ++k) {
        fill(&g_cc, sizeof(g_cc));
        fill(src, 256);
        for (int j = 0; j < 16; ++j) {
            if (next_bits() & 1) memcpy(g_cc.vs_f[j], src + 4 * j, 16);
            if (next_bits() & 1) memcpy(g_cc.ps_f[j], src + 4 * j, 16);
        }
        compare(src);
    }

    gta4_shader_const_cache_t saved = g_cc;
    uint64_t writes = g_stat_const_writes, hits = g_stat_const_skipped;
    assert(!gta4_d3d9_try_fast_set_wvp(4, &g_cc.vs_f[0][0]));
    assert(!gta4_d3d9_try_fast_set_wvp(4, &g_cc.ps_f[2][0]));
    assert(!gta4_d3d9_try_fast_set_wvp(8, src));
    g_sb_rec.active = 1;
    g_sb_rec.dev_va = 4;
    assert(!gta4_d3d9_try_fast_set_wvp(4, src));
    g_sb_rec.fallback = 1;
    g_sc.in_sb_recording = 1;
    assert(!gta4_d3d9_try_fast_set_wvp(4, src));
    g_sc.in_sb_recording = 0;
    g_render_thread_tid = get_sc_tid() + 1;
    assert(!gta4_d3d9_try_fast_set_wvp(4, src));
    assert(!memcmp(&g_cc, &saved, sizeof(g_cc)));
    assert(g_stat_const_writes == writes && g_stat_const_skipped == hits);
    puts("PASS paired WVP, independent masks, exact counts and untouched fallback");
}
