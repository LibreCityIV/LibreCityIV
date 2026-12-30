/* Compile as C11 and run inside a fresh, private temporary directory. */
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <string.h>
#include "../../runtime/win32/fold8_wave_route.h"

static unsigned starts,ends;
bool gta4_wave_lab_begin(uint32_t seed) {
    assert(seed==0x71d62a39);
    ++starts;
    return true;
}
bool gta4_wave_lab_finish(FILE *f) {
    ++ends;
    return fprintf(f,"trial\n")==6;
}
int main(void) {
    int p=open(".",O_RDONLY|O_DIRECTORY);
    assert(p>=0 && !fold_wave_edge(p,1,1));
    int f=open("fold-wave",O_CREAT|O_EXCL|O_WRONLY,0600);
    assert(f>=0 && !fold_wave_edge(p,1,0) && !fold_wave_edge(p,0,1));
    assert(write(f,"x",1)==1 && fold_wave_edge(p,1,1)==-1 && !ftruncate(f,0) && !close(f));
    assert(!link("fold-wave","alias") && fold_wave_edge(p,1,1)==-1 && !unlink("alias"));
    assert(!symlink(".","fold-traces") && fold_wave_edge(p,1,1)==-1 && !unlink("fold-traces"));
    assert(!rename("fold-wave","marker") && !symlink("marker","fold-wave"));
    assert(fold_wave_edge(p,1,1)==-1 && !unlink("fold-wave") && !rename("marker","fold-wave"));
    assert(!starts && !ends);
    assert(fold_wave_edge(p,1,1)==1 && !fold_wave_edge(p,1,1));
    assert(fold_wave_edge(p,0,1)==2 && !fold_wave_edge(p,0,1));
    assert(fold_wave_edge(p,1,1)==-1 && starts==1 && ends==1);
    char path[80],line[16];
    snprintf(path,sizeof(path),"fold-traces/wave-%u.csv",(unsigned)getpid());
    FILE *report=fopen(path,"r");
    assert(report && fgets(line,sizeof(line),report) && !strcmp(line,"trial\n"));
    assert(fgetc(report)==EOF && !fclose(report) && !close(p));
    puts("PASS Lab route marker, report closure and collision rejection");
}
