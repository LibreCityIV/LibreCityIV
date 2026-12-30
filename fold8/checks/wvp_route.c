/* Compile as C11 and run inside a fresh, private temporary directory. */
#include <assert.h>
#define GTA4_FOLD8_CE 1
#define FOLD_WVP_TEST 1
#include <errno.h>
#include <stdint.h>
#include <string.h>
#include "../../runtime/win32/fold8_wvp_route.h"

static unsigned starts,ends;
bool gta4_wvp_lab_begin(uint32_t seed) {
    assert(seed==0x71d62a39);
    ++starts;
    return true;
}
bool gta4_wvp_lab_finish(FILE *f) {
    ++ends;
    return fprintf(f,"trial\n")==6;
}
int main(void) {
    int p=open(".",O_RDONLY|O_DIRECTORY);
    assert(p>=0 && !fold_wvp_edge(p,1,1));
    int f=open("fold-wvp",O_CREAT|O_EXCL|O_WRONLY,0600);
    assert(f>=0 && !fold_wvp_edge(p,1,0) && !fold_wvp_edge(p,0,1));
    assert(write(f,"x",1)==1 && fold_wvp_edge(p,1,1)==-1 && !ftruncate(f,0) && !close(f));
    assert(!link("fold-wvp","alias") && fold_wvp_edge(p,1,1)==-1 && !unlink("alias"));
    assert(!symlink(".","fold-traces") && fold_wvp_edge(p,1,1)==-1 && !unlink("fold-traces"));
    assert(!rename("fold-wvp","marker") && !symlink("marker","fold-wvp"));
    assert(fold_wvp_edge(p,1,1)==-1 && !unlink("fold-wvp") && !rename("marker","fold-wvp"));
    assert(!starts && !ends);
    assert(fold_wvp_edge(p,1,1)==1 && !fold_wvp_edge(p,1,1));
    assert(fold_wvp_edge(p,0,1)==2 && !fold_wvp_edge(p,0,1));
    assert(fold_wvp_edge(p,1,1)==-1 && starts==1 && ends==1);
    char path[80],line[16];
    snprintf(path,sizeof(path),"fold-traces/wvp-%u.csv",(unsigned)getpid());
    FILE *report=fopen(path,"r");
    assert(report && fgets(line,sizeof(line),report) && !strcmp(line,"trial\n"));
    assert(fgetc(report)==EOF && !fclose(report) && !close(p));
    puts("PASS Lab route marker, report closure and collision rejection");
}
