// Guest SSE rounding and conversions, independent of the host and the x87 CW.
#include <assert.h>
#include <stdlib.h>
#include <fenv.h>
#include <stdio.h>
#include <string.h>
#define GTA4_USE_LOCAL_MEM 1
#include "cpu.h"

_Static_assert(offsetof(CPU, xmm) == 144 && offsetof(CPU, ic) == 288,
               "Keep the AArch64 guest ABI unchanged");
static CPU a, b;

static void controls(void) {
    const XMM in = {.f32 = {.5f, -.5f, 1.5f, -1.5f}};
    const float expected[4][4] = {
        {0.f, -0.f, 2.f, -2.f}, {0.f, -1.f, 1.f, -2.f},
        {1.f, -0.f, 2.f, -1.f}, {0.f, -0.f, 1.f, -1.f}
    };
    const int host[] = { FE_TONEAREST, FE_DOWNWARD, FE_UPWARD, FE_TOWARDZERO };
    assert(cpu_get_mxcsr(&a) == 0x1f80 && cpu_get_mxcsr(&b) == 0x1f80);
    for (unsigned h = 0; h < 4; ++h) {
        assert(!fesetround(host[h]));
        for (unsigned rc = 0; rc < 4; ++rc) {
            uint32_t control = 0x1f80 | (rc << 13);
            cpu_set_fcw(&a, (uint16_t)(0x27f | ((3 - rc) << 10)));
            for (unsigned imm = 0; imm < 256; ++imm) {
                unsigned mode = (imm & 4) ? rc : (imm & 3);
                cpu_set_mxcsr(&a, control);
                a.xmm[0] = in;
                sse_roundps_c(&a, &a.xmm[0], a.xmm[0], imm);
                assert(!memcmp(a.xmm[0].f32, expected[mode], 16));
                assert(cpu_get_mxcsr(&a) == (control | ((imm & 8) ? 0 : 32)));
                XMM legacy = in;
                sse_roundps(&legacy, legacy, imm);
                assert(!memcmp(legacy.f32, expected[(imm & 4) ? 0 : (imm & 3)], 16));
            }
            XMM out = sse_cvtps2dq(&a, in);
            for (unsigned i = 0; i < 4; ++i) {
                assert(out.i32[i] == (int)expected[rc][i]);
                assert(sse_cvt_i32(&a, in.f32[i], 0) == out.i32[i]);
            }
            assert(cpu_get_mxcsr(&a) == (control | 0x20));
            assert(cpu_get_fcw(&a) == (0x27f | ((3 - rc) << 10)));
            assert(cpu_get_mxcsr(&b) == 0x1f80 && fegetround() == host[h]);
        }
    }
    assert(!fesetround(FE_TONEAREST));
    XMM special = {.u32 = {1, 0x80000001u, 0x7f800012u, 0xffc00042u}};
    cpu_set_mxcsr(&a, 0x1fc0);
    sse_roundps_c(&a, &special, special, 2);
    assert(special.u32[0] == 0 && special.u32[1] == 0x80000000u);
    assert(special.u32[2] == 0x7fc00012u && special.u32[3] == 0xffc00042u);
    assert(cpu_get_mxcsr(&a) == 0x1fc1);
    cpu_set_mxcsr(&a, 0x5fc0);
    assert(sse_cvt_i32(&a, 0x1p-149, 1) == 0);
    assert(sse_cvt_i32(&a, 0x1p-1074, 0) == 0);
    assert(cpu_get_mxcsr(&a) == 0x5fc0);
    assert(sse_cvt_i32(&a, 0x1p-149, 0) == 1);
    cpu_set_mxcsr(&a, 0x1f80);
    assert(sse_cvt_i32(&a, -0x1p31, 0) == INT32_MIN && cpu_get_mxcsr(&a) == 0x1f80);
    assert(sse_cvt_i32(&a, 2147483647.5, 0) == INT32_MIN && cpu_get_mxcsr(&a) == 0x1f81);
    assert(sse_cvt_i32(&a, 1.5, 0) == 2 && cpu_get_mxcsr(&a) == 0x1fa1);
    puts("PASS: MXCSR 4 host modes x 4 guest modes x 256 immediates, DAZ, flags, ABI");
}

#if defined(__x86_64__) && defined(__SSE4_1__)
// Reload the initial status before each instruction. In particular CVTPS2DQ
// could otherwise mask a missed invalid/precision flag in CVTSS2SI. Restore
// the original host MXCSR in the same asm block, including under Rosetta.
static void oracle(FILE *samples) {
    uint32_t seed = 0x821355acu;
    unsigned raised[4] = {0};
    for (unsigned i = 0; i < 65536; ++i) {
        XMM in, rounded, ints;
        for (int j = 0; j < 4; ++j)
            in.u32[j] = seed = seed * 1664525u + 1013904223u;
        // Vary rounding, DAZ and both pre-existing sticky bits independently.
        uint32_t guest = 0x1f80u | ((i & 3u) << 13) | ((i & 4u) << 4) | ((i >> 10) & 0x21u);
        uint32_t host, status[4], actual_status[4];
        int32_t si, di;
        __asm__ volatile ("stmxcsr %[saved]; ldmxcsr %[control];"
                          "movups %[src], %%xmm0; roundps $4, %%xmm0, %%xmm1;"
                          "stmxcsr %[s0]; movups %%xmm1, %[res];"
                          "ldmxcsr %[control]; cvtps2dq %%xmm0, %%xmm1;"
                          "stmxcsr %[s1]; movups %%xmm1, %[packed];"
                          "ldmxcsr %[control]; cvtss2si %%xmm0, %[single]; stmxcsr %[s2];"
                          "ldmxcsr %[control]; cvtsd2si %%xmm0, %[wide]; stmxcsr %[s3];"
                          "ldmxcsr %[saved]"
                          : [saved]"=&m"(host), [res]"=&m"(rounded), [packed]"=&m"(ints),
                            [single]"=&r"(si), [wide]"=r"(di), [s0]"=&m"(status[0]),
                            [s1]"=&m"(status[1]), [s2]"=&m"(status[2]), [s3]"=m"(status[3])
                          : [control]"m"(guest), [src]"m"(in)
                          : "xmm0", "xmm1", "memory");
        if (samples) {
            assert(fwrite(&guest, 4, 1, samples) == 1);
            assert(fwrite(&in, 16, 1, samples) == 1);
            assert(fwrite(&rounded, 16, 1, samples) == 1);
            assert(fwrite(&ints, 16, 1, samples) == 1);
            assert(fwrite(&si, 4, 1, samples) == 1);
            assert(fwrite(&di, 4, 1, samples) == 1);
            assert(fwrite(status, sizeof(status), 1, samples) == 1);
        }
        cpu_set_mxcsr(&a, guest);
        XMM actual;
        sse_roundps_c(&a, &actual, in, 4);
        actual_status[0] = cpu_get_mxcsr(&a);
        cpu_set_mxcsr(&a, guest);
        XMM converted = sse_cvtps2dq(&a, in);
        actual_status[1] = cpu_get_mxcsr(&a);
        cpu_set_mxcsr(&a, guest);
        int32_t single = sse_cvt_i32(&a, in.f32[0], 1);
        actual_status[2] = cpu_get_mxcsr(&a);
        cpu_set_mxcsr(&a, guest);
        int32_t wide = sse_cvt_i32(&a, in.f64[0], 0);
        actual_status[3] = cpu_get_mxcsr(&a);
        for (unsigned j = 0; j < 4; ++j) {
            if (actual_status[j] != status[j]) {
                fprintf(stderr, "MXCSR sample %u op %u initial=%x actual=%x x86=%x\n",
                        i, j, guest, actual_status[j], status[j]);
                abort();
            }
            raised[j] |= status[j] & ~guest;
        }
        if (memcmp(&actual, &rounded, 16) || memcmp(&converted, &ints, 16) ||
            single != si || wide != di) {
            fprintf(stderr, "Mismatch at %u MXCSR=%x input=%08x actual=%08x ref=%08x\n",
                    i, guest, in.u32[0], actual.u32[0], rounded.u32[0]);
            abort();
        }
    }
    for (unsigned j = 0; j < 4; ++j) assert(raised[j] == 0x21u);
    puts("PASS: ROUNDPS/CVTPS2DQ/CVTSS2SI/CVTSD2SI 65536 x86 inputs, 262144 MXCSR results");
}
#endif

int main(int argc, char **argv) {
    controls();
#if defined(__x86_64__) && defined(__SSE4_1__)
    FILE *samples = argc > 1 ? fopen(argv[1], "wbx") : NULL;
    assert(argc == 1 || samples);
    oracle(samples);
    if (samples) assert(!fclose(samples));
#else
    (void)argc;
    (void)argv;
#endif
}
