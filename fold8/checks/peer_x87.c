// Compiled in a temporary directory. Only synthetic data and trusted local leaves.
#define GTA4_USE_LOCAL_MEM 1
#include "cpu.h"
#include "cpu_fpu_ext.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static uint8_t arena[0x2000000];
uint8_t *g_gta4_mem_base = arena;
uint32_t g_image_delta;
#include "leaves.inc"

int main(void) {
    uint32_t input[20];
    while (fread(input, sizeof(input), 1, stdin) == 1) {
        assert(input[0] < sizeof(pairs)/sizeof(pairs[0]));
        for (int k = 0; k < 2 && pairs[input[0]][k]; k++) {
            CPU c = {0};
            c.esp = 0x18000;
            c.ecx = 0x20000;
            cpu_set_fcw(&c, input[1]);
            memset(arena+0x17ff0, 0, 32);
            memset(arena+0x19d909c, 0, 12);
            for (int j = 2; j < 20; j += 2) {
                assert(input[j] <= sizeof(arena)-4);
                memcpy(arena+input[j], &input[j+1], 4);
            }
            pairs[input[0]][k](&c);
            uint32_t regs[] = {c.eax, c.ebx, c.ecx, c.edx, c.esi, c.edi, c.ebp, c.esp,
                               cpu_get_fcw(&c), (uint32_t)c.fpu_top};
            fwrite(regs, sizeof(regs), 1, stdout);
            fwrite(&c.xmm[0], 16, 1, stdout);
            fwrite(arena+0x17ff0, 32, 1, stdout);
            fwrite(arena+0x19d909c, 12, 1, stdout);
        }
    }
    return ferror(stdin) || ferror(stdout);
}
