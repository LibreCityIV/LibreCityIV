#pragma once

#include <stddef.h>
#include <stdint.h>

namespace fold_alpha {
namespace detail {

inline uint32_t bc3(const uint8_t *block, uint32_t index) noexcept {
    const uint32_t a = block[0], b = block[1];
    if (index < 2) return block[index];
    if (a <= b && index >= 6) return index == 6 ? 0 : 255;
    if (a == 255 && b == 255) return 255; // 255 is divisible by five

    // Interpolants only. Round down and reserve one more code for decoders
    // that truncate the two weighted contributions separately.
    const uint32_t divisor = a > b ? 7 : 5;
    const uint32_t weight = index - 1;
    const uint32_t value = ((divisor - weight) * a + weight * b) / divisor;
    return value ? value - 1 : 0;
}

} // namespace detail

// Lower bound on UNORM8 texel alpha in one complete D3D9 mip. 256 means
// unknown. The caller owns the readable span and verifies mip identity.
inline uint32_t minimum(const uint8_t *src, size_t span, uint32_t format,
                        uint32_t width, uint32_t height, uint32_t pitch) noexcept {
    constexpr uint32_t argb = 21, xrgb = 22;
    constexpr uint32_t dxt1 = 0x31545844, dxt3 = 0x33545844, dxt5 = 0x35545844;
    if (!src || !width || !height) return 256;
    const bool linear = format == argb || format == xrgb;
    if (!linear && format != dxt1 && format != dxt3 && format != dxt5) return 256;

    const uint32_t side = linear ? 1 : 4;
    const uint32_t bytes = linear ? 4 : format == dxt1 ? 8 : 16;
    const uint32_t columns = (width - 1) / side + 1;
    const uint32_t rows = (height - 1) / side + 1;
    const uint64_t rowBytes = uint64_t(columns) * bytes;
    if (rowBytes > pitch) return 256;
    // At most UINT32_MAX rows of at most UINT32_MAX bytes. No final padding required.
    const uint64_t needed = uint64_t(rows - 1) * pitch + rowBytes;
    if (needed > span || needed > PTRDIFF_MAX) return 256;
    if (format == xrgb) return 255;

    uint32_t result = 255;
    for (uint32_t row = 0; row < rows; ++row) {
        const uint8_t *line = src + size_t(row) * pitch;
        for (uint32_t col = 0; col < columns; ++col) {
            const uint8_t *p = line + size_t(col) * bytes;
            if (linear) {
                if (p[3] < result) result = p[3];
                if (!result) return 0;
                continue;
            }
            if (format == dxt1) {
                const uint32_t c0 = p[0] | (uint32_t(p[1]) << 8);
                const uint32_t c1 = p[2] | (uint32_t(p[3]) << 8);
                if (c0 > c1) continue; // all four selectors are opaque
            }
            for (uint32_t y = 0; y < 4 && y < height - row * 4; ++y) {
                for (uint32_t x = 0; x < 4 && x < width - col * 4; ++x) {
                    if (format == dxt1) {
                        if (((p[4 + y] >> (2 * x)) & 3) == 3) return 0;
                        continue;
                    }
                    const uint32_t i = 4 * y + x;
                    uint32_t alpha;
                    if (format == dxt3) {
                        alpha = ((p[i / 2] >> (4 * (i % 2))) & 15u) * 17;
                    } else {
                        const uint32_t byte = 2 + (3 * i) / 8, shift = (3 * i) % 8;
                        uint32_t index = p[byte] >> shift;
                        if (shift > 5) index |= uint32_t(p[byte + 1]) << (8 - shift);
                        alpha = detail::bc3(p, index & 7);
                    }
                    if (alpha < result) result = alpha;
                    if (!result) return 0;
                }
            }
        }
    }
    return result;
}

} // namespace fold_alpha
