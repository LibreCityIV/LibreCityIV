/* Included once by d3d9_shim.c. Render threads only sample and enqueue.
 * The telemetry thread owns formatting and IO, serialized with start/stop. */
#ifndef GTA4_FOLD8_PRESENT_H
#define GTA4_FOLD8_PRESENT_H

#include <inttypes.h>
#include <pthread.h>
#include <stdio.h>
#include <unistd.h>

enum { FOLD_RING = 512, FOLD_LIMIT = 108000 };
typedef struct {
    uint64_t wall, cpu, backend, backend_cpu, diag, diag_cpu;
    uint64_t states, hits, constants;
    uint32_t frame, tid, hr, draws, before, after;
    const char *path; /* NULL for lifecycle events */
    int called;
} fold_sample;

static struct {
    pthread_mutex_t queue, io;
    fold_sample ring[FOLD_RING];
    unsigned head, size, accepted, dropped;
    uint32_t epoch, generation, active;
    FILE *stream;
    fold_sample previous;
} fold_prof = { .queue = PTHREAD_MUTEX_INITIALIZER, .io = PTHREAD_MUTEX_INITIALIZER };

/* Caller holds queue. Never wait for the consumer or overwrite unread rows. */
static void fold_enqueue(const fold_sample *s) {
    if (fold_prof.size == FOLD_RING) {
        ++fold_prof.dropped;
        return;
    }
    fold_prof.ring[(fold_prof.head + fold_prof.size++) % FOLD_RING] = *s;
    if (++fold_prof.accepted == FOLD_LIMIT)
        __atomic_store_n(&fold_prof.active, 0, __ATOMIC_RELEASE);
}

void gta4_fold_profiler_pause(int paused) {
    pthread_mutex_lock(&fold_prof.queue);
    if (__atomic_load_n(&fold_prof.active, __ATOMIC_RELAXED) &&
        (__atomic_load_n(&fold_prof.epoch, __ATOMIC_RELAXED) & 1) != !!paused) {
        fold_sample event = { .wall = gta4_now_ns(CLOCK_MONOTONIC) };
        event.after = __atomic_add_fetch(&fold_prof.epoch, 1, __ATOMIC_RELEASE);
        fold_enqueue(&event);
    }
    pthread_mutex_unlock(&fold_prof.queue);
}

static inline uint32_t fold_begin(fold_sample *s) {
    uint32_t session = __atomic_load_n(&fold_prof.active, __ATOMIC_ACQUIRE);
    if (session) {
        s->before = __atomic_load_n(&fold_prof.epoch, __ATOMIC_ACQUIRE);
        s->cpu = gta4_now_ns(CLOCK_THREAD_CPUTIME_ID);
        s->wall = gta4_now_ns(CLOCK_MONOTONIC);
    }
    return session;
}

static inline void fold_backend_end(fold_sample *s) {
    s->backend = gta4_now_ns(CLOCK_MONOTONIC) - s->wall;
    s->backend_cpu = gta4_now_ns(CLOCK_THREAD_CPUTIME_ID) - s->cpu;
}

static void fold_finish(fold_sample *s, uint32_t session, const char *path, int called,
                        uint32_t frame, uint32_t hr, uint32_t draws,
                        uint64_t states, uint64_t hits, uint64_t constants) {
    s->diag = gta4_now_ns(CLOCK_MONOTONIC) - s->wall - s->backend;
    s->diag_cpu = gta4_now_ns(CLOCK_THREAD_CPUTIME_ID) - s->cpu - s->backend_cpu;
    s->after = __atomic_load_n(&fold_prof.epoch, __ATOMIC_ACQUIRE);
#ifdef __ANDROID__
    s->tid = (uint32_t)gettid();
#else
    /* Synthetic thread numbers for host probes. Do not log pthread pointers. */
    static uint32_t next;
    static _Thread_local uint32_t tid;
    if (!tid) tid = __atomic_add_fetch(&next, 1, __ATOMIC_RELAXED);
    s->tid = tid;
#endif
    s->path = path;
    s->called = called;
    s->frame = frame;
    s->hr = hr;
    s->draws = draws;
    s->states = states;
    s->hits = hits;
    s->constants = constants;
    pthread_mutex_lock(&fold_prof.queue);
    if (session == __atomic_load_n(&fold_prof.active, __ATOMIC_RELAXED))
        fold_enqueue(s);
    pthread_mutex_unlock(&fold_prof.queue);
}

static void fold_write(FILE *out, const fold_sample *s) {
    if (!s->path) {
        fprintf(out, "# pause=%" PRIu64 ",%u\n", s->wall, s->after);
        return;
    }
    fprintf(out, "%u,%u,%s,%d,0x%08x,%" PRIu64 ",%" PRIu64 ",%" PRIu64
            ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%u,%u,%u,",
            s->frame, s->tid, s->path, s->called, s->hr, s->wall, s->cpu,
            s->backend, s->backend_cpu, s->diag, s->diag_cpu, s->before, s->after, s->draws);
    const fold_sample *p = &fold_prof.previous;
    if (s->frame == p->frame + 1 && s->states >= p->states &&
        s->hits >= p->hits && s->constants >= p->constants)
        fprintf(out, "%" PRIu64 ",%" PRIu64 ",%" PRIu64 "\n",
                s->states - p->states, s->hits - p->hits, s->constants - p->constants);
    else
        fputs(",,\n", out); /* No reliable baseline after loss or counter reset. */
    fold_prof.previous = *s;
}

/* Caller holds io. Drain only the initial count, even if producers are busy. */
static void fold_drain(int stop) {
    FILE *out = fold_prof.stream;
    if (!out) return;
    pthread_mutex_lock(&fold_prof.queue);
    if (stop) __atomic_store_n(&fold_prof.active, 0, __ATOMIC_RELEASE);
    unsigned pending = fold_prof.size;
    unsigned dropped = fold_prof.dropped;
    int limited = fold_prof.accepted == FOLD_LIMIT;
    while (pending--) {
        fold_sample s = fold_prof.ring[fold_prof.head];
        fold_prof.head = (fold_prof.head + 1) % FOLD_RING;
        --fold_prof.size;
        pthread_mutex_unlock(&fold_prof.queue);
        fold_write(out, &s);
        pthread_mutex_lock(&fold_prof.queue);
    }
    pthread_mutex_unlock(&fold_prof.queue);
    if (stop || limited) fprintf(out, "# dropped=%u\n# limited=%d\n# end=1\n", dropped, limited);
    if (fflush(out) || ferror(out)) {
        __atomic_store_n(&fold_prof.active, 0, __ATOMIC_RELEASE);
        fputs("FoldProfiler: CSV write failed\n", stderr);
        stop = 1;
    }
    if (stop || limited) {
        fclose(out);
        fold_prof.stream = NULL;
    }
}

void gta4_fold_profiler_flush(void) {
    pthread_mutex_lock(&fold_prof.io);
    fold_drain(0);
    pthread_mutex_unlock(&fold_prof.io);
}

void gta4_fold_profiler_stop(void) {
    pthread_mutex_lock(&fold_prof.io);
    fold_drain(1);
    pthread_mutex_unlock(&fold_prof.io);
}

/* Takes ownership even on failure. JNI has already written the session metadata. */
int gta4_fold_profiler_start(int fd) {
    pthread_mutex_lock(&fold_prof.io);
    FILE *out = fold_prof.stream ? NULL : fdopen(fd, "w");
    if (!out) {
        close(fd);
    } else {
        fputs("frame,tid,path,called,hr,start_ns,cpu_ns,backend_ns,backend_cpu_ns,"
              "diag_ns,diag_cpu_ns,pause_before,pause_after,draws,states,hits,constants\n", out);
        if (fflush(out) || ferror(out)) {
            fclose(out);
            out = NULL;
        } else {
            fold_prof.stream = out;
            fold_prof.previous = (fold_sample){0};
            pthread_mutex_lock(&fold_prof.queue);
            fold_prof.head = fold_prof.size = fold_prof.accepted = fold_prof.dropped = 0;
            __atomic_store_n(&fold_prof.epoch, 0, __ATOMIC_RELAXED);
            __atomic_store_n(&fold_prof.active, ++fold_prof.generation, __ATOMIC_RELEASE);
            pthread_mutex_unlock(&fold_prof.queue);
        }
    }
    pthread_mutex_unlock(&fold_prof.io);
    return out != NULL;
}
#endif
