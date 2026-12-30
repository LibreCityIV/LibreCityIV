/* Real WVP entry, bridge, guest predispatch and flush. No game inputs. */
#include "d3d9_shim.c"
#include <assert.h>

static _Alignas(64) uint8_t memory[0x2300000];
uint8_t *g_gta4_mem_base = memory;
extern void gta4_native_grc_set_wvp_consts(CPU *);

enum { dev = 0x1000, wrap = 0x0226c2b8, table = 0x3000, sp = 0x5000, src = 0x8004 };
static unsigned pre, slow, batch;
static CPU cpu;

static void capture(int ps, uint32_t reg, const float *data, uint32_t n) {
    assert(!reg && n == 16 && !memcmp(data, memory + src, 256));
    assert(!ps ? batch == 0 : batch == 2);
    ++batch;
}

static void hud(const float *data) {
    assert(batch == 1 && !memcmp(data, memory + src, 64));
    ++batch;
}

static const gta4_d3d9_backend_ops_t ops = {.set_shader_const_f = capture, .sync_hud_ortho = hud};

void gta4_dispatch_ic_slow(CPU *c, uint32_t target, gta4_ic_slot_t *slot) {
    if (target == 0x99u) {
        assert(rd32(c->esp) == 0x00dc0cf9 && rd32(c->esp + 4) == 0x0226e9bc);
        ++pre;
        wr32(src, 0x80000000u);
        c->esp += 4;
        return;
    }
    assert(target == 0x41u + (slow & 1));
    assert(rd32(c->esp) == (target == 0x41 ? 0x00dc0d13 : 0x00dc0d26));
    assert(rd32(c->esp + 4) == rd32(0x0217d8d8) && !rd32(c->esp + 8));
    assert(rd32(c->esp + 12) == src && rd32(c->esp + 16) == 16);
    c->esp += 20;
    ++slow;
}

static void call(void) {
    cpu.esp = sp;
    cpu.ecx = src - 128;
    gta4_native_grc_set_wvp_consts(&cpu);
    assert(cpu.esp == sp + 4 && cpu.ecx == src - 128);
}

static void split(void) {
    memcpy(g_cc.vs_f, memory + src, 256);
    memset(g_cc.ps_f, 0x42, 256);
    *g_cc.vs_valid_f = *g_cc.ps_valid_f = 0xffff;
    *g_cc.vs_dirty_f = *g_cc.ps_dirty_f = 0;
    uint64_t writes = g_stat_const_writes, hits = g_stat_const_skipped;
    call();
    assert(g_stat_const_writes == writes + 32 && g_stat_const_skipped == hits + 16);
    assert(*g_cc.ps_dirty_f == 0xffff && !*g_cc.vs_dirty_f);
    assert(!memcmp(g_cc.vs_f, memory + src, 256) && !memcmp(g_cc.ps_f, memory + src, 256));
}

static void refusal(void) {
    uint64_t writes = g_stat_const_writes;
    wr32(0x0217d918, 1);
    call();
    wr32(0x0217d918, 0);
    wr32(wrap + 0x11b4, 1);
    call();
    wr32(wrap + 0x11b4, 0);
    assert(slow == 2 && !batch);
    g_sb_rec.active = g_sc.in_sb_recording = 1;
    g_sb_rec.dev_va = dev;
    call();
    assert(slow == 4 && !batch);
    g_sb_rec.fallback = 1;
    call();
    assert(slow == 4 && batch == 3);
    g_sb_rec.active = g_sc.in_sb_recording = g_sb_rec.fallback = 0;
    uint64_t owner = g_render_thread_tid;
    g_render_thread_tid = owner + 1;
    batch = 0;
    call();
    assert(slow == 4 && batch == 3 && writes == g_stat_const_writes);
    g_render_thread_tid = owner;
    batch = 0;
}

#include "../../runtime/win32/fold8_wvp_block_route.h"
extern void gta4_wvp_block_present(uint32_t frame);
static void *move(void *arg) {
    (void)arg;
    gta4_wvp_block_present(74);
    return NULL;
}
static void marker(int dir, const char *name) {
    int fd = openat(dir, "fold-wvp", O_WRONLY|O_CREAT|O_TRUNC|O_NOFOLLOW, 0600);
    assert(fd >= 0 && write(fd, name, strlen(name)) == (ssize_t)strlen(name) && !close(fd));
}
int main(int argc, char **argv) {
    assert(argc == 3);
    int dir = open(argv[1], O_RDONLY|O_DIRECTORY);
    assert(dir >= 0 && !fold_wvp_block_edge(dir, 1, 1));
    assert(!gta4_wvp_block_start(0) && !gta4_wvp_block_start(4));
    marker(dir, "");
    assert(!fold_wvp_block_edge(dir, 1, 0) && fold_wvp_block_edge(dir, 1, 1) == -1);
    marker(dir, "bad!");
    assert(fold_wvp_block_edge(dir, 1, 1) == -1);
    marker(dir, "sameX");
    assert(fold_wvp_block_edge(dir, 1, 1) == -1);
    marker(dir, "same");
    assert(!linkat(dir, "fold-wvp", dir, "hard", 0));
    assert(fold_wvp_block_edge(dir, 1, 1) == -1 && !unlinkat(dir, "hard", 0));
    assert(!symlinkat(".", dir, "fold-traces"));
    assert(fold_wvp_block_edge(dir, 1, 1) == -1 && !unlinkat(dir, "fold-traces", 0));
    g_be = &ops;
    g_vtbl_device = table;
    wr32(dev, table);
    wr32(wrap, table + 0x200);
    wr32(table + 0x378, 0x41);
    wr32(table + 0x3b4, 0x42);
    wr32(0x0217d8d8, wrap);
    wr32(wrap + 0x11ac, dev);
    claim_sc_render_thread();
    split();
    refusal();
    *g_cc.vs_valid_f = *g_cc.ps_valid_f = 0;
    wr32(0x0226e9bc, 1);
    wr32(0x0226e9c8, 0x99);
    call();
    wr32(0x0226e9bc, 0);
    assert(pre == 1 && rd32(src) == 0x80000000u);
    assert(!memcmp(memory + src, memory + 0x02183de8, 256));
    assert(!memcmp(memory + src, memory + 0x02182de8, 256));
    assert(!batch);
    gta4_flush_dirty_shader_consts();
    assert(batch == 3 && g_stat_const_flushes == 2);
    int valid = !strcmp(argv[2], "pair") || !strcmp(argv[2], "same") || !strcmp(argv[2], "flip");
    marker(dir, valid ? argv[2] : "pair");
    assert(fold_wvp_block_edge(dir, 1, 1) == 1 && !fold_wvp_block_edge(dir, 1, 1));
    assert(!gta4_wvp_block_start(3));
    gta4_wvp_block_present(73);
    if (!valid) {
        if (!strcmp(argv[2], "foreign")) {
            pthread_t t;
            assert(!pthread_create(&t, NULL, move, NULL) && !pthread_join(t, NULL));
        } else if (!strcmp(argv[2], "jump")) {
            gta4_wvp_block_present(75);
        } else assert(!strcmp(argv[2], "short"));
        assert(fold_wvp_block_edge(dir, 0, 1) == -1);
    } else {
        for (unsigned i = 0; i < 5328; ++i) {
            if (i == 2664) wr32(0x0217d8d8, dev);
            split();
            for (unsigned k = 0; k < 64; ++k) {
                if (k & 1) wr32(src + 12, i*64u+k);
                if (k == 9) *g_cc.ps_valid_f &= ~2ull;
                call();
            }
            assert(!memcmp(g_cc.vs_f, memory + src, 256) && !memcmp(g_cc.ps_f, memory + src, 256));
            if (i < 2664) {
                assert(!memcmp(memory + src, memory + 0x02183de8, 256));
                assert(!memcmp(memory + src, memory + 0x02182de8, 256));
            }
            gta4_wvp_block_present(i+74);
        }
        assert(fold_wvp_block_edge(dir, 0, 1) == 2);
    }
    assert(!fold_wvp_block_edge(dir, 0, 1));
    assert(fold_wvp_block_edge(dir, 1, 1) == -1 && !close(dir));
    split();
}
