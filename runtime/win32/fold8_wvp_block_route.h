#pragma once
/* One four-byte Lab3 selection, one new report, no file access in the measured call. */
#define FOLD_WVP_BLOCKS 1
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

extern bool gta4_wvp_block_start(unsigned arm);
extern bool gta4_wvp_block_stop(FILE *out);
static FILE *fold_wvp_block_report;

static int fold_wvp_block_edge(int dir, int start, int lab) {
    if (!start) {
        FILE *f = fold_wvp_block_report;
        if (!f) return 0;
        fold_wvp_block_report = NULL;
        int valid = gta4_wvp_block_stop(f);
        return !fclose(f) && valid ? 2 : -1;
    }
    if (!lab || dir < 0 || fold_wvp_block_report) return 0;
    int fd = openat(dir, "fold-wvp", O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    if (fd < 0) return errno == ENOENT ? 0 : -1;
    struct stat s;
    char buf[5];
    int ok = !fstat(fd, &s) && S_ISREG(s.st_mode) && s.st_uid == getuid() &&
             s.st_nlink == 1 && s.st_size == 4 && read(fd, buf, sizeof(buf)) == 4;
    if (close(fd) || !ok) return -1;
    unsigned arm = !memcmp(buf, "same", 4) ? 1 : !memcmp(buf, "pair", 4) ? 2 :
                   !memcmp(buf, "flip", 4) ? 3 : 0;
    if (!arm) return -1;
    if (mkdirat(dir, "fold-traces", 0700) && errno != EEXIST) return -1;
    int traces = openat(dir, "fold-traces", O_CLOEXEC|O_NOFOLLOW|O_DIRECTORY|O_RDONLY);
    if (traces < 0) return -1;
    char name[64];
    int n = snprintf(name, sizeof(name), "blocks-%u.csv", (unsigned)getpid());
    fd = -1;
    if (n > 0 && n < (int)sizeof(name) && !fstat(traces, &s) && s.st_uid == getuid())
        fd = openat(traces, name, O_CREAT|O_EXCL|O_WRONLY|O_NOFOLLOW|O_CLOEXEC, 0600);
    close(traces);
    if (fd < 0) return -1;
    FILE *f = fdopen(fd, "w");
    if (!f) { close(fd); return -1; }
    if (!gta4_wvp_block_start(arm)) { fclose(f); return -1; }
    fold_wvp_block_report = f;
    return 1;
}
