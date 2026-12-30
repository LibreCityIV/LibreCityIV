/*
 * tests/win32_worker_shutdown_test.c
 *
 * Regression test verifying Win32 guest worker threads blocked inside
 * WaitForSingleObject / WaitForMultipleObjects / Sleep unwind cleanly via
 * per-worker jmp_buf on gta4_win32_request_process_exit + gta4_win32_shutdown
 * without returning WAIT_FAILED into guest loops or hitting shutdown timeout.
 */
#define _POSIX_C_SOURCE 200809L

#include "../runtime/core/cpu.h"
#include "../runtime/core/dispatch.h"
#include "../runtime/core/mem.h"
#include "../runtime/core/tls_seh.h"
#include "../runtime/composition/registry.h"
#ifdef GTA4_FOLD8_CE
#include "../runtime/composition/guest_entry.h"
#endif
#include "../runtime/vcomp/sched_rp6.h"
#include "../runtime/win32/win32_common.h"

#include <sched.h>
#include <sys/stat.h>
#include <setjmp.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

const gta4_func_entry_t g_gta4_lifted_funcs[] = { { 0u, NULL } };
const uint32_t          g_gta4_lifted_count   = 0u;

static int      g_failures = 0;
static uint32_t g_ev_handles[2] = { 0u, 0u };
static uint32_t g_ev_arr_va     = 0u;
static int      g_worker_entered[3]   = { 0, 0, 0 };
static int      g_post_wait_canary[3] = { 0, 0, 0 };

#define CHECK(cond, fmt, ...) do { \
    if (!(cond)) { \
        fprintf(stderr, "[FAIL] " fmt "\n", ##__VA_ARGS__); \
        g_failures++; \
    } else { \
        fprintf(stderr, "[PASS] " fmt "\n", ##__VA_ARGS__); \
    } \
} while (0)

static uint64_t now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000ull + (uint64_t)ts.tv_nsec / 1000000ull;
}

static uint32_t call_stdcall(CPU *c, uint32_t fn_va, const uint32_t *args, int nargs) {
    for (int i = nargs - 1; i >= 0; --i) push32(c, args[i]);
    push32(c, 0x0EFFFFFEu);
    dispatch(c, fn_va);
    return c->eax;
}

static uint32_t call_k32(CPU *c, const char *name, const uint32_t *args, int nargs) {
    uint32_t fn = 0u;
    if (!gta4_resolve_import("KERNEL32.dll", name, &fn) || !fn) {
        fprintf(stderr, "[FAIL] Missing KERNEL32!%s\n", name);
        exit(1);
    }
    return call_stdcall(c, fn, args, nargs);
}

static void worker_wait_single(CPU *c) {
    uint32_t args[2] = { g_ev_handles[0], 0xFFFFFFFFu };
    __atomic_store_n(&g_worker_entered[0], 1, __ATOMIC_RELEASE);
    for (;;) {
        (void)call_k32(c, "WaitForSingleObject", args, 2);
        __atomic_fetch_add(&g_post_wait_canary[0], 1, __ATOMIC_SEQ_CST);
    }
}

static void worker_wait_multiple(CPU *c) {
    uint32_t args[4] = { 2u, g_ev_arr_va, 0u, 0xFFFFFFFFu };
    __atomic_store_n(&g_worker_entered[1], 1, __ATOMIC_RELEASE);
    for (;;) {
        (void)call_k32(c, "WaitForMultipleObjects", args, 4);
        __atomic_fetch_add(&g_post_wait_canary[1], 1, __ATOMIC_SEQ_CST);
    }
}

static void worker_sleep_loop(CPU *c) {
    uint32_t args[1] = { 2000u };
    __atomic_store_n(&g_worker_entered[2], 1, __ATOMIC_RELEASE);
    for (;;) {
        (void)call_k32(c, "Sleep", args, 1);
        __atomic_fetch_add(&g_post_wait_canary[2], 1, __ATOMIC_SEQ_CST);
    }
}

#ifdef GTA4_FOLD8_CE
static uint32_t sections[2];
static int contending, entered_after_stop, owner_finished;

static void owner_return(CPU *c) {
    call_k32(c, "EnterCriticalSection", sections, 1);
    call_k32(c, "EnterCriticalSection", sections + 1, 1);
    /* Win32 permits leaving nested sections out of order. */
    call_k32(c, "LeaveCriticalSection", sections, 1);
    if (!call_k32(c, "TryEnterCriticalSection", sections + 1, 1)) abort();
    __atomic_store_n(&owner_finished, 1, __ATOMIC_RELEASE);
    /* Return with two outstanding entries before shutdown was requested. */
}

static void contender(CPU *c) {
    __atomic_store_n(&contending, 1, __ATOMIC_RELEASE);
    call_k32(c, "EnterCriticalSection", sections + 1, 1);
    __atomic_store_n(&entered_after_stop, 1, __ATOMIC_RELEASE);
    call_k32(c, "LeaveCriticalSection", sections + 1, 1);
}

static void check_main_stopped(CPU *cpu, const char *entry) {
    const uint32_t esp = cpu->esp;
    jmp_buf jb;
    if (setjmp(jb) == 0) {
        gta4_win32_set_main_exit_jmpbuf(&jb, 1);
        call_k32(cpu, "InitializeCriticalSection", sections, 1);
        gta4_win32_request_process_exit(0);
        /* Even an immediate acquisition can race the shutdown request. */
        call_k32(cpu, entry, sections, 1);
        CHECK(0, "Main guest resumed after shutdown in %s", entry);
    } else {
        CHECK(gta4_win32_is_shutting_down(), "Main guest stopped in %s", entry);
    }
    gta4_win32_set_main_exit_jmpbuf(NULL, 0);
    cpu->esp = esp;
    gta4_win32_shutdown();
}

static void check_section_limit(CPU *cpu) {
    uint32_t va = gta4_heap_alloc(4097u * 24u, 1);
    if (!va) abort();
    for (unsigned i = 0; i < 4096; ++i, va += 24u)
        call_k32(cpu, "InitializeCriticalSection", &va, 1);
    uint32_t args[2] = { va, 0 };
    const uint32_t esp = cpu->esp;
    CHECK(!call_k32(cpu, "InitializeCriticalSectionAndSpinCount", args, 2) && cpu->esp == esp,
          "Reported a full section table to the caller");
    jmp_buf jb;
    if (setjmp(jb) == 0) {
        gta4_win32_set_main_exit_jmpbuf(&jb, 1);
        call_k32(cpu, "EnterCriticalSection", &va, 1);
        CHECK(0, "Main guest resumed without obtaining a lock");
    } else {
        CHECK(gta4_win32_is_shutting_down() && gta4_win32_section_failed(),
              "Stopped safely at the section limit");
    }
    gta4_win32_set_main_exit_jmpbuf(NULL, 0);
    cpu->esp = esp;
    gta4_win32_shutdown();
    CHECK(!gta4_win32_section_failed(), "Cleared section failure for next launch");
}

static void check_sections(CPU *cpu) {
    const uint32_t owner_va = 0x0EF01080, contender_va = 0x0EF010A0;
    gta4_dispatch_register_override(owner_va, owner_return);
    gta4_dispatch_register_override(contender_va, contender);
    for (int i = 0; i < 2; ++i) sections[i] = gta4_heap_alloc(24, 1);
    for (int pass = 0; pass < 2; ++pass) {
        __atomic_store_n(&owner_finished, 0, __ATOMIC_RELEASE);
        __atomic_store_n(&contending, 0, __ATOMIC_RELEASE);
        for (int i = 0; i < 2; ++i)
            call_k32(cpu, "InitializeCriticalSection", sections + i, 1);
        uint32_t args[6] = { 0, 0, owner_va, 0, 0, 0 };
        uint32_t owner = call_k32(cpu, "CreateThread", args, 6);
        CHECK(owner && gta4_win32_wait_for_guests(1000) &&
              __atomic_load_n(&owner_finished, __ATOMIC_ACQUIRE),
              "Worker returned before stop (session %d)", pass);
        CHECK(call_k32(cpu, "TryEnterCriticalSection", sections, 1) &&
              call_k32(cpu, "TryEnterCriticalSection", sections + 1, 1),
              "Worker relinquished both sections and every recursive entry");
        if (g_failures) exit(1);
        call_k32(cpu, "LeaveCriticalSection", sections, 1);
        call_k32(cpu, "EnterCriticalSection", sections + 1, 1);
        args[2] = contender_va;
        CHECK(call_k32(cpu, "CreateThread", args, 6), "Created contender");
        uint64_t start = now_ms();
        while (!__atomic_load_n(&contending, __ATOMIC_ACQUIRE) && now_ms() - start < 1000)
            sched_yield();
        CHECK(__atomic_load_n(&contending, __ATOMIC_ACQUIRE) && !gta4_win32_wait_for_guests(20),
              "Contender blocked on main guest's critical section");
        gta4_win32_set_app_paused(1);
        /* First session returns without ExitProcess. In the second the
         * owner is still inside the section when escalation starts. */
        if (!pass) gta4_win32_set_main_exit_jmpbuf(NULL, 0);
        gta4_win32_request_process_exit(0);
        CHECK(gta4_win32_wait_for_guests(1000) && !gta4_win32_is_app_paused() &&
              !__atomic_load_n(&entered_after_stop, __ATOMIC_ACQUIRE),
              "Stopped while paused without entering abandoned guest code");
        if (g_failures) exit(1);
        if (pass) gta4_win32_set_main_exit_jmpbuf(NULL, 0);
        gta4_win32_shutdown();
        CHECK(!gta4_win32_is_shutting_down() && gta4_wait_handle(owner, 0) == GTA4_WAIT_FAILED,
              "Guest and handle tables reset before restart");
    }
    check_main_stopped(cpu, "EnterCriticalSection");
    check_main_stopped(cpu, "TryEnterCriticalSection");
    check_section_limit(cpu);
}

/* Keep both workers alive. Thread cleanup would hide a lost release.
 * The first worker nests a job, leaves, then rejoins the second worker. */
static const uint32_t query_section = 0x024DA8B0u, query_count = 0x022499D4u;
static int query_step, nested_access, between_jobs, rejoined_access;

static void query_wait_step(int step) {
    uint64_t deadline = now_ms() + 2000;
    while (__atomic_load_n(&query_step, __ATOMIC_ACQUIRE) < step) {
        if (now_ms() >= deadline) abort();
        sched_yield();
    }
}

static uint32_t query_call(CPU *c, const char *name, uint32_t arg, uint32_t ret) {
    uint32_t fn = 0, esp = c->esp;
    if (!gta4_resolve_import("KERNEL32.dll", name, &fn) || !fn) abort();
    push32(c, arg);
    push32(c, ret);
    dispatch(c, fn);
    if (c->esp != esp) abort();
    return c->eax;
}

static int query_try(CPU *c) {
    int got = call_k32(c, "TryEnterCriticalSection", &query_section, 1);
    if (got) call_k32(c, "LeaveCriticalSection", &query_section, 1);
    return got;
}

static void query_worker(CPU *c) {
    if (!rd32(c->esp + 4)) {
        if (query_call(c, "InterlockedIncrement", query_count, 0x010F6C66u) != 1) abort();
        query_call(c, "EnterCriticalSection", query_section, 0x010F6C7Bu);
        if (query_call(c, "InterlockedIncrement", query_count, 0x010F6C66u) != 2) abort();
        if (query_call(c, "InterlockedDecrement", query_count, 0x010F6E08u) != 1) abort();
        nested_access = query_try(c);
        __atomic_store_n(&query_step, 1, __ATOMIC_RELEASE);
        query_wait_step(2);
        if (query_call(c, "InterlockedDecrement", query_count, 0x010F6E08u) != 1) abort();
        between_jobs = query_try(c);
        if (query_call(c, "InterlockedIncrement", query_count, 0x010F6C66u) != 2) abort();
        rejoined_access = query_try(c);
        if (query_call(c, "InterlockedDecrement", query_count, 0x010F6E08u) != 1) abort();
        __atomic_store_n(&query_step, 3, __ATOMIC_RELEASE);
    } else {
        query_wait_step(1);
        if (query_call(c, "InterlockedIncrement", query_count, 0x010F6C66u) != 2) abort();
        __atomic_store_n(&query_step, 2, __ATOMIC_RELEASE);
        query_wait_step(3);
        if (query_call(c, "InterlockedDecrement", query_count, 0x010F6E08u)) abort();
        call_k32(c, "LeaveCriticalSection", &query_section, 1);
        __atomic_store_n(&query_step, 4, __ATOMIC_RELEASE);
        query_wait_step(5);
        query_call(c, "LeaveCriticalSection", query_section, 0x010F6E22u);
        __atomic_store_n(&query_step, 6, __ATOMIC_RELEASE);
    }
    query_wait_step(7);
}

static void check_query_batch(CPU *cpu) {
    const uint32_t entry = 0x0EF01100u;
    if (gta4_mem_commit(query_count, 4, GTA4_PROT_RW) ||
        gta4_mem_commit(query_section, 24, GTA4_PROT_RW) ||
        gta4_dispatch_register_override(entry, query_worker)) abort();
    wr32(query_count, 0);
    call_k32(cpu, "InitializeCriticalSection", &query_section, 1);
    for (unsigned i = 0; i < 2; ++i) {
        uint32_t args[6] = { 0, 0, entry, i, 0, 0 };
        if (!call_k32(cpu, "CreateThread", args, 6)) abort();
    }
    query_wait_step(4);
    CHECK(nested_access && !between_jobs && rejoined_access,
          "Query leader can recurse only while participating");
    query_call(cpu, "LeaveCriticalSection", query_section, 0x010F6E22u);
    CHECK(!query_try(cpu), "Wrong call site and nonparticipant both denied batch release");
    __atomic_store_n(&query_step, 5, __ATOMIC_RELEASE);
    query_wait_step(6);
    CHECK(query_try(cpu), "Last query worker released the batch while both workers are alive");
    __atomic_store_n(&query_step, 7, __ATOMIC_RELEASE);
    CHECK(gta4_win32_wait_for_guests(2000), "Both query workers returned");
    gta4_win32_shutdown();
}

static int contents(const char *path, const char *expected) {
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    char bytes[32];
    size_t n = fread(bytes, 1, sizeof(bytes), f);
    fclose(f);
    return n == strlen(expected) && !memcmp(bytes, expected, n);
}

static void check_interrupted_save(CPU *cpu) {
    char dir[] = "/tmp/fold8-shutdown-XXXXXX";
    if (!mkdtemp(dir)) abort();
    gta4_win32_set_game_dir(dir);
    gta4_win32_set_writable_base_dir(dir);
    char slot[128], backup[128], pending[128];
    snprintf(slot, sizeof(slot), "%s/SGTA400", dir);
    snprintf(backup, sizeof(backup), "%s/SGTA400.bak", dir);
    snprintf(pending, sizeof(pending), "%s/SGTA400.tmp", dir);

    uint32_t name = gta4_heap_alloc(16u, 1), buf = gta4_heap_alloc(32u, 1);
    strcpy((char *)GTA4_PTR(name), "SGTA400");
    const char *versions[] = { "prior", "complete", "par" };
    for (unsigned i = 0; i < 3; ++i) {
        uint32_t open_args[] = {name, 0x40000000u, 0, 0, 2, 0, 0};
        uint32_t h = call_k32(cpu, "CreateFileA", open_args, 7);
        strcpy((char *)GTA4_PTR(buf), versions[i]);
        uint32_t write_args[] = {h, buf, (uint32_t)strlen(versions[i]), 0, 0};
        CHECK(h && h != UINT32_MAX && call_k32(cpu, "WriteFile", write_args, 5),
              "Synthetic save version %u written", i);
        if (i < 2) {
            CHECK(call_k32(cpu, "CloseHandle", &h, 1) && contents(slot, versions[i]) &&
                  !call_k32(cpu, "CloseHandle", &h, 1), "Close commits once");
        }
    }
    CHECK(contents(pending, "par"), "Interrupted writer has an uncommitted transaction");
    uint32_t reader_args[] = {name, 0x80000000u, 0, 0, 3, 0, 0};
    uint32_t writer_args[] = {name, 0x40000000u, 0, 0, 2, 0, 0};
    for (unsigned attempt = 0; attempt < 2; ++attempt) {
        CHECK(call_k32(cpu, "GetFileAttributesA", &name, 1) == 0x80 &&
              gta4_atomic_recover_file(slot) == 0 && contents(pending, "par"),
              "Queries ignored the live temporary file");
        uint32_t reader = call_k32(cpu, "CreateFileA", reader_args, 7);
        uint32_t read_args[] = {reader, buf, 8, 0, 0};
        CHECK(reader != UINT32_MAX && call_k32(cpu, "ReadFile", read_args, 5) &&
              !memcmp(GTA4_PTR(buf), "complete", 8) && call_k32(cpu, "CloseHandle", &reader, 1),
              "Reader saw only committed bytes");
        CHECK(call_k32(cpu, "CreateFileA", writer_args, 7) == UINT32_MAX &&
              call_k32(cpu, "GetLastError", NULL, 0) == GTA4_ERROR_SHARING_VIOLATION &&
              gta4_atomic_write_file(slot, "bad", 3) < 0 && contents(pending, "par"),
              "Second writer rejected without truncating the in-flight save");
    }
    gta4_win32_request_process_exit(0);
    gta4_win32_shutdown();
    CHECK(contents(slot, "complete") && contents(backup, "prior") && access(pending, F_OK) != 0,
          "Shutdown preserved the last committed save and its backup");
    char stage[160];
    snprintf(stage, sizeof(stage), "%s.bak.tmp", slot);
    for (int fault = 0; fault < 2; ++fault) {
        uint32_t writer = call_k32(cpu, "CreateFileA", writer_args, 7);
        /* Reach publication rather than failing the empty slot check. */
        uint32_t write_args[] = {writer, buf, 1, 0, 0};
        CHECK(writer != UINT32_MAX && call_k32(cpu, "WriteFile", write_args, 5),
              "Prepared nonempty save for publication failure %d", fault);
        if (fault) {
            if (mkdir(stage, 0700)) abort();
        } else if (unlink(pending)) abort();
        CHECK(writer != UINT32_MAX && !call_k32(cpu, "CloseHandle", &writer, 1) &&
              call_k32(cpu, "GetLastError", NULL, 0) == GTA4_ERROR_WRITE_FAULT &&
              contents(slot, "complete") && contents(backup, "prior") && access(pending, F_OK) != 0,
              "Publication failure %d preserved both committed versions", fault);
        if (fault && rmdir(stage)) abort();
    }
    writer_args[4] = 3; /* OPEN_EXISTING starts at offset zero. */
    uint32_t writer = call_k32(cpu, "CreateFileA", writer_args, 7);
    strcpy((char *)GTA4_PTR(buf), "C");
    uint32_t patch[] = {writer, buf, 1, 0, 0};
    CHECK(writer != UINT32_MAX && call_k32(cpu, "WriteFile", patch, 5) &&
          call_k32(cpu, "CloseHandle", &writer, 1) &&
          contents(slot, "Complete") && contents(backup, "complete") && access(pending, F_OK) != 0,
          "Successful retry changed the first byte and rotated the backup");
    /* A guest file close alone cannot publish while a writable view lives. */
    writer_args[1] = 0xc0000000u;
    writer = call_k32(cpu, "CreateFileA", writer_args, 7);
    uint32_t map_args[] = {writer, 0, 4, 0, 0, 0};
    uint32_t mapping = call_k32(cpu, "CreateFileMappingA", map_args, 6);
    uint32_t view_args[] = {mapping, 2, 0, 0, 1};
    uint32_t view = call_k32(cpu, "MapViewOfFile", view_args, 5);
    CHECK(view && call_k32(cpu, "CloseHandle", &writer, 1) &&
          call_k32(cpu, "CloseHandle", &mapping, 1), "Closed both handles with an active view");
    if (!view) exit(1);
    wr8(view, 'X');
    gta4_win32_shutdown();
    CHECK(contents(slot, "Complete") && contents(backup, "complete") && access(pending, F_OK) != 0,
          "Shutdown abandoned the uncommitted view and released the slot");
    CHECK(!unlink(slot) && gta4_atomic_recover_file(slot) == 1 &&
          contents(slot, "complete") && contents(backup, "complete") && access(pending, F_OK) != 0,
          "Recovery restored the missing save from its intact backup");
    unlink(slot);
    unlink(backup);
    unlink(pending);
    rmdir(dir);
}

/* Simulate guest code returning from a slow host call after the main guest
 * has gone away. ExitProcess must terminate this worker, never the test. */
static int delayed_entered, delayed_release;
static void worker_delayed_exit(CPU *c) {
    __atomic_store_n(&delayed_entered, 1, __ATOMIC_RELEASE);
    while (!__atomic_load_n(&delayed_release, __ATOMIC_ACQUIRE)) {
        struct timespec step = { 0, 1000000L };
        nanosleep(&step, NULL);
    }
    const uint32_t arg = 37;
    call_k32(c, "ExitProcess", &arg, 1);
    abort();
}

static uint32_t main_exit_code;
static void main_exit(CPU *cpu) {
    call_k32(cpu, "ExitProcess", &main_exit_code, 1);
    abort();
}
static void faulting_guest(CPU *cpu) {
    dispatch(cpu, 0xDEADF00Du);
    abort();
}
static void main_return(CPU *cpu) { cpu->eax = 37; }
static int admit(void *context) { return context != NULL; }

static void rumble_ack(const gta4_rumble_event_t *ev, void *user) {
    uint32_t *acked = user;
    if (ev->seq != __atomic_load_n(acked, __ATOMIC_RELAXED) + 1u ||
        ev->left_motor != ev->seq) abort();
    __atomic_store_n(acked, ev->seq, __ATOMIC_RELEASE);
}

static void check_rumble_restart(void) {
    for (unsigned pass = 0; pass < 3; ++pass) {
        uint32_t acked = 0;
        if (gta4_rumble_start_worker(rumble_ack, &acked)) abort();
        /* First stop an empty worker. Then race each push with the
         * consumer returning to sleep, including across ring wraps. */
        uint64_t deadline = now_ms() + 2000;
        for (uint32_t i = 1; pass && i <= 2 * GTA4_RUMBLE_RING_CAP; ++i) {
            if (gta4_rumble_push(i, 0, 10)) abort();
            while (__atomic_load_n(&acked, __ATOMIC_ACQUIRE) != i) {
                if (now_ms() >= deadline) abort();
                sched_yield();
            }
        }
        gta4_rumble_stop_worker();
    }
}

static int splash_retry;
static void splash_wait(CPU *cpu) {
    query_call(cpu, "Sleep", 1, 0x00F2D602u);
    gta4_win32_wake_for_shutdown();
    query_call(cpu, "Sleep", 1, 0x0EFFFFFEu);
    splash_retry = 1;
    query_call(cpu, "Sleep", 1, 0x00F2D602u);
}

static void check_process_result(CPU *cpu) {
    const uint32_t entry = 0x0EF01080u, original_stack = cpu->esp;
    CHECK(gta4_dispatch_register_override(entry, main_exit) == 0, "Registered main exit probe");
    cpu->eip = entry;
    CHECK(gta4_guest_run(cpu, admit, NULL, NULL) == GTA4_GUEST_CANCELLED,
          "Cancel before TLS leaves the guest untouched");
    for (unsigned i = 0; i < 2; ++i) {
        main_exit_code = i ? 0 : 37;
        cpu->eip = entry;
        cpu->esp = original_stack;
        CHECK(gta4_guest_run(cpu, admit, NULL, cpu) == GTA4_GUEST_EXITED, "C entry caught ExitProcess");
        gta4_win32_request_process_exit(0);
        gta4_win32_request_process_exit(8);
        gta4_win32_wake_for_shutdown();
        const gta4_exit_result_t r = gta4_win32_exit_result();
        CHECK(r.source == GTA4_EXIT_MAIN && r.guest_code == main_exit_code && r.host_error == 8,
              "Host wakeup preserves explicit main exit code %u", main_exit_code);
        gta4_win32_shutdown();
        CHECK(gta4_win32_exit_result().source == GTA4_EXIT_NONE && !gta4_win32_exit_result().host_error,
              "No exit result leaks into the next run");
    }
    cpu->esp = original_stack;
    cpu->eip = entry + 64;
    CHECK(!gta4_dispatch_register_override(cpu->eip, faulting_guest), "Registered fault probe");
    CHECK(gta4_guest_run(cpu, admit, NULL, cpu) == GTA4_GUEST_HOST_ERROR &&
          gta4_win32_exit_result().source == GTA4_EXIT_NONE && gta4_win32_exit_result().host_error,
          "Unknown target aborts guest without inventing ExitProcess");
    gta4_win32_shutdown();
    uint32_t worker[] = {0, 0, entry + 64, 0, 0, 0};
    CHECK(call_k32(cpu, "CreateThread", worker, 6) && gta4_win32_wait_for_guests(2000) &&
          gta4_win32_exit_result().source == GTA4_EXIT_NONE && gta4_win32_exit_result().host_error,
          "Worker fault drained without a main guest jump buffer");
    gta4_win32_shutdown();
    cpu->esp = original_stack;
    cpu->eip = entry + 96;
    CHECK(!gta4_dispatch_register_override(cpu->eip, splash_wait), "Registered splash wait");
    CHECK(gta4_guest_run(cpu, admit, NULL, cpu) == GTA4_GUEST_EXITED && splash_retry &&
          gta4_win32_exit_result().source == GTA4_EXIT_NONE && !gta4_win32_exit_result().host_error,
          "Only the splash retry after shutdown leaves Main, without reporting ExitProcess");
    gta4_win32_shutdown();
    cpu->esp = original_stack;
    cpu->eip = entry + 32;
    CHECK(gta4_guest_run(cpu, admit, NULL, cpu) == GTA4_GUEST_MISSING_ENTRY, "Missing entry rejected");
    gta4_dispatch_register_override(cpu->eip, main_return);
    CHECK(gta4_guest_run(cpu, admit, NULL, cpu) == GTA4_GUEST_RETURNED &&
          gta4_win32_exit_result().source == GTA4_EXIT_NONE, "Natural return is distinct from ExitProcess(0)");
    gta4_win32_shutdown();
    cpu->esp = original_stack;
}
#endif

/* Optional host comparison with and without GTA4_FOLD8_CE. Keep import
 * resolution, initialization and allocator setup outside the timed loop. */
static void bench_sections(CPU *cpu) {
    uint32_t cs = gta4_heap_alloc(24, 1), enter = 0, leave = 0;
    call_k32(cpu, "InitializeCriticalSection", &cs, 1);
    if (!gta4_resolve_import("KERNEL32.dll", "EnterCriticalSection", &enter) ||
        !gta4_resolve_import("KERNEL32.dll", "LeaveCriticalSection", &leave)) abort();
    const unsigned pairs = 2000000;
    struct timespec begin, end;
    clock_gettime(CLOCK_MONOTONIC, &begin);
    for (unsigned i = 0; i < pairs; ++i) {
        call_stdcall(cpu, enter, &cs, 1);
        call_stdcall(cpu, leave, &cs, 1);
    }
    clock_gettime(CLOCK_MONOTONIC, &end);
    double ns = (end.tv_sec - begin.tv_sec) * 1e9 + end.tv_nsec - begin.tv_nsec;
    printf("%.4f\n", ns / pairs);
    call_k32(cpu, "DeleteCriticalSection", &cs, 1);
}

int main(int argc, char **argv) {
    if (gta4_mem_init() != 0 || gta4_tls_init() != 0) return 1;
    gta4_tls_register_pe_directory(0u, 0u, 0u, 0u, 0u);
    if (gta4_sched_init() != 0 || gta4_dispatch_init() != 0) return 1;
    gta4_register_kernel32_shims();
    if (gta4_dispatch_registration_failed()) return 1;

    uint32_t stack_bot = 0u;
    CPU cpu;
    memset(&cpu, 0, sizeof(cpu));
    cpu.esp = gta4_stack_alloc(0x20000u, &stack_bot);
    if (argc == 2 && !strcmp(argv[1], "--bench")) {
        bench_sections(&cpu);
        gta4_win32_shutdown();
        gta4_sched_shutdown();
        gta4_dispatch_shutdown();
        gta4_tls_shutdown();
        gta4_mem_shutdown();
        return 0;
    }

    /* Allocate two Win32 auto-reset events */
    uint32_t ev_args[4] = { 0u, 0u, 0u, 0u };
    g_ev_handles[0] = call_k32(&cpu, "CreateEventA", ev_args, 4);
    g_ev_handles[1] = call_k32(&cpu, "CreateEventA", ev_args, 4);
    g_ev_arr_va = gta4_heap_alloc(8u, 1);
    wr32(g_ev_arr_va + 0u, g_ev_handles[0]);
    wr32(g_ev_arr_va + 4u, g_ev_handles[1]);
    CHECK(g_ev_handles[0] != 0u && g_ev_handles[1] != 0u, "Created Win32 test events");

    const uint32_t va_w0 = 0x0EF01000u;
    const uint32_t va_w1 = 0x0EF01020u;
    const uint32_t va_w2 = 0x0EF01040u;
    gta4_dispatch_register_override(va_w0, worker_wait_single);
    gta4_dispatch_register_override(va_w1, worker_wait_multiple);
    gta4_dispatch_register_override(va_w2, worker_sleep_loop);

    uint32_t tids[3] = { 0u, 0u, 0u };
    const uint32_t tid_va = gta4_heap_alloc(12u, 1);
    const uint32_t procs[3] = { va_w0, va_w1, va_w2 };
    uint32_t th[3] = { 0u, 0u, 0u };
    for (int i = 0; i < 3; ++i) {
        uint32_t ct_args[6] = { 0u, 0u, procs[i], (uint32_t)i, 0u, tid_va + (uint32_t)i * 4u };
        th[i] = call_k32(&cpu, "CreateThread", ct_args, 6);
        tids[i] = rd32(tid_va + (uint32_t)i * 4u);
    }
    CHECK(th[0] != 0u && th[1] != 0u && th[2] != 0u,
          "Spawned 3 guest worker threads (tids=%u,%u,%u)", tids[0], tids[1], tids[2]);

    /* Wait until all 3 workers enter blocking Wait/Sleep calls */
    uint64_t wait_start = now_ms();
    while ((now_ms() - wait_start) < 2000ull) {
        if (__atomic_load_n(&g_worker_entered[0], __ATOMIC_ACQUIRE) &&
            __atomic_load_n(&g_worker_entered[1], __ATOMIC_ACQUIRE) &&
            __atomic_load_n(&g_worker_entered[2], __ATOMIC_ACQUIRE)) {
            break;
        }
        struct timespec ts = { 0, 2000000L };
        nanosleep(&ts, NULL);
    }
    struct timespec settle = { 0, 40000000L };
    nanosleep(&settle, NULL);
    CHECK(g_worker_entered[0] && g_worker_entered[1] && g_worker_entered[2],
          "All 3 workers entered blocking waits");

#ifdef GTA4_FOLD8_CE
    const uint32_t delayed_va = 0x0EF01060u;
    gta4_dispatch_register_override(delayed_va, worker_delayed_exit);
    uint32_t delayed_args[6] = { 0u, 0u, delayed_va, 0u, 0u, 0u };
    CHECK(call_k32(&cpu, "CreateThread", delayed_args, 6), "Created delayed worker");
    wait_start = now_ms();
    while (!__atomic_load_n(&delayed_entered, __ATOMIC_ACQUIRE) && now_ms() - wait_start < 2000u) {
        struct timespec step = { 0, 1000000L };
        nanosleep(&step, NULL);
    }
    CHECK(__atomic_load_n(&delayed_entered, __ATOMIC_ACQUIRE), "Delayed worker entered host call");
    gta4_win32_set_main_exit_jmpbuf(NULL, 0);
#endif
    /* Trigger clean shutdown just like ExitProcess + Stop Game */
    uint64_t t0 = now_ms();
    gta4_win32_request_process_exit(0);
#ifdef GTA4_FOLD8_CE
    CHECK(!gta4_win32_wait_for_guests(0) && !gta4_win32_wait_for_guests(10),
          "Pending worker prevents teardown after timeout");
    CHECK(!call_k32(&cpu, "CreateThread", delayed_args, 6), "Rejected new worker during shutdown");
    __atomic_store_n(&delayed_release, 1, __ATOMIC_RELEASE);
    CHECK(gta4_win32_wait_for_guests(2000) && gta4_win32_wait_for_guests(0),
          "Worker ExitProcess drained the guest without exiting the host");
    gta4_win32_request_process_exit(0);
    const gta4_exit_result_t result = gta4_win32_exit_result();
    CHECK(!gta4_win32_guest_count() && result.source == GTA4_EXIT_WORKER &&
          result.guest_code == 37 && !result.host_error, "Delayed worker exit 37 survives wakeups");
#endif
    gta4_win32_shutdown();
#ifdef GTA4_FOLD8_CE
    CHECK(!gta4_win32_is_shutting_down(), "Shutdown state cleared after all workers left");
#endif
    uint64_t elapsed_ms = now_ms() - t0;

    CHECK(elapsed_ms < 500ull,
          "All 3 blocked workers unwound quickly on shutdown (elapsed=%llums < 500ms)",
          (unsigned long long)elapsed_ms);
    CHECK(__atomic_load_n(&g_post_wait_canary[0], __ATOMIC_SEQ_CST) == 0 &&
          __atomic_load_n(&g_post_wait_canary[1], __ATOMIC_SEQ_CST) == 0 &&
          __atomic_load_n(&g_post_wait_canary[2], __ATOMIC_SEQ_CST) == 0,
          "Zero workers resumed post-wait guest code on shutdown (canaries=%d,%d,%d)",
          g_post_wait_canary[0], g_post_wait_canary[1], g_post_wait_canary[2]);

#ifdef GTA4_FOLD8_CE
    check_process_result(&cpu);
    check_sections(&cpu);
    check_query_batch(&cpu);
    check_interrupted_save(&cpu);
    check_rumble_restart();
#endif
    gta4_sched_shutdown();
    gta4_dispatch_shutdown();
    gta4_tls_shutdown();
    gta4_mem_shutdown();

    printf("win32_worker_shutdown_test: %d failure(s)\n", g_failures);
    return g_failures ? 1 : 0;
}
