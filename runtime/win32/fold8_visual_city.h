#pragma once
/* Private Mac street take. IV controls the actor, contacts, reactions,
 * ragdoll and camera. Switches are fixed before entering the street. */
#include "../motion/ce_stride.h"
#include "fold8_visual_sign.h"
#include "fold8_visual_shelter.h"
#include "fold8_visual_shelter_throw.h"
#include "../weather/iv_shelter_drips.h"

#ifdef GTA4_MAC_MODS
#include <libproc.h>
#include <sys/resource.h>
#include <unistd.h>

/* Sample the local process only. CPU across all threads and sampled
 * physical footprint include capture overhead, not GPU duration. */
static void city_usage(uint32_t ms) {
    struct rusage a;
    struct rusage_info_v0 b;
    if (getrusage(RUSAGE_SELF,&a) || proc_pid_rusage(getpid(),RUSAGE_INFO_V0,(rusage_info_t *)&b)) return;
    unsigned long long us=(a.ru_utime.tv_sec+a.ru_stime.tv_sec)*1000000ull+
                          a.ru_utime.tv_usec+a.ru_stime.tv_usec;
    PASS953_LOG("city_usage ms=%u cpu_us=%llu footprint=%llu",
                ms,us,(unsigned long long)b.ri_phys_footprint);
}
#endif

enum { CITY_STRIDE=1, CITY_SIGN=2, CITY_RAIN=3, CITY_SHELTER=4, CITY_DUKES=5, CITY_CROSSING=6,
       CITY_AVENUE=7, CITY_PUDDLE=8, CITY_HYDRANT=9, CITY_PARKED=10 };
static struct fold_city {
    int scene, mode, run, task, play, clearing, night_clock;
    unsigned commands, island_cap, island_event, pad_stage;
    uint32_t island_ms;
    uint32_t began, previous, usage, roam_ms;
    float x,y,z;
} city;

#include "fold8_visual_rain.h"
#include "fold8_visual_hydrant.h"
#include "fold8_visual_alarm.h"
#ifdef GTA4_MAC_FF512
#include "iv_ce_bindings.h"
extern unsigned gta4_ff_meter_view(unsigned frames);
#endif

/* CE 1.2.0.59 only. Read the same two preferences with or without FF.
 * The Mac loader verifies CE before this street can run. */
static void city_detail(uint32_t ms) {
    enum { texture=0x01AF0E8C, aniso=0x01AF0E90 };
#ifdef GTA4_MAC_FF512
    _Static_assert(texture==FF_PREF_TEXTURE_QUALITY && aniso==FF_PREF_ANISO_QUALITY,
                   "mismatched IV and FF graphics settings");
#endif
    PASS953_LOG("street_detail ms=%u texture=%u aniso=%u",ms,rd32(GVA(texture)),rd32(GVA(aniso)));
}

#ifdef FF_EMISSIVE_PHASE
/* FF 5.1.2 fixes.ixx, renderer material lists 4 and 5. Only change the
 * queued depth write during this visit. Preserve the depth test, other
 * passes, high cameras (QUB3D) and the intro. Never edit the materials. */
static unsigned ff_emissive_enabled, ff_emissive_changes;

unsigned gta4_ff_emissive_depth(unsigned group) {
    if (!__atomic_load_n(&ff_emissive_enabled,__ATOMIC_ACQUIRE) ||
        (group!=4 && group!=5)) return 1;
    uint32_t phase=rd32(GVA(FF_EMISSIVE_PHASE));
    if (!fold_trip_readable(phase,0x12c)) return 1;
    float z=rdf32(phase+0x128);
    if (!isfinite(z) || z>=3000.f ||
        !strncasecmp((const char *)GTA4_PTR(GVA(FF_EMISSIVE_CUTSCENE)),"intro",6)) return 1;
    __atomic_fetch_add(&ff_emissive_changes,1,__ATOMIC_RELAXED);
    return 0;
}
#endif

/* Free play never owns a traffic car. The separate short parking visit
 * has exactly one observed Sultan. Neither path clears a wanted level. */
static int city_roaming(void) {
    if (!city.began || !duel.street || pass953.traffic || duel.npc) return 0;
    if (city.scene==CITY_PARKED)
        return fold_parked_handle && fd_state.car==fold_parked_handle && pass953.vehicle &&
               pass953_object(rd32(GVA(0x01C722A4u)),fd_state.car)==pass953.vehicle;
    return city.scene==CITY_AVENUE && city.play && city.roam_ms && !pass953.vehicle && !fd_state.car;
}

/* This one crossing is on a locked island in the offline test slot.
 * Use the mission native for the visit. Keep the driver's wanted,
 * mission and player checks intact. Never change story progress. */
enum {
    FD_GET_MAX_WANTED_LEVEL=0x01541E20, /* 71755E9B */
    FD_SET_MAX_WANTED_LEVEL=0x01542970, /* 5D622498 */
    FD_CLEAR_WANTED_LEVEL=0x01541C50,   /* 205622AC */
    FD_APPLY_WANTED_LEVEL_CHANGE_NOW=0x01541B30 /* 705A6ED9 */
};

static unsigned shelter_cap(struct fold_drive_call *d) {
    uint32_t out=d->ctx+96;
    wr32(out,~0u);
    FD(GET_MAX_WANTED_LEVEL,out);
    return rd32(out);
}

static int shelter_visit(struct fold_drive_call *d) {
    if (city.island_cap || !gta4_dispatch_lookup(FD_GET_MAX_WANTED_LEVEL) ||
        !gta4_dispatch_lookup(FD_SET_MAX_WANTED_LEVEL) ||
        !gta4_dispatch_lookup(FD_CLEAR_WANTED_LEVEL) ||
        !gta4_dispatch_lookup(FD_APPLY_WANTED_LEVEL_CHANGE_NOW) || rd8(GVA(0x02246F73u))) return 0;
    unsigned cap=shelter_cap(d);
    if (d->failed || cap!=4) return 0; /* early-game test slot */
    city.island_cap=cap;
    FD(SET_MAX_WANTED_LEVEL,0);
    unsigned live=shelter_cap(d);
    PASS953_LOG("shelter_visit prior=%u active=%u",cap,live);
    return !d->failed && !live;
}

/* On this test slot the area script replaces the zero cap with six
 * stars on entry and about once per second. Admit only those transitions
 * on the scripted crossing. A different level, a short repetition,
 * leaving this pavement or taking control ends the experiment. */
static void shelter_arrival(struct fold_drive_call *d, uint32_t id) {
    if (!city.island_cap || city.island_event>=17 || city.play || city.scene!=CITY_SHELTER ||
        !city.began || id!=fd_state.id || !FD(IS_WANTED_LEVEL_GREATER,id,5)) return;
    uint32_t ms=rd32(GVA(0x01B035B4u));
    if ((!city.island_event && ms-city.began>500) ||
        (city.island_event && ms-city.island_ms<900) || ms-city.began>15100 ||
        !(fabsf(fd_state.pos[0]-130.8f)<4.25f && fabsf(fd_state.pos[1]-895.47f)<5.f) ||
        FD0(GET_MISSION_FLAG) || shelter_cap(d)!=6 || d->failed) return;
    city.island_event++;
    city.island_ms=ms;
    FD(CLEAR_WANTED_LEVEL,id);
    FD(SET_MAX_WANTED_LEVEL,0);
    FD(APPLY_WANTED_LEVEL_CHANGE_NOW,id);
    unsigned live=shelter_cap(d);
    PASS953_LOG("shelter_arrival ms=%u stars=6 active=%u",ms,live);
}

static void shelter_leave(struct fold_drive_call *d) {
    if (!city.island_cap) return;
    unsigned live=shelter_cap(d);
    if (!live && !d->failed) FD(SET_MAX_WANTED_LEVEL,city.island_cap);
    unsigned restored=shelter_cap(d);
    PASS953_LOG("shelter_leave active=%u restored=%u",live,restored);
    if (live || restored!=city.island_cap) fold_drive_fail("shelter-cap");
    city.island_cap=0;
}

/* manhat08.wpl #119. The two WPLs rotate the real instance by 180 degrees.
 * Keep the pavement path fixed in world coordinates. Never spawn the object
 * or change its collision. A reverse pass starts on the other side. */
static void shelter_stand(float p[3], int reverse) {
    p[0]=reverse ? 133.8f : 127.8f;
    p[1]=895.47f;
    p[2]=14.77f;
}

static void shelter_obstacles(struct fold_drive_call *d, uint32_t ms, float y, float floor) {
    /* Each ray stops short of the player start. Collision material and
     * position are observations, not proof of a particular pane or model. */
    for (int i=0;i<2;++i) {
        float side=i ? 1.f : -1.f;
        const float x=130.8008f, z=floor+1.35f;
        struct fold_survey_site hit={0};
        int found=survey_ray(d,x+side*1.50f,y,z,x-side*1.50f,y,z,&hit);
        PASS953_LOG("shelter_line ms=%u east=%d hit=%d x=%.4f y=%.4f z=%.4f mat=%u",
                    ms,i,found,hit.x,hit.y,hit.z,hit.material);
    }
}

static void shelter_walk(struct fold_drive_call *d,uint32_t ms,uint32_t elapsed) {
    int leg=(elapsed>=1500)+(elapsed>=8000);
    if (city.play || leg==city.task) return;
    float target[3];
    shelter_stand(target,leg==1 ? !duel.across : duel.across);
    /* A short CE deadline can snap a blocked walker to the requested
     * destination. Supersede or release the task before its timeout. */
    FD(TASK_GO_STRAIGHT_TO_COORD,fd_state.ped,FD_F(target[0]),FD_F(target[1]),FD_F(city.z+1.f),2,30000);
    ++city.commands;
    city.task=leg;
    PASS953_LOG("shelter_walk ms=%u leg=%d x=%.3f y=%.3f",ms,leg,target[0],target[1]);
}

static void city_clock_sample(const char *event, uint32_t ms) {
    PASS953_LOG("%s ms=%u hour=%u minute=%u wet=%.6f",event,ms,
                rd32(GVA(0x01C25848u)),rd32(GVA(0x01C2584Cu)),rdf32(GVA(0x01C6DE98u)));
}

static void city_input(float x, float y, int run) {
    if (city.play) return;
    ++city.commands;
    gta4_input_inject_pad_axis(0,0,x);
    gta4_input_inject_pad_axis(0,1,y);
    if (run!=city.run) {
        gta4_input_inject_pad_button(0,!!gta4_input_get_effective_swap(),run);
        city.run=run;
    }
}

#include "fold8_visual_parked.h"

/* Replay the ordinary controller in a recorded control. The hands-on
 * scene never enters this path. Only allow the triggers after CE confirms
 * that the player is actually carrying the brick. */
static void city_throw_pad(unsigned stage, uint32_t ms) {
    if (city.play || city.scene!=CITY_DUKES || city.mode!=16 || city.pad_stage==stage) return;
    city.pad_stage=stage;
    city_input(stage==1 ? .23f : 0,stage==1 ? -.56f : 0,0);
    gta4_input_inject_pad_button(0,4,stage==3);
    gta4_input_inject_pad_axis(0,4,stage==5 || stage==6 || stage==7 ? 1.f : 0);
    gta4_input_inject_pad_axis(0,5,stage==6 ? 1.f : 0);
    if (stage)
        PASS953_LOG("dukes_pad ms=%u stage=%u held=%d",ms,stage,
                    fold_sign.carried && !fold_sign.departed);
}

static void city_throw_replay(uint32_t t, uint32_t ms) {
    if (t<3300 || !fold_sign.phase) return;
    unsigned stage=t<3940 ? 1 : t<4700 ? 2 : t<4960 ? 3 : t<7100 ? 4 :
                   t<8350 ? 5 : t<8900 ? 6 : t<10100 ? 7 : 8;
    if ((stage==5 || stage==6) && (!fold_sign.carried || fold_sign.departed) &&
        city.pad_stage!=6) stage=8;
    if (stage>city.pad_stage) city_throw_pad(stage,ms);
}

static void city_release(struct fold_drive_call *d) {
#ifdef GTA4_MAC_FF512
    gta4_ff_meter_view(0);
#endif
#ifdef FF_EMISSIVE_PHASE
    __atomic_store_n(&ff_emissive_enabled,0,__ATOMIC_RELEASE);
#endif
    if ((city.scene==CITY_SHELTER && city.mode==1) || (city.scene==CITY_DUKES && (city.mode&2))) {
        int started=!!shelter_drips.fx;
        gta4_shelter_drips_release(d);
        PASS953_LOG("shelter_drips_end active=%d cleared=%d",started,!d->failed && !shelter_drips.fx);
    }
    shelter_leave(d);
    if (fold_parked_handle) {
        parked_release_pad();
        fold_parked_finish(d);
    }
    if (!city.scene) return;
    if (city.pad_stage) city_throw_pad(0,0);
    if (!city.play && (city.scene==CITY_STRIDE || city.scene==CITY_AVENUE || city.scene==CITY_PUDDLE))
        city_input(0,0,0);
    if (city.scene==CITY_AVENUE || city.scene==CITY_PARKED) gta4_street_fx_probe(0);
    if (city.scene==CITY_RAIN || city.scene==CITY_CROSSING || city.scene==CITY_HYDRANT) rain_release(d);
    if (city.scene==CITY_HYDRANT) hydrant=(struct hydrant_take){0};
    gta4_stride_sample(0,0,0);
    if (city.task && !city.play && FD(DOES_CHAR_EXIST,fd_state.ped) && !FD0(GET_MISSION_FLAG))
        FD(CLEAR_CHAR_TASKS,fd_state.ped);
    fold_visual_sign_finish(d);
    city=(struct fold_city){0};
}

/* Start and release a real run in view, resume and turn at full stick.
 * Keep movement identical at every setting, including the zero control. */
static void city_stride(uint32_t t, int across) {
    float side=across ? -1.f : 1.f;
    float x=0,y=0;
    int run=0;
    if (t>=800 && t<2900) {x=.8f*side;y=-.6f;run=1;}
    if (t>=4500 && t<6750) {y=-1;run=1;}
    if (t>=6900 && t<11400) {
        float a=fminf(1.f,(t-6900)*.0014f)*1.48f;
        if (t>=8700) a-=fminf(1.f,(t-8700)*.0012f)*2.7f;
        x=side*sinf(a);y=-cosf(a);run=1;
    }
    city_input(x,y,run);
}

/* Same occupied-slot convention as fold_park_others, with no ego car
 * to exclude. Counts cover the whole pool, not just visible traffic. */
static int city_loaded(uint32_t address) {
    uint32_t pool=rd32(GVA(address));
    if (!fold_trip_readable(pool,16) || !rd32(pool) || !rd32(pool+12)) return -1;
    uint32_t n=rd32(pool+8), tags=rd32(pool+4);
    if (!n || n>16384 || !fold_trip_readable(tags,n)) return -1;
    int total=0;
    for (uint32_t i=0;i<n;++i) total+=!(rd8(tags+i)&0x80);
    return total;
}

static int city_board(struct fold_drive_call *d, uint32_t ms) {
    struct fold_drive_state *s=&fd_state;
    int traffic=city.scene==CITY_CROSSING;
    /* A mounted board deflects the car before the contact can be observed.
     * Let CE solve the entire impact on both sides of this comparison. */
    const unsigned mode=traffic ? 3 : (city.mode==4 ? 2 : city.mode);
    if (traffic && s->car && !rain_car(d)) {fold_drive_fail("crossing-car");return -1;}
    int phase=traffic ? fold_visual_sign_traffic(d,ms,mode,city.x,city.y,city.z,s->car) :
                        fold_visual_sign_step(d,ms,mode,city.x,city.y,city.z);
    if (phase<0) {fold_drive_fail("sign-unavailable");return -1;}
    if (mode && !phase) return 0;
    if (!traffic) fold_visual_sign_watch(d,ms,0,0);
    if (!city.began) return 1;
    uint32_t t=ms-city.began;
    int task=(t>=900)+(t>=4300)+(t>=7600)+(t>=11100);
    if (!traffic && !city.play && task!=city.task) {
        float x=city.x+(city.mode==4 ? 1.65f : duel.across && !(task&1) ? 1.45f : 0);
        float y=city.y+((task&1) ? 1.10f : -2.85f);
        /* Supersede before the deadline. On timeout CE can warp across the prop. */
        FD(TASK_GO_STRAIGHT_TO_COORD,s->ped,FD_F(x),FD_F(y),FD_F(city.z+.98f),2,30000);
        ++city.commands;
        city.task=task;
        PASS953_LOG("sign_approach ms=%u leg=%d",ms,task);
    }
    uint32_t obj=fold_sign.board.object;
    if (obj && (!city.previous || ms-city.previous>=100) && fold_sign_has_matrix(obj)) {
        uint32_t mat=rd32(obj+0x20);
        PASS953_LOG("sign_position ms=%u phase=%d x=%.4f y=%.4f z=%.4f up=%.4f",
                    ms,phase,rdf32(mat+48),rdf32(mat+52),rdf32(mat+56),rdf32(mat+40));
    }
    return 1;
}

/* Keep the stock follow camera. Recheck the live surface before and
 * after the walk so the dock comparison can use the same event audit. */
static int city_puddle(struct fold_drive_call *d,uint32_t ms,int end) {
    const struct dock_lane *p=&dock_lanes[0];
    if (end && city.play) {
        /* The original point can be out of streaming range after a minute.
         * Keep the actual crossing flag. Never steer a player into the water. */
        PASS953_LOG("puddle_end ms=%u site=%u manual=1 crossed=%d",ms,p->id,docks.crossed);
        return 1;
    }
    struct fold_survey_site h;
    if (!survey_ray(d,p->x,p->y,p->z+1.85f,p->x,p->y,p->z-.3f,&h) ||
        !(fabsf(h.z-p->z)<=.09f) || (h.material!=96 && h.material!=97)) return 0;
    if (end) {
        PASS953_LOG("puddle_end ms=%u site=%u material=%u crossed=%d",ms,p->id,h.material,docks.crossed);
    } else {
        PASS953_LOG("puddle_start ms=%u site=%u material=%u x=%.3f y=%.3f z=%.3f",
                    ms,p->id,h.material,p->x,p->y,h.z);
        if (getenv("GTA4_MAC_FOOT_TRACE")) pass953_subject(3);
        else gta4_ripple_subject(3); /* No full frames or readback in the movie. */
    }
    return 1;
}

static void city_step(struct fold_drive_call *d,uint64_t now,uint32_t ms,const char *name) {
    struct fold_drive_state *s=&fd_state;
    int on_foot=!!FD(IS_CHAR_ON_FOOT,s->ped);
    if ((!on_foot && !city_roaming()) || FD0(GET_MISSION_FLAG)) {fold_drive_fail("city-control");return;}
    /* FoldDrive has just sampled the car. Preserve that position before
     * querying the player, who may still be on the pavement. */
    if (fold_parked_handle && fold_parked_handle==s->car) memcpy(parked.car,s->pos,sizeof(parked.car));
    fold_drive_position(d,0);
    if (s->error) return;
    if (!city.scene) {
        const char *option=getenv("GTA4_MAC_CITY_MODE");
        if (!option || !*option || strspn(option,"0123456789")!=strlen(option) ||
            strlen(option)>3) {fold_drive_fail("city-mode");return;}
        city.mode=atoi(option);
        if (!strcmp(name,"stride") && city.mode<=31) city.scene=CITY_STRIDE;
        else if (!strcmp(name,"sign") && city.mode<=4) city.scene=CITY_SIGN;
        else if (!strcmp(name,"rain") && city.mode<=255 && (!(city.mode&128) || (city.mode&32)) &&
                 (!(city.mode&64) || (city.mode&8))) city.scene=CITY_RAIN;
        else if (!strcmp(name,"shelter") && city.mode<=1) city.scene=CITY_SHELTER;
        else if (!strcmp(name,"dukes") && (city.mode<=4 || city.mode==8 || city.mode==16)) city.scene=CITY_DUKES;
        /* Preserve the FF tail-light reflection with the native plume
         * radius. Keep the larger plume selectable for comparison. */
        else if (!strcmp(name,"crossing") && (!city.mode || city.mode==15 || city.mode==47)) city.scene=CITY_CROSSING;
        else if (!strcmp(name,"avenue") && (!city.mode || city.mode==7 || city.mode==39)) city.scene=CITY_AVENUE;
        else if (!strcmp(name,"parked") && !duel.across && (!city.mode || city.mode==7)) city.scene=CITY_PARKED;
        else if (!strcmp(name,"puddle") && !duel.across && city.mode<=2) city.scene=CITY_PUDDLE;
        else if (!strcmp(name,"hydrant") && city.mode<=1) city.scene=CITY_HYDRANT;
        else {fold_drive_fail("city-name");return;}
        const char *input=getenv("GTA4_MAC_DUEL_INPUT");
        city.play=input && !strcmp(input,"play");
        const char *minutes=getenv("GTA4_MAC_ROAM_MINUTES");
        if (minutes) {
            if (!city.play || city.scene!=CITY_AVENUE ||
                (strcmp(minutes,"1") && strcmp(minutes,"5") && strcmp(minutes,"15"))) {
                fold_drive_fail("city-roam");return;
            }
            city.roam_ms=60000u*atoi(minutes);
        }
        if (city.play && getenv("GTA4_MAC_FOOT_TRACE")) {fold_drive_fail("puddle-input");return;}
        if (city.scene==CITY_DUKES && ((city.mode&1 && !city.play) || (city.mode>=4 && city.play))) {
            fold_drive_fail("dukes-input");return;
        }
        const char *display=getenv("GTA4_MAC_DISPLAY_GLASS");
        if (display && (strcmp(display,"1") || city.scene!=CITY_DUKES ||
                        (city.mode<4 && !(city.mode&1)))) {
            fold_drive_fail("dukes-display");return;
        }
        fold_dukes_display_pending=!!display;
        const char *block=getenv("GTA4_MAC_BLOCK_DRIVE");
        if (block) {
            if (city.play || city.scene!=CITY_PARKED ||
                (strcmp(block,"wait") && strcmp(block,"lights") && strcmp(block,"cabin"))) {
                fold_drive_fail("parked-input");return;
            }
            parked.block=!strcmp(block,"cabin") ? 3 : !strcmp(block,"lights") ? 2 : 1;
            PASS953_LOG("parked_block ms=%u option=%s",ms,block);
        }
        const char *sky=getenv("GTA4_MAC_CLEARING");
        if (sky) {
            if (city.scene!=CITY_AVENUE || duel.across || (city.play && city.roam_ms<300000) ||
                (strcmp(sky,"stock") && strcmp(sky,"fade"))) {
                fold_drive_fail("city-clearing");return;
            }
            city.clearing=1;
        }
        s->deadline=now+(city.roam_ms ? city.roam_ms+180000 : city.clearing ? 190000 : city.play ? 90000 :
                         parked.block ? 46000 : 36000);
        if (!city.roam_ms) {
            duel.weapon=fold_drive_out(d,FD_GET_CURRENT_CHAR_WEAPON,s->ped);
            if (duel.weapon) FD(SET_CURRENT_CHAR_WEAPON,s->ped,0,1);
        }
        city.x=s->pos[0];city.y=s->pos[1]+3.1f;
        if (city.scene==CITY_CROSSING) {
            float site[3];
            if (!rain_ground(d,site,7.f,.34f)) {fold_drive_fail("crossing-ground");return;}
            city.x=site[0];city.y=site[1];city.z=site[2];
            PASS953_LOG("crossing_site ms=%u x=%.3f y=%.3f z=%.3f rules=%u",
                        ms,city.x,city.y,city.z,(unsigned)rd16(GVA(0x020AC9C4u)));
        }
        if (city.scene==CITY_SHELTER) {
            float start[3];
            shelter_stand(start,duel.across);
            struct fold_survey_site floor;
            /* Sample clear pavement beside the standing player. */
            float side=start[1]-.85f;
            if (!survey_ray(d,start[0],side,start[2]+.35f,start[0],side,start[2]-2.5f,&floor) ||
                fabsf(floor.z-13.711f)>.85f || fabsf(floor.z+1.f-s->pos[2])>.55f) {
                fold_drive_fail("shelter-floor");return;
            }
            city.x=start[0];city.y=start[1];city.z=floor.z;
            PASS953_LOG("shelter_floor ms=%u x=%.3f y=%.3f z=%.3f mat=%u",
                        ms,city.x,city.y,city.z,floor.material);
            shelter_obstacles(d,ms,city.y,city.z);
            if (d->failed) {fold_drive_fail("shelter-check");return;}
        }
        if (city.scene==CITY_SIGN) {
            if (duel.across) city.x-=1.45f;
            struct fold_survey_site floor;
            if (!survey_ray(d,city.x,city.y,s->pos[2]+2,city.x,city.y,s->pos[2]-3,&floor) ||
                !isfinite(floor.z) || fabsf(floor.z-s->pos[2])>1.8f) {
                fold_drive_fail("sign-floor");return;
            }
            city.z=floor.z;
            PASS953_LOG("sign_floor ms=%u x=%.3f y=%.3f z=%.3f material=%u",
                        ms,city.x,city.y,city.z,floor.material);
        }
    }
    if ((city.scene==CITY_SIGN || city.scene==CITY_CROSSING) && city_board(d,ms)<=0) return;
    if ((city.scene==CITY_RAIN || city.scene==CITY_CROSSING) && !rain_scene(d,ms)) return;
    if (city.scene==CITY_HYDRANT && !hydrant_scene(d,ms)) return;
    if (city.scene==CITY_PARKED) {
        int ready=fold_parked_step(d,ms,0,!!city.began);
        if (ready<0) fold_drive_fail("parked-unavailable");
        if (ready<=0) return;
    }
    if (!city.began) {
        city.began=ms;
        PASS953_LOG("city_start ms=%u name=%s mode=%d across=%d",ms,name,city.mode,duel.across);
        if (city.clearing) {
            /* Keep this hour rainy. Requesting the next weather here can
             * apply the 49/60 blend immediately on the FF street. */
            FD(SET_TIME_OF_DAY,21,49);
            FD0(RELEASE_TIME_OF_DAY);
            if (d->failed) return;
        }
#ifdef FF_EMISSIVE_PHASE
        if (getenv("GTA4_MAC_FF_EMISSIVE")) {
            if (strcmp(getenv("GTA4_MAC_FF_EMISSIVE"),"1")) {fold_drive_fail("ff-emissive");return;}
            __atomic_store_n(&ff_emissive_changes,0,__ATOMIC_RELAXED);
            __atomic_store_n(&ff_emissive_enabled,1,__ATOMIC_RELEASE);
            PASS953_LOG("ff_emissive ms=%u changed=0",ms);
        }
#endif
        /* Observe the same vehicle-up ray that gates the water effect.
         * rain_release stops the observation at teardown. */
        if (city.scene==CITY_HYDRANT && !city.play) gta4_street_fx_probe(1);
        if (city.scene==CITY_PUDDLE && !city_puddle(d,ms,0)) {fold_drive_fail("puddle-floor");return;}
        if (city.scene==CITY_SHELTER) fold_shelter_observe(d,ms);
        if (city.scene==CITY_AVENUE || city.scene==CITY_PARKED) {
            if (pass953.traffic || duel.npc ||
                (city.scene==CITY_AVENUE ? pass953.vehicle || s->car : !city_roaming())) {
                fold_drive_fail("avenue-actors");return;
            }
            gta4_street_fx_probe(1);
            PASS953_LOG("avenue_start ms=%u rules=%u",ms,(unsigned)rd16(GVA(0x020AC9C4u)));
        }
        if (city.play) PASS953_LOG("city_play ms=%u roam_ms=%u",ms,city.roam_ms);
#ifdef GTA4_MAC_MODS
        gta4_win32_mod_selection_report();
        if (city.scene==CITY_STRIDE) fold_street_watch(ms);
#endif
    }
    const uint32_t t=ms-city.began;
    if (city.clearing==1 && rd32(GVA(0x01C25848u))==21 && rd32(GVA(0x01C2584Cu))==59) {
        /* Queue during normal clock advance, before 013BEABC consumes
         * the request when the minute blend wraps at the next hour. */
        FD(FORCE_WEATHER,1);
        if (d->failed) return;
        city.clearing=2;
        PASS953_LOG("clearing_request ms=%u t=%u",ms,t);
    }
    /* Retain the cold approach as well as a second block in live traffic.
     * The original 15 s cut ended while the first taxi was overtaking. */
    const uint32_t limit=city.roam_ms ? city.roam_ms : city.clearing ? 148000 : city.play ? 60000 :
                         parked.block ? 33000 :
                         (city.scene==CITY_AVENUE || city.scene==CITY_PARKED) ? 28500 : 15000;
    if (city.scene==CITY_PARKED && !parked_visit(d,ms,t,on_foot)) {
        fold_drive_fail("parked-trip");return;
    }
    if (city.scene==CITY_PUDDLE) {
        const struct dock_lane *p=&dock_lanes[0];
        if (fabsf(s->pos[0]-p->x)<.4f && fabsf(s->pos[1]-p->y)<.35f) docks.crossed=1;
        if (!city.play) city_input(0,t>=850 && t<7100 ? -.70f : 0,0);
        if (t>=limit && !city_puddle(d,ms,1)) {fold_drive_fail("puddle-changed");return;}
    }
    if (city.scene==CITY_SHELTER) {
        shelter_walk(d,ms,t);
        fold_shelter_step(d,ms);
        fold_shelter_glass(d,ms);
        if (city.mode==1) gta4_shelter_drips_step(d,duel.across);
    }
    if (city.scene==CITY_DUKES) {
        int replay=city.mode==16;
        int state=(city.mode==4 || city.mode==8) ? fold_dukes_test(d,ms,t,duel.across,city.mode,city.play) :
                                fold_dukes_step(d,ms,t,duel.across,replay || (city.mode&1));
        if (state<0) {fold_drive_fail("dukes-shelter");return;}
        if (replay && state>0) city_throw_replay(t,ms);
        if (city.mode&2) gta4_shelter_drips_step(d,duel.across);
    }
#ifdef GTA4_MAC_MODS
    if (!city.usage || ms-city.usage>=1000 || t>=limit) {
        if (city.scene==CITY_AVENUE || city.scene==CITY_PARKED) {
            PASS953_LOG("avenue ms=%u cars=%d people=%d traffic=%.4f parked=%.4f",
                        ms,city_loaded(0x01C722A4u),city_loaded(0x02246F1Cu),
                        rdf32(GVA(0x019CFFACu)),rdf32(GVA(0x019CFFB0u)));
            gta4_street_fx_report(ms);
            if (city.night_clock) city_clock_sample("night_clock",ms);
            if (city.clearing && t<=150000)
                PASS953_LOG("clearing ms=%u hour=%u minute=%u old=%u next=%u blend=%.6f wet=%.6f",
                            ms,rd32(GVA(0x01C25848u)),rd32(GVA(0x01C2584Cu)),
                            rd32(GVA(0x01C6DE80u)),rd32(GVA(0x01C6DE84u)),
                            rdf32(GVA(0x01C6DE94u)),rdf32(GVA(0x01C6DE98u)));
        }
        city_usage(ms);
        city.usage=ms;
    }
#endif
    if (city.scene==CITY_STRIDE || city.scene==CITY_CROSSING || city.scene==CITY_AVENUE || city.scene==CITY_PARKED ||
        (city.scene==CITY_HYDRANT && city.mode)) {
        if (city.scene==CITY_STRIDE && !city.play) city_stride(t,duel.across);
        if (city.scene==CITY_AVENUE && !city.play) {
            /* The timed avenue walk can stop half a metre apart. During
             * a clearing comparison stay at the original painted line. */
            int run=!city.clearing && t>=4750 && t<7750;
            int walk=!city.clearing && ((t>=850 && t<4750) || (t>=9200 && t<13100) ||
                                         (t>=15900 && t<25400));
            city_input(0,run ? -1.f : walk ? -.70f : 0,run);
        }
        int safe=on_foot && FD(IS_PLAYER_CONTROL_ON,s->id) && !FD(IS_PED_RAGDOLL,s->ped) &&
                 ((!city.roam_ms && city.scene!=CITY_HYDRANT && city.scene!=CITY_PARKED) ||
                  !FD(IS_CHAR_GETTING_UP,s->ped)) &&
                 !FD(IS_CHAR_IN_MELEE_COMBAT,s->ped) && !fold_drive_out(d,FD_GET_CURRENT_CHAR_WEAPON,s->ped);
        int stride=city.scene==CITY_STRIDE ? city.mode : (city.mode ? 15 : 0);
        gta4_stride_sample(duel_object(s->ped),ms,safe ? stride : 0);
    }
    if (!city.previous || ms-city.previous>=100) {
        PASS953_LOG("city_pos ms=%u t=%u x=%.3f y=%.3f z=%.3f applied=%u foot=%d",
                    ms,t,s->pos[0],s->pos[1],s->pos[2],gta4_stride_applied(),on_foot);
        city.previous=ms;
    }
    if (t>=limit) {
        if (city.scene==CITY_SHELTER) {
            fold_shelter_observe(d,ms);
            fold_shelter_glass(d,ms);
        }
        if (city.scene==CITY_DUKES) {
            fold_shelter_observe_at(d,ms,&fold_dukes_stop);
            fold_shelter_glass(d,ms);
        }
#ifdef GTA4_MAC_MODS
        gta4_win32_mod_selection_report();
        if (city.scene==CITY_STRIDE) fold_street_watch(ms);
#endif
#ifdef FF_EMISSIVE_PHASE
        if (__atomic_exchange_n(&ff_emissive_enabled,0,__ATOMIC_ACQ_REL))
            PASS953_LOG("ff_emissive ms=%u changed=%u",ms,
                        __atomic_load_n(&ff_emissive_changes,__ATOMIC_RELAXED));
#endif
        PASS953_LOG("city_end ms=%u t=%u applied=%u commands=%u",ms,t,gta4_stride_applied(),city.commands);
        s->complete=1;
    }
}
