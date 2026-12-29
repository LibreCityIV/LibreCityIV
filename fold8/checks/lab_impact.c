/* Exercise the actual FoldPark marker, contact checks and interruption path
 * in the existing synthetic world. Optional CE query bodies stay local. */
#include <assert.h>
#include <stdio.h>
#include <time.h>
#include "../../runtime/core/dispatch.h"
#include "../../runtime/core/mem.h"
#include "../../runtime/core/tls_seh.h"
static uint64_t fake_ns;
static int test_clock(clockid_t clock, struct timespec *ts) {
    if (!fake_ns) return clock_gettime(clock,ts);
    ++fake_ns;
    *ts=(struct timespec){fake_ns/1000000000,fake_ns%1000000000};
    return 0;
}
#define clock_gettime test_clock
#include "../../runtime/win32/fold8_teleport.h"
#undef clock_gettime
#define main drive_tests
#define dispatch drive_dispatch
#include "fold_drive.c"
#undef dispatch
#undef main

enum episode { STILL, CRASH, NO_MOTION, NO_TOUCH, DAMAGE_ONLY, PRECONTACT, NO_RESPONSE,
               RECONTACT, COAST, OCCUPIED_LANE, BUSY_CUE, NOT_SETTLED, OFF_SCREEN,
               SECOND_FAIL, TAKEN, DELETE_FAIL, RECYCLED, ABORT_PAIR, BRAKE, EARLY_SOURCE,
               DENT, JUMP, WRONG_VIEW, GAP, FROZEN, BACKGROUND };
static enum episode mode;
static unsigned freed, scans;
enum { TIMER=0x01B035B4, SLOTS=0x01C88380 };

#ifdef PROBE_IMPACT
#include "../../runtime/core/lifted_registers.h"
#include "../../runtime/core/lifted_flags.h"
#include "../../runtime/core/lifted_sse.h"
#include "impact_generated.h"
#endif

/* The observer is always CAR. Use the two free slots in fold_drive.c.
 * Motion is a fixture. With --chunks CE traverses the actual synthetic
 * collision lists and checks the damage source via its pool resolver. */
static const uint32_t ids[]={0x05,0x20b};
static unsigned created, pushed, removed, marked, launch;
static void pair_world(void) {
    created=pushed=removed=marked=launch=0;
    wr32(VEH_POOL+12,0x300);
    wr8(VEH_TAG,0x80);
    wr8(VEH_TAG+2,0x80);
}

static int pair_dispatch(CPU *c,uint32_t va,uint32_t ctx,uint32_t a) {
    uint32_t ret=rd32(ctx), handle=rd32(a);
    if (va==FD_CREATE_CAR) {
        assert(created<2 && rd32(ctx+4)==6 && handle==fd_state.model);
        assert(rdf32(a+4)==962 && fabs(rdf32(a+8)-impact_start(created))<.01f);
        if (created==1 && mode==SECOND_FAIL) return 1;
        handle=ids[created++];
        wr8(VEH_TAG+(handle>>8),(uint8_t)handle);
        wr32(rd32(a+16),handle);
        return 1;
    }
    if (va==FD_IS_AREA_OCCUPIED) {
        assert(rd32(ctx+4)==11 && rdf32(a)<962 && rdf32(a+12)>962);
        assert(!rd32(a+24) && rd32(a+28)==1 && rd32(a+32)==1 && !rd32(a+36) && !rd32(a+40));
        if (++scans==1) assert(!created && rdf32(a+4)<-634 && rdf32(a+16)>-621);
        else assert(scans==2 && created==2 && !pushed && rdf32(a+4)==-628.5f && rdf32(a+16)==-626.5f);
        wr32(ret,mode==OCCUPIED_LANE || (mode==BUSY_CUE && scans==2));
        return 1;
    }
    if (va==FD_IMPACT_DELETE || va==FD_MARK_CAR_AS_NO_LONGER_NEEDED) handle=rd32(handle);
    if (handle!=ids[0] && handle!=ids[1]) return 0;
    unsigned i=handle==ids[1], dt=launch ? now_ms-launch : 0;
    int live=rd8(VEH_TAG+(handle>>8))==(uint8_t)handle;
    if (va==FD_DOES_VEHICLE_EXIST) {wr32(ret,live);return 1;}
    assert(live);
    unsigned travel=mode==NO_MOTION ? 0 : dt;
    int arrived=travel>=250;
    uint32_t out=rd32(a+4);
    switch (va) {
    case FD_IMPACT_MODEL: wr32(out,fd_state.model);break;
    case FD_IMPACT_PASSENGERS: wr32(out,i && launch && mode==TAKEN);break;
    case FD_GET_DRIVER_OF_CAR: wr32(out,0);break;
    case FD_SET_CAR_HEADING: assert(rdf32(a+4)==(i?180:0));break;
    case FD_SET_CAR_ON_GROUND_PROPERLY:
    case FD_IS_CAR_ON_FIRE: case FD_IS_CAR_IN_WATER: case FD_IS_CAR_DEAD:
    case FD_IS_CAR_WAITING_FOR_WORLD_COLLISION: break;
    case FD_IS_VEHICLE_ON_ALL_WHEELS: wr32(ret,mode!=NOT_SETTLED);break;
    case FD_IMPACT_VISIBLE: wr32(ret,mode!=OFF_SCREEN);break;
    case FD_GET_CAR_COORDINATES:
        wrf32(out,962);
        wrf32(rd32(a+8),impact_start(i)+(i?-1.f:1.f)*(arrived?2.45f:travel*(mode==JUMP?.003f:.011f)));
        wrf32(rd32(a+12),13.63f);
        break;
    case FD_IMPACT_SPEED:
        assert(i==pushed++ && rdf32(a+4)==11.f && (!i || now_ms==launch));
        launch=now_ms;break;
    case FD_GET_CAR_SPEED:
        wrf32(out,!travel ? 0 : mode==BRAKE && travel==200 ? 2 : !arrived || mode==NO_RESPONSE ? 11 :
                  travel<400 || mode==COAST ? 2 : 0);
        break;
    case FD_IMPACT_HEALTH: wr32(out,((arrived && mode!=NO_TOUCH) || (mode==DENT && travel)) ? 942 : 1000);break;
    case FD_IMPACT_TOUCH: case FD_IMPACT_SOURCE: {
        assert(out==ids[!i]);
        int touch=mode==PRECONTACT || (travel==250 && mode!=DAMAGE_ONLY && mode!=NO_TOUCH) ||
                  (mode==RECONTACT && travel==550);
        int source=(arrived && mode!=NO_TOUCH) || (mode==EARLY_SOURCE && travel);
#ifdef PROBE_IMPACT
        uint32_t obj=rd32(VEH_POOL)+(handle>>8)*0x300, other=rd32(VEH_POOL)+(out>>8)*0x300;
        wr32(obj+0x118,16);wr8(obj+0x150,touch);wr32(obj+0x154,other);
        wr32(obj+0x1e4,source ? other : 0);
        if (va==FD_IMPACT_TOUCH) L_01556B10(c);
        else L_01556540(c);
        assert(rd32(ret)==(va==FD_IMPACT_TOUCH ? touch : source));
        return 2;
#else
        wr32(ret,va==FD_IMPACT_TOUCH ? touch : source);
        break;
#endif
    }
    case FD_IMPACT_DELETE:
        assert(!(i && mode==TAKEN) && rd32(ctx+4)==1);
        if (i && mode==DELETE_FAIL) break;
        ++removed; wr8(VEH_TAG+(handle>>8),0x80);wr32(rd32(a),0);break;
    case FD_MARK_CAR_AS_NO_LONGER_NEEDED:
        assert(i && (mode==TAKEN || mode==DELETE_FAIL));++marked;break;
    default: return 0;
    }
    return 1;
}

void dispatch(CPU *c,uint32_t va) {
    if (!fake_ns) {drive_dispatch(c,va);return;}
    uint32_t ctx=GTA4_ARG(c,0), a=rd32(ctx+8);
    if (entered) {
        int handled=pair_dispatch(c,va,ctx,a);
        if (handled==2) return;
        if (handled) {GTA4_RET_CDECL_VOID(c);return;}
    }
    const float eye[]={952.60f,-637.16f,14.94f,-4.13f,0,-51.5f};
    switch(va) {
    case FD_PARK_GET_CAM_POS: case FD_PARK_GET_CAM_ROT:
        for (int i=0;i<3;++i)
            wrf32(rd32(a+4+4*i),eye[i+(va==FD_PARK_GET_CAM_ROT ? 3 : 0)]);
        break;
    case FD_PARK_GET_CAM_FOV: wrf32(rd32(a+4),mode==WRONG_VIEW?47:45); break;
    case FD_PARK_GET_CURRENT_WEATHER: wr32(rd32(a),0);break;
    case FD_PARK_GET_TIME_OF_DAY: wr32(rd32(a),14);wr32(rd32(a+4),49);break;
    default:
        if (va==FD_MARK_CAR_AS_NO_LONGER_NEEDED) ++freed;
        drive_dispatch(c,va);
        if (va==FD_CREATE_CAR) car[2]=13.63f;
        return;
    }
    GTA4_RET_CDECL_VOID(c);
}

static void run(enum episode scenario, const char *result) {
    mode=scenario;
    trial=PARK;
    fold_teleport_reset();
    wr32(SLOTS,0);
    pair_world();
    frames=moves=tasks=cleared=entered=hidden=freed=scans=0;
    forced=released=0;
    velocity=0;
    memcpy(at,home,sizeof(home));
    unlink("fold-park.csv");unlink("fold-park.result");
    FILE *f=fopen("fold-park","w");
    const char *marker=mode==STILL?"still":"crash";
    assert(f && fputs(marker,f)>=0 && !fclose(f));
    for (now_ms=300;now_ms<40000 && !fold_trip.done;now_ms+=50) {
        ++frames;
        fake_ns=(uint64_t)now_ms*1000000;
        wr32(TIMER,launch && mode==FROZEN && now_ms-launch>=1000 ? launch+1000 : now_ms);
        if (launch && mode==ABORT_PAIR) trial=MISSION;
        if (launch && mode==RECYCLED) wr8(VEH_TAG+2,33);
        if (launch && mode==BACKGROUND) wr32(SLOTS,0x403000);
        if (launch && mode==GAP && now_ms-launch<600) continue;
        fold_teleport_poll(&cpu,now_ms);
        assert(!rd32(0x025454dc) && !memcmp(&cpu,&original,sizeof(cpu)));
        assert(FS_RD32(&cpu,GTA4_TIB_OFF_LAST_ERROR)==88);
    }
    assert(fold_trip.done && access("fold-park",F_OK) && fd_state.dir<0);
    assert(!hidden && forced==3 && released==3 && freed==1 && !tasks);
    assert(cleared==(mode!=ABORT_PAIR));
    assert(created==(mode==OCCUPIED_LANE || mode==WRONG_VIEW ? 0 : mode==SECOND_FAIL ? 1 : 2));
    assert(marked==(mode==TAKEN || mode==DELETE_FAIL));
    assert(removed+marked+(mode==RECYCLED)==created);
    assert(pushed==(mode==STILL || mode==NOT_SETTLED || mode==OFF_SCREEN ||
                    mode==PRECONTACT || mode==BUSY_CUE || created!=2 ? 0 : 2));
    char line[128];
    f=fopen("fold-park.result","r");
    assert(f && fgets(line,sizeof(line),f) && !fclose(f));
    if (strcmp(result,line)) fprintf(stderr,"trial %d expected %s got %s",mode,result,line);
    assert(!strcmp(result,line));
    if (mode==STILL || mode==CRASH || mode==NO_TOUCH) {
        if (mode==NO_TOUCH) marker="no-touch";
        printf("%s %s",marker,line);
        assert(!mkdir(marker,0700));
        for (int i=0;i<2;i++) {
            const char *file=i?"fold-park.result":"fold-park.csv";
            snprintf(line,sizeof(line),"%s/%s",marker,file);
            assert(!rename(file,line));
        }
    }
}

static void reject_marker(const char *marker) {
    unlink("fold-park.csv");unlink("fold-park.result");
    int dir=open(".",O_RDONLY|O_DIRECTORY);
    FILE *f=fopen("fold-park","w");
    assert(dir>=0 && f && fputs(marker,f)>=0 && !fclose(f));
    assert(!fold_drive_open(dir,100) && fd_state.dir<0 && !access("fold-park",F_OK));
    assert(!unlink("fold-park") && !close(dir));
}

int main(void) {
    drive_tests();
    reject_marker("crash");
    assert(!mkdir("com.gta4recomp.fold8.lab3",0700) && !chdir("com.gta4recomp.fold8.lab3"));
    assert(!mkdir("files",0700) && !chdir("files"));
    char cwd[4096];
    assert(getcwd(cwd,sizeof(cwd)) && !setenv("GTA4_FOLD_FILES",cwd,1));
    reject_marker("mixed");
    reject_marker("crash\n");
    run(STILL,"OK 769 300\n");
    run(CRASH,"OK 769 300\n");
    run(NO_TOUCH,"FAIL impact-missing\n");
    run(JUMP,"FAIL impact-unmatched\n");
    run(WRONG_VIEW,"FAIL impact-view\n");
    run(GAP,"FAIL impact-gap\n");
    run(FROZEN,"FAIL impact-stalled\n");
    run(BACKGROUND,"FAIL impact-background\n");
    run(BUSY_CUE,"FAIL impact-occupied\n");
    run(NO_MOTION,"FAIL impact-missing\n");
    run(DAMAGE_ONLY,"FAIL impact-early\n");
    run(PRECONTACT,"FAIL impact-early\n");
    run(NO_RESPONSE,"FAIL impact-no-response\n");
    run(RECONTACT,"FAIL impact-repeat\n");
    run(BRAKE,"FAIL impact-unmatched\n");
    run(EARLY_SOURCE,"FAIL impact-early\n");
    run(DENT,"FAIL impact-early\n");
    run(COAST,"FAIL impact-incomplete\n");
    run(OCCUPIED_LANE,"FAIL impact-occupied\n");
    run(NOT_SETTLED,"FAIL impact-unready grounded=0 A=962.00,-632.30,13.63 B=962.00,-622.70,13.63\n");
    run(OFF_SCREEN,"FAIL impact-view\n");
    run(SECOND_FAIL,"FAIL impact-spawn\n");
    run(TAKEN,"FAIL impact-lost\n");
    run(DELETE_FAIL,"FAIL impact-release\n");
    run(RECYCLED,"FAIL impact-lost\n");
    run(ABORT_PAIR,"FAIL world-changed\n");
    return 0;
}
