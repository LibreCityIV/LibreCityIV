/* CE synthetic world. Exercise the normal marker, XInput and exit paths.
 * With --chunks simulate the world and tasks, run real script, blip and seat queries. */
#define GTA4_TEST_STORY
#include <stdio.h>
static void observe(const char *line);
#define FOLD_CHASE_TEST observe
#include "../../runtime/core/dispatch.h"
#include "../../runtime/core/mem.h"
#include "../../runtime/core/tls_seh.h"
uint64_t gta4_monotonic_ms(void);
static int shutdown_started;
int gta4_win32_is_shutting_down(void) {return shutdown_started;}
#include "../../runtime/win32/fold8_teleport.h"
#define main drive_tests
#define dispatch drive_dispatch
#define gta4_dispatch_lookup drive_lookup
#include "fold_drive.c"
#undef gta4_dispatch_lookup
#undef dispatch
#undef main
#include "../../runtime/native_overrides/native_overrides.h"

enum { SCRIPT_POOL=0x40f000, SCRIPT=0x40f100, SLOT=0x40f200, MISSION_THREAD=0x40f300,
       PROGRAM=0x40f400, BRAIN=0x40f500 };
enum trial_story { APPROACH, START, NO_FLAG, WRONG_SCRIPT, FROZEN_CUT, NO_START,
                   STUCK, GAP, LOST_PAD, INTERRUPT, PREEXISTING, JUMP, NO_PROGRAM,
                   LOST_PROGRAM, LOST_THREAD, RIDE, FOREIGN, OTHER_CAR, ALIEN_CAR, EMPTY,
                   OTHER_PED, ALIEN_PED, STOPPED, LOST_GOAL, LOST_RIDER, PAD_DRIVE, REPLACED,
                   DROP, NO_EXIT, SEAT_ONLY, WRONG_EXIT, KEEP_MARK, MOVED_MARK, STUCK_LATE, BAD_MARK };
enum { OTHER=0x405000, ROMAN=0x208, CAB=0x401, BLIP=0x411000, CAR_MODEL=0x412000,
       PED_MODEL=0x413000, LIST=0x414000, VEHICLE=0x418000, OTHER_BRAIN=0x41b000,
       RIDER_MATRIX=0x41e000, TAXI_ICON=0x10003, DEST_ICON=0x20003 };
static enum trial_story scenario;
static uint32_t walk, cut_start, nav_done, arrived;
static int motion, nav, flag, instances, playing;
static float cut, yaw;
enum walk_path { FULL, PARTIAL, NO_MORE, TAKEN, LIMITED, UNSAFE, PREVIOUS };
static enum walk_path path;
static uint32_t assigned, first;
static float nav_point[3];
static unsigned bypasses;
enum cut_trial { NORMAL, LOAD, ACTIVE, NO_FRAMES, OVERLONG, RESUMED, NEW_OWNER, INPUT, FROZEN };
static enum cut_trial transition;
enum phone_trial { NONE, PICK, SWAPPED, NO_RING, PRECALL, IGNORED, OTHER_CALLER,
                   CUT_SHORT, LOST_LINE, FOCUS, BUTTON_GAP };
static enum phone_trial phone;
enum { AUDIO=0x01c14a60 };
static uint32_t answered;
enum skip_trial { WATCH, ACKNOWLEDGE, IGNORED_SKIP, STALE_SKIP, SKIP_GAP, SKIP_FOCUS };
static enum skip_trial fast;
static unsigned tap;
enum { ORDINARY, WARN, TRAFFIC_ONLY, EMPTY_SEATS, OTHER_UI, HUD_ONLY, NO_TONE, RING_AGAIN,
       OTHER_VOICE, NO_RETURN, UP_GAP, TWO_ROWS, STALE_MENU, CAR_JUMP, PHONE_BANK,
       OTHER_TARGET, SHADOWED, SLOT_OVERFLOW, FOREIGN_NAME, COMPOSITE,
       SHORT_GLOBALS, WRONG_PAGE, WRONG_LOCALE };
static unsigned warning, presses, selected;
enum { ORIGINAL, BACK_OK, HIDDEN, WRONG_OWNER, FAR_AWAY, EARLY_WIN, LOST_CONTROL,
       RIDER_GONE, NEW_TASK, WENT_DARK, MID_WIN, NO_WIN, FAILED, STILL_MARKED,
       FLAG_ONLY, COUNT_ONLY, BOTH_DROP, FAIL_STAT, REUSED_CAR, FOREIGN_CREW, BAD_STATS,
       EMPTY_DRIVER, OWNER_CHANGE, MULTIPLE };
static unsigned back, departure, reached;
static unsigned dash, accepted, limited, missed;
enum { STRAIGHT, ARC, WIDE_ARC, WRONG_WAY, NO_AXIS, OBSTACLE, FORWARD, NO_TURN,
       JAM, DRIFT, TURN_FOCUS, TURN_GAP, TURN_TASK, TURN_RIDER, TURN_GOAL, TURN_EARLY,
       BRAKE_GAP, BRAKE_CONTROL, TURN_F10, TURN_REPLACE, TURN_SHUTDOWN, BRAKE_F10,
       OLD_ARC_BLOCKED, NEW_ARC_BLOCKED, LINE_DRIFT, LONG_ARC,
       AREA_OTHER, AREA_TWO, AREA_MISS, AREA_OWNER, AREA_TAG, AREA_DRIVER, AREA_SKIP_SECOND,
       AREA_STALE_THREAD, AREA_SECOND_THREAD, AREA_RIDER, AREA_FOREIGN, AREA_MATRIX,
       AREA_BAD_RESULT, AREA_INCONSISTENT,
       BRAKE_REPEAT, BRAKE_FORWARD, BRAKE_HEIGHT, BRAKE_SPEED, BRAKE_AXIS,
       WAIT_NOISE, WAIT_FORWARD, WAIT_F10, WAIT_CONTROL, WAIT_FRAME, WAIT_BUSY,
       WEST_OTHER, WEST_TWO, WEST_DRIFT };
static unsigned self_test, self_hits, denied;
static unsigned turn, reverse_polls, brake_polls, neutral_polls;
static unsigned line_drive, straight_polls, probes;
static const char *turn_marker(void) {
    return self_test==STORY_WEST ? "west2" : self_test==STORY_STOP ? "stop2" :
           self_test ? "self2" : line_drive ? "line2" : "turn2";
}
static float start_x, start_y;
static float bearing;
enum { SAME, RECYCLED, RECREATED, ENTERING, ENTER_LINKED, OLD_LIVE, TWO_ROMANS, NO_WALK,
       NO_HANDOFF, FOREIGN_RETURN, STAYS_LOCKED, SECOND_SWAP, OFFSITE, IN_VEHICLE,
       FOREIGN_LINK, ALREADY_SEATED, NEW_AT_SEAT, CHANGED_CAB };
static unsigned change, rider;
static uint32_t actor(void) {return rd32(POOL)+(rider>>8)*rd32(POOL+12);}
enum { PASSED_STAT=0x1c479c8, FAILED_STAT=0x1c479cc, BACK_ICON=0x30003 };
static const float destination[]={824,-249,15};
enum { NOT_COLD, COLD, FIRST_SLOT, STAT_CHANGE, ACTIVE_ROMAN, NO_CONTROL, DEAD };
static unsigned cold;
enum { FOOT_OK=1, FOOT_WAIT, FOOT_EARLY, FOOT_DRAG, FOOT_INSIDE, FOOT_JUMP,
       FOOT_BUTTON, FOOT_DISCONNECT, FOOT_FAIL_COUNT, FOOT_STAT, FOOT_TASK,
       FOOT_CONTROL, FOOT_GAP, FOOT_DOOR, FOOT_EXIT, FOOT_NO_STOP, FOOT_MISSION,
       FOOT_COAST, FOOT_OTHER_TASK, FOOT_SLIDE, FOOT_LATE_CAMERA };
static unsigned foot, outside;
enum { WILLARD=0x505, SEDAN=VEHICLE+0x1400, FIRST=0x420000, SECOND=0x421000,
       PHONE_SCRIPT=0x422000, PHONE_THREAD=0x422100, DICT=0x423000, RETURN_TASK=0x41d000 };

#ifdef PROBE_STORY
#include "../../runtime/core/lifted_registers.h"
#include "../../runtime/core/lifted_flags.h"
#include "../../runtime/core/lifted_sse.h"
void L_012CE800(CPU *c) {abort();}
void L_0141C700(CPU *c) {abort();}
void L_0136E1F0(CPU *c) {GTA4_RET_CDECL_VOID(c);}
/* Real TASK_FOLLOW_NAV_MESH_TO_COORD and its expansion to 11 arguments. */
void L_0154E480(CPU *c) {
    assert(GTA4_ARG(c,0)==HANDLE);
    for (int i=0;i<3;i++) assert(GTA4_ARG(c,i+1)==fold_drive_float(nav_point[i]));
    assert(GTA4_ARG(c,4)==3 && GTA4_ARG(c,5)==140000-(now_ms-first));
    assert(GTA4_ARG(c,6)==fold_drive_float(.8f));
    for (unsigned i=7;i<11;i++) assert(!GTA4_ARG(c,i));
    GTA4_RET_CDECL_VOID(c);
}
/* Keep the real CE pavement handler up to its spatial search. */
void L_013E2500(CPU *c) {abort();}
void L_014CED00(CPU *c) {
    assert(GTA4_ARG(c,2)==fold_drive_float(25.f) && GTA4_ARG(c,3)==3);
    memcpy(GTA4_PTR(GTA4_ARG(c,1)),GTA4_PTR(GTA4_ARG(c,0)),12);
    c->eax=path!=UNSAFE;
    GTA4_RET_CDECL_VOID(c);
}
/* Exercise the actual return handler and task constructors. Stub the
 * allocation, scheduler and search for the active drive task. */
void L_0136C750(CPU *c) {GTA4_RET_CDECL(c,1);}
void L_00E29940(CPU *c) {GTA4_RET_CDECL(c,RETURN_TASK);}
void L_012DBD60(CPU *c) {
    assert(GTA4_ARG(c,0)==HANDLE && GTA4_ARG(c,1)==RETURN_TASK && GTA4_ARG(c,2)==0xf);
    wr32(BRAIN+0x44,RETURN_TASK);
    GTA4_RET_CDECL_VOID(c);
}
void L_00E2C170(CPU *c) {
    assert(GTA4_ARG(c,0)==0x2d4);
    GTA4_RET_THISCALL(c,1,rd32(BRAIN+0x44));
}
#ifndef GTA4_SSE_SEPARATE_ROUNDING
#define GTA4_SSE_SEPARATE_ROUNDING _Pragma("clang fp contract(off)")
#endif
#include "story_generated.h"

static void check_return_task(CPU *c) {
    CPU tmp=*c;
    memset(GTA4_PTR(RETURN_TASK),0,0x100);
    L_01549100(&tmp);
    assert(tmp.esp==c->esp+4 && rd32(BRAIN+0x44)==RETURN_TASK);
    push32(&tmp,VEHICLE);push32(&tmp,0x0efffffe);L_014BB0C0(&tmp);
    assert(tmp.esp==c->esp && tmp.eax==RETURN_TASK+0x14);
    tmp.ecx=VEHICLE+0xe48;
    push32(&tmp,tmp.eax);push32(&tmp,0x0efffffe);L_01487560(&tmp);
    assert(rd8(VEHICLE+0xe6e)==4 && rd8(VEHICLE+0xe6f)==(dash ? 24 : 18) &&
           rd8(VEHICLE+0xe70)==2);
}

/* Run the real CE predicates on tagged pool entries without inserting
 * extra native invocations into the drive. */
static void check_life(void) {
    for (unsigned i=0;i<64;i++) {
        CPU tmp=cpu;
        wr32(SEDAN+0x28,(i&31)<<10);
        wr8(SEDAN+0xf17,i>=32 ? 8 : 0);
        push32(&tmp,WILLARD);push32(&tmp,0x0efffffe);L_0155C290(&tmp);
        assert((tmp.eax&255)==fold_chase_car_dead(SEDAN));
    }
    for (unsigned i=0;i<30;i++) {
        CPU tmp=cpu;
        wr32(SECOND+0x224,i&1 ? OTHER_BRAIN : 0);
        wr8(SECOND+0x210,(i/2)%3);
        wr32(SECOND+0xa74,i/6);
        push32(&tmp,(30<<8)|5);push32(&tmp,0x0efffffe);L_01538320(&tmp);
        assert((tmp.eax&255)==fold_chase_ped_dead(SECOND));
    }
}
#endif

static char last[384], prior[384], cleanup[384];
static unsigned reports, pending, won, calls;
static gta4_lifted_fn slot4, visitor;
static void original_visit(CPU *c) {
#ifdef PROBE_STORY
    L_015276E0(c);
#else
    uint32_t list=GTA4_ARG(c,1);
    if (rd32(list)<rd32(list+4)) wr32(list,rd32(list)+1);
    GTA4_RET_CDECL(c,1);
#endif
}
static void original_cleanup(CPU *c) {
    assert(c==&cpu && errno==EAGAIN);
    ++calls;
    c->eax=42;
}
uint64_t gta4_monotonic_ms(void) {return now_ms;}
gta4_lifted_fn gta4_dispatch_lookup(uint32_t va) {
    return va==0x015276E0 ? visitor : va==0x01511B90 ? slot4 : drive_lookup(va);
}
int gta4_dispatch_register_override(uint32_t va, gta4_lifted_fn fn) {
    if (va==0x015276E0) {
        assert(visitor==original_visit);
        visitor=fn;
        return 0;
    }
    assert(va==0x01511B90 && slot4==original_cleanup);
    slot4=fn;
    return 0;
}

static void observe(const char *line) {
    assert(back && !cold && fd_state.story==(self_test ? self_test : line_drive ? STORY_LINE : turn ? STORY_TURN : dash ? STORY_DASH : STORY_BACK));
    assert(strlen(line)<sizeof(last));
    if (!strncmp(line,"self2 ",6)) {
        assert(self_test && !departure && strstr(line,"ms=") && strstr(line,"frame="));
        if (strstr(line,"allow=0")) {
            ++denied;
            if (turn==AREA_OTHER || turn==WEST_OTHER) assert(strstr(line,"seen=1 count=1 first_self=0"));
            if (turn==AREA_TWO || turn==WEST_TWO) assert(strstr(line,"seen=2 count=2 first_self=1"));
            if (turn==AREA_MISS) assert(strstr(line,"seen=0 count=-1"));
            if (turn==AREA_SKIP_SECOND) assert(strstr(line,"seen=1 count=2 first_self=1"));
            if (turn>=AREA_STALE_THREAD && turn<=AREA_BAD_RESULT) assert(strstr(line,"valid=0"));
        }
        else if (strstr(line,"occupied=1")) {
            assert(strstr(line,"seen=1 count=1 first_self=1 valid=1 allow=1"));
            ++self_hits;
        } else assert(strstr(line,"occupied=0 seen=0 count=-1 first_self=0 valid=1 allow=1"));
        return;
    }
    if (!strncmp(line,"dash2 ",6)) {
        unsigned long long ms;
        assert(dash && sscanf(line,"dash2 ms=%llu",&ms)==1);
        /* A transition can flush a cached earlier sample. */
        int sent=departure && first+ms>departure;
        assert(strstr(line,sent ? "requested=24 " : "requested=-1 "));
        if (!sent || strstr(line,"edge=cleanup") || strstr(line,"edge=depot"))
            assert(strstr(line,"kind=-1 cruise=-1 mode=-1"));
        if (strstr(line,"kind=4 cruise=24 mode=2")) ++accepted;
        else if (strstr(line,"kind=4 cruise=6 mode=2")) ++limited;
        else {assert(strstr(line,"kind=-1 cruise=-1 mode=-1"));++missed;}
        return;
    }
    assert(strstr(line,"hook=1"));
    if (strstr(line,"edge=cleanup")) {
        assert(!*cleanup);
        strcpy(cleanup,line);
        return;
    }
    strcpy(prior,last);
    strcpy(last,line);
    ++reports;
    if (strstr(line,"edge=depot")) {
        assert(strstr(line,"task=-1 valid=0 owned=0 dead=0 drivers=0 passengers=0 crew=unknown gap_dm=-1"));
        if (strstr(line,"flag=0 count=0") && strstr(line,"delta=unknown")) ++pending;
        if (strstr(line,"delta=passed")) ++won;
    }
}

static void cleanup_event(void) {
    CPU expected=original;
    for (unsigned i=0;i<4;i++) {
        cpu.ecx=expected.ecx=i==0 ? PHONE_THREAD : MISSION_THREAD;
        shutdown_started=i==2;
        if (i==1) FS_WR32(&cpu,GTA4_TIB_OFF_TID,2);
        errno=EAGAIN;
        slot4(&cpu);
        expected.eax=42;
        assert(calls==i+1 && !memcmp(&cpu,&expected,sizeof(cpu)));
        assert(!!*cleanup==(i==3));
        if (i==1) FS_WR32(&cpu,GTA4_TIB_OFF_TID,1);
        cpu=original;
    }
}

enum { AREA_NODE=0x428000, AREA_TABLE=0x429000, AREA_EXTRA=0x42a000,
       AREA_CENTER=0x42c000, AREA_BOUND=0x42d000 };

static void area_event(CPU *c) {
    uint32_t list=GTA4_ARG(c,1);
    if (turn==AREA_MISS || (turn==AREA_SKIP_SECOND && rd32(list))) original_visit(c);
    else visitor(c);
    if (turn==AREA_OWNER) wr32(MISSION_THREAD+4,444);
    if (turn==AREA_TAG) wr8(VEH_TAG+4,2);
    if (turn==AREA_DRIVER) wr32(VEHICLE+0xf50,0);
    if (turn==AREA_STALE_THREAD) wr32(TABLE+4,PHONE_THREAD);
    if (turn==AREA_SECOND_THREAD) {wr32(PHONE_THREAD+8,44);wr32(PHONE_THREAD+12,1);}
    if (turn==AREA_RIDER) wr32(VEHICLE+0xf5c,0);
    if (turn==AREA_MATRIX) wr32(VEHICLE+0x20,RIDER_MATRIX);
    if (turn==AREA_FOREIGN) {
        unsigned changed=0;
        for (unsigned i=0;i<256;i++) {
            uint32_t e=LIST+4+44*i;
            if (rd8(e)==1 && rd32(e+4)==CAB) {wr32(e+8,444);++changed;}
        }
        assert(changed==1);
    }
}

#ifdef PROBE_STORY
/* Keep the native, sector scan, broad-phase test and visitor. Substitute
 * the loaded sector list and the centre of each synthetic entity. */
void gta4_dispatch_ic_slow(CPU *c,uint32_t va,gta4_ic_slot_t *slot) {
    (void)slot;
    assert(self_test);
    switch (va) {
    case 0x01526810: L_01526810(c);return;
    case 0x012CF860:
        wr32(c->esp+4,AREA_NODE);
        L_012CF860(c);return;
    case 0x014A1250:
        assert(c->ecx==VEHICLE || c->ecx==AREA_EXTRA);
        assert(rd16(c->ecx+0x2e)==1 && rd32(0x01c25cd8+4)==CAR_MODEL);
        L_014A1250(c);return;
    case AREA_BOUND: GTA4_RET_THISCALL(c,0,0);return;
    case AREA_CENTER: {
        uint32_t out=GTA4_ARG(c,0);
        memcpy(GTA4_PTR(out),car,12);
        GTA4_RET_THISCALL(c,1,out);return;
    }
    case 0x015276E0: area_event(c);return;
    default: abort();
    }
}
#endif

static void area_query(CPU *c, uint32_t a, uint32_t ret) {
    /* A foreign hit only on the extra west2 arc, after a verified self hit. */
    int late=sinf(bearing)<-.6f;
    unsigned n=turn==AREA_TWO || turn==AREA_SKIP_SECOND || (late && turn==WEST_TWO) ? 2 : 1;
    uint32_t first=turn==AREA_OTHER || (late && turn==WEST_OTHER) ? AREA_EXTRA : VEHICLE;
    /* A synthetic radius, never a claim about the actual taxi bounds. */
    float radius=2.90f;
#ifdef PROBE_STORY
    wr32(AREA_TABLE+0x50,AREA_CENTER);
    wr32(AREA_TABLE+0x58,0x014A1250);
    wr32(AREA_TABLE+0xa0,AREA_BOUND);
    wrf32(CAR_MODEL+0x1c,radius);
    for (unsigned i=0;i<n;i++) {
        uint32_t e=i ? AREA_EXTRA : first, node=AREA_NODE+16+i*16;
        wr32(e,AREA_TABLE);wr16(e+0x2e,1);wr32(e+0x38,0);wr32(e+0xfc,0);
        wr32(node,e);wr32(node+4,i+1<n ? node+16 : 0);
    }
    wr32(AREA_NODE,AREA_NODE+16);
    L_015247E0(c);
#else
    uint32_t sp=c->esp, list=sp-144;
    wr32(list,0);wr32(list+4,2);wr32(list+8,0);
    if (car[0]+radius>rdf32(a) && car[0]-radius<rdf32(a+12) &&
        car[1]+radius>rdf32(a+4) && car[1]-radius<rdf32(a+16)) {
        for (unsigned i=0;i<n;i++) {
            c->esp=sp-300;
            wr32(c->esp,0x012CF931);wr32(c->esp+4,i ? AREA_EXTRA : first);
            wr32(c->esp+8,list);
            area_event(c);
        }
    }
    c->esp=sp;
    wr32(ret,!!rd32(list));
    GTA4_RET_CDECL_VOID(c);
#endif
}

void dispatch(CPU *c,uint32_t va) {
    if (!walk) {drive_dispatch(c,va);return;}
    uint32_t ctx=GTA4_ARG(c,0), a=rd32(ctx+8), ret=rd32(ctx);
    assert(rd32(0x025454dc)==THREAD);
    switch (va) {
    case FD_STORY_NAV:
        assert(!flag && !instances && !playing && rd32(ctx+4)==7);
        if (!nav++) first=now_ms;
        else {
            assert((now_ms-assigned>=200 && fold_drive_distance(at,nav_point)<2.f) ||
                   (path && now_ms-assigned>=6000));
            if (fold_drive_distance(at,nav_point)>=2.f) {
                assert(fold_drive_distance(nav_point,story.target)>=8.f);
                ++bypasses;
            }
        }
        assigned=now_ms;
        wr16(BRAIN+0x2ec,0x1b);wr8(BRAIN+0x2ee,1);
        memcpy(nav_point,GTA4_PTR(a+4),12);
        assert(rd32(a)==HANDLE && fold_drive_distance(at,nav_point)<=75.f);
        if (nav==1) assert(nav_point[0]==898 && nav_point[1]==-493);
        /* Deliberately keep the previous destination under status 1. */
        wr32(BRAIN+0x74,0x40f900);wr32(0x40f900,0x01871f94);
        if (path!=PREVIOUS || nav==1) {
            memcpy(GTA4_PTR(0x40f920),nav_point,12);
            memcpy(GTA4_PTR(0x40f930),nav_point,12);
        }
#ifdef PROBE_STORY
        L_015498C0(c);return;
#else
        break;
#endif
    case FD_STORY_PAVEMENT:
        assert(!flag && !instances && !playing && rd32(ctx+4)==7 && rd32(a+12)==1);
#ifdef PROBE_STORY
        L_0152AB10(c);return;
#else
        for (int i=0;i<3;i++) wr32(rd32(a+16+4*i),rd32(a+4*i));
        wr32(ret,path!=UNSAFE);break;
#endif
    case FD_STORY_TASK: {
        assert(rd32(a)==HANDLE || (rd32(a)==ROMAN && rd32(a+4)==0xb));
#ifdef PROBE_STORY
        L_01548C60(c);return;
#else
        uint32_t brain=rd32(a)==ROMAN ? OTHER_BRAIN : BRAIN;
        wr32(rd32(a+8),rd32(a+4)==UINT32_MAX || rd32(a+4)==rd16(brain+0x2ec) ?
             rd8(brain+0x2ee) : 7);break;
#endif
    }
    case FD_STORY_INSTANCES:
        if (!strcmp(GTA4_PTR(rd32(a)),"spcellphonemain")) {
            assert(warning);
#ifdef PROBE_STORY
            L_01545FD0(c);return;
#else
            wr32(ret,!!presses);break;
#endif
        }
        assert(!strcmp(GTA4_PTR(rd32(a)),"Roman2"));
#ifdef PROBE_STORY
        L_01545FD0(c);assert(rd32(ret)==instances);return;
#else
        wr32(ret,instances);break;
#endif
    case FD_GET_HASH_KEY:
        assert(warning || !strcmp(GTA4_PTR(rd32(a)),"Roman2"));
#ifdef PROBE_STORY
        L_01524520(c);assert(rd32(ret)==gta4_at_string_hash(GTA4_PTR(rd32(a)),0));return;
#else
        wr32(ret,gta4_at_string_hash(GTA4_PTR(rd32(a)),0));break;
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
    case FD_STORY_SKIPPED:
        assert(fast && flag && instances && !entered);
#ifdef PROBE_STORY
        L_0151AC50(c);return;
#else
        wr32(ret,rd8(0x01c2576f));break;
#endif
    case FD_IS_INTERIOR_SCENE: wr32(ret,foot ? !outside : !nav);break;
#ifdef PROBE_STORY
    case FD_IS_PLAYER_PLAYING: L_01542530(c);return;
#else
    case FD_IS_PLAYER_PLAYING: wr32(ret,rd32(INFO+0x4e8)==2);break;
#endif
    case FD_IS_CHAR_DEAD: wr32(ret,cold==DEAD);break;
    case FD_IS_PLAYER_CONTROL_ON:
        wr32(ret,cold!=NO_CONTROL && !(departure && back==LOST_CONTROL) &&
             !(turn==BRAKE_CONTROL && brake_polls) &&
             !(turn==WAIT_CONTROL && story.held==HOLD_BRAKE_WAIT) &&
             !(change && change!=NO_HANDOFF && presses==4 && now_ms-selected>=4000 &&
               (now_ms-selected<5300 || change==STAYS_LOCKED)) &&
             (!reached || now_ms-reached>=800) && (!arrived || (phone && now_ms-arrived>=4000)));
        break;
#ifdef PROBE_STORY
    case FD_STORY_PHONE_RENDER: L_00F772C0(c);return;
    case FD_STORY_PHONE: L_0135BE20(c);return;
    case FD_STORY_LINE: L_0135BBE0(c);return;
#else
    case FD_STORY_PHONE_RENDER: wr32(rd32(a),rd32(0x2246ef4));break;
    case FD_STORY_PHONE: wr32(ret,rd8(AUDIO+8) && rd8(AUDIO+10));break;
    case FD_STORY_LINE: wr32(ret,(int16_t)rd16(AUDIO+0x2bd0));break;
#endif
    case FD_IS_CHAR_ON_FOOT:
    case FD_GET_CHAR_COORDINATES:
        if (change && rd32(a)==rider && rider!=ROMAN) {
            assert(va==FD_IS_CHAR_ON_FOOT);
#ifdef PROBE_STORY
            L_0152FC80(c);return;
#else
            wr32(ret,!(rd8(actor()+0x26c)&4) && !rd32(OTHER_BRAIN+0x2e0));break;
#endif
        }
        if (warning && (rd32(a)>>8)>=29) {
            assert(va==FD_IS_CHAR_ON_FOOT);
#ifdef PROBE_STORY
            L_0152FC80(c);return;
#else
            wr32(ret,!(rd8(FIRST+0x26c)&4));break;
#endif
        }
        if (rd32(a)!=ROMAN) {drive_dispatch(c,va);return;}
        assert(arrived && scenario>=DROP);
#ifdef PROBE_STORY
        if (va==FD_IS_CHAR_ON_FOOT) L_0152FC80(c); else L_0152ED70(c);
        return;
#else
        if (va==FD_IS_CHAR_ON_FOOT) wr32(ret,!(rd8(OTHER+0x26c)&4));
        else for (int i=0;i<3;i++) wr32(rd32(a+4+4*i),rd32(RIDER_MATRIX+0x30+4*i));
        break;
#endif
    case FD_PARK_GET_CAM_ROT:
        wrf32(rd32(a+4),0);wrf32(rd32(a+8),0);wrf32(rd32(a+12),yaw);break;
    case FD_CLEAR_CHAR_TASKS:
        assert(!playing && (scenario<RIDE ? !flag && !instances :
               tasks && rd16(BRAIN+0x2ec)==0xf && rd32(a)==HANDLE));
        ++cleared;break;
    case FD_GET_CAR_SPEED:
        if (rd32(a)!=WILLARD) {drive_dispatch(c,va);return;}
        wrf32(rd32(a+4),now_ms-answered<6000 ? 8.f : 0);break;
    case FD_IS_AREA_OCCUPIED: {
        assert(turn && !departure && presses==4 && rd32(ctx+4)==11);
        assert(fabs(rdf32(a)+1-car[0]+5*sinf(bearing))<.001);
        assert(fabs(rdf32(a+4)+1-car[1]+5*cosf(bearing))<.001);
        assert(rdf32(a+12)-rdf32(a)==2.f && rdf32(a+16)-rdf32(a+4)==2.f);
        assert(!rd32(a+24) && rd32(a+28)==1 && rd32(a+32)==1 && !rd32(a+36) && !rd32(a+40));
        ++probes;
        if (self_test) {
            if (self_test==STORY_WEST) assert(sinf(bearing)>-.80f);
            area_query(c,a,ret);
            if (turn==AREA_BAD_RESULT && rd32(ret)) wr32(ret,2);
            if (turn==AREA_INCONSISTENT) wr32(ret,0);
            return;
        }
        /* Between the sampled neutral pad and the first LT write. F10
         * disconnects an unassigned slot. A new pad can take it over. */
        if (turn==TURN_F10 || turn==TURN_REPLACE) {
            gta4_input_set_pad_connected(0,0);
            if (turn==TURN_REPLACE) gta4_input_set_pad_connected(0,1);
        }
        if (turn==TURN_SHUTDOWN && reverse_polls) shutdown_started=1;
        /* Synthetic stationary 2 m box near the last r4save03 query.
         * Its shape and persistence in the real world are unknown. */
        int hit=fabs(rdf32(a)+1-start_x+7.45f)<2 && fabs(rdf32(a+4)+1-start_y-3.2f)<2;
        wr32(ret,((line_drive || turn==OLD_ARC_BLOCKED) && hit) ||
             (turn==OBSTACLE && straight_polls+reverse_polls>=2) ||
             (turn==NEW_ARC_BLOCKED && reverse_polls>=2));break;
    }
    case FD_TASK_ENTER_CAR_AS_DRIVER:
        assert(scenario>=RIDE && !entered && flag && instances && !playing);
        if (transition) assert(transition==LOAD && now_ms-cut_start>=2800);
        assert(rd32(a)==HANDLE && rd32(a+4)==CAB && rd32(a+8)==14500);
        entered=now_ms;wr16(BRAIN+0x2ec,0xc);break;
    case FD_TASK_CAR_DRIVE_TO_COORD_NOT_AGAINST_TRAFFIC:
        assert(entered && now_ms>=entered+3900 && flag && instances && !playing);
        assert(story.roman==rider && story.boarding==(path==PARTIAL ? ROMAN : 0));
        assert(rd32(a)==HANDLE && rd32(a+4)==CAB && rd32(ctx+4)==11);
        assert(rd32(a+28)==gta4_at_string_hash("rom",0) && rd32(VEHICLE+0xf5c)==actor());
        if (tasks) {
            assert(back && !departure && presses==4 && now_ms-selected>=5400);
            if (turn) {
                if (self_test) assert(self_hits && !denied);
                assert(reverse_polls && brake_polls && neutral_polls && !story.held && velocity<.5f);
                assert(probes==straight_polls+reverse_polls && !!straight_polls==line_drive);
                assert(sinf(bearing)<-.25f && cosf(bearing)<0 && story.turn.path<=15.f);
                if (self_test==STORY_WEST) {
                    assert(sinf(bearing)<=-.80f && story.turn.path>12.f);
                    if (back==BACK_OK)
                        printf("west2 handoff x=%.3f y=%.3f path=%.2f probes=%u self=%u\n",
                               sinf(bearing),cosf(bearing),story.turn.path,probes,self_hits);
                }
            }
            if (change) assert(now_ms-selected>=5700 && story.warn.approach==31 &&
                               story.warn.successor==rider && story.rider==actor());
            assert(!memcmp(GTA4_PTR(a+8),destination,12));
            assert(rdf32(a+20)==(dash ? 24 : 18) && !rd32(a+24) && rd32(a+32)==2 &&
                   rdf32(a+36)==3 && !rd32(a+40));
#ifdef PROBE_STORY
            check_return_task(c);
#else
            wr32(BRAIN+0x44,RETURN_TASK);
            wr8(VEHICLE+0xe6e,4);wr8(VEHICLE+0xe6f,dash ? 24 : 18);wr8(VEHICLE+0xe70,2);
#endif
            departure=now_ms;wr16(BRAIN+0x2ec,0xf);break;
        }
        assert(rdf32(a+8)==1271 && rdf32(a+12)==101 && rdf32(a+16)==36);
        assert(rdf32(a+20)==10 && !rd32(a+24) && rd32(a+32)==1 && rdf32(a+36)==4 && !rd32(a+40));
        tasks=now_ms;wr16(BRAIN+0x2ec,0xf);wr32(BRAIN+0x44,0x41c000);break;
#ifdef PROBE_STORY
    case FD_STORY_STAT: L_01546380(c);return;
    case FD_CAB_DISPLAY: L_0151C700(c);return;
    case FD_CAB_BLIP_TYPE: L_0151C7C0(c);return;
    case FD_CAB_BLIP_CAR: L_0151C720(c);return;
    case FD_CAB_MISSION: L_01556660(c);return;
    case FD_IMPACT_MODEL: L_01555BA0(c);return;
    case FD_IMPACT_PASSENGERS: L_01556000(c);return;
    case FD_CAB_PASSENGER: assert(rd32(VEHICLE+0xf5c));L_01555CF0(c);return;
    case FD_CAB_MODEL: L_0152EF50(c);return;
    case FD_GET_DRIVER_OF_CAR: L_01555E50(c);return;
    case FD_IS_CHAR_SITTING_IN_CAR: L_0152FDD0(c);return;
#else
    case FD_STORY_STAT: wr32(ret,rd32(0x1c475d4+4*rd32(a)));break;
    case FD_CAB_DISPLAY: wr32(ret,rd32(BLIP+0x4c));break;
    case FD_CAB_BLIP_TYPE: wr32(ret,rd32(BLIP+0x48));break;
    case FD_CAB_BLIP_CAR: wr32(ret,rd32(BLIP+0x24));break;
    case FD_CAB_MISSION: wr32(ret,rd8(VEHICLE+0x10b8)==2);break;
    case FD_IMPACT_MODEL: wr32(rd32(a+4),rd32((rd32(a)==WILLARD ? DICT : CAR_MODEL)+0x3c));break;
    case FD_IMPACT_PASSENGERS: wr32(rd32(a+4),!!rd32(rd32(a)==WILLARD ? SEDAN+0xf54 : VEHICLE+0xf5c));break;
    case FD_CAB_PASSENGER:
        assert(rd32(a+4)==2 && rd32(VEHICLE+0xf5c));wr32(rd32(a+8),rider);break;
    case FD_CAB_MODEL: wr32(rd32(a+4),rd32(PED_MODEL+0x3c));break;
    case FD_GET_DRIVER_OF_CAR: wr32(rd32(a+4),HANDLE);break;
    case FD_IS_CHAR_SITTING_IN_CAR:
        wr32(ret,rd32(a)==HANDLE || rd32(a+4)==WILLARD ||
             (rd32(a)==rider && (rd8(actor()+0x26c)&4) && rd32(actor()+0xb30)==VEHICLE &&
              !rd32(OTHER_BRAIN+0x2e0)));break;
#endif
    case FD_SET_CHAR_COORDINATES_NO_OFFSET: case FD_CREATE_CAR: case FD_SET_RANDOM_SEED:
    case FD_FORCE_WEATHER_NOW: case FD_FORCE_TIME_OF_DAY: case FD_MARK_CAR_AS_NO_LONGER_NEEDED: abort();
    default: drive_dispatch(c,va);return;
    }
    GTA4_RET_CDECL_VOID(c);
}

static void register_item(uint32_t kind, uint32_t handle, uint32_t owner) {
#ifdef PROBE_STORY
    CPU tmp=cpu;
    tmp.ecx=LIST;
    push32(&tmp,0);push32(&tmp,0);push32(&tmp,owner);push32(&tmp,kind);
    push32(&tmp,handle);push32(&tmp,0x0efffffe);
    L_013996D0(&tmp);
    assert(tmp.esp==cpu.esp);
#else
    uint32_t e=LIST+4;
    while (rd8(e)) e+=44;
    wr8(e,kind);wr32(e+4,handle);wr32(e+8,rd32(owner+4));
#endif
}

static void objective(uint32_t icon, uint32_t owner) {
    memset(GTA4_PTR(LIST),0,4+256*44);
    wr16(BLIP,icon>>16);wr32(BLIP+4,icon);wr32(BLIP+0x48,icon==TAXI_ICON ? 1 : 4);
    register_item(0x12,icon,owner);
    register_item(1,CAB,scenario==ALIEN_CAR ? THREAD : MISSION_THREAD);
    register_item(2,rider,scenario==ALIEN_PED ? THREAD : MISSION_THREAD);
}

static void depot(void) {
    rider=ROMAN;
    entered=tasks=0;velocity=0;
    memcpy(car,(float[]){820,-252,15},sizeof(car));
    wr32(0x01c4d0c4,LIST);wr32(0x01b1f6f8+3*4,BLIP);wr8(BLIP+8,1);
    wr32(BLIP+0x24,CAB);wrf32(BLIP+0x30,1271);wrf32(BLIP+0x34,101);wrf32(BLIP+0x38,36);
    objective(TAXI_ICON,scenario==FOREIGN ? THREAD : MISSION_THREAD);
    wr32(VEH_POOL,VEHICLE-4*0x1400);wr32(VEH_POOL+12,0x1400);wr8(VEH_TAG+4,1);
    wr32(VEHICLE+0x20,MATRIX);wr8(VEHICLE+0x10b8,2);wr8(VEHICLE+0x1070,3);
    wr32(VEHICLE+0xf50,0);wr32(VEHICLE+0xf5c,0);
    wr32(POOL+8,3);wr8(TAGS+2,8);wr32(OTHER+0x20,RIDER_MATRIX);wr32(OTHER+0x224,OTHER_BRAIN);
    wr16(VEHICLE+0x2e,1);wr16(OTHER+0x2e,2);
    wr32(0x01c25cd8+4,CAR_MODEL);wr32(0x01c25cd8+8,PED_MODEL);
    wr32(CAR_MODEL+0x3c,gta4_at_string_hash(scenario==OTHER_CAR ? "taxi" : "rom",0));
    wr32(PED_MODEL+0x3c,gta4_at_string_hash(scenario==OTHER_PED ? "ig_vlad" : "ig_roman",0));
    wr16(BRAIN+0x2ec,7);
    wr16(OTHER_BRAIN+0x2ec,0xb);wr8(OTHER_BRAIN+0x2ee,path==PARTIAL ? 1 : 7);
}

static void display(unsigned i, const uint16_t *value) {
    uint32_t q=0x1b7e5b0+i*0x7c;
    wr32(q+0xc,warning==HUD_ONLY ? 1 : warning==OTHER_TARGET ? 8 : 7);
    wr32(q+0x58,0);wr32(q+0x5c,0);wr32(q+0x74,-1);wr32(q+0x78,-1);
    wrf32(q+0x40,i ? .2f : .45f);
    char *key=GTA4_PTR(q+0x48);
    strcpy(key,i ? "two" : "one");
    uint32_t k=gta4_at_string_hash(key,0), t=DICT+0x100, offset=80*i, row=t+8*i;
    if (i && k<rd32(t+4)) {memcpy(GTA4_PTR(t+8),GTA4_PTR(t),8);row=t;}
    wr32(row,offset);wr32(row+4,k);
    uint32_t dst=DICT+0x200+offset, g=0x1afbff0;
    if (warning>=PHONE_BANK) {
        /* One key on the phone points to a single substitution. Use
         * both a direct wide argument and a literal-pool index. */
        uint32_t slot=0x1b6b280+(191-i)*200;
        if (presses==1 || i) {
            memcpy(GTA4_PTR(dst),u"~a~",sizeof(u"~a~"));
            if (warning==COMPOSITE) memcpy(GTA4_PTR(dst),u"~a~!",sizeof(u"~a~!"));
            if (presses==2 || warning==SLOT_OVERFLOW)
                wr32(q+0x74,warning==SLOT_OVERFLOW ? 192 : 191-i);
            else wr32(q+0x58,slot);
            dst=slot;
        }
        wr8(g+0x261,1);wr8(g+0xf0+13,1);
        wr32(g+0x10+13*8,t);wr32(g+0x14+13*8,presses==1 ? 1 : 2);
        wr32(g+0x80+13*8,DICT+0x200);
        wr32(g+4,0);
        if (warning==SHADOWED) {
            wr32(g,t);wr32(g+4,1);wr32(g+8,DICT+0x380);
            memcpy(GTA4_PTR(DICT+0x380),u"Other",sizeof(u"Other"));
        }
    } else {
        wr32(g,t);wr32(g+4,rd32(0x1b6b230));wr32(g+8,DICT+0x200);
    }
    do {wr16(dst,*value);dst+=2;} while (*value++);
}

/* Synthetic main-bank words. Neither the odd font cells nor the
 * passenger label require a real locale or game data in the test. */
static void phone_words(void) {
    uint32_t g=0x1afbff0,t=DICT+0x800,n=rd32(g+4);
    if (n) memcpy(GTA4_PTR(t),GTA4_PTR(rd32(g)),8*n);
    else wr32(g+8,DICT+0x200);
    static const char *names[]={"CP_NAV_MENU","CP_NAV_SELECT","CP_OPT_PBOOK",
                                "CONT_F1","CP_NAV_CALL","other"};
    static const uint16_t values[][16]={u"\x0081\x009b\x00d4",u"Select",u"Phonebook",
                                        u"Passenger",u"Call",u"~1~"};
    for (unsigned i=0;i<6;i++) {
        uint32_t key=gta4_at_string_hash(names[i],0),p=DICT+0x900+i*32,j=n++;
        while (j && rd32(t+8*j-4)>key) {
            memcpy(GTA4_PTR(t+8*j),GTA4_PTR(t+8*j-8),8);--j;
        }
        wr32(t+8*j,p-rd32(g+8));wr32(t+8*j+4,key);
        memcpy(GTA4_PTR(p),values[i],32);
    }
    wr32(g,t);wr32(g+4,n);
}

/* A recycled slot and a new slot have different addresses in only one
 * case. Test the tag, the mission cleanup list and the observed approach. */
static void replace_roman(void) {
    rider=change==RECYCLED ? 0x209 : 0x2109;
    wr32(POOL+8,35);
    if (change!=OLD_LIVE) wr8(TAGS+2,0x88);
    if (actor()!=OTHER) memcpy(GTA4_PTR(actor()),GTA4_PTR(OTHER),0x1000);
    if (change==OFFSITE) wrf32(RIDER_MATRIX+0x30,car[0]+25.f);
    if (change==IN_VEHICLE || change==ENTER_LINKED || change==FOREIGN_LINK || change==ALREADY_SEATED)
        wr8(actor()+0x26c,4);
    if (change==ENTER_LINKED || change==ALREADY_SEATED) wr32(actor()+0xb30,VEHICLE);
    if (change==FOREIGN_LINK) wr32(actor()+0xb30,SEDAN);
    wr8(TAGS+(rider>>8),rider&255);
    register_item(2,rider,change==FOREIGN_RETURN ? THREAD : MISSION_THREAD);
    if (change==ENTERING || change==ENTER_LINKED) {
        /* CE rejects ON_FOOT throughout 0x2de, even before a vehicle
         * link or a seat exists. Keep the task until the seat poll. */
        wr32(OTHER_BRAIN+0x2e0,0x426000);wr32(0x426004,0x2de);
#ifdef PROBE_STORY
        CPU tmp=cpu;
        push32(&tmp,rider);push32(&tmp,0x0efffffe);L_01538E10(&tmp);
        assert(!(tmp.eax&255) && tmp.esp==cpu.esp-4);
#endif
    }
    if (change==TWO_ROMANS) {
        memcpy(GTA4_PTR(actor()+0x1000),GTA4_PTR(OTHER),0x1000);
        wr8(TAGS+34,8);register_item(2,0x2208,MISSION_THREAD);
    }
}

static void lookout(unsigned elapsed) {
    if (elapsed<4000) return;
    if (elapsed==4000) {
        wr32(SEDAN+0xf58,0);
        wr32(VEH_POOL+8,6);wr8(VEH_TAG+5,5);wr16(SEDAN+0x2e,3);
        wr32(0x01c25cd8+12,DICT);wr32(DICT+0x3c,gta4_at_string_hash("willard",0));
        wr8(SEDAN+0x10b8,2);wr8(SEDAN+0x1070,3);wr32(SEDAN+0x20,SEDAN+0x100);
        wr32(POOL+8,31);wr32(0x01c25cd8+16,DICT+0xc00);
        register_item(1,WILLARD,warning==TRAFFIC_ONLY ? THREAD : MISSION_THREAD);
        for (unsigned i=0;i<2;i++) {
            uint32_t p=i ? SECOND : FIRST;
            wr8(TAGS+29+i,5);wr16(p+0x2e,4);wr32(p+0x20,p+0x100);
            wr32(p+0x224,OTHER_BRAIN);wr8(p+0x26c,4);wr32(p+0xb30,SEDAN);
            wr32(SEDAN+0xf50+4*i,p); register_item(2,((29+i)<<8)|5,MISSION_THREAD);
        }
    }
    float stop=car[0]+12+(warning==CAR_JUMP && elapsed>4000 ? 20 : 0);
    for (unsigned p=0;p<3;p++) {
        uint32_t m=(!p ? SEDAN : p==1 ? FIRST : SECOND)+0x130;
        memcpy(GTA4_PTR(m),car,12);
        wrf32(m,stop+(p ? p : elapsed<6000 ? (6000-elapsed)*.008f : 0));
    }
    if (elapsed<6600) return;
    wr32(SEDAN+0xf50,0);wr32(SEDAN+0xf54,0);
    if (warning!=EMPTY_SEATS) {
        wr8(FIRST+0x26c,0);wr8(SECOND+0x26c,0);wr32(FIRST+0xb30,0);wr32(SECOND+0xb30,0);
    }
    gta4_xinput_state_t p={0};
    assert(gta4_sdl_get_xinput_state(0,&p));
    if (p.buttons) {
        assert(elapsed>=6700 && presses<4);
        assert(p.buttons==(presses ? GTA4_XINPUT_A : GTA4_XINPUT_DPAD_UP));
        assert(!selected || now_ms-selected>=300);
        ++presses;selected=now_ms;
    }
    if (!presses) return;
    wr32(PHONE_THREAD+12,1);
    wr32(0x2249b38,warning==SHORT_GLOBALS ? 91 : 92);wr32(0x2249b3c,DICT+0xa00);
    wr32(DICT+0xa00+91*4,presses==1 ? 1002 : presses==2 ? 1011 :
                         warning==WRONG_PAGE ? 1013 : 1012);
    wr32(0x1b1d804,DICT);wr32(DICT+0x540,1);
    wr32(0x1b761c0,frames);wr32(0x1b03604,frames+(warning==STALE_MENU));
    wr32(0x1b6b230,presses==1 ? 1 : 2);
    if (presses==1) {
        display(0,u"\x0081\x009b\x00d4");
        if (warning==WARN || warning>=PHONE_BANK) {
            wr32(0x1b6b230,6);
            for (unsigned i=1;i<6;i++) {
                uint32_t q=0x1b7e5b0+i*0x7c;
                wr32(q+0xc,7);strcpy(GTA4_PTR(q+0x48),"other");
            }
        }
    }
    else if (presses==2) {display(0,u"Select");display(1,u"Phonebook");}
    else if (presses==3) {
        display(0,u"Call");display(1,warning==OTHER_UI || warning==FOREIGN_NAME ? u"Other" :
                                   warning==WRONG_LOCALE ? u"Roman" : u"Passenger");
        if (warning==TWO_ROWS) {
            wr32(0x1b6b230,3);
            uint32_t row=0x1b7e5b0+0x7c;
            memcpy(GTA4_PTR(row+0x7c),GTA4_PTR(row),0x7c);
            strcpy(GTA4_PTR(row+0x7c+0x48),"another");
        }
    }
    else {
        unsigned dt=now_ms-selected;
        if (warning==RING_AGAIN) wr8(PED+0xd30,2);
        wr32(AUDIO+0x3ab0,dt<800 && warning!=NO_TONE ? DICT : 0);
        wr8(AUDIO+8,dt>=800 && dt<3800);
        wr16(AUDIO+0x2bd0,dt>=800 ? (dt-800)/1000 : 0);
        if (warning==OTHER_VOICE) memcpy(GTA4_PTR(AUDIO+0x2e78),"Other",6);
        if (change && dt==(change==NO_WALK ? 5000 : 4200)) replace_roman();
        if (warning!=NO_RETURN && dt>=5000) {
            wr32(OTHER_BRAIN+0x2e0,0);
            if (change==NEW_AT_SEAT && dt==5000) {
                ++rider;wr8(TAGS+33,10);register_item(2,rider,MISSION_THREAD);
            }
            if (change==CHANGED_CAB) wr8(VEH_TAG+4,2);
            wr32(VEHICLE+0xf5c,actor());wr8(actor()+0x26c,4);wr32(actor()+0xb30,VEHICLE);
        }
    }
    if (presses<=3) phone_words();
}

static void incoming(void) {
    gta4_xinput_state_t p={0};
    assert(gta4_sdl_get_xinput_state(0,&p));
    if (answered && phone==BUTTON_GAP) {
        assert(now_ms-answered<=400 && p.buttons==GTA4_XINPUT_A);
        return;
    }
    if (p.buttons) {
        assert(!answered && p.buttons==GTA4_XINPUT_A && rd8(PED+0xd30)!=0xff);
        assert(now_ms-arrived==6600 && !p.thumb_lx && !p.thumb_ly);
        answered=now_ms;
        if (phone==FOCUS) gta4_input_clear_injected();
        if (phone==BUTTON_GAP) wr32(0x025454dc,THREAD);
    }
    if (phone==NO_RING || now_ms-arrived<6000) return;
    if (!answered && phone!=PRECALL) {wr8(PED+0xd30,2);return;}
    wr8(PED+0xd30,0xff);
    unsigned elapsed=now_ms-answered;
    wr8(AUDIO+8,phone==PRECALL || elapsed<(phone==CUT_SHORT ? 1400 : 3000));
    wr8(AUDIO+10,phone!=IGNORED);
    wr32(AUDIO+0x2df0,PED);
    memcpy(GTA4_PTR(AUDIO+0x2e78),phone==OTHER_CALLER ? "OTHER" : "Roman",6);
    wr32(AUDIO-12,3);
    for (unsigned i=0;i<3;i++) wr32(AUDIO+0x15ec+0x70*i,1-(i&1));
    wr16(AUDIO+0x2bd0,phone==LOST_LINE && elapsed>=1000 ? 2 : elapsed/1000);
}

/* A bicycle model exercises closed-loop decisions, not IV traction or
 * collision. Drive it from the real shaped pad, never from story.held. */
static void reverse_arc(void) {
    gta4_xinput_state_t p={0};
    assert(gta4_sdl_get_xinput_state(0,&p));
    assert(!p.buttons && !p.thumb_ly && !p.thumb_rx && !p.thumb_ry);
    if (now_ms-selected==5100) {
        bearing=turn==WRONG_WAY ? 4.f : turn==WIDE_ARC ? 1.f : 1.25f;
        start_x=car[0];start_y=car[1];
        if (line_drive || self_test || turn==OLD_ARC_BLOCKED)
            bearing=turn==WRONG_WAY ? 1.25f : turn==WIDE_ARC ? 1.57f : 1.548f;
    }
    if (line_drive && !p.thumb_lx && !p.right_trigger && !brake_polls &&
        (p.left_trigger || straight_polls)) {
        assert(!reverse_polls && (p.left_trigger==255 || (straight_polls && !p.left_trigger)));
        ++straight_polls;
        velocity+=p.left_trigger ? .3f : -.1f;
        car[0]-=velocity*.1f*sinf(bearing);
        car[1]-=velocity*.1f*cosf(bearing);
        if (turn==LINE_DRIFT) car[1]+=.6f;
        if (turn==TURN_FOCUS) gta4_input_clear_injected();
    } else if (p.thumb_lx) {
        assert(p.thumb_lx==-32767 && !p.right_trigger && !brake_polls);
        assert(p.left_trigger==255 || ((straight_polls || reverse_polls) && !p.left_trigger));
        if (line_drive && !reverse_polls) assert(start_x-car[0]>=3.5f && start_x-car[0]<4.f);
        ++reverse_polls;
        if (line_drive || self_test || turn==OLD_ARC_BLOCKED) {
            /* Track the centre ahead of the rear axle, including the
             * lateral motion visible in the measured arc. */
            velocity+=p.left_trigger ? .3f : -.1f;
            float radius=turn==LONG_ARC ? 7.f : turn==WIDE_ARC ? 4.89f : 4.8f;
            float next=bearing+velocity*.1f/hypotf(radius,1.67f);
            float dx=sinf(next)-sinf(bearing), dy=cosf(next)-cosf(bearing);
            car[0]+=radius*dy+1.67f*dx;
            car[1]+=-radius*dx+1.67f*dy;
            bearing=next;
        } else if (turn!=JAM) {
            velocity+=p.left_trigger ? .3f : -.05f;
            float ds=velocity*.1f, da=turn==NO_TURN ? 0 : ds/(turn==WIDE_ARC ? 5.f : 4.f);
            if (turn==FORWARD) ds=-ds;
            car[0]-=ds*sinf(bearing+da*.5f);
            car[1]-=ds*cosf(bearing+da*.5f);
            bearing+=da;
        }
        if (turn==TURN_FOCUS) gta4_input_clear_injected();
        if (turn==TURN_TASK) wr16(BRAIN+0x2ec,0xf);
        if (turn==TURN_RIDER) wr32(VEHICLE+0xf5c,0);
        if (turn==TURN_GOAL) wr8(BLIP+8,0);
        if (turn==TURN_EARLY) wr32(FAILED_STAT,4);
    } else if (p.right_trigger) {
        assert(reverse_polls && !p.left_trigger && p.right_trigger==255 && velocity>=.5f);
        if (self_test==STORY_WEST) assert(sinf(bearing)<=-.80f);
        ++brake_polls;
        if (turn==BRAKE_F10) {
            /* MainActivity clears a physical P1 instead of unplugging it. */
            for (int i=0;i<10;i++) gta4_input_inject_pad_button(0,i,0);
            gta4_input_inject_pad_motion(0,(const float[6]){0},0,0,-1);
        }
        velocity=fmaxf(0,velocity-(turn==WIDE_ARC ? .45f : .8f));
        car[0]-=velocity*.1f*sinf(bearing);
        car[1]-=velocity*.1f*cosf(bearing);
    } else {
        assert(!p.left_trigger);
        if (brake_polls) {
            ++neutral_polls;
            if (turn==DRIFT) velocity=.75f;
            if (turn==WEST_DRIFT) bearing=3.14159265f+asinf(.79f);
        }
    }
    wrf32(MATRIX+0x10,turn==NO_AXIS ? NAN : sinf(bearing));
    wrf32(MATRIX+0x14,cosf(bearing));
}

static void returning(void) {
    if (now_ms-selected==5100) {
        objective(BACK_ICON,back==WRONG_OWNER ? THREAD : MISSION_THREAD);
        if (back>=FLAG_ONLY) {
            register_item(1,WILLARD,MISSION_THREAD);
            for (unsigned i=0;i<2;i++) {
                uint32_t p=i ? SECOND : FIRST;
                register_item(2,((29+i)<<8)|5,MISSION_THREAD);
                wr32(SEDAN+0xf50+4*i,p);wr8(p+0x26c,4);wr32(p+0xb30,SEDAN);
            }
        }
        wr8(BLIP+8,1);wr32(BLIP+0x4c,back==HIDDEN ? 0 : 4);
        memcpy(GTA4_PTR(BLIP+0x30),destination,12);
        if (back==FAR_AWAY) wrf32(BLIP+0x30,960);
        if (back==EARLY_WIN) wr32(PASSED_STAT,2);
    }
    if (!departure) {
        if (turn) reverse_arc();
        return;
    }
    if (dash && now_ms-departure==1500) wr8(VEHICLE+0xe6f,6);
    if (dash && now_ms-departure==1600) wr8(VEHICLE+0xe6f,24);
    if (back>=FLAG_ONLY) {
        memcpy(GTA4_PTR(MATRIX+0x30),car,12);
        memcpy(GTA4_PTR(SEDAN+0x130),car,12);
        wrf32(SEDAN+0x130,car[0]+(dash ? 2.8f : 12.f));
    }
    if (now_ms-departure>=3000) {
        if (change==SECOND_SWAP && rider==0x2109) {
            ++rider;wr8(TAGS+33,10);register_item(2,rider,MISSION_THREAD);
        }
        if (back==RIDER_GONE) wr32(VEHICLE+0xf5c,0);
        if (back==NEW_TASK) wr32(BRAIN+0x44,0x41c000);
        if (back==WENT_DARK) wr32(BLIP+0x4c,1);
        if (back==MID_WIN) wr32(PASSED_STAT,2);
        if (back>=FLAG_ONLY) {
            if (back==BOTH_DROP) {
                if (dash) {
                    /* Observed failure ordering. The owner is still live
                     * after the task and entity registrations disappear. */
                    wr32(FAILED_STAT,4);
                    wr8(PED+0x210,1);wr32(PED+0xa74,2);
                    wr32(BRAIN+0x44,0);
                    memset(GTA4_PTR(LIST),0,4+256*44);
                }
                cleanup_event();
            }
            flag=back==COUNT_ONLY;
            instances=back!=COUNT_ONLY && back!=BOTH_DROP;
            if (back==FAIL_STAT) {
                wr32(FAILED_STAT,4);
                wr8(SECOND+0x210,1);wr32(SECOND+0xa74,2);
            }
            if (back==REUSED_CAR) wr8(VEH_TAG+5,6);
            if (back==FOREIGN_CREW) register_item(2,(30<<8)|5,THREAD);
            if (back==BAD_STATS) wr32(FAILED_STAT,UINT32_MAX);
            if (back==EMPTY_DRIVER) {
                wr32(SEDAN+0xf50,0);
                wr32(SEDAN+0xf58,FIRST);
            }
            if (back==OWNER_CHANGE) wr32(MISSION_THREAD+4,444);
            if (back==MULTIPLE) {
                flag=1;
                instances=2;
                wr32(PHONE_THREAD+8,44);
            }
        }
    }
    float left=fold_drive_distance(car,destination);
    if (left>3.f) {
        velocity=dash ? 24 : 15;
        for (int i=0;i<3;i++) car[i]+=.1f*velocity*(destination[i]-car[i])/left;
        return;
    }
    if (!reached) reached=now_ms;
    velocity=0;
    memcpy(at,car,12);
    wr16(BRAIN+0x2ec,7);
    wr32(VEHICLE+0xf5c,0);
    if (back!=STILL_MARKED) wr8(BLIP+8,0);
    /* Terminating the thread, flag and objective without a pass must fail. */
    instances=0;
    if (now_ms-reached>=300) flag=0;
    if (now_ms-reached>=600) {
        if (back==FAILED) wr32(FAILED_STAT,4);
        else if (back!=NO_WIN) wr32(PASSED_STAT,2);
    }
}

static void delivery(void) {
    if (back && presses==4 && now_ms-selected>=5100) {returning();return;}
    const float goal[]={1271,101,36};
    if (scenario==MOVED_MARK && now_ms-tasks>=3500) wrf32(BLIP+0x30,1275);
    float left=fold_drive_distance(car,goal);
    if (left>3.f) {
        if (scenario==STUCK_LATE && now_ms-tasks>=5000) return;
        velocity=10;
        for (int i=0;i<3;i++) car[i]+=(goal[i]-car[i])/left;
        return;
    }
    if (!arrived) arrived=now_ms;
    if (warning && answered && now_ms-answered>=4000) {lookout(now_ms-answered);return;}
    if (phone) incoming();
    velocity=0;
    wr16(BRAIN+0x2ec,7);
    if (scenario==BAD_MARK) wr32(0x01b1f6f8+3*4,1);
    else if (scenario!=KEEP_MARK) wr8(BLIP+8,0);
    if (now_ms-arrived<3000 || scenario==NO_EXIT) return;
    wr32(VEHICLE+0xf5c,0);
    if (scenario==SEAT_ONLY || now_ms-arrived<3300) return;
    wr8(OTHER+0x26c,0);wr32(OTHER+0xb30,0);
    if (scenario==WRONG_EXIT) wr8(TAGS+2,9);
    memcpy(GTA4_PTR(RIDER_MATRIX+0x30),car,12);
    wrf32(RIDER_MATRIX+0x30,car[0]+2.f);
}

static void world(void) {
    /* The navigation endpoint and the ordinary simulation own movement.
     * Decode the final approach only from real Android XInput samples. */
    if (nav && !nav_done && scenario!=STUCK) {
        if (scenario==LOST_PROGRAM) wr32(SCRIPT,0);
        if (scenario==LOST_THREAD) wr32(TABLE+4,0);
        float *goal=nav_point;
        float k=fminf(1,.4f/fmaxf(.01f,fold_drive_distance(at,goal)));
        if ((nav==2 && path==PREVIOUS) ||
            (nav==2 && (path==PARTIAL || path==NO_MORE || path==TAKEN) && now_ms-assigned>5000) ||
            (path==LIMITED && nav>=2 && now_ms-assigned>5000) || (path==NO_MORE && nav>2)) {
            if (path==TAKEN) wr16(BRAIN+0x2ec,0xc);
        } else for (int i=0;i<3;i++) at[i]+=k*(goal[i]-at[i]);
        if (scenario==JUMP) memcpy(at,goal,sizeof(at));
        if (fold_drive_distance(at,goal)<.01f && goal[0]==825.6f && goal[1]==-255.2f) nav_done=now_ms;
    }
    gta4_xinput_state_t p={0};
    if (gta4_sdl_get_xinput_state(0,&p) && (p.thumb_lx || p.thumb_ly) &&
        !(turn && presses==4 && !departure)) {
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
    playing=cut_start && (scenario<RIDE || now_ms-cut_start<(fast ? 5000 : 2000));
    if (fast && cut_start) {
        if (!entered && p.buttons) {
            assert(p.buttons==GTA4_XINPUT_A && !tap && playing && now_ms-cut_start==1600);
            tap=now_ms;
            if (fast==SKIP_FOCUS) gta4_input_clear_injected();
        }
        if (tap && fast==ACKNOWLEDGE) {
            wr8(0x01c2576f,1);
            playing=0;
        }
    }
    if (scenario>=RIDE && entered) {
        if (now_ms==entered+1000) {
            wr32(VEHICLE+0xf50,PED);wr8(PED+0x26c,4);wr32(PED+0xb30,VEHICLE);
            wr16(BRAIN+0x2ec,7);
            objective(DEST_ICON,MISSION_THREAD);
        }
        if (now_ms==entered+3000 && scenario!=EMPTY) {
            wr32(VEHICLE+0xf5c,OTHER);wr8(OTHER+0x26c,4);wr32(OTHER+0xb30,VEHICLE);
        }
        if (tasks && scenario>=DROP) delivery();
        else if (tasks && scenario!=STOPPED) {
            velocity=10;
            car[0]+=1.f;
            if (scenario==LOST_GOAL && car[0]>=839) wr16(BLIP,3);
            if (scenario==LOST_RIDER) wr32(VEHICLE+0xf5c,0);
            if (scenario==PAD_DRIVE) gta4_input_clear_injected();
            if (scenario==REPLACED && car[0]>=839) wr32(BRAIN+0x44,0x41d000);
        }
    }
    cut=playing ? (scenario==FROZEN_CUT ? 100 : now_ms-cut_start+30) : 0;
    wr8(0x01b6923c,flag);wr32(0x01c2475c,playing);wrf32(0x01c25740,cut);
    wr32(MISSION_THREAD+12,instances ? 1 : 2);
    wr8(MISSION_THREAD+0x94,flag);
}

static void check_stop(void) {
    if (back==MULTIPLE) {
        assert(strstr(last,"edge=multiple flag=1 count=2") && strstr(last,"crew=unknown"));
        return;
    }
    if (back==OWNER_CHANGE) {
        assert(strstr(last,"edge=owner") && strstr(last,"state=-1 marked=-1") && strstr(last,"crew=unknown"));
        return;
    }
    const char *edge=back==COUNT_ONLY ? "edge=count flag=1 count=0 cut=0 state=2 marked=1" :
                     back==BOTH_DROP ? "edge=both flag=0 count=0 cut=0 state=2 marked=0" :
                     "edge=flag flag=0 count=1 cut=0 state=1 marked=0";
    unsigned long long ms, prev;
    unsigned frame, before;
    /* A longer approach can add one periodic sample per full second. */
    unsigned extra=line_drive || self_test ? (departure-selected-5100)/1000 : 0;
    assert(reports>=3 && reports<16+extra && strstr(last,edge));
    assert(sscanf(prior,"back2 observe ms=%llu frame=%u",&prev,&before)==2);
    assert(sscanf(last,"back2 observe ms=%llu frame=%u",&ms,&frame)==2);
    assert(ms==departure+3000-first && ms-prev==100 && frame==frames && frame==before+1);
    assert(strstr(prior,"edge=none flag=1 count=1 cut=0 state=1 marked=1"));
    assert(strstr(prior,"task=1 valid=63 owned=59 dead=0 drivers=20 passengers=40 crew=both "));
    assert(strstr(prior,dash ? "gap_dm=28 " : "gap_dm=120 "));
    assert(strstr(last,dash && back==BOTH_DROP ? "253=1 254=4 base254=3 delta=failed task=0" :
                       back==FAIL_STAT ? "253=1 254=4 base254=3 delta=failed task=1" :
                       back==BAD_STATS ? "253=1 254=-1 base254=3 delta=unknown task=1" :
                       "253=1 254=3 base254=3 delta=unknown task=1"));
    if (back==COUNT_ONLY || back==BOTH_DROP) assert(strstr(last,"owned=0") && strstr(last,"crew=unknown gap_dm=-1"));
    if (back==REUSED_CAR) assert(strstr(last,"valid=61") && strstr(last,"crew=unknown gap_dm=-1"));
    if (back==FOREIGN_CREW) assert(strstr(last,"owned=27") && strstr(last,"crew=unknown gap_dm=120"));
    if (back==FAIL_STAT) assert(strstr(last,"dead=32") && strstr(last,"crew=unknown"));
    if (back==EMPTY_DRIVER) assert(strstr(last,"drivers=4 passengers=56 crew=unknown"));
    if (back==BOTH_DROP) {
        assert(strstr(cleanup,"edge=cleanup flag=1 count=1 cut=-1 state=1 marked=1"));
        assert(strstr(cleanup,dash ? "delta=failed task=0 valid=63 owned=0 dead=4 " : "delta=unknown task=1"));
        assert(strstr(cleanup,dash ? "crew=unknown gap_dm=-1 no_brain=0" : "crew=both gap_dm=120 no_brain=0"));
    }
    if (back==FLAG_ONLY) assert(strstr(last,"dead=0 drivers=20 passengers=40 crew=both gap_dm=120"));
}

/* r4save05: a new frame 10 ms after the first RT sample. The rejected
 * position was not logged. Exercise an exact repeat and changes that
 * could round to the same printed speed, heading and path. */
static void brake_poll(unsigned ms, int advance) {
    now_ms+=ms;
    frames+=advance;
    fold_teleport_poll(&cpu,now_ms);
    assert(!departure && !memcmp(&cpu,&original,sizeof(cpu)) &&
           FS_RD32(&cpu,GTA4_TIB_OFF_LAST_ERROR)==88);
}

static void brake_repeat(void) {
    gta4_xinput_state_t p={0};
    assert(gta4_sdl_get_xinput_state(0,&p) && p.right_trigger==255 && velocity>=.5f);
    uint64_t packet=gta4_input_p1_serial();
    if (turn==BRAKE_FORWARD) car[1]-=.001f;
    if (turn==BRAKE_HEIGHT) car[2]+=.001f;
    if (turn==BRAKE_SPEED) velocity+=.001f;
    if (turn==BRAKE_AXIS) wrf32(MATRIX+0x10,sinf(bearing)+.0001f);
    brake_poll(10,1);
    if (turn>=BRAKE_REPEAT && turn<=BRAKE_AXIS) {
        assert(fold_trip.done);
        return;
    }
    assert(!fold_trip.done && gta4_sdl_get_xinput_state(0,&p) &&
           !p.thumb_lx && !p.left_trigger && !p.right_trigger && gta4_input_p1_serial()==packet+1);
    if (turn==WIDE_ARC) {
        /* A fresh low-speed sample can end braking without reapplying RT. */
        velocity=.4f;
        brake_poll(90,1);
        assert(!fold_trip.done && !story.held && gta4_sdl_get_xinput_state(0,&p) &&
               !p.left_trigger && !p.right_trigger);
        return;
    }
    if (turn==WAIT_FRAME || turn==WAIT_BUSY) {
        brake_poll(90,1);
        brake_poll(49,1);
        assert(!fold_trip.done && gta4_input_p1_serial()==packet+1);
        if (turn==WAIT_BUSY) wr32(0x025454dc,THREAD);
        brake_poll(1,turn==WAIT_BUSY);
        assert(fold_trip.done);
        wr32(0x025454dc,0);
        return;
    }
    if (turn==WAIT_F10) gta4_input_clear_injected();
    if (turn==WAIT_NOISE) car[1]=nextafterf(car[1],INFINITY);
    if (turn==WAIT_FORWARD) car[1]-=.001f;
    if (turn==ARC) {
        /* Still reversing on the next physics update, with both triggers up. */
        car[0]-=velocity*.034f*sinf(bearing);
        car[1]-=velocity*.034f*cosf(bearing);
    }
    brake_poll(24,1);
    if (turn==ARC) {
        assert(!fold_trip.done && gta4_sdl_get_xinput_state(0,&p) && !p.left_trigger &&
               p.right_trigger==255 && gta4_input_p1_serial()==packet+2);
    } else assert(fold_trip.done);
}

static void attempt(enum trial_story mode, const char *result) {
    scenario=mode;
    trial=PARK;
    fold_teleport_reset();
    wr32(0x025454dc,0);
    wr32(MISSION_THREAD+4,333);
    gta4_input_set_pad_connected(0,0);
    if (mode!=START && turn!=TURN_REPLACE) gta4_input_set_pad_connected(0,1);
    nav=cleared=frames=hidden=motion=cut_start=nav_done=0;
    bypasses=arrived=0;
    answered=tap=0;
    departure=reached=0;
    reverse_polls=brake_polls=neutral_polls=0;
    straight_polls=probes=0;
    self_hits=denied=0;
    reports=pending=won=calls=0;
    accepted=limited=missed=0;
    wr8(PED+0x210,0);wr32(PED+0xa74,0);
    *last=*prior=*cleanup=0;
    wr32(PASSED_STAT,1);wr32(FAILED_STAT,3);
    if (warning) {
        presses=selected=0;
        wr32(0x2246ef4,7);
        wr8(0x1afbff0+0x261,0);
        wr32(AUDIO+0x3ab0,0);
        wr32(SCRIPT_POOL+8,2);wr8(SLOT+1,1);
        wr32(SCRIPT+16,PHONE_SCRIPT);wr32(SCRIPT+20,1);
        wr32(SCRIPT+24,gta4_at_string_hash("spcellphonemain",0));
        wr32(PHONE_SCRIPT+4,45);wr16(PHONE_SCRIPT+0x18,1);
        wr32(PHONE_THREAD+4,334);wr32(PHONE_THREAD+8,45);wr32(PHONE_THREAD+12,2);
        wr32(TABLE+8,PHONE_THREAD);wr16(0x024daf08,3);
    }
    wr8(0x01c2576f,fast==STALE_SKIP);
    wr8(PED+0xd30,0xff);wr8(AUDIO+8,0);
    gta4_input_set_user_swap(phone==SWAPPED);
    yaw=90;
    walk=1;
    if (mode>=RIDE) depot();
    memcpy(at,home,sizeof(home));
    unlink("fold-drive.csv");unlink("fold-drive.result");
    FILE *f=fopen("fold-drive","w");
    assert(f && fputs(mode==APPROACH ? "near2" : turn ? turn_marker() : dash ? "dash2" : back ? "back2" : warning ? "warn2" : fast ? "fast2" : phone ? "pick2" : mode>=DROP ? "drop2" :
                      mode>=RIDE ? "ride2" : "call2",f)>=0 && !fclose(f));
    int repeat=(turn>=BRAKE_REPEAT && turn<=WAIT_BUSY) ||
               (self_test==STORY_STOP && (turn==ARC || turn==WIDE_ARC)) ||
               (self_test==STORY_WEST && turn==ARC);
    for (now_ms=300;now_ms<275000 && !fold_trip.done;now_ms+=100) {
        ++frames;
        world();
        if (turn==TURN_GAP && (straight_polls || reverse_polls)) {
            wr32(0x025454dc,THREAD);
            now_ms+=150; /* Busy script at exactly 250 ms. */
        }
        if (turn==BRAKE_GAP && brake_polls) {
            --frames;
            now_ms+=50; /* No new frame at exactly 150 ms. */
        }
        if (warning==UP_GAP && presses) now_ms+=500;
        if (fast==SKIP_GAP && tap) now_ms+=500;
        if (transition && cut_start) {
            unsigned elapsed=now_ms-cut_start;
            if (elapsed==1700 && transition!=ACTIVE) {
                cut=1630;
                wrf32(0x01c25740,cut);
            }
            /* Miss a poll interval that straddles the return of
             * player control. The first fresh poll must be read-only. */
            unsigned resume=transition==OVERLONG ? 6800 : 2700;
            if (elapsed>=1800 && elapsed<resume) continue;
            if (transition==FROZEN && elapsed>=resume) {
                playing=1;cut=1630;wr32(0x01c2475c,1);wrf32(0x01c25740,cut);
            }
            if (elapsed==resume) {
                if (transition!=NO_FRAMES) frames+=2*((resume-1700)/100);
                if (transition==NEW_OWNER) wr32(MISSION_THREAD+4,444);
                if (transition==INPUT) gta4_input_clear_injected();
                if (transition==RESUMED) {
                    playing=1;cut=2530;wr32(0x01c2475c,1);wrf32(0x01c25740,cut);
                }
            }
        }
        fold_teleport_poll(&cpu,now_ms);
        if (repeat && brake_polls && (turn!=WIDE_ARC || (velocity>=.5f && velocity<.95f))) {
            brake_repeat();
            repeat=0;
        }
        if (turn==TURN_GAP && (straight_polls || reverse_polls)) {
            assert(fold_trip.done && rd32(0x025454dc)==THREAD);
            wr32(0x025454dc,0);
        }
        if (turn==BRAKE_GAP && brake_polls) assert(fold_trip.done);
        assert(!memcmp(&cpu,&original,sizeof(cpu)) && FS_RD32(&cpu,GTA4_TIB_OFF_LAST_ERROR)==88);
        if (mode!=GAP && phone!=BUTTON_GAP) assert(!rd32(0x025454dc));
    }
    assert(!repeat && fold_trip.done && fd_state.dir<0 && access("fold-drive",F_OK));
    assert(bypasses==(path==LIMITED ? 4 : path==NO_MORE || path==PARTIAL ? 1 : 0));
    if (path==NO_MORE || path==TAKEN) assert(now_ms-first<21000);
    if (nav_done) assert(nav>=5 && nav<=14);
    else assert(nav==(path==LIMITED ? 6 : path==NO_MORE ? 3 :
                      path==TAKEN || path==UNSAFE || path==PREVIOUS ? 2 :
                      (mode!=PREEXISTING && mode!=NO_PROGRAM)));
    assert(!!tap==(fast && fast!=STALE_SKIP));
    if (transition>LOAD || fast>=STALE_SKIP) assert(!entered && !tasks && !cleared);
    else if (mode>=RIDE) {
        assert(!!entered==(mode!=FOREIGN && mode!=OTHER_CAR && mode!=ALIEN_CAR));
        assert(!!tasks==(mode==RIDE || mode>=STOPPED));
        if (back) {
            assert(!!departure==(turn<=WIDE_ARC && (back==BACK_OK || back>=LOST_CONTROL) &&
                                 (change<=ENTER_LINKED || change==SECOND_SWAP)));
            assert(cleared==(back==RIDER_GONE || back==WENT_DARK || back==MID_WIN || change==SECOND_SWAP));
        } else assert(cleared==(tasks && mode!=REPLACED && !arrived));
    } else assert(cleared==(mode==STUCK || mode==JUMP || path==NO_MORE || path==LIMITED || path==UNSAFE));
    gta4_xinput_state_t p={0};
    assert(gta4_sdl_get_xinput_state(0,&p)==(mode!=LOST_PAD && mode!=START && turn!=TURN_F10));
    assert(!p.thumb_lx && !p.thumb_ly && !p.buttons && !p.left_trigger && !p.right_trigger);
    assert(!!answered==(phone && phone!=NO_RING && phone!=PRECALL && fast<STALE_SKIP));
    char line[256];
    f=fopen("fold-drive.result","r");
    assert(f && fgets(line,sizeof(line),f) && !fclose(f));
    if (strncmp(result,line,strlen(result))) fprintf(stderr,"trial %d expected %s got %s",mode,result,line);
    assert(!strncmp(result,line,strlen(result)));
    if (!back) assert(!reports);
    if (dash && departure && back!=LOST_CONTROL) assert(accepted && limited && missed);
    if (!dash) assert(!accepted && !limited && !missed);
    if (back>=FLAG_ONLY) check_stop();
    if (back==NEW_TASK) assert(strstr(last,"task=0 "));
    if (back==BACK_OK && change<=ENTER_LINKED && turn<=WIDE_ARC) assert(pending && won);
    if (back==NO_WIN) assert(pending && !won);
    if (back==FAILED) assert(pending && !won && strstr(last,"delta=failed"));
    unsigned long observations=strtoul(line+strlen(result),NULL,10);
    if (mode>=RIDE) {
        printf("%s trial %d %s",turn ? turn_marker() : dash ? "dash2" : back ? "back2" : warning ? "warn2" : fast ? "fast2" : phone ? "pick2" : mode>=DROP ? "drop2" : "ride2",
               turn ? turn : back ? back : warning ? warning : fast ? fast : phone ? phone : mode,line);
        if (warning) assert(presses==(warning==TRAFFIC_ONLY || warning==EMPTY_SEATS || warning==CAR_JUMP ? 0 :
                                    warning==HUD_ONLY || warning==UP_GAP || warning==STALE_MENU ||
                                    warning==OTHER_TARGET || warning==SHADOWED || warning==SLOT_OVERFLOW ||
                                    warning==COMPOSITE || warning==SHORT_GLOBALS ? 1 :
                                    warning==OTHER_UI || warning==TWO_ROWS || warning==FOREIGN_NAME ||
                                    warning==WRONG_PAGE || warning==WRONG_LOCALE ? 3 : 4));
        if ((mode==RIDE && transition<=LOAD) || (mode==DROP && phone<=SWAPPED && fast<STALE_SKIP &&
            (warning<=WARN || warning==PHONE_BANK) && back<=BACK_OK && change<=ENTER_LINKED && turn<=WIDE_ARC)) {
            f=fopen("fold-drive.csv","r");
            unsigned n=0,m=0,a=0,left=0,gaps=0;
            unsigned ring=0,press=0,talk=0,end=0;
            unsigned taps=0,ack=0,ignored=0;
            unsigned stopped=0,up=0,select=0,dial=0,reply=0,waiting=0,rejoin=0;
            unsigned returning=0,moved=0,depot=0;
            assert(f && fgets(line,sizeof(line),f));
            while (fgets(line,sizeof(line),f)) {
                ++n;
                taps+=!strncmp(line,"skip-a,",7);
                ack+=!strncmp(line,"skip-ok,",8);
                ignored+=!strncmp(line,"skip-unconfirmed,",17);
                if (!strncmp(line,"load-gap,",9)) {
                    assert(strstr(line,",,,,-1,1,1,0,0,0\n"));
                    ++gaps;
                }
                if (!strncmp(line,"moved,",6)) m=n;
                if (!strncmp(line,"arrive,",7)) a=n;
                if (!strncmp(line,"onfoot,",7)) left=n;
                if (!strncmp(line,"ring,",5)) ring=n;
                if (!strncmp(line,"answer,",7)) press=n;
                if (!strncmp(line,"talk,",5)) talk=n;
                if (!strncmp(line,"ended,",6)) end=n;
                if (!strncmp(line,"parked,",7)) stopped=n;
                if (!strncmp(line,"phone-up,",9)) up=n;
                if (!strncmp(line,"select,",7)) select=n;
                if (!strncmp(line,"dial,",5)) dial=n;
                if (!strncmp(line,"reply,",6)) reply=n;
                if (!strncmp(line,"wait-return,",12)) waiting=n;
                if (!strncmp(line,"return,",7)) rejoin=n;
                if (!strncmp(line,"back,",5)) returning=n;
                if (!strncmp(line,"driving-back,",13)) moved=n;
                if (!strncmp(line,"depot,",6)) depot=n;
            }
            assert(!fclose(f) && m && n==observations && gaps==(transition==LOAD));
            assert(taps==!!fast && ack==(fast==ACKNOWLEDGE) && ignored==(fast==IGNORED_SKIP));
            if (fast==IGNORED_SKIP) assert(entered-cut_start>=5000);
            if (fast==ACKNOWLEDGE) assert(entered>tap && entered-cut_start<5000);
            if (mode==RIDE) assert(m==n && car[0]==840 && !a && !left);
            else if (phone) {
                assert(m<a && a<left && left<ring && ring<press && press<talk && talk<end && now_ms-answered>=3600);
                if (warning) {
                    assert(end<stopped && stopped<up && up<select && select<dial &&
                           dial<reply && reply<waiting && waiting<rejoin);
                    if (back) assert(rejoin<returning && returning<moved && moved<depot && depot==n &&
                                     reached && now_ms-reached>=1800);
                    else assert(rejoin==n && rd32(VEHICLE+0xf5c)==actor());
                }
                else assert(end==n && !up);
            }
            else assert(m<a && a<left && left==n && arrived && now_ms-arrived>=3600);
        }
    }
    if ((mode==APPROACH || mode==START) && (path==FULL || path==PARTIAL)) {
        assert((mode==APPROACH && !motion) || (motion>=20 && cut>=1000));
        printf("%s %s",mode==APPROACH ? "near2" : "call2",line);
        f=fopen("fold-drive.csv","r");
        unsigned rows=0;
        int intro=0, renew=0;
        assert(f && fgets(line,sizeof(line),f));
        while(fgets(line,sizeof(line),f)) {
            ++rows;intro+=!strncmp(line,"intro,",6);renew+=!strncmp(line,"renew,",6);
        }
        assert(renew==bypasses);
        assert(!fclose(f) && rows>600 && (mode==APPROACH ? !intro : intro>=11 && rows==observations));
    }
}

static void witness(unsigned test, const char *result) {
    fold_teleport_reset();
    cold=test;
    gta4_input_set_pad_connected(0,0);
    nav=entered=tasks=cleared=arrived=flag=playing=0;
    instances=test==ACTIVE_ROMAN;
    wr32(MISSION_THREAD+12,instances ? 1 : 2);
    wr8(0x01b6923c,0);wr32(0x01c2475c,0);
    wr32(PASSED_STAT,test==FIRST_SLOT ? 1 : 2);wr32(FAILED_STAT,3);
    unlink("fold-drive.csv");unlink("fold-drive.result");
    FILE *f=fopen("fold-drive","w");
    assert(f && fputs("stat2",f)>=0 && !fclose(f));
    for (now_ms=300;now_ms<3000 && !fold_trip.done;now_ms+=100) {
        if (test==STAT_CHANGE && now_ms==1000) wr32(FAILED_STAT,4);
        ++frames;
        fold_teleport_poll(&cpu,now_ms);
        assert(!gta4_sdl_is_gamepad_connected(0) && !nav && !entered && !tasks && !cleared);
        assert(!memcmp(&cpu,&original,sizeof(cpu)) && !rd32(0x025454dc));
    }
    char line[256];
    f=fopen("fold-drive.result","r");
    assert(fold_trip.done && f && fgets(line,sizeof(line),f) && !fclose(f));
    printf("stat2 trial %u %s",test,line);
    assert(!strcmp(result,line));
    if (test==COLD) {
        f=fopen("fold-drive.csv","r");
        assert(f && fgets(line,sizeof(line),f));
        unsigned rows=0;
        while (fgets(line,sizeof(line),f)) {
            assert(!strncmp(line,"stats,",6) && strstr(line,",,,,1,0,0,0,0,0\n"));
            ++rows;
        }
        assert(!fclose(f) && rows==11);
    }
    cold=0;
}

/* Drive a synthetic walk from the external XInput sample. No task, save or
 * real profile. A camera change alone and an externally moved actor both fail. */
static void on_foot(unsigned test, const char *expected) {
    fold_teleport_reset();
    foot=test;
    nav=entered=tasks=cleared=arrived=flag=instances=playing=outside=0;
    cold=COLD;
    wr32(MISSION_THREAD+12,2);wr8(0x01b6923c,0);wr32(0x01c2475c,0);
    wr16(BRAIN+0x2ec,7);wr8(BRAIN+0x2ee,7);
    wr32(PASSED_STAT,2);wr32(FAILED_STAT,test==FOOT_FAIL_COUNT);
    gta4_input_set_pad_connected(0,0);
    memcpy(at,home,sizeof(home));
    unlink("fold-drive.csv");unlink("fold-drive.result");
    FILE *f=fopen("fold-drive","w");
    assert(f && fputs("foot2",f)>=0 && !fclose(f));
    const float street[]={898,-493,15.3f};
    unsigned steps=0;
    now_ms=300;
    for (unsigned n=0;n<480 && !fold_trip.done;n++,now_ms+=100) {
        ++frames;
        if (n==(test==FOOT_EARLY ? 5 : 12) && test!=FOOT_WAIT && test!=FOOT_DRAG)
            gta4_input_inject_pad_motion(0,(const float[6]){0,-1},0,0,-1);
        if (n==(test==FOOT_COAST ? 18 : 53) && test!=FOOT_NO_STOP && test!=FOOT_WAIT && test!=FOOT_DRAG)
            gta4_input_inject_pad_motion(0,(const float[6]){0},0,0,-1);
        if (n==32) {
            if (test==FOOT_BUTTON) gta4_input_inject_pad_button(0,0,1);
            if (test==FOOT_DISCONNECT) gta4_input_set_pad_connected(0,0);
            if (test==FOOT_TASK) {wr16(BRAIN+0x2ec,0x1b);wr8(BRAIN+0x2ee,1);}
            if (test==FOOT_OTHER_TASK) {wr16(BRAIN+0x2ec,0xc);wr8(BRAIN+0x2ee,1);}
            if (test==FOOT_GAP) now_ms+=400;
            if (test==FOOT_EXIT) shutdown_started=1;
        }
        if (n==60) {
            if (test==FOOT_STAT) wr32(FAILED_STAT,1);
            if (test==FOOT_CONTROL) cold=NO_CONTROL;
            if (test==FOOT_MISSION) {flag=1;wr8(0x01b6923c,1);}
        }
        gta4_xinput_state_t pad={0};
        int connected=gta4_sdl_get_xinput_state(0,&pad);
        uint64_t serial=gta4_input_p1_serial();
        if (n>12 && (pad.thumb_ly || test==FOOT_DRAG || test==FOOT_COAST) && steps<40) {
            if (test!=FOOT_DOOR || steps<5) ++steps;
            if (test==FOOT_JUMP) steps=40;
            for (int i=0;i<3;i++) at[i]=home[i]+(street[i]-home[i])*steps/40.f;
            outside=test==FOOT_DOOR || (test!=FOOT_INSIDE && steps>=25);
        }
        if (test==FOOT_SLIDE && n>=53 && at[0]<street[0]+2.f) at[0]+=.05f;
        if (test==FOOT_LATE_CAMERA) outside=n>=53;
        fold_teleport_poll(&cpu,now_ms);
        assert(!nav && !entered && !tasks && !cleared && !story.held && !story.added);
        assert(gta4_input_p1_serial()==serial && gta4_sdl_is_gamepad_connected(0)==connected);
        assert(!memcmp(&cpu,&original,sizeof(cpu)) && !rd32(0x025454dc));
    }
    char line[256];
    f=fopen("fold-drive.result","r");
    assert(fold_trip.done && f && fgets(line,sizeof(line),f) && !fclose(f));
    if (strcmp(line,expected)) fprintf(stderr,"foot2 %u expected %s got %s",test,expected,line);
    assert(!strcmp(line,expected));
    printf("foot2 trial %u %s",test,line);
    if (test==FOOT_OK) {
        f=fopen("fold-drive.csv","r");
        assert(f && fgets(line,sizeof(line),f));
        unsigned n=0;
        while (fgets(line,sizeof(line),f)) {
            ++n;
            const char *phase=n<11 ? "foot-home," : n==11 ? "foot-ready," :
                              n<37 ? "foot-in," : n<53 ? "foot-out," : "foot-stop,";
            assert(!strncmp(line,phase,strlen(phase)));
            assert(strstr(line,n>=12 && n<53 ? ",1,0,0,0,0,32767\n" : ",1,0,0,0,0,0\n"));
        }
        assert(!fclose(f) && n==63);
    }
    shutdown_started=foot=outside=cold=0;
    gta4_input_set_pad_connected(0,0);
}

#ifdef GTA4_WALK_P1
#include "lab_walk.h"
#endif

static void reject(void) {
    const char *markers[]={"call2","back2","dash2","turn2","line2","self2","stop2","west2","foot2","walk2","idle2"};
    for (unsigned i=0;i<sizeof(markers)/sizeof(*markers);i++) {
        FILE *f=fopen("fold-drive","w");
        assert(f && fputs(markers[i],f)>=0 && !fclose(f));
        int dir=open(".",O_RDONLY|O_DIRECTORY);
        assert(dir>=0 && !fold_drive_open(dir,0) && !access("fold-drive",F_OK) && !close(dir));
        assert(!unlink("fold-drive"));
    }
}

int main(void) {
    drive_tests();
    unlink("fold-drive.csv");unlink("fold-drive.result");
    visitor=original_visit;
    reject();
    slot4=original_cleanup;
    fold_chase_install();
    assert(slot4==original_cleanup);
    assert(!mkdir("com.gta4recomp.fold8.lab3",0700) && !chdir("com.gta4recomp.fold8.lab3"));
    assert(!mkdir("files",0700) && !chdir("files"));
    char cwd[4096];
    assert(getcwd(cwd,sizeof(cwd)) && !setenv("GTA4_FOLD_FILES",cwd,1));
#ifndef GTA4_WALK_P1
    assert(!fold_story_marker(AT_FDCWD,"walk2") && !fold_story_marker(AT_FDCWD,"idle2"));
#endif
    assert(visitor==original_visit);
    slot4=NULL;fold_chase_install();assert(!slot4);
    slot4=original_cleanup;fold_chase_install();fold_chase_install();
    assert(slot4==fold_chase_cleanup && visitor==fold_area_visit);
    FILE *f=fopen("fold-drive.result","w");assert(f && !fclose(f));
    reject();
    wr32(0x0200f594,SCRIPT_POOL);wr32(SCRIPT_POOL,SCRIPT);wr32(SCRIPT_POOL+4,SLOT);
    wr32(SCRIPT_POOL+8,1);wr32(SCRIPT_POOL+12,16);wr32(SCRIPT,PROGRAM);wr32(SCRIPT+4,1);
    wr32(PROGRAM+4,44);wr16(PROGRAM+0x18,1);
    wr32(PED+0x224,BRAIN);wr16(BRAIN+0x2ec,0x1b);wr8(BRAIN+0x2ee,1);
    wr32(0x01c25cd8,PED_MODEL);
    wr32(INFO+0x4e8,2);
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
    path=UNSAFE;
    attempt(APPROACH,"FAIL story-pavement\n");
    path=PREVIOUS;
    attempt(APPROACH,"FAIL story-target\n");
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
    assert(!gta4_mem_commit(0x410000,0x10000,GTA4_PROT_RW));
    path=PARTIAL;
    attempt(RIDE,"OK Roman2 ride ");
    path=FULL;
    attempt(RIDE,"OK Roman2 ride ");
    attempt(FOREIGN,"FAIL cab-unmarked\n");
    attempt(OTHER_CAR,"FAIL cab-car\n");
    attempt(ALIEN_CAR,"FAIL cab-car-owner\n");
    attempt(EMPTY,"FAIL cab-not-seated\n");
    attempt(OTHER_PED,"FAIL cab-passenger\n");
    attempt(ALIEN_PED,"FAIL cab-rider-owner\n");
    attempt(STOPPED,"FAIL cab-stalled\n");
    attempt(LOST_GOAL,"FAIL cab-goal-lost\n");
    attempt(LOST_RIDER,"FAIL cab-lost\n");
    attempt(PAD_DRIVE,"FAIL story-pad-change\n");
    attempt(REPLACED,"FAIL cab-task\n");
    attempt(DROP,"OK Roman2 drop ");
    attempt(NO_EXIT,"FAIL cab-no-exit\n");
    attempt(SEAT_ONLY,"FAIL cab-no-exit\n");
    attempt(WRONG_EXIT,"FAIL cab-rider\n");
    attempt(KEEP_MARK,"FAIL cab-no-exit\n");
    attempt(MOVED_MARK,"FAIL cab-goal-changed\n");
    attempt(STUCK_LATE,"FAIL cab-stalled\n");
    attempt(BAD_MARK,"FAIL cab-goal-state\n");
    transition=LOAD;attempt(RIDE,"OK Roman2 ride ");
    transition=ACTIVE;attempt(RIDE,"FAIL story-gap\n");
    transition=NO_FRAMES;attempt(RIDE,"FAIL story-gap\n");
    transition=OVERLONG;attempt(RIDE,"FAIL story-gap\n");
    transition=RESUMED;attempt(RIDE,"FAIL story-gap\n");
    transition=NEW_OWNER;attempt(RIDE,"FAIL cab-thread\n");
    transition=INPUT;attempt(RIDE,"FAIL story-pad-change\n");
    transition=FROZEN;attempt(RIDE,"FAIL story-gap\n");
    transition=NORMAL;
    phone=PICK;attempt(DROP,"OK Roman2 call ");
    phone=SWAPPED;attempt(DROP,"OK Roman2 call ");
    phone=NO_RING;attempt(DROP,"FAIL phone-no-ring\n");
    phone=PRECALL;attempt(DROP,"FAIL phone-early\n");
    phone=IGNORED;attempt(DROP,"FAIL phone-unanswered\n");
    phone=OTHER_CALLER;attempt(DROP,"FAIL phone-speaker\n");
    phone=CUT_SHORT;attempt(DROP,"FAIL phone-short\n");
    phone=LOST_LINE;attempt(DROP,"FAIL phone-line-gap\n");
    phone=FOCUS;attempt(DROP,"FAIL story-pad-change\n");
    phone=BUTTON_GAP;attempt(DROP,"FAIL story-gap\n");
    phone=SWAPPED;
    fast=ACKNOWLEDGE;attempt(DROP,"OK Roman2 call ");
    fast=IGNORED_SKIP;attempt(DROP,"OK Roman2 call ");
    fast=STALE_SKIP;attempt(DROP,"FAIL skip-window\n");
    fast=SKIP_GAP;attempt(DROP,"FAIL story-gap\n");
    fast=SKIP_FOCUS;attempt(DROP,"FAIL story-pad-change\n");
    assert(!gta4_mem_commit(0x420000,0x10000,GTA4_PROT_RW));
    fast=ACKNOWLEDGE;phone=PICK;
    warning=WARN;attempt(DROP,"OK Roman2 return ");
    phone=SWAPPED;fast=IGNORED_SKIP;attempt(DROP,"OK Roman2 return ");
    warning=TRAFFIC_ONLY;attempt(DROP,"FAIL warn-no-car\n");
    warning=EMPTY_SEATS;attempt(DROP,"FAIL warn-no-exit\n");
    warning=OTHER_UI;attempt(DROP,"FAIL warn-no-roman\n");
    warning=HUD_ONLY;attempt(DROP,"FAIL warn-no-menu\n");
    warning=NO_TONE;attempt(DROP,"FAIL warn-overlap\n");
    warning=RING_AGAIN;attempt(DROP,"FAIL warn-overlap\n");
    warning=OTHER_VOICE;attempt(DROP,"FAIL phone-speaker\n");
    warning=NO_RETURN;attempt(DROP,"FAIL warn-no-return\n");
    warning=UP_GAP;attempt(DROP,"FAIL story-gap\n");
    warning=TWO_ROWS;attempt(DROP,"FAIL warn-contacts\n");
    warning=STALE_MENU;attempt(DROP,"FAIL warn-no-menu\n");
    warning=CAR_JUMP;attempt(DROP,"FAIL warn-jump\n");
    warning=PHONE_BANK;attempt(DROP,"OK Roman2 return ");
    warning=OTHER_TARGET;attempt(DROP,"FAIL warn-no-menu\n");
    warning=SHADOWED;attempt(DROP,"FAIL warn-no-menu\n");
    warning=SLOT_OVERFLOW;attempt(DROP,"FAIL warn-no-menu\n");
    warning=FOREIGN_NAME;attempt(DROP,"FAIL warn-no-roman\n");
    warning=COMPOSITE;attempt(DROP,"FAIL warn-no-menu\n");
    warning=SHORT_GLOBALS;attempt(DROP,"FAIL warn-no-menu\n");
    warning=WRONG_PAGE;attempt(DROP,"FAIL warn-no-roman\n");
    warning=WRONG_LOCALE;attempt(DROP,"FAIL warn-no-roman\n");
    warning=PHONE_BANK;fast=ACKNOWLEDGE;phone=PICK;
    back=BACK_OK;attempt(DROP,"OK Roman2 passed 253=2 254=3 ");
    warning=WARN;attempt(DROP,"OK Roman2 passed 253=2 254=3 ");
    change=RECYCLED;attempt(DROP,"OK Roman2 passed 253=2 254=3 ");
    change=RECREATED;attempt(DROP,"OK Roman2 passed 253=2 254=3 ");
    change=ENTERING;attempt(DROP,"OK Roman2 passed 253=2 254=3 ");
    change=ENTER_LINKED;attempt(DROP,"OK Roman2 passed 253=2 254=3 ");
    change=OLD_LIVE;attempt(DROP,"FAIL cab-swap\n");
    change=TWO_ROMANS;attempt(DROP,"FAIL cab-swap\n");
    change=NO_WALK;attempt(DROP,"FAIL cab-swap\n");
    change=NO_HANDOFF;attempt(DROP,"FAIL cab-swap\n");
    change=FOREIGN_RETURN;attempt(DROP,"FAIL cab-rider-owner\n");
    change=STAYS_LOCKED;attempt(DROP,"FAIL warn-no-return\n");
    change=SECOND_SWAP;attempt(DROP,"FAIL cab-swap\n");
    change=OFFSITE;attempt(DROP,"FAIL cab-swap\n");
    change=IN_VEHICLE;attempt(DROP,"FAIL cab-swap\n");
    change=FOREIGN_LINK;attempt(DROP,"FAIL cab-swap\n");
    change=ALREADY_SEATED;attempt(DROP,"FAIL cab-swap\n");
    change=NEW_AT_SEAT;attempt(DROP,"FAIL cab-swap\n");
    change=CHANGED_CAB;attempt(DROP,"FAIL cab-car\n");
    change=SAME;
    back=HIDDEN;attempt(DROP,"FAIL back-no-goal\n");
    back=WRONG_OWNER;attempt(DROP,"FAIL back-no-goal\n");
    back=FAR_AWAY;attempt(DROP,"FAIL back-destination\n");
    back=EARLY_WIN;attempt(DROP,"FAIL back-early\n");
    back=LOST_CONTROL;attempt(DROP,"FAIL back-control\n");
    back=RIDER_GONE;attempt(DROP,"FAIL back-rider\n");
    back=NEW_TASK;attempt(DROP,"FAIL cab-task\n");
    back=WENT_DARK;attempt(DROP,"FAIL cab-goal-lost\n");
    back=MID_WIN;attempt(DROP,"FAIL back-early\n");
    back=NO_WIN;attempt(DROP,"FAIL back-no-pass\n");
    back=FAILED;attempt(DROP,"FAIL stats-changed\n");
    back=STILL_MARKED;attempt(DROP,"FAIL back-no-pass\n");
    for (back=FLAG_ONLY;back<=MULTIPLE;back++) {
        wr8(SECOND+0x210,0);wr32(SECOND+0xa74,0);
        attempt(DROP,back==OWNER_CHANGE ? "FAIL cab-thread\n" :
                     back==MULTIPLE ? "FAIL story-unexpected\n" : "FAIL cab-script\n");
    }
    wr32(PHONE_THREAD+8,45);
    dash=1;
    back=BACK_OK;change=ENTER_LINKED;attempt(DROP,"OK Roman2 passed 253=2 254=3 ");
    change=OLD_LIVE;attempt(DROP,"FAIL cab-swap\n");
    change=SAME;
    back=WRONG_OWNER;attempt(DROP,"FAIL back-no-goal\n");
    back=EARLY_WIN;attempt(DROP,"FAIL back-early\n");
    back=NEW_TASK;attempt(DROP,"FAIL cab-task\n");
    back=FAILED;attempt(DROP,"FAIL stats-changed\n");
    back=NO_WIN;attempt(DROP,"FAIL back-no-pass\n");
    back=BOTH_DROP;attempt(DROP,"FAIL cab-script\n");
    turn=ARC;attempt(DROP,"FAIL cab-script\n");
    back=NO_WIN;attempt(DROP,"FAIL back-no-pass\n");
    back=FAILED;attempt(DROP,"FAIL stats-changed\n");
    back=BACK_OK;change=ENTER_LINKED;attempt(DROP,"OK Roman2 passed 253=2 254=3 ");
    change=SAME;
    turn=WIDE_ARC;attempt(DROP,"OK Roman2 passed 253=2 254=3 ");
    turn=WRONG_WAY;attempt(DROP,"FAIL turn-start\n");
    turn=NO_AXIS;attempt(DROP,"FAIL turn-axis\n");
    turn=OBSTACLE;attempt(DROP,"FAIL turn-blocked\n");
    turn=FORWARD;attempt(DROP,"FAIL turn-motion\n");
    turn=NO_TURN;attempt(DROP,"FAIL turn-motion\n");
    turn=JAM;attempt(DROP,"FAIL turn-motion\n");
    turn=DRIFT;attempt(DROP,"FAIL turn-stop\n");
    turn=TURN_FOCUS;attempt(DROP,"FAIL story-pad-change\n");
    turn=TURN_GAP;attempt(DROP,"FAIL story-gap\n");
    turn=TURN_TASK;attempt(DROP,"FAIL back-busy\n");
    turn=TURN_RIDER;attempt(DROP,"FAIL back-rider\n");
    turn=TURN_GOAL;attempt(DROP,"FAIL back-changed\n");
    turn=TURN_EARLY;attempt(DROP,"FAIL back-early\n");
    turn=BRAKE_GAP;attempt(DROP,"FAIL story-gap\n");
    turn=BRAKE_CONTROL;attempt(DROP,"FAIL back-control\n");
    turn=TURN_F10;attempt(DROP,"FAIL story-pad-change\n");
    turn=TURN_REPLACE;attempt(DROP,"FAIL story-pad-change\n");
    turn=TURN_SHUTDOWN;attempt(DROP,"FAIL turn-exit\n");
    shutdown_started=0;
    turn=BRAKE_F10;attempt(DROP,"FAIL story-pad-change\n");
    turn=OLD_ARC_BLOCKED;attempt(DROP,"FAIL turn-blocked\n");
    line_drive=1;
    turn=ARC;change=ENTER_LINKED;attempt(DROP,"OK Roman2 passed 253=2 254=3 ");
    change=SAME;
    turn=WIDE_ARC;attempt(DROP,"OK Roman2 passed 253=2 254=3 ");
    turn=WRONG_WAY;attempt(DROP,"FAIL line-axis\n");
    turn=OBSTACLE;attempt(DROP,"FAIL turn-blocked\n");
    assert(straight_polls==2 && !reverse_polls);
    turn=NEW_ARC_BLOCKED;attempt(DROP,"FAIL turn-blocked\n");
    assert(straight_polls && reverse_polls==2);
    turn=LINE_DRIFT;attempt(DROP,"FAIL line-axis\n");
    turn=LONG_ARC;attempt(DROP,"FAIL turn-motion\n");
    turn=TURN_FOCUS;attempt(DROP,"FAIL story-pad-change\n");
    turn=TURN_GAP;attempt(DROP,"FAIL story-gap\n");
    turn=BRAKE_CONTROL;attempt(DROP,"FAIL back-control\n");
    turn=TURN_REPLACE;attempt(DROP,"FAIL story-pad-change\n");
    turn=BRAKE_F10;attempt(DROP,"FAIL story-pad-change\n");
    turn=TURN_TASK;attempt(DROP,"FAIL back-busy\n");
    turn=TURN_EARLY;attempt(DROP,"FAIL back-early\n");
    turn=ARC;
    back=BOTH_DROP;attempt(DROP,"FAIL cab-script\n");
    back=NO_WIN;attempt(DROP,"FAIL back-no-pass\n");
    back=FAILED;attempt(DROP,"FAIL stats-changed\n");
    line_drive=0;
    self_test=STORY_SELF;
    back=BACK_OK;
    change=ENTER_LINKED;
    turn=ARC;attempt(DROP,"OK Roman2 passed 253=2 254=3 ");
    change=SAME;
    for (turn=AREA_OTHER;turn<=AREA_INCONSISTENT;turn++) {
        attempt(DROP,"FAIL turn-blocked\n");
        assert(!self_hits && denied==1);
        wr32(TABLE+4,MISSION_THREAD);
    }
    turn=ARC;
    back=BOTH_DROP;attempt(DROP,"FAIL cab-script\n");
    back=FAILED;attempt(DROP,"FAIL stats-changed\n");
    back=NO_WIN;attempt(DROP,"FAIL back-no-pass\n");
    back=BACK_OK;
    turn=BRAKE_REPEAT;attempt(DROP,"FAIL turn-motion\n");
    self_test=STORY_STOP;
    turn=ARC;attempt(DROP,"OK Roman2 passed 253=2 254=3 ");
    turn=WIDE_ARC;attempt(DROP,"OK Roman2 passed 253=2 254=3 ");
    for (turn=BRAKE_FORWARD;turn<=WAIT_FORWARD;turn++) attempt(DROP,"FAIL turn-motion\n");
    turn=WAIT_F10;attempt(DROP,"FAIL story-pad-change\n");
    turn=WAIT_CONTROL;attempt(DROP,"FAIL back-control\n");
    turn=WAIT_FRAME;attempt(DROP,"FAIL story-gap\n");
    turn=WAIT_BUSY;attempt(DROP,"FAIL story-gap\n");
    turn=BRAKE_F10;attempt(DROP,"FAIL story-pad-change\n");
    turn=BRAKE_GAP;attempt(DROP,"FAIL story-gap\n");
    turn=AREA_OTHER;attempt(DROP,"FAIL turn-blocked\n");
    turn=AREA_TWO;attempt(DROP,"FAIL turn-blocked\n");
    turn=AREA_MISS;attempt(DROP,"FAIL turn-blocked\n");
    turn=AREA_SKIP_SECOND;attempt(DROP,"FAIL turn-blocked\n");
    turn=ARC;
    back=BOTH_DROP;attempt(DROP,"FAIL cab-script\n");
    back=FAILED;attempt(DROP,"FAIL stats-changed\n");
    back=NO_WIN;attempt(DROP,"FAIL back-no-pass\n");
    self_test=STORY_WEST;
    back=BACK_OK;
    turn=ARC;attempt(DROP,"OK Roman2 passed 253=2 254=3 ");
    turn=WIDE_ARC;attempt(DROP,"OK Roman2 passed 253=2 254=3 ");
    turn=LONG_ARC;attempt(DROP,"FAIL turn-motion\n");
    for (turn=WEST_OTHER;turn<=WEST_TWO;turn++) {
        attempt(DROP,"FAIL turn-blocked\n");
        assert(self_hits && denied==1 && !brake_polls);
    }
    turn=WEST_DRIFT;attempt(DROP,"FAIL turn-stop\n");
    turn=AREA_MISS;attempt(DROP,"FAIL turn-blocked\n");
    turn=TURN_GOAL;attempt(DROP,"FAIL back-changed\n");
    turn=BRAKE_F10;attempt(DROP,"FAIL story-pad-change\n");
    turn=WAIT_BUSY;attempt(DROP,"FAIL story-gap\n");
    turn=WIDE_ARC;
    back=BOTH_DROP;attempt(DROP,"FAIL cab-script\n");
    back=FAILED;attempt(DROP,"FAIL stats-changed\n");
    back=NO_WIN;attempt(DROP,"FAIL back-no-pass\n");
    self_test=0;
    turn=STRAIGHT;
    dash=0;
    back=BACK_OK;attempt(DROP,"OK Roman2 passed 253=2 254=3 ");
#ifdef PROBE_STORY
    check_life();
#endif
    back=ORIGINAL;
    fast=WATCH;
    phone=NONE;
    warning=ORDINARY;
    witness(COLD,"OK Roman2 stats 253=2 254=3 11\n");
    witness(FIRST_SLOT,"FAIL stats-changed\n");
    witness(STAT_CHANGE,"FAIL stats-changed\n");
    witness(ACTIVE_ROMAN,"FAIL stats-world\n");
    witness(NO_CONTROL,"FAIL stats-control\n");
    witness(DEAD,"FAIL stats-player\n");
    on_foot(FOOT_OK,"OK Roman2 street 253=2 254=0 63\n");
    on_foot(FOOT_WAIT,"FAIL foot-timeout\n");
    on_foot(FOOT_EARLY,"FAIL foot-early\n");
    on_foot(FOOT_DRAG,"FAIL foot-origin\n");
    on_foot(FOOT_INSIDE,"FAIL foot-timeout\n");
    on_foot(FOOT_JUMP,"FAIL story-jump\n");
    on_foot(FOOT_BUTTON,"FAIL foot-pad\n");
    on_foot(FOOT_DISCONNECT,"FAIL foot-pad\n");
    on_foot(FOOT_FAIL_COUNT,"FAIL foot-state\n");
    on_foot(FOOT_STAT,"FAIL stats-changed\n");
    on_foot(FOOT_TASK,"FAIL foot-state\n");
    on_foot(FOOT_CONTROL,"FAIL stats-control\n");
    on_foot(FOOT_GAP,"FAIL story-gap\n");
    on_foot(FOOT_DOOR,"FAIL foot-timeout\n");
    on_foot(FOOT_EXIT,"FAIL foot-pad\n");
    on_foot(FOOT_NO_STOP,"FAIL foot-timeout\n");
    on_foot(FOOT_MISSION,"FAIL stats-world\n");
    on_foot(FOOT_COAST,"FAIL foot-drift\n");
    on_foot(FOOT_OTHER_TASK,"FAIL foot-state\n");
    on_foot(FOOT_SLIDE,"FAIL foot-drift\n");
    on_foot(FOOT_LATE_CAMERA,"FAIL foot-timeout\n");
#ifdef GTA4_WALK_P1
    walk_tests();
#endif
    attempt(LOST_PROGRAM,"FAIL story-program\n");
    attempt(NO_PROGRAM,"FAIL story-program\n");
}
