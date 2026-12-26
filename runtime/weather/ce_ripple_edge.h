#pragma once
#include "../core/cpu.h"

/* Distances in metres along the world axes. */
typedef struct { float xp, xm, yp, ym; } RippleBounds;

RippleBounds gta4_ce_ripple_edge(CPU *c, uint32_t now, float x, float y, float z,
                                 float slope_x, float slope_y);
