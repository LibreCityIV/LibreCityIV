// Standalone synthetic mip checks. No D3D headers or game inputs.
#include "../../runtime/d3d9_bridge/fold8_alpha_scan.h"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <initializer_list>

#ifdef NDEBUG
#error "Alpha scan checks need assertions"
#endif

using fold_alpha::minimum;
constexpr uint32_t argb = 21, xrgb = 22;
constexpr uint32_t bc1 = 0x31545844, bc2 = 0x33545844, bc3 = 0x35545844;
static_assert(noexcept(minimum(nullptr, 0, 0, 0, 0, 0)));

static void layout() {
    uint8_t data[20]{};
    // Two pixels per row, three padding bytes and no trailing padding.
    uint8_t *p = data + 1;
    p[3] = 94; p[7] = 255; p[14] = 61; p[18] = 37;
    assert(minimum(p, 19, argb, 2, 2, 11) == 37);
    assert(minimum(p, 19, xrgb, 2, 2, 11) == 255);
    assert(minimum(p, 4, argb, 1, 1, UINT32_MAX) == 94);
    p[3] = 0;
    assert(minimum(p, 19, argb, 2, 2, 11) == 0);
    assert(minimum(p, 19, 0x32545844, 1, 1, 16) == 256);
    for (auto f : {argb, xrgb, bc1, bc2, bc3}) {
        assert(minimum(nullptr, 16, f, 1, 1, 16) == 256);
        assert(minimum(p, 16, f, 0, 1, 16) == 256);
        assert(minimum(p, 16, f, 1, 0, 16) == 256);
        assert(minimum(p, 16, f, 1, 1, 0) == 256);
        assert(minimum(p, 16, f, UINT32_MAX, 1, UINT32_MAX) == 256);
        assert(minimum(p, 16, f, 1, UINT32_MAX, UINT32_MAX) == 256);
    }
    for (auto f : {argb, xrgb}) {
        assert(minimum(p, 18, f, 2, 2, 11) == 256);
        assert(minimum(p, 19, f, 2, 2, 7) == 256);
    }
}

// Pack a single row-major selector bit by bit, including crossings at bits 6 and 7.
static void put(uint8_t *p, unsigned i, unsigned bits, unsigned value) {
    for (unsigned j = 0; j < bits; ++j) {
        unsigned bit = i * bits + j;
        uint8_t mask = uint8_t(1u << (bit % 8));
        if ((value >> j) & 1) p[bit / 8] |= mask;
        else p[bit / 8] &= uint8_t(~mask);
    }
}

static void blocks(uint32_t f, unsigned bytes, unsigned bits, unsigned offset,
                   unsigned opaque, unsigned changed, unsigned expected) {
    // Two by two blocks, unaligned start, odd pitch. Outside the mip every
    // selector would be transparent. Test every position inside separately.
    uint8_t storage[66];
    auto *src = storage + 1;
    const unsigned pitch = 2 * bytes + 1;
    for (unsigned h = 1; h <= 8; ++h) {
        for (unsigned w = 1; w <= 8; ++w) {
            std::memset(storage, 0, sizeof storage);
            unsigned rowBytes = ((w + 3) / 4) * bytes;
            unsigned span = ((h - 1) / 4) * pitch + rowBytes;
            if (f == bc1)
                for (unsigned i : {0u, bytes, pitch, pitch + bytes})
                    std::memset(src + i + 4, 0xff, 4);
            auto set = [&](unsigned x, unsigned y, unsigned code) {
                auto *block = src + (y / 4) * pitch + (x / 4) * bytes;
                put(block + offset, (y % 4) * 4 + x % 4, bits, code);
            };
            for (unsigned y = 0; y < h; ++y)
                for (unsigned x = 0; x < w; ++x) set(x, y, opaque);
            assert(minimum(src, span, f, w, h, pitch) == 255);
            assert(minimum(src, span - 1, f, w, h, pitch) == 256);
            assert(minimum(src, span, f, w, h, rowBytes - 1) == 256);
            for (unsigned y = 0; y < h; ++y) {
                for (unsigned x = 0; x < w; ++x) {
                    set(x, y, changed);
                    assert(minimum(src, span, f, w, h, pitch) == expected);
                    set(x, y, opaque);
                }
            }
        }
    }
}

static void bc3_bounds() {
    // Reference weights for selector 2 onward in each BC3 mode.
    constexpr unsigned high[] = {6, 5, 4, 3, 2, 1}, low[] = {4, 3, 2, 1};
    uint8_t p[16]{};
    for (unsigned a = 0; a < 256; ++a) {
        for (unsigned b = 0; b < 256; ++b) {
            p[0] = uint8_t(a); p[1] = uint8_t(b);
            for (unsigned i = 0; i < 8; ++i) {
                p[2] = uint8_t(i);
                const auto got = minimum(p, sizeof p, bc3, 1, 1, 16);
                if (i < 2) assert(got == p[i]);
                else if (a <= b && i >= 6) assert(got == (i == 6 ? 0u : 255u));
                else {
                    const unsigned d = a > b ? 7 : 5;
                    const unsigned w = (a > b ? high : low)[i - 2];
                    const unsigned u = w * a, v = (d - w) * b;
                    assert(got <= u / d + v / d && got + 1 >= (u + v) / d);
                    if (a == 255 && b == 255) assert(got == 255);
                }
            }
        }
    }
}

int main() {
    layout();
    uint8_t p[8] = {0, 1, 255, 0, 3};
    assert(minimum(p, sizeof p, bc1, 1, 1, 8) == 255);
    p[1] = 0;
    assert(minimum(p, sizeof p, bc1, 1, 1, 8) == 0);
    blocks(bc1, 8, 2, 4, 2, 3, 0);
    blocks(bc2, 16, 4, 0, 15, 5, 85);
    blocks(bc3, 16, 3, 2, 7, 6, 0);
    bc3_bounds();
    std::puts("PASS: ARGB/XRGB, cropped DXT1/3/5 blocks, pitch, bounds and 524288 BC3 cases");
}
