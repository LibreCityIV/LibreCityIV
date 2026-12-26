/* Use the real Present boundary and shutdown, with only external callbacks stubbed. */
#include "d3d9_shim.c"
#include <assert.h>

void gta4_d3d9_ctab_shutdown(void) {}
void gta4_d3d9_ctab_print_stats(void) {}
void gta4_rp6_shutdown(void) {}
void gta4_pgo_flush_profile(void) {}

static unsigned reports;
static void report(uint64_t work, int target) {
    (void)target;
    if (reports == 0 || reports == 2) assert(work == 0);
    ++reports;
}

static void frame(int valid) {
    uint32_t number, draws;
    uint64_t wall, cpu;
    d3d9_present_pre_hook(&number, &draws, &wall, &cpu);
    d3d9_present_post_hook(number, draws, wall, cpu, valid);
}

static void *other_thread(void *arg) {
    assert(!gta4_d3d9_is_render_thread());
    frame(1);
    assert(gta4_d3d9_is_render_thread());
    return arg;
}

static void check_matrix_writes(int ps) {
    claim_sc_render_thread();  /* As in BeginScene. Present alone does not own the mirror. */
    uint64_t *dirty = ps ? g_cc.ps_dirty_f : g_cc.vs_dirty_f;
    uint64_t *valid = ps ? g_cc.ps_valid_f : g_cc.vs_valid_f;
    float data[64 * 4] = {0}, out[64 * 4];
    uint32_t nan = 0x7fc00001u;
    memcpy(data + 60 * 4, &nan, sizeof(nan));
    gta4_d3d9_set_shader_const_f(ps, 64, data, 64);
    assert(dirty[1] == UINT64_MAX && valid[1] == UINT64_MAX);
    gta4_flush_dirty_shader_consts();

    uint64_t skipped = g_stat_const_skipped;
    ++nan;
    memcpy(data + 60 * 4, &nan, sizeof(nan));
    data[63 * 4 + 3] = -0.0f;
    valid[1] &= ~(1ull << 54);  /* Unchanged bytes in an invalid register. */
    gta4_d3d9_set_shader_const_f(ps, 112, data + 48 * 4, 16);
    gta4_d3d9_set_shader_const_f(ps, 112, data + 48 * 4, 16);
    assert(g_stat_const_skipped == skipped + 13 + 16);
    assert(dirty[1] == ((1ull << 54) | (1ull << 60) | (1ull << 63)));
    assert(valid[1] == UINT64_MAX);
    gta4_d3d9_get_shader_const_f(ps, 64, out, 64);
    assert(!memcmp(out, data, sizeof(data)));
}

int main(void) {
    unsetenv("GTA4_FRAME_STATS_CSV");
    unsetenv("DW8_FRAME_STATS_CSV");
    g_sched_hooks.on_frame_end = report;
    for (unsigned session = 0; session < 2; ++session) {
        reports = 0;
        assert(!gta4_d3d9_is_render_thread());
        frame(1);
        assert(gta4_d3d9_is_render_thread());
        check_matrix_writes(session);
        pthread_t next;
        assert(!pthread_create(&next, NULL, other_thread, NULL));
        /* Main can sample the count before the next Present finishes. */
        uint32_t observed = gta4_d3d9_get_frame_count();
        assert(observed == 1 || observed == 2);
        assert(!pthread_join(next, NULL));
        assert(gta4_d3d9_get_frame_count() == 2);
        assert(!gta4_d3d9_is_render_thread() && !g_cpu_frame_cnt);
        frame(0);  /* D3D_OK with a skipped backend must not change ADPF membership. */
        assert(reports == 2);
        frame(1);
        assert(reports == 3 && !g_cpu_frame_cnt);
        for (int i = 0; i < 30; ++i) record_cpu_frame_ns(23, 442, 44, 567, 0);
        assert(!g_bench_cpu_frame_cnt);
        record_cpu_frame_ns(23, 442, 44, 567, 1);
        assert(g_bench_cpu_frame_cnt == 1 && g_bench_pres_stall[0]);
        gta4_d3d9_shutdown();
        assert(gta4_d3d9_get_frame_count() == 0);
        assert(!gta4_d3d9_is_render_thread() && !g_bench_pres_stall);
    }
}
