/* Private Mac CE observations. Never change a guest register, cache a guest
 * result or infer the lifetime of an object from an address or stamp. */
#include "cpu.h"
#include <mach/mach.h>
#include <mach/mach_vm.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void __real_L_01478680(CPU *);
void __real_L_014934E0(CPU *);

/* One row per CPU Present interval. A worker crossing the boundary cannot
 * contribute a geometry comparison. Export only closed intervals. */
enum { MAX_FRAMES = 32768 };
#define COUNTERS(X) X(outer) X(sampled) X(zero) X(one) X(multiple) X(calls) \
    X(repeats) X(same) X(all_same) X(empty) X(unreadable) X(changed) \
    X(nested) X(other_call) X(crossed) X(other_entry) X(unscoped) X(pad_change) X(same_pad) \
    X(entry_zero) X(entry_one) X(entry_multiple)
#define FIELD(k) _Atomic uint64_t k;
typedef struct { COUNTERS(FIELD) } Row;
static Row rows[MAX_FRAMES];
#define GRID(X) X(zero) X(one) X(multiple) X(calls) X(repeats) X(same) X(pad_change) X(same_pad)
typedef struct { GRID(FIELD) } Grid;
static Grid grids[MAX_FRAMES][2];
static _Atomic uint32_t current;
static _Atomic bool bad_frame;
static unsigned stride;
#define ADD(k, n) atomic_fetch_add_explicit(&row->k, (n), memory_order_relaxed)
#define GET(k) atomic_load_explicit(&row->k, memory_order_relaxed)

typedef struct {
    CPU *cpu;
    uint32_t owner, stamp, previous[18], previous_pad, calls, same, empty, pad_change, same_pad;
    bool picked, unreadable, changed, nested, other_call;
} Scope;
static _Thread_local Scope *active;
static _Thread_local uint32_t sequence;

bool visibility_start(void) {
    const char *s = getenv("GTA4_RAGE_STRIDE");
    if (!s || !strcmp(s,"0")) stride = 0;
    else if (!strcmp(s,"1")) stride = 1;
    else if (!strcmp(s,"16")) stride = 16;
    else if (!strcmp(s,"64")) stride = 64;
    else return false;
    return true;
}

void visibility_frame(uint32_t frame) {
    if (frame >= MAX_FRAMES || frame != atomic_load(&current) + 1) {
        atomic_store(&bad_frame, true);
        return;
    }
    atomic_store(&current, frame);
}

/* Read only the current task's guest mapping. A hole or guard page fails
 * the sample, including when a pointer is close to the 32-bit boundary. */
static bool read_guest(uint64_t a, void *p, size_t bytes) {
    if (!g_gta4_mem_base || a < 0x10000 || a > 0x100000000ull - bytes) return false;
    mach_vm_size_t n = 0;
    return mach_vm_read_overwrite(mach_task_self(), (uintptr_t)g_gta4_mem_base + a,
                                  bytes, (uintptr_t)p, &n) == KERN_SUCCESS && n == bytes;
}

static void observe(Scope *s, CPU *c) {
    uint32_t args[6], base, count, stamp;
    if (s->cpu != c) { s->changed = true; return; }
    if (!read_guest(c->esp, args, sizeof args)) { s->unreadable = true; return; }
    if (args[0] != GVA(0x01493D09u)) { s->other_call = true; return; }
    if (!read_guest(c->ecx, &base, 4) || base < 0x10000 ||
        !read_guest(base + 0x5580ull * args[2] + 0x4000, &count, 4) ||
        !read_guest((uint64_t)s->owner + 0x3c, &stamp, 4)) {
        s->unreadable = true; return;
    }
    if (stamp != s->stamp) { s->changed = true; return; }
    if (!count) { ++s->empty; return; }

    /* XYZ from args 2,3 and four matrix rows. Read the separate scratch
     * word at aligned(entry ESP - 4) - 0x94, verified on CE up to 01493519.
     * It is not the fourth component of either input vector. */
    uint32_t key[18], matrix[15], pad;
    uint32_t aligned = (c->esp - 4u) & ~15u;
    if (!read_guest(args[3], key, 12) || !read_guest(args[4], key+3, 12) ||
        !read_guest(args[5], matrix, sizeof matrix) ||
        !read_guest(aligned-0x94u, &pad, 4)) { s->unreadable = true; return; }
    for (unsigned j = 0; j < 4; ++j) memcpy(key+6+3*j, matrix+4*j, 12);
    if (s->calls) {
        s->pad_change += (pad != s->previous_pad);
        if (!memcmp(s->previous, key, sizeof key)) {
            ++s->same;
            s->same_pad += (pad == s->previous_pad);
        }
    }
    memcpy(s->previous, key, sizeof key);
    s->previous_pad = pad;
    ++s->calls;
}

void __wrap_L_014934E0(CPU *c) {
    if (active) {
        if (active->picked && !active->nested && !active->unreadable) observe(active,c);
    } else if (stride) {
        Row *row = &rows[atomic_load(&current)];
        ADD(unscoped,1);
    }
    __real_L_014934E0(c);
}

void __wrap_L_01478680(CPU *c) {
    if (!stride) { __real_L_01478680(c); return; }
    if (active) { active->nested = true; __real_L_01478680(c); return; }
    const uint32_t frame = atomic_load(&current);
    Row *row = &rows[frame];
    /* Use high bits of a deterministic per-thread sequence to avoid always
     * choosing the same item in a periodic traversal. */
    sequence = 1664525u * sequence + 1013904223u;
    Scope s = {.cpu=c, .picked=(sequence >> 16) % stride == 0};
    uint32_t entry[2] = {0};
    bool other = false;
    if (s.picked) {
        if (!read_guest(c->esp,entry,sizeof entry)) s.unreadable = true;
        else if (entry[0] != GVA(0x01479386u) && entry[0] != GVA(0x01479559u))
            other = s.unreadable = true;
        else {
            s.owner = entry[1];
            if (s.owner < 0x10000 || !read_guest((uint64_t)s.owner+0x3c,&s.stamp,4)) s.unreadable = true;
        }
    }
    active = &s;
    __real_L_01478680(c);
    active = NULL;
    ADD(outer,1);
    if (!s.picked) return;
    ADD(sampled,1);
    uint32_t stamp;
    if (other) { ADD(other_entry,1); return; }
    if (s.nested) { ADD(nested,1); return; }
    if (frame != atomic_load(&current)) { ADD(crossed,1); return; }
    if (s.other_call) { ADD(other_call,1); return; }
    if (s.unreadable || !read_guest((uint64_t)s.owner+0x3c,&stamp,4)) { ADD(unreadable,1); return; }
    if (s.changed || s.stamp != stamp) { ADD(changed,1); return; }
    ADD(empty,s.empty);
    uint64_t entries = (uint64_t)s.empty + s.calls;
    if (!entries) ADD(entry_zero,1);
    else if (entries == 1) ADD(entry_one,1);
    else ADD(entry_multiple,1);
    Grid *grid = &grids[frame][entry[0] == GVA(0x01479559u)];
#define BOTH(k, n) do { ADD(k,n); atomic_fetch_add_explicit(&grid->k,(n),memory_order_relaxed); } while (0)
    BOTH(calls,s.calls);
    if (!s.calls) { BOTH(zero,1); }
    else if (s.calls==1) { BOTH(one,1); }
    else {
        BOTH(multiple,1);
        BOTH(repeats,s.calls-1);
        BOTH(same,s.same);
        BOTH(pad_change,s.pad_change);
        BOTH(same_pad,s.same_pad);
        if (s.same == s.calls-1) ADD(all_same,1);
    }
}

bool visibility_finish(void) {
    const uint32_t last = atomic_load(&current);
    if (atomic_load(&bad_frame) || !last) return false;
    FILE *f = fopen("visibility.csv","wx");
    if (!f) return false;
#define NAME(k) "," #k
#define LEFT(k) ",a_" #k
#define RIGHT(k) ",b_" #k
    fprintf(f, "frame,stride" COUNTERS(NAME) GRID(LEFT) GRID(RIGHT) "\n");
    for (uint32_t i = 0; i < last; ++i) {
        Row *row = &rows[i];
        fprintf(f,"%u,%u",i,stride);
#define EMIT(k) fprintf(f,",%llu",(unsigned long long)GET(k));
        COUNTERS(EMIT)
        for (int j = 0; j < 2; ++j) {
            Grid *row = &grids[i][j];
            GRID(EMIT)
        }
        fputc('\n',f);
    }
    bool ok = !ferror(f);
    return fclose(f) == 0 && ok;
}
