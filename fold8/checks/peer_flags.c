// Narrow signed branches using the same flag helpers as GTA4Lifter.translate_opt.
#include "../../runtime/core/cpu.h"
#include <assert.h>
#include <stdio.h>

static __attribute__((noinline)) int test_jle(uint32_t x, int size) {
    CPU c = {0};
    c.of = 1;
    flags_logic_zsf(&c, x & x, size);
    return c.zf || c.sf != c.of;
}

static __attribute__((noinline)) int cmp_jle(uint32_t x, uint32_t y, int size) {
    CPU c = {0};
    flags_sub_no_pf(&c, x, y, size);
    return c.zf || c.sf != c.of;
}

int main(void) {
    unsigned checks = 0;
    for (unsigned x = 0; x <= UINT8_MAX; ++x) {
        assert(test_jle(x, 1) == ((int8_t)x <= 0));
        ++checks;
        for (unsigned y = 0; y <= UINT8_MAX; ++y) {
            assert(cmp_jle(x, y, 1) == ((int8_t)x <= (int8_t)y));
            ++checks;
        }
    }
    uint16_t values[] = {0, 1, 2, 0x7ffe, 0x7fff, 0x8000, 0xfffe, 0xffff};
    for (unsigned x = 0; x <= UINT16_MAX; ++x) {
        assert(test_jle(x, 2) == ((int16_t)x <= 0));
        ++checks;
        for (unsigned i = 0; i < sizeof(values)/sizeof(values[0]); ++i) {
            assert(cmp_jle(x, values[i], 2) == ((int16_t)x <= (int16_t)values[i]));
            ++checks;
        }
    }
    printf("PASS: %u signed TEST/CMP + JLE checks\n", checks);
}
