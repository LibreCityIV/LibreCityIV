// Synthetic input for CE mixing and resampling. No playback device required.
#include "../../runtime/native_overrides/native_overrides.h"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <initializer_list>

alignas(16) static uint8_t memory[0x01979000];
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

static void interpolate(int32_t count, float step, float start, uint32_t lut, uint32_t out) {
    CPU c{}, expected;
    c.esp = 0x4000;
    c.eax = 0x12345678;
    c.xmm[0].u32[0] = 0xA5A5A5A5;
    memcpy(&expected, &c, sizeof(c));
    expected.esp += 4;
    wr32(c.esp + 4, static_cast<uint32_t>(count));
    wrss(c.esp + 8, step);
    wrss(c.esp + 12, start);
    wr32(c.esp + 16, lut);
    wr32(c.esp + 20, out);
    gta4_native_lut_lerp4(&c);
    assert(!memcmp(&c, &expected, sizeof(c)));
}

static void check_interpolation() {
    // End the table at the ASan redzone. No alignment beyond a float.
    constexpr uint32_t lut = sizeof(memory) - 65537 * 4, out = 0x10004;
    for (uint32_t i = 0; i <= 65536; ++i)
        wrss(lut + i * 4, float(int(i * 83 % 101) - 50) * .013f);
    for (int count : {-1, 0, 1, 4, 7, 8, 9, 127, 512}) {
        for (float step : {-.31f, .103f, 65535.25f, -65536.75f}) {
            const float start = -1.625f;
            float pos[] = {start, start + step, start + 2 * step, start + 3 * step};
            memset(GTA4_PTR(out - 4), 0xA5, 514 * 4);
            interpolate(count, step, start, lut, out);
            int i = 0;
            do {
                for (float &p : pos) {
                    int32_t whole = static_cast<int32_t>(p);
                    uint32_t addr = lut + 4 * static_cast<uint16_t>(whole);
                    float a = rdss(addr), b = rdss(addr + 4);
                    float expected = a + (b - a) * (p - whole);
                    assert(!memcmp(&expected, GTA4_PTR(out + 4 * i), 4));
                    p += 4 * step;
                    ++i;
                }
            } while (i < count);
            assert(rd32(out - 4) == 0xA5A5A5A5 && rd32(out + i * 4) == 0xA5A5A5A5);
        }
    }

    // Writing the last neighbour affects the next read, even within a group.
    constexpr uint32_t neighbour = out + 65536 * 4;
    wrss(neighbour - 4, 0);
    wrss(neighbour, 1);
    interpolate(8, 0, 65535.5f, out, neighbour);
    assert(rdss(neighbour) == .5f);
    for (int i = 1; i < 8; ++i) assert(rdss(neighbour + 4 * i) == .25f);
    // Only the three padded stores overlap the table.
    wrss(lut, 0);
    wrss(lut + 4, 1);
    interpolate(9, 0, .5f, lut, lut - 9 * 4);
    assert(rdss(lut) == .5f && rdss(lut + 4) == .75f && rdss(lut + 8) == .625f);
    puts("PASS: CE LUT signed positions, wrap, padded tails, overlapping stores and CPU state");
}

int main() {
    check_interpolation();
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

    // Even a zero gain must still multiply and accumulate each sample.
    // The signed zero in lane zero changes after its first increment.
    for (unsigned i = 0; i < 16; ++i) {
        wrss(src + i * 4, 1);
        wrss(dst + i * 4, -0.0f);
    }
    wrss(first, -0.0f);
    wrss(last, 0.0f);
    mix(src, dst, 16, 1);
    assert(rd32(dst) == 0x80000000u && rd32(dst + 16) == 0);

    wrss(first, 0.0f);
    wr32(src, 0x7f800000u);
    wrss(dst + 4, -0.0f);
    mix(src, dst, 16, 1);
    assert((rd32(dst) & 0x7fffffffu) > 0x7f800000u);
    assert(rd32(dst + 4) == 0);

    // The first row overwrites the next row's start gain before it is read.
    for (unsigned i = 0; i < 16; ++i) {
        wrss(src + i * 4, 1);
        wrss(first + i * 4, 0);
    }
    wrss(first, 0.5f);
    wrss(first + 4, 0.25f);
    wrss(last, 0.5f);
    wrss(last + 4, 0.75f);
    mix(src, first, 8, 2);
    assert(rdss(first + 4) == 0.75f);
    for (unsigned i = 8; i < 16; ++i) assert(rdss(first + i * 4) == 0.75f);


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
