/* Boundary checks without any game input. The optional motion_dodge.py
 * exercise also runs both real sides of this call in the CE translation. */
#include "cpu.h"
#include <assert.h>

void __wrap_L_0172D6A0(CPU *c);

enum { ACTION = 0x100, PAD = 0x400, CONTROL = PAD + 0x2A88, RING = 0x3000, SP = 0x3400 };
static uint8_t arena[0x4000];
uint8_t *g_gta4_mem_base = arena;
static CPU cpu;
static unsigned calls, expired;
static uint32_t stock;

void __real_L_0172D6A0(CPU *c) {
    ++calls;
    wr32(c->esp + 4, 0x1234); /* CE uses this for the x87 conversion */
    c->esp += 16;
    c->eax = stock;
    c->ecx = expired;
}

static void check(unsigned expected) {
    unsigned previous = calls;
    cpu.ecx = ACTION + 0x48;
    cpu.esp = SP;
    wr32(SP + 4, PAD);
    __wrap_L_0172D6A0(&cpu);
    assert(calls == previous + 1 && cpu.esp == SP + 16 && cpu.ecx == expired);
    assert(cpu.eax == (0x8000 | expected));
    assert(rd32(SP + 4) == 0x1234);
}

int main(void) {
    wr32(SP, 0x0172FBE0);
    wr32(ACTION + 4, 20);
    wr32(ACTION + 12, 1);
    wr32(ACTION + 0x38, 0xE2E6A20D);
    wr32(ACTION + 0x3C, 0x3B8F078A);
    wr32(ACTION + 0x44, 1);
    wr32(ACTION + 0x48, 1);
    wr32(ACTION + 0x4C, 6);
    wr32(ACTION + 0x50, 5);
    wr32(ACTION + 0x5C, 0x3E4CCCCD);
    wr32(ACTION + 0x8C, 1);
    wr32(ACTION + 0xC8, 0x4B84D107);
    wr32(CONTROL + 12, RING);
    stock = 0x8000;
    for (expired = 0; expired < 64; ++expired) {
        uint32_t a = RING + 8 * expired;
        uint32_t b = RING + 8 * ((expired + 1) & 63);
        uint32_t head = (expired + 2) & 63;
        wr8(CONTROL + 8, head);
        wr32(a + 4, 967);
        wr32(b + 4, 1000);
        wr32(RING + head * 8 + 4, 1200);
        for (int invert = 0; invert <= 255; invert += 255) {
            wr8(CONTROL + 4, invert);
            wr8(a, 127 ^ invert);
            wr8(b, 128 ^ invert);
            check(1);
            wr8(b, 127 ^ invert);
            check(0);
            wr8(a, 128 ^ invert);
            check(0);
            wr8(b, 128 ^ invert);
            check(0);
        }
    }

    expired = 63;
    wr8(CONTROL + 4, 0);
    wr8(RING + 63 * 8, 0);
    wr8(RING, 255);
    check(1);
    uint32_t fields[] = {SP, ACTION + 4, ACTION + 12, ACTION + 0x38, ACTION + 0x3C,
                         ACTION + 0x48, ACTION + 0x4C, ACTION + 0x50, ACTION + 0x5C,
                         ACTION + 0x60, ACTION + 0x8C, ACTION + 0xC8};
    for (unsigned i = 0; i < sizeof(fields) / sizeof(fields[0]); ++i) {
        uint32_t addr = fields[i], save = rd32(addr);
        wr32(addr, save ^ 1);
        check(0);
        wr32(addr, save);
    }
    wr32(RING + 12, 1201);
    check(0);
    wr32(RING + 12, 999);
    check(0);
    wr32(RING + 12, 1180);
    wr32(RING + 63 * 8 + 4, 0);
    check(0);
    wr32(RING + 63 * 8 + 4, 799);
    check(0);
    wr32(RING + 63 * 8 + 4, 967);
    check(1);
    wr8(CONTROL + 8, 64);
    check(0);
    wr8(CONTROL + 8, 1);
    expired = 64;
    check(0);
    expired = 63;
    wr32(CONTROL + 12, 0);
    check(0);
    stock = 0x8001;
    check(1);
    return 0;
}
