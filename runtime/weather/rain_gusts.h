#pragma once

#include <math.h>
#include <stdint.h>

/* Gust fronts rise faster than they subside. Vary their spacing and
 * strength over eight slots. Slots change only during still air.
 * The game clock freezes in pause and wraps at a quiet boundary. */
static inline float gta4_gust_gain(uint32_t game_ms) {
    const float slot = (float)((game_ms >> 13) & 7u) * (6.28318530718f / 8.0f);
    const float side = cosf(slot), beat = sinf(3.0f * slot);
    const float elapsed = (float)(game_ms & 8191u) - (768.f + 512.f * (1.f - side));
    const float rise = 1792.f + 384.f * beat, decay = 2304.f + 512.f * beat;
    if (elapsed <= 0 || elapsed >= rise + decay) return 0;
    const float t = elapsed < rise ? elapsed / rise : 1.f - (elapsed - rise) / decay;
    return t*t*(3.f - 2.f*t) * (.8f + .2f * side);
}
