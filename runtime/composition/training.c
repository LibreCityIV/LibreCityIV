#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif
#include "training.h"

#if defined(GTA4_FOLD8_PGO_ID)
#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

/* Only the lifted archive is instrumented. Suppress compiler-rt's startup
 * and atexit writer: only a successful, drained session may publish a file. */
int __llvm_profile_runtime;
extern void __llvm_profile_set_filename(const char *);
extern int  __llvm_profile_write_file(void);
extern void __llvm_profile_reset_counters(void);
extern void __llvm_profile_set_dumped(void);
extern char *__llvm_profile_begin_counters(void);
extern char *__llvm_profile_end_counters(void);

static char g_profile[PATH_MAX], g_pending[PATH_MAX];
static int g_collecting;

static int unused_path(const char *path) {
    struct stat st;
    return lstat(path, &st) != 0 && errno == ENOENT;
}

int gta4_pgo_begin(const char *files) {
    struct timespec ts;
    struct stat dir;
    if (g_collecting || !files || files[0] != '/' || strchr(files, '%') ||
        stat(files, &dir) || !S_ISDIR(dir.st_mode) || clock_gettime(CLOCK_REALTIME, &ts)) {
        fprintf(stderr, "[pgo] training already active or invalid directory/clock\n");
        return -1;
    }
    int n = snprintf(g_profile, sizeof(g_profile), "%s/ce-%s-%d-%lld%09ld.profraw",
                     files, GTA4_FOLD8_PGO_ID, (int)getpid(), (long long)ts.tv_sec, ts.tv_nsec);
    if (n < 0 || (size_t)n + sizeof(".part") > sizeof(g_pending)) {
        fprintf(stderr, "[pgo] invalid training path\n");
        return -1;
    }
    snprintf(g_pending, sizeof(g_pending), "%s.part", g_profile);
    if (!unused_path(g_profile) || !unused_path(g_pending)) {
        fprintf(stderr, "[pgo] training path unavailable\n");
        return -1;
    }
    __llvm_profile_reset_counters();
    g_collecting = 1;
    return 0;
}

void gta4_pgo_cancel(void) {
    if (g_collecting) {
        g_collecting = 0;
        __llvm_profile_set_dumped();
    }
}

int gta4_pgo_finish(void) {
    if (!g_collecting) return -1;
    const char *counter = __llvm_profile_begin_counters();
    const char *end = __llvm_profile_end_counters();
    while (counter != end && !*counter) ++counter;
    if (counter == end) {
        gta4_pgo_cancel();
        fprintf(stderr, "[pgo] skipped session with no game counters\n");
        return -1;
    }
    /* Setting the filename can create the file immediately. Defer it until
     * publication, and keep incomplete writes out of the *.profraw set. */
    if (!unused_path(g_profile) || !unused_path(g_pending)) {
        gta4_pgo_cancel();
        fprintf(stderr, "[pgo] training path unavailable\n");
        return -1;
    }
    __llvm_profile_set_filename(g_pending);
    int rc = __llvm_profile_write_file();
    gta4_pgo_cancel();
    struct stat status;
    if (rc || stat(g_pending, &status) || !status.st_size || rename(g_pending, g_profile)) {
        fprintf(stderr, "[pgo] failed to write %s\n", g_pending);
        unlink(g_pending);
        return -1;
    }
    fprintf(stderr, "[pgo] wrote %lld bytes to %s\n", (long long)status.st_size, g_profile);
    return 0;
}

#else
int gta4_pgo_begin(const char *files) { (void)files; return 0; }
int gta4_pgo_finish(void) { return 0; }
void gta4_pgo_cancel(void) {}
#endif

#if defined(GTA4_PGO_INSTRUMENT) && !defined(GTA4_FOLD8_PGO_ID)
extern int  __llvm_profile_write_file(void);
extern void __llvm_profile_reset_counters(void);

void gta4_pgo_flush_profile(void) {
    static int flushed;
    if (!__atomic_exchange_n(&flushed, 1, __ATOMIC_ACQ_REL)) {
        (void)__llvm_profile_write_file();
        __llvm_profile_reset_counters();
    }
}
#else
void gta4_pgo_flush_profile(void) {}
#endif
