#pragma once
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Optional Mac CE trial, linked with the L_00DE93E0 wrapper.
 * One game-thread call per tick. Supply the guest CPed, game time in ms
 * and eligibility (free movement on foot, on level ground, no weapon).
 * Pass enabled=0 at scene exit or whenever another task takes over. */
void gta4_stride_sample(uint32_t ped, uint32_t ms, int enabled);

/* Count changed render palettes, not stops or simulation ticks. */
unsigned gta4_stride_applied(void);

#ifdef __cplusplus
}
#endif
