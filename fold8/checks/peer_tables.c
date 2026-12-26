// Log attempts to dispatch to an unregistered interior address without executing them.
#define GTA4_USE_LOCAL_MEM 1
#include "cpu.h"
#include <assert.h>
#include <setjmp.h>
#include <stdio.h>
#include <string.h>
static uint8_t arena[0x2000000];
uint8_t *g_gta4_mem_base = arena;
uint32_t g_image_delta;
static uint32_t fallback;
static jmp_buf on_missing;
static int in_caller;
void dispatch_jmp(CPU *c, uint32_t va) {
    (void)c;
    fallback = va;
    if (in_caller) longjmp(on_missing, 1);
}
#include "switch.inc"

static void run_string(const uint8_t *text, int trial) {
    static CPU c;
    c = (CPU){0};
    c.esp = 0x18000;
    const uint32_t stack[] = {0x11000, 0x20000, 16};
    memcpy(arena+c.esp, stack, sizeof(stack));
    memcpy(arena+0x20000, text, 32);
    fallback = 0;
    if (!setjmp(on_missing)) {
        if (trial) test_caller(&c);
        else L_0129A440(&c);
    }
    uint32_t result[] = {fallback, c.esp};
    fwrite(result, sizeof(result), 1, stdout);
    fwrite(arena+0x20000, 32, 1, stdout);
}

int main(void) {
    uint32_t header[3], value;
    assert(fread(header, sizeof(header), 1, stdin) == 1);
    assert(header[0] < sizeof(arena) && header[1] <= sizeof(arena) - header[0]);
    assert(fread(arena+header[0], header[1], 1, stdin) == 1);
    for (uint32_t i = 0; i < header[2]; ++i) {
        assert(fread(&value, sizeof(value), 1, stdin) == 1);
        for (int k = 0; k < 2; k++) {
            CPU c = {0};
            c.esp = 0x18000;
            fallback = 0;
            memcpy(arena+c.esp+4, &value, 4);
            if (k) expanded(&c);
            else L_0129A490(&c);
            uint32_t result[] = {c.eax, c.ecx, c.esp, fallback};
            fwrite(result, sizeof(result), 1, stdout);
        }
    }
    in_caller = 1;
    uint8_t text[32];
    while (fread(text, sizeof(text), 1, stdin) == 1) {
        run_string(text, 0);
        run_string(text, 1);
    }
    return ferror(stdin) || ferror(stdout);
}
