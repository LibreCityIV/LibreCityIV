#pragma once

#include "ce_pose.h"
#include "../core/cpu.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Current NM pose, then the entry and early clip poses, all world-space.
 * The caller owns 128 aligned guest bytes at tmp and saves CPU state.
 * Returns 1 for a clear path, 0 for contact and -1 for an unknown result. */
int gta4_ce_sweep(CPU *c, uint32_t tmp, uint32_t ped, const CEPose *path,
                  unsigned count, float floor_z);

#ifdef __cplusplus
}
#endif
