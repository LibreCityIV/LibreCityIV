#pragma once
/* Only in the opt-in CE diagnostic build. Uses FoldDrive's private stack,
 * script thread, world checks and cleanup. Optional bounded shot list. */
#include <errno.h>
#include <stdlib.h>
#include "fold8_scene.h"
#include "../host/fold8_trial.h"
#ifdef GTA4_TRIAL_LOG
#define PASS953_LOG(...) GTA4_TRIAL_LOG(__VA_ARGS__)
#else
#define PASS953_LOG(...) ((void)0)
#endif

enum fold_pass953_native {
    FD_SET_CAR_DENSITY_MULTIPLIER = 0x015574E0, /* 0AA73A12 */
    FD_SET_PARKED_CAR_DENSITY_MULTIPLIER = 0x01557AF0, /* 010C7044 */
    FD_CLEAR_AREA_OF_CARS = 0x01524040, /* 24367E48 */
    FD_CHANGE_CAR_COLOUR = 0x01555280, /* 06441EAF */
    FD_HIDE_HUD_AND_RADAR_THIS_FRAME = 0x0151CC30, /* 60320FEB */
    FD_REQUEST_CAR_RECORDING = 0x01557210, /* 041D045B */
    FD_HAS_CAR_RECORDING_BEEN_LOADED = 0x015565C0, /* 453F587D */
    FD_START_PLAYBACK_RECORDED_CAR = 0x015580A0, /* 53335A45 */
    FD_IS_PLAYBACK_GOING_ON_FOR_CAR = 0x01556D00, /* 375F145D */
    FD_STOP_PLAYBACK_RECORDED_CAR = 0x01558180, /* 71C91921 */
    FD_REMOVE_CAR_RECORDING = 0x015571C0, /* 484964FE */
    FD_GET_POSITION_OF_CAR_RECORDING_AT_TIME = 0x01556140, /* 03B37165 */
    FD_GET_TOTAL_DURATION_OF_CAR_RECORDING = 0x01556400, /* 5F8C3937 */
    FD_GET_CURRENT_PLAYBACK_NUMBER_FOR_CAR = 0x01555D90, /* 678813A4 */
    FD_FIND_TIME_POSITION_IN_RECORDING = 0x015557D0, /* 08D25912 */
    FD_CREATE_CAM = 0x01516930, /* 694A0DC1 */
    FD_DOES_CAM_EXIST = 0x015169E0, /* 46953225 */
    FD_SET_CAM_POS = 0x015175B0, /* 152F6314 */
    FD_POINT_CAM_AT_COORD = 0x01516FF0, /* 4496175C */
    FD_SET_CAM_FOV = 0x01517380, /* 55D470C2 */
    FD_SET_CAM_ACTIVE = 0x01517230, /* 43E42686 */
    FD_SET_CAM_PROPAGATE = 0x015175F0, /* 44414E60 */
    FD_ACTIVATE_SCRIPTED_CAMS = 0x015165D0, /* 3EBE11B9 */
    FD_IS_CAM_ACTIVE = 0x01516DB0, /* 348D7AF5 */
    FD_IS_CAM_PROPAGATING = 0x01516E30, /* 7EAC3387 */
    FD_GET_ROOT_CAM = 0x01516CB0, /* 75E005F1 */
    FD_GET_CAM_POS = 0x01516BB0, /* 60C22E93 */
    FD_GET_CAM_FOV = 0x01516B30, /* 7BF4652D */
    FD_DESTROY_CAM = 0x01516980, /* 14334EEE */
    FD_GET_CURRENT_WEATHER = 0x015243D0, /* 27E421EA */
    FD_FORCE_WEATHER = 0x01524290, /* 7EFB5077 */
    FD_SET_TIME_OF_DAY = 0x01567270, /* 52100540 */
    FD_GET_TIME_OF_DAY = 0x01567240, /* 384B3876 */
    FD_GET_GAME_TIMER = 0x015244D0, /* 022B2DA9 */
    FD_TASK_GO_STRAIGHT_TO_COORD = 0x01549A50, /* 19591255 */
    FD_SWITCH_PED_TO_RAGDOLL = 0x01532950, /* 1A0F56C5 */
    FD_IS_CHAR_GETTING_UP = 0x01548D20, /* 4A906237 */
    FD_IS_PED_RAGDOLL = 0x01530230, /* 3E251ADE */
};

extern int gta4_pass953_arm(uint32_t game_ms);
extern uint32_t gta4_pass953_photo(uint32_t slot, uint32_t count);
extern int gta4_trial_weather(int stage, int dry);
static void fold_survey_reset(void);

#ifdef GTA4_MAC_VISUAL
#include "fold8_visual_camera.h"
#endif
#ifdef GTA4_MAC_DUEL_PROBE
static void fold_visual_melee_reset(void);
#endif
static struct pass953_state {
#ifdef GTA4_MAC_VISUAL
    struct fold_visual_camera visual;
#endif
    uint32_t cam, vehicle, play, game_ms, captured;
    int requested, activated, started, traffic;
    uint32_t random_density, parked_density;
    int actors, dry, walking, falling, clearing;
    int compare, survey, docks, film, curve, stride;
    uint32_t transition_ms, transition_hour;
    uint32_t stages, shots;
    uint32_t since, next_note, crossed;
    uint32_t scans, hits, puddles, centre;
    float eye[3], fov;
    struct fold_scene scene;
    unsigned take, poses;
    float expected[3];
    int moved;
} pass953;
static const float pass953_eye[3] = {917,-561,15.2f};
static const float pass953_origin[3] = {858.914f,-573.987f,13.416f};
static const float pass953_gate[3] = {911.105f,-554.148f,13.708f};

/* The FX callback may run outside the pump. Count raw calls, never infer
 * the number of distinct wheels, emitted waves or pixels from this. */
static uint32_t pass953_vehicle, pass953_wet, pass953_tracking_car, pass953_curve_car;
int gta4_pass953_wet(uint32_t vehicle, float x, float y, float z) {
    if (vehicle && vehicle==__atomic_load_n(&pass953_curve_car,__ATOMIC_ACQUIRE))
        return x>=897 && x<=919 && y>=-566 && y<=-545 && z>=12 && z<=15;
    if (vehicle && vehicle==__atomic_load_n(&pass953_tracking_car,__ATOMIC_ACQUIRE))
        return x>=855 && x<=894 && y>=-580 && y<=-566 && z>=12 && z<=15;
    if (!vehicle || vehicle != __atomic_load_n(&pass953_vehicle,__ATOMIC_ACQUIRE) ||
        !(fold_drive_distance((float[]){x,y,z},pass953_gate) <= 4.f)) return 0;
    __atomic_fetch_add(&pass953_wet,1,__ATOMIC_RELAXED);
    return 1;
}
static void pass953_docks_reset(void);
#if defined(__ANDROID__) || defined(GTA4_MAC_VISUAL)
extern void gta4_ripple_subject(int value);
extern uint32_t gta4_pass953_step(uint32_t game_ms);
static int pass953_await_step;
void gta4_pass953_player_step(uint32_t ms,unsigned material,unsigned serial,unsigned mode) {
    if (mode>=2 && mode<=4 && (material==96 || material==97) && __atomic_exchange_n(&pass953_await_step,0,__ATOMIC_ACQ_REL)) {
        uint32_t first=gta4_pass953_step(ms);
        PASS953_LOG("foot_capture first=%u ms=%u material=%u step=%u trigger=contact",first,ms,material,serial);
    }
}
static void pass953_subject(int subject) {
    __atomic_store_n(&pass953_await_step,subject==3,__ATOMIC_RELEASE);
    gta4_ripple_subject(subject);
}
#else
static void pass953_subject(int subject) {(void)subject;}
#endif
static void fold_pass953_reset(void) {
#ifdef GTA4_MAC_DUEL_PROBE
    fold_visual_melee_reset();
#endif
    pass953_subject(0);
    pass953_docks_reset();
    fold_survey_reset();
    gta4_trial_weather(-1,0);
    __atomic_store_n(&pass953_vehicle,0,__ATOMIC_RELEASE);
    __atomic_store_n(&pass953_curve_car,0,__ATOMIC_RELEASE);
    __atomic_store_n(&pass953_tracking_car,0,__ATOMIC_RELEASE);
    __atomic_store_n(&pass953_wet,0,__ATOMIC_RELAXED);
    pass953=(struct pass953_state){0};
}

static int fold_pass953_open(int dir, uint64_t now) {
    struct stat st;
    const char *names[]={"fold-watch","fold-pass953","fold-pass953-actors","fold-pass953-dry",
                         "fold-pass953-compare","fold-pass953-survey","fold-pass953-docks","fold-pass953-film",
                         "fold-pass953-transition","fold-pass953-transition-long","fold-pass953-stride"};
    int flags[sizeof(names)/sizeof(*names)]={0};
    for (unsigned i=0;i<sizeof(names)/sizeof(*names);++i) {
        if (fstatat(dir,names[i],&st,AT_SYMLINK_NOFOLLOW)) {
            if (i<2 || errno!=ENOENT) return 0;
            continue;
        }
        if (!S_ISREG(st.st_mode) || st.st_size || st.st_uid!=getuid() || st.st_nlink!=1) return 0;
        flags[i]=1;
    }
    const char *conflicts[]={"fold-drive","fold-play","fold-capture","fold-pass953.result",
                             "fold-pass953.csv","fold-pass953.result.tmp"};
    for (unsigned i=0;i<sizeof(conflicts)/sizeof(*conflicts);++i)
        if (!fstatat(dir,conflicts[i],&st,AT_SYMLINK_NOFOLLOW) || errno!=ENOENT) return 0;
    if ((flags[2] && (flags[4] || flags[5])) || (flags[5] && !flags[4])) return 0;
    if (flags[6] && (flags[2] || flags[3] || flags[4])) return 0;
    if (flags[7] && (flags[5] || flags[2] || (flags[3] && !flags[4]))) return 0;
#if defined(GTA4_MAC_VISUAL) || defined(FOLD_TRANSITION_TEST)
    if ((flags[8] && !(flags[3] && flags[4] && flags[7])) || (flags[9] && !flags[8])) return 0;
#else
    if (flags[8] || flags[9]) return 0;
#endif
#if defined(GTA4_MAC_VISUAL) || defined(FOLD_DOCKS_TEST)
    if (flags[10] && !(flags[6] && flags[7])) return 0;
#else
    if (flags[10]) return 0;
#endif
    if (!fold_scene_read(dir,flags[2] && !flags[3],&pass953.scene)) return 0;
    if (unlinkat(dir,"fold-pass953",0)) return 0;
    pass953.actors=flags[2];
    pass953.dry=flags[3];
    pass953.compare=flags[4];
    pass953.survey=flags[5];
    pass953.docks=flags[6];
    pass953.film=flags[7];
    pass953.stride=flags[10];
    if (flags[8]) {
        /* The long take begins after the streetlights turn on at 22:00. */
        pass953.transition_ms=flags[9] ? 118000 : 42000;
        pass953.transition_hour=flags[9] ? 22 : 21;
    }
    pass953.curve=pass953.film && !pass953.docks && !pass953.compare;
    if (pass953.docks || pass953.curve) pass953_subject(1);
    fd_state.dir=dir;
    fd_state.pass953=1;
    fd_state.deadline=now+15000;
    fd_state.csv=openat(dir,"fold-pass953.csv",O_CREAT|O_EXCL|O_WRONLY|O_NOFOLLOW|O_CLOEXEC,0600);
    static const char header[]="phase,frame,game_ms,car,play_ms,x,y,z,speed,cam_x,cam_y,cam_z,fov,weather,wet\n";
    if (fd_state.csv<0 || write(fd_state.csv,header,sizeof(header)-1)!=sizeof(header)-1) {
        fold_drive_fail("csv-open");
        fold_drive_finish(now);
    }
    return 1;
}

/* Validate before CE's tag lookup (which assumes a bounded, signed index). */
static uint32_t pass953_object(uint32_t pool, uint32_t handle) {
    if ((int32_t)handle<0 || !fold_trip_readable(pool,16)) return 0;
    uint32_t i=handle>>8, tags=rd32(pool+4), stride=rd32(pool+12);
    if (!rd32(pool) || !stride || i>=rd32(pool+8) || !fold_trip_readable(tags,i+1) ||
        rd8(tags+i)!=(uint8_t)handle) return 0;
    uint64_t addr=rd32(pool)+(uint64_t)i*stride;
    return addr<=UINT32_MAX && fold_trip_readable((uint32_t)addr,4) ? (uint32_t)addr : 0;
}
static uint32_t pass953_camera(uint32_t handle) {
    return pass953_object(rd32(GVA(0x01C8B1A0u)),handle);
}
static int pass953_cam_idle(void) {
    return !rd8(GVA(0x01C1E932u)) && !rd8(GVA(0x01C1E930u)) &&
           (int32_t)rd32(GVA(0x01C1E92Cu))<0;
}
static float pass953_number(uint32_t raw) {
    float x;
    memcpy(&x,&raw,4);
    return x;
}
static int pass953_point(struct fold_drive_call *d, float ms, const float target[3]) {
    uint32_t out=d->ctx+96;
    memset(GTA4_PTR(out),0,12);
    FD(GET_POSITION_OF_CAR_RECORDING_AT_TIME,953,FD_F(ms),out);
    /* A vector return normally needs scrNativeCallContext's copy-out. The
     * lifted thunk writes the staged vector over its now-consumed arguments. */
    if (d->failed || rd32(d->ctx+12)!=1 || rd32(d->ctx+16)!=out) return 0;
    float xyz[3];
    memcpy(xyz,GTA4_PTR(d->ctx+32),sizeof(xyz));
    return fold_drive_distance(xyz,target)<.1f;
}
static int pass953_route(struct fold_drive_call *d) {
    return fabsf(pass953_number(FD(GET_TOTAL_DURATION_OF_CAR_RECORDING,953))-5451.f)<.1f &&
           pass953_point(d,0,pass953_origin) && pass953_point(d,4201.f,pass953_gate);
}
static void pass953_aim(struct fold_drive_call *d, uint32_t cam, const float eye[3],
                        float x, float y, float z) {
#ifdef GTA4_MAC_VISUAL
    struct fold_visual_camera *v=&pass953.visual;
    if (eye!=v->base) memcpy(v->base,eye,sizeof v->base);
    v->subject[0]=x; v->subject[1]=y; v->subject[2]=z;
    if (!fold_visual_offset(v)) {fold_drive_fail("camera-distance");return;}
    eye=v->eye; x=v->target[0]; y=v->target[1]; z=v->target[2];
#endif
    FD(SET_CAM_POS,cam,FD_F(eye[0]),FD_F(eye[1]),FD_F(eye[2]));
    FD(POINT_CAM_AT_COORD,cam,FD_F(x),FD_F(y),FD_F(z));
}

#ifdef GTA4_MAC_VISUAL
static void pass953_adjust(struct fold_drive_call *d, uint64_t now) {
    struct fold_visual_camera *v=&pass953.visual;
    if (now<v->next) return;
    v->next=now+100;
    int values[7]={0};
    if (!fold_visual_command(fd_state.dir,values)) {
        if (!v->invalid) PASS953_LOG("camera status=rejected ms=%u",pass953.game_ms);
        v->invalid=1;
        return;
    }
    v->invalid=0;
    if (!memcmp(values,v->command,sizeof values)) return;
    uint32_t cam=pass953.cam;
    if (!pass953_camera(cam) || !FD(DOES_CAM_EXIST,cam)) {fold_drive_fail("camera-lost");return;}
    memcpy(v->command,values,sizeof values);
    pass953_aim(d,cam,v->base,v->subject[0],v->subject[1],v->subject[2]);
    if (d->failed || fd_state.error) return;
    FD(SET_CAM_FOV,cam,FD_F(values[6] ? .1f*values[6] : 50.f));
    PASS953_LOG("camera status=applied ms=%u dx=%d dy=%d dz=%d tx=%d ty=%d tz=%d fov10=%d",
                pass953.game_ms,values[0],values[1],values[2],values[3],values[4],values[5],values[6]);
}

static void pass953_trajectory(void) {
    const struct fold_drive_state *s=&fd_state;
    int car=s->car && (!pass953.since || pass953.curve || pass953.docks);
    uint32_t pool=rd32(car ? GVA(0x01C722A4u) : GVA(0x02246F1Cu));
    uint32_t ptr=pass953_object(pool,car ? s->car : s->ped);
    if (!ptr || !fold_trip_readable(ptr,0x24)) return;
    uint32_t m=rd32(ptr+0x20);
    if (!fold_trip_readable(m,0x3c)) return;
    const float *eye=pass953.eye, *target=pass953.visual.target;
    PASS953_LOG("trajectory ms=%u role=%s x=%.4f y=%.4f z=%.4f eye_x=%.4f eye_y=%.4f eye_z=%.4f "
                "target_x=%.4f target_y=%.4f target_z=%.4f fov=%.2f",
                pass953.game_ms,car ? "car" : "player",rdf32(m+0x30),rdf32(m+0x34),rdf32(m+0x38),
                eye[0],eye[1],eye[2],target[0],target[1],target[2],pass953.fov);
}
#endif

static int pass953_view(struct fold_drive_call *d) {
    uint32_t out=d->ctx+96, cam=pass953.cam;
    if (!pass953_camera(cam) || !FD(DOES_CAM_EXIST,cam) || !FD(IS_CAM_ACTIVE,cam) ||
        !FD(IS_CAM_PROPAGATING,cam) || !rd8(GVA(0x01C1E932u)) ||
        !fold_trip_readable(rd32(GVA(0x019CE49Cu)),4)) return 0;
    wr32(out,UINT32_MAX);
    FD(GET_ROOT_CAM,out);
    uint32_t root=rd32(out);
    if (!pass953_camera(root) || !FD(DOES_CAM_EXIST,root)) return 0;
    for (unsigned i=0;i<3;i++) wr32(out+4*i,0x7FC00000u);
    FD(GET_CAM_POS,root,out,out+4,out+8);
    memcpy(pass953.eye,GTA4_PTR(out),12);
    pass953.fov=pass953_number(fold_drive_out(d,FD_GET_CAM_FOV,root));
    wr32(out,UINT32_MAX);
    FD(GET_CURRENT_WEATHER,out);
    int running=pass953.transition_ms && pass953.stages==2;
    if (rd32(out)!=(pass953.clearing ? 1u : 4u) && !(running && rd32(out)==1)) return 0;
    wr32(out,UINT32_MAX); wr32(out+4,UINT32_MAX);
    FD(GET_TIME_OF_DAY,out,out+4);
    if (pass953.transition_ms && pass953.moved) {
        uint32_t h=rd32(out), m=rd32(out+4), start=pass953.transition_hour;
        if (running ? !((h==start && m==59) || (h==start+1 && m<60)) : !(h==start && m==58)) return 0;
    } else if (rd32(out)!=(pass953.film && pass953.dry && pass953.moved ? 22u : 14u) || rd32(out+4)!=49) return 0;
    wr32(out,UINT32_MAX);
    FD(GET_GAME_TIMER,out);
    pass953.game_ms=rd32(out);
    const float *expected=pass953.moved ? pass953.expected : pass953_eye;
    float fov=50.f;
#ifdef GTA4_MAC_VISUAL
    expected=pass953.visual.eye;
    if (pass953.visual.command[6]) fov=.1f*pass953.visual.command[6];
    if (!d->failed && pass953.game_ms!=UINT32_MAX) pass953_trajectory();
#endif
    return !d->failed && pass953.game_ms!=UINT32_MAX &&
           fold_drive_distance(pass953.eye,expected)<=.35f && fabsf(pass953.fov-fov)<=1.f;
}
static void pass953_note(const char *phase) {
    struct fold_drive_state *s=&fd_state;
    char line[256];
    int n=snprintf(line,sizeof(line),"%s,%u,%u,%u,%u,%.4f,%.4f,%.4f,%.3f,%.4f,%.4f,%.4f,%.3f,4,%u\n",
            phase,s->frame,pass953.game_ms,s->car,pass953.play,s->pos[0],s->pos[1],s->pos[2],s->speed,
            pass953.eye[0],pass953.eye[1],pass953.eye[2],pass953.fov,
            __atomic_load_n(&pass953_wet,__ATOMIC_RELAXED));
    if (n<=0 || n>=(int)sizeof(line) || write(s->csv,line,n)!=n) fold_drive_fail("csv-write");
}

static int pass953_owns_slot(uint32_t vehicle) {
    for (unsigned i=0;i<24;i++)
        if (rd8(GVA(0x01FE7890u)+i) && rd32(GVA(0x01FE7650u)+4*i)==vehicle) return 1;
    return 0;
}

/* Survey the nearby foot-water FX observed in the off take. Same CE query as the
 * puddle edge probe, with a longer vertical line. Four rays per poll.
 * The caller is already inside FoldDrive's guarded main-thread stack. */
void L_00E57C10(CPU *c);
void L_013E4510(CPU *c);
static void pass953_ground(struct fold_drive_call *d) {
    if (pass953.scans>=441 || !rd32(GVA(0x01C49C78u))) return;
    CPU *c=d->cpu;
    uint32_t tmp=(d->ctx-128u)&~15u, hit=tmp+16;
    for (unsigned i=0;i<4 && pass953.scans<441;i++) {
        unsigned n=pass953.scans++;
        float x=924.937f+((int)(n%21)-10)*.5f, y=-550.577f+((int)(n/21)-10)*.5f;
        c->esp=tmp;
        c->ecx=hit;
        push32(c,0x0165DB4Du);
        L_00E57C10(c);
        if (c->esp!=tmp) goto failed;
        wrf32(tmp,x); wrf32(tmp+4,y); wrf32(tmp+8,15.25f);
        push32(c,4); push32(c,6); push32(c,hit); push32(c,0);
        push32(c,FD_F(12.25f)); push32(c,tmp); push32(c,0x0165DB9Eu);
        L_013E4510(c);
        if (c->esp!=tmp-24) goto failed;
        if (!R8L(c->eax)) continue;
        ++pass953.hits;
        unsigned mat=rd8(hit+0x48);
        if (n==220) pass953.centre=mat+1;
        if (mat==96 || mat==97) {
            if (!pass953.puddles++)
                PASS953_LOG("puddle ms=%u x=%.3f y=%.3f z=%.3f material=%u",
                            pass953.game_ms,x,y,rdf32(hit+0x18),mat);
        }
    }
    if (pass953.scans==441)
        PASS953_LOG("road ms=%u rays=%u hits=%u puddles=%u centre=%d area=east",pass953.game_ms,
                    pass953.scans,pass953.hits,pass953.puddles,(int)pass953.centre-1);
    return;
failed:
    d->failed=1;
    fold_drive_fail("road-stack");
}

#include "fold8_survey.h"
#include "fold8_docks.h"

/* The wall, ground and camera path must still exist at playback time.
 * The first pass is an ordinary walk. Later passes can change only the
 * distance and heading. Never move a character during a ragdoll/get-up. */
static void pass953_pose(struct fold_drive_call *d,uint64_t now,uint32_t ms) {
#if defined(__ANDROID__) || defined(GTA4_MAC_VISUAL)
    struct fold_scene *p=&pass953.scene;
    struct fold_survey_site site={p->x,p->y,p->z,p->nx,p->ny,0}, hit;
    uint32_t ped=fd_state.ped, cam=pass953.cam;
    unsigned i=pass953.take;
    float *eye=pass953.expected;
    eye[0]=p->x+p->distance*p->nx-p->lateral*p->ny;
    eye[1]=p->y+p->distance*p->ny+p->lateral*p->nx;
    eye[2]=p->z+p->height;
    if (!survey_check_wall(d,&site) ||
        survey_ray(d,p->x,p->y,p->z+.9f,eye[0],eye[1],eye[2],&hit) || d->failed) {
        fold_drive_fail("scene-blocked"); return;
    }
    float shift=p->pose[i].gap-.8f;
    float x=p->x+shift*p->nx, y=p->y+shift*p->ny;
    FD(SET_CHAR_COORDINATES_NO_OFFSET,ped,FD_F(x),FD_F(y),FD_F(p->z+1.12f));
    FD(SET_CHAR_HEADING,ped,FD_F(p->pose[i].heading));
    pass953_aim(d,cam,eye,p->x,p->y,p->z+.84f);
    PASS953_LOG("pose ms=%u take=%u x=%.3f y=%.3f gap=%.3f heading=%.0f eye_x=%.3f eye_y=%.3f eye_z=%.3f",
                ms,i,x,y,p->pose[i].gap,p->pose[i].heading,eye[0],eye[1],eye[2]);
    pass953.since=ms;
    pass953.moved=1;
    pass953.falling=0;
    pass953.poses=0;
    fd_state.next=now+500;
    fd_state.deadline=now+15000;
#else
    (void)d; (void)now; (void)ms;
    fold_drive_fail("scene-unavailable");
#endif
}

/* Alternating A/B output on the same camera. No game clock or simulation
 * changes. Arm after settling, then collect three independent Presents. */
static void pass953_compare(struct fold_drive_call *d, uint32_t ms, uint32_t elapsed) {
    if (pass953.survey) fold_survey_step(d);
    if (d->failed) return;
    unsigned stage=elapsed/2400u;
    if (stage>=6) {
        if (pass953.shots!=6) { fold_drive_fail("short-series"); return; }
        if (pass953.dry) {
            if (!pass953.crossed) { fold_drive_fail("wet"); return; }
            PASS953_LOG("dry_end ms=%u wet=%.6f crossed=%u",ms,rdf32(GVA(0x01C6DE98u)),pass953.crossed);
        }
        PASS953_LOG("compare_end ms=%u shots=%u",ms,pass953.shots);
        fd_state.complete=1;
        return;
    }
    if (stage==pass953.stages) {
        if (stage!=pass953.shots || !gta4_trial_weather((int)stage,pass953.dry)) {
            fold_drive_fail("wrong-stage"); return;
        }
        PASS953_LOG("switch ms=%u stage=%u enabled=%u",ms,stage,stage&1u);
        ++pass953.stages;
    }
    if (pass953.dry && !pass953.crossed && rdf32(GVA(0x01C6DE98u))<=.1f) pass953.crossed=ms;
    if (pass953.shots==stage && elapsed%2400u>=1300) {
        if (elapsed%2400u>1650 || (pass953.dry && !pass953.crossed)) {
            fold_drive_fail("missed-window"); return;
        }
        uint32_t first=gta4_pass953_photo(stage,3);
        if (!first) {fold_drive_fail("photo-busy"); return;}
        PASS953_LOG("shot ms=%u stage=%u enabled=%u first=%u count=3",ms,stage,stage&1u,first);
        ++pass953.shots;
    }
}

/* CE 013BE630 only queues the next weather. At the hour boundary 013BEABC
 * consumes it and 013BED62 computes wetness from the clock's blend. Let IV
 * advance both values, with no trial stages or further clock commands. */
static void pass953_transition(struct fold_drive_call *d, uint32_t ms, uint32_t t, float wet) {
    if (pass953.stages==1) {
        if (t<8400) return;
        if (!(wet>=.99f && wet<=1.f)) {fold_drive_fail("transition-start");return;}
        FD(SET_TIME_OF_DAY,pass953.transition_hour,59);
        FD0(RELEASE_TIME_OF_DAY);
        FD(FORCE_WEATHER,1);
        if (d->failed) return;
        PASS953_LOG("transition_start ms=%u wet=%.6f",ms,wet);
        pass953.since=ms;
        pass953.stages=2;
        return;
    }
    if (t<1000*(pass953.shots+1)) return;
    ++pass953.shots;
    uint32_t old=rd32(GVA(0x01C6DE80u)), next=rd32(GVA(0x01C6DE84u));
    float blend=rdf32(GVA(0x01C6DE94u));
    PASS953_LOG("transition_sample ms=%u elapsed=%u hour=%u minute=%u old=%u next=%u blend=%.6f wet=%.6f",
                ms,t,rd32(GVA(0x01C25848u)),rd32(GVA(0x01C2584Cu)),old,next,blend,wet);
    if (old!=4 || (next!=1 && next!=4) || !(blend>=0 && blend<=1) ||
        !(fabsf(wet-(next==4 ? 1.f : 1.f-blend))<.001f)) {
        fold_drive_fail("transition-weather");return;
    }
    if (t<pass953.transition_ms) return;
    if (next!=1 || !(wet>0 && wet<(pass953.transition_ms==118000 ? .1f : .95f))) {
        fold_drive_fail("transition-stalled");return;
    }
    PASS953_LOG("transition_end ms=%u wet=%.6f",ms,wet);
    fd_state.complete=1;
}

/* Keep the gate untouched. Film continuous, clocked transitions rather than
 * jumping between selected phases. Re-wet before repeating the same cut. */
static void pass953_film(struct fold_drive_call *d, uint32_t ms, uint64_t now) {
    unsigned dry=pass953.dry, k=pass953.stages;
    float wet=rdf32(GVA(0x01C6DE98u));
    if (!k) {
        if (dry) {
            uint32_t cam=pass953.cam;
            float *eye=pass953.expected;
            eye[0]=916.f; eye[1]=-561.f; eye[2]=13.92f;
            if (pass953.transition_ms) FD(FORCE_TIME_OF_DAY,pass953.transition_hour,58);
            else FD(FORCE_TIME_OF_DAY,22,49);
            pass953_aim(d,cam,eye,898.f,-566.f,14.3f);
            pass953.moved=1;
        }
        pass953.stages=1;
        pass953.since=ms;
        fd_state.deadline=now+(pass953.transition_ms ? pass953.transition_ms+38000 : 80000);
        fd_state.next=now+850;
        return;
    }
    uint32_t t=ms-pass953.since;
    if (pass953.transition_ms) {pass953_transition(d,ms,t,wet);return;}
    if (k&1u) {
        if (t<(dry ? 8400u : 1200u)) return;
        /* Shoot B first for the road. A must never consume the retained film. */
        unsigned stage=6u+(dry ? k==1 : k==3);
        if (!gta4_trial_weather(stage,dry) || !(wet>=.9f && wet<=1.f)) {
            fold_drive_fail("film-start"); return;
        }
        PASS953_LOG("film_cut ms=%u stage=%u dry=%u wet=%.6f",ms,stage,dry,wet);
        if (dry) {
            if (k==1) PASS953_LOG("dry_start ms=%u wet=%.6f",ms,wet);
            FD(FORCE_WEATHER_NOW,1);
            pass953.clearing=1;
        }
        pass953.since=ms;
        pass953.shots=0;
        ++pass953.stages;
        return;
    }
    if (dry && !pass953.crossed && wet<=.1f) pass953.crossed=ms;
    static const unsigned anchor[2][3]={{250,2500,5700},{250,3500,11800}};
    if (pass953.shots<3 && t>=anchor[dry][pass953.shots]) {
        unsigned slot=(k-2)/2*3+pass953.shots;
        uint32_t first=gta4_pass953_photo(slot,1);
        if (!first) {fold_drive_fail("film-busy");return;}
#ifdef GTA4_MAC_VISUAL
        /* The middle anchor captures the actual GPU particle technique. */
        if (!dry && pass953.shots==1) {
            uint32_t first=gta4_pass953_step(ms);
            if (!first) {fold_drive_fail("gust-trace-busy");return;}
            PASS953_LOG("gust_trace ms=%u first=%u",ms,first);
        }
#endif
        PASS953_LOG("film_frame ms=%u slot=%u first=%u wet=%.6f",ms,slot,first,wet);
        ++pass953.shots;
    }
    if (t<(dry ? 14000u : 6600u)) return;
    if (pass953.shots!=3 || (dry && !(wet<=.1f))) {fold_drive_fail("film-short"); return;}
    PASS953_LOG("film_end ms=%u wet=%.6f",ms,wet);
    if (k==4) {
        if (dry) PASS953_LOG("dry_end ms=%u wet=%.6f crossed=%u",ms,wet,pass953.crossed);
        fd_state.complete=1;
        return;
    }
    if (dry) {
        FD(FORCE_WEATHER_NOW,4);
        pass953.clearing=0;
    }
    pass953.since=ms;
    ++pass953.stages;
}

#include "fold8_tracking.h"

/* Optional observations after the original three-frame recording. None of
 * these decisions depend on the feature bits. Leave the CSV contract intact. */
#ifdef GTA4_MAC_DUEL_PROBE
#include "fold8_visual_melee.h"
#ifdef GTA4_MAC_CITY
#include "fold8_visual_city.h"
#endif
#endif
static void pass953_after(struct fold_drive_call *d, uint64_t now) {
    struct fold_drive_state *s=&fd_state;
    if (pass953.curve) {pass953_tracking(d,now);return;}
    if (pass953.docks) {
        if (pass953.film && s->car) {pass953_tracking(d,now);return;}
        int was_walking=pass953.walking;
        pass953_docks(d,now);
        if (!was_walking && pass953.walking) pass953_subject(3);
        return;
    }
    if (!pass953_view(d)) {fold_drive_fail("trial-view");return;}
    uint32_t ms=pass953.game_ms, ped=s->ped, elapsed=ms-pass953.since;
    s->next=now+50;
#ifdef GTA4_MAC_DUEL_PROBE
    if (pass953.actors && getenv("GTA4_MAC_DUEL")) { fold_visual_melee_step(d,now,ms); return; }
#endif
    if (pass953.compare && pass953.film) { pass953_film(d,ms,now); return; }
    if (pass953.compare) {
        if (!pass953.stages) {
            if (pass953.dry) {
                PASS953_LOG("dry_start ms=%u wet=%.6f",ms,rdf32(GVA(0x01C6DE98u)));
                FD(FORCE_WEATHER_NOW,1);
                pass953.clearing=1;
            }
            PASS953_LOG("compare_start ms=%u dry=%d survey=%d",ms,pass953.dry,pass953.survey);
            pass953.since=ms;
            elapsed=0;
        }
        pass953_compare(d,ms,elapsed);
        return;
    }
    if (pass953.clearing) {
        float wet=rdf32(GVA(0x01C6DE98u));
        if (!pass953.crossed && wet<=.1f) pass953.crossed=ms;
        if ((pass953.crossed && ms-pass953.crossed>=16000) || elapsed>=75000) {
            PASS953_LOG("dry_end ms=%u wet=%.6f crossed=%u",ms,wet,pass953.crossed);
            s->complete=1;
        }
        return;
    }
    if (pass953.actors) {
        pass953_ground(d);
        if (d->failed) return;
        fold_drive_position(d,0);
        if (s->error) return;
        uint32_t ptr=pass953_object(rd32(GVA(0x02246F1Cu)),ped);
        if (!ptr || !fold_trip_readable(ptr,0x228) ||
            !fold_trip_readable(rd32(ptr+0x224),0x2e4)) {fold_drive_fail("actor");return;}
        int down=!!FD(IS_PED_RAGDOLL,ped);
        int rising=!!FD(IS_CHAR_GETTING_UP,ped);
        int control=!!FD(IS_PLAYER_CONTROL_ON,s->id);
        if (ms>=pass953.next_note) {
            PASS953_LOG("actor ms=%u x=%.3f y=%.3f z=%.3f ragdoll=%d rising=%d control=%d",
                        ms,s->pos[0],s->pos[1],s->pos[2],down,rising,control);
            pass953.next_note=ms+125;
        }
        if (!pass953.walking) {
            if (!control || down || rising || !FD(IS_CHAR_ON_FOOT,ped)) {
                fold_drive_fail("actor-busy"); return;
            }
            FD(TASK_GO_STRAIGHT_TO_COORD,ped,FD_F(912.08f),FD_F(-554.58f),FD_F(14.16f),2,9000);
            PASS953_LOG("walk ms=%u",ms);
            pass953.walking=1;
            pass953.since=ms;
            return;
        }
        if (!pass953.falling) {
            if (elapsed<(pass953.moved ? 1150u : 9700u)) return;
            if (!control || down || rising || !FD(IS_CHAR_ON_FOOT,ped)) {
                fold_drive_fail("fall-busy");return;
            }
            if (pass953.scene.count) {
                if (!pass953.moved) {pass953_pose(d,now,ms); return;}
                struct fold_scene *p=&pass953.scene;
                float gap=(s->pos[0]-p->x)*p->nx+(s->pos[1]-p->y)*p->ny+.8f;
                if (fabsf(gap-p->pose[pass953.take].gap)>.28f ||
                    fabsf(s->pos[2]-p->z-1.f)>.35f || FD(IS_CHAR_WAITING_FOR_WORLD_COLLISION,ped)) {
                    fold_drive_fail("missed-pose"); return;
                }
            }
            int ok=!!FD(SWITCH_PED_TO_RAGDOLL,ped,700,1400,0,0,0,0);
            if (pass953.take) {
                PASS953_LOG("repeat ms=%u accepted=%d take=%u",ms,ok,pass953.take);
            } else PASS953_LOG("fall ms=%u accepted=%d",ms,ok);
            if (!ok) {fold_drive_fail("fall-refused");return;}
            pass953.falling=1;
            pass953.since=ms;
            return;
        }
        if (pass953.moved && pass953.poses<3) {
            static const unsigned offsets[]={1350,1950,2600};
            if (elapsed>=offsets[pass953.poses]) {
                unsigned slot=pass953.take*3+pass953.poses++;
                uint32_t first=gta4_pass953_photo(slot,1);
                if (!first) {fold_drive_fail("photo-busy"); return;}
                PASS953_LOG("pose_frame ms=%u take=%u slot=%u first=%u down=%d rising=%d",
                            ms,pass953.take,slot,first,down,rising);
            }
        }
        if (elapsed<(pass953.moved ? 5600u : 7200u) || down || rising || !control ||
            !FD(IS_CHAR_ON_FOOT,ped)) return;
        if (pass953.moved && ++pass953.take<pass953.scene.count) {
            pass953_pose(d,now,ms); return;
        }
        PASS953_LOG("recovered ms=%u",ms);
    }
    if (pass953.dry) {
        PASS953_LOG("dry_start ms=%u wet=%.6f",ms,rdf32(GVA(0x01C6DE98u)));
        FD(FORCE_WEATHER_NOW,1);
        pass953.clearing=1;
        pass953.since=ms;
        s->deadline=now+110000;
        s->next=now+400;
    } else s->complete=1;
}

static void fold_pass953_step(struct fold_drive_call *d, uint64_t now, const float *home) {
    struct fold_drive_state *s=&fd_state;
    float stand[]={919,-563,14.55f};
    const float *p=pass953_origin;
    int hour=14, weather=4;
#ifdef GTA4_MAC_CITY
    const char *route=getenv("GTA4_MAC_CITY");
    int avenue=pass953.actors && route && (!strcmp(route,"avenue") || !strcmp(route,"parked")) &&
               getenv("GTA4_MAC_DUEL") && getenv("GTA4_MAC_STREET");
    int rain=pass953.actors && route && (!strcmp(route,"rain") || !strcmp(route,"crossing") || avenue) &&
             getenv("GTA4_MAC_DUEL") && getenv("GTA4_MAC_STREET");
    if (rain) {
        rain_stand(stand);
        p=stand;
        hour=21;
    }
    if (pass953.actors && route && !strcmp(route,"puddle") &&
        getenv("GTA4_MAC_DUEL") && getenv("GTA4_MAC_STREET")) {
        const struct dock_lane *lane=&dock_lanes[0];
        stand[0]=lane->x;
        stand[1]=lane->y-4.2f;
        stand[2]=lane->z+.98f;
        p=stand;
        hour=21;
    }
    int shelter=pass953.actors && route && !strcmp(route,"shelter") &&
                getenv("GTA4_MAC_DUEL") && getenv("GTA4_MAC_STREET");
    if (shelter) {
        shelter_stand(stand,!strcmp(getenv("GTA4_MAC_STREET"),"across"));
        p=stand;
    }
    int dukes=pass953.actors && route && !strcmp(route,"dukes") &&
              getenv("GTA4_MAC_DUEL") && getenv("GTA4_MAC_STREET");
    if (dukes) {
        fold_dukes_stand(stand,!strcmp(getenv("GTA4_MAC_STREET"),"across"));
        p=stand;
    }
    int hydrant_route=pass953.actors && route && !strcmp(route,"hydrant") &&
                      getenv("GTA4_MAC_DUEL") && getenv("GTA4_MAC_STREET");
    if (hydrant_route) {
        stand[0]=933.1f; stand[1]=-568.8f; stand[2]=14.1f;
        p=stand;
    }
    if (getenv("GTA4_MAC_SUNSET")) {
        if (!pass953.actors || !route || (strcmp(route,"stride") && strcmp(route,"sign") &&
            !shelter && !dukes && !hydrant_route) ||
            !getenv("GTA4_MAC_DUEL") || !getenv("GTA4_MAC_STREET") ||
            strcmp(getenv("GTA4_MAC_SUNSET"),"1")) {fold_drive_fail("sunset");return;}
        hour=17;
        weather=1; /* SUNNY in CE pc/data/timecyc.dat */
    }
#endif
    const uint32_t ped=s->ped, car=s->car, out=d->ctx+96;
    if (pass953.traffic) FD(SET_CAR_DENSITY_MULTIPLIER,FD_F(0.f));
    if (pass953.activated) FD0(HIDE_HUD_AND_RADAR_THIS_FRAME);
#ifdef GTA4_MAC_DUEL_PROBE
    /* A street take stays on IV's own follow and lock-on cameras. Do not
     * introduce a scripted camera or the unrelated vehicle playback. */
    if (duel.street) {
        s->next=now;
        if (s->hidden) {
            if (!FD0(IS_SCREEN_FADED_IN) || !FD(IS_PLAYER_CONTROL_ON,s->id)) return;
#if defined(GTA4_MAC_FF512) && defined(GTA4_MAC_CITY)
            if (getenv("GTA4_MAC_FF_METER")) {
                unsigned left=gta4_ff_meter_view(0);
                PASS953_LOG("street_meter ms=%u left=%u",rd32(GVA(0x01B035B4u)),left);
            }
#endif
            s->hidden=0;
        }
        if (pass953.activated || pass953.cam) {fold_drive_fail("street-camera");return;}
        pass953.game_ms=rd32(GVA(0x01B035B4u));
#ifdef GTA4_MAC_CITY
        const char *place=getenv("GTA4_MAC_CITY");
        if (place) {
            city_step(d,now,pass953.game_ms,place);
            return;
        }
#endif
        fold_visual_melee_step(d,now,pass953.game_ms);
        return;
    }
#endif
    if (pass953.since) {
        pass953_after(d,now);
#ifdef GTA4_MAC_VISUAL
        if (!d->failed && !s->error && !s->complete) pass953_adjust(d,now);
#endif
        return;
    }
    if (s->stage==FD_DRIVING && !FD(IS_CHAR_ON_FOOT,ped)) {
        fold_drive_fail("not-on-foot"); return;
    }
    switch (s->stage) {
    case FD_LOAD:
        fold_drive_position(d,0);
        if (s->error || fold_drive_distance(s->pos,home)>3.f) {fold_drive_fail("not-home");return;}
        if (!FD0(IS_INTERIOR_SCENE) || !FD0(IS_SCREEN_FADED_IN) || !FD(IS_PLAYER_CONTROL_ON,s->id) ||
            FD(IS_CHAR_WAITING_FOR_WORLD_COLLISION,ped)) return;
        if (!pass953_cam_idle()) {fold_drive_fail("camera-busy");return;}
        /* SET_CAR_DENSITY_MULTIPLIER updates both CE fields. Preserve their
         * independent values before streaming in the street. */
        pass953.random_density=rd32(GVA(0x019CFFACu));
        pass953.parked_density=rd32(GVA(0x019CFFB0u));
#ifdef GTA4_MAC_CITY
        /* Both visits to the avenue retain live traffic. Neither plays
         * a vehicle recording or clears a lane to make room. */
        if (!avenue)
#endif
        {
            FD(SET_CAR_DENSITY_MULTIPLIER,FD_F(0.f));
            pass953.traffic=1;
        }
        memcpy(GTA4_PTR(d->ctx+112),"SULTAN",7);
        s->model=FD(GET_HASH_KEY,d->ctx+112);
        if (s->model!=0x39DA2754u) {fold_drive_fail("model");return;}
        FD(REQUEST_MODEL,s->model); s->model_requested=1;
        FD(REQUEST_CAR_RECORDING,953); pass953.requested=1;
        FD(FORCE_TIME_OF_DAY,hour,49); FD(FORCE_WEATHER_NOW,weather); s->forced=1;
#ifdef GTA4_MAC_CITY
        if (route) PASS953_LOG("city_light hour=%d minute=49 weather=%d",hour,weather);
#endif
        s->stage=FD_MODEL; s->deadline=now+12000; return;
    case FD_MODEL:
        if (!FD(HAS_MODEL_LOADED,s->model) || !FD(HAS_CAR_RECORDING_BEEN_LOADED,953)) return;
        if (!pass953_route(d)) {fold_drive_fail("wrong-recording");return;}
        FD(DO_SCREEN_FADE_OUT_UNHACKED,350); s->hidden=1;
        s->stage=FD_FADE; s->deadline=now+3500; return;
    case FD_FADE:
        if (!FD0(IS_SCREEN_FADED_OUT)) return;
        FD(REQUEST_COLLISION_AT_POSN,FD_F(p[0]),FD_F(p[1]),FD_F(p[2]));
        FD(LOAD_SCENE,FD_F(stand[0]),FD_F(stand[1]),FD_F(stand[2]));
        s->stage=FD_ROAD; s->next=now+350; s->deadline=now+8000; return;
    case FD_ROAD:
        fold_drive_position(d,0);
        if (s->error || fold_drive_distance(s->pos,home)>6.f) {fold_drive_fail("moved");return;}
        if (!fold_drive_vacant(d,stand[0],stand[1],stand[2]-.9f,.6f,.6f)) return;
#ifdef GTA4_MAC_CITY
        if (shelter && !shelter_visit(d)) {fold_drive_fail("shelter-visit");return;}
        /* Settle the one parked car while the camera is still faded out.
         * The normal visit checks its identity and driver again at reveal. */
        if (avenue && !strcmp(route,"parked")) {
            uint32_t ms=rd32(GVA(0x01B035B4u));
            if (fold_parked_step(d,ms,0,0)!=0 || !fold_parked_handle) {
                fold_drive_fail("parked-unavailable");return;
            }
            PASS953_LOG("parked_stage ms=%u",ms);
        }
#endif
        FD(SET_CHAR_COORDINATES_NO_OFFSET,ped,FD_F(stand[0]),FD_F(stand[1]),FD_F(stand[2]));
        FD(SET_CHAR_HEADING,ped,FD_F(45.f)); FD(SET_CAM_BEHIND_PED,ped);
        s->stage=FD_WALK; s->next=now+400; s->deadline=now+9000; return;
    case FD_WALK:
        if (FD0(IS_INTERIOR_SCENE) || FD(IS_CHAR_WAITING_FOR_WORLD_COLLISION,ped)) return;
        fold_drive_position(d,0);
        if (s->error || fold_drive_distance(s->pos,stand)>1.8f) {fold_drive_fail("street");return;}
#ifdef GTA4_MAC_DUEL_PROBE
        if (pass953.actors && getenv("GTA4_MAC_DUEL") && getenv("GTA4_MAC_STREET")) {
            const char *axis=getenv("GTA4_MAC_STREET");
            if (strcmp(axis,"along") && strcmp(axis,"across")) {fold_drive_fail("street-axis");return;}
            duel.street=1; duel.across=!strcmp(axis,"across");
            float heading=duel.across ? 90.f : 0.f;
#ifdef GTA4_MAC_CITY
            if (duel.across && route && !strcmp(route,"sign")) heading=26.f;
            if (rain) heading=avenue && !duel.across ? 0.f : 31.f;
            if (hydrant_route) heading=0.f;
            if (shelter || dukes) heading=duel.across ? 90.f : 270.f;
#endif
            FD(SET_CHAR_HEADING,ped,FD_F(heading));
            FD(SET_CAM_BEHIND_PED,ped);
#ifdef GTA4_MAC_CITY
            /* The forced clock alone leaves the underlying city hour
             * unchanged. Start the real night before the first street view. */
            const char *night=getenv("GTA4_MAC_NIGHT_CLOCK");
            if (night) {
                if (!avenue || duel.across || strcmp(night,"1") || getenv("GTA4_MAC_CLEARING")) {
                    fold_drive_fail("night-clock");return;
                }
                FD(SET_TIME_OF_DAY,21,49);
                FD0(RELEASE_TIME_OF_DAY);
                if (d->failed) return;
                city.night_clock=1;
                city_clock_sample("night_start",rd32(GVA(0x01B035B4u)));
            }
#endif
#if defined(GTA4_MAC_FF512) && defined(GTA4_MAC_CITY)
            const char *meter=getenv("GTA4_MAC_FF_METER");
            if (meter) {
                if (!avenue || strcmp(meter,"1")) {fold_drive_fail("ff-meter");return;}
                gta4_ff_meter_view(2);
            }
#endif
            FD(DO_SCREEN_FADE_IN_UNHACKED,500);
            pass953.since=rd32(GVA(0x01B035B4u));
            s->stage=FD_DRIVING; s->next=now; s->deadline=now+8000;
            PASS953_LOG("street ms=%u camera=game across=%d",pass953.since,duel.across);
#ifdef GTA4_MAC_CITY
            city_detail(pass953.since);
#endif
            return;
        }
#endif
        /* Clear ambient traffic once, behind the fade, before our own spawn.
         * The original pass collided with a crossing car at the gate. */
        if (!s->retries++) {
            FD(CLEAR_AREA_OF_CARS,FD_F(887.f),FD_F(-565.f),FD_F(14.f),FD_F(58.f));
            return;
        }
        if (!fold_drive_vacant(d,p[0],p[1],p[2],3.2f,1.9f)) return;
        if (!FD(HAS_MODEL_LOADED,s->model)) {fold_drive_fail("model-unloaded");return;}
        wr32(out,0);
        FD(CREATE_CAR,s->model,FD_F(p[0]),FD_F(p[1]),FD_F(p[2]+.55f),out,1);
        uint32_t handle=rd32(out);
        pass953.vehicle=pass953_object(rd32(GVA(0x01C722A4u)),handle);
        if (!handle || !pass953.vehicle || !FD(DOES_VEHICLE_EXIST,handle)) {
            fold_drive_fail("spawn"); return;
        }
        s->car=handle;
        FD(CHANGE_CAR_COLOUR,handle,27,27);
        FD(SET_CAR_HEADING,handle,FD_F(280.5f));
        FD(SET_CAR_ON_GROUND_PROPERLY,handle);
        s->stage=FD_SETTLE; s->deadline=now+8500; return;
    case FD_SETTLE:
        if (FD(IS_VEHICLE_ON_ALL_WHEELS,car) && !FD(IS_CAR_WAITING_FOR_WORLD_COLLISION,car) &&
            s->speed<.22f && fold_drive_distance(s->pos,p)<1.6f &&
            fabsf(fold_drive_scalar(d,FD_GET_CAR_ROLL))<8 &&
            fabsf(fold_drive_scalar(d,FD_GET_CAR_PITCH))<12) ++s->stable;
        else s->stable=0;
        if (s->stable<6) return;
        if (!pass953_cam_idle() || !fold_trip_readable(rd32(GVA(0x019CE49Cu)),4) ||
            !fold_trip_readable(rd32(GVA(0x01C8B1A0u)),16) ||
            !fold_trip_readable(rd32(GVA(0x01C4D0C4u)),4)) {fold_drive_fail("camera-busy");return;}
        wr32(out,UINT32_MAX);
        FD(CREATE_CAM,14,out);
        uint32_t cam=rd32(out);
        if (!cam || !pass953_camera(cam) || !FD(DOES_CAM_EXIST,cam)) {fold_drive_fail("camera");return;}
        pass953.cam=cam;
        pass953_aim(d,cam,pass953_eye,pass953_gate[0],pass953_gate[1],14.f);
        FD(SET_CAM_FOV,cam,FD_F(50.f));
        FD(SET_CAM_ACTIVE,cam,1); FD(SET_CAM_PROPAGATE,cam,1);
        FD(ACTIVATE_SCRIPTED_CAMS,1,1); pass953.activated=1;
        FD(DO_SCREEN_FADE_IN_UNHACKED,500);
        s->stage=FD_VISIBLE; s->stable=0; s->next=now; s->deadline=now+8000; return;
    case FD_VISIBLE:
        s->next=now;
        if (!FD0(IS_SCREEN_FADED_IN) || !FD(IS_PLAYER_CONTROL_ON,s->id)) return;
        s->hidden=0;
        if (!pass953_view(d)) {s->stable=0; return;}
        if (++s->stable<32) return;
        if (!FD(HAS_CAR_RECORDING_BEEN_LOADED,953) || !pass953_route(d)) {
            fold_drive_fail("recording-lost"); return;
        }
        if (fold_drive_out(d,FD_GET_DRIVER_OF_CAR,car) || s->speed>.4f ||
            fold_drive_distance(s->pos,p)>1.6f || FD(IS_PLAYBACK_GOING_ON_FOR_CAR,car)) {
            fold_drive_fail("occupied");return;
        }
        /* CE 0072A310 (RVA) scans 24 slots. Do not start over other playbacks. */
        for (unsigned i=0;i<24;i++)
            if (rd8(GVA(0x01FE7890u)+i)) {fold_drive_fail("playback-busy");return;}
        FD(START_PLAYBACK_RECORDED_CAR,car,953);
        pass953.started=1;
        __atomic_store_n(&pass953_vehicle,pass953.vehicle,__ATOMIC_RELEASE);
        s->stage=FD_DRIVING; s->next=now; s->deadline=now+14500;
        pass953_note("start"); return;
    case FD_DRIVING: break;
    default: fold_drive_fail("phase"); return;
    }
    s->next=now;
    if (!pass953_owns_slot(pass953.vehicle) || !FD(IS_PLAYBACK_GOING_ON_FOR_CAR,car) ||
        FD(GET_CURRENT_PLAYBACK_NUMBER_FOR_CAR,car)!=953) {fold_drive_fail("playback-lost");return;}
    float elapsed=pass953_number(FD(FIND_TIME_POSITION_IN_RECORDING,car));
    if (!(elapsed>=0 && elapsed<=5500) || (uint32_t)(elapsed+.5f)<pass953.play) {
        fold_drive_fail("playback-clock");return;
    }
    pass953.play=(uint32_t)(elapsed+.5f);
    if (!pass953_view(d)) {fold_drive_fail("view-changed");return;}
    const char *phase="run";
    if (!pass953.captured) {
        if (pass953.play>4500) {fold_drive_fail("missed-gate");return;}
        if (pass953.play>=4100 && s->speed>0 && fold_drive_distance(s->pos,pass953_gate)<2.f) {
            if (!gta4_pass953_arm(pass953.game_ms)) {fold_drive_fail("capture-busy");return;}
            pass953.captured=s->frame;
            phase="capture";
        }
    } else if (pass953.play>=4750 && s->frame-pass953.captured>=5) {
        s->complete=1;
        phase="done";
    }
    pass953_note(phase);
    if (s->complete && !s->error && (pass953.actors || pass953.dry || pass953.compare || pass953.docks || pass953.curve)) {
        __atomic_store_n(&pass953_vehicle,0,__ATOMIC_RELEASE);
        FD(STOP_PLAYBACK_RECORDED_CAR,car);
        pass953.started=0;
        pass953.since=pass953.game_ms;
        s->complete=0;
        s->deadline=now+35000;
        s->next=now+400;
        if (pass953.docks && pass953.film) {
            s->deadline=now+90000;
        } else if (pass953.docks) {
            wr32(out,car);
            FD(MARK_CAR_AS_NO_LONGER_NEEDED,out);
            s->released_car=car;
            s->car=0;
            s->deadline=now+90000;
        }
        PASS953_LOG("after ms=%u actors=%d dry=%d",pass953.since,pass953.actors,pass953.dry);
    }
}
#undef PASS953_LOG

static void fold_pass953_release(struct fold_drive_call *d) {
#ifdef GTA4_MAC_CITY
    city_release(d);
#endif
#ifdef GTA4_MAC_DUEL_PROBE
    fold_visual_melee_release(d);
#endif
    pass953_subject(0);
    __atomic_store_n(&pass953_curve_car,0,__ATOMIC_RELEASE);
    __atomic_store_n(&pass953_tracking_car,0,__ATOMIC_RELEASE);
    gta4_trial_weather(-1,0);
    struct fold_drive_state *s=&fd_state;
    __atomic_store_n(&pass953_vehicle,0,__ATOMIC_RELEASE);
    if (pass953.started && s->car && FD(DOES_VEHICLE_EXIST,s->car) &&
        pass953_owns_slot(pass953.vehicle) && FD(IS_PLAYBACK_GOING_ON_FOR_CAR,s->car) &&
        FD(GET_CURRENT_PLAYBACK_NUMBER_FOR_CAR,s->car)==953)
        FD(STOP_PLAYBACK_RECORDED_CAR,s->car);
    uint32_t cam=pass953.cam;
    int valid=cam && pass953_camera(cam) && FD(DOES_CAM_EXIST,cam);
    if (valid) { FD(SET_CAM_ACTIVE,cam,0); FD(SET_CAM_PROPAGATE,cam,0); }
    if (pass953.activated) FD(ACTIVATE_SCRIPTED_CAMS,0,0);
    if (valid && pass953_camera(cam) && FD(DOES_CAM_EXIST,cam)) FD(DESTROY_CAM,cam);
    if (pass953.activated && !FD0(GET_MISSION_FLAG) && FD(DOES_CHAR_EXIST,s->ped))
        FD(SET_CAM_BEHIND_PED,s->ped);
    if (pass953.requested) FD(REMOVE_CAR_RECORDING,953);
    if (pass953.traffic) {
        FD(SET_CAR_DENSITY_MULTIPLIER,pass953.random_density);
        FD(SET_PARKED_CAR_DENSITY_MULTIPLIER,pass953.parked_density);
    }
}
