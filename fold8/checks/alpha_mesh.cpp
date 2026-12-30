#include "../../runtime/d3d9_bridge/fold8_alpha_mesh.h"
#include <cassert>
#include <cstdio>

using fold_alpha::indexed;

static_assert(noexcept(indexed(nullptr, 0, nullptr, 0, 0, 0, 0, 0)));

static void referenced(uint32_t stride) {
    // Both buffers start on odd addresses. Vertex 1 has zero alpha but is unused.
    alignas(4) uint8_t storage[1 + 5 * 52]{};
    alignas(4) uint8_t indices[] = {0, 0,0, 2,0, 3,0, 3,0, 2,0, 4,0, 255,255};
    auto *vb = storage + 1;
    auto *ib = indices + 1;
    for (uint32_t color = 0; color <= stride - 4; ++color) {
        auto *alpha = vb + color + 3;
        alpha[0] = alpha[2 * stride] = alpha[3 * stride] = 255;
        for (unsigned a = 0; a <= 255; ++a) {
            alpha[4 * stride] = uint8_t(a);
            assert(indexed(vb, 5 * stride, ib, 14, stride, color, 5, 2) == a);
        }
        alpha[2 * stride] = 17;
        assert(indexed(vb, 5 * stride, ib, 12, stride, color, 5, 2) == 17);
    }
    vb[3] = 0;
    ib[10] = 5;
    assert(indexed(vb, 5 * stride, ib, 12, stride, 0, 5, 2) == 256);
}

static void invalid() {
    uint8_t vb[3 * 36]{}, ib[6]{};
    assert(indexed(nullptr, sizeof vb, ib, 6, 36, 0, 3, 1) == 256);
    assert(indexed(vb, sizeof vb, nullptr, 6, 36, 0, 3, 1) == 256);
    assert(indexed(vb, sizeof vb - 1, ib, 6, 36, 0, 3, 1) == 256);
    assert(indexed(vb, sizeof vb, ib, 5, 36, 0, 3, 1) == 256);
    assert(indexed(vb, sizeof vb, ib, 6, 0, 0, 3, 1) == 256);
    assert(indexed(vb, sizeof vb, ib, 6, 32, 0, 3, 1) == 256);
    assert(indexed(vb, sizeof vb, ib, 6, 36, 33, 3, 1) == 256);
    assert(indexed(vb, sizeof vb, ib, 6, 36, UINT32_MAX, 3, 1) == 256);
    assert(indexed(vb, sizeof vb, ib, 6, 36, 0, 0, 1) == 256);
    assert(indexed(vb, sizeof vb, ib, 6, 36, 0, UINT32_MAX, 1) == 256);
    assert(indexed(vb, sizeof vb, ib, 6, 36, 0, 3, 0) == 256);
    assert(indexed(vb, sizeof vb, ib, 6, 36, 0, 3, UINT32_MAX) == 256);
    assert(indexed(vb, sizeof vb, ib, 6, 36, 0, 3, 0x80000001u) == 256);
}

static void last_vertex() {
    static uint8_t vb[65537 * 52]{};
    const uint8_t ib[] = {0,0, 2,1, 255,255};
    vb[51] = vb[258 * 52 + 51] = 255;
    vb[65536 * 52 - 1] = 193;
    assert(indexed(vb, 65536 * 52, ib, 6, 52, 48, 65536, 1) == 193);
    assert(indexed(vb, sizeof vb, ib, 6, 52, 48, 65535, 1) == 256);
    assert(indexed(vb, sizeof vb, ib, 6, 52, 48, 65537, 1) == 256);
}

int main() {
    referenced(36);
    referenced(52);
    invalid();
    last_vertex();
    std::puts("PASS indexed D3DCOLOR alpha, bounds and INDEX16 limits");
}
