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

#ifdef __cplusplus
}
#endif
