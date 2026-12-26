#include "registry.h"
#include "../core/dispatch.h"
#include "../core/mem.h"
#include "../native_overrides/native_overrides.h"

#include <stdio.h>

/* Preserve the thunk order. Each import registrar has an observable binding:
 * an empty stand-in from a subsystem test must fail a complete launch. */
static const struct {
    void (*install)(void);
    const char *dll;
    const char *name;
} import_modules[] = {
    {gta4_register_kernel32_shims,                    "KERNEL32.dll", "ExitProcess"},
    {gta4_register_user32_gdi32_shims,                "USER32.dll",   "CreateWindowExA"},
    {gta4_register_advapi32_shell32_winmm_ole32_shims, "ole32.dll",    "CoCreateInstance"},
    {gta4_register_crypt32_wintrust_shims,            "CRYPT32.dll",  "CryptProtectData"},
    {gta4_register_ws2_32_shims,                      "WS2_32.dll",   "Ordinal_1"},
    {gta4_register_misc_win32_shims,                  "VERSION.dll",  "GetFileVersionInfoA"},
    {gta4_register_d3d9_shims,                        "d3d9.dll",     "Direct3DCreate9"},
    {gta4_register_dinput8_shims,                     "DINPUT8.dll",  "DirectInput8Create"},
    {gta4_register_dsound_shims,                      "DSOUND.dll",   "DirectSoundCreate8"},
    {gta4_register_media_shims,                       "binkw32.dll",  "_BinkOpen@8"},
    {gta4_register_steam_rgsc_shims,                  "steam_api.dll", "SteamAPI_Init"},
    {gta4_register_vcomp_shims,                       "vcomp110.dll", "_vcomp_fork"},
};

GTA4_NOINLINE int gta4_register_all_shims(void) {
    if (gta4_dispatch_claim_registration()) return -1;
#ifdef GTA4_FOLD8_CE
    /* The empty Android link fixture must never reach guest startup. */
    if (!gta4_dispatch_lookup(GTA4_ENTRY_POINT_VA)) {
        fprintf(stderr, "[registry] missing CE entry point\n");
        return -1;
    }
#endif
    for (size_t i = 0; i < sizeof(import_modules) / sizeof(import_modules[0]); ++i) {
        import_modules[i].install();
        if (gta4_dispatch_registration_failed() ||
            !gta4_lookup_proc_address(import_modules[i].dll, import_modules[i].name)) {
            fprintf(stderr, "[registry] failed to register %s!%s\n",
                    import_modules[i].dll, import_modules[i].name);
            return -1;
        }
    }
    gta4_register_native_overrides();
    if (gta4_dispatch_registration_failed() ||
        gta4_dispatch_lookup(0x01789F90u) != gta4_crt_strlen_override) {
        fprintf(stderr, "[registry] failed to register native overrides\n");
        return -1;
    }
    gta4_register_rage_fixes();
    if (gta4_dispatch_registration_failed() || gta4_wire_subsystem_hooks()) return -1;
    return gta4_dispatch_registration_failed() ? -1 : 0;
}
