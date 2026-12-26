#pragma once
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#ifdef GTA4_FOLD8_CE
#define GTA4_DEFAULT_WIDTH 2040u
#define GTA4_DEFAULT_HEIGHT 1540u
void gta4_fold8_memory(uint64_t total, uint64_t available, uint64_t threshold);
uint32_t gta4_android_get_refresh_millihz(void);
#ifdef __ANDROID__
/* A successful acquisition must be paired with exactly one release. */
void *gta4_android_acquire_window_v1(uint32_t *generation);
void gta4_android_release_window_v1(void *window);
#endif
typedef struct {
    char name[512];
    uint32_t vendor, device, version_high, version_low;
} gta4_fold8_adapter;
#ifdef GTA4_ENABLE_DXVK_NATIVE
gta4_fold8_adapter gta4_fold8_get_adapter(void);
#else
static inline gta4_fold8_adapter gta4_fold8_get_adapter(void) {
    gta4_fold8_adapter empty = {0};
    return empty;
}
#endif
#else
#define GTA4_DEFAULT_WIDTH 1920u
#define GTA4_DEFAULT_HEIGHT 1080u
#endif

#ifdef __cplusplus
}
#endif

static inline uint32_t gta4_display_hz(void) {
#if defined(GTA4_FOLD8_CE) && defined(__ANDROID__)
    uint32_t rate = gta4_android_get_refresh_millihz();
    if (rate) return (rate + 500u) / 1000u;
#endif
    return 60u;
}
