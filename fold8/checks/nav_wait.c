/* Mac-only CE navigation wait probe. No guest program or assets. */
#define _DARWIN_C_SOURCE 1
#include <assert.h>
#include <pthread.h>
#include <sched.h>
#include <stdatomic.h>
#include <time.h>
#include <errno.h>

enum { NO_MAIN, ALREADY, DURING, SHUTDOWN, SECOND };
static int mode;
static unsigned timed, stock, seen;
static atomic_int go, pending, finish;

/* Freeze the Mac mutex retry during a real, contended Enter. */
static int pause_attempt(const struct timespec *ts, struct timespec *rem) {
    (void)rem;
    if (ts->tv_nsec == 100000L) {
        pending = 1;
        while (!finish) sched_yield();
    } else {
        ++stock;
        if (mode == DURING) {
            go = 1;
            while (!pending) sched_yield();
        }
    }
    return 0;
}

/* Coordinate with Main just as the worker waits. Inject one spurious wake
 * in the no-waiter case. Deadlines are checked separately from timing. */
static int on_wait(pthread_cond_t *cv, pthread_mutex_t *mu, const struct timespec *ts) {
    ++timed;
    assert(ts->tv_sec == 0 && ts->tv_nsec > 0 && ts->tv_nsec <= 10000000L);
    if (mode == NO_MAIN) return timed == 1 ? 0 : ETIMEDOUT;
    if (mode == SECOND) return ETIMEDOUT;
    assert(mode == DURING);
    go = 1;
    struct timespec limit = {2, 0};
    assert(!pthread_cond_timedwait_relative_np(cv, mu, &limit));
    return 0;
}
#define nanosleep pause_attempt
#define pthread_cond_timedwait_relative_np on_wait
#include "../../runtime/win32/kernel32_shim.c"
#undef nanosleep
#undef pthread_cond_timedwait_relative_np

static uint8_t arena[256];
uint8_t *g_gta4_mem_base = arena;
CPU *gta4_tls_get_current_cpu(void) { return NULL; }
void gta4_tls_set_current_cpu(CPU *c) { abort(); }
void gta4_tib_free(uint32_t p) { abort(); }
void gta4_stack_free(uint32_t p, uint32_t n) { abort(); }
void gta4_heap_flush_thread_cache(void) { abort(); }
void gta4_pgo_flush_profile(void) { abort(); }

static CPU owner, main_cpu;
static cs_entry_t nav = {.guest_va=0x02048FA4u};
static cs_entry_t other = {.guest_va=0x020584D0u};

static void delay(uint32_t outer, uint32_t ms, uint32_t caller, uint32_t saved) {
    owner.esp = 16;
    wr32(16, outer);
    wr32(20, ms);
    wr32(24, caller);
    wr32(28, saved);
    k32_Sleep(&owner);
    assert(owner.esp == 24);
}

static void search(void) {
    delay(0x00D93EFA, 10, 0x0174E41D, 10);
}

static void *contend(void *arg) {
    (void)arg;
    jmp_buf jb;
    if (setjmp(jb)) {
        assert(mode == SHUTDOWN);
        return NULL;
    }
    if (mode != NO_MAIN) g_tls_main_exit_jmpbuf = &jb;
    while (!go) sched_yield();
    cs_entry_t *cs = mode == SECOND ? &other : &nav;
    main_cpu.esp = 64;
    wr32(64, 0x00D93FBC);
    wr32(68, cs->guest_va);
    wr32(76, mode == SECOND ? 0x015B3C82 : mode == DURING ? 0x015B3E79 : 0x015B2640);
    assert(cs_enter(&main_cpu, cs, 1) == EBUSY);
    assert(!cs_enter(&main_cpu, cs, 0));
    assert(mode != SHUTDOWN && seen == 2);
    cs_release_owned();
    return NULL;
}

static void trial(int test) {
    mode = test;
    go = mode != DURING;
    pending = finish = 0;
    timed = stock = seen = 0;
    assert(!cs_enter(&owner, &nav, 0));
    assert(!cs_enter(&owner, &nav, 0));
    assert(!cs_enter(&owner, &other, 0));
    pthread_t main_thread;
    assert(!pthread_create(&main_thread, NULL, contend, NULL));
    if (mode == DURING) search();
    while (!pending) sched_yield();
    if (mode == NO_MAIN) {
        /* Even the same guest address cannot wake a different mutex. */
        cs_entry_t different = {.guest_va=0x02048FA4u};
        nav_wait_t w = {.cs=&different};
        nav_main_wait(&w);
        search();
        nav_main_wait(NULL);
        assert(!w.delays);
    }
    if (mode == SECOND) search();
    if (mode == ALREADY) {
        for (int i = 0; i < 8; ++i) search();
        delay(0x00D93EFA, 10, 0x01726B9E, 10);
        delay(0x00D93EFA, 10, 0x0174E41D, 11);
        delay(0x00D93EFA, 11, 0x0174E41D, 10);
        delay(0x00D93EFB, 10, 0x0174E41D, 10);
    }
    assert(stock == (mode == ALREADY ? (nav_mode == NAV_WAKE ? 4u : 12u) :
                     mode == DURING && nav_mode == NAV_TRACE ? 1u : 0u));
    if (mode == DURING && nav_mode == NAV_WAKE) assert(timed >= 1u);
    else assert(timed == (mode == NO_MAIN ? 2u : mode == SECOND ? 1u : 0u));
    assert(nav.depth == 2 && g_tls_held_cs == &other);
    if (mode == SHUTDOWN) {
        __atomic_store_n(&g_shutting_down, 1, __ATOMIC_SEQ_CST);
        finish = 1;
        assert(!pthread_join(main_thread, NULL));
        __atomic_store_n(&g_shutting_down, 0, __ATOMIC_SEQ_CST);
    }
    seen = 2;
    cs_release_owned();
    if (mode != SHUTDOWN) {
        finish = 1;
        assert(!pthread_join(main_thread, NULL));
    }
    assert(!nav_main_waiting && !nav.depth && !g_tls_held_cs);
}

static void check_activation(void) {
    assert(nav_lab_mode(NULL) == NAV_OFF);
    assert(nav_lab_mode("/data/user/0/com.gta4recomp.fold8/files") == NAV_OFF);
    assert(nav_lab_mode("/data/user/0/com.gta4recomp.fold8.lab30/files") == NAV_OFF);
    char tmp[] = "/tmp/lc-nav.XXXXXXXX";
    char app[128], files[160], marker[192];
    assert(mkdtemp(tmp));
    snprintf(app, sizeof(app), "%s/com.gta4recomp.fold8.lab3", tmp);
    snprintf(files, sizeof(files), "%s/files", app);
    snprintf(marker, sizeof(marker), "%s/fold-nav", files);
    assert(!mkdir(app, 0700) && !mkdir(files, 0700));
    assert(!setenv("GTA4_FOLD_FILES", files, 1));
    gta4_stream_wait_configure(1, 1);
    assert(nav_mode == NAV_TRACE);
    trial(ALREADY);
    trial(DURING);
    assert(nav_blocked == 2 && nav_delays == 9 && !nav_accelerated);
    assert(nav_count == 2 && nav_longest[0].site == 0x015B2640 && nav_longest[0].delays == 8);
    assert(nav_longest[1].site == 0x015B3E79 && nav_longest[1].delays == 1);
    for (unsigned i = 0; i < nav_count; ++i)
        assert(nav_longest[i].worker == 2017 && !nav_longest[i].bypassed &&
               nav_longest[i].overlap_ns <= nav_longest[i].wait_ns);
    assert(!symlink("missing", marker));
    assert(nav_lab_mode(files) == NAV_TRACE && !unlink(marker));
    int fd = open(marker, O_CREAT | O_EXCL | O_WRONLY, 0600);
    assert(fd >= 0 && write(fd, "1", 1) == 1 && nav_lab_mode(files) == NAV_TRACE);
    assert(!ftruncate(fd, 0) && !close(fd));
    gta4_stream_wait_configure(1, 0);
    assert(nav_mode == NAV_OFF);
    trial(ALREADY);
    assert(!nav_blocked && !nav_delays && !nav_accelerated && !nav_count);
    gta4_stream_wait_configure(1, 1);
    assert(nav_mode == NAV_WAKE && !unlink(marker));
    trial(SECOND);
    assert(!nav_blocked && !nav_accelerated && nav_count == 1);
    assert(nav_longest[0].site == 0x015B3C82 && !nav_longest[0].delays);
    assert(!rmdir(files) && !rmdir(app) && !rmdir(tmp));
}

int main(void) {
    pthread_mutexattr_t attr;
    assert(!pthread_mutexattr_init(&attr));
    assert(!pthread_mutexattr_settype(&attr, PTHREAD_MUTEX_RECURSIVE));
    assert(!pthread_mutex_init(&nav.mtx, &attr));
    assert(!pthread_mutex_init(&other.mtx, &attr));
    assert(!pthread_mutexattr_destroy(&attr));
    jmp_buf worker;
    g_tls_worker_exit_jmpbuf = &worker;
    g_tls_tid = 2017;
    check_activation();
    g_tls_worker_exit_jmpbuf = NULL;
    stock = timed = 0;
    assert(!cs_enter(&owner, &nav, 0));
    search(); /* Right lock, wrong thread. */
    cs_release_owned();
    g_tls_worker_exit_jmpbuf = &worker;
    search(); /* Right thread, no lock. */
    assert(!cs_enter(&owner, &other, 0));
    search();
    cs_release_owned();
    assert(stock == 3 && timed == 0);
    for (int i = 0; i < 12; ++i)
        for (int test = NO_MAIN; test <= SHUTDOWN; ++test) trial(test);
    assert(nav_blocked == 36 && nav_delays == 121 && nav_accelerated == 108);
    assert(nav_count == 16);
    for (unsigned i = 0; i < nav_count; ++i)
        assert(nav_longest[i].bypassed == nav_longest[i].delays);
    gta4_stream_wait_configure(1, 1);
    assert(nav_mode == NAV_TRACE && !nav_main_waiting && !nav_accelerated && !nav_count);
    assert(!pthread_mutex_destroy(&other.mtx));
    assert(!pthread_mutex_destroy(&nav.mtx));
    puts("IV search delay: contention, spurious wakeup, stack, recursion and shutdown passed");
}
