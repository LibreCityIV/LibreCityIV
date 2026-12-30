/* Host simulation of the CE drive marker. The world is synthetic. */
#include <assert.h>
#include <stdio.h>
#include "../../runtime/core/dispatch.h"
#include "../../runtime/core/mem.h"
#include "../../runtime/core/tls_seh.h"
#include "../../runtime/win32/fold8_teleport.h"

enum { INFO=0x401000, POOL=0x402000, PED=0x404000, MATRIX=0x406000,
       TAGS=0x407000, TABLE=0x408000, THREAD=0x409000, HANDLE=0x107, CAR=0x301 };
enum run { GOOD, NO_THREAD, BLOCKED, DRIVER_LOST, MISSING, OCCUPIED, MISSION, TRAFFIC,
           SUSTAINED, EXITED, OVERTURNED, TILTED, CYCLING_LIGHT,
           PARK, RAINY, ROLL, NO_VIEW, BAD_SLOT, NO_TIME, NO_ROT, PARK_GAP };
enum { CAM_POOL=0x40a000, CAM_TAG=0x40b000, CAM_BASE=0x40c000, CAM=0x105,
       VEH_POOL=0x40d000, VEH_TAG=0x40e000 };
static enum run trial;
static uint32_t frames, moves, tasks, hidden, cleared, entered, now_ms, seeds;
static int forced, released;
static float at[3], car[3], velocity;
static CPU cpu, original;
static const float home[] = {892.438f,-499.805f,19.429f};

CPU *gta4_tls_get_current_cpu(void) { return &cpu; }
uint32_t gta4_d3d9_get_frame_count(void) { return frames; }
void gta4_fold_action(const char *op,uint32_t h,uint32_t code) {
    (void)op;(void)h;(void)code;abort();
}
static void unused(CPU *c) { (void)c; abort(); }
gta4_lifted_fn gta4_dispatch_lookup(uint32_t va) {
    if (trial==NO_ROT && va==FD_PARK_GET_CAM_ROT) return NULL;
    return trial==MISSING && va==FD_GET_HASH_KEY ? NULL : unused;
}

#ifdef PROBE_CE_DRIVE
/* Keep the lifted thunks intact, replace only their engine endpoints. */
static uint32_t expected_args, expected_count;
static void check_args(CPU *c, unsigned count, int last_bool) {
    assert(count==expected_count);
    for(unsigned i=0;i<count;i++) {
        uint32_t mask = last_bool && i+1==count ? 255u : UINT32_MAX;
        assert((GTA4_ARG(c,i)&mask)==(rd32(expected_args+i*4)&mask));
    }
    expected_count=0;
    GTA4_RET_CDECL_VOID(c);
}
void L_01559860(CPU *c) { check_args(c,6,1); }
void L_0154CAF0(CPU *c) { check_args(c,11,0); }
void L_0154DFC0(CPU *c) { check_args(c,3,0); }
void L_0155AE70(CPU *c) { check_args(c,2,0); }
void L_0155A9B0(CPU *c) { check_args(c,2,0); }
#include "../../runtime/core/lifted_registers.h"
#include "../../runtime/core/lifted_flags.h"
#include "drive_generated.h"
#endif

void dispatch(CPU *c, uint32_t va) {
    assert(c==&cpu && rd32(0x025454dc)==THREAD);
    assert(c->esp>FS_RD32(c,GTA4_TIB_OFF_STACK_LIMIT));
    fold_teleport_poll(c,now_ms+100); /* reentry */
    FS_WR32(c,GTA4_TIB_OFF_LAST_ERROR,19);
    c->edi=11;
    uint32_t ctx=GTA4_ARG(c,0), ret=rd32(ctx), a=rd32(ctx+8);
#ifdef PROBE_CE_DRIVE
    uint32_t esp=c->esp;
    expected_args=a;
    expected_count=rd32(ctx+4);
    switch(va) {
    case FD_CREATE_CAR: L_01555370(c); break;
    case FD_TASK_CAR_DRIVE_TO_COORD_NOT_AGAINST_TRAFFIC: L_01549100(c); break;
    case FD_TASK_ENTER_CAR_AS_DRIVER: L_015496D0(c); break;
    case FD_GET_DRIVER_OF_CAR: L_01555E50(c); break;
    case FD_GET_CAR_SPEED: L_01555C40(c); break;
    default: goto mock;
    }
    assert(c->esp==esp+4 && !expected_count);
    c->esp=esp;
mock:
#endif
    wr32(ret,0);
    switch(va) {
    case FD_GET_PLAYER_CHAR: wr32(rd32(a+4),HANDLE); break;
    case FD_DOES_CHAR_EXIST: case FD_IS_PLAYER_CONTROL_ON: case FD_IS_CHAR_ON_FOOT:
    case FD_IS_VEHICLE_ON_ALL_WHEELS: case FD_DOES_VEHICLE_EXIST:
    case FD_HAS_MODEL_LOADED: wr32(ret,1); break;
    case FD_GET_HASH_KEY:
        assert(!strcmp(GTA4_PTR(rd32(a)),"SULTAN")); wr32(ret,0x39da2754); break;
    case FD_GET_MISSION_FLAG: wr32(ret,trial==MISSION); break;
    case FD_PARK_GET_ROOT_CAM: assert(trial>=PARK || fd_state.lap.view_due); wr32(rd32(a),CAM); break;
    case FD_PARK_DOES_CAM_EXIST: wr32(ret,rd32(a)==CAM); break;
    case FD_PARK_GET_CAM_POS: case FD_PARK_GET_CAM_ROT:
        assert(rd32(ctx+4)==4 && rd32(a)==CAM);
        for(unsigned i=0;i<3;i++)
            if (trial!=NO_VIEW || va!=FD_PARK_GET_CAM_ROT || i!=1)
                wrf32(rd32(a+4+4*i),(va==FD_PARK_GET_CAM_ROT ? -30.f : 11.f)+i);
        break;
    case FD_PARK_GET_CAM_FOV: assert(rd32(a)==CAM); wrf32(rd32(a+4),62.f);break;
    case FD_PARK_GET_CURRENT_WEATHER: wr32(rd32(a),3);break;
    case FD_PARK_GET_TIME_OF_DAY:
        wr32(rd32(a),18);
        if (trial!=NO_TIME) wr32(rd32(a+4),27);
        break;
    case FD_IS_AREA_OCCUPIED: wr32(ret,trial==OCCUPIED); break;
    case FD_IS_INTERIOR_SCENE: wr32(ret,!moves); break;
    case FD_IS_SCREEN_FADED_IN: wr32(ret,!hidden);break;
    case FD_IS_SCREEN_FADED_OUT: wr32(ret,hidden);break;
    case FD_DO_SCREEN_FADE_IN_UNHACKED: hidden=0;break;
    case FD_DO_SCREEN_FADE_OUT_UNHACKED: hidden=1;break;
    case FD_SET_CHAR_COORDINATES_NO_OFFSET:
        assert(hidden && !moves++);
        memcpy(at,GTA4_PTR(a+4),sizeof(at));break;
    case FD_GET_CHAR_COORDINATES: case FD_GET_CAR_COORDINATES:
        for(int i=0;i<3;i++)
            wr32(rd32(a+4+4*i),fold_drive_float(va==FD_GET_CHAR_COORDINATES?at[i]:car[i]));
        break;
    case FD_CREATE_CAR:
        assert(rd32(ctx+4)==6 && rd32(a)==0x39da2754 && rd32(a+20)==1);
        memcpy(car,GTA4_PTR(a+4),sizeof(car));wr32(rd32(a+16),CAR);break;
    case FD_GET_CAR_SPEED: wr32(rd32(a+4),fold_drive_float(velocity));break;
    case FD_GET_CAR_ROLL:
        wr32(rd32(a+4),fold_drive_float(trial==TILTED && tasks ? -60.f : 0.f));break;
    case FD_IS_CAR_UPSIDEDOWN: wr32(ret,trial==OVERTURNED && tasks);break;
    case FD_GET_CAR_HEADING: case FD_GET_CAR_PITCH:
        wr32(rd32(a+4),0);break;
    case FD_TASK_ENTER_CAR_AS_DRIVER:
        assert(!hidden && !entered++ && rd32(a)==HANDLE && rd32(a+4)==CAR);
        assert(rd32(a+8)==14500);break;
    case FD_IS_CHAR_IN_CAR: case FD_IS_CHAR_SITTING_IN_CAR:
        wr32(ret,entered && !(trial==EXITED && tasks));break;
    case FD_GET_DRIVER_OF_CAR:
        wr32(rd32(a+4),entered && !(trial==DRIVER_LOST && tasks)? HANDLE:0);break;
    case FD_TASK_CAR_DRIVE_TO_COORD_NOT_AGAINST_TRAFFIC:
        assert(entered && rd32(ctx+4)==11 && rd32(a)==HANDLE && rd32(a+4)==CAR);
        assert(!memcmp(GTA4_PTR(a+8),fold_drive_goals[fd_state.goal],12));
        assert(rdf32(a+20)==14 && !rd32(a+24) && rd32(a+28)==0x39da2754);
        assert(rd32(a+32)==1 && rdf32(a+36)==4 && !rd32(a+40));++tasks;break;
    case FD_IS_CAR_STOPPED_AT_TRAFFIC_LIGHTS:
        wr32(ret,(trial==TRAFFIC && now_ms<50000) ||
                 (trial==CYCLING_LIGHT && now_ms%25000<15000));break;
    case FD_CLEAR_CHAR_TASKS: ++cleared;break;
    case FD_MARK_CAR_AS_NO_LONGER_NEEDED: assert(rd32(rd32(a))==CAR);break;
    case FD_FORCE_TIME_OF_DAY:
        assert(rd32(a)==(trial==RAINY ? 22 : 14) && rd32(a+4)==49);
        forced|=1;break;
    case FD_FORCE_WEATHER_NOW: assert(rd32(a)==(trial==RAINY ? 4 : 0));forced|=2;break;
    case FD_RELEASE_TIME_OF_DAY: released|=1;break;
    case FD_RELEASE_WEATHER: released|=2;break;
    case FD_SET_RANDOM_SEED: assert(rd32(a)==128752); ++seeds; break;
    case FD_GET_PLAYER_ID: case FD_GET_CURRENT_EPISODE: case FD_IS_PAUSE_MENU_ACTIVE:
    case FD_IS_CHAR_DEAD: case FD_IS_CHAR_IN_WATER: case FD_IS_WANTED_LEVEL_GREATER:
    case FD_IS_CHAR_WAITING_FOR_WORLD_COLLISION: case FD_REQUEST_MODEL:
    case FD_REQUEST_COLLISION_AT_POSN: case FD_LOAD_SCENE: case FD_SET_CHAR_HEADING:
    case FD_SET_CAM_BEHIND_PED: case FD_SET_CAR_HEADING: case FD_SET_CAR_ON_GROUND_PROPERLY:
    case FD_IS_CAR_DEAD: case FD_IS_CAR_IN_WATER: case FD_IS_CAR_ON_FIRE:
    case FD_IS_CAR_WAITING_FOR_WORLD_COLLISION:
    case FD_MARK_MODEL_AS_NO_LONGER_NEEDED:
        break;
    default: abort();
    }
    GTA4_RET_CDECL_VOID(c);
}

static void exercise(enum run mode,const char *prefix) {
    trial=mode;
    int park=mode>=PARK;
    fold_teleport_reset();
    unlink("fold-drive.csv");unlink("fold-drive.result");
    unlink("fold-park.csv");unlink("fold-park.result");
    wr8(VEH_TAG+3,mode==BAD_SLOT ? 7 : CAR&255);
    frames=moves=tasks=cleared=entered=hidden=0;
    forced=released=0;
    velocity=0;
    memcpy(at,home,sizeof(home));
    wr16(0x024daf08,trial!=NO_THREAD);
    assert(!symlink("missing","fold-drive"));
    fold_teleport_poll(&cpu,5);
    assert(!fold_trip.done && fd_state.dir<0);
    unlink("fold-drive");
    const char *path=park ? "fold-park" : "fold-drive";
    if (mode==SUSTAINED || mode==PARK || mode==GOOD || mode==RAINY) {
        FILE *invalid=fopen(path,"w");
        const char *bad=mode==SUSTAINED ? "21min\n" : mode==PARK ? "21min" :
                        mode==GOOD ? "rainy" : "rainy\n";
        assert(invalid && fputs(bad,invalid)>=0 && !fclose(invalid));
        int dir=open(".", O_RDONLY|O_DIRECTORY);
        assert(dir>=0 && !fold_drive_open(dir,6) && !access(path,F_OK));
        assert(!close(dir) && !unlink(path));
    }
    FILE *f=fopen(path,"w");
    if (mode==SUSTAINED) assert(f && fputs("21min",f)>=0);
    if (mode==RAINY) assert(f && fputs("rainy",f)>=0);
    assert(f && !fclose(f));
    unsigned duration=mode==SUSTAINED ? 1260000 : 190000;
    for(now_ms=300;now_ms<duration+25000 && !fold_trip.done;now_ms+=50) {
        ++frames;
        if (mode==PARK_GAP && fd_state.start && now_ms-fd_state.start<500) continue;
        if (mode==ROLL && fd_state.start) velocity=.4f;
        if(tasks && mode!=BLOCKED && mode!=CYCLING_LIGHT && !(mode==TRAFFIC && now_ms<50000)) {
            const float *pt=fold_drive_goals[fd_state.goal];
            float dist=fold_drive_distance(pt,car);
            velocity=14;
            if (dist>.7f) for(int i=0;i<3;i++) car[i]+=.7f*(pt[i]-car[i])/dist;
        }
        fold_teleport_poll(&cpu,now_ms);
        if (mode==PARK && fd_state.start) {
            unsigned before=fd_state.observations;
            fold_teleport_poll(&cpu,now_ms+1);
            assert(fd_state.observations==before);
        }
        assert(!rd32(0x025454dc) && !memcmp(&cpu,&original,sizeof(cpu)));
        assert(FS_RD32(&cpu,GTA4_TIB_OFF_LAST_ERROR)==88);
    }
    char line[256];
    f=fopen(park ? "fold-park.result" : "fold-drive.result","r");
    assert(f && fgets(line,sizeof(line),f) && !fclose(f));
    if(strncmp(line,prefix,strlen(prefix))) fprintf(stderr,"unexpected %s",line);
    assert(!strncmp(line,prefix,strlen(prefix)) && !hidden);
    assert(forced==released);
    if (park) {
        if (mode==NO_ROT) {assert(!moves && !tasks && !entered);return;}
        assert(!tasks && cleared==1 && moves==1 && access("fold-drive.csv",F_OK));
        if (mode==PARK_GAP) assert(now_ms>=190000);
        if (mode!=PARK && mode!=RAINY) return;
        assert(forced==3);
        assert(!strcmp(line,"OK 769 3800\n"));
        f=fopen("fold-park.csv","r");
        assert(f && fgets(line,sizeof(line),f) && strstr(line,"other_vehicle_slots"));
        unsigned long long last=0;
        unsigned prev=0, count=0;
        while(fgets(line,sizeof(line),f)) {
            unsigned long long stamp,end;
            unsigned frame;
            assert(sscanf(line,"%llu,%llu,%u,",&stamp,&end,&frame)==3 &&
                   stamp>last && stamp<=end && frame>prev);
            assert(strstr(line,",11,12,13,-30,-29,-28,62,3,1107,0,2\n"));
            last=end;prev=frame;++count;
        }
        assert(!fclose(f) && count==3800);
    } else assert(access("fold-park.csv",F_OK));
    if(mode==GOOD || mode==TRAFFIC || mode==SUSTAINED) {
        assert(now_ms>=duration && tasks>=5 && cleared==1 && moves==1);
        if(mode==SUSTAINED) assert(tasks>30);
        f=fopen("fold-drive.csv","r");
        int n=0;
        while(fgets(line,sizeof(line),f)) if(!strncmp(line,"drive,",6)) ++n;
        assert(!fclose(f) && n>=740);
    }
    if(mode==BLOCKED) assert(tasks==3);
    if(mode==CYCLING_LIGHT) assert(tasks==1 && cleared==1 && now_ms>78000 && now_ms<100000);
    if(mode==DRIVER_LOST || mode==EXITED) assert(!cleared);
    if(mode==OVERTURNED || mode==TILTED) assert(cleared==1);
}
static void park_world(void) {
    /* A stale result must never look like a newly accepted request. */
    const char *conflicts[]={"fold-drive","fold-pass953","fold-play","fold-teleport",
                             "fold-park.csv","fold-park.result","fold-park.result.tmp"};
    int dir=open(".",O_RDONLY|O_DIRECTORY);
    FILE *marker=fopen("fold-park","w");
    assert(dir>=0 && marker && !fclose(marker));
    for (size_t i=0;i<sizeof(conflicts)/sizeof(*conflicts);++i) {
        const char *content=strchr(conflicts[i],'.') ? "OK 769 3800\n" : "";
        FILE *old=fopen(conflicts[i],"w");
        assert(old && fputs(content,old)>=0 && !fclose(old));
        assert(!fold_drive_open(dir,100) && fd_state.dir<0 && !access("fold-park",F_OK));
        char line[64]={0};
        old=fopen(conflicts[i],"r");
        assert(old && fread(line,1,sizeof(line),old)==strlen(content) && !strcmp(line,content) && !fclose(old));
        assert(!unlink(conflicts[i]));
    }
    assert(!unlink("fold-park") && !close(dir));
    wr32(0x01C8B1A0,CAM_POOL);wr32(CAM_POOL,CAM_BASE);wr32(CAM_POOL+4,CAM_TAG);
    wr32(CAM_POOL+8,2);wr32(CAM_POOL+12,256);wr8(CAM_TAG+1,CAM&255);
    wr32(0x019CE49C,CAM_BASE+256);
    assert(!fold_park_camera(CAM+1,CAM_BASE+256) && !fold_park_camera(CAM,CAM_BASE));
    wr32(0x01C722A4,VEH_POOL);wr32(VEH_POOL,0x40f000);wr32(VEH_POOL+4,VEH_TAG);
    wr32(VEH_POOL+8,5);wr32(VEH_POOL+12,256);wr8(VEH_TAG,0x80);
    wr8(VEH_TAG+1,3);wr8(VEH_TAG+2,0xff);wr8(VEH_TAG+4,11);
}
int main(void) {
    assert(!gta4_mem_init());
    assert(!gta4_mem_commit(GTA4_TIB_BASE,GTA4_TIB_STRIDE,GTA4_PROT_RW));
    assert(!gta4_mem_commit(0x400000,0x10000,GTA4_PROT_RW));
    assert(!gta4_mem_commit(GTA4_IMAGE_BASE,GTA4_IMAGE_SIZE,GTA4_PROT_RW));
    cpu.fs_base=GTA4_TIB_BASE;
    uint32_t bottom;
    cpu.esp=gta4_stack_alloc(GTA4_MAIN_STACK_SIZE,&bottom)-64;
    FS_WR32(&cpu,GTA4_TIB_OFF_STACK_BASE,cpu.esp+64);
    FS_WR32(&cpu,GTA4_TIB_OFF_STACK_LIMIT,bottom);
    FS_WR32(&cpu,GTA4_TIB_OFF_LAST_ERROR,88);
    FS_WR32(&cpu,GTA4_TIB_OFF_TID,1);
    original=cpu;
    char cwd[4096];
    assert(getcwd(cwd,sizeof(cwd)) && !setenv("GTA4_FOLD_FILES",cwd,1));
    wr32(0x019c6f14,0);wr32(0x01b38808,INFO);wr32(0x02246f1c,POOL);
    wr32(INFO+0x598,PED);wr32(POOL,PED-0x1000);wr32(POOL+4,TAGS);
    wr32(POOL+12,0x1000);wr8(TAGS+1,7);wr32(PED+0x20,MATRIX);
    wr32(0x024daf04,TABLE);wr32(TABLE,THREAD);wr32(THREAD+4,200);
    wr32(THREAD+8,100);wr32(THREAD+12,1);
    exercise(GOOD,"OK ");
    exercise(TRAFFIC,"OK ");
    exercise(SUSTAINED,"OK ");
    exercise(NO_THREAD,"FAIL no-thread");
    exercise(BLOCKED,"FAIL road-blocked");
    exercise(CYCLING_LIGHT,"FAIL road-blocked");
    exercise(DRIVER_LOST,"FAIL driver-changed");
    exercise(EXITED,"FAIL not-in-car");
    exercise(OVERTURNED,"FAIL upside-down");
    exercise(TILTED,"FAIL car-roll");
    exercise(MISSING,"FAIL handler");
    exercise(OCCUPIED,"FAIL phase-timeout");
    exercise(MISSION,"FAIL world-changed");
    park_world();
    exercise(PARK,"OK ");
    exercise(RAINY,"OK ");
    exercise(ROLL,"FAIL park-moved");
    exercise(NO_VIEW,"FAIL park-view");
    exercise(BAD_SLOT,"FAIL park-world");
    exercise(NO_TIME,"FAIL park-world");
    exercise(NO_ROT,"FAIL park-handler");
    exercise(PARK_GAP,"FAIL park-gap");
    puts("PASS 13 drive and 8 parked scenarios, synthetic CE world, CPU/TIB and script restoration");
    return 0;
}
