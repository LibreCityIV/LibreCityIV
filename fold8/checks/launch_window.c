/* Host-only message pump. Optionally run four locally generated CE functions. */
#define GTA4_FOLD8_CE 1
#include "../../runtime/win32/user32_gdi32_shim.c"
#include <assert.h>
#include <stdlib.h>

static CPU cpu;
static uint8_t memory[GTA4_IMAGE_MAX_END];
uint8_t *g_gta4_mem_base = memory;
static uint32_t closed_hwnd;
enum { CLASS = 0x1000, MESSAGE = 0x2000, HANDLER = 0x3000, STACK = 0xff00 };

uint64_t gta4_monotonic_ms(void) { return 100; }
int gta4_win32_is_app_paused(void) { return 0; }
int gta4_win32_is_shutting_down(void) { return 0; }
size_t gta4_read_cstr(uint32_t va, char *out, size_t cap) {
    /* This fixture uses the default class name. */
    (void)va;
    (void)out;
    (void)cap;
    abort();
}

#ifdef PROBE_CE_WINDOW
#include "../../runtime/core/lifted_registers.h"
#include "../../runtime/core/lifted_flags.h"
/* Paths outside WM_CLOSE must not run with these synthetic globals. */
void L_00D94220(CPU *c) { (void)c; abort(); }
void L_00DAF300(CPU *c) { (void)c; abort(); }
void L_00DAF320(CPU *c) { (void)c; abort(); }
#include "generated_window.h"

void gta4_dispatch_ic_slow(CPU *c, uint32_t target, gta4_ic_slot_t *slot) {
    (void)slot;
    switch (target) {
        case 11: u32_PeekMessageA(c); break;
        case 12: u32_TranslateMessage(c); break;
        case 13: u32_DispatchMessageA(c); break;
        default: abort();
    }
}
#endif

void dispatch(CPU *c, uint32_t va) {
    assert(va == HANDLER && GTA4_ARG(c, 1) == 0x10 && !closed_hwnd);
    assert(!GTA4_ARG(c, 2) && !GTA4_ARG(c, 3));
    closed_hwnd = GTA4_ARG(c, 0);
#ifdef PROBE_CE_WINDOW
    L_00DB0A40(c);
#else
    GTA4_RET_STDCALL(c, 4, 0);
#endif
}

static uint32_t call(void (*fn)(CPU *), const uint32_t *args, size_t n) {
    for (size_t i = n; i; --i) push32(&cpu, args[i - 1]);
    push32(&cpu, 0x0EFFFFFEu);
    fn(&cpu);
    assert(cpu.esp == STACK);
    return cpu.eax;
}

static uint32_t new_window(uint32_t parent) {
    const uint32_t args[12] = {[8] = parent};
    return call(u32_CreateWindowExA, args, 12);
}

static void reset(void) {
    gta4_user32_reset();
    cpu.esp = STACK;
    closed_hwnd = 0;
    wr32(CLASS + 4, HANDLER);
    assert(call(u32_RegisterClassA, (uint32_t[]){CLASS}, 1));
}

static int peek(int remove) {
    return call(u32_PeekMessageA, (uint32_t[]){MESSAGE, 0, 0, 0, remove}, 5);
}

static void pump(void) {
#ifdef PROBE_CE_WINDOW
    wr32(GVA(0x018033BC), 11);
    wr32(GVA(0x018033C8), 12);
    wr32(GVA(0x018033B0), 13);
    call(L_00DB0E90, NULL, 0);
    assert((call(L_012F7260, NULL, 0) & 255) == (closed_hwnd != 0));
    assert(!(call(L_012F7260, NULL, 0) & 255));
#else
    /* CE always translates and dispatches, including messages with hwnd=0. */
    while (peek(1)) {
        call(u32_TranslateMessage, (uint32_t[]){MESSAGE}, 1);
        call(u32_DispatchMessageA, (uint32_t[]){MESSAGE}, 1);
    }
#endif
}

int main(void) {
    reset();
    gta4_user32_request_close();
    assert(!peek(1));
    uint32_t first = new_window(0), second = new_window(0);
    assert(first && second && first != second);
    assert(peek(0) && peek(0) && rd32(MESSAGE) == second && rd32(MESSAGE + 4) == 0x10);
    pump();
    assert(closed_hwnd == second);

    reset();
    first = new_window(0);
    gta4_user32_enqueue_message(0, 0x12, 0, 0);
    pump();
    assert(!closed_hwnd);
    assert(new_window(first)); /* focus moves to a child */
    for (int i = 0; i < GTA4_MSG_QUEUE_CAP; ++i)
        gta4_user32_enqueue_message(0, 0x100, 0, 0);
    gta4_user32_request_close();
    gta4_user32_request_close();
    pump();
    assert(closed_hwnd == first);

    gta4_user32_request_close();
    reset();
    assert(new_window(0));
    assert(!peek(1) && !closed_hwnd);
#ifdef PROBE_CE_WINDOW
    puts("PASS: generated CE pump, WndProc and game close checks, WM_CLOSE accepted once");
#else
    puts("PASS: CE-style pump ignores unaddressed WM_QUIT, delivers one WM_CLOSE to a real window, resets for next launch");
#endif
}
