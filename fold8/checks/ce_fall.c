/* Only the host-side association. motion_fall_scope.py exercises the real
 * CE task construction, copy and dispatch with the owner's executable. */
#include "mem.h"
#include <assert.h>

void __wrap_L_01659FB0(CPU *);
int gta4_paired_fall(CPU *);

static uint8_t arena[0x1c00000];
uint8_t *g_gta4_mem_base = arena;
enum { SP=0x100, BP=0x200, INFO=0x300, PLAYER=0x1000, NPC=0x2000, ACTION=0x3000,
       CLIP=0x4000, RESULT=0x5000, EVENT=0x6000, COPY=0x7000, OTHER=0x8000 };
static unsigned calls;

int gta4_mem_query(uint32_t p, uint32_t *base, uint32_t *size, int *prot) {
    *base = 0;
    *size = sizeof arena;
    *prot = GTA4_PROT_READ;
    return p < sizeof arena;
}

void __real_L_01659FB0(CPU *c) {
    ++calls;
    c->eax = c->ecx;
    c->ecx = c->esi = c->edi = 0;
    c->esp += 0x20;
}

static void construct(uint32_t task, uint32_t caller, uint32_t src) {
    CPU c = {.ecx=task, .esp=SP, .ebp=BP, .esi=CLIP, .edi=src};
    wr32(SP, caller);
    unsigned prev = calls;
    __wrap_L_01659FB0(&c);
    assert(calls == prev + 1 && c.eax == task && !c.ecx && c.esp == SP + 0x20);
}

static void setup(int left) {
    memset(arena, 0, 0x9000);
    wr32(0x01B38808, INFO);
    wr32(INFO + 0x598, PLAYER);
    wr32(BP + 4, 0x0166472A);
    wr32(BP + 12, NPC);
    wr32(SP + 0x24, ACTION);
    wr32(ACTION + 0x14, RESULT);
    wr32(ACTION + 0x1c, PLAYER);
    wr32(ACTION + 0x24, CLIP);
    wrss(ACTION + 0x54, 200.f);
    wr32(RESULT, left ? 0x62223371 : 0x0EF75F3D);
    wr32(CLIP + 0x10, 609);
    wr32(CLIP + 12, left ? 476 : 475);
    wr32(CLIP + 0x40, 1);
    wr16(CLIP + 0x44, 1);
    wr32(CLIP + 0x74, 0x200);
    wr32(EVENT + 0x18, 609);
    wr32(EVENT + 0x1c, left ? 476 : 475);
    wr32(EVENT + 0x2c, PLAYER);
    memcpy(arena + COPY, arena + EVENT, 0x58);
    wr32(COPY + 8, OTHER);
    wr32(SP + 0x1c, 0x0151144A);
}

static int take(uint32_t task, uint32_t ped) {
    CPU c = {.ebx=task, .edi=ped, .esp=SP};
    return gta4_paired_fall(&c);
}

int main(void) {
    for (int left=0; left<=1; ++left) {
        for (unsigned test=0; test<13; ++test) {
            setup(left);
            if (test == 1) wr32(BP + 4, 0);
            if (test == 2) wr32(ACTION + 0x24, OTHER);
            if (test == 3) wr32(RESULT, 0);
            if (test == 4) wrss(ACTION + 0x54, 150.f);
            if (test == 5) wr8(ACTION + 0x5c, 128);
            if (test == 6) wr32(CLIP + 0x74, 0);
            if (test == 7) wr32(CLIP + 12, left ? 475 : 476);
            if (test == 8) wr32(SP + 0x24, 0xfffffff0);
            if (test == 9) wrss(NPC + 0x1f0, 1.f);
            if (test == 10) wr32(ACTION + 0x1c, OTHER);
            if (test == 11) wr8(NPC + 0x219, 1);
            if (test == 12) wr32(0x01B66FD4, 1);
            construct(EVENT, 0x014F16A7, 0);
            wr32(0x01B66FD4, 0);
            construct(COPY, 0x0165A893, EVENT);
            assert(!take(EVENT, NPC) && !take(OTHER, NPC));
            assert(take(COPY, NPC) == !test);
            assert(!take(COPY, NPC));
        }
        for (unsigned test=0; test<11; ++test) {
            setup(left);
            construct(EVENT, 0x014F16A7, 0);
            if (test == 1) construct(EVENT, 0x0154DB57, 0);
            construct(COPY, 0x0165A893, test == 2 ? OTHER : EVENT);
            if (test == 3) construct(COPY, 0x014107EA, 0);
            if (test == 4) wr32(SP + 0x1c, 0);
            if (test == 5) wr8(0x01B6923C, 1);
            if (test == 6) wr32(INFO + 0x598, OTHER);
            if (test == 7) wr32(COPY + 0x1c, left ? 475 : 476);
            if (test == 8) wr8(COPY + 0x28, 1);
            if (test == 9) wr32(COPY + 8, 0);
            if (test == 10) construct(OTHER, 0x0165A893, COPY);
            assert(!take(COPY, test ? NPC : OTHER));
            wr8(0x01B6923C, 0);
            setup(left);
            assert(!take(COPY, NPC));
        }
    }
}
