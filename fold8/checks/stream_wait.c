// Mac probes for CE loader waits and shutdown of an idle queue.
// No game code or assets. Times are observations, never assertions.
#include "../../runtime/win32/kernel32_shim.c"
#include <assert.h>
#ifdef NDEBUG
#error This probe needs assertions enabled.
#endif

static uint8_t arena[512];
uint8_t *g_gta4_mem_base = arena;
CPU *gta4_tls_get_current_cpu(void) { return NULL; }
int gta4_mem_query(uint32_t p, uint32_t *base, uint32_t *size, int *prot) {
    *base = 0;
    *size = sizeof(arena);
    *prot = GTA4_PROT_RW;
    return p < sizeof(arena);
}

static CPU producer, consumer;
static uint32_t sem_handle;
static uint64_t release_ns;

static uint64_t now_ns(void) {
    struct timespec ts;
    assert(clock_gettime(CLOCK_MONOTONIC, &ts) == 0);
    return (uint64_t)ts.tv_sec * 1000000000 + ts.tv_nsec;
}

static void *complete(void *arg) {
    unsigned ms = *(const unsigned *)arg;
    if (ms) {
        struct timespec t = {0, ms * 1000000L};
        while (nanosleep(&t, &t)) assert(errno == EINTR);
    }
    producer.esp = 64;
    wr32(68, sem_handle);
    wr32(72, 1);
    wr32(76, 0);
    release_ns = now_ns();
    k32_ReleaseSemaphore(&producer);
    assert(producer.eax == 1);
    return NULL;
}

static uint32_t poll_loader(uint32_t handle, uint32_t ms, uint32_t caller) {
    consumer.esp = 16;
    wr32(16, 0x00D93CA4);
    wr32(20, handle);
    wr32(24, ms);
    wr32(28, caller);
    wr32(32, handle);
    k32_WaitForSingleObject(&consumer);
    assert(consumer.esp == 28 && rd32(28) == caller && rd32(32) == handle);
    return consumer.eax;
}

static void sleep_loader(uint32_t caller) {
    consumer.esp = 20;
    wr32(20, 0x00D93EFA);
    wr32(24, 10);
    wr32(28, caller);
    wr32(32, 10);
    k32_Sleep(&consumer);
    assert(consumer.esp == 28 && rd32(28) == caller && rd32(32) == 10);
}

static void check_guards(void) {
    gta4_stream_wait_stats_t stats;
    gta4_stream_wait_configure(1, 1);
    assert(poll_loader(sem_handle, 0, 0x016EB31F) == GTA4_WAIT_TIMEOUT);
    assert(poll_loader(sem_handle, 1, 0x016EB31E) == GTA4_WAIT_TIMEOUT);
    assert(poll_loader(0, 0, 0x016EB31E) == GTA4_WAIT_FAILED);
    gta4_stream_wait_get_stats(&stats);
    assert(stats.waits == 0);
    assert(poll_loader(sem_handle, 0, 0x016EB31E) == GTA4_WAIT_TIMEOUT);
    sleep_loader(0x016EB35D);
    sleep_loader(0x016EB35C);
    assert(poll_loader(0xDEADBEEF, 0, 0x016EB31E) == GTA4_WAIT_FAILED);
    sleep_loader(0x016EB35C);
    __atomic_store_n(&g_shutting_down, 1, __ATOMIC_RELEASE);
    assert(poll_loader(sem_handle, 0, 0x016EB31E) == GTA4_WAIT_FAILED);
    __atomic_store_n(&g_shutting_down, 0, __ATOMIC_RELEASE);
    gta4_stream_wait_get_stats(&stats);
    assert(stats.waits == 3 && stats.timeouts == 1 && stats.failures == 2 && !stats.skipped_sleeps);
    assert(poll_loader(sem_handle, 0, 0x016EB31E) == GTA4_WAIT_TIMEOUT);
    sleep_loader(0x016EB35C);
    sleep_loader(0x016EB35C);
    gta4_stream_wait_get_stats(&stats);
    assert(stats.skipped_sleeps == 1);

    /* A handle recycled as a thread must retain its zero-time poll. */
    kobj_t *thread = NULL;
    uint32_t th = htbl_alloc(HOBJ_THREAD, &thread);
    assert(thread);
    assert(poll_loader(th, 0, 0x016EB31E) == GTA4_WAIT_TIMEOUT);
    assert(!g_stream_timeout_cpu);
    thread->u.thread.cleanup_ready = 1;
    consumer.esp = 16;
    wr32(20, th);
    k32_CloseHandle(&consumer);
    assert(consumer.eax == 1);

    /* Production path without profiling, including semaphore overflow. */
    gta4_stream_wait_configure(1, 0);
    unsigned immediate = 0;
    complete(&immediate);
    producer.esp = 64;
    wr32(68, sem_handle);
    wr32(72, INT32_MAX);
    wr32(76, 0);
    k32_ReleaseSemaphore(&producer);
    assert(!producer.eax);
    assert(poll_loader(sem_handle, 0, 0x016EB31E) == GTA4_WAIT_OBJECT_0);
    assert(poll_loader(sem_handle, 0, 0x016EB31E) == GTA4_WAIT_TIMEOUT);
    sleep_loader(0x016EB35C);
    assert(!g_stream_timeout_cpu);
    gta4_stream_wait_get_stats(&stats);
    assert(!stats.waits && !stats.skipped_sleeps && !stats.sleep_ns && !stats.wait_ns);
}

enum { POOL = 128, WORKER = 224, PEER = 256 };
typedef struct {
    kobj_t *thread;
    uint32_t worker, ack;
} Idle;

static void *idle_queue(void *arg) {
    Idle *idle = arg;
    g_tls_thread_obj = idle->thread;
    /* No timer can masquerade as a successful wake. verify.py bounds the probe. */
    uint32_t result = wait_handle_impl(sem_handle, UINT32_MAX, NULL, idle->worker);
    assert(result == (idle->ack ? GTA4_WAIT_TIMEOUT : GTA4_WAIT_OBJECT_0));
    if (idle->ack) {
        CPU c = {.esp = 320};
        wr32(c.esp + 4, idle->ack);
        wr32(c.esp + 8, 1);
        wr32(c.esp + 12, 0);
        k32_ReleaseSemaphore(&c);
        assert(c.eax == 1);
    }
    return NULL;
}

static void close_test_handle(uint32_t h) {
    consumer.esp = 16;
    wr32(20, h);
    k32_CloseHandle(&consumer);
    assert(consumer.eax == 1);
}

static void check_close_wake(void) {
    kobj_t *thread, *peer, *done;
    uint32_t th = htbl_alloc(HOBJ_THREAD, &thread), other = htbl_alloc(HOBJ_THREAD, &peer);
    uint32_t ack = htbl_alloc(HOBJ_SEMAPHORE, &done);
    assert(th && other && ack);
    done->u.sem.max_count = 1;
    wr32(POOL + 0x48, sem_handle);
    wr32(WORKER, POOL);
    wr32(WORKER + 4, th);
    wr32(WORKER + 12, ack);
    wr8(WORKER + 0x18, 1);
    jmp_buf jb;
    gta4_win32_set_main_exit_jmpbuf(&jb, 1);
    CPU c = {.ebx = POOL, .edi = WORKER, .esp = 96};
    wr32(96, 0x0120E728u);
    wr32(100, ack);
    wr32(104, UINT32_MAX);
    done->u.sem.count = 1;
    assert(stream_wait(&c) == GTA4_WAIT_OBJECT_0 && !thread->u.thread.retiring_wait);
    gta4_win32_enable_close_wake();
    wr8(WORKER + 0x18, 0);
    done->u.sem.count = 1;
    assert(stream_wait(&c) == GTA4_WAIT_OBJECT_0 && !thread->u.thread.retiring_wait);
    c.edi = sizeof(arena) - 8;
    ce_notify_retiring_worker(&c, ack);
    c.edi = WORKER;

    Idle a = {thread, WORKER, ack}, b = {peer, PEER, 0};
    pthread_t first, second;
    assert(!pthread_create(&first, NULL, idle_queue, &a));
    assert(!pthread_create(&second, NULL, idle_queue, &b));
    kobj_t *queue = htbl_acquire(sem_handle);
    for (;;) {
        pthread_mutex_lock(&g_htbl_lock);
        unsigned refs = queue->ref_cnt;
        pthread_mutex_unlock(&g_htbl_lock);
        if (refs == 3) break;
        sched_yield();
    }
    wr8(WORKER + 0x18, 1);
    assert(stream_wait(&c) == GTA4_WAIT_OBJECT_0);
    assert(!pthread_join(first, NULL));
    assert(!peer->u.thread.retiring_wait && thread->u.thread.retiring_wait);
    assert(!done->u.sem.count && gta4_wait_handle(sem_handle, 0) == GTA4_WAIT_TIMEOUT);
    unsigned immediate = 0;
    complete(&immediate);
    assert(!pthread_join(second, NULL));
    assert(!queue->u.sem.count && queue->ref_cnt == 1);
    htbl_release(queue);

    /* A late entrant sees the predicate. A real permit still takes priority. */
    g_tls_thread_obj = thread;
    CPU late = {.ebx = WORKER, .esp = 384};
    wr32(384, 0x0120E977u);
    wr32(388, sem_handle);
    wr32(392, 1000);
    k32_WaitForSingleObject(&late);
    assert(late.eax == GTA4_WAIT_TIMEOUT);
    complete(&immediate);
    assert(wait_handle_impl(sem_handle, UINT32_MAX, NULL, WORKER) == GTA4_WAIT_OBJECT_0);
    g_tls_thread_obj = NULL;
    thread->u.thread.cleanup_ready = peer->u.thread.cleanup_ready = 1;
    close_test_handle(th);
    close_test_handle(other);
    close_test_handle(ack);
    assert(htbl_alloc(HOBJ_THREAD, &thread) == th && !thread->u.thread.retiring_wait);
    thread->u.thread.cleanup_ready = 1;
    close_test_handle(th);
    gta4_win32_set_main_exit_jmpbuf(NULL, 0);
}

static uint32_t event_handle;

static void *blocked_loader(void *arg) {
    jmp_buf jb;
    if (setjmp(jb)) return arg;
    g_tls_worker_exit_jmpbuf = &jb;
    for (;;) {
        assert(poll_loader(event_handle, 0, 0x016EB31E) == GTA4_WAIT_TIMEOUT);
        sleep_loader(0x016EB35C);
    }
}

static void check_interruption(void) {
    kobj_t *event;
    event_handle = htbl_alloc(HOBJ_EVENT, &event);
    assert(event && event_handle);
    gta4_stream_wait_configure(1, 1);
    gta4_kernel32_signal_event(event_handle);
    assert(poll_loader(event_handle, 0, 0x016EB31E) == GTA4_WAIT_OBJECT_0);
    assert(!gta4_kernel32_is_event_signaled(event_handle));
    gta4_win32_set_app_paused(1);
    pthread_t worker;
    assert(!pthread_create(&worker, NULL, blocked_loader, event));
    uint64_t start = now_ns();
    for (;;) {
        pthread_mutex_lock(&event->u.event.mtx);
        unsigned waiting = event->u.event.waiters;
        pthread_mutex_unlock(&event->u.event.mtx);
        if (waiting) break;
        assert(now_ns() - start < 2000000000ULL);
        sched_yield();
    }
    gta4_win32_request_process_exit(0);
    void *result;
    assert(!pthread_join(worker, &result) && result == event);
    assert(!gta4_win32_is_app_paused() && !event->ref_cnt && !event->u.event.waiters);
    consumer.esp = 16;
    wr32(20, event_handle);
    k32_CloseHandle(&consumer);
    assert(consumer.eax == 1 && !event->in_use);
}

static void run(int pair, int timed, unsigned delay) {
    gta4_stream_wait_configure(timed, 1);
    pthread_t thread;
    if (delay) assert(!pthread_create(&thread, NULL, complete, &delay));
    else complete(&delay);
    const uint64_t start = now_ns();
    unsigned timeouts = 0;
    for (;;) {
        uint32_t result = poll_loader(sem_handle, 0, 0x016EB31E);
        if (result == GTA4_WAIT_OBJECT_0) break;
        assert(result == GTA4_WAIT_TIMEOUT && now_ns() - start < 2000000000ULL);
        ++timeouts;
        sleep_loader(0x016EB35C);
    }
    const uint64_t end = now_ns();
    if (delay) assert(!pthread_join(thread, NULL));
    assert(gta4_wait_handle(sem_handle, 0) == GTA4_WAIT_TIMEOUT);
    gta4_stream_wait_stats_t stats;
    gta4_stream_wait_get_stats(&stats);
    assert(stats.waits == timeouts + 1 && stats.timeouts == timeouts && !stats.failures);
    assert(stats.skipped_sleeps == (timed ? timeouts : 0));
    if (timed) assert(stats.sleep_ns == 0);
    uint64_t ready = release_ns > start ? release_ns : start;
    assert(end >= ready);
    printf("%d,%s,%u,%u,%llu,%llu,%llu\n", pair, timed ? "wait" : "poll", delay,
           timeouts, (unsigned long long)(ready - start), (unsigned long long)(end - start),
           (unsigned long long)(end - ready));
}

int main(void) {
    consumer.esp = 16;
    wr32(24, 0);
    wr32(28, 1);
    k32_CreateSemaphoreA(&consumer);
    sem_handle = consumer.eax;
    assert(sem_handle && gta4_wait_handle(sem_handle, 1) == GTA4_WAIT_TIMEOUT);
    assert(gta4_wait_handle(0, 10) == GTA4_WAIT_FAILED);
    check_guards();
    check_close_wake();
    puts("pair,mode,delay_ms,timeouts,ready_ns,total_ns,after_ready_ns");
    unsigned delays[] = {0, 1, 4, 8, 12};
    for (int i = 0; i < 12; ++i) {
        for (unsigned j = 0; j < sizeof(delays) / sizeof(*delays); ++j) {
            run(i, i % 2, delays[j]);
            run(i, 1 - i % 2, delays[j]);
        }
    }
    consumer.esp = 16;
    wr32(20, sem_handle);
    k32_CloseHandle(&consumer);
    assert(consumer.eax == 1);
    check_interruption();
    return 0;
}
