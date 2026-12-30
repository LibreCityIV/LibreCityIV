#pragma once
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Optional CE 1.2.0.59 reply/both trial. Save these three arguments at entry
 * to L_0172D6A0. Only after a false original result, and only if enabled,
 * this may promote AL to 1. Repeated queries do not consume the input. */
int gta4_reply_same_sample(uint32_t return_pc, uint32_t term, uint32_t pad);

/* Use the observed edge order throughout CE's original press lifetime.
 * The player must have released guard by the punch. Pick one trial. */
int gta4_reply_adaptive(uint32_t return_pc, uint32_t term, uint32_t pad);

#ifdef __cplusplus
}
#endif
