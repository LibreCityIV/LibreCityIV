#pragma once

#include <stddef.h>
#include <stdint.h>

namespace fold_alpha {

// The caller verifies the current uploads, stream 0 D3DCOLOR declaration and
// zero-based INDEX16 triangle list. Padding after either draw range is allowed.
inline uint32_t indexed(const uint8_t *vb, size_t vb_bytes, const uint8_t *ib, size_t ib_bytes,
                        uint32_t stride, uint32_t color_offset, uint32_t vertex_count,
                        uint32_t triangles) noexcept {
    constexpr uint32_t unknown = 256;
    if (!vb || !ib || (stride != 36 && stride != 52) || color_offset > stride - 4 ||
        !vertex_count || vertex_count > 65536 || uint64_t(vertex_count) * stride > vb_bytes ||
        !triangles || triangles > ib_bytes / 6)
        return unknown;

    const uint8_t *alpha = vb + color_offset + 3;
    const size_t end = size_t(triangles) * 6;
    uint32_t minimum = 255;
    // Even after zero, a later invalid index must invalidate the draw.
    for (size_t i = 0; i < end; i += 2) {
        const uint32_t index = uint32_t(ib[i]) | (uint32_t(ib[i + 1]) << 8);
        if (index >= vertex_count) return unknown;
        const uint32_t value = alpha[index * stride];
        if (value < minimum) minimum = value;
    }
    return minimum;
}

} // namespace fold_alpha
