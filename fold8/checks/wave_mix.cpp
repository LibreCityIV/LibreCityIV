// Synthetic input for the eight-sample CE mixer. No playback device required.
#include "../../runtime/native_overrides/native_overrides.h"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <initializer_list>

static uint8_t memory[0x01979000];
uint8_t *g_gta4_mem_base = memory;
constexpr uint32_t first = 0x3000, last = 0x3040;

static void mix(uint32_t src, uint32_t dst, uint32_t count, uint32_t rows) {
    CPU c{};
    c.esp = 0x4000;
    uint32_t args[] = {src, dst, count, rows, first, last};
    memcpy(GTA4_PTR(c.esp + 4), args, sizeof(args));
    gta4_native_rage_wave_accum(&c);
    assert(c.esp == 0x4004);
}

int main() {
    wrss(0x019788E8, 1);
    wrss(0x01978A24, 2);
    wrss(0x01978A94, 3);
    wrss(0x01978AB8, 4);
    constexpr uint32_t src = 0x1000, dst = 0x2000;
    // The product rounds to one. A fused multiply-add would leave -2^-46.
    wrss(first, 1.f + 0x1p-23f);
    wrss(last, rdss(first));
    wrss(src, 1.f - 0x1p-23f);
    wrss(dst, -1);
    mix(src, dst, 8, 1);
    assert(rdss(dst) == 0);

    // The next block can read the previous block's writes. Within each
    // block both halves must read their input before an overlapping store.
    for (uint32_t base : {src, src + 1}) {
        for (int i = 0; i < 18; ++i) wrss(base + 4 * i, 1);
        wrss(first, 1);
        wrss(last, 1);
        mix(base, base + 4, 9, 1);
        assert(rdss(base) == 1 && rdss(base + 68) == 1);
        for (int i = 1; i <= 16; ++i) assert(rdss(base + 4 * i) == (i == 9 ? 3 : 2));
    }

    wrss(first, 0);
    wrss(last, 1);
    wrss(first + 4, 1);
    wrss(last + 4, -1);
    for (int i = 0; i < 16; ++i) wrss(src + 4 * i, 1);
    memset(GTA4_PTR(dst), 0, 32 * sizeof(float));
    mix(src, dst, 16, 2);
    for (int i = 0; i < 16; ++i) {
        assert(rdss(dst + 4 * i) == i / 16.f);
        assert(rdss(dst + 64 + 4 * i) == 1.f - i / 8.f);
    }
    puts("PASS: CE mixer rounding, overlapping blocks, unaligned tail and stereo gain");
}
