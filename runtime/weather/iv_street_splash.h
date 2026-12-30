#pragma once
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* PASS953 only. Poll from the game pump with one validated vehicle
 * address (not its handle) and the selected pedestrian's position.
 * The first call arms the observation. A hit is consumed once. Stop
 * polling after it, even if a native avoidance event takes priority.
 * Pass zero for vehicle at scene end or before changing pedestrians. */
int gta4_street_splash(uint32_t vehicle, uint32_t ms, float x, float y, float z);

/* Optional early glance for the same observer. Supply a three-float
 * output to arm it. On APPROACH, ask a free walker to look at the
 * returned point once (TASK_LOOK_AT_COORD, 800 ms, flags 0). Continue
 * polling for SPLASH even if the walker was busy. NULL retains the
 * original hit-only behaviour. A real hit always takes priority. */
enum { GTA4_STREET_SPLASH = 1, GTA4_STREET_APPROACH = 2 };
int gta4_street_pass(uint32_t vehicle, uint32_t ms, float x, float y, float z, float glance[3]);

#ifdef __cplusplus
}
#endif
