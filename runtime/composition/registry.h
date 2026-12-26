#ifndef GTA4_COMPOSITION_REGISTRY_H
#define GTA4_COMPOSITION_REGISTRY_H

#ifdef __cplusplus
extern "C" {
#endif

/* Called once by the startup thread after gta4_dispatch_init(), before PE
 * loading or any guest call. A failure requires teardown before retrying. */
int gta4_register_all_shims(void);

/* The complete runtime must supply all of these. An isolated probe can call
 * just the registrars it links, without linking registry.c or wiring.c. */
void gta4_register_kernel32_shims(void);
void gta4_register_user32_gdi32_shims(void);
void gta4_register_advapi32_shell32_winmm_ole32_shims(void);
void gta4_register_crypt32_wintrust_shims(void);
void gta4_register_ws2_32_shims(void);
void gta4_register_misc_win32_shims(void);
void gta4_register_d3d9_shims(void);
void gta4_register_dinput8_shims(void);
void gta4_register_dsound_shims(void);
void gta4_register_media_shims(void);
void gta4_register_steam_rgsc_shims(void);
void gta4_register_vcomp_shims(void);
void gta4_register_native_overrides(void);
void gta4_register_rage_fixes(void);
int  gta4_wire_subsystem_hooks(void);

#ifdef __cplusplus
}
#endif

#endif
