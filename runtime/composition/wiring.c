/*
 * runtime/composition/wiring.c
 *
 * Cross-module runtime integration glue for LibreCity IV:
 *   - Connects d3d9_bridge decoupled hook setters to rage_fixes,
 *     sched_rp6, and SDL2/windowing hooks
 *   - Connects user32 window hooks to sdl_rp6_input
 *   - Connects DirectSound notification event hook to kernel32 SetEvent
 *   - Connects WMVCore/Bink media VFS hook to kernel32 path resolver
 *   - Registers ole32 CoCreateInstance COM factories for DirectSound & WMVCore
 */
#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif

#include "registry.h"
#include "../core/dispatch.h"
#include "../core/mem.h"
#include "../win32/win32_common.h"
#include "../d3d9_bridge/dxvk_backend.h"
#include "../rage_fixes/rage_fixes.h"
#include "../vcomp/sched_rp6.h"
#include "../audio/audio_backend.h"
#include "../input/sdl_rp6_input.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ---- USER32 <-> SDL2/RP6 window hooks ---- */
static void *glue_create_window(uint32_t hwnd, int w, int h, const char *title) {
    return gta4_sdl_create_window(hwnd, w, h, title);
}

static void glue_destroy_window(uint32_t hwnd) {
    gta4_sdl_destroy_window(hwnd);
}

static void glue_resize_window(uint32_t hwnd, int w, int h) {
    gta4_sdl_resize_window(hwnd, w, h);
}

static void *glue_get_native_window(uint32_t hwnd) {
    return gta4_sdl_get_window(hwnd);
}

static void glue_pump_events(void) {
    gta4_sdl_pump_events();
}

static int glue_consume_quit(int remove_msg) {
    return gta4_sdl_consume_quit(remove_msg);
}

static void glue_get_display_size(uint32_t *out_w, uint32_t *out_h) {
    uint32_t w = 0u, h = 0u;
    if (gta4_sdl_get_desktop_pixel_size(&w, &h) == 0 && w > 0u && h > 0u) {
        if (out_w) *out_w = w;
        if (out_h) *out_h = h;
        return;
    }
    if (out_w) *out_w = 1920u;
    if (out_h) *out_h = 1080u;
}

/* ---- D3D9 <-> rage_fixes hooks ---- */
static void glue_rf_on_present(uint32_t frame_num) {
    gta4_input_script_tick(frame_num);
    gta4_fixes_on_frame_present();
}

static int glue_rf_get_target_fps(void) {
    return gta4_fixes_get_active_fps_limit();
}

/* ---- D3D9 <-> sched_rp6 hooks ---- */
static void glue_sched_on_frame_end(uint64_t work_ns, int target_fps) {
    gta4_sched_on_frame_end(work_ns, target_fps);
}

/* ---- Media VFS path resolver bridge ---- */
static int glue_media_vfs_resolve(const char *guest_path, char *out_host_path, size_t out_cap) {
    return gta4_win32_resolve_path(guest_path, out_host_path, out_cap, 0);
}

/* ---- ole32 CoCreateInstance COM factories for DSOUND / WMVCore ---- */
static uint32_t glue_com_dsound_factory(const gta4_guid_t *clsid, const gta4_guid_t *riid) {
    (void)clsid;
    return gta4_dsound_create_com_instance((const uint8_t *)riid);
}

static uint32_t glue_com_wmv_factory(const gta4_guid_t *clsid, const gta4_guid_t *riid) {
    (void)clsid;
    (void)riid;
    return gta4_wmvcore_create_reader(0);
}

GTA4_NOINLINE int gta4_wire_subsystem_hooks(void) {
    /* USER32 windowing -> SDL2 / RP6 input */
    gta4_window_hooks_t u32_hooks;
    memset(&u32_hooks, 0, sizeof(u32_hooks));
    u32_hooks.create_window     = glue_create_window;
    u32_hooks.destroy_window    = glue_destroy_window;
    u32_hooks.resize_window     = glue_resize_window;
    u32_hooks.get_native_window = glue_get_native_window;
    u32_hooks.pump_events            = glue_pump_events;
    u32_hooks.consume_quit           = glue_consume_quit;
    u32_hooks.get_display_size       = glue_get_display_size;
    u32_hooks.get_window_client_size = gta4_sdl_get_window_logical_size;
    u32_hooks.on_show_cursor         = gta4_sdl_set_guest_cursor_visible;
    u32_hooks.get_vk_keyboard_state  = gta4_sdl_get_vk_keyboard_state;
    gta4_user32_set_window_hooks(&u32_hooks);

    /* D3D9 window hooks (when DXVK backend is compiled in) */
#ifdef GTA4_ENABLE_DXVK_NATIVE
    gta4_d3d9_window_hooks_t d3d_win;
    memset(&d3d_win, 0, sizeof(d3d_win));
    d3d_win.get_native_window = gta4_host_get_native_window;
    d3d_win.pump_events       = gta4_host_pump_events;
    d3d_win.ensure_video_init = gta4_sdl_ensure_video;
    gta4_d3d9_set_window_hooks(&d3d_win);
#endif

    /* D3D9 <-> rage_fixes, sched_rp6 */
    gta4_d3d9_rage_fix_hooks_t rf_hooks;
    memset(&rf_hooks, 0, sizeof(rf_hooks));
    rf_hooks.on_frame_present         = glue_rf_on_present;
    rf_hooks.get_target_fps           = glue_rf_get_target_fps;
    gta4_d3d9_set_rage_fix_hooks(&rf_hooks);

    gta4_d3d9_sched_hooks_t sched_hooks;
    memset(&sched_hooks, 0, sizeof(sched_hooks));
    sched_hooks.on_frame_end = glue_sched_on_frame_end;
    gta4_d3d9_set_sched_hooks(&sched_hooks);

    /* DirectSound notification events -> KERNEL32 SetEvent / IsEventSignaled */
    gta4_audio_register_event_hook(gta4_kernel32_signal_event);
    gta4_audio_register_event_query_hook(gta4_kernel32_is_event_signaled);

    /* Media path resolver -> KERNEL32 case-insensitive VFS */
    gta4_media_register_vfs_hook(glue_media_vfs_resolve);

    /* ole32 CoCreateInstance COM factories */
    static const gta4_guid_t kCLSID_DirectSound = {
        0x47d4d946u, 0x62e8u, 0x11cfu, {0x93, 0xbc, 0x44, 0x45, 0x53, 0x54, 0x00, 0x00}
    };
    static const gta4_guid_t kCLSID_DirectSound8 = {
        0x3901cc3fu, 0x84b5u, 0x4fa4u, {0xba, 0x35, 0xaa, 0x81, 0x72, 0xb8, 0xa0, 0x9b}
    };
    static const gta4_guid_t kCLSID_WMAsfReader = {
        0x187463a0u, 0x5bb7u, 0x11d3u, {0xac, 0xbe, 0x00, 0x80, 0xc7, 0x5e, 0x24, 0x6e}
    };
    if (gta4_ole32_register_com_factory(&kCLSID_DirectSound, glue_com_dsound_factory) ||
        gta4_ole32_register_com_factory(&kCLSID_DirectSound8, glue_com_dsound_factory) ||
        gta4_ole32_register_com_factory(&kCLSID_WMAsfReader, glue_com_wmv_factory)) {
        fprintf(stderr, "[registry] cannot register media COM factories\n");
        return -1;
    }
    return 0;
}
