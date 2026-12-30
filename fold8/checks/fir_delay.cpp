// CE comb stage. The first pair cancels only with separately rounded pair sums.
// Each channel borrows its state for the call. The disabled channel stays intact.
#include "../../runtime/native_overrides/native_overrides.h"
#include <cassert>
#include <cstdio>
#include <cstring>

extern "C" void gta4_native_aud_fir8_delay_mix(CPU *);

alignas(16) static uint8_t memory[0x01810000];
uint8_t *g_gta4_mem_base = memory;

int main() {
    constexpr uint32_t obj = 0x1000, out = 0x2000, lp = 0x3000;
    constexpr uint32_t cb_idx = 0x3100, cb_buf = 0x3200, ap_idx = 0x3300, ap_buf = 0x3400;
    constexpr uint32_t n = 32;
    const float dry[] = {1, 2, -1, 0.5f};
    const float weights[][4] = {{16777216, 1, -16777216, -1}, {1, 1, 1, -1}, {-1, -1, -1, -1}, {1, 2, 1, 3}};
    constexpr float dots[] = {0, 2, -4, 7};
    std::memcpy(GTA4_PTR(obj + 0x10), dry, sizeof(dry));
    std::memcpy(GTA4_PTR(obj + 0x20), weights, sizeof(weights));
    auto table = [](uint32_t slot, uint32_t address) {
        wr32(obj + slot, 0x4000 + slot);
        wr32(0x4000 + slot, address);
    };
    table(0x60, cb_buf);
    table(0x64, lp);
    table(0x68, cb_idx);
    table(0x70, ap_buf);
    table(0x74, ap_idx);
    wr8(obj + 0xbc, 2);
    wr8(obj + 0xbe, 1);
    wr32(0x0180cd5c, 1);
    wrss(obj + 0x6c, 1);
    wrss(obj + 0x7c, 1);
    wrss(0x01805920, 0.5f);
    wrss(0x0180ce00, 0.25f);
    for (unsigned k = 0; k < 8; ++k) {
        const uint32_t ring = 0x5000 + k * 0x100;
        wr32(0x0180cda4 + 4 * k, n);
        wr32(cb_idx + 4 * k, 4 * k);
        wr32(cb_buf + 4 * k, ring);
        wrss(lp + 4 * k, float(k + 1));
        for (unsigned i = 0; i < n; ++i)
            wrss(ring + 4 * i, 1);
    }
    for (unsigned k = 0; k < 4; ++k) {
        wr32(0x0180cdc4 + 4 * k, n);
        wr32(ap_buf + 4 * k, 0x6000 + k * 0x100);
    }
    for (unsigned i = 0; i < n; ++i) {
        wrss(out + 4 * i, 4);
        wrss(out + 4 * (n + i), -3);
    }

    CPU c{}, expected{};
    c.ecx = obj;
    c.esp = 0x800;
    wr32(c.esp + 4, out);
    wr32(c.esp + 8, n);
    std::memcpy(&expected, &c, sizeof(c));
    expected.esp += 12;
    gta4_native_aud_fir8_delay_mix(&c);
    assert(!std::memcmp(&c, &expected, sizeof(c)));
    for (unsigned k = 0; k < 8; ++k) {
        assert(rdss(lp + 4 * k) == dots[3]);
        assert(rd32(cb_idx + 4 * k) == 4 * k);
        for (unsigned i = 0; i < n; ++i) {
            unsigned lane = i % 4;
            float state = i < 4 ? float(k + 1) : dots[3];
            uint32_t at = rd32(cb_buf + 4 * k) + 4 * ((4 * k + i) % n);
            assert(rdss(at) == state * dry[lane] + dots[lane] + 1);
        }
    }
    for (unsigned i = 0; i < n; ++i) {
        assert(rdss(out + 4 * i) == 8);
        assert(rdss(out + 4 * (n + i)) == -3);
        for (unsigned k = 0; k < 4; ++k) {
            assert(rd32(ap_idx + k * 4) == 0);
            assert(rdss(rd32(ap_buf + k * 4) + 4 * i) == (k % 2 ? -8 : 8));
        }
    }
    std::puts("PASS: FIR8 paired sums, feedback, ring wrap, channel mask and CPU state");
}
