/* CE startup with observed import registrars, real native overrides and real
 * composition/wiring.c. No loader, guest execution or platform libraries. */
#include "composition/registry.h"
#include "core/dispatch.h"
#include "core/mem.h"
#include "audio/audio_backend.h"
#include "d3d9_bridge/dxvk_backend.h"
#include "input/sdl_rp6_input.h"
#include "native_overrides/native_overrides.h"
#include "rage_fixes/rage_fixes.h"
#include "vcomp/sched_rp6.h"
#include "win32/win32_common.h"
#include <assert.h>
#include <stdlib.h>
#include <string.h>

static void guest(CPU *cpu) { ++cpu->eax; }
#ifndef EMPTY_TABLE
/* Include a lifted strlen to replace, and enough entries to enable memcpy. */
const gta4_func_entry_t g_gta4_lifted_funcs[] = {
    {GTA4_ENTRY_POINT_VA, guest}, {0x01789F90u, guest},
    {1, guest}, {2, guest}, {3, guest}, {4, guest}, {5, guest},
    {6, guest}, {7, guest}, {8, guest}, {9, guest}, {10, guest},
    {11, guest}, {12, guest}, {13, guest}, {14, guest}, {15, guest},
};
const uint32_t g_gta4_lifted_count = sizeof(g_gta4_lifted_funcs) / sizeof(*g_gta4_lifted_funcs);
#endif

enum failure { NONE, ALLOC, EMPTY_IMPORT, INVALID_IMPORT, EMPTY_NATIVE, FULL, FACTORY };
static enum failure fault;
static size_t capacity;
static unsigned calls, hooks, factories;

void *probe_calloc(size_t n, size_t size) {
    capacity = n;
    return fault == ALLOC ? NULL : calloc(n, size);
}

static void install(unsigned index, const char *dll, const char *name) {
    assert(++calls == index);
    if (index == 3 && fault == EMPTY_IMPORT) return;
    if (index == 4 && fault == INVALID_IMPORT)
        (void)gta4_register_import(dll, "bad", NULL); /* Registrar ignores failure. */
    assert(gta4_register_import(dll, name, guest));
}

#define IMPORT(i, module, dll, name) \
    void gta4_register_##module##_shims(void) { install(i, dll, name); }
IMPORT(1, kernel32, "KERNEL32.dll", "ExitProcess")
IMPORT(2, user32_gdi32, "USER32.dll", "CreateWindowExA")
IMPORT(3, advapi32_shell32_winmm_ole32, "ole32.dll", "CoCreateInstance")
IMPORT(4, crypt32_wintrust, "CRYPT32.dll", "CryptProtectData")
IMPORT(5, ws2_32, "WS2_32.dll", "Ordinal_1")
IMPORT(6, misc_win32, "VERSION.dll", "GetFileVersionInfoA")
IMPORT(7, d3d9, "d3d9.dll", "Direct3DCreate9")
IMPORT(8, dinput8, "DINPUT8.dll", "DirectInput8Create")
IMPORT(9, dsound, "DSOUND.dll", "DirectSoundCreate8")
IMPORT(10, media, "binkw32.dll", "_BinkOpen@8")
IMPORT(11, steam_rgsc, "steam_api.dll", "SteamAPI_Init")
IMPORT(12, vcomp, "vcomp110.dll", "_vcomp_fork")

extern void real_native_overrides(void); /* crt_overrides.c in this probe */
void gta4_register_native_overrides(void) {
    assert(++calls == 13);
    if (fault != EMPTY_NATIVE) real_native_overrides();
}
void gta4_register_rage_fixes(void) {
    assert(++calls == 14);
    assert(gta4_dispatch_lookup(0x01789F90u) == gta4_crt_strlen_override);
}

/* Every setter must be called once, and only after all registrations. */
static void hook(unsigned bit) {
    assert(calls == 14 && !(hooks & bit));
    hooks |= bit;
}
void gta4_user32_set_window_hooks(const gta4_window_hooks_t *h) {
    assert(h->create_window && h->get_display_size && h->pump_events);
    hook(1);
}
void gta4_d3d9_set_window_hooks(const gta4_d3d9_window_hooks_t *h) {
    assert(h->get_native_window == gta4_host_get_native_window && h->pump_events == gta4_host_pump_events);
    hook(2);
}
void gta4_d3d9_set_rage_fix_hooks(const gta4_d3d9_rage_fix_hooks_t *h) {
    assert(h->on_frame_present && h->get_target_fps() == 60);
    hook(4);
}
void gta4_d3d9_set_sched_hooks(const gta4_d3d9_sched_hooks_t *h) {
    assert(h->on_frame_end);
    hook(8);
}
void gta4_audio_register_event_hook(gta4_win32_event_set_fn fn) {
    assert(fn == gta4_kernel32_signal_event);
    hook(16);
}
void gta4_audio_register_event_query_hook(gta4_win32_event_query_fn fn) {
    assert(fn == gta4_kernel32_is_event_signaled);
    hook(32);
}
void gta4_media_register_vfs_hook(gta4_media_vfs_resolve_fn fn) {
    assert(fn && fn("test", NULL, 0) == 42);
    hook(64);
}
int gta4_ole32_register_com_factory(const gta4_guid_t *id, gta4_com_factory_fn fn) {
    assert(id && fn && hooks == 127 && ++factories <= 3);
    return fault == FACTORY && factories == 2 ? -1 : 0;
}

/* End points for the real wiring. Startup must not create platform resources. */
int gta4_fixes_get_active_fps_limit(void) { return 60; }
int gta4_win32_resolve_path(const char *path, char *out, size_t cap, int write) {
    assert(!strcmp(path, "test") && !out && !cap && !write);
    return 42;
}
void gta4_kernel32_signal_event(uint32_t h) { abort(); }
int gta4_kernel32_is_event_signaled(uint32_t h) { abort(); }
void *gta4_host_get_native_window(uint32_t h) { abort(); }
void gta4_host_pump_events(void) { abort(); }
void gta4_sdl_ensure_video(void) { abort(); }
void *gta4_sdl_create_window(uint32_t h, int w, int y, const char *s) { abort(); }
void gta4_sdl_destroy_window(uint32_t h) { abort(); }
void gta4_sdl_resize_window(uint32_t h, int w, int y) { abort(); }
void *gta4_sdl_get_window(uint32_t h) { abort(); }
void gta4_sdl_pump_events(void) { abort(); }
int gta4_sdl_consume_quit(int remove) { abort(); }
int gta4_sdl_get_desktop_pixel_size(uint32_t *w, uint32_t *h) { abort(); }
int gta4_sdl_get_window_logical_size(uint32_t id, uint32_t *w, uint32_t *h) { abort(); }
void gta4_sdl_set_guest_cursor_visible(int visible) { abort(); }
void gta4_sdl_get_vk_keyboard_state(uint8_t vk[256]) { abort(); }
void gta4_input_script_tick(uint32_t n) { abort(); }
void gta4_fixes_on_frame_present(void) { abort(); }
void gta4_sched_on_frame_end(uint64_t ns, int fps) { abort(); }
uint32_t gta4_dsound_create_com_instance(const uint8_t *id) { abort(); }
uint32_t gta4_wmvcore_create_reader(int sync) { abort(); }

static void check_crt(void) {
    uint8_t ram[128] = {0};
    g_gta4_mem_base = ram;
    CPU cpu = {.esp = 16};
    wr32(20, 64); wr32(24, 'A'); wr32(28, 4);
    dispatch(&cpu, 0x01789CC0u);
    assert(cpu.eax == 64 && cpu.esp == 20 && !memcmp(ram + 64, "AAAA", 4));
    wr32(24, 65); wr32(28, 64); wr32(32, 4);
    assert(gta4_dispatch_lookup(0x01789670u) == gta4_dispatch_lookup(0x0178CB90u));
    dispatch(&cpu, 0x01789670u);
    assert(cpu.eax == 65 && cpu.esp == 24 && !memcmp(ram + 64, "AAAAA", 5));
    g_gta4_mem_base = NULL;
}

static void check_bucket_weights(void) {
    enum { STACK = 16, OBJECT = 64, BUCKETS = 80, WEIGHTS = 96, ONE = 0x019788E8 };
    g_gta4_mem_base = calloc(1, ONE + 4);
    assert(g_gta4_mem_base);
    wrss(ONE, 1.0f);
    wr32(OBJECT + 8, BUCKETS);
    wr32(BUCKETS, 8); wr32(BUCKETS + 4, 7);
    wr32(STACK + 4, 1); wr32(STACK + 12, 2); wr32(STACK + 16, WEIGHTS);

    /* CE leaves the first singleton untouched for both 0.75 and qNaN.
     * Compare the next bucket against the remaining budget with COMISS/JBE. */
    const uint32_t first[] = {0x3F400000u, 0x7FC00123u};
    for (size_t i = 0; i < sizeof(first) / sizeof(*first); ++i) {
        CPU cpu = {.ecx = OBJECT, .esp = STACK};
        wr32(WEIGHTS, first[i]); wrss(WEIGHTS + 4, 0.5f);
        float remaining = 1.0f - rdss(WEIGHTS);
        sse_compare(&cpu, 0.5f, remaining);
        float expected = cpu.cf || cpu.zf ? 0.5f : remaining;
        dispatch(&cpu, 0x014E58E0u);
        assert(cpu.esp == STACK + 20 && rd32(WEIGHTS) == first[i]);
        assert(rdss(WEIGHTS + 4) == expected);
    }
    free(g_gta4_mem_base);
    g_gta4_mem_base = NULL;
}

static void run(enum failure mode, unsigned expected_calls, unsigned expected_factories) {
    calls = hooks = factories = 0;
    fault = mode;
    assert((gta4_dispatch_init() == 0) == (mode != ALLOC));
    if (mode == FULL)
        for (size_t i = g_gta4_lifted_count; i < capacity; ++i)
            assert(!gta4_dispatch_register_override(0x1000u + (uint32_t)i, guest));
    assert((gta4_register_all_shims() == 0) == (mode == NONE));
    assert(gta4_register_all_shims() != 0); /* Neither success nor failure may be retried. */
    assert(calls == expected_calls && factories == expected_factories);
    assert(hooks == (expected_factories ? 127 : 0));
    if (mode == NONE) {
        check_crt();
        check_bucket_weights();
    }
    gta4_dispatch_shutdown();
}

int main(void) {
    assert(gta4_register_all_shims() != 0 && !calls && !hooks);
    if (!g_gta4_lifted_count) {
        assert(!gta4_dispatch_init());
        assert(gta4_register_all_shims() != 0 && !calls && !hooks);
        real_native_overrides(); /* An isolated registration must also terminate. */
        assert(!gta4_dispatch_registration_failed() && !gta4_dispatch_lookup(0x0178CB90u));
        assert(gta4_dispatch_lookup(0x01789F90u) == gta4_crt_strlen_override);
        gta4_dispatch_shutdown();
        return 0;
    }
    run(ALLOC, 0, 0);
    run(EMPTY_IMPORT, 3, 0);
    run(INVALID_IMPORT, 4, 0);
    run(EMPTY_NATIVE, 13, 0);
    run(FULL, 13, 0);
    run(FACTORY, 14, 2);
    run(NONE, 14, 3);
    run(NONE, 14, 3);
    return 0;
}
