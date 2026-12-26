/* CE on Mac. Real task transition, constructors and candidate-list building.
 * Synthetic jump targets, player, floor, skeleton and clip catalogue.
 * Stop at the selector entry. No animation, clearance test or device. */
#include "dispatch.h"
#include <assert.h>
#include <stdio.h>

uint8_t *g_gta4_mem_base;
uint32_t g_image_delta;
static CPU cpu;
enum {
    STACK=0x200000, PED=0x10a00, TASK=0x20000, OLD=0x22000, MANAGER=0x24000,
    VT=0x26000, ITEMS=0x28000, LIST=0x30000, SKEL=0x31000, MODEL=0x32000, REF=0x33000
};
static unsigned mode, extra, calls;
static const unsigned types[] = {2, 0, 5};
static const uint32_t speeds[] = {0x64, UINT32_MAX, UINT32_MAX};

void gta4_dispatch_ic_slow(CPU *c, uint32_t target, gta4_ic_slot_t *slot) {
    (void)slot;
    if (target == 1) {
        assert(c->ecx == OLD);
        GTA4_RET_CDECL(c, 0x838);
    } else {
        assert(c->ecx == PED && target == 2);
        GTA4_RET_CDECL(c, 0);
    }
}
void dispatch_jmp(CPU *c, uint32_t va) { (void)c; (void)va; abort(); }
void gta4_native_Matrix34_Set(CPU *c) { (void)c; abort(); }
#define UNEXPECTED(name) void name(CPU *c) { (void)c; abort(); }
UNEXPECTED(L_00E05C70)
UNEXPECTED(L_00E0C2E0)
UNEXPECTED(L_013ADF20)
UNEXPECTED(L_01669DF0)
UNEXPECTED(L_01669EF0)
UNEXPECTED(L_0166A180)
UNEXPECTED(L_0166F850)
UNEXPECTED(L_0178C099)
UNEXPECTED(L_013C0750)
UNEXPECTED(L_013C44A0)
UNEXPECTED(L_014A26E0)
UNEXPECTED(L_01206D30)
UNEXPECTED(L_015FE970)

/* No next-task override. Allocate one task in a synthetic pool. */
void L_0178F6CE(CPU *c) { GTA4_RET_CDECL(c, 0); }
void L_00E29940(CPU *c) { GTA4_RET_CDECL(c, TASK); }
void L_01508EC0(CPU *c) { GTA4_RET_CDECL(c, TASK); }
void L_00E57C10(CPU *c) { wr32(c->ecx, 0); GTA4_RET_CDECL_VOID(c); }
void L_013E4510(CPU *c) { wr32(GTA4_ARG(c, 3), !(extra & 1)); GTA4_RET_CDECL(c, 1); }

/* Provide the group and ID requested by CE in the order actually appended.
 * The optional model-specific clip and two optional floor clips vary independently. */
void L_015FF7D0(CPU *c) {
    uint32_t group = GTA4_ARG(c, 0), clip = GTA4_ARG(c, 1);
    assert(clip <= 0xff && GTA4_ARG(c, 2) == (clip == 0xf));
    uint32_t item = ITEMS + 16 * clip;
    wr32(item, group);
    wr32(item + 4, clip);
    GTA4_RET_CDECL(c, clip == 0xf && !(extra & 2) ? 0 : item);
}
void L_01689A10(CPU *c) {
    unsigned n = rd16(c->ecx + 4);
    assert(n < 16);
    wr32(c->ecx, LIST);
    wr16(c->ecx + 4, n + 1);
    wr16(c->ecx + 6, 16);
    GTA4_RET_STDCALL(c, 1, LIST + 4*n);
}
void L_00D91250(CPU *c) { GTA4_RET_CDECL_VOID(c); }
void L_01206C00(CPU *c) { wr32(c->ecx, 0); wr32(c->ecx + 12, 0); GTA4_RET_CDECL_VOID(c); }
void L_015FF690(CPU *c) { GTA4_RET_CDECL(c, REF); }

static void expect_item(unsigned index, unsigned group, unsigned clip) {
    uint32_t item = rd32(LIST + 4*index);
    assert(item && rd32(item) == group && rd32(item + 4) == clip);
}

void L_016013E0(CPU *c) {
    uint32_t sp = c->esp, frame = c->ebp, choose = rd32(frame);
    uint32_t list = rd32(sp + 8), task = rd32(sp + 0x20), ped = rd32(sp + 0x24);
    assert(task == TASK && ped == PED && rd32(task) == GVA(0x0186D68C));
    assert(rd32(sp) == 0x015FF524 && (frame & ~15u) == sp + 0xc0 && rd32(frame + 4) == 0x01671F32);
    assert(choose == frame + 0xe4 && rd32(choose + 4) == 0x01676258);
    assert(rd32(choose + 8) == ped && rd32(sp + 4) == sp + 0x70 && list == frame + 0x34);
    assert(rd32(sp + 12) == task + 0x2c && rd32(sp + 16) == task + 0x28);
    assert(rd32(sp + 20) == frame + 0x7c && rd32(sp + 24) == frame + 0x80);
    assert(rd32(sp + 28) == choose + 0x70 && rd32(choose + 12) == choose + 0x70);
    assert(rd32(task + 0x24) == types[mode] && rd32(task + 0x38) == speeds[mode]);
    assert(!rd32(task + 0x1c) && !rd32(task + 0x20) && !rd8(task + 0x3e));
    assert(rd32(task + 0x28) == UINT32_MAX && rd32(task + 0x2c) == UINT32_MAX);
    assert(rd32(task + 0x30) == UINT32_MAX && !rd32(task + 0x40) && !rd32(task + 0x50));
    assert(rd32(list) == LIST);
    unsigned n = 0;
    if (types[mode] == 5) {
        expect_item(n++, 0x2b, 0xa8);
        expect_item(n++, 0x2b, 0xaa);
        expect_item(n++, 3, 0x5d);
    } else {
        if (extra & 1) {
            expect_item(n++, 3, 0x61);
            expect_item(n++, 3, 0x62);
        }
        if (extra & 2) expect_item(n++, 7, 0xf);
        for (unsigned clip = 0x5c; clip <= 0x60; ++clip) expect_item(n++, 3, clip);
        expect_item(n++, 4, 0x63);
    }
    assert(n == rd16(list + 4));
    printf("type=%u speed=%x forced=0 extras=%u candidates=%u\n", types[mode], speeds[mode], extra, n);
    ++calls;
    GTA4_RET_CDECL(c, 1);
}

#include "getup_generated.h"

static void probe(void) {
    memset(GTA4_PTR(TASK), 0xa5, 0x100);
    cpu.esp = STACK;
    cpu.ecx = MANAGER;
    if (mode == 0) {
        push32(&cpu, PED);
        push32(&cpu, 0xdeadbeef);
        L_0166F320(&cpu); /* ragdoll state -> task 0x845 */
    } else if (mode == 1) {
        push32(&cpu, PED);
        push32(&cpu, 0x83a);
        push32(&cpu, 0xdeadbeef);
        L_0166F3E0(&cpu); /* previous test's constructor */
    } else {
        cpu.ecx = TASK;
        push32(&cpu, UINT32_MAX);
        push32(&cpu, 5);
        push32(&cpu, 0xdeadbeef);
        L_01669D70(&cpu); /* special mode used at 0165BBE6 */
    }
    assert(cpu.esp == STACK && cpu.eax == TASK);
    cpu.ecx = TASK;
    push32(&cpu, STACK + 0x60);
    push32(&cpu, PED);
    push32(&cpu, 0x01676258);
    L_01671B60(&cpu);
    assert(cpu.esp == STACK && R8L(cpu.eax));
}

int main(void) {
    g_gta4_mem_base = calloc(1, 1u << 26);
    assert(g_gta4_mem_base);
    wr32(MANAGER + 8, OLD);
    wr32(OLD, VT);
    wr32(VT + 12, 1);
    wr32(VT + 0xa0, 2);
    wr32(PED, VT);
    wr32(PED + 0x38, 1);
    wr32(PED + 0x7b4, 1);
    wr8(PED + 0x219, 1);
    wr32(PED + 0xa80, MODEL);
    wr32(MODEL + 0x3c, 7);
    wr8(PED + 0xf4, 0x20);
    wr32(PED + 0x100, SKEL);
    wr32(SKEL + 4, MODEL);
    wr16(MODEL + 0x14, 0x50);
    /* Two dispatch destinations checked against the stock CE table, indexed from 0x83a. */
    wr32(GVA(0x0166F7A8) + (0x845 - 0x83a)*4, GVA(0x0166F562));
    wr32(GVA(0x0166F7A8), GVA(0x0166F4A9));
    for (extra = 0; extra < 4; ++extra)
        for (mode = 0; mode < 3; ++mode) probe();
    assert(calls == 12);
    free(g_gta4_mem_base);
    puts("PASS 12 CE getup lists, 7 translated functions, synthetic world");
    return 0;
}
