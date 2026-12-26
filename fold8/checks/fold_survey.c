/* A synthetic strip of dry ground, one puddle, open water and a plane.
 * Keep the actual CE line packing and the diagnostic scan budget. */
#include <assert.h>
#include <stdio.h>
#include "../../runtime/core/cpu.h"

#define FOLD_SURVEY_TEST 1
#define PASS953_LOG(...) do { printf(__VA_ARGS__); putchar('\n'); } while (0)
uint8_t *g_gta4_mem_base;
uint32_t g_image_delta;
static CPU cpu;
static struct { uint32_t game_ms; } pass953;
struct fold_drive_call { CPU *cpu; uint32_t ctx; int failed; };
static int failure, corrupt, low;
static void fold_drive_fail(const char *error) {
    assert(!strcmp(error,"survey-stack"));
    failure++;
}
void L_00E57C10(CPU *c) {
    assert(c==&cpu && rd32(c->esp)==0x0165DB4D && !(c->ecx&15));
    c->esp+=4;
}
#include "../../runtime/win32/fold8_survey.h"

void L_010C8880(CPU *c) {
    uint32_t sp=c->esp, line=rd32(sp+4), hit=rd32(sp+8);
    assert(rd32(sp)==0x013E458F && c->ecx==1 && line==sp+36 && hit==line+32);
    assert(!rd32(sp+12) && rd32(sp+16)==6 && rd32(sp+20)==UINT32_MAX);
    assert(rd32(sp+24)==7 && rd32(sp+28)==1 && !rd32(sp+32));
    c->esp+=corrupt ? 32 : 36;
    c->eax=0;
    float x=rdf32(line), y=rdf32(line+4), z=rdf32(line+8);
    float ex=rdf32(line+16), ey=rdf32(line+20), ez=rdf32(line+24);
    unsigned mat=5;
    if (x==ex && y==ey && z>=13 && ez<=13) {
        z=13;
        if (x==919 && y==-563) mat=98;
        if (x==920 && y==-562) mat=97;
    } else if (x<925 && ex>=925 && z==ez && (!low || z<=14.5f)) {
        y+=(ey-y)*(925-x)/(ex-x);
        x=925;
    } else return;
    wrf32(hit+16,x); wrf32(hit+20,y); wrf32(hit+24,z);
    wr8(hit+72,mat);
    c->eax=1;
}

int main(void) {
    g_gta4_mem_base=calloc(1,0x2000000);
    assert(g_gta4_mem_base);
    struct fold_drive_call d={&cpu,0x100000,0};
    fold_survey_step(&d);
    assert(!fold_survey.polls);
    wr32(GVA(0x01C49C78u),1);
    for (low=0;low<2;++low) {
        fold_survey_reset();
        for (int i=0;i<130;++i) {
            unsigned before=fold_survey.rays;
            pass953.game_ms+=50;
            fold_survey_step(&d);
            assert(!d.failed && fold_survey.rays-before<=28);
        }
        assert(fold_survey.cells==2401 && fold_survey.hits==2401);
        assert(fold_survey.puddles==1 && fold_survey.wet.material==97);
        assert(fold_survey.wet.x==920 && fold_survey.wet.y==-562);
        if (low) assert(!fold_survey.walls);
        else {
            assert(fold_survey.walls && fabsf(fold_survey.wall.x-924.2f)<.01f);
            assert(fold_survey.wall.nx<-.99f && fabsf(fold_survey.wall.ny)<.01f);
        }
    }
    corrupt=1;
    fold_survey_reset();
    fold_survey_step(&d);
    assert(d.failed && failure==1 && fold_survey.rays==1);
    free(g_gta4_mem_base);
}
