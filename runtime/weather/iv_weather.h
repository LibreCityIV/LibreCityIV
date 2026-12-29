#pragma once

#ifdef __cplusplus
extern "C" {
#endif

enum {
    GTA4_WET_STOCK = 0,
    GTA4_WET_EXTEND = 1, /* Continue IV's wet lighting while the road dries. */
    GTA4_WET_FADE = 2    /* Keep IV's pass lifetime and ease the highlight down to its cutoff. */
};

/* Call before starting guest threads, including when reusing the process. */
void gta4_weather_start(int wet_reflections, int rain_gusts);

#ifdef __cplusplus
}
#endif
