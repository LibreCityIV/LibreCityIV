#pragma once
/* One empty Lab3 marker, never a guest filename or arbitrary input. Only
 * the route controller opens and closes this file outside the audio path. */
#include <stdbool.h>
#include <stdio.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>

extern bool gta4_wave_lab_begin(uint32_t seed);
extern bool gta4_wave_lab_finish(FILE *stream);
static FILE *fold_wave_report;

static int fold_wave_edge(int dir, int start, int lab) {
    if (!start) {
        if (!fold_wave_report) return 0;
        FILE *f=fold_wave_report;
        fold_wave_report=NULL;
        int valid=gta4_wave_lab_finish(f);
        return !fclose(f) && valid ? 2 : -1;
    }
    if (!lab || dir<0 || fold_wave_report) return 0;
    struct stat s;
    if (fstatat(dir,"fold-wave",&s,AT_SYMLINK_NOFOLLOW)) return errno==ENOENT ? 0 : -1;
    if (!S_ISREG(s.st_mode) || s.st_uid!=getuid() || s.st_nlink!=1 || s.st_size) return -1;
    if (mkdirat(dir,"fold-traces",0700) && errno!=EEXIST) return -1;
    int traces=openat(dir,"fold-traces",O_CLOEXEC|O_NOFOLLOW|O_DIRECTORY|O_RDONLY);
    if (traces<0) return -1;
    char name[64];
    int n=snprintf(name,sizeof(name),"wave-%u.csv",(unsigned)getpid());
    int fd=-1;
    if (n>0 && n<(int)sizeof(name) && !fstat(traces,&s) && s.st_uid==getuid())
        fd=openat(traces,name,O_CREAT|O_EXCL|O_WRONLY|O_NOFOLLOW|O_CLOEXEC,0600);
    close(traces);
    if (fd<0) return -1;
    FILE *f=fdopen(fd,"w");
    if (!f) { close(fd); return -1; }
    if (!gta4_wave_lab_begin(0x71d62a39u)) { fclose(f); return -1; }
    fold_wave_report=f;
    return 1;
}
