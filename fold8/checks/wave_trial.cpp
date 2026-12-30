// Public Lab3 entry points with synthetic guest memory and no playback device.
#include "../../runtime/native_overrides/native_overrides.h"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <thread>

extern "C" bool gta4_wave_lab_begin(uint32_t);
extern "C" bool gta4_wave_lab_finish(FILE *);

alignas(64) static uint8_t memory[0x01979000];
uint8_t *g_gta4_mem_base = memory;
constexpr uint32_t src = 0x2000, dst = 0x4000, first = 0x1000, last = first + 16;

static void call(uint32_t n, uint32_t p1 = first, uint32_t from = src) {
    CPU c{};
    c.esp = 0x800;
    c.eax = 0xbeef;
    c.xmm[0].u32[0] = 0x7f800123;
    uint32_t args[] = {from, dst, n, 2, p1, last};
    std::memcpy(GTA4_PTR(c.esp + 4), args, sizeof(args));
    gta4_native_rage_wave_accum(&c);
    assert(c.esp == 0x804 && c.eax == 0xbeef && c.xmm[0].u32[0] == 0x7f800123);
}

static void alias(bool both) {
    wrss(dst, .5f);
    wrss(dst + 4, .25f);
    wrss(last, .5f);
    wrss(last + 4, both ? .75f : .25f);
    call(8, dst);
    assert(rdss(dst + 4) == .75f); // Row zero replaces the second start.
}

static void drive(unsigned limit) {
    for (unsigned i = 0; i < limit; ++i) {
        const float a = i % 7 ? 0.f : .125f;
        wrss(first, a);
        wrss(first + 4, a);
        wrss(last, i % 9 ? a : .5f);
        wrss(last + 4, i % 9 && i % 71 ? a : .25f);
        if (i % 997) {
            call(512);
        } else {
            // Padded row stride, unaligned data and overlapping input.
            call(9, first, dst + 5);
        }
    }
}

int main(int argc, char **argv) {
    wrss(0x019788E8, 1);
    wrss(0x01978A24, 2);
    wrss(0x01978A94, 3);
    wrss(0x01978AB8, 4);
    for (unsigned i = 0; i < 512; ++i) wrss(src + i*4, 1);
    assert(!gta4_wave_lab_begin(0));
    if (argc > 1) {
        // Seed 1092 starts at call one. The fifth call is always the proof.
        assert(gta4_wave_lab_begin(1092));
        for (int i = 0; i < 4; ++i) alias(true);
        if (!std::strcmp(argv[1], "partial")) {
            assert(!gta4_wave_lab_finish(stdout));
        } else if (!std::strcmp(argv[1], "worker")) {
            std::thread other([] { alias(false); });
            other.join();
            assert(!gta4_wave_lab_finish(stdout));
        } else {
            if (!std::strcmp(argv[1], "tiny")) {
                wr32(first, 1);
                wr32(last, 1);
                wr32(first + 4, 0x80000000);
                wr32(last + 4, 0);
                call(8);
            } else {
                alias(!std::strcmp(argv[1], "both"));
            }
            assert(gta4_wave_lab_finish(stdout));
        }
    } else {
        constexpr unsigned limit = 1500000;
        uint8_t expected[0x1100];
        drive(limit);
        std::memcpy(expected, memory + dst, sizeof(expected));
        std::memset(memory + dst, 0, sizeof(expected));
        assert(gta4_wave_lab_begin(0x71d62a39));
        assert(!gta4_wave_lab_begin(1));
        drive(limit);
        assert(!std::memcmp(expected, memory + dst, sizeof(expected)));
        assert(gta4_wave_lab_finish(stdout));
    }
    alias(false);
    assert(!gta4_wave_lab_begin(1) && !gta4_wave_lab_finish(stdout));
}
