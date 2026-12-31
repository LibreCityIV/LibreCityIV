#pragma once
/* One unmodified base IV mission entrance. No script launch or checkpoint.
 * The current player walks to the east side of the depot on IV's navmesh.
 * Only near2 withholds P1 for the last few metres. Taxi trials
 * continue past the observed intro. Replays from fast2 request a normal P1
 * skip. stat2 only samples a loaded game, without connecting a controller. */
#include "../input/sdl_rp6_input.h"

enum fold_story_native {
    FD_STORY_NAV = 0x015498C0, /* 1B31390E */
    FD_STORY_PAVEMENT = 0x0152AB10, /* 5D877285 */
    FD_STORY_TASK = 0x01548C60, /* 74C14D31 */
    FD_STORY_INSTANCES = 0x01545FD0, /* 5A1C52C7 */
    FD_STORY_CUT_DONE = 0x0151AB30, /* 4ECE1AD2 */
    FD_STORY_CUT_MS = 0x0151AB20, /* 7DF26C8C */
    FD_STORY_SKIPPED = 0x0151AC50, /* 18F01E80 */
    FD_STORY_PHONE = 0x0135BE20, /* 698F6172 */
    FD_STORY_PHONE_RENDER = 0x00F772C0, /* 5E7B3816 */
    FD_STORY_LINE = 0x0135BBE0, /* 0DE30821 */
    FD_STORY_STAT = 0x01546380, /* 48994D58 */
};
enum { STORY_NEAR=1, STORY_CALL, STORY_RIDE, STORY_DROP, STORY_PICK, STORY_FAST, STORY_WARN,
       STORY_BACK, STORY_STAT, STORY_DASH, STORY_TURN, STORY_LINE, STORY_SELF, STORY_STOP,
       STORY_WEST, STORY_FOOT, STORY_WALK, STORY_IDLE };
static int fold_story_walking(void) {
    return fd_state.story==STORY_WALK || fd_state.story==STORY_IDLE;
}
static int fold_story_on_foot(void) {
    return fd_state.story==STORY_FOOT || fold_story_walking();
}
#ifdef GTA4_WALK_P1
static void fold_walk_reset(void);
#endif
static int fold_story_stop(void) {
    return fd_state.story==STORY_STOP || fd_state.story==STORY_WEST;
}
static int fold_story_self(void) {
    return fd_state.story==STORY_SELF || fold_story_stop();
}
static int fold_story_turn(void) {
    return fd_state.story==STORY_TURN || fd_state.story==STORY_LINE || fold_story_self();
}
static int fold_story_dash(void) {
    return fd_state.story==STORY_DASH || fold_story_turn();
}
static int fold_story_returning(void) {
    return fd_state.story==STORY_BACK || fold_story_dash();
}
enum { HOME, WALK, EAST, STICK, WAIT_INTRO, CAB_CUT, CAB_FIND, CAB_BOARD,
       CAB_PAIR, CAB_DRIVE, CAB_MOVED, CAB_STOP, CAB_LEFT, RING, ANSWER, TALK, ENDED,
       LOOKOUT, APPROACHING, PARKED, PHONE_UP, PHONE_MENU, PHONE_BOOK, PHONE_SELECT,
       DIAL, REPLY, REJOIN, RETURNED, BACK_DRIVE, BACK_MOVED, DEPOT, STATS };
enum { HOLD_STICK=1, HOLD_A, HOLD_UP, HOLD_REVERSE, HOLD_COAST, HOLD_BRAKE,
       HOLD_STRAIGHT, HOLD_ROLL, HOLD_BRAKE_WAIT };
enum { SKIP_WAIT, SKIP_SENT, SKIP_OBSERVED, SKIP_UNCONFIRMED };
struct fold_chase_sample {
    uint64_t ms;
    uint32_t frame, flag, instances;
    int phase, playing, state, marked, passed, failed, task, gap_dm, owner_changed;
    int kind, cruise, mode;
    unsigned valid, owned, drivers, passengers, dead, no_brain;
};
static struct fold_story {
    int phase, held, added;
    uint64_t packet;
    uint32_t intro, last, key, owner, roman, drive_task, boarding, rider;
    uint64_t since, loading;
    uint32_t cinema_frame, plateau;
    float anchor[3];
    float requested, target[3];
    unsigned leg, final_leg, inspected, other_target;
    int button, skip;
    unsigned line, lines, voices;
    float depot[3];
    uint32_t failed;
    char outcome[56];
    struct {
        int ready, started, outside_stick;
        float outside_m, last_stick[3];
    } foot;
    struct {
        uint64_t start, brake_at;
        float east, north, path;
        float brake_x, brake_y, brake_speed;
    } turn;
    struct {
        uint32_t car, ped[2], handle[2], screen, render, tick, seen;
        uint32_t successor, approach;
        float distance, previous[3];
        uint64_t stopped;
    } warn;
    struct {
        uint32_t thread, program;
        int state, marked, owner_changed;
        uint64_t logged;
        struct fold_chase_sample last;
    } chase;
} story;

static int fold_story_lab(void) {
    const char *path=getenv("GTA4_FOLD_FILES");
    static const char suffix[]="/com.gta4recomp.fold8.lab3/files";
    size_t n=path ? strlen(path) : 0;
    return n>=sizeof(suffix)-1 && !strcmp(path+n-(sizeof(suffix)-1),suffix);
}

static int fold_story_marker(int dir, const char *bytes) {
    int mode=!memcmp(bytes,"near2",5) ? STORY_NEAR : !memcmp(bytes,"call2",5) ? STORY_CALL :
             !memcmp(bytes,"ride2",5) ? STORY_RIDE : !memcmp(bytes,"drop2",5) ? STORY_DROP :
             !memcmp(bytes,"pick2",5) ? STORY_PICK : !memcmp(bytes,"fast2",5) ? STORY_FAST :
             !memcmp(bytes,"warn2",5) ? STORY_WARN : !memcmp(bytes,"back2",5) ? STORY_BACK :
             !memcmp(bytes,"stat2",5) ? STORY_STAT : !memcmp(bytes,"dash2",5) ? STORY_DASH :
             !memcmp(bytes,"turn2",5) ? STORY_TURN : !memcmp(bytes,"line2",5) ? STORY_LINE :
             !memcmp(bytes,"self2",5) ? STORY_SELF : !memcmp(bytes,"stop2",5) ? STORY_STOP :
             !memcmp(bytes,"west2",5) ? STORY_WEST : !memcmp(bytes,"foot2",5) ? STORY_FOOT : 0;
#ifdef GTA4_WALK_P1
    if (!memcmp(bytes,"walk2",5) || !memcmp(bytes,"idle2",5)) {
        struct stat prior;
        if (!fstatat(dir,"fold-p1.csv",&prior,AT_SYMLINK_NOFOLLOW) || errno!=ENOENT) return 0;
        mode=bytes[0]=='w' ? STORY_WALK : STORY_IDLE;
    }
#endif
    if (!mode || !fold_story_lab()) return 0;
    struct stat st;
    const char *conflicts[]={"fold-drive.csv","fold-drive.result","fold-drive.result.tmp",
                             "fold-park","fold-play","fold-pass953","fold-teleport"};
    for (unsigned i=0;i<sizeof(conflicts)/sizeof(*conflicts);i++)
        if (!fstatat(dir,conflicts[i],&st,AT_SYMLINK_NOFOLLOW) || errno!=ENOENT) return 0;
#if defined(__ANDROID__)
    if (mode == STORY_LINE)
        __android_log_print(ANDROID_LOG_INFO,"FoldDrive","line2 request accepted");
    if (mode == STORY_SELF)
        __android_log_print(ANDROID_LOG_INFO,"FoldDrive","self2 request accepted");
#ifdef GTA4_WALK_P1
    if (mode == STORY_FOOT || mode == STORY_WALK || mode == STORY_IDLE)
        __android_log_print(ANDROID_LOG_INFO,"FoldDrive","%s request accepted",
                            mode == STORY_WALK ? "walk2" : mode == STORY_IDLE ? "idle2" : "foot2");
#endif
#endif
    return mode;
}

static void fold_story_press_a(void) {
    story.button=gta4_input_get_effective_swap() ? 1 : 0;
    gta4_input_inject_pad_button(0,story.button,1);
    ++story.packet;
    story.held=HOLD_A;
}

static unsigned fold_story_hold_limit(void) {
    if (story.held==HOLD_BRAKE || story.held==HOLD_BRAKE_WAIT) {
        /* A neutral repeat is still polled. It cannot renew the watchdog
         * before a busy script, skipped poll or repeated frame. */
        uint64_t age=story.held==HOLD_BRAKE_WAIT ? fd_state.sample-story.turn.brake_at : 0;
        return age>=150 ? 0 : (unsigned)(150-age);
    }
    if (story.held>=HOLD_REVERSE) return 250;
    return 500;
}

static int fold_story_packet(const gta4_xinput_state_t *p) {
    return p->packet_number==(uint32_t)story.packet &&
           (!fold_story_turn() || gta4_input_p1_serial()==story.packet);
}

static int fold_story_lt(void) {
    return story.held==HOLD_REVERSE || story.held==HOLD_STRAIGHT;
}

static int fold_story_pad(const gta4_xinput_state_t *p, int after) {
    unsigned buttons=story.held==HOLD_A ? GTA4_XINPUT_A : story.held==HOLD_UP ? GTA4_XINPUT_DPAD_UP : 0;
    if (p->buttons!=buttons) return 0;
    if (story.held<HOLD_REVERSE) {
        int stick=p->thumb_lx || p->thumb_ly;
        if (after) return stick==(story.held==HOLD_STICK);
        return !p->left_trigger && !p->right_trigger && !p->thumb_rx && !p->thumb_ry &&
               (story.held==HOLD_STICK || !stick);
    }
    int steer=story.held==HOLD_REVERSE || story.held==HOLD_COAST;
    return !p->thumb_rx && !p->thumb_ry && !p->thumb_ly &&
           p->left_trigger==(fold_story_lt() ? 255 : 0) &&
           p->right_trigger==(story.held==HOLD_BRAKE ? 255 : 0) &&
           p->thumb_lx==(steer ? -32767 : 0);
}

static void fold_story_neutral(void) {
    if (!story.held) return;
    /* Focus loss already disconnects or neutralizes P1. Do not reconnect it. */
    if (story.held>=HOLD_REVERSE) {
        if (gta4_input_lab_p1(story.packet,GTA4_LAB_NEUTRAL)) ++story.packet;
        else fold_drive_fail("story-pad-change");
    } else if (gta4_sdl_is_gamepad_connected(0)) {
        if (story.held==HOLD_A) gta4_input_inject_pad_button(0,story.button,0);
        else gta4_input_inject_pad_motion(0,(const float[6]){0},0,0,-1);
        ++story.packet;
    }
    story.held=0;
}

static void fold_story_reset(void) {
#ifdef GTA4_WALK_P1
    if (fold_story_walking()) fold_walk_reset();
#endif
    fold_story_neutral();
    if (story.added) {
        if (fold_story_turn()) gta4_input_lab_p1_connected(story.packet,0);
        else gta4_input_set_pad_connected(0,0);
    }
    story=(struct fold_story){0};
}

/* Both callers already checked the player handle. CE 014E1120 reads
 * the current script task, or any task for -1. A mismatch returns 7
 * through 0154BE30 and need not mean the actor is idle. */
static uint32_t fold_story_status(struct fold_drive_call *d, uint32_t task) {
    uint32_t info=fold_trip_player(fd_state.id), out=d->ctx+96;
    if (!info || !fold_trip_readable(rd32(rd32(info+0x598)+0x224),0x2ef)) return UINT32_MAX;
    wr32(out,UINT32_MAX);
    FD(STORY_TASK,fd_state.ped,task,out);
    return d->failed ? UINT32_MAX : rd32(out);
}

/* Status 1 identifies a task type, not its destination. Follow only
 * the live movement chain used by GET_NAVMESH_ROUTE_RESULT (0154BC20,
 * 01510BC0). 016BA990 keeps the supplied point at +30. 016C02F0
 * initializes the working point at +20 from it. Neither grants arrival. */
static void fold_story_nav_sample(uint64_t now, uint32_t status) {
    uint32_t info=fold_trip_player(fd_state.id);
    uint32_t brain=info ? rd32(rd32(info+0x598)+0x224) : 0;
    uint32_t t=fold_trip_readable(brain,0x78) ? rd32(brain+0x74) : 0;
    float given[3]={0}, active[3]={0};
    int route=-1;
    for (int i=0;i<8 && fold_trip_readable(t,12);i++,t=rd32(t+8)) {
        if (rd32(t)!=GVA(0x01871F94u) || !fold_trip_readable(t,0xdc)) continue;
        memcpy(given,GTA4_PTR(t+0x30),12);
        memcpy(active,GTA4_PTR(t+0x20),12);
        route=(rd32(t+0xd8)>>11)&3;
        break;
    }
    float *p=story.target;
    story.other_target=status==1 && route>=0 && !(fold_drive_distance(p,given)<.25f);
#if defined(__ANDROID__)
    __android_log_print(ANDROID_LOG_INFO,"FoldDrive",
        "story walk ms=%llu leg=%u task=%u route=%d sent=%.1f,%.1f,%.1f given=%.1f,%.1f,%.1f actual=%.1f,%.1f,%.1f",
        (unsigned long long)(now-fd_state.start),story.leg,status,route,
        p[0],p[1],p[2],given[0],given[1],given[2],active[0],active[1],active[2]);
#endif
}

/* The first two street points were crossed during real IV walks.
 * Beyond them ask IV for loaded pavement, never for a position change.
 * On a stall choose a different, lateral target instead of repeating it. */
static int fold_story_next(struct fold_drive_call *d, const float *east, int bypass) {
    const float *p=fd_state.pos;
    float left=fold_drive_distance(p,east), *target=story.target;
    story.final_leg=0;
    if (!story.leg) memcpy(target,(float[]){898,-493,15.3f},12);
    else if (!bypass && story.leg==1) memcpy(target,(float[]){877.7f,-437.3f,14.93f},12);
    else if (!bypass && left<=66.f) {
        story.final_leg=1;
        memcpy(target,east,12);
    } else {
        float ux=(east[0]-p[0])/left, uy=(east[1]-p[1])/left;
        const float side[]={0,17,-17};
        for (int i=0;i<3;i++) {
            float along=bypass ? 20.f : 50.f, across=side[(i+bypass)%3];
            float x=p[0]+along*ux-across*uy, y=p[1]+along*uy+across*ux;
            uint32_t out=d->ctx+96;
            if (!FD(STORY_PAVEMENT,FD_F(x),FD_F(y),FD_F(p[2]),1,out,out+4,out+8)) continue;
            float q[]={rdf32(out),rdf32(out+4),rdf32(out+8)};
            float rest=fold_drive_distance(q,east), reach=fold_drive_distance(p,q);
            /* An intermediate point must stay clear of the actual
             * mission trigger, less than ten metres west of east. */
            if (!(rest>=20.f && left-rest>=(bypass ? 6.f : 24.f) && reach<=75.f &&
                  fabsf(q[2]-p[2])<8.f && fold_drive_distance(target,q)>=8.f)) continue;
            memcpy(target,q,12);
            return 1;
        }
        return 0;
    }
    return 1;
}

static uint32_t fold_story_count(struct fold_drive_call *d, int phone) {
    int watch=!phone && fold_story_returning() && story.phase>=RETURNED && story.owner;
    if (watch) {
        story.chase.thread=0;
        story.chase.state=story.chase.marked=-1;
        story.chase.owner_changed=0;
    }
    uint32_t name=d->ctx+112;
    if (phone) memcpy(GTA4_PTR(name),"spcellphonemain",16);
    else memcpy(GTA4_PTR(name),"Roman2",7);
    if (!phone && !story.key) story.key=FD(GET_HASH_KEY,name);
    uint32_t key=phone ? 0xf1d7116fu : story.key;
    /* L_012DB5A0 resolves by name. With a nonzero reference count,
     * L_0156E840 follows the program pointer even if it is null. */
    uint32_t pool=rd32(GVA(0x0200F594u));
    if (story.key && fold_trip_readable(pool,16)) {
        uint32_t base=rd32(pool), tags=rd32(pool+4), count=rd32(pool+8), stride=rd32(pool+12);
        if (count && count<=16384 && stride>=12 && stride<=4096 &&
            fold_trip_readable(tags,count) && fold_trip_readable(base,count*stride)) {
            for (uint32_t i=0;i<count;i++) {
                uint32_t record=base+i*stride;
                if ((rd8(tags+i)&0x80) || rd32(record+8)!=key) continue;
                uint32_t program=rd32(record);
                if (!program && !rd32(record+4)) return 0;
                if (!fold_trip_readable(program,0x1a)) {
                    fold_drive_fail("story-program");return UINT32_MAX;
                }
                /* The final CE count (015119F0) visits every thread. */
                uint32_t table=rd32(GVA(0x024DAF04u)), n=rd16(GVA(0x024DAF08u));
                if (n>2048 || !n || !fold_trip_readable(table,4*n)) {
                    fold_drive_fail("story-thread");return UINT32_MAX;
                }
                uint32_t owner=0, matches=0;
                for (uint32_t j=0;j<n;j++) {
                    uint32_t t=rd32(table+4*j);
                    if (!fold_trip_readable(t,16)) {
                        fold_drive_fail("story-thread");return UINT32_MAX;
                    }
                    if (fd_state.story>=STORY_RIDE && rd32(t+4) && rd32(t+12)!=2 &&
                        rd32(t+8)==rd32(program+4)) owner=rd32(t+4);
                    /* The active thread is borrowed by FoldDrive. Follow only
                     * the original owner, including a still visible state 2.
                     * CE 0139A480 tests +94h before clearing the mission flag. */
                    if (watch && rd32(t+4)==story.owner && rd32(t+8)==rd32(program+4)) {
                        story.chase.thread=0;
                        if (++matches==1 && fold_trip_readable(t,0x95) && rd32(t+12)<=2) {
                            story.chase.thread=t;
                            story.chase.program=rd32(t+8);
                            story.chase.state=rd32(t+12);
                            story.chase.marked=rd8(t+0x94);
                        } else story.chase.state=story.chase.marked=-1;
                    }
                }
                uint32_t instances=FD(STORY_INSTANCES,name);
                if (!phone && fd_state.story>=STORY_RIDE && instances==1) {
                    if (!owner || (story.owner && story.owner!=owner)) {
                        if (watch && owner) story.chase.owner_changed=1;
                        fold_drive_fail("cab-thread");return UINT32_MAX;
                    }
                    story.owner=owner;
                }
                return instances;
            }
            return 0;
        }
    }
    fold_drive_fail("story-pool");
    return UINT32_MAX;
}

static uint32_t fold_story_instances(struct fold_drive_call *d) {
    return fold_story_count(d,0);
}

#include "fold8_cab.h"
#include "fold8_chase.h"

/* CE 0154E480 assigns task 0x1b. Do not clear tasks after script takeover. */
static void fold_story_release(struct fold_drive_call *d) {
    struct fold_drive_state *s=&fd_state;
    if (fold_story_on_foot()) return; /* No script task or cab controls to clean up. */
    fold_story_neutral();
    if (story.phase>=CAB_BOARD) {fold_cab_release(d);return;}
    uint32_t ped;
    if (story.phase!=WALK || story.other_target || !fold_trip_ped(s->id,&ped) || ped!=s->ped ||
        FD0(GET_MISSION_FLAG) || fold_story_instances(d) || !FD0(STORY_CUT_DONE) ||
        !FD(IS_PLAYER_CONTROL_ON,s->id) || !FD(DOES_CHAR_EXIST,s->ped) ||
        FD(IS_CHAR_DEAD,s->ped) || !FD(IS_CHAR_ON_FOOT,s->ped)) return;
    if (fold_story_status(d,0x1b)<=1) FD(CLEAR_CHAR_TASKS,s->ped);
}

static float fold_story_yaw(struct fold_drive_call *d) {
    uint32_t out=d->ctx+96, camera=rd32(GVA(0x019CE49Cu));
    wr32(out,UINT32_MAX);
    FD(PARK_GET_ROOT_CAM,out);
    uint32_t root=rd32(out);
    if (!fold_trip_readable(camera,0x64) || !fold_park_camera(root,camera) ||
        !FD(PARK_DOES_CAM_EXIST,root)) {fold_drive_fail("story-camera");return NAN;}
    wr32(out+8,0x7fc00000);
    FD(PARK_GET_CAM_ROT,root,out,out+4,out+8);
    float yaw=rdf32(out+8);
    if (!isfinite(yaw) || fabsf(yaw)>360 || camera!=rd32(GVA(0x019CE49Cu)) || d->failed) {
        fold_drive_fail("story-camera");return NAN;
    }
    return yaw;
}

#ifdef GTA4_WALK_P1
#include "fold8_walk.h"
#endif

static void fold_story_push(struct fold_drive_call *d, float x, float y) {
    float yaw=fold_story_yaw(d);
    if (!isfinite(yaw)) return;
    /* IV forward is (-sin(yaw),cos(yaw)). The Android stick has +Y down. */
    float a=yaw*.01745329252f, c=cosf(a), sn=sinf(a), k=.90f/hypotf(x,y);
    float axes[6]={(x*c+y*sn)*k,(x*sn-y*c)*k};
    gta4_input_inject_pad_motion(0,axes,0,0,-1);
    story.held=HOLD_STICK;
    ++story.packet;
}

/* Passive witness for the two-mission apartment copy. The external P1
 * supplies all motion. Check the first known pavement from the earlier walk
 * without assigning a task or treating a camera transition as arrival. */
static const char *fold_story_foot(struct fold_drive_call *d, uint64_t now, const float *home,
                                  const gta4_xinput_state_t *pad, int connected) {
    struct fold_drive_state *s=&fd_state;
    const float street[]={898.f,-493.f,15.3f};
    int stick=pad->thumb_lx || pad->thumb_ly;
    if (gta4_win32_is_shutting_down() || (story.foot.started && !connected) ||
        pad->buttons || pad->left_trigger || pad->right_trigger || pad->thumb_rx || pad->thumb_ry) {
        fold_drive_fail("foot-pad");return NULL;
    }
    uint32_t task=fold_story_status(d,UINT32_MAX);
    if (story.failed || !FD(IS_CHAR_ON_FOOT,s->ped) || FD(IS_WANTED_LEVEL_GREATER,s->id,0) ||
        (task!=3 && task!=7)) {
        fold_drive_fail("foot-state");return NULL;
    }
    int inside=FD0(IS_INTERIOR_SCENE);
    fold_drive_position(d,0);
    if (s->error || d->failed) return NULL;
    if (!s->observations) {
        memcpy(story.anchor,s->pos,12);
        s->deadline=now+45000;
    }
    float step=s->observations ? fold_drive_distance(s->previous,s->pos) : 0;
    if (step>1.5f+.009f*(now-s->sample)) {fold_drive_fail("story-jump");return NULL;}
    if (!story.foot.started) {
        if (!inside || fold_drive_distance(s->pos,home)>3.f ||
            fold_drive_distance(s->pos,story.anchor)>.5f) {
            fold_drive_fail("foot-origin");return NULL;
        }
        if (!story.foot.ready) {
            if (stick) {fold_drive_fail("foot-early");return NULL;}
            if (++s->stable>=6 && now-s->start>=1000) {
                story.foot.ready=1;
                s->stable=0;
            }
        }
        if (!stick) return story.foot.ready ? "foot-ready" : "foot-home";
        story.foot.started=1;
    }
    /* A tap in the room cannot qualify an unobserved trip down the stairs. */
    if (stick) memcpy(story.foot.last_stick,s->pos,12);
    else if (fold_drive_distance(story.foot.last_stick,s->pos)>1.f) {
        fold_drive_fail("foot-drift");return NULL;
    }
    if (story.foot.outside_stick && !inside && stick) story.foot.outside_m+=step;
    story.foot.outside_stick=!inside && stick;
    if (inside || stick || story.foot.outside_m<1.f || story.anchor[2]-s->pos[2]<2.f ||
        fold_drive_distance(street,s->pos)>3.f || step>=.06f) {
        s->stable=0;
        return inside ? "foot-in" : "foot-out";
    }
    if (!s->stable || fold_drive_distance(s->stop_pos,s->pos)>.1f) {
        s->stable=0;
        story.since=now;
        memcpy(s->stop_pos,s->pos,12);
    }
    ++s->stable;
    if (s->stable>=6 && now-story.since>=1000) s->story_result="street 253=2 254=0";
    return "foot-stop";
}

static void fold_story_step(struct fold_drive_call *d, uint64_t now) {
    struct fold_drive_state *s=&fd_state;
    const float home[]={892.438f,-499.805f,19.429f}, east[]={825.6f,-255.2f,15.4f};
    const float depot[]={816.2f,-253.3f,14.5f};
    static const char *const names[]={"home","walk","east","stick","intro",
                                     "cinema","taxi","board","pair","drive","moved","arrive","onfoot",
                                     "ring","answer","talk","ended","lookout","willard","parked",
                                     "phone-up","menu","book","select","dial","reply","wait-return","return",
                                     "back","driving-back","depot","stats"};
    int foot=fold_story_on_foot();
    if (s->story==STORY_STAT || foot) story.phase=STATS;
    s->next=now+(fold_story_walking() ? 50 : 100);
    if (now>=s->deadline) {
        fold_drive_fail(foot ? "foot-timeout" : story.phase==STATS ? "stats-timeout" :
                        story.phase==DEPOT ? "back-no-pass" :
                        story.phase==RETURNED ? "back-no-goal" :
                        story.phase>=BACK_DRIVE ? "back-stalled" :
                        story.phase>=LOOKOUT ? fold_warn_timeout() :
                        story.phase==CAB_FIND ? "cab-unmarked" :
                        story.phase==CAB_BOARD ? "cab-not-seated" :
                        story.phase==CAB_PAIR ? "cab-no-goal" :
                        story.phase==CAB_DRIVE ? "cab-stalled" :
                        story.phase==CAB_MOVED ? "cab-route" :
                        story.phase==CAB_STOP ? "cab-no-exit" :
                        story.phase==CAB_LEFT ? "phone-no-ring" :
                        story.phase==ANSWER ? "phone-unanswered" :
                        story.phase>=RING ? "phone-timeout" : "story-timeout");
        return;
    }
    int gap=s->start && now-s->sample>=500;
    if (gap && (story.phase!=CAB_CUT || story.held || !story.owner || !story.plateau ||
                (s->story>=STORY_FAST && story.skip<=SKIP_SENT))) {
        fold_drive_fail("story-gap");return;
    }
    gta4_xinput_state_t pad={0};
    if (!s->start && (fold_story_turn() || fold_story_walking())) story.packet=gta4_input_p1_serial();
    int connected=gta4_sdl_get_xinput_state(0,&pad);
#ifdef GTA4_WALK_P1
    if (fold_story_walking()) {
        const char *error=gta4_walk_error();
        if (error) {fold_drive_fail(error);return;}
    }
#endif
    if (s->start && story.phase!=STATS && (!connected || !fold_story_packet(&pad))) {
        fold_drive_fail("story-pad-change");return;
    }
    if (!foot && !fold_story_pad(&pad,0)) {
        fold_drive_fail("story-pad-busy");return;
    }
    int release=story.held==HOLD_A || story.held==HOLD_UP;
    if (release) fold_story_neutral();
    if (FD0(GET_CURRENT_EPISODE) || FD0(IS_PAUSE_MENU_ACTIVE)) {
        fold_drive_fail("story-world");return;
    }
    uint32_t mission=FD0(GET_MISSION_FLAG), count=fold_story_instances(d);
    int playing=!FD0(STORY_CUT_DONE);
    uint32_t cut=playing ? FD0(STORY_CUT_MS) : 0;
    if (fold_story_returning() && story.phase>=RETURNED && story.phase<=DEPOT &&
        (!s->error || (story.chase.owner_changed && !d->failed)))
        fold_chase_observe(now,mission,story.chase.owner_changed ? 1 : count,playing);
    if (s->error) return;
    if (count>1 || (story.phase<STICK && (mission || count || playing))) {
        fold_drive_fail("story-unexpected");return;
    }
    int control=-1;
    const char *skip_note=NULL;
    if (story.phase==DEPOT || story.phase==STATS) {
        control=fold_story_outcome(d,now,mission,count,playing);
        if (s->error) return;
        if (foot) {
            skip_note=fold_story_foot(d,now,home,&pad,connected);
            if (!skip_note) return;
#ifdef GTA4_WALK_P1
            if (fold_story_walking()) {
                fold_walk_publish(d,now,&pad,connected);
                if (s->error || d->failed) return;
            }
#endif
        }
    } else if (story.phase>=CAB_CUT) {
        if (!mission || count!=1) {fold_drive_fail("cab-script");return;}
        /* One edge during the first confirmed intro. 0151AE60 reads
         * the game's skip latch. A quick fade alone proves nothing. */
        if (s->story>=STORY_FAST && story.phase==CAB_CUT && story.skip<=SKIP_SENT) {
            uint32_t skipped=FD0(STORY_SKIPPED);
            if (s->error) return;
            if (story.skip==SKIP_WAIT) {
                if (skipped || !playing || cut<story.last || cut-story.last>=500 ||
                    now-story.since>=2500) {
                    fold_drive_fail("skip-window");return;
                }
                if (cut-story.intro>=1500 && cut>story.last) {
                    fold_story_press_a();
                    story.skip=SKIP_SENT;
                    story.since=now;
                    skip_note="skip-a";
                }
            } else if (skipped) {
                story.skip=SKIP_OBSERVED;
                skip_note="skip-ok";
            } else if (!playing || now-story.since>=2000) {
                story.skip=SKIP_UNCONFIRMED;
                skip_note="skip-unconfirmed";
            }
            if (story.skip==SKIP_SENT) s->next=now;
        }
        /* Script polls can pause while IV loads the street. Require two
         * equal positive cut times before the gap, the same Roman2 owner
         * above, neutral P1 and continued 30 Hz frame counts. A gap is
         * never evidence for a new scene, a smooth frame or boarding. */
        if (story.phase==CAB_CUT) {
            if (gap) {
                uint64_t dt=now-s->sample;
                int64_t frames=(int64_t)s->frame-story.cinema_frame;
#if defined(__ANDROID__)
                __android_log_print(ANDROID_LOG_INFO,"FoldDrive",
                    "cinema gap=%llu frames=%lld cut=%u next=%u playing=%d owner=%u",
                    (unsigned long long)dt,(long long)frames,story.plateau,cut,playing,story.owner);
#endif
                if (dt>5000 || llabs(100*frames-3*(int64_t)dt)>300) {
                    fold_drive_fail("story-gap");return;
                }
                if (!story.loading) story.loading=s->sample;
            }
            if (story.loading) {
                if (now-story.loading>5000 || (playing && (!story.last || cut!=story.plateau))) {
                    fold_drive_fail("story-gap");return;
                }
            } else story.plateau=playing && cut==story.last ? cut : 0;
            story.last=cut;
            story.cinema_frame=s->frame;
        }
#if defined(__ANDROID__)
        int before=story.phase;
#endif
        if (!gap && !skip_note) control=fold_cab_step(d,now,playing);
        if (s->error) return;
#if defined(__ANDROID__)
        if (story.phase!=before && story.phase>=CAB_BOARD)
            __android_log_print(ANDROID_LOG_INFO,"FoldDrive",
                "%s %s owner=%u car=%u roman=%u goal=%u speed=%.2f boarding=%u",
                fold_story_returning() ? "back2" : s->story==STORY_WARN ? "warn2" :
                s->story==STORY_FAST ? "fast2" : s->story==STORY_PICK ? "pick2" :
                s->story==STORY_DROP ? "drop2" : "ride2",names[story.phase],
                story.owner,s->car,story.roman,s->goal,s->speed,story.boarding);
#endif
    } else if (story.phase!=WAIT_INTRO && !(mission || count || playing)) {
        uint32_t ped;
        if (!fold_trip_player(rd32(GVA(0x019C6F14u)))) {fold_drive_fail("story-player");return;}
        s->id=FD0(GET_PLAYER_ID);
        if (!fold_trip_ped(s->id,&ped) || (s->ped && ped!=s->ped) ||
            fold_drive_out(d,FD_GET_PLAYER_CHAR,s->id)!=ped || !FD(DOES_CHAR_EXIST,ped) ||
            FD(IS_CHAR_DEAD,ped) || FD(IS_CHAR_IN_WATER,ped) || FD(IS_WANTED_LEVEL_GREATER,s->id,0) ||
            !FD(IS_CHAR_ON_FOOT,ped)) {fold_drive_fail("story-player");return;}
        s->ped=ped;
        control=FD(IS_PLAYER_CONTROL_ON,s->id) && FD0(IS_SCREEN_FADED_IN);
        fold_drive_position(d,0);
        if (s->error) return;
        if (s->start && fold_drive_distance(s->previous,s->pos)>1.5f+.009f*(now-s->sample)) {
            fold_drive_fail("story-jump");return;
        }
    }
    float dx=depot[0]-s->pos[0], dy=depot[1]-s->pos[1], distance=hypotf(dx,dy);
    int renewed=0, next=0;
    if (story.phase==HOME) {
        if (fold_drive_distance(s->pos,home)>3.f) {fold_drive_fail("story-not-home");return;}
        if (!control || !FD0(IS_INTERIOR_SCENE) || FD(IS_CHAR_WAITING_FOR_WORLD_COLLISION,s->ped)) return;
        if (fold_story_returning()) {
            story.failed=FD(STORY_STAT,254);
            if (FD(STORY_STAT,253)!=1 || story.failed>INT32_MAX || d->failed) {
                fold_drive_fail("back-baseline");return;
            }
        }
        if (!connected) {
            if (fold_story_turn()) {
                if (!gta4_input_lab_p1_connected(story.packet,1)) {
                    fold_drive_fail("story-pad-change");return;
                }
                ++story.packet;
            } else gta4_input_inject_pad_motion(0,(const float[6]){0},0,0,-1);
            story.added=1;
            if (!gta4_sdl_get_xinput_state(0,&pad)) {fold_drive_fail("story-pad");return;}
        }
        if (!fold_story_turn()) story.packet=pad.packet_number;
        else if (!fold_story_packet(&pad)) {fold_drive_fail("story-pad-change");return;}
#if defined(__ANDROID__)
        if (fold_story_stop())
            __android_log_print(ANDROID_LOG_INFO,"FoldDrive","%s request accepted",
                                s->story==STORY_WEST ? "west2" : "stop2");
#endif
        s->start=now;
        s->deadline=now+145000;
        story.since=now;
        memcpy(story.anchor,s->pos,12);
        story.requested=fold_drive_distance(s->pos,east);
        next=1;
        story.phase=WALK;
    } else if (story.phase==WALK) {
        if (!control) {fold_drive_fail("story-control");return;}
        if (fold_drive_distance(s->pos,story.anchor)>=2.f) {
            memcpy(story.anchor,s->pos,12);
            story.since=now;
        }
        if (now-story.since>=12000) {
            fold_story_nav_sample(now,fold_story_status(d,0x1b));
            fold_drive_fail(story.other_target ? "story-target" : "story-stuck");return;
        }
        if (distance<6.f) {fold_drive_fail("story-early");return;}
        if (!story.inspected && now-s->assigned>=1000) {
            fold_story_nav_sample(now,fold_story_status(d,0x1b));
            story.inspected=1;
        }
        float remaining=fold_drive_distance(s->pos,east);
        int still=fold_drive_distance(s->pos,s->previous)<.06f;
        if (fold_drive_distance(s->pos,story.target)<2.f && !FD0(IS_INTERIOR_SCENE) &&
            !FD(IS_CHAR_WAITING_FOR_WORLD_COLLISION,s->ped)) {
            if (still) ++s->stable; else s->stable=0;
            if (!story.final_leg) next=s->stable>=2;
            else if (s->stable>=5) {
                story.phase=EAST;
                story.since=now;
                s->deadline=now+15000;
            }
        } else s->stable=0;
        /* Do not extend the stuck timer or the overall time budget. */
        int blocked=!next && still && remaining>=26.f && now-story.since>=6000 &&
            story.requested-remaining>=12.f && s->retries<4 && !FD0(IS_INTERIOR_SCENE) &&
            !FD(IS_CHAR_WAITING_FOR_WORLD_COLLISION,s->ped);
        if (next || blocked) {
            uint32_t status=fold_story_status(d,0x1b);
            uint32_t any=status==7 ? fold_story_status(d,UINT32_MAX) : status;
            next=status==1 || status==3 || (status==7 && (any==3 || any==7));
            if (next && status==1) {
                fold_story_nav_sample(now,status);
                if (story.other_target) {fold_drive_fail("story-target");return;}
            }
            if (next && blocked) {
                renewed=1;
                ++s->retries;
                story.requested=remaining;
            }
        }
    } else if (story.phase==EAST) {
        if (!control || fold_drive_distance(s->pos,east)>=2.f) {fold_drive_fail("story-moved");return;}
        if (s->story==STORY_NEAR) {
            if (now-story.since>=3000) fold_drive_fail("story-withheld");
        } else {
            story.phase=STICK;
            fold_story_push(d,dx,dy);
        }
    } else if (story.phase==STICK) {
        if (control!=1 || distance<.55f) {
            fold_story_neutral();
            if (fold_drive_distance(s->pos,depot)>5.f) {fold_drive_fail("story-distant");return;}
            if (fold_story_returning()) memcpy(story.depot,s->pos,12);
            story.phase=WAIT_INTRO;
            s->deadline=now+40000;
        } else if (distance<13.f) fold_story_push(d,dx,dy);
        else fold_drive_fail("story-direction");
    }
    if (next) {
        if (now-s->start>=139000 || story.leg>=14) {fold_drive_fail("story-budget");return;}
        if (!fold_story_next(d,east,renewed)) {fold_drive_fail("story-pavement");return;}
        s->stable=0;
        s->assigned=now;
        story.inspected=story.other_target=0;
        ++story.leg;
        float *p=story.target;
        FD(STORY_NAV,s->ped,FD_F(p[0]),FD_F(p[1]),FD_F(p[2]),3,
           140000-(uint32_t)(now-s->start),FD_F(.8f));
    }
    if (story.phase==WAIT_INTRO) {
        if (mission && count==1 && playing && cut>0 && cut<300000) {
            if (story.intro && (cut<story.last || cut-story.last>=500)) {
                fold_drive_fail("story-cut-gap");return;
            }
            if (!story.intro) story.intro=cut;
            story.last=cut;
            if (cut-story.intro>=1000) {
                if (s->story>=STORY_RIDE) {
                    story.phase=CAB_CUT;
                    story.since=now;
                    s->deadline=now+300000;
                } else s->story_result="intro";
            }
        } else if (story.intro) fold_drive_fail("story-cut-lost");
    }
    if (d->failed) return;
    s->sample=now;
    memcpy(s->previous,s->pos,12);
    if (story.held || release || story.phase==WAIT_INTRO || (story.phase>=ANSWER && story.phase!=STATS)) {
        if (!gta4_sdl_get_xinput_state(0,&pad) || !fold_story_packet(&pad) ||
            !fold_story_pad(&pad,1)) {
            fold_drive_fail("story-pad");return;
        }
    }
    /* A cutscene can take ownership of the player. Never report the last
     * walk position as a fresh observation during the intro. */
    char line[180], pos[64]=",,";
    if (control>=0 && (story.phase!=STATS || foot))
        snprintf(pos,sizeof(pos),"%.3f,%.3f,%.3f",s->pos[0],s->pos[1],s->pos[2]);
    int n=snprintf(line,sizeof(line),"%s,%llu,%u,%s,%d,%u,%u,%u,%d,%d\n",
                   skip_note ? skip_note : gap ? "load-gap" : renewed ? "renew" : names[story.phase],
                   (unsigned long long)(now-s->start),s->frame,
                   pos,control,mission,count,cut,pad.thumb_lx,pad.thumb_ly);
    if (n<=0 || n>=(int)sizeof(line) || write(s->csv,line,n)!=n) fold_drive_fail("csv-write");
    else ++s->observations;
}
