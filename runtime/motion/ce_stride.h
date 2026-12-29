#pragma once
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Optional Mac CE trial, linked with the L_00DE93E0 wrapper.
 * One game-thread call per tick. Supply the guest CPed, game time in ms
 * and selected effects during free movement on foot with no weapon.
 * Pass flags=0 at scene exit or whenever another task takes over. */
enum { GTA4_STRIDE_STOP = 1, GTA4_STRIDE_CURB = 2 };
void gta4_stride_sample(uint32_t ped, uint32_t ms, int flags);

/* Count changed render palettes, not stops or simulation ticks. */
unsigned gta4_stride_applied(void);

#ifdef __cplusplus
}
#endif
