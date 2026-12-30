/* CE synthetic world. Exercise the normal marker, XInput and exit paths.
 * With --chunks only walking, camera, script scheduling and the player are simulated. */
#define GTA4_TEST_STORY
#include <stdio.h>
#include "../../runtime/core/dispatch.h"
#include "../../runtime/core/mem.h"
#include "../../runtime/core/tls_seh.h"
#include "../../runtime/win32/fold8_teleport.h"
#define main drive_tests
#define dispatch drive_dispatch
#include "fold_drive.c"
#undef dispatch
#undef main
#include "../../runtime/native_overrides/native_overrides.h"

enum { SCRIPT_POOL=0x40f000, SCRIPT=0x40f100, SLOT=0x40f200, MISSION_THREAD=0x40f300,
       PROGRAM=0x40f400, BRAIN=0x40f500 };
enum trial_story { APPROACH, START, NO_FLAG, WRONG_SCRIPT, FROZEN_CUT, NO_START,
                   STUCK, GAP, LOST_PAD, INTERRUPT, PREEXISTING, JUMP, NO_PROGRAM,
                   LOST_PROGRAM, LOST_THREAD };
static enum trial_story scenario;
static uint32_t walk, cut_start, nav_done;
static int motion, nav, flag, instances, playing;
static float cut, yaw;
enum walk_path { FULL, PARTIAL, NO_MORE, TAKEN, LIMITED };
static enum walk_path path;
static uint32_t assigned, first;

#ifdef PROBE_STORY
#include "../../runtime/core/lifted_registers.h"
#include "../../runtime/core/lifted_flags.h"
#include "../../runtime/core/lifted_sse.h"
/* Real TASK_FOLLOW_NAV_MESH_TO_COORD and its expansion to 11 arguments. */
void L_0154E480(CPU *c) {
    assert(GTA4_ARG(c,0)==HANDLE && GTA4_ARG(c,1)==fold_drive_float(825.6f));
    assert(GTA4_ARG(c,2)==fold_drive_float(-255.2f) && GTA4_ARG(c,3)==fold_drive_float(15.4f));
    assert(GTA4_ARG(c,4)==3 && GTA4_ARG(c,5)==140000-(now_ms-first));
    assert(GTA4_ARG(c,6)==fold_drive_float(.8f));
    for (unsigned i=7;i<11;i++) assert(!GTA4_ARG(c,i));
    GTA4_RET_CDECL_VOID(c);
}
#include "story_generated.h"
#endif

void dispatch(CPU *c,uint32_t va) {
    if (!walk) {drive_dispatch(c,va);return;}
    uint32_t ctx=GTA4_ARG(c,0), a=rd32(ctx+8), ret=rd32(ctx);
    assert(rd32(0x025454dc)==THREAD);
    switch (va) {
    case FD_STORY_NAV:
        assert(!flag && !instances && !playing && rd32(ctx+4)==7);
        if (!nav++) first=now_ms;
        else assert(path && now_ms-assigned>=10000);
        assigned=now_ms;
        wr16(BRAIN+0x2ec,0x1b);wr8(BRAIN+0x2ee,1);
        assert(rd32(a)==HANDLE && rdf32(a+4)==825.6f && rdf32(a+8)==-255.2f);
#ifdef PROBE_STORY
        L_015498C0(c);return;
#else
        break;
#endif
    case FD_STORY_TASK:
        assert(path || scenario==STUCK || scenario==JUMP);
#ifdef PROBE_STORY
        L_01548C60(c);return;
#else
        wr32(rd32(a+8),rd32(a+4)==UINT32_MAX || rd32(a+4)==rd16(BRAIN+0x2ec) ?
             rd8(BRAIN+0x2ee) : 7);break;
#endif
    case FD_STORY_INSTANCES:
        assert(!strcmp(GTA4_PTR(rd32(a)),"Roman2"));
#ifdef PROBE_STORY
        L_01545FD0(c);assert(rd32(ret)==instances);return;
#else
        wr32(ret,instances);break;
#endif
    case FD_GET_HASH_KEY:
        assert(!strcmp(GTA4_PTR(rd32(a)),"Roman2"));
#ifdef PROBE_STORY
        L_01524520(c);assert(rd32(ret)==rd32(SCRIPT+8));return;
#else
        wr32(ret,gta4_at_string_hash("Roman2",0));break;
#endif
    case FD_GET_MISSION_FLAG:
#ifdef PROBE_STORY
        L_015245F0(c);assert(rd32(ret)==flag);return;
#else
        wr32(ret,flag);break;
#endif
    case FD_STORY_CUT_DONE:
#ifdef PROBE_STORY
        L_0151AB30(c);assert(rd32(ret)==!playing);return;
#else
        wr32(ret,!playing);break;
#endif
    case FD_STORY_CUT_MS:
#ifdef PROBE_STORY
        L_0151AB20(c);assert(rd32(ret)==(uint32_t)cut);return;
#else
        wr32(ret,cut);break;
#endif
    case FD_IS_INTERIOR_SCENE: wr32(ret,!nav);break;
    case FD_PARK_GET_CAM_ROT:
        wrf32(rd32(a+4),0);wrf32(rd32(a+8),0);wrf32(rd32(a+12),yaw);break;
    case FD_CLEAR_CHAR_TASKS: assert(!flag && !instances && !playing);++cleared;break;
    case FD_SET_CHAR_COORDINATES_NO_OFFSET: case FD_CREATE_CAR: case FD_SET_RANDOM_SEED:
    case FD_FORCE_WEATHER_NOW: case FD_FORCE_TIME_OF_DAY: case FD_TASK_ENTER_CAR_AS_DRIVER:
    case FD_TASK_CAR_DRIVE_TO_COORD_NOT_AGAINST_TRAFFIC: abort();
    default: drive_dispatch(c,va);return;
    }
    GTA4_RET_CDECL_VOID(c);
}

static void world(void) {
    /* The navigation endpoint and the ordinary simulation own movement.
     * Decode the final approach only from real Android XInput samples. */
    if (nav && !nav_done && scenario!=STUCK) {
        if (scenario==LOST_PROGRAM) wr32(SCRIPT,0);
        if (scenario==LOST_THREAD) wr32(TABLE+4,0);
        float goal[]={825.6f,-255.2f,15.4f};
        float k=fminf(1,.4f/fold_drive_distance(at,goal));
        if (path && (now_ms-assigned>(path==LIMITED ? 5000 : 20000) ||
                     (path==NO_MORE && nav>1))) {
            if (path==TAKEN) wr16(BRAIN+0x2ec,0xc);
            if (path==PARTIAL && nav==2) wr8(BRAIN+0x2ee,7);
        } else for (int i=0;i<3;i++) at[i]+=k*(goal[i]-at[i]);
        if (scenario==JUMP) memcpy(at,goal,sizeof(at));
        if (fold_drive_distance(at,goal)<.01f) nav_done=now_ms;
    }
    gta4_xinput_state_t p={0};
    if (gta4_sdl_get_xinput_state(0,&p) && (p.thumb_lx || p.thumb_ly)) {
        assert(nav_done && scenario!=APPROACH && !cut_start);
        assert(!p.buttons && !p.thumb_rx && !p.thumb_ry && !p.left_trigger && !p.right_trigger);
        ++motion;
        float a=yaw*.01745329252f, x=p.thumb_lx/32767.f, y=p.thumb_ly/32767.f;
        float dx=(x*cosf(a)-y*sinf(a))*.3f, dy=(x*sinf(a)+y*cosf(a))*.3f;
        assert(dx<0 && dy>0);
        at[0]+=dx;at[1]+=dy;
        if (scenario!=GAP) yaw=remainderf(yaw+22.f,360);
        if (scenario==LOST_PAD) gta4_input_set_pad_connected(0,0);
        if (scenario==GAP) wr32(0x025454dc,THREAD);
        if (scenario==INTERRUPT) gta4_input_clear_injected();
        if (hypotf(at[0]-816.2f,at[1]+253.3f)<1.9f && scenario!=NO_START) cut_start=now_ms;
    }
    flag=(cut_start && scenario!=NO_FLAG);
    instances=(cut_start && scenario!=WRONG_SCRIPT) || scenario==PREEXISTING;
    playing=!!cut_start;
    cut=playing ? (scenario==FROZEN_CUT ? 100 : now_ms-cut_start+30) : 0;
    wr8(0x01b6923c,flag);wr32(0x01c2475c,playing);wrf32(0x01c25740,cut);
    wr32(MISSION_THREAD+12,instances ? 1 : 2);
}

static void attempt(enum trial_story mode, const char *result) {
    scenario=mode;
    trial=PARK;
    fold_teleport_reset();
    wr32(0x025454dc,0);
    gta4_input_set_pad_connected(0,0);
    if (mode!=START) gta4_input_set_pad_connected(0,1);
    nav=cleared=frames=hidden=motion=cut_start=nav_done=0;
    yaw=90;
    walk=1;
    memcpy(at,home,sizeof(home));
    unlink("fold-drive.csv");unlink("fold-drive.result");
    FILE *f=fopen("fold-drive","w");
    assert(f && fputs(mode==APPROACH ? "near2" : "call2",f)>=0 && !fclose(f));
    for (now_ms=300;now_ms<200000 && !fold_trip.done;now_ms+=100) {
        ++frames;
        world();
        fold_teleport_poll(&cpu,now_ms);
        assert(!memcmp(&cpu,&original,sizeof(cpu)) && FS_RD32(&cpu,GTA4_TIB_OFF_LAST_ERROR)==88);
        if (mode!=GAP) assert(!rd32(0x025454dc));
    }
    assert(fold_trip.done && fd_state.dir<0 && access("fold-drive",F_OK));
    if (path) {
        assert(nav==(path==PARTIAL ? 4 : path==NO_MORE ? 2 : path==LIMITED ? 5 : 1));
        assert(cleared==(path==NO_MORE || path==LIMITED));
        if (path==NO_MORE || path==TAKEN) assert(now_ms-first<=32100);
    } else {
        assert(nav==(mode!=PREEXISTING && mode!=NO_PROGRAM));
        assert(cleared==(mode==STUCK || mode==JUMP));
    }
    gta4_xinput_state_t p={0};
    assert(gta4_sdl_get_xinput_state(0,&p)==(mode!=LOST_PAD && mode!=START));
    assert(!p.thumb_lx && !p.thumb_ly && !p.buttons);
    char line[256];
    f=fopen("fold-drive.result","r");
    assert(f && fgets(line,sizeof(line),f) && !fclose(f));
    if (strncmp(result,line,strlen(result))) fprintf(stderr,"trial %d expected %s got %s",mode,result,line);
    assert(!strncmp(result,line,strlen(result)));
    if ((mode==APPROACH || mode==START) && (path==FULL || path==PARTIAL)) {
        assert((mode==APPROACH && !motion) || (motion>=20 && cut>=1000));
        printf("%s %s",mode==APPROACH ? "near2" : "call2",line);
        f=fopen("fold-drive.csv","r");
        int rows=0, intro=0, renew=0;
        assert(f && fgets(line,sizeof(line),f));
        while(fgets(line,sizeof(line),f)) {
            ++rows;intro+=!strncmp(line,"intro,",6);renew+=!strncmp(line,"renew,",6);
        }
        assert(renew==nav-1);
        assert(!fclose(f) && rows>600 && (mode==APPROACH ? !intro : intro>=11));
    }
}

static void reject(void) {
    FILE *f=fopen("fold-drive","w");
    assert(f && fputs("call2",f)>=0 && !fclose(f));
    int dir=open(".",O_RDONLY|O_DIRECTORY);
    assert(dir>=0 && !fold_drive_open(dir,0) && !access("fold-drive",F_OK) && !close(dir));
    assert(!unlink("fold-drive"));
}

int main(void) {
    drive_tests();
    unlink("fold-drive.csv");unlink("fold-drive.result");
    reject();
    assert(!mkdir("com.gta4recomp.fold8.lab3",0700) && !chdir("com.gta4recomp.fold8.lab3"));
    assert(!mkdir("files",0700) && !chdir("files"));
    char cwd[4096];
    assert(getcwd(cwd,sizeof(cwd)) && !setenv("GTA4_FOLD_FILES",cwd,1));
    FILE *f=fopen("fold-drive.result","w");assert(f && !fclose(f));
    reject();
    wr32(0x0200f594,SCRIPT_POOL);wr32(SCRIPT_POOL,SCRIPT);wr32(SCRIPT_POOL+4,SLOT);
    wr32(SCRIPT_POOL+8,1);wr32(SCRIPT_POOL+12,16);wr32(SCRIPT,PROGRAM);wr32(SCRIPT+4,1);
    wr32(PROGRAM+4,44);wr16(PROGRAM+0x18,1);
    wr32(PED+0x224,BRAIN);wr16(BRAIN+0x2ec,0x1b);wr8(BRAIN+0x2ee,1);
    wr32(SCRIPT+8,gta4_at_string_hash("roman2",0));
    wr16(0x024daf08,2);wr32(TABLE+4,MISSION_THREAD);
    wr32(MISSION_THREAD+4,333);wr32(MISSION_THREAD+8,44);
    attempt(APPROACH,"FAIL story-withheld\n");
    attempt(START,"OK Roman2 intro ");
    path=PARTIAL;
    attempt(APPROACH,"FAIL story-withheld\n");
    attempt(START,"OK Roman2 intro ");
    path=NO_MORE;
    attempt(APPROACH,"FAIL story-stuck\n");
    path=TAKEN;
    attempt(APPROACH,"FAIL story-stuck\n");
    path=LIMITED;
    attempt(APPROACH,"FAIL story-stuck\n");
    path=FULL;
    attempt(WRONG_SCRIPT,"FAIL story-timeout\n");
    attempt(NO_FLAG,"FAIL story-timeout\n");
    attempt(FROZEN_CUT,"FAIL story-timeout\n");
    attempt(NO_START,"FAIL story-timeout\n");
    attempt(STUCK,"FAIL story-stuck\n");
    attempt(JUMP,"FAIL story-jump\n");
    attempt(GAP,"FAIL story-gap\n");
    attempt(LOST_PAD,"FAIL story-pad-change\n");
    attempt(INTERRUPT,"FAIL story-pad-change\n");
    attempt(PREEXISTING,"FAIL story-unexpected\n");
    attempt(LOST_THREAD,"FAIL story-thread\n");
    wr32(TABLE+4,MISSION_THREAD);
    attempt(LOST_PROGRAM,"FAIL story-program\n");
    attempt(NO_PROGRAM,"FAIL story-program\n");
}
