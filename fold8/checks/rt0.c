/* Host probe for the real D3D9 shim. Count calls reaching the backend. */
#include "../../runtime/d3d9_bridge/d3d9_shim.c"
#include <assert.h>

static uint8_t memory[4096];
uint8_t *g_gta4_mem_base = memory;
static unsigned binds[4], viewports, scissors;
static uint32_t result;

static uint32_t set_target(uint32_t dev, uint32_t idx, uint32_t surf) {
    assert(dev == 1 && idx < 4 && surf == 2 + idx);
    binds[idx]++;
    return result;
}

static uint32_t set_viewport(uint32_t dev, const void *vp) {
    assert(dev == 1 && ((const uint32_t *)vp)[2] == 256);
    viewports++;
    return GTA4_S_OK;
}

static uint32_t set_scissor(uint32_t dev, const void *rect) {
    assert(dev == 1 && ((const uint32_t *)rect)[2] == 128);
    scissors++;
    return GTA4_S_OK;
}

static uint32_t bind_target(uint32_t idx, uint32_t surf) {
    CPU cpu = { .esp = sizeof(memory) };
    push32(&cpu, surf);
    push32(&cpu, idx);
    push32(&cpu, 1);
    push32(&cpu, 0);
    dev_SetRenderTarget(&cpu);
    assert(cpu.esp == sizeof(memory));
    return cpu.eax;
}

static void set_regions(void) {
    const uint32_t viewport[6] = {0, 0, 256, 256, 0, 0x3f800000};
    const uint32_t scissor[4] = {0, 0, 128, 128};
    assert(d3d9_exec_set_viewport_host(1, viewport) == GTA4_S_OK);
    assert(d3d9_exec_set_scissor_rect_host(1, scissor) == GTA4_S_OK);
}

int main(void) {
    static const gta4_d3d9_backend_ops_t ops = {
        .dev_set_render_target = set_target,
        .dev_set_viewport_host = set_viewport,
        .dev_set_scissor_rect_host = set_scissor,
    };
    g_be = &ops;
    claim_sc_render_thread();
    assert(bind_target(0, 0) == GTA4_D3DERR_INVALIDCALL && !binds[0]);
    for (unsigned i = 0; i < 4; i++) assert(bind_target(i, i + 2) == GTA4_S_OK);
    set_regions();
    for (unsigned i = 1; i < 4; i++) {
        assert(bind_target(i, i + 2) == GTA4_S_OK && binds[i] == 1);
    }
    set_regions();
    assert(viewports == 1 && scissors == 1);
    assert(bind_target(0, 2) == GTA4_S_OK);
    set_regions();
#ifdef GTA4_FOLD8_CE
    assert(binds[0] == 2 && viewports == 2 && scissors == 2);
    assert(g_stat_rt0_repeats == 1 && g_stat_rt0_cached_rect == 1);
    result = GTA4_E_FAIL;
    assert(bind_target(0, 2) == GTA4_E_FAIL && binds[0] == 3);
    set_regions();
    assert(viewports == 2 && scissors == 2);
    puts("Fold8: repeated RT0 forwarded, regions restored, failed call preserved cache");
#else
    assert(binds[0] == 1 && viewports == 1 && scissors == 1);
    puts("Control: repeated RT0 skipped, cached regions retained");
#endif
}
