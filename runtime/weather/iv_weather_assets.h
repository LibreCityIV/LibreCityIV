#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* Ask the same resolver as IV. Select the expected bytes from the active
 * profile before opening the file. A missing override must fail closed. */
typedef bool (*gta4_weather_asset_check)(const char *, size_t, uint64_t);

static inline bool gta4_weather_gust_asset(bool ff512, gta4_weather_asset_check check) {
    const char *path = "common/shaders/win32_30_nv8/gpuptfx_update.fxc";
    return ff512 ? check(path, 17335, UINT64_C(0xedfa2317e5b964a3))
                 : check(path, 24983, UINT64_C(0x6bbb4e474eb80684));
}
