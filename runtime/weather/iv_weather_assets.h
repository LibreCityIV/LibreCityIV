#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "iv_weather.h"

/* Ask the same resolver as IV. Select the expected bytes from the active
 * shader set (independent of data mods) before opening the file.
 * A missing override must fail closed. */
typedef bool (*gta4_weather_asset_check)(const char *, size_t, uint64_t);

static inline bool gta4_weather_gust_asset(bool ff512_shaders, gta4_weather_asset_check check) {
    const char *path = "common/shaders/win32_30_nv8/gpuptfx_update.fxc";
    return ff512_shaders ? check(path, 17335, UINT64_C(0xedfa2317e5b964a3))
                         : check(path, 24983, UINT64_C(0x6bbb4e474eb80684));
}

/* Only the update pass is equivalent. The FF streak renderer reads the
 * camera and frame constants even when all emitters come from IV. */
static inline bool gta4_weather_rain_assets(bool ff512_shaders, bool ff_constants_ready,
                                           gta4_weather_asset_check check) {
    if (ff512_shaders && !ff_constants_ready) return false;
    if (!gta4_weather_gust_asset(ff512_shaders, check)) return false;
    const char *path = "common/shaders/win32_30_nv8/gta_rmptfx_gpurender.fxc";
    return ff512_shaders ? check(path, 16791, UINT64_C(0x9d4a5d64dca3a224))
                         : check(path, 20121, UINT64_C(0xb6719307a77d2133));
}

static inline bool gta4_weather_deferred_asset(bool ff512_shaders, gta4_weather_asset_check check) {
    const char *path = "common/shaders/win32_30_nv8/deferred_lighting.fxc";
    return ff512_shaders ? check(path, 111506, UINT64_C(0xf47d37c7b85ef542))
                         : check(path, 107962, UINT64_C(0x02ead8b1096d6d5f));
}

/* FF's directional lighting still reads ReflectionParams.y, but requires
 * the FF viewport and frame uploads. Keep the native pass schedule. The
 * separate waterFx path and forced wet pass are only verified on CE. */
static inline bool gta4_weather_lighting_asset(bool ff512_shaders, bool ff_constants_ready,
                                              int wet, bool wave, gta4_weather_asset_check check) {
    if (wet == GTA4_WET_STOCK && !wave) return true;
    if (ff512_shaders)
        return ff_constants_ready && wet == GTA4_WET_FADE && !wave &&
               gta4_weather_deferred_asset(true, check);
    return (wet == GTA4_WET_STOCK || wet == GTA4_WET_EXTEND || wet == GTA4_WET_FADE) &&
           gta4_weather_deferred_asset(false, check);
}

#if defined(GTA4_MAC_FF512) && defined(GTA4_MAC_VISUAL)
/* Only for a dedicated waterFx comparison with native FF road lighting.
 * The ordinary weather gate above continues to reject FF ripples. */
static inline bool gta4_weather_ff_ripple_trial_asset(bool ff512_shaders, bool ff_constants_ready,
                                                     int wet, bool wave, gta4_weather_asset_check check) {
    return ff512_shaders && ff_constants_ready && wet == GTA4_WET_STOCK && wave &&
           gta4_weather_deferred_asset(true, check);
}
#endif
