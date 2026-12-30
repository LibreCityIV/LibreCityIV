#pragma once
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Before guest threads. 0 keeps IV, 1 uses the original contact curve.
 * The contrast option lifts the faint arc on dark wet pavement. */
enum { GTA4_RIPPLE_CONTRAST = 2 };
void gta4_ripples_start(int mode);
int gta4_ripples_active(void);
struct CPU;
/* Only for CE material 96/97 footsteps, with the original movement mode
 * (2 walk, 3 run, 4 sprint). The CPU is borrowed for the edge check only. */
void gta4_ripple_contact(uint32_t now_ms, uint32_t source, unsigned mode,
                         float x, float y, float z, float nx, float ny, float nz,
                         struct CPU *puddle_cpu);

#ifdef __cplusplus
}
#endif
