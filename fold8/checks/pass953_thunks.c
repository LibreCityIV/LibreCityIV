/* Host-only ABI probe. Real lifted record, slot and camera query logic.
 * The pools, streaming and action endpoints are synthetic. No world tick. */
#include "dispatch.h"
#include <assert.h>
#include <stdio.h>

uint8_t *g_gta4_mem_base;
uint32_t g_image_delta;
static CPU cpu;
enum {
    RR = 0x10000, CTX = 0x20000, OUT = CTX + 96, POOL = 0x90000, TAG = 0x91000,
    VT = 0x92000, BASE = 0x100000, STRIDE = 0x2200, CAR = BASE + 3 * STRIDE,
    HANDLE = 0x34d, CAM = 0x107, ROOT = 0x208, RECORD = 953,
    CAM_POOL = 0x93000, CAM_TAG = 0x94000, CAM_BASE = 0x200000, CAM_STRIDE = 0x400,
    /* Put the recording in slot one so an ID lookup falling back to zero fails. */
    ENTRY = 0x01FE7A20, ACTIVE = 0x01FE7890, VEHICLES = 0x01FE7650, CLOCK = 0x01FE77D0
};

/* The vehicle's virtual predicate is false. Do not enter the AI path. */
void gta4_dispatch_ic_slow(CPU *c, uint32_t target, gta4_ic_slot_t *slot) {
    (void)slot;
    assert(target == 1 && c->ecx == CAR);
    GTA4_RET_CDECL(c, 0);
}
void L_012F7280(CPU *c) { assert(c->ecx == CAR); GTA4_RET_STDCALL_VOID(c, 1); }
void L_012F73E0(CPU *c) { assert(c->ecx == CAR); GTA4_RET_STDCALL_VOID(c, 1); }
void L_013C4130(CPU *c) { assert(c->ecx == CAR); GTA4_RET_CDECL_VOID(c); }
void L_014BB2A0(CPU *c) { assert(GTA4_ARG(c, 0) == CAR); GTA4_RET_CDECL_VOID(c); }
static unsigned releases;
void L_01268730(CPU *c) {
    assert(GTA4_ARG(c, 0) == 1 && !rd8(ENTRY + 12));
    ++releases;
    GTA4_RET_CDECL_VOID(c);
}
#define UNEXPECTED(fn) void fn(CPU *c) { (void)c; abort(); }
UNEXPECTED(L_00E29940)
UNEXPECTED(L_01509750)
UNEXPECTED(L_01511480)
UNEXPECTED(L_014B9AE0)
UNEXPECTED(L_01789151)

/* Camera endpoints inspect the translated x86 arguments. Boolean parameters
 * occupy the low byte, even though each script argument is a full word. */
static uint32_t called;
static void camera(CPU *c, uint32_t fn, unsigned n, unsigned bools) {
    assert(!called && rd32(CTX + 4) == n);
    called = fn;
    for (unsigned i = 0; i < n; ++i) {
        uint32_t arg = rd32(CTX + 32 + 4*i);
        if (bools & (1u << i)) assert((GTA4_ARG(c, i) & 255) == !!arg);
        else assert(GTA4_ARG(c, i) == arg);
    }
}
#define CAMERA(fn, n, bools) void L_##fn(CPU *c) { \
    camera(c, 0x##fn, n, bools); GTA4_RET_CDECL(c, 0xabcdef01u); }
CAMERA(015181B0, 1, 0) /* DESTROY_CAM */
CAMERA(015194E0, 4, 0) /* SET_CAM_POS */
CAMERA(015199A0, 4, 0) /* POINT_CAM_AT_COORD */
CAMERA(01519080, 2, 0) /* SET_CAM_FOV */
CAMERA(01518F80, 2, 2) /* SET_CAM_ACTIVE */
CAMERA(01519530, 2, 2) /* SET_CAM_PROPAGATE */
CAMERA(01519B30, 2, 3) /* ACTIVATE_SCRIPTED_CAMS */
void L_01518100(CPU *c) {
    camera(c, 0x01518100, 2, 0);
    wr32(GTA4_ARG(c, 1), CAM);
    GTA4_RET_CDECL_VOID(c);
}

#include "pass953_generated.h"

/* Same ctx layout as fold_drive_native. Poison the out pointer's storage. */
static uint32_t run(gta4_lifted_fn fn, const uint32_t *args, size_t count) {
    called = 0;
    cpu.esp = CTX;
    memset(GTA4_PTR(CTX), 0, 96);
    memset(GTA4_PTR(OUT), 0xff, 12);
    wr32(CTX, CTX + 16);
    wr32(CTX + 4, count);
    wr32(CTX + 8, CTX + 32);
    memcpy(GTA4_PTR(CTX + 32), args, count * 4);
    push32(&cpu, CTX);
    push32(&cpu, 0x0efffffe);
    fn(&cpu);
    assert(cpu.esp == CTX - 4);
    return rd32(CTX + 16);
}
#define CALL(fn, ...) run(L_##fn, (const uint32_t[]){__VA_ARGS__}, \
                          sizeof((const uint32_t[]){__VA_ARGS__}) / 4)
static uint32_t bits(float f) {
    uint32_t u;
    memcpy(&u, &f, 4);
    return u;
}

static void samples(void) {
    assert(fread(GTA4_PTR(RR), 32, 22, stdin) == 22 && fgetc(stdin) == EOF);
    wr32(0x01FEFB90, 2);
    wr32(ENTRY, RECORD);
    wr32(ENTRY + 4, RR);
    wr32(ENTRY + 8, 22 * 32);
    assert(CALL(015565C0, RECORD) == 1 && CALL(015565C0, 9999) == 0);
    assert(CALL(01556400, RECORD) == bits(5451.f));
    unsigned point = 0;
    for (int ms = 0; ms <= 5460; ++ms) {
        while (point < 21 && rd32(RR + (point+1)*32) < (unsigned)ms) ++point;
        /* Script Vector3 uses a fixup table. A direct call updates the scratch
         * vector at ctx+32 and registers OUT but never writes to OUT itself. */
        assert(CALL(01556140, RECORD, bits(ms), OUT) == OUT);
        assert(rd32(CTX + 12) == 1 && rd32(OUT) == UINT32_MAX);
        assert(!memcmp(GTA4_PTR(CTX + 32), GTA4_PTR(RR + 32*point + 20), 12));
        if (ms == 4200 || ms == 4201) assert(point == (ms == 4200 ? 15 : 16));
    }
}

static void playback(void) {
    wr32(0x01C722A4, POOL);
    wr32(POOL, BASE);
    wr32(POOL + 4, TAG);
    wr32(POOL + 8, 20);
    wr32(POOL + 12, STRIDE);
    wr8(TAG + 3, HANDLE & 255);
    wr32(CAR, VT);
    wr32(VT + 0x128, 1);
    cpu.esp = CTX;
    cpu.ecx = POOL;
    push32(&cpu, CAR);
    push32(&cpu, 0x0efffffe);
    L_00E47020(&cpu);
    assert(cpu.eax == HANDLE && cpu.esp == CTX);
    for (unsigned i = 0; i < 24; ++i) {
        /* Occupy all preceding slots with unrelated vehicles. */
        CALL(015580A0, HANDLE, RECORD);
        assert(rd8(ACTIVE + i) && rd32(VEHICLES + 4*i) == CAR);
        assert(rd8(CAR + 0xf10) == i && rd8(ENTRY + 12) == 1);
        assert(CALL(01556D00, HANDLE) == 1 && CALL(01555D90, HANDLE) == RECORD);
        assert(CALL(01555D90, HANDLE + 1) == UINT32_MAX);
        assert(CALL(015557D0, HANDLE) == 0);
        wrf32(CLOCK + 4*i, 4200.25f + i);
        assert(CALL(015557D0, HANDLE) == bits(4200.25f + i));
        CALL(01558180, HANDLE);
        assert(!rd8(ACTIVE + i) && !rd32(VEHICLES + 4*i) && releases == i + 1);
        assert(CALL(01556D00, HANDLE) == 0 && CALL(01555D90, HANDLE) == UINT32_MAX);
        wr8(ACTIVE + i, 1);
        wr32(VEHICLES + 4*i, BASE);
    }
}

static void framing(void) {
    uint32_t root = CAM_BASE + 2 * CAM_STRIDE, script = CAM_BASE + CAM_STRIDE;
    wr32(0x01C8B1A0, CAM_POOL);
    wr32(CAM_POOL, CAM_BASE);
    wr32(CAM_POOL + 4, CAM_TAG);
    wr32(CAM_POOL + 8, 3);
    wr32(CAM_POOL + 12, CAM_STRIDE);
    wr8(CAM_TAG + 1, CAM & 255);
    wr8(CAM_TAG + 2, ROOT & 255);
    wr32(0x019CE49C, root);
    for (int i = 0; i < 3; ++i) wrf32(root + 0x40 + i*4, i + .5f);
    wrf32(root + 0x60, 50.f);
    CALL(01516930, 14, OUT);
    assert(called == 0x01518100 && rd32(OUT) == CAM);
    CALL(01516CB0, OUT);
    assert(rd32(OUT) == ROOT);
    assert(CALL(015169E0, CAM) == 1 && CALL(015169E0, ROOT) == 1);
    assert(CALL(015169E0, CAM + 1) == 0);
    CALL(015175B0, CAM, bits(2), bits(-5), bits(1.5f));
    assert(called == 0x015194E0);
    CALL(01516FF0, CAM, bits(5), bits(4), bits(.5f));
    assert(called == 0x015199A0);
    CALL(01517380, CAM, bits(50));
    assert(called == 0x01519080);
    CALL(01516BB0, ROOT, OUT, OUT+4, OUT+8);
    assert(rdf32(OUT) == .5 && rdf32(OUT+4) == 1.5 && rdf32(OUT+8) == 2.5);
    CALL(01516B30, ROOT, OUT);
    assert(rdf32(OUT) == 50);
    for (int on = 2; on >= 0; on -= 2) {
        CALL(01517230, CAM, on);
        assert(called == 0x01518F80);
        CALL(015175F0, CAM, on);
        assert(called == 0x01519530);
        CALL(015165D0, on, !on);
        assert(called == 0x01519B30);
    }
    for (unsigned flags = 0; flags < 4; ++flags) {
        wr8(script + 0x13c, flags << 2);
        assert(CALL(01516DB0, CAM) == (flags & 1));
        assert(CALL(01516E30, CAM) == (flags >> 1));
    }
    CALL(01516980, CAM);
    assert(called == 0x015181B0);
}

int main(void) {
    g_gta4_mem_base = calloc(1, 0x2500000);
    assert(g_gta4_mem_base);
    samples();
    playback();
    framing();
    free(g_gta4_mem_base);
    puts("PASS 5461 position lookups, 5451 ms duration, 24 playback slots, camera ABI");
    return 0;
}
