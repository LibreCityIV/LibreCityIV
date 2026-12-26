// Synthetic x87 conversions in both memory modes, independent of host rounding.
#include "../../runtime/core/cpu.h"
#include <assert.h>
#include <fenv.h>
#include <stdio.h>
#pragma STDC FENV_ACCESS ON

static uint8_t arena[64];
uint8_t *g_gta4_mem_base = arena;

int main(void) {
    uint8_t *const _gta4_m = arena;
    static const int modes[] = { FE_TONEAREST, FE_DOWNWARD, FE_UPWARD, FE_TOWARDZERO };
    static const double values[] = { 1.5, 2.5, -1.5, -2.5, 1.75, -1.75 };
    static const int expected[4][6] = {
        {2, 2, -2, -2, 2, -2}, {1, 2, -2, -3, 1, -2},
        {2, 3, -1, -2, 2, -1}, {1, 2, -1, -2, 1, -1}
    };
    CPU cpu = {0}, other = {0};
    int saved = fegetround();
    for (unsigned host = 0; host < 4; ++host) {
        assert(fesetround(modes[host]) == 0);
        for (unsigned rc = 0; rc < 4; ++rc) {
            uint16_t cw = 0x027f | (rc << 10);
            cpu_set_fcw(&cpu, cw);
            assert(cpu_get_fcw(&cpu) == cw && cpu_get_fcw(&other) == 0x027f);
            for (unsigned i = 0; i < 6; ++i) {
                double x = values[i];
                int v = expected[rc][i];
                assert(fpu_rndint(&cpu, x) == v);
                wri16_c(&cpu, 1, x);
                wri32_c(&cpu, 3, x);
                wri64_c(&cpu, 7, x);
                assert((int16_t)rd16(1) == v && (int32_t)rd32(3) == v && (int64_t)rd64(7) == v);
                wri16_trunc(1, x);
                wri32_trunc(3, x);
                wri64_trunc(7, x);
                v = expected[3][i];
                assert((int16_t)rd16(1) == v && (int32_t)rd32(3) == v && (int64_t)rd64(7) == v);
            }
            const double invalid[] = { NAN, INFINITY, -INFINITY, 0x1p63, -0x1.1p63 };
            for (unsigned i = 0; i < 5; ++i) {
                assert(fpu_to_i16(&cpu, invalid[i]) == INT16_MIN);
                assert(fpu_to_i32(&cpu, invalid[i]) == INT32_MIN);
                assert(fpu_to_i64(&cpu, invalid[i]) == INT64_MIN);
            }
            assert(fpu_to_i16(&cpu, 32768.) == INT16_MIN);
            assert(fpu_to_i32(&cpu, 2147483648.) == INT32_MIN);
            assert(fpu_to_i64(&cpu, 0x1.fffffffffffffp62) == INT64_MAX - 1023);
            assert(signbit(fpu_rndint(&cpu, -0.0)));
            assert(fegetround() == modes[host]);
        }
    }
    assert(fesetround(saved) == 0);
    puts("PASS x87: 4 host modes x 4 control words, 16/32/64 bits, ties, NaN, infinity, overflow");
}
