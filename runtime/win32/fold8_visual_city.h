#pragma once
/* Private Mac street take. IV controls the actor, contacts, reactions,
 * ragdoll and camera. Switches are fixed before entering the street. */
#include "../motion/ce_stride.h"
#include "fold8_visual_sign.h"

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

enum { CITY_STRIDE=1, CITY_SIGN=2, CITY_RAIN=3 };
static struct fold_city {
    int scene, mode, run, task, play;
    unsigned commands;
    uint32_t began, previous, usage;
    float x,y,z;
} city;

#include "fold8_visual_rain.h"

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

static void city_release(struct fold_drive_call *d) {
    if (!city.scene) return;
    if (!city.play && city.scene==CITY_STRIDE) city_input(0,0,0);
    if (city.scene==CITY_RAIN) rain_release(d);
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

static int city_board(struct fold_drive_call *d, uint32_t ms) {
    struct fold_drive_state *s=&fd_state;
    const unsigned mode=city.mode==4 ? 2 : city.mode;
    int phase=fold_visual_sign_step(d,ms,mode,city.x,city.y,city.z);
    if (phase<0) {fold_drive_fail("sign-unavailable");return -1;}
    if (mode && !phase) return 0;
    fold_visual_sign_watch(d,ms,0,0);
    if (!city.began) return 1;
    uint32_t t=ms-city.began;
    int task=(t>=900)+(t>=4300)+(t>=7600)+(t>=11100);
    if (!city.play && task!=city.task) {
        float x=city.x+(city.mode==4 ? 1.65f : duel.across && !(task&1) ? 1.45f : 0);
        float y=city.y+((task&1) ? 1.10f : -2.85f);
        FD(TASK_GO_STRAIGHT_TO_COORD,s->ped,FD_F(x),FD_F(y),FD_F(city.z+.98f),2,3000);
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

static void city_step(struct fold_drive_call *d,uint64_t now,uint32_t ms,const char *name) {
    struct fold_drive_state *s=&fd_state;
    if (!FD(IS_CHAR_ON_FOOT,s->ped) || FD0(GET_MISSION_FLAG)) {fold_drive_fail("city-control");return;}
    fold_drive_position(d,0);
    if (s->error) return;
    if (!city.scene) {
        const char *option=getenv("GTA4_MAC_CITY_MODE");
        if (!option || !*option || strspn(option,"0123456789")!=strlen(option) ||
            strlen(option)>2) {fold_drive_fail("city-mode");return;}
        city.mode=atoi(option);
        if (!strcmp(name,"stride") && city.mode<=31) city.scene=CITY_STRIDE;
        else if (!strcmp(name,"sign") && city.mode<=4) city.scene=CITY_SIGN;
        else if (!strcmp(name,"rain") && city.mode<=63) city.scene=CITY_RAIN;
        else {fold_drive_fail("city-name");return;}
        const char *input=getenv("GTA4_MAC_DUEL_INPUT");
        city.play=input && !strcmp(input,"play");
        s->deadline=now+(city.play ? 90000 : 36000);
        duel.weapon=fold_drive_out(d,FD_GET_CURRENT_CHAR_WEAPON,s->ped);
        if (duel.weapon) FD(SET_CURRENT_CHAR_WEAPON,s->ped,0,1);
        city.x=s->pos[0];city.y=s->pos[1]+3.1f;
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
    if (city.scene==CITY_SIGN && city_board(d,ms)<=0) return;
    if (city.scene==CITY_RAIN && !rain_scene(d,ms)) return;
    if (!city.began) {
        city.began=ms;
        PASS953_LOG("city_start ms=%u name=%s mode=%d across=%d",ms,name,city.mode,duel.across);
        if (city.play) PASS953_LOG("city_play ms=%u",ms);
#ifdef GTA4_MAC_MODS
        gta4_win32_mod_selection_report();
#endif
    }
    const uint32_t t=ms-city.began;
    const uint32_t limit=city.play ? 60000 : 15000;
#ifdef GTA4_MAC_MODS
    if (!city.usage || ms-city.usage>=1000 || t>=limit) {
        city_usage(ms);
        city.usage=ms;
    }
#endif
    if (city.scene==CITY_STRIDE) {
        if (!city.play) city_stride(t,duel.across);
        int safe=FD(IS_PLAYER_CONTROL_ON,s->id) && !FD(IS_PED_RAGDOLL,s->ped) &&
                 !FD(IS_CHAR_IN_MELEE_COMBAT,s->ped) && !fold_drive_out(d,FD_GET_CURRENT_CHAR_WEAPON,s->ped);
        gta4_stride_sample(duel_object(s->ped),ms,safe ? city.mode : 0);
    }
    if (!city.previous || ms-city.previous>=100) {
        PASS953_LOG("city_pos ms=%u t=%u x=%.3f y=%.3f z=%.3f applied=%u",
                    ms,t,s->pos[0],s->pos[1],s->pos[2],gta4_stride_applied());
        city.previous=ms;
    }
    if (t>=limit) {
#ifdef GTA4_MAC_MODS
        gta4_win32_mod_selection_report();
#endif
        PASS953_LOG("city_end ms=%u t=%u applied=%u commands=%u",ms,t,gta4_stride_applied(),city.commands);
        s->complete=1;
    }
}
