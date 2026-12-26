#pragma once

#ifdef __cplusplus
extern "C" {
#endif

/* Call before starting guest threads, including when reusing the process. */
void gta4_weather_start(int wet_reflections, int rain_gusts);

#ifdef __cplusplus
}
#endif
