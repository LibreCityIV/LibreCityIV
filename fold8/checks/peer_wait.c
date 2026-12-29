// Mac-only regression probe for the actual Fold8 handle table. No guest program.
#include <time.h>

static _Thread_local unsigned clock_reads;
static int count_clock(clockid_t id, struct timespec *ts) {
    if (id == CLOCK_MONOTONIC) ++clock_reads;
    return clock_gettime(id, ts);
}

#define clock_gettime count_clock
#include "../../runtime/win32/kernel32_shim.c"
#undef clock_gettime
#include <assert.h>

static uint8_t arena[256];
uint8_t *g_gta4_mem_base = arena;
CPU *gta4_tls_get_current_cpu(void) { return NULL; }

static uint32_t make_event(int ready, int manual) {
    kobj_t *o = NULL;
    uint32_t h = htbl_alloc(HOBJ_EVENT, &o);
    assert(o);
    o->u.event.manual_reset = manual;
    o->u.event.signaled = ready;
    return h;
}

static uint32_t make_semaphore(void) {
    kobj_t *o = NULL;
    uint32_t h = htbl_alloc(HOBJ_SEMAPHORE, &o);
    assert(o);
    o->u.sem.max_count = o->u.sem.count = 1;
    return h;
}

#define OK GTA4_WAIT_OBJECT_0
#define TIMEOUT GTA4_WAIT_TIMEOUT
#define FAILED GTA4_WAIT_FAILED

typedef struct {
    uint32_t h[2];
    int all;
    uint32_t timeout, result;
    pthread_t thread;
} request;

static void *waiting(void *arg) {
    request *r = arg;
    r->result = gta4_wait_multiple(2, r->h, r->all, r->timeout);
    return NULL;
}

static void start(request *r, unsigned subscribers) {
    assert(!pthread_create(&r->thread, NULL, waiting, r));
    kobj_t *o = htbl_acquire(r->h[0]);
    uint64_t before = gta4_monotonic_ms();
    for (;;) {
        unsigned n = 0;
        pthread_mutex_lock(wait_lock(o));
        for (wait_link_t *p = o->groups; p; p = p->next) ++n;
        pthread_mutex_unlock(wait_lock(o));
        if (n == subscribers) break;
        assert(gta4_monotonic_ms() - before < 1000);
        sched_yield();
    }
    htbl_release(o);
}

static void finish(request *r, uint32_t expected) {
    assert(!pthread_join(r->thread, NULL));
    assert(r->result == expected);
}

static void release(uint32_t h, void (*fn)(CPU *)) {
    static CPU c;
    c.esp = 16;
    wr32(20, h);
    wr32(24, 1);
    wr32(28, 0);
    fn(&c);
    assert(c.eax == 1);
}

static void release_error(uint32_t h, uint32_t expected) {
    static CPU c;
    c.esp = 16;
    wr32(20, h);
    gta4_set_last_error(&c, 0);
    k32_ReleaseMutex(&c);
    assert(!c.eax && c.esp == 24);
    assert(gta4_get_last_error(&c) == expected);
}

static void *foreign_release(void *arg) {
    release_error(*(uint32_t *)arg, GTA4_ERROR_NOT_OWNER);
    return NULL;
}

static void mutex_ownership(void) {
    kobj_t *m;
    uint32_t h = htbl_alloc(HOBJ_MUTEX, &m);
    assert(m && gta4_wait_handle(h, 0) == OK);
    pthread_t other;
    assert(!pthread_create(&other, NULL, foreign_release, &h));
    assert(!pthread_join(other, NULL));
    assert(m->u.mutex.lock_count == 1 && m->u.mutex.owner_tid == current_tid(NULL));
    release(h, k32_ReleaseMutex);
    release_error(h, GTA4_ERROR_NOT_OWNER);
    release(h, k32_CloseHandle);
    release_error(h, GTA4_ERROR_INVALID_HANDLE);
    release_error(make_event(1, 0), GTA4_ERROR_INVALID_HANDLE);
}

static void validate(void) {
    uint32_t sem = make_semaphore();
    clock_reads = 0;
    assert(gta4_wait_handle(sem, 0) == OK);
    assert(gta4_wait_handle(sem, 0) == TIMEOUT);
    assert(!clock_reads);
    assert(gta4_wait_handle(sem, 1) == TIMEOUT && clock_reads);
    release(sem, k32_CloseHandle);

    uint32_t h[65] = {make_event(1, 0), 0};
    assert(gta4_wait_multiple(0, h, 0, 0) == FAILED);
    assert(gta4_wait_multiple(65, h, 0, 0) == FAILED);
    assert(gta4_wait_multiple(2, NULL, 0, 0) == FAILED);
    kobj_t *file;
    uint32_t closed = make_event(1, 0);
    release(closed, k32_CloseHandle);
    uint32_t invalid[] = {0, h[0], closed};
    for (int all = 0; all <= 1; ++all) {
        for (unsigned j = 0; j < 3; ++j) {
            h[1] = invalid[j];
            assert(gta4_wait_multiple(2, h, all, 0) == FAILED);
        }
    }
    h[1] = htbl_alloc(HOBJ_FILE, &file);
    assert(gta4_wait_multiple(2, h, 0, 0) == FAILED);
    assert(gta4_wait_handle(h[0], 0) == OK);
    h[1] = 0;
    assert(gta4_wait_multiple(2, h, 0, 0) == FAILED);
    for (unsigned i = 0; i < 64; ++i) h[i] = make_event(1, 0);
    assert(gta4_wait_multiple(64, h, 1, 0) == OK);
    gta4_kernel32_signal_event(h[63]);
    assert(gta4_wait_multiple(64, h, 0, 0) == OK + 63);
    assert(gta4_wait_multiple(64, h, 0, 0) == TIMEOUT);
}

static void resources(void) {
    uint32_t off = make_event(0, 0);
    uint32_t h[2] = {make_event(1, 0), off};
    assert(gta4_wait_multiple(2, h, 1, 0) == TIMEOUT);
    assert(gta4_wait_handle(h[0], 0) == OK);
    h[0] = make_semaphore();
    assert(gta4_wait_multiple(2, h, 1, 0) == TIMEOUT);
    assert(gta4_wait_multiple(2, h, 1, 3) == TIMEOUT);
    assert(gta4_wait_handle(h[0], 0) == OK);
    request sem = {{off, h[0]}, 0, 2000};
    start(&sem, 1);
    release(h[0], k32_ReleaseSemaphore);
    finish(&sem, OK + 1);
    assert(gta4_wait_handle(h[0], 0) == TIMEOUT);

    h[1] = make_event(1, 0);
    h[0] = make_event(1, 0);
    assert(gta4_wait_multiple(2, h, 0, 0) == OK);
    assert(gta4_wait_multiple(2, h, 0, 0) == OK + 1);
    h[0] = make_event(1, 1);
    h[1] = make_semaphore();
    assert(gta4_wait_multiple(2, h, 1, 0) == OK);
    assert(gta4_wait_handle(h[0], 0) == OK);
    assert(gta4_wait_handle(h[1], 0) == TIMEOUT);

    kobj_t *m, *t;
    h[0] = htbl_alloc(HOBJ_MUTEX, &m);
    h[1] = htbl_alloc(HOBJ_THREAD, &t);
    assert(gta4_wait_multiple(2, h, 1, 0) == TIMEOUT && !m->u.mutex.lock_count);
    assert(gta4_wait_handle(h[0], 0) == OK);
    request after = {{off, h[1]}, 0, 2000};
    start(&after, 1);
    guest_thread_mark_exited(t, 0);
    finish(&after, OK + 1);
    assert(gta4_wait_multiple(2, h, 1, 0) == OK && m->u.mutex.lock_count == 2);
    request owner = {{off, h[0]}, 0, 2000};
    start(&owner, 1);
    release(h[0], k32_ReleaseMutex);
    assert(m->u.mutex.lock_count == 1);
    release(h[0], k32_ReleaseMutex);
    finish(&owner, OK + 1);
}

static void competing(void) {
    uint32_t a = make_event(1, 0), b = make_event(0, 0);
    request all = {{a, b}, 1, 2000};
    start(&all, 1);
    // Taking the first object while WaitAll sleeps must force a full recheck.
    assert(gta4_wait_handle(a, 0) == OK);
    gta4_kernel32_signal_event(b);
    assert(gta4_wait_handle(b, 0) == OK);
    gta4_kernel32_signal_event(a);
    gta4_kernel32_signal_event(b);
    finish(&all, OK);
    assert(gta4_wait_handle(a, 0) == TIMEOUT && gta4_wait_handle(b, 0) == TIMEOUT);

    request reverse = {{b, a}, 1, 2000};
    start(&all, 1);
    start(&reverse, 2);
    gta4_kernel32_signal_event(a);
    gta4_kernel32_signal_event(b);
    // Only one waiter can win this pair. Wait for its unlink before rearming.
    kobj_t *o = htbl_acquire(a);
    uint64_t before = gta4_monotonic_ms();
    for (;;) {
        pthread_mutex_lock(wait_lock(o));
        int one = o->groups && !o->groups->next && !o->u.event.signaled;
        pthread_mutex_unlock(wait_lock(o));
        if (one) break;
        assert(gta4_monotonic_ms() - before < 1000);
        sched_yield();
    }
    htbl_release(o);
    gta4_kernel32_signal_event(a);
    gta4_kernel32_signal_event(b);
    finish(&all, OK);
    finish(&reverse, OK);
}

static int data_matches(const char *path, const char *expected) {
    char data[16];
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    size_t n = fread(data, 1, sizeof(data), f);
    fclose(f);
    return n == strlen(expected) && !memcmp(data, expected, n);
}

static uint32_t pending_writer(const char *path, const char *tmp, kobj_t **out) {
    kobj_t *file;
    uint32_t h = htbl_alloc(HOBJ_FILE, &file);
    assert(file && h);
    file->u.file.fd = open(tmp, O_CREAT | O_EXCL | O_WRONLY, 0600);
    assert(file->u.file.fd >= 0);
    file->u.file.is_atomic_save = 1;
    strcpy(file->u.file.save_target, path);
    strcpy(file->u.file.save_tmp, tmp);
    assert(save_claim(&file->u.file.claim, file->u.file.save_target));
    assert(write(file->u.file.fd, "next", 4) == 4);
    *out = file;
    return h;
}

static void *query_pinned_save(void *arg) {
    const char *path = arg;
    char tmp[128], bak[128];
    snprintf(tmp, sizeof(tmp), "%s.tmp", path);
    snprintf(bak, sizeof(bak), "%s.bak", path);
    assert(!gta4_atomic_recover_file(path) && data_matches(tmp, "next"));
    assert(gta4_atomic_write_file(path, "bad", 3) < 0);
    assert(gta4_atomic_write_file(tmp, "bad", 3) < 0);
    assert(gta4_atomic_write_file(bak, "bad", 3) < 0);
    return NULL;
}

static void deferred_close(void) {
    char dir[] = "/tmp/fold8-pin-XXXXXX";
    assert(mkdtemp(dir));
    char path[128], tmp[128], bak[128];
    snprintf(path, sizeof(path), "%s/slot.sav", dir);
    snprintf(tmp, sizeof(tmp), "%s.tmp", path);
    snprintf(bak, sizeof(bak), "%s.bak", path);
    assert(!gta4_atomic_write_file(path, "old", 3));
    assert(!gta4_atomic_write_file(path, "first", 5));
    // Force the initial copy into a read-only destination to fail.
    assert(open_pending_save(path, tmp, O_RDONLY) < 0 && access(tmp, F_OK) != 0);
    for (int fault = 0; fault < 3; ++fault) {
        kobj_t *obj;
        uint32_t h = pending_writer(path, tmp, &obj);
        if (fault == 2) {
            assert(htbl_acquire(h) == obj);
            release(h, k32_CloseHandle);
            assert(!unlink(tmp));
            htbl_release(obj);
        } else {
            // Restore a good descriptor before CloseHandle. The earlier I/O
            // failure must still prevent publication.
            int fd = obj->u.file.fd;
            obj->u.file.fd = fault ? open(tmp, O_RDONLY) : INT_MAX;
            assert(obj->u.file.fd >= 0);
            CPU c = {0};
            c.esp = 16;
            wr32(20, h);
            if (fault) k32_SetEndOfFile(&c);
            else k32_FlushFileBuffers(&c);
            assert(!c.eax);
            if (fault) assert(!close(obj->u.file.fd));
            obj->u.file.fd = fd;
            c.esp = 16;
            k32_CloseHandle(&c);
            assert(!c.eax);
        }
        assert(!obj->in_use && !g_save_claims && access(tmp, F_OK) != 0);
        assert(data_matches(path, "first") && data_matches(bak, "old"));
    }
    kobj_t *file;
    uint32_t h = pending_writer(path, tmp, &file);
    assert(htbl_acquire(h) == file);
    release(h, k32_CloseHandle);
    assert(file->closed && file->ref_cnt == 1 && !htbl_acquire(h));
    CPU c = {0};
    c.esp = 16;
    wr32(20, h);
    k32_CloseHandle(&c);
    assert(!c.eax && file->ref_cnt == 1 && data_matches(path, "first"));
    pthread_t reader;
    assert(!pthread_create(&reader, NULL, query_pinned_save, path));
    assert(!pthread_join(reader, NULL));
    // The last in-flight operation still owns its pin. Even after an exit
    // request the explicit guest CloseHandle must commit exactly once.
    gta4_win32_request_process_exit(0);
    htbl_release(file);
    assert(!file->in_use && !g_save_claims && data_matches(path, "next") && data_matches(bak, "first"));
    assert(access(tmp, F_OK) != 0 && !unlink(path) && !unlink(bak) && !rmdir(dir));
}

int main(void) {
    validate();
    mutex_ownership();
    resources();
    for (unsigned i = 0; i < 50; ++i) competing();
    request stop = {{make_event(0, 0), make_event(0, 0)}, 0, UINT32_MAX};
    start(&stop, 1);
    release(stop.h[0], k32_CloseHandle);
    __atomic_store_n(&g_shutting_down, 1, __ATOMIC_SEQ_CST);
    win32_wake_all_waiters();
    finish(&stop, FAILED);
    assert(!g_htbl[stop.h[0] - GTA4_HANDLE_BASE].in_use);
    __atomic_store_n(&g_shutting_down, 0, __ATOMIC_SEQ_CST);
    deferred_close();
    for (unsigned i = 1; i < GTA4_MAX_HANDLES; ++i)
        assert(!g_htbl[i].groups && !g_htbl[i].ref_cnt);
    puts("PASS WaitAll/WaitAny: validation, 64 handles, timeouts, mutex, thread, semaphore, 50 races, shutdown");
}
