/* Run the native material path on the real shader and device mirrors. */
#include "../../runtime/d3d9_bridge/d3d9_shim.c"
#include <assert.h>

extern void gta4_native_grc_effect_apply_pass(CPU *);
extern void gta4_rage_bump_sampler_shadow_epoch(void);

static _Alignas(64) uint8_t memory[0x2500000];
uint8_t *g_gta4_mem_base = memory;
static CPU cpu;
enum {
    DEV = 0x1000, VT = 0x2000, WRAPPER = 0x0226c2b8, WRAP_VT = 0x3000,
    PASS = 0x4000, VS = 0x5000, PS = 0x5100, VAR = 0x5200, DESC = 0x5300,
    SRC = 0x6004, TEX = 0x7000, TEX_VT = 0x7100, PAIRS = 0x8000, STACK = 0xa000,
    BANK = 0x024dbc70, DEFAULTS = 0x019fb3b8, TYPES = 0x019fb3ec, SHADOW = 0x02182de8
};
static unsigned calls, fallback, texture, bump, mutate, fail, set, last;

static uint32_t bind(uint32_t dev, uint32_t stage, uint32_t tex) {
    assert(dev == DEV && !stage);
    ++set;
    last = tex;
    return fail ? 0x80004005u : 0;
}

static const gta4_d3d9_backend_ops_t ops = {.dev_set_texture = bind};

void gta4_dispatch_ic_slow(CPU *c, uint32_t target, gta4_ic_slot_t *slot) {
    (void)slot;
    uint32_t sp = c->esp;
    if (target == 4) {
        assert(rd32(sp) == 0x00dc7d60 && rd32(sp + 4) == WRAPPER && !rd32(sp + 8));
        uint32_t type = rd32(sp + 12);
        assert(type >= 1 && type <= 12 && rd32(sp + 16) == rd32(BANK + (type - 1) * 4));
        fallback |= 1u << (type - 1);
        // An earlier device callback can both repair and invalidate later words.
        if (mutate && type == 1) {
            wr32(BANK + 4, rd32(DEFAULTS + 4));
            wr32(BANK + 44, 0x7fffffffu);
        }
        c->esp += 20;
        return;
    }
    assert(c->ecx == TEX && target == calls % 3 + 1);
    static const uint32_t ret[] = {0, 0x00dc7c6b, 0x00dc7c7e, 0x00dc7d29};
    assert(rd32(sp) == ret[target]);
    ++calls;
    if (target == 2) c->eax = texture;
    if (target == 3) {
        if (bump) gta4_rage_bump_sampler_shadow_epoch();
        c->eax = 0x12340055;
        // Force sampler fallback only, then let run() reset this flag.
        wr32(WRAPPER + 0x11b4, 1);
    }
    c->esp += 4;
}

static void init(void) {
    g_be = &ops;
    claim_sc_render_thread();
    g_vtbl_device = VT;
    wr32(DEV, VT);
    wr32(WRAPPER, WRAP_VT);
    wr32(WRAPPER + 0x11ac, DEV);
    wr32(WRAP_VT + 0x114, 4);
    wr32(0x0217d8d8, WRAPPER);
    wr32(TEX, TEX_VT);
    wr32(TEX_VT + 0x10, 1);
    wr32(TEX_VT + 0x48, 2);
    wr32(TEX_VT + 0x40, 3);
    for (unsigned i = 0; i < 12; ++i) {
        wr32(DEFAULTS + 4 * i, i + 99);
        wr32(TYPES + 4 * i, i + 1);
    }
    // One PS constant, then the texture. VS is empty. The shader handles
    // are already current, but all parameters and callbacks remain live.
    wr32(STACK + 4, VS); wr32(VS, VS + 16);
    wr32(STACK + 8, PS); wr32(PS, PS + 16);
    wr32(STACK + 12, VAR); wr32(STACK + 16, DESC);
    wr32(PASS + 16, PAIRS); wr16(PASS + 20, 2);
    wr16(PAIRS, 0); wr16(PAIRS + 2, 0x101);
    wr32(PS + 20, PS + 32);
    wr16(PS + 34, 39);
    wr32(VAR, VAR + 32); wr32(VAR + 16, VAR + 64);
    wr32(VAR + 32, SRC); wr32(VAR + 36, TEX);
    wr8(VAR + 64, 1); wr8(0x019fb558, 1);
    wr32(DESC, DESC + 16);
    wr8(DESC + 16 + 48 + 2, 4);
    wr32(DESC + 16 + 48 + 24, DESC + 128);
    wr32(DESC + 128, 3); wr32(DESC + 132, 9);
    wr32(DESC + 136, 3); wr32(DESC + 140, 11);
    texture = 0x10000;
}

static void run(unsigned expected) {
    cpu.ecx = PASS;
    cpu.esp = STACK;
    wr32(WRAPPER + 0x11b4, 0);
    fallback = 0;
    unsigned prior = calls;
    gta4_native_grc_effect_apply_pass(&cpu);
    assert(cpu.esp == STACK + 20 && rd32(STACK - 16) == 0x00dc7456);
    assert(rd32(STACK - 12) == PS + 16 && rd32(STACK - 8) == VAR && rd32(STACK - 4) == DESC);
    assert(fallback == expected && calls == prior + 3);
    assert(rd32(BANK + 12) == 11 && rd32(BANK + 40) == 0x55);
}

int main(void) {
    init();
    run(0xfff);
    assert(set == 1 && last == texture);
    // A hit in either constant mirror alone cannot remove the other write.
    g_cc.ps_valid_f[0] = 0;
    g_cc.ps_dirty_f[0] = 0;
    run(0);
    assert(g_cc.ps_dirty_f[0] == (1ull << 39));
    wr32(SHADOW + 39 * 16, 0x80000000u);
    g_cc.ps_dirty_f[0] = 0;
    run(0);
    assert(!g_cc.ps_dirty_f[0] && rd32(SHADOW + 39 * 16) == 0);
    wr32(SRC, 0x80000000u);
    wr32(SRC + 12, 0x7fc01234u);
    texture += 16;
    fail = 1;
    run(0);
    fail = 0;
    run(0);
    assert(set == 3 && last == texture);
    assert(!memcmp(g_cc.ps_f[39], GTA4_PTR(SRC), 16));
    assert(!memcmp(GTA4_PTR(SHADOW + 39 * 16), GTA4_PTR(SRC), 16));
    for (unsigned i = 0; i < 12; ++i) {
        wr32(BANK + i * 4, rd32(BANK + i * 4) ^ 1);
        run(1u << i);
    }
    mutate = 1;
    wr32(BANK, 0);
    wr32(BANK + 4, 0);
    run(0x801);
    mutate = 0;
    bump = 1;
    run(0xfff);
    bump = 0;
    run(0);
    wr8(VAR + 64, 2);
    wr32(SRC + 16, 123);
    run(0);
    assert(rd32(SHADOW + 40 * 16) == 123 && !memcmp(g_cc.ps_f[40], GTA4_PTR(SRC + 16), 16));
    wr16(PS + 34, 223);
    wr32(SHADOW + 224 * 16, 456);
    run(0);
    assert(rd32(SHADOW + 224 * 16) == 456 && rd32(SHADOW + 223 * 16) == 0x80000000u);
    // VS must publish to its own bank. A null texture still unbinds s0,
    // without texture callbacks or changing the sampler cache.
    wr8(VAR + 64, 1);
    wr32(PASS + 4, PAIRS); wr16(PASS + 8, 1);
    wr32(VS + 20, VS + 32); wr16(VS + 34, 255);
    wr32(VAR + 36, 0);
    wr32(BANK, 0xabc);
    unsigned prior = calls;
    cpu.ecx = PASS;
    cpu.esp = STACK;
    wr32(WRAPPER + 0x11b4, 0);
    gta4_native_grc_effect_apply_pass(&cpu);
    assert(cpu.esp == STACK + 20 && calls == prior && last == 0 && rd32(BANK) == 0xabc);
    assert(!memcmp(g_cc.vs_f[255], GTA4_PTR(SRC), 16));
    assert(!memcmp(GTA4_PTR(0x02183de8 + 255 * 16), GTA4_PTR(SRC), 16));
    return 0;
}
