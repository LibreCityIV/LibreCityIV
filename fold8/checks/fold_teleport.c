/* Host-only test. Real runtime memory, synthetic world, no save or device. */
#include <assert.h>
#include <stdio.h>
#include "../../runtime/core/dispatch.h"
#include "../../runtime/core/mem.h"
#include "../../runtime/core/tls_seh.h"
#include "../../runtime/win32/fold8_teleport.h"

enum { INFO = 0x401000, POOL = 0x402000, PED = 0x404000, MATRIX = 0x406000,
       TAGS = 0x407000, HANDLE = 0x107 };
static CPU cpu, original;
static uint32_t frames, moves, headings, cameras, calls, status, starts;
static int missing, bad_stack;
static const char marker[] = "fold-teleport", result[] = "fold-teleport.result";
static const float home[] = {892.438f, -499.805f, 19.429f};
static const float goal[] = {912.08008f, -554.5797f, 14.16399f};

CPU *gta4_tls_get_current_cpu(void) { return &cpu; }
uint32_t gta4_d3d9_get_frame_count(void) { return frames; }
void gta4_fold_action(const char *op, uint32_t handle, uint32_t code) {
    assert(!strcmp(op, "teleport") && (handle == HANDLE || !handle));
    if (!code) ++starts;
    status = code;
}
static void move_ped(uint32_t vec) {
    assert(starts == 1 && !moves++);
    assert(!memcmp(GTA4_PTR(vec), goal, sizeof(goal)));
    memcpy(GTA4_PTR(MATRIX + 0x30), goal, sizeof(goal));
}
static void heading(uint32_t handle, uint32_t value) {
    assert(handle == HANDLE && rdf32(value) == 87.07727f && moves && !headings++);
}
static void camera(uint32_t handle) { assert(handle == HANDLE && headings && !cameras++); }

#ifdef PROBE_CE_TRIP
/* Endpoints touching the world stay mocked. Keep all seven CE wrappers,
 * the actual position getter, handle conversion and movement arguments. */
void L_012DE830(CPU *c) {
    assert(GTA4_ARG(c, 0) == PED && GTA4_ARG(c, 4) == 1 && !GTA4_ARG(c, 5) && !GTA4_ARG(c, 6));
    move_ped(c->esp + 8);
    GTA4_RET_CDECL_VOID(c);
}
void L_0153BB90(CPU *c) { heading(GTA4_ARG(c, 0), c->esp + 8); GTA4_RET_CDECL_VOID(c); }
void L_01518D50(CPU *c) { camera(GTA4_ARG(c, 0)); GTA4_RET_CDECL_VOID(c); }
#include "generated_trip.h"
#endif

static void unused(CPU *c) { (void)c; abort(); }
gta4_lifted_fn gta4_dispatch_lookup(uint32_t va) {
    return missing && va == 0x015172B0 ? NULL : unused;
}

void dispatch(CPU *c, uint32_t va) {
    ++calls;
    assert(c == &cpu && rd32(c->esp) == 0x0EFFFFFE);
    assert(c->esp > FS_RD32(c, GTA4_TIB_OFF_STACK_LIMIT) &&
           c->esp < FS_RD32(c, GTA4_TIB_OFF_STACK_BASE));
    fold_teleport_poll(c, 90000); /* Deliberate nested message pump. */
    c->edi = 99;
    c->ic[1].va = 91;
    FS_WR32(c, GTA4_TIB_OFF_LAST_ERROR, 17);
    if (bad_stack) return;
#ifdef PROBE_CE_TRIP
    switch (va) {
#define RUN(addr) case 0x##addr: L_##addr(c); break
    RUN(01541F30); RUN(01541ED0); RUN(0152F970); RUN(0152ED70);
    RUN(015312A0); RUN(015315A0); RUN(015172B0);
#undef RUN
    default: abort();
    }
#else
    uint32_t ctx = GTA4_ARG(c, 0), ret = rd32(ctx), a = rd32(ctx + 8);
    switch (va) {
    case 0x01541F30: wr32(ret, 0); break;
    case 0x01541ED0: assert(rd32(a) == 0); wr32(rd32(a + 4), HANDLE); break;
    case 0x0152F970: assert(rd32(a) == HANDLE); wr32(ret, !!rd8(PED + 0x26c)); break;
    case 0x0152ED70:
        assert(rd32(a) == HANDLE);
        for (int i = 0; i < 3; ++i) wr32(rd32(a + 4 + 4*i), rd32(MATRIX + 0x30 + 4*i));
        break;
    case 0x015312A0: assert(rd32(a) == HANDLE); move_ped(a + 4); break;
    case 0x015315A0: heading(rd32(a), a + 4); break;
    case 0x015172B0: camera(rd32(a)); break;
    default: abort();
    }
    GTA4_RET_CDECL_VOID(c);
#endif
}

static void touch_marker(void) {
    FILE *f = fopen(marker, "w");
    assert(f && fputs("ignored input", f) >= 0 && !fclose(f));
}

static void start(void) {
    fold_teleport_reset();
    moves = headings = cameras = calls = status = starts = missing = bad_stack = 0;
    wr32(0x019c6f14, 0);
    wr32(0x01b38808, INFO);
    wr32(0x02246f1c, POOL);
    wr32(INFO + 0x598, PED);
    wr32(POOL, PED - 0x1000);
    wr32(POOL + 4, TAGS);
    wr32(POOL + 12, 0x1000);
    wr8(TAGS + 1, 7);
    wr32(PED + 0x20, MATRIX);
    wr32(PED + 0x26c, 0);
    memcpy(GTA4_PTR(MATRIX + 0x30), home, sizeof(home));
    touch_marker();
}

static void check(const char *line) {
    char actual[128];
    FILE *f = fopen(result, "r");
    assert(f && fgets(actual, sizeof(actual), f) && fgetc(f) == EOF && !fclose(f));
    assert(!strcmp(actual, line));
    assert(access(marker, F_OK) && access("fold-teleport.result.tmp", F_OK));
    assert(status == (line[0] == 'O' ? 1 : 2));
    assert(!memcmp(&cpu, &original, sizeof(cpu)));
    for (int i = -256; i < 64; ++i) assert(rd8(cpu.esp + i) == 0x5a);
    assert(FS_RD32(&cpu, GTA4_TIB_OFF_LAST_ERROR) == 88);
    assert(FS_RD32(&cpu, GTA4_TIB_OFF_STACK_BASE) == cpu.esp + 64);
}

int main(void) {
    assert(!gta4_mem_init());
    assert(!gta4_mem_commit(GTA4_TIB_BASE, GTA4_TIB_STRIDE, GTA4_PROT_RW));
    assert(!gta4_mem_commit(0x400000, 0x10000, GTA4_PROT_RW));
    assert(!gta4_mem_commit(GTA4_IMAGE_BASE, GTA4_IMAGE_SIZE, GTA4_PROT_RW));
    cpu.fs_base = GTA4_TIB_BASE;
    uint32_t bottom;
    cpu.esp = gta4_stack_alloc(GTA4_MAIN_STACK_SIZE, &bottom) - 64;
    memset(GTA4_PTR(cpu.esp - 256), 0x5a, 320);
    FS_WR32(&cpu, GTA4_TIB_OFF_STACK_BASE, cpu.esp + 64);
    FS_WR32(&cpu, GTA4_TIB_OFF_STACK_LIMIT, bottom);
    FS_WR32(&cpu, GTA4_TIB_OFF_LAST_ERROR, 88);
    FS_WR32(&cpu, GTA4_TIB_OFF_TID, 1);
    original = cpu;
    char dir[4096];
    assert(getcwd(dir, sizeof(dir)));
    start();
    unsetenv("GTA4_FOLD_FILES");
    fold_teleport_poll(&cpu, 1);
    assert(!setenv("GTA4_FOLD_FILES", dir, 1));
    FS_WR32(&cpu, GTA4_TIB_OFF_TID, 2);
    fold_teleport_poll(&cpu, 300);
    FS_WR32(&cpu, GTA4_TIB_OFF_TID, 1);
    assert(!calls && !unlink(marker) && !symlink("missing-file", marker));
    fold_teleport_poll(&cpu, 600);
    assert(!calls && !unlink(marker));
    touch_marker();
    fold_teleport_poll(&cpu, 900);
    assert(access(marker, F_OK) && access(result, F_OK));
    assert(moves == 1 && headings == 1 && cameras == 1 && starts == 1);
    frames += 3;
    fold_teleport_poll(&cpu, 940);
    assert(access(result, F_OK));
    frames++;
    wrf32(MATRIX + 0x30, 912.25f); /* Independent readback, not the requested point. */
    fold_teleport_poll(&cpu, 950);
    check("OK 912.25000 -554.57971 14.16399\n");
    touch_marker();
    fold_teleport_poll(&cpu, 2000);
    assert(moves == 1 && !unlink(marker));

#define REJECT(setup, reason) do { start(); setup; fold_teleport_poll(&cpu, 1000); \
    check("FAIL " reason "\n"); assert(!moves && !starts); } while (0)
    REJECT(missing = 1, "missing-handler");
    REJECT(wr32(0x019c6f14, UINT32_MAX), "no-player");
    REJECT(wr32(POOL + 12, 0), "no-ped");
    REJECT(bad_stack = 1, "id-call");
    REJECT(wr32(PED + 0x26c, 4); wr32(PED + 0xb30, PED), "in-car");
    REJECT(wrf32(MATRIX + 0x30, 896.0), "not-at-home");
    REJECT(wrf32(MATRIX + 0x30, NAN), "not-at-home");
    start(); fold_teleport_poll(&cpu, 1000);
    frames += 4;
    wrf32(MATRIX + 0x30, home[0]); fold_teleport_poll(&cpu, 2000);
    check("FAIL off-target\n");
    start(); fold_teleport_poll(&cpu, 1000); fold_teleport_poll(&cpu, 9100);
    check("FAIL no-frames\n");
    assert(!unlink(result));
    fold_teleport_reset();
    gta4_mem_shutdown();
#ifdef PROBE_CE_TRIP
    puts("PASS 7 CE wrappers + 8 helpers, synthetic world");
#else
    puts("PASS mock dispatch, one-shot, 4-frame readback, CPU, stack and refusals");
#endif
}
