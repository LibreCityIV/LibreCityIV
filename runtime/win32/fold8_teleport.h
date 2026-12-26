#pragma once

/* Included by the CE diagnostic USER32 shim. The marker has no payload.
 * All seven entry points are fixed CE script registrations, never file input. */
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>

extern uint32_t gta4_d3d9_get_frame_count(void);
extern void gta4_fold_action(const char *op, uint32_t first, uint32_t second);

static struct fold_trip {
    uint64_t next_poll, deadline;
    uint32_t handle, frame;
    int busy, done, dir;
} fold_trip = { .dir = -1 };

static int fold_trip_readable(uint32_t addr, uint32_t bytes) {
    uint32_t base, size;
    int prot;
    return addr && gta4_mem_query(addr, &base, &size, &prot) == 1 &&
           (prot & GTA4_PROT_READ) && addr >= base && addr - base < size &&
           bytes <= size - (addr - base);
}

/* GET_PLAYER_ID and GET_PLAYER_CHAR dereference even a missing player
 * (01543880, 012CFBE0, 015437B0). Check the same CE slots before dispatch. */
static uint32_t fold_trip_player(uint32_t index) {
    if (index >= 32) return 0;
    uint32_t info = rd32(GVA(0x01B38808u) + index * 4);
    return fold_trip_readable(info, 0x59cu) ? info : 0;
}

static int fold_trip_ped(uint32_t player, uint32_t *expected) {
    uint32_t info = fold_trip_player(player), pool = rd32(GVA(0x02246F1Cu));
    if (!info || !fold_trip_readable(pool, 16)) return 0;
    /* 00E47020 forms the handle using (ped - base) / stride and a tag.
     * 00E29D20 uses its signed high 24 bits as the pool index. */
    uint32_t ped = rd32(info + 0x598), base = rd32(pool);
    uint32_t tags = rd32(pool + 4), stride = rd32(pool + 12);
    if (!base || !tags || !stride || ped < base || (ped - base) % stride ||
        !fold_trip_readable(ped, 0xb34) || !fold_trip_readable(rd32(ped + 0x20), 0x3c))
        return 0;
    uint32_t index = (ped - base) / stride;
    if (index >= 0x800000u || !fold_trip_readable(tags, index + 1)) return 0;
    *expected = (index << 8) | rd8(tags + index);
    return *expected != 0;
}

#include "fold8_drive.h"
#if defined(GTA4_MAC_VISUAL) && defined(GTA4_PASS953)
#include "fold8_visual.h"
#endif

static void fold_teleport_reset(void) {
#if defined(GTA4_MAC_VISUAL) && defined(GTA4_PASS953)
    fold_visual_reset();
#endif
    fold_drive_reset();
    if (fold_trip.dir >= 0) close(fold_trip.dir);
    fold_trip = (struct fold_trip){ .dir = -1 };
}

enum fold_native {
    FT_ID, FT_CHAR, FT_IN_CAR, FT_GET_POS, FT_SET_POS, FT_HEADING, FT_CAMERA, FT_COUNT
};
static const uint32_t fold_trip_va[FT_COUNT] = {
    0x01541F30u, 0x01541ED0u, 0x0152F970u, 0x0152ED70u,
    0x015312A0u, 0x015315A0u, 0x015172B0u
};

/* CE cdecl handler(ctx). ctx + 0 is a scalar return pointer, +8 the
 * argument array. Out parameters are guest pointers passed as arguments. */
static int fold_trip_call(CPU *c, uint32_t ctx, enum fold_native op, uint32_t count) {
    wr32(ctx, ctx + 16);
    wr32(ctx + 4, count);
    wr32(ctx + 8, ctx + 32);
    wr32(ctx + 16, UINT32_MAX);
    c->esp = ctx;
    push32(c, ctx);
    push32(c, 0x0EFFFFFEu);
    dispatch(c, fold_trip_va[op]);
    return c->esp == ctx - 4;
}

static const char *fold_trip_run(CPU *c, uint32_t ctx, int verify, float pos[3]) {
    static const float home[] = {892.438f, -499.805f, 19.429f};
    static const float goal[] = {912.08008f, -554.5797f, 14.16399f};
    const uint32_t args = ctx + 32, out = ctx + 64;
    for (unsigned i = 0; i < FT_COUNT; ++i)
        if (!gta4_dispatch_lookup(fold_trip_va[i])) return "missing-handler";
    if (!fold_trip_player(rd32(GVA(0x019C6F14u)))) return "no-player";
    memset(GTA4_PTR(ctx), 0, 128);
    if (!fold_trip_call(c, ctx, FT_ID, 0)) return "id-call";
    uint32_t id = rd32(ctx + 16), expected;
    if (!fold_trip_ped(id, &expected)) return "no-ped";
    wr32(args, id);
    wr32(args + 4, out);
    if (!fold_trip_call(c, ctx, FT_CHAR, 2) || rd32(out) != expected) return "bad-ped";
    if (verify && expected != fold_trip.handle) return "changed-ped";
    fold_trip.handle = expected;
    wr32(args, expected);
    if (!fold_trip_call(c, ctx, FT_IN_CAR, 1) || rd32(ctx + 16) != 0) return "in-car";
    for (unsigned i = 0; i < 3; ++i) {
        wr32(args + 4 + 4*i, out + 4*i);
        wr32(out + 4*i, 0x7FC00000u); /* Any unwritten component fails the distance check. */
    }
    if (!fold_trip_call(c, ctx, FT_GET_POS, 4)) return "coords-call";
    float distance2 = 0;
    for (unsigned i = 0; i < 3; ++i) {
        pos[i] = (float)rdf32(out + 4*i);
        float d = pos[i] - (verify ? goal[i] : home[i]);
        distance2 += d*d;
    }
    if (verify) return distance2 < 1.4f * 1.4f ? NULL : "off-target";
    if (!(distance2 <= 9.0f)) return "not-at-home";
    gta4_fold_action("teleport", expected, 0);
    for (unsigned i = 0; i < 3; ++i) wrf32(args + 4 + 4*i, goal[i]);
    if (!fold_trip_call(c, ctx, FT_SET_POS, 4)) return "move-call";
    wrf32(args + 4, 87.07727f);
    if (!fold_trip_call(c, ctx, FT_HEADING, 2)) return "heading-call";
    if (!fold_trip_call(c, ctx, FT_CAMERA, 1)) return "camera-call";
    return NULL;
}

static const char *fold_trip_dispatch(CPU *c, int verify, float pos[3]) {
    /* CPU includes a large inline cache. Keep the backup off the host stack.
     * The game's ESP, arguments and locals never share the scratch stack. */
    CPU *saved = malloc(sizeof(*c));
    if (!saved) return "no-cpu-backup";
    memcpy(saved, c, sizeof(*c));
    uint32_t bottom = 0, top = gta4_stack_alloc(GTA4_MIN_THREAD_STACK_SIZE, &bottom);
    if (!top) {
        free(saved);
        return "no-stack";
    }
    const uint32_t tib = c->fs_base, error = rd32(tib + GTA4_TIB_OFF_LAST_ERROR);
    uint32_t old[3];
    memcpy(old, GTA4_PTR(tib), sizeof(old));
    wr32(tib + GTA4_TIB_OFF_SEH, UINT32_MAX);
    wr32(tib + GTA4_TIB_OFF_STACK_BASE, top);
    wr32(tib + GTA4_TIB_OFF_STACK_LIMIT, bottom);
    const char *why = fold_trip_run(c, top - 128, verify, pos);
    memcpy(c, saved, sizeof(*c));
    memcpy(GTA4_PTR(tib), old, sizeof(old));
    wr32(tib + GTA4_TIB_OFF_LAST_ERROR, error);
    gta4_stack_free(bottom, GTA4_MIN_THREAD_STACK_SIZE);
    free(saved);
    return why;
}

static void fold_trip_finish(const char *why, const float pos[3]) {
    const char *tmp = "fold-teleport.result.tmp", *result = "fold-teleport.result";
    int dir = fold_trip.dir;
    char line[128];
    int n = why ? snprintf(line, sizeof(line), "FAIL %s\n", why)
                : snprintf(line, sizeof(line), "OK %.5f %.5f %.5f\n", pos[0], pos[1], pos[2]);
    unlinkat(dir, tmp, 0);
    int fd = openat(dir, tmp, O_CREAT|O_EXCL|O_WRONLY|O_CLOEXEC|O_NOFOLLOW, 0600);
    int ok = fd >= 0 && n > 0 && n < (int)sizeof(line) && write(fd, line, n) == n;
    if (fd >= 0 && close(fd) != 0) ok = 0;
    if (!ok || renameat(dir, tmp, dir, result)) {
        unlinkat(dir, tmp, 0);
        why = "result-io";
    }
    close(dir);
    fold_trip.dir = -1;
    fold_trip.done = 1;
    gta4_fold_action("teleport", fold_trip.handle, why ? 2 : 1);
}

static void fold_teleport_poll(CPU *c, uint64_t now) {
    if (c != gta4_tls_get_current_cpu() || c->fs_base < GTA4_TIB_BASE ||
        c->fs_base >= GTA4_TIB_END || FS_RD32(c, GTA4_TIB_OFF_TID) != 1 ||
        fold_trip.busy || fold_trip.done) return;

#if defined(GTA4_MAC_VISUAL) && defined(GTA4_PASS953)
    fold_visual_release(now);
#endif
    if (fd_state.dir >= 0) {
#if defined(GTA4_MAC_VISUAL) && defined(GTA4_PASS953)
        // The Metal compiler may stall a new pass for several seconds.
        // Match scenario deadlines to CE simulation time, with an independent
        // host timeout in the launcher for a stalled guest.
        if (fd_state.pass953) now = rd32(GVA(0x01B035B4u));
#endif
        fold_drive_poll(c, now);
        return;
    }
    int verify = fold_trip.dir >= 0;
    if (verify) {
        if (gta4_d3d9_get_frame_count() - fold_trip.frame < 4) {
            if (now >= fold_trip.deadline) fold_trip_finish("no-frames", NULL);
            return;
        }
    } else {
        if (now < fold_trip.next_poll) return;
        fold_trip.next_poll = now + 250;
        const char *path = getenv("GTA4_FOLD_FILES");
        if (!path || *path != '/') return;
        int dir = open(path, O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);
        if (dir < 0) return;
        struct stat st;
        const char *marker = "fold-teleport";
        if (fstat(dir, &st) || st.st_uid != getuid()) {
            close(dir);
            return;
        }
        if (fstatat(dir, marker, &st, AT_SYMLINK_NOFOLLOW)) {
#if defined(GTA4_MAC_VISUAL) && defined(GTA4_PASS953)
            if (!fold_visual_ready(dir, now)) { close(dir); return; }
            if (!fstatat(dir, "fold-pass953", &st, AT_SYMLINK_NOFOLLOW))
                now = rd32(GVA(0x01B035B4u));
#endif
            if (!fold_drive_open(dir, now)) close(dir);
            return;
        }
        if (!S_ISREG(st.st_mode) ||
            st.st_uid != getuid() || unlinkat(dir, marker, 0)) {
            close(dir);
            return;
        }
        unlinkat(dir, "fold-teleport.result", 0);
        fold_trip.dir = dir;
    }
    fold_trip.busy = 1;
    float pos[3];
    const char *why = fold_trip_dispatch(c, verify, pos);
    if (verify || why) fold_trip_finish(why, pos);
    else {
        fold_trip.frame = gta4_d3d9_get_frame_count();
        fold_trip.deadline = now + 8000;
    }
    fold_trip.busy = 0;
}
