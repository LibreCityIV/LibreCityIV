#pragma once
/* One unmodified base IV mission entrance. No script launch or checkpoint.
 * The current player walks to the east side of the depot on IV's navmesh.
 * call2 and ride2 use P1 for the last few metres. Only ride2 continues
 * past the observed intro. No skips or script writes. */
#include "../input/sdl_rp6_input.h"

enum fold_story_native {
    FD_STORY_NAV = 0x015498C0, /* 1B31390E */
    FD_STORY_TASK = 0x01548C60, /* 74C14D31 */
    FD_STORY_INSTANCES = 0x01545FD0, /* 5A1C52C7 */
    FD_STORY_CUT_DONE = 0x0151AB30, /* 4ECE1AD2 */
    FD_STORY_CUT_MS = 0x0151AB20, /* 7DF26C8C */
};
enum { STORY_NEAR=1, STORY_CALL, STORY_RIDE };
enum { HOME, WALK, EAST, STICK, WAIT_INTRO, CAB_CUT, CAB_FIND, CAB_BOARD,
       CAB_PAIR, CAB_DRIVE, CAB_MOVED };
static struct fold_story {
    int phase, held, added;
    uint32_t packet, intro, last, key, owner, roman, drive_task, boarding;
    uint64_t since;
    float anchor[3];
    float requested;
} story;

static int fold_story_marker(int dir, const char *bytes) {
    int mode=!memcmp(bytes,"near2",5) ? STORY_NEAR : !memcmp(bytes,"call2",5) ? STORY_CALL :
             !memcmp(bytes,"ride2",5) ? STORY_RIDE : 0;
    const char *path=getenv("GTA4_FOLD_FILES");
    static const char suffix[]="/com.gta4recomp.fold8.lab3/files";
    size_t n=path ? strlen(path) : 0;
    if (!mode || n<sizeof(suffix)-1 || strcmp(path+n-(sizeof(suffix)-1),suffix)) return 0;
    struct stat st;
    const char *conflicts[]={"fold-drive.csv","fold-drive.result","fold-drive.result.tmp",
                             "fold-park","fold-play","fold-pass953","fold-teleport"};
    for (unsigned i=0;i<sizeof(conflicts)/sizeof(*conflicts);i++)
        if (!fstatat(dir,conflicts[i],&st,AT_SYMLINK_NOFOLLOW) || errno!=ENOENT) return 0;
    return mode;
}

static void fold_story_neutral(void) {
    if (!story.held) return;
    /* Focus loss already disconnects or neutralizes P1. Do not reconnect it. */
    if (gta4_sdl_is_gamepad_connected(0)) {
        gta4_input_inject_pad_motion(0,(const float[6]){0},0,0,-1);
        ++story.packet;
    }
    story.held=0;
}

static void fold_story_reset(void) {
    fold_story_neutral();
    if (story.added) gta4_input_set_pad_connected(0,0);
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

static uint32_t fold_story_instances(struct fold_drive_call *d) {
    uint32_t name=d->ctx+112;
    memcpy(GTA4_PTR(name),"Roman2",7);
    if (!story.key) story.key=FD(GET_HASH_KEY,name);
    /* L_012DB5A0 resolves by name. With a nonzero reference count,
     * L_0156E840 follows the program pointer even if it is null. */
    uint32_t pool=rd32(GVA(0x0200F594u));
    if (story.key && fold_trip_readable(pool,16)) {
        uint32_t base=rd32(pool), tags=rd32(pool+4), count=rd32(pool+8), stride=rd32(pool+12);
        if (count && count<=16384 && stride>=12 && stride<=4096 &&
            fold_trip_readable(tags,count) && fold_trip_readable(base,count*stride)) {
            for (uint32_t i=0;i<count;i++) {
                uint32_t record=base+i*stride;
                if ((rd8(tags+i)&0x80) || rd32(record+8)!=story.key) continue;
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
                uint32_t owner=0;
                for (uint32_t j=0;j<n;j++) {
                    uint32_t t=rd32(table+4*j);
                    if (!fold_trip_readable(t,16)) {
                        fold_drive_fail("story-thread");return UINT32_MAX;
                    }
                    if (fd_state.story==STORY_RIDE && rd32(t+4) && rd32(t+12)!=2 &&
                        rd32(t+8)==rd32(program+4)) owner=rd32(t+4);
                }
                uint32_t instances=FD(STORY_INSTANCES,name);
                if (fd_state.story==STORY_RIDE && instances==1) {
                    if (!owner || (story.owner && story.owner!=owner)) {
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

#include "fold8_cab.h"

/* CE 0154E480 assigns task 0x1b. Do not clear tasks after script takeover. */
static void fold_story_release(struct fold_drive_call *d) {
    struct fold_drive_state *s=&fd_state;
    fold_story_neutral();
    if (story.phase>=CAB_BOARD) {fold_cab_release(d);return;}
    uint32_t ped;
    if (story.phase!=WALK || !fold_trip_ped(s->id,&ped) || ped!=s->ped ||
        FD0(GET_MISSION_FLAG) || fold_story_instances(d) || !FD0(STORY_CUT_DONE) ||
        !FD(IS_PLAYER_CONTROL_ON,s->id) || !FD(DOES_CHAR_EXIST,s->ped) ||
        FD(IS_CHAR_DEAD,s->ped) || !FD(IS_CHAR_ON_FOOT,s->ped)) return;
    if (fold_story_status(d,0x1b)<=1) FD(CLEAR_CHAR_TASKS,s->ped);
}

static void fold_story_push(struct fold_drive_call *d, float x, float y) {
    uint32_t out=d->ctx+96, camera=rd32(GVA(0x019CE49Cu));
    wr32(out,UINT32_MAX);
    FD(PARK_GET_ROOT_CAM,out);
    uint32_t root=rd32(out);
    if (!fold_trip_readable(camera,0x64) || !fold_park_camera(root,camera) ||
        !FD(PARK_DOES_CAM_EXIST,root)) {fold_drive_fail("story-camera");return;}
    wr32(out+8,0x7fc00000);
    FD(PARK_GET_CAM_ROT,root,out,out+4,out+8);
    float yaw=rdf32(out+8);
    if (!isfinite(yaw) || fabsf(yaw)>360 || camera!=rd32(GVA(0x019CE49Cu)) || d->failed) {
        fold_drive_fail("story-camera");return;
    }
    /* IV forward is (-sin(yaw),cos(yaw)). The Android stick has +Y down. */
    float a=yaw*.01745329252f, c=cosf(a), sn=sinf(a), k=.90f/hypotf(x,y);
    float axes[6]={(x*c+y*sn)*k,(x*sn-y*c)*k};
    gta4_input_inject_pad_motion(0,axes,0,0,-1);
    story.held=1;
    ++story.packet;
}

static void fold_story_step(struct fold_drive_call *d, uint64_t now) {
    struct fold_drive_state *s=&fd_state;
    const float home[]={892.438f,-499.805f,19.429f}, east[]={825.6f,-255.2f,15.4f};
    const float depot[]={816.2f,-253.3f,14.5f};
    static const char *const names[]={"home","walk","east","stick","intro",
                                     "cinema","taxi","board","pair","drive","moved"};
    s->next=now+100;
    if (now>=s->deadline) {
        fold_drive_fail(story.phase==CAB_FIND ? "cab-unmarked" :
                        story.phase==CAB_BOARD ? "cab-not-seated" :
                        story.phase==CAB_PAIR ? "cab-no-goal" :
                        story.phase==CAB_DRIVE ? "cab-stalled" : "story-timeout");
        return;
    }
    if (s->start && now-s->sample>=500) {fold_drive_fail("story-gap");return;}
    gta4_xinput_state_t pad={0};
    int connected=gta4_sdl_get_xinput_state(0,&pad);
    if (s->start && (!connected || pad.packet_number!=story.packet)) {
        fold_drive_fail("story-pad-change");return;
    }
    if (pad.buttons || pad.left_trigger || pad.right_trigger || pad.thumb_rx || pad.thumb_ry ||
        (!story.held && (pad.thumb_lx || pad.thumb_ly))) {fold_drive_fail("story-pad-busy");return;}
    if (FD0(GET_CURRENT_EPISODE) || FD0(IS_PAUSE_MENU_ACTIVE)) {
        fold_drive_fail("story-world");return;
    }
    uint32_t mission=FD0(GET_MISSION_FLAG), count=fold_story_instances(d);
    int playing=!FD0(STORY_CUT_DONE);
    uint32_t cut=playing ? FD0(STORY_CUT_MS) : 0;
    if (s->error) return;
    if (count>1 || (story.phase<STICK && (mission || count || playing))) {
        fold_drive_fail("story-unexpected");return;
    }
    int control=-1;
    if (story.phase>=CAB_CUT) {
        if (!mission || count!=1) {fold_drive_fail("cab-script");return;}
#if defined(__ANDROID__)
        int before=story.phase;
#endif
        control=fold_cab_step(d,now,playing);
        if (s->error) return;
#if defined(__ANDROID__)
        if (story.phase!=before && story.phase>=CAB_BOARD)
            __android_log_print(ANDROID_LOG_INFO,"FoldDrive",
                "ride2 %s owner=%u car=%u roman=%u goal=%u speed=%.2f boarding=%u",
                names[story.phase],story.owner,s->car,story.roman,s->goal,s->speed,story.boarding);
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
    int renewed=0;
    if (story.phase==HOME) {
        if (fold_drive_distance(s->pos,home)>3.f) {fold_drive_fail("story-not-home");return;}
        if (!control || !FD0(IS_INTERIOR_SCENE) || FD(IS_CHAR_WAITING_FOR_WORLD_COLLISION,s->ped)) return;
        if (!connected) {
            gta4_input_inject_pad_motion(0,(const float[6]){0},0,0,-1);
            story.added=1;
            if (!gta4_sdl_get_xinput_state(0,&pad)) {fold_drive_fail("story-pad");return;}
        }
        story.packet=pad.packet_number;
        s->start=now;
        s->deadline=now+145000;
        story.since=now;
        memcpy(story.anchor,s->pos,12);
        story.phase=WALK;
    } else if (story.phase==WALK) {
        if (!control) {fold_drive_fail("story-control");return;}
        if (fold_drive_distance(s->pos,story.anchor)>=2.f) {
            memcpy(story.anchor,s->pos,12);
            story.since=now;
        }
        if (now-story.since>=12000) {fold_drive_fail("story-stuck");return;}
        if (distance<6.f) {fold_drive_fail("story-early");return;}
        float remaining=fold_drive_distance(s->pos,east);
        if (remaining<2.f && !FD0(IS_INTERIOR_SCENE)) {
            if (fold_drive_distance(s->pos,s->previous)<.06f) ++s->stable; else s->stable=0;
            if (s->stable>=5) {
                story.phase=EAST;
                story.since=now;
                s->deadline=now+15000;
            }
        } else s->stable=0;
        /* A street turn can take five seconds without gaining two
         * metres. Retry once per real advance, never extend either
         * the 12 s stuck timer or the original task's time budget. */
        if (now-story.since>=6000 && s->assigned<story.since && remaining>=2.f &&
            story.requested-remaining>=12.f && s->retries<4 && now-s->start<139000 &&
            fold_drive_distance(s->previous,s->pos)<.06f && !FD0(IS_INTERIOR_SCENE) &&
            !FD(IS_CHAR_WAITING_FOR_WORLD_COLLISION,s->ped)) {
            uint32_t status=fold_story_status(d,0x1b);
            uint32_t any=status==7 ? fold_story_status(d,UINT32_MAX) : status;
            s->assigned=now;
            renewed=status==1 || status==3 || (status==7 && (any==3 || any==7));
            if (renewed) ++s->retries;
#if defined(__ANDROID__)
            __android_log_print(ANDROID_LOG_INFO,"FoldDrive",
                "story walk ms=%llu task=%u any=%u left=%.2f gain=%.2f retry=%u",
                (unsigned long long)(now-s->start),status,any,remaining,
                story.requested-remaining,renewed ? s->retries : 0);
#endif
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
            story.phase=WAIT_INTRO;
            s->deadline=now+40000;
        } else if (distance<13.f) fold_story_push(d,dx,dy);
        else fold_drive_fail("story-direction");
    }
    if (story.phase==WALK && (now==s->start || renewed)) {
        story.requested=fold_drive_distance(s->pos,east);
        FD(STORY_NAV,s->ped,FD_F(east[0]),FD_F(east[1]),FD_F(east[2]),3,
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
                if (s->story==STORY_RIDE) {
                    story.phase=CAB_CUT;
                    s->deadline=now+300000;
                } else s->story_started=1;
            }
        } else if (story.intro) fold_drive_fail("story-cut-lost");
    }
    if (d->failed) return;
    s->sample=now;
    memcpy(s->previous,s->pos,12);
    if (story.held || story.phase==WAIT_INTRO) {
        if (!gta4_sdl_get_xinput_state(0,&pad) || pad.packet_number!=story.packet ||
            !!(pad.thumb_lx || pad.thumb_ly)!=story.held) {fold_drive_fail("story-pad");return;}
    }
    /* A cutscene can take ownership of the player. Never report the last
     * walk position as a fresh observation during the intro. */
    char line[180], pos[64]=",,";
    if (control>=0) snprintf(pos,sizeof(pos),"%.3f,%.3f,%.3f",s->pos[0],s->pos[1],s->pos[2]);
    int n=snprintf(line,sizeof(line),"%s,%llu,%u,%s,%d,%u,%u,%u,%d,%d\n",
                   renewed ? "renew" : names[story.phase],(unsigned long long)(now-s->start),s->frame,
                   pos,control,mission,count,cut,pad.thumb_lx,pad.thumb_ly);
    if (n<=0 || n>=(int)sizeof(line) || write(s->csv,line,n)!=n) fold_drive_fail("csv-write");
    else ++s->observations;
}
