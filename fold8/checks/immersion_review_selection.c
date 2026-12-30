/* Host-only test. Real CPU layout, synthetic CE streaming table and archive names. */
#include <assert.h>
#include <stdio.h>
#include <stdarg.h>
#include <stdlib.h>
#include "../../runtime/core/mem.h"

uint8_t *g_gta4_mem_base;
uint32_t g_image_delta;
static unsigned calls, queries, lines;
static uint32_t result, limit = 72;
static char log_line[512];

static int capture(FILE *stream, const char *format, ...) {
    assert(stream == stderr);
    ++lines;
    va_list ap;
    va_start(ap, format);
    int n = vsnprintf(log_line, sizeof(log_line), format, ap);
    va_end(ap);
    assert(n > 0 && n < (int)sizeof(log_line));
    assert(!strstr(log_line, "private"));
    return n;
}
#define fprintf capture
#include "../../runtime/win32/fold_mod_selection.h"
#undef fprintf

enum { STACK = 0x10000, LEAF = 0x11000, ROWS = 0x12000, ROW = ROWS+24 };

int gta4_mem_query(uint32_t addr, uint32_t *base, uint32_t *size, int *prot) {
    ++queries;
    assert(addr == ROW);
    *base = ROWS;
    *size = limit;
    *prot = GTA4_PROT_READ;
    return 1;
}

void __real_L_01425090(CPU *c) {
    assert(c->esp == STACK && rd32(STACK+4) == LEAF);
    ++calls;
    c->eax = result;
    c->ecx = 0;
    c->esp += 28;
}

static void invoke(const char *name, unsigned slot, unsigned id) {
    unsigned before = calls;
    CPU cpu = {0};
    cpu.ecx = GVA(0x019CE8D0u);
    cpu.esp = STACK;
    strcpy(GTA4_PTR(LEAF), name);
    wr32(STACK+4, LEAF);
    wr32(STACK+16, slot);
    result = id;
    __wrap_L_01425090(&cpu);
    assert(calls == before+1 && cpu.eax == id && !cpu.ecx && cpu.esp == STACK+28);
}

int main(int argc, char **argv) {
    g_image_delta = 0x10000;
    g_gta4_mem_base = calloc(1, 0x2000000);
    assert(g_gta4_mem_base);
    const char *target = "bm_police_booth.wft";
    assert(!setenv("FOLD_MOD_WATCH", argc > 1 ? argv[1] : target, 1));
    if (argc > 1) {
        invoke(target, 0, 1);
        gta4_win32_mod_selection_report();
        assert(!queries && !fold_selection.matches);
        assert(!*argv[1] ? lines == 0 : lines == 1 && strstr(log_line, "invalid"));
        return 0;
    }
    wr32(GVA(0x019CE8D0u), ROWS);
    wr32(GVA(0x019CE8D4u), 3);
    wr32(ROW+4, 17u<<8);
    wr32(ROW+8, (37123u<<2)|3u);
    char *image = GTA4_PTR(GVA(0x01C8B3C8u));
    strcpy(image, "update:/private/VariousFixes.img");
    for (unsigned i=0; i<10000; ++i) invoke("bm_police_booth.wtd", 0, 1);
    invoke("bm_police_booth.wftx", 0, 1);
    assert(lines == 1 && !queries);
    gta4_win32_mod_selection_report();
    assert(strstr(log_line, "unconfirmed matches=0"));
    invoke("BM_POLICE_BOOTH.WFT", 0, 1);
    assert(strstr(log_line, "state=accepted id=1 slot=0 bytes=37123 img=VariousFixes.img stream=3"));
    invoke(target, 2, 0xffff);
    assert(strstr(log_line, "rejected candidate=2") && queries == 1);
    for (unsigned i = 0; i < 4; ++i) {
        char expected[80];
        snprintf(expected, sizeof(expected), "bytes=37123 img=VariousFixes.img stream=%u", i);
        wr32(ROW+8, (37123u<<2)|i);
        gta4_win32_mod_selection_report();
        assert(strstr(log_line, "retained") && strstr(log_line, expected));
    }
    wr32(ROW+8, (37124u<<2)|1u);
    gta4_win32_mod_selection_report();
    assert(strstr(log_line, "changed") && strstr(log_line, "stream=1"));
    wr32(ROW+8, (37123u<<2)|1u);
    strcpy(image, "private\\another.img");
    gta4_win32_mod_selection_report();
    assert(strstr(log_line, "changed") && strstr(log_line, "another.img"));
    wr32(ROW+4, 255);
    gta4_win32_mod_selection_report();
    assert(strstr(log_line, "unknown"));
    wr32(ROW+4, 0);
    invoke(target, 2, 1);
    assert(strstr(log_line, "unknown"));
    gta4_win32_mod_selection_report();
    assert(strstr(log_line, "unconfirmed"));
    invoke(target, 0, 3);
    assert(strstr(log_line, "unknown"));
    limit = 47;
    invoke(target, 0, 1);
    assert(strstr(log_line, "unknown"));
    limit = 72;
    memset(image, 'A', 128);
    invoke(target, 0, 1);
    assert(strstr(log_line, "unknown"));
    free(g_gta4_mem_base);
    puts("IV member watch: exact name, slot zero, reject, reuse and bounds OK");
}
