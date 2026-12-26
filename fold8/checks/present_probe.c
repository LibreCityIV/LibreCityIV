/* The Python driver extracts both unmodified shim entry points into present_paths.inc. */
#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <fcntl.h>
#include <stdint.h>
#include <string.h>
#include <time.h>

static int bench;
static uint64_t wall, cpu, reads;
static uint64_t gta4_now_ns(clockid_t clock) {
    if (!bench) {
        ++reads;
        return clock == CLOCK_MONOTONIC ? wall : cpu;
    }
    struct timespec ts;
    assert(clock_gettime(clock, &ts) == 0);
    return (uint64_t)ts.tv_sec * 1000000000 + ts.tv_nsec;
}
#include "fold8_present.h"
#include "fold8_frame.h"

#define GTA4_FOLD8_CE 1
#define GTA4_ENABLE_DXVK_NATIVE 1
#define GTA4_S_OK 0
#define GTA4_ARG(c, n) ((c)->args[n])
#define GTA4_RET_STDCALL(c, n, v) ((c)->argc = (n), (c)->hr = (v))
typedef struct { uint32_t args[6], argc, hr; } CPU;
static CPU guest = { .args = {1, 2, 3, 4, 5, 6} };
static uint32_t g_stat_tex, g_stat_vb, g_stat_ib, g_stat_rt, g_stat_vs, g_stat_ps;
static uint64_t g_stat_state_calls, g_stat_state_hits, g_stat_const_writes;
static uint32_t g_d3d9_frames, diagnostics;
static int missing, skipped;

/* The fake receiver is linked separately to exercise the production weak symbol. */
static int opt_in = -1;
static unsigned hellos;
static _Thread_local int pending;
static _Thread_local EventV1 expected_end;

uint64_t receive_event(const EventV1 *event) {
    if (event->kind == FOLD8_FRAME_HELLO) {
        const EventV1 hello = { .size = sizeof(EventV1), .kind = FOLD8_FRAME_HELLO };
        assert(!memcmp(&hello, event, sizeof(hello)));
        assert(__atomic_add_fetch(&hellos, 1, __ATOMIC_RELAXED) == 1);
        assert(opt_in >= 0);
        return opt_in;
    }
    assert(opt_in == 1);
    if (event->kind == FOLD8_FRAME_BEGIN) {
        assert(!pending);
        EventV1 begin = { .size = sizeof(EventV1), .kind = FOLD8_FRAME_BEGIN,
            .flags = event->flags & FOLD8_FRAME_SC, .frame = event->frame };
        assert(!memcmp(&begin, event, sizeof(begin)));
        expected_end = begin;
        expected_end.kind = FOLD8_FRAME_END;
        pending = 1;
    } else {
        assert(pending && !memcmp(&expected_end, event, sizeof(expected_end)));
        pending = 0;
    }
    return 0; /* A receiver can drop BEGIN. END must still arrive. */
}

static uint32_t d3d9_present_frame(int swapchain);

static void d3d9_present_pre_hook(uint32_t *frame, uint32_t *draws, uint64_t *a, uint64_t *b, int swapchain) {
    *frame = d3d9_present_frame(swapchain);
    assert(pending == (opt_in == 1));
    if (pending) {
        assert(expected_end.frame == *frame);
        assert(expected_end.flags == (swapchain ? FOLD8_FRAME_SC : 0));
    }
    *draws = *frame % 11;
    *a = *b = 0;
    g_stat_state_calls += 12;
    g_stat_state_hits += 7;
    g_stat_const_writes += 41;
}
#define d3d9_present_post_hook(frame, draws, a, b, valid) \
    assert((valid) == (!missing && !skipped && frame != 242))

static uint32_t backend(uint32_t a, uint32_t b, uint32_t c, uint32_t d, uint32_t e, uint32_t f, int swapchain) {
    assert(a == 1 && b == 2 && c == 3 && d == 4 && e == 5 && f == g_d3d9_frames);
    wall += 1500000;
    cpu += 600000;
    const uint32_t hr = f == 242 ? 0x8876086cu : 0;
    if (opt_in == 1) {
        assert(pending && expected_end.flags == (swapchain ? FOLD8_FRAME_SC : 0));
        expected_end.flags |= FOLD8_FRAME_RESULT;
        memcpy(&expected_end.result, &hr, sizeof(hr));
    }
    return hr;
}
static uint32_t dev(uint32_t a, uint32_t b, uint32_t c, uint32_t d, uint32_t e, uint32_t f) {
    return backend(a, b, c, d, e, f, 0);
}
static uint32_t sc(uint32_t a, uint32_t b, uint32_t c, uint32_t d, uint32_t e, uint32_t flags, uint32_t f) {
    assert(flags == 6);
    return backend(a, b, c, d, e, f, 1);
}
typedef struct { __typeof__(&dev) dev_present; __typeof__(&sc) sc_present; } gta4_d3d9_backend_ops_t;
static const gta4_d3d9_backend_ops_t *gta4_be_active_fast(void) {
    static const gta4_d3d9_backend_ops_t be = {dev, sc};
    return missing ? NULL : &be;
}
static int gta4_fold_present(uint32_t frame, uint32_t hr, uint32_t draws, ...) {
    assert(!pending);
    assert(frame == g_d3d9_frames && hr == (frame == 242 ? 0x8876086cu : 0) && draws == frame % 11);
    ++diagnostics;
    wall += 300000;
    cpu += 200000;
    return !missing && !skipped;
}
#include "present_paths.inc"

static void *race_first_frame(void *arg) {
    for (int i = 0; i < 2048; ++i) {
        uint32_t frame = d3d9_present_frame(i % 2);
        assert(pending && expected_end.frame == frame);
        fold_frame_event(FOLD8_FRAME_END, frame, i % 2, 0, 0);
        assert(!pending);
    }
    return arg;
}

static void race_hello(void) {
    opt_in = 1;
    pthread_t workers[4];
    for (int i = 0; i < 4; ++i) assert(!pthread_create(&workers[i], NULL, race_first_frame, NULL));
    for (int i = 0; i < 4; ++i) assert(!pthread_join(workers[i], NULL));
    assert(hellos == 1 && g_d3d9_frames == 4 * 2048);
}

static void *other_thread(void *arg) {
    sc_Present(arg);
    return NULL;
}

static void start(const char *file) {
    int fd = open(file, O_EXCL|O_WRONLY|O_CREAT, 0600);
    assert(fd >= 0 && dprintf(fd, "# version=1\n# config=a=b\n") > 0);
    assert(gta4_fold_profiler_start(fd));
    g_d3d9_frames = g_stat_state_calls = g_stat_state_hits = g_stat_const_writes = 0;
}

static void microbench(void) {
    bench = 1;
    opt_in = 0;
    /* Warm up HELLO and measure just the two disabled event sites. */
    const unsigned pairs = 10000000;
    dev_Present(&guest);
    uint64_t start_ns = gta4_now_ns(CLOCK_MONOTONIC);
    for (unsigned i = 0; i < pairs; ++i) {
        fold_frame_event(FOLD8_FRAME_BEGIN, i, 0, 0, 0);
        fold_frame_event(FOLD8_FRAME_END, i, 0, 1, 0);
    }
    printf("frame_hook=off pairs=%u pair_ns=%.2f\n", pairs,
           (double)(gta4_now_ns(CLOCK_MONOTONIC) - start_ns) / pairs);
    assert(hellos == 1);
    for (int active = 0; active < 2; ++active) {
        if (active) assert(gta4_fold_profiler_start(open("/dev/null", O_WRONLY)));
        uint64_t cost = 0, flush = 0;
        const int n = 100000;
        for (int i = 0; i < n; i += 100) {
            uint64_t t = gta4_now_ns(CLOCK_MONOTONIC);
            for (int k = 0; k < 100; ++k) dev_Present(&guest);
            uint64_t end = gta4_now_ns(CLOCK_MONOTONIC);
            cost += end - t;
            if (active) gta4_fold_profiler_flush();
            flush += gta4_now_ns(CLOCK_MONOTONIC) - end;
        }
        assert(!active || (fold_prof.accepted == n && !fold_prof.dropped));
        gta4_fold_profiler_stop();
        printf("enabled=%d frames=%d hot_ns=%.2f flush_ns=%.2f\n",
               active, n, (double)cost/n, (double)flush/n);
    }
}

static void *producer(void *arg) {
    static uint32_t counter;
    for (int i = 0; i < 50000; ++i) {
        uint32_t f = __atomic_add_fetch(&counter, 1, __ATOMIC_RELAXED);
        fold_sample s;
        uint32_t session = fold_begin(&s);
        if (session) {
            fold_backend_end(&s);
            fold_finish(&s, session, "dev", 1, f, 0, 1, f, f, f);
        }
    }
    return arg;
}

static void *pauses(void *arg) {
    for (int i = 0; i < 30000; ++i) gta4_fold_profiler_pause(i%2);
    return arg;
}

static void stress(void) {
    bench = 1; // Use real thread clocks without shared test state.
    pthread_t workers[4];
    assert(gta4_fold_profiler_start(open("/dev/null", O_WRONLY)));
    for (int i = 0; i < 4; ++i)
        assert(!pthread_create(&workers[i], NULL, i == 3 ? pauses : producer, NULL));
    for (int i = 0; i < 5000; ++i) {
        if (i%500 == 499) {
            gta4_fold_profiler_stop();
            assert(gta4_fold_profiler_start(open("/dev/null", O_WRONLY)));
        } else gta4_fold_profiler_flush();
    }
    for (int i = 0; i < 4; ++i) assert(!pthread_join(workers[i], NULL));
    gta4_fold_profiler_stop();
    assert(!fold_prof.stream && !fold_prof.size);
}

int main(int argc, char **argv) {
    if (argc > 1 && !strcmp(argv[1], "--thread")) { race_hello(); stress(); return 0; }
    if (argc > 1 && !strcmp(argv[1], "--race")) { race_hello(); return 0; }
    if (argc > 1 && !strcmp(argv[1], "--bench")) { microbench(); return 0; }
    if (argc > 1 && !strcmp(argv[1], "--on")) opt_in = 1;
    if (argc > 1 && !strcmp(argv[1], "--off")) opt_in = 0;
    if (argc > 1 && !strcmp(argv[1], "--invalid")) opt_in = 2;
    dev_Present(&guest);
    assert(!reads && guest.argc == 5 && !guest.hr && diagnostics == 1);
    skipped = 1; // Android window gate declined, backend still returns D3D_OK.
    sc_Present(&guest);
    dev_Present(&guest);
    assert(!guest.hr && diagnostics == 3);
    skipped = 0;
    diagnostics = 1;
    assert(!gta4_fold_profiler_start(-1));
    start("frames.csv");
    int duplicate = open("/dev/null", O_WRONLY);
    assert(!gta4_fold_profiler_start(duplicate) && fcntl(duplicate, F_GETFD) == -1);
    uint64_t t = 1000000000;
    for (int i = 1; i <= 240; ++i) {
        wall = t;
        if (i % 2) dev_Present(&guest); else sc_Present(&guest);
        if (i == 120) gta4_fold_profiler_flush();
        t += i < 120 ? 33333000 : 66667000;
    }
    gta4_fold_profiler_pause(1);
    gta4_fold_profiler_pause(1);
    wall += 2500000000;
    gta4_fold_profiler_pause(0);
    dev_Present(&guest);
    wall += 50000000 - 1800000;
    pthread_t tid;
    assert(!pthread_create(&tid, NULL, other_thread, &guest));
    assert(!pthread_join(tid, NULL) && guest.hr == 0x8876086cu && guest.argc == 6);
    missing = 1;
    dev_Present(&guest);
    missing = 0;
    assert(guest.argc == 5 && !guest.hr && diagnostics == 244);
    fold_sample old;
    uint32_t session = fold_begin(&old);
    fold_backend_end(&old);
    gta4_fold_profiler_stop();
    gta4_fold_profiler_stop();
    start("loss.csv");
    fold_finish(&old, session, "dev", 1, 900, 0, 0, 0, 0, 0);
    for (int i = 0; i < FOLD_RING + 10; ++i) dev_Present(&guest);
    gta4_fold_profiler_flush();
    dev_Present(&guest);
    gta4_fold_profiler_stop();

    assert(gta4_fold_profiler_start(open("/dev/null", O_WRONLY)));
    for (int i = 0; i < FOLD_LIMIT; ++i) {
        dev_Present(&guest);
        if ((i+1) % FOLD_RING == 0) gta4_fold_profiler_flush();
    }
    uint64_t before = reads;
    dev_Present(&guest);
    gta4_fold_profiler_flush();
    assert(reads == before && !fold_prof.stream && !fold_prof.dropped);
    g_d3d9_frames = UINT32_MAX;
    dev_Present(&guest);
    assert(!g_d3d9_frames && !pending && hellos == (unsigned)(opt_in >= 0));
    return 0;
}
