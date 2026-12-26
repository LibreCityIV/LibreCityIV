/* Exercise the actual diagnostic poll and cleanup with a synthetic CE world.
 * No APK, clip, .rrr or game process is required. Run in a temporary directory. */
#include <assert.h>
#include <stdio.h>
#include "../../runtime/core/dispatch.h"
#include "../../runtime/core/mem.h"
#include "../../runtime/core/tls_seh.h"
#define FOLD_DOCKS_TEST 1
#define FOLD_SURVEY_TEST 1
#define FOLD_TRANSITION_TEST 1
#include "../../runtime/win32/fold8_teleport.h"

enum {
    INFO=0x401000, POOL=0x402000, PED=0x404000, MATRIX=0x406000,
    TAGS=0x407000, TABLE=0x408000, THREAD=0x409000, MANAGER=0x40a000,
    VEHICLES=0x40b000, CAMERAS=0x40c000, VEHICLE=0x413000, ROOT_OBJ=0x421000,
    HANDLE=0x107, CAR=0x301, ROOT_CAM=0x102, CAM=0x203, MODEL=0x39da2754
};
enum trial {
    GOOD, FOREIGN_WET, NO_THREAD, MISSION, NO_MODEL, OCCUPIED, CAM_BUSY, WRONG_ROUTE,
    BAD_VECTOR, INVALID_CAM, PLAYBACK_BUSY, PLAYBACK_LOST, CLOCK_REVERSED, CAMERA_DRIFT,
    MISSED_GATE, NO_ARM, CURVE, CURVE_OCCUPIED,
    DOCK_FIRST, DOCK_SECOND, DOCK_CONCRETE, DOCK_NO_FLOOR,
    DOCK_NO_MOTION, DOCK_CHANGED,
    TRACK_BOTH, TRACK_RELOAD, TRACK_OCCUPIED, TRACK_LOST, TRACK_BUSY,
    TRACK_DRY_SECOND, TRACK_MISS_RETURN,
    STRIDE, STRIDE_GAP, STRIDE_BLOCKED, TRIAL_COUNT
};
static const char *const failure[TRIAL_COUNT]={
    [NO_THREAD]="no-thread", [MISSION]="world-changed", [NO_MODEL]="phase-timeout",
    [OCCUPIED]="phase-timeout", [CAM_BUSY]="camera-busy", [WRONG_ROUTE]="wrong-recording",
    [BAD_VECTOR]="wrong-recording", [INVALID_CAM]="camera", [PLAYBACK_BUSY]="playback-busy",
    [PLAYBACK_LOST]="playback-lost", [CLOCK_REVERSED]="playback-clock",
    [CAMERA_DRIFT]="view-changed", [MISSED_GATE]="missed-gate", [NO_ARM]="capture-busy",
    [CURVE_OCCUPIED]="curve-unavailable",
    [DOCK_NO_FLOOR]="docks-no-floor", [DOCK_NO_MOTION]="docks-missed",
    [DOCK_CHANGED]="docks-changed", [TRACK_LOST]="tracking-lost",
    [TRACK_BUSY]="tracking-busy", [TRACK_DRY_SECOND]="docks-no-floor",
    [TRACK_MISS_RETURN]="docks-missed",
    [STRIDE_GAP]="docks-no-floor", [STRIDE_BLOCKED]="docks-no-floor"
};
static const char marker[]="fold-pass953", watch[]="fold-watch";
static const char result[]="fold-pass953.result", csv[]="fold-pass953.csv";
static const float home[]={892.438f,-499.805f,19.429f};
static const float origin[]={858.9136f,-573.987f,13.416f};
static const float gate[]={911.10468f,-554.14819f,13.7079f};
static CPU cpu, original;
static struct {
    enum trial trial;
    uint32_t now, frame, start, calls, arms, moved;
    int hidden, model, route, spawned, camera, active, propagate, scripted, playing;
    int weather, clock, aimed, wet, destroyed;
    uint32_t walk, fall, dry, rays, first_stop, reload;
    unsigned blocked, requests, headings, turn_ms, curve_aimed;
    unsigned dock_loads, dock_probes, legs, playbacks, track_photos;
    float ped[3], car[3], eye[3], fov, walk_start[2], walk_end[2];
} sim;

CPU *gta4_tls_get_current_cpu(void) { return &cpu; }
uint32_t gta4_d3d9_get_frame_count(void) { return sim.frame; }
void gta4_fold_action(const char *op,uint32_t h,uint32_t code) {
    (void)op; (void)h; (void)code;
}
static void unused(CPU *c) { (void)c; abort(); }
gta4_lifted_fn gta4_dispatch_lookup(uint32_t va) { (void)va; return unused; }
static uint32_t timer(void) { return 60000 + sim.now; }
static uint32_t elapsed(void) { return sim.start ? sim.now-sim.start : 0; }
void L_00E57C10(CPU *c) {
    assert(c==&cpu && rd32(c->esp)==0x0165DB4D && !(c->ecx&15));
    c->esp+=4;
}
void L_013E4510(CPU *c) {
    uint32_t pos=rd32(c->esp+4),hit=rd32(c->esp+16);
    assert(hit==pos+16 && rdf32(pos+8)==15.25f && rdf32(c->esp+8)==12.25f);
    assert(rd32(c->esp+20)==6 && rd32(c->esp+24)==4 && sim.rays<441);
    wr8(hit+0x48,++sim.rays==200 ? 96 : 0);
    wrf32(hit+0x18,13.2f);
    c->eax=1; c->esp+=4;
}
/* Two independent, flat, 3.72 x 1.71 m patches. All movement below is
 * derived from the requested task endpoints, not the planner's progress. */
void L_010C8880(CPU *c) {
    uint32_t line=rd32(c->esp+4),hit=rd32(c->esp+8);
    assert(sim.dock_loads && !sim.spawned && hit==line+32 && rd32(c->esp+16)==6);
    float x=rdf32(line), y=rdf32(line+4);
    c->esp+=36;
    c->eax=0;
    if (x!=rdf32(line+16) || y!=rdf32(line+20)) {
        if (sim.trial>=STRIDE && rdf32(line+8)==rdf32(line+24))
            assert(fabsf(hypotf(rdf32(line+16)-x,rdf32(line+20)-y)-(sim.dock_loads==1 ? 10.8f : 5.4f))<.01f);
        return;
    }
    ++sim.dock_probes;
    if (sim.trial==DOCK_NO_FLOOR) return;
    int first=sim.dock_loads==1;
    float along=first ? y-1625.60f : x-1369.60f;
    float across=first ? x-1385.55f : y-1631.35f;
    /* Missing support at the edge of the second, shorter lane. */
    if (sim.trial==STRIDE_GAP && !first && along<-2.7f) return;
    int wet=fabsf(along)<1.86f && fabsf(across)<.855f &&
            sim.trial!=DOCK_CONCRETE && !(first && sim.trial==DOCK_SECOND) &&
            !(sim.trial==DOCK_CHANGED && !sim.hidden) &&
            !(sim.trial==TRACK_DRY_SECOND && !first);
    float z=16.864f - (wet ? 0 : .01f);
    if (rdf32(line+8)<z || rdf32(line+24)>z) return;
    wrf32(hit+16,x); wrf32(hit+20,y); wrf32(hit+24,z);
    wr8(hit+72,wet ? 97 : 3);
    c->eax=1;
}
static int trial_stage=-1, photos;
enum film_case { NO_FILM, RAIN_FILM, DRY_FILM, UNDERWET, BUSY_FRAME, STILL_WET,
                 TRANSITION, STALLED_CLOCK, WRONG_BLEND, LONG_TRANSITION };
static struct {
    enum film_case test;
    int dry, cuts, rewets;
    uint32_t cut;
} film;
static unsigned transition_hour(void) { return film.test==LONG_TRANSITION ? 22u : 21u; }

int gta4_trial_weather(int stage,int dry) {
    if (stage>=0 && film.test) {
        assert(!sim.playing && sim.scripted && !sim.hidden && sim.weather==4);
        assert(dry==film.dry && sim.clock==(dry ? 22 : 14));
        assert(film.cuts<2 && photos==3*film.cuts);
        assert(stage==(dry ? 7-film.cuts : 6+film.cuts));
        if (film.cuts) {
            assert(sim.now-film.cut>=(dry ? 22400u : 7800u));
            assert(film.rewets==dry);
        }
        ++film.cuts;
        film.cut=sim.now;
    } else if (stage>=0) assert(stage==trial_stage+1 && dry==!!sim.dry);
    trial_stage=stage;
    return 1;
}
uint32_t gta4_pass953_photo(uint32_t stage,uint32_t count) {
    if (sim.playing) {
        assert(sim.playbacks==2 && count==1 && sim.scripted && !sim.hidden);
        unsigned target=sim.trial==CURVE ? 3750+560*sim.track_photos : 650+950*sim.track_photos;
        assert(sim.track_photos<2 && stage==12+sim.track_photos);
        assert(elapsed()>=target && elapsed()<target+33);
        ++sim.track_photos;
        return sim.trial==TRACK_BUSY ? 0 : sim.frame+1;
    }
    assert(!sim.playing && (int)stage==photos++);
    if (film.test) {
        static const unsigned anchors[2][3]={{250,2500,5700},{250,3500,11800}};
        assert(count==1 && stage<6 && (int)(stage/3)==film.cuts-1);
        unsigned delay=sim.now-film.cut, target=anchors[film.dry][stage%3];
        assert(delay>=target && delay<target+66);
        assert(sim.weather==(film.dry ? 1 : 4));
        if (film.test==BUSY_FRAME && stage==1) return 0;
        return sim.frame+1;
    }
    if (sim.dock_loads) {
        assert(count==1 && sim.walk && !sim.hidden && sim.scripted);
        unsigned delay=sim.now-sim.walk, target=500+420*stage;
        if (sim.trial>=TRACK_BOTH) {
            assert(stage/5==sim.dock_loads-1);
            target=500+620*(stage%5);
        }
        assert(delay>=target && delay<target+66);
    }
    else assert(trial_stage==(int)stage && count==3);
    return sim.frame+1;
}
int gta4_pass953_arm(uint32_t game_ms) {
    assert(game_ms==timer() && sim.playing && !sim.hidden && !sim.arms++);
    assert(sim.camera && sim.active && sim.propagate && sim.scripted && sim.aimed);
    assert(sim.clock && sim.weather && elapsed()>=3600 && elapsed()<=4500);
    return sim.trial!=NO_ARM;
}

static void sample(float ms, float xyz[3]) {
    /* A synthetic straight path passing through the same two calibration points. */
    for (unsigned i=0; i<3; ++i) xyz[i]=origin[i]+(gate[i]-origin[i])*(ms/4200.f);
}
static void playing(int enabled) {
    sim.playing=enabled;
    wr8(GVA(0x01FE7890),enabled);
    wr32(GVA(0x01FE7650),enabled ? VEHICLE : 0);
}
void dispatch(CPU *c, uint32_t va) {
    assert(c==&cpu && rd32(GVA(0x025454DC))==THREAD && fold_trip.busy);
    assert(c->esp>FS_RD32(c,GTA4_TIB_OFF_STACK_LIMIT));
    ++sim.calls;
    fold_teleport_poll(c,sim.now+100); /* reentry must be ignored */
    FS_WR32(c,GTA4_TIB_OFF_LAST_ERROR,19);
    c->edi=11;
    uint32_t ctx=GTA4_ARG(c,0), ret=rd32(ctx), a=rd32(ctx+8), argc=rd32(ctx+4);
    uint32_t arg=rd32(a), second=rd32(a+4);
    wr32(ret,0);
    switch(va) {
    case FD_SET_CAR_DENSITY_MULTIPLIER:
        wr32(GVA(0x019CFFAC),arg); wr32(GVA(0x019CFFB0),arg); break;
    case FD_SET_PARKED_CAR_DENSITY_MULTIPLIER: wr32(GVA(0x019CFFB0),arg); break;
    case FD_CLEAR_AREA_OF_CARS: assert(sim.hidden && !sim.spawned && argc==4); break;
    case FD_CHANGE_CAR_COLOUR: assert(arg==CAR && second==27 && rd32(a+8)==27); break;
    case FD_HIDE_HUD_AND_RADAR_THIS_FRAME: assert(sim.scripted && !argc); break;
    case FD_GET_PLAYER_CHAR: wr32(second,HANDLE); break;
    case FD_DOES_CHAR_EXIST: case FD_IS_PLAYER_CONTROL_ON: case FD_IS_CHAR_ON_FOOT:
    case FD_IS_PLAYER_PLAYING: case FD_IS_VEHICLE_ON_ALL_WHEELS:
        wr32(ret,1); break;
    case FD_DOES_VEHICLE_EXIST: wr32(ret,arg==CAR && sim.spawned); break;
    case FD_GET_HASH_KEY:
        assert(!strcmp(GTA4_PTR(arg),"SULTAN")); wr32(ret,MODEL); break;
    case FD_GET_MISSION_FLAG: wr32(ret,sim.trial==MISSION); break;
    case FD_IS_AREA_OCCUPIED:
        if (sim.trial>=STRIDE && sim.dock_loads) {
            unsigned axis=sim.dock_loads==1 ? 4 : 0;
            assert(fabs(rdf32(a+axis+12)-rdf32(a+axis)-(sim.dock_loads==1 ? 11.9 : 6.5))<.01);
            assert(sim.ped[axis/4]<rdf32(a+axis)-1.f);
            wr32(ret,sim.trial==STRIDE_BLOCKED && sim.dock_loads==2);
        } else if ((sim.trial==TRACK_OCCUPIED || sim.trial==CURVE_OCCUPIED) && sim.first_stop && sim.spawned) {
            assert(!sim.playing && fabs(rdf32(a)-origin[0]+3.2)<.01 &&
                   fabs(rdf32(a+4)-origin[1]+1.9)<.01);
            ++sim.blocked;
            wr32(ret,1);
        } else wr32(ret,sim.trial==OCCUPIED);
        break;
    case FD_IS_INTERIOR_SCENE: wr32(ret,!sim.moved); break;
    case FD_IS_SCREEN_FADED_IN: wr32(ret,!sim.hidden); break;
    case FD_IS_SCREEN_FADED_OUT: wr32(ret,sim.hidden); break;
    case FD_DO_SCREEN_FADE_IN_UNHACKED: sim.hidden=0; break;
    case FD_DO_SCREEN_FADE_OUT_UNHACKED: sim.hidden=1; break;
    case FD_REQUEST_MODEL: assert(arg==MODEL); sim.model=1; break;
    case FD_HAS_MODEL_LOADED:
        assert(arg==MODEL && sim.model);
        wr32(ret,sim.trial!=NO_MODEL); break;
    case FD_MARK_MODEL_AS_NO_LONGER_NEEDED:
        assert(sim.model && arg==MODEL); sim.model=0; break;
    case FD_FORCE_WEATHER_NOW:
        if (film.test>=TRANSITION) assert(arg==4 && !sim.start && !sim.weather);
        if (arg==1) {
            assert(sim.weather==4 && !sim.playing && (!sim.dry || film.rewets));
            if (film.test) assert(film.dry && sim.now==film.cut && film.cuts==film.rewets+1);
            sim.dry=sim.now;
        } else {
            assert(arg==4);
            if (film.test && sim.dry) {
                assert(sim.weather==1 && film.dry && film.cuts==1 && !film.rewets);
                assert(sim.now-sim.dry>=14000 && photos==3);
                ++film.rewets;
            }
        }
        sim.weather=arg; break;
    case FD_SET_CHAR_HEADING:
        assert(argc==2 && arg==HANDLE);
        if (sim.dock_loads) {
            unsigned leg=sim.legs%3;
            static const float heading[2][3]={{0,180,0},{270,90,270}};
            assert(sim.dock_loads<=2 && rdf32(a+4)==heading[sim.dock_loads-1][leg]);
            if (leg) {
                /* The turn must happen at the endpoint before issuing the next task. */
                assert(sim.trial>=TRACK_BOTH && sim.walk && !sim.hidden);
                assert(hypotf(sim.ped[0]-sim.walk_end[0],sim.ped[1]-sim.walk_end[1])<.01f);
                sim.turn_ms=sim.now;
            } else assert(sim.hidden && !sim.walk);
            ++sim.headings;
        }
        break;
    case FD_TASK_GO_STRAIGHT_TO_COORD:
        assert(!sim.playing && argc==6 && arg==HANDLE && (!sim.walk || (sim.dock_loads && docks.leg)));
        if (sim.dock_loads) {
            unsigned leg=sim.legs++%3, speed=leg==1 ? 4 : 3;
            if (sim.trial>=TRACK_BOTH) {
                --speed;
                assert(!docks.crossed && sim.legs<=3*sim.dock_loads);
                assert(sim.headings==sim.legs && (!leg || sim.turn_ms==sim.now));
            } else assert(sim.headings==1);
            assert(leg==docks.leg);
            assert(!sim.hidden && rd32(a+20)==7000 && rd32(a+16)==speed && pass953.walking);
            assert(docks.material==(sim.trial==DOCK_CONCRETE ? 3 : 97));
            memcpy(sim.walk_start,sim.ped,sizeof sim.walk_start);
            memcpy(sim.walk_end,GTA4_PTR(a+4),sizeof sim.walk_end);
            assert(pass953.stride==(sim.trial>=STRIDE));
            float span=pass953.stride && sim.dock_loads==1 ? (leg==1 ? 10.8f : 8.1f) : 5.4f;
            assert(fabsf(hypotf(sim.walk_end[0]-sim.walk_start[0],
                                sim.walk_end[1]-sim.walk_start[1])-span)<.01f);
        } else assert(rd32(a+20)==9000);
        sim.walk=sim.now; break;
    case FD_SWITCH_PED_TO_RAGDOLL:
        assert(argc==7 && arg==HANDLE && second==700 && rd32(a+8)==1400);
        assert(sim.walk && !sim.fall && sim.now-sim.walk>=9700);
        sim.fall=sim.now; wr32(ret,1); break;
    case FD_IS_PED_RAGDOLL:
        assert(arg==HANDLE); wr32(ret,sim.fall && sim.now-sim.fall<1400); break;
    case FD_IS_CHAR_GETTING_UP:
        assert(arg==HANDLE); wr32(ret,sim.fall && sim.now-sim.fall>=1400 && sim.now-sim.fall<3200); break;
    case FD_SET_TIME_OF_DAY:
        assert(film.test>=TRANSITION && argc==2 && arg==transition_hour() && second==59);
        assert(!sim.playing && sim.clock==(int)transition_hour() && !film.cut);
        film.cut=sim.now; break;
    case FD_FORCE_WEATHER:
        assert(film.test>=TRANSITION && argc==1 && arg==1 && sim.weather==4);
        assert(!sim.clock && !sim.dry && film.cut==sim.now);
        sim.dry=sim.now; break;
    case FD_FORCE_TIME_OF_DAY:
        if (film.test>=TRANSITION && sim.start) assert(arg==transition_hour() && second==58 && !film.cut);
        else assert(arg==(film.dry && sim.start ? 22u : 14u) && second==49);
        sim.clock=arg; break;
    case FD_RELEASE_WEATHER: assert(sim.weather); sim.weather=0; break;
    case FD_RELEASE_TIME_OF_DAY: assert(sim.clock || (film.test>=TRANSITION && sim.dry)); sim.clock=0; break;
    case FD_GET_GAME_TIMER: assert(argc==1); wr32(arg,timer()); break;
    case FD_GET_CURRENT_WEATHER: assert(argc==1); wr32(arg,sim.weather); break;
    case FD_GET_TIME_OF_DAY:
        assert(argc==2);
        if (film.test>=TRANSITION && sim.dry) {
            unsigned minute=59+(film.test==STALLED_CLOCK ? 0 : (sim.now-sim.dry)/2000);
            wr32(arg,transition_hour()+minute/60); wr32(second,minute%60);
        } else {
            wr32(arg,sim.clock); wr32(second,film.test>=TRANSITION && sim.clock!=14 ? 58 : 49);
        }
        break;
    case FD_SET_CHAR_COORDINATES_NO_OFFSET: {
        unsigned prior=sim.dock_loads+(sim.trial>=TRACK_BOTH && sim.dock_loads==2);
        assert(sim.hidden && arg==HANDLE && (sim.moved==prior ||
               (sim.dock_loads && sim.moved==prior+1 && sim.dock_probes>=13)));
        assert(!sim.spawned);
        ++sim.moved;
        memcpy(sim.ped,GTA4_PTR(a+4),sizeof(sim.ped)); break;
    }
    case FD_GET_CHAR_COORDINATES: case FD_GET_CAR_COORDINATES: case FD_GET_CAM_POS: {
        assert(argc==4);
        const float *p=va==FD_GET_CHAR_COORDINATES ? sim.ped :
                       va==FD_GET_CAR_COORDINATES ? sim.car : sim.eye;
        if (va==FD_GET_CAM_POS) assert(arg==CAM || arg==ROOT_CAM);
        for (int i=0; i<3; ++i) wrf32(rd32(a+4+4*i),p[i]);
        if (arg==ROOT_CAM && sim.trial==CAMERA_DRIFT && elapsed()>500)
            wrf32(second,p[0]+3);
        break;
    }
    case FD_CREATE_CAR:
        assert(argc==6 && arg==MODEL && rd32(a+20)==1 && sim.model && !sim.spawned);
        memcpy(sim.car,GTA4_PTR(a+4),sizeof(sim.car));
        assert(fold_drive_distance(sim.car,origin)<2);
        wr32(rd32(a+16),CAR); sim.spawned=1; break;
    case FD_MARK_CAR_AS_NO_LONGER_NEEDED:
        assert(sim.spawned && rd32(arg)==CAR && !sim.playing);
        if (sim.trial==TRACK_OCCUPIED || sim.trial==CURVE_OCCUPIED) {
            unsigned waited=sim.now-sim.first_stop;
            assert(sim.blocked>1 && waited>=4400 && waited<4400+180+33);
        }
        sim.spawned=0; break;
    case FD_GET_CAR_SPEED: wrf32(second,sim.playing ? 13.5f : 0.f); break;
    case FD_GET_CAR_HEADING: case FD_GET_CAR_ROLL: case FD_GET_CAR_PITCH:
    case FD_GET_DRIVER_OF_CAR: wr32(second,0); break;
    case FD_REQUEST_CAR_RECORDING:
        assert(arg==953 && !sim.route);
        if (++sim.requests==1) sim.route=1;
        else {
            assert(sim.trial==TRACK_RELOAD && sim.requests==2 && !sim.playing);
            assert(sim.first_stop && sim.now-sim.first_stop>=400 && sim.spawned);
            sim.reload=sim.now+350; /* one more poll before it becomes resident */
        }
        break;
    case FD_HAS_CAR_RECORDING_BEEN_LOADED:
        assert(arg==953 && sim.requests);
        if (sim.reload && sim.now>=sim.reload) sim.route=1;
        wr32(ret,sim.route); break;
    case FD_GET_TOTAL_DURATION_OF_CAR_RECORDING:
        assert(argc==1 && arg==953 && sim.route); wrf32(ret,5451.f); break;
    case FD_GET_POSITION_OF_CAR_RECORDING_AT_TIME: {
        assert(argc==3 && arg==953 && sim.route);
        /* The record lookup chooses the last key strictly before the request.
         * Querying 4200 would still read the previous point. */
        assert(rdf32(a+4)==0 || rdf32(a+4)==4201);
        float p[3];
        memcpy(p,rdf32(a+4)==0 ? origin : gate,sizeof(p));
        if (sim.trial==WRONG_ROUTE) p[0]+=20;
        /* Model the script wrapper's vector fixup table, not a direct out. */
        wr32(ctx+12,sim.trial!=BAD_VECTOR); wr32(ctx+16,rd32(a+8));
        memcpy(GTA4_PTR(ctx+32),p,sizeof(p)); break;
    }
    case FD_START_PLAYBACK_RECORDED_CAR:
        assert(arg==CAR && second==953 && sim.route && sim.spawned && !sim.playing);
        if (++sim.playbacks>1) {
            assert(sim.playbacks==2 && (sim.trial==CURVE || sim.trial>=TRACK_BOTH) && sim.arms==1);
            assert(elapsed()>=4750 && !gta4_pass953_wet(VEHICLE,gate[0],gate[1],gate[2]));
        }
        sim.start=sim.now; playing(1); break;
    case FD_IS_PLAYBACK_GOING_ON_FOR_CAR: assert(arg==CAR); wr32(ret,sim.playing); break;
    case FD_GET_CURRENT_PLAYBACK_NUMBER_FOR_CAR:
        assert(arg==CAR); wr32(ret,sim.playing ? 953 : UINT32_MAX); break;
    case FD_FIND_TIME_POSITION_IN_RECORDING:
        assert(arg==CAR);
        wrf32(ret,(sim.trial==CLOCK_REVERSED && elapsed()>500) ? 0 : elapsed()); break;
    case FD_STOP_PLAYBACK_RECORDED_CAR:
        assert(arg==CAR && sim.playing);
        if (sim.playbacks==1) {
            sim.first_stop=sim.now;
            if (sim.trial==TRACK_RELOAD) sim.route=0;
        } else if (sim.trial==CURVE) {
            assert(elapsed()>=5110 && elapsed()<5110+33 && sim.track_photos==2);
            assert(!gta4_pass953_wet(VEHICLE,gate[0],gate[1],gate[2]) && pass953_wet==1);
        }
        playing(0); break;
    case FD_REMOVE_CAR_RECORDING: assert(arg==953 && sim.route); sim.route=0; break;
    case FD_CREATE_CAM:
        assert(arg==14 && !sim.camera);
        if (sim.trial==INVALID_CAM) { wr32(second,UINT32_MAX); break; }
        wr32(second,CAM); sim.camera=1; break;
    case FD_GET_ROOT_CAM: assert(argc==1); wr32(arg,ROOT_CAM); break;
    case FD_DOES_CAM_EXIST:
        assert(arg==ROOT_CAM || arg==CAM); /* invalid pool indices must not reach CE */
        wr32(ret,arg==ROOT_CAM || sim.camera); break;
    case FD_SET_CAM_POS:
        assert(arg==CAM && sim.camera && argc==4);
        memcpy(sim.eye,GTA4_PTR(a+4),sizeof(sim.eye));
        if (film.dry && sim.start) {
            assert(sim.clock==(film.test>=TRANSITION ? (int)transition_hour() : 22) && !sim.playing &&
                   fold_drive_distance(sim.eye,(float[]){916,-561,13.92f})<.01f);
            break;
        }
        if (sim.playing) {
            assert(sim.playbacks==2 && !sim.hidden);
            if (sim.trial==CURVE)
                assert(!elapsed() && fold_drive_distance(sim.eye,(float[]){906.2f,-553.55f,16.4f})<.01f);
            else assert(fold_drive_distance(sim.eye,(float[]){sim.car[0]-4.1f,sim.car[1]-3.1f,
                                                             sim.car[2]+1.85f})<.01f);
        } else if (sim.dock_loads) assert(sim.hidden && fold_drive_distance(sim.eye,pass953.expected)<.01f);
        else assert(fold_drive_distance(sim.eye,(float[]){917,-561,15.2f})<.01f);
        break;
    case FD_POINT_CAM_AT_COORD:
        assert(arg==CAM && argc==4);
        if (film.dry && sim.start) {
            assert(fabs(rdf32(a+4)-898)<.01 && fabs(rdf32(a+8)+566)<.01 &&
                   fabs(rdf32(a+12)-14.3)<.01);
            break;
        }
        if (sim.playing && sim.trial==CURVE) {
            assert(sim.playbacks==2 && !elapsed() && !sim.curve_aimed++);
            assert(fabs(rdf32(a+4)-908.7)<.01 && fabs(rdf32(a+8)+555)<.01 &&
                   fabs(rdf32(a+12)-13.13)<.01);
        } else if (sim.playing) {
            assert(sim.playbacks==2 && fabs(rdf32(a+4)-sim.car[0]+2.85f)<.01f &&
                   fabs(rdf32(a+8)-sim.car[1]+.68f)<.01f &&
                   fabs(rdf32(a+12)-sim.car[2]+.28f)<.01f);
        } else if (sim.dock_loads) {
            float x=sim.trial>=TRACK_BOTH ? 1369.4f : 1369.6f;
            float y=sim.trial>=TRACK_BOTH ? 1631.f : 1631.35f;
            assert(fabs(rdf32(a+4)-(sim.dock_loads==1 ? 1385.55f : x))<.01f);
            assert(fabs(rdf32(a+8)-(sim.dock_loads==1 ? 1625.60f : y))<.01f);
        } else assert(fabs(rdf32(a+4)-gate[0])<2 && fabs(rdf32(a+8)-gate[1])<2 &&
                      fabs(rdf32(a+12)-gate[2])<2);
        sim.aimed=1; break;
    case FD_SET_CAM_FOV:
        assert(arg==CAM && rdf32(a+4)==50.f); sim.fov=50.f; break;
    case FD_GET_CAM_FOV:
        assert(arg==CAM || arg==ROOT_CAM); wrf32(second,sim.fov); break;
    case FD_SET_CAM_ACTIVE: assert(arg==CAM); sim.active=second; break;
    case FD_SET_CAM_PROPAGATE: assert(arg==CAM); sim.propagate=second; break;
    case FD_ACTIVATE_SCRIPTED_CAMS:
        assert(argc==2 && arg==second && sim.camera && sim.trial!=CAM_BUSY);
        sim.scripted=arg; wr8(GVA(0x01C1E932),arg); break;
    case FD_IS_CAM_ACTIVE: assert(arg==CAM); wr32(ret,sim.active); break;
    case FD_IS_CAM_PROPAGATING: assert(arg==CAM); wr32(ret,sim.propagate); break;
    case FD_DESTROY_CAM:
        assert(arg==CAM && sim.camera && !sim.destroyed++);
        sim.camera=0; break;
    case FD_LOAD_SCENE:
        if (sim.start) {
            assert(pass953.docks && sim.hidden && !sim.spawned && !sim.playing);
            if (sim.trial>=TRACK_BOTH) {
                assert(sim.moved==1+2*sim.dock_loads && sim.legs==3*sim.dock_loads);
                assert(!fd_state.car && fd_state.released_car==CAR);
                assert(sim.track_photos==(sim.trial==TRACK_OCCUPIED ? 0u : 2u));
                assert(!gta4_pass953_wet(VEHICLE,origin[0],origin[1],origin[2]));
            } else assert(sim.moved==1+sim.dock_loads);
            sim.walk=sim.dock_probes=0;
            assert(++sim.dock_loads<=2);
        }
        break;
    case FD_GET_PLAYER_ID: case FD_GET_CURRENT_EPISODE: case FD_IS_PAUSE_MENU_ACTIVE:
    case FD_IS_CHAR_DEAD: case FD_IS_CHAR_IN_WATER: case FD_IS_WANTED_LEVEL_GREATER:
    case FD_IS_CHAR_WAITING_FOR_WORLD_COLLISION: case FD_SET_RANDOM_SEED:
    case FD_REQUEST_COLLISION_AT_POSN:
    case FD_SET_CAM_BEHIND_PED: case FD_SET_CAR_HEADING: case FD_SET_CAR_ON_GROUND_PROPERLY:
    case FD_IS_CAR_DEAD: case FD_IS_CAR_IN_WATER: case FD_IS_CAR_ON_FIRE:
    case FD_IS_CAR_WAITING_FOR_WORLD_COLLISION: case FD_IS_CAR_UPSIDEDOWN:
        break;
    default: fprintf(stderr,"unexpected 953 native %08x\n",va); abort();
    }
    GTA4_RET_CDECL_VOID(c);
}

static void touch(const char *file) {
    FILE *f=fopen(file,"wx");
    assert(f && !fclose(f));
}
static void check_csv(unsigned expected_wet) {
    char line[256];
    FILE *f=fopen(csv,"r");
    assert(f && fgets(line,sizeof(line),f));
    assert(!strcmp(line,"phase,frame,game_ms,car,play_ms,x,y,z,speed,cam_x,cam_y,cam_z,fov,weather,wet\n"));
    unsigned prev=0, captures=0, done=0, last_wet=0;
    while (fgets(line,sizeof(line),f)) {
        char phase[16];
        unsigned frame, game, handle, ms, weather, wet;
        float x,y,z,speed,cx,cy,cz,fov;
        assert(sscanf(line,"%15[^,],%u,%u,%u,%u,%f,%f,%f,%f,%f,%f,%f,%f,%u,%u",
                      phase,&frame,&game,&handle,&ms,&x,&y,&z,&speed,&cx,&cy,&cz,&fov,
                      &weather,&wet)==15);
        assert(!done && frame>prev && game>=60000 && handle==CAR && weather==4);
        assert(cx==917 && cy==-561 && fabsf(cz-15.2f)<.01f && fov==50);
        assert(last_wet<=wet && wet<=expected_wet);
        if (!prev) assert(!strcmp(phase,"start") && !ms);
        else if (!strcmp(phase,"capture")) {
            assert(!captures++ && ms>=3900 && ms<=4500 && speed>0);
            assert(fold_drive_distance((float[]){x,y,z},gate)<=2.5f);
        } else if (!strcmp(phase,"done")) {
            assert(ms>=4650 && ms<=6000 && captures==1); done=1;
        } else assert(!strcmp(phase,"run"));
        last_wet=wet; prev=frame;
    }
    assert(!fclose(f) && done && last_wet==expected_wet);
}
static void invalid_markers(void) {
    fold_teleport_reset();
    touch(marker);
    fold_teleport_poll(&cpu,500); /* no recorder */
    assert(!access(marker,F_OK) && !unlink(marker));
    touch(watch);
    touch(marker);
    assert(!symlink(watch,"fold-pass953-actors"));
    fold_teleport_poll(&cpu,780);
    assert(!access(marker,F_OK) && !unlink("fold-pass953-actors") && !unlink(marker));
    assert(!symlink(watch,marker));
    fold_teleport_poll(&cpu,1000);
    assert(!unlink(marker));
    assert(!link(watch,marker));
    fold_teleport_poll(&cpu,1250);
    assert(!unlink(marker));
    touch(marker);
    FS_WR32(&cpu,GTA4_TIB_OFF_TID,2);
    fold_teleport_poll(&cpu,1500);
    FS_WR32(&cpu,GTA4_TIB_OFF_TID,1);
    const char *busy[]={"fold-drive","fold-play","fold-capture",result,csv,"fold-pass953.result.tmp",
                        "fold-pass953-transition","fold-pass953-transition-long","fold-pass953-stride"};
    for (unsigned i=0; i<sizeof(busy)/sizeof(busy[0]); ++i) {
        touch(busy[i]);
        fold_teleport_poll(&cpu,2000+300*i);
        assert(!access(marker,F_OK) && !unlink(busy[i]));
    }
    assert(!unlink(marker) && !sim.calls && !fold_trip.done && fd_state.dir<0);
    assert(access(result,F_OK) && access(csv,F_OK));
}
static void reset_pending(void) {
    /* A reset in between consuming the marker and entering CE drops both FDs. */
    fold_teleport_reset();
    touch(marker);
    fold_teleport_poll(&cpu,2000);
    int dir=fd_state.dir, file=fd_state.csv;
    assert(dir>=0 && file>=0 && !sim.calls && access(marker,F_OK));
    fold_teleport_reset();
    assert(fcntl(dir,F_GETFD)<0 && fcntl(file,F_GETFD)<0);
    assert(!fold_trip.done && fd_state.dir<0 && fd_state.csv<0);
    assert(access(result,F_OK) && !unlink(csv));
}
static void exercise(enum trial mode, int save, int extra) {
    fold_teleport_reset();
    memset(&sim,0,sizeof(sim));
    sim.trial=mode;
    wrf32(GVA(0x019CFFAC),.8f); wrf32(GVA(0x019CFFB0),.5f);
    memcpy(sim.ped,home,sizeof(home));
    wr16(GVA(0x024DAF08),mode!=NO_THREAD);
    wr8(GVA(0x01C1E932),mode==CAM_BUSY);
    wr8(GVA(0x01FE7890)+23,mode==PLAYBACK_BUSY);
    playing(0);
    wr32(PED+0x224,MATRIX);
    wr32(GVA(0x01C49C78),MATRIX);
    if (extra&1) touch("fold-pass953-actors");
    if (extra&2) touch("fold-pass953-dry");
    photos=0;
    if (extra&4) touch("fold-pass953-compare");
    int curve=mode==CURVE || mode==CURVE_OCCUPIED;
    if (film.test || curve || mode>=TRACK_BOTH) touch("fold-pass953-film");
    if (mode>=STRIDE) touch("fold-pass953-stride");
    if (film.test>=TRANSITION) touch("fold-pass953-transition");
    if (film.test==LONG_TRANSITION) touch("fold-pass953-transition-long");
    wrf32(GVA(0x01C6DE98),mode>=DOCK_FIRST ? 1.f : 0.f);
    if (mode>=DOCK_FIRST) touch("fold-pass953-docks");
    touch(marker);
    for (sim.now=300; !fold_trip.done && sim.now<160000; sim.now+=33) {
        ++sim.frame;
        wr32(GVA(0x01B035B4),timer());
        if (film.test) {
            float wet=film.test==UNDERWET ? .89f : 1.f;
            if (sim.weather==1 && film.test!=STILL_WET && sim.now-sim.dry>=400) wet=0.f;
            if (film.test>=TRANSITION && sim.dry) {
                unsigned t=film.test==STALLED_CLOCK ? 0 : sim.now-sim.dry;
                float blend=(t+118000)%120000/120000.f;
                wr32(GVA(0x01C6DE80),4);
                wr32(GVA(0x01C6DE84),t>=2000 ? 1 : 4);
                wrf32(GVA(0x01C6DE94),blend);
                if (t>=2000) wet=film.test==WRONG_BLEND ? 0.f : 1.f-blend;
            }
            wrf32(GVA(0x01C6DE98),wet);
        }
        if (sim.dock_loads && sim.walk && mode!=DOCK_NO_MOTION) {
            float duration=mode>=TRACK_BOTH && sim.legs%3!=2 ? 4200.f : 2000.f;
            float t=fminf(1.f,(sim.now-sim.walk)/duration);
            for (int n=0;n<2;n++)
                sim.ped[n]=sim.walk_start[n]+t*(sim.walk_end[n]-sim.walk_start[n]);
            /* A wide arc on the return at site 22 reaches its endpoint
             * without entering the puddle, even with a correct turn request. */
            if (mode==TRACK_MISS_RETURN && sim.legs==5) {
                sim.ped[1]-=1.6f*sinf(t*3.14159265f);
                assert(fabsf(sim.ped[0]-1369.60f)>=1.86f || fabsf(sim.ped[1]-1631.35f)>=.855f);
            }
        }
        if (sim.playing) {
            sample(elapsed(),sim.car);
            if (sim.playbacks==2) {
                /* The synthetic route passes through distinct wheel windows on each take. */
                int inside=curve ? sim.car[0]>=897 && sim.car[0]<=919 : sim.car[1]<=-566;
                assert(gta4_pass953_wet(VEHICLE,sim.car[0],sim.car[1],sim.car[2])==inside);
                assert(!gta4_pass953_wet(VEHICLE+0x1000,sim.car[0],sim.car[1],sim.car[2]));
                assert(gta4_pass953_wet(VEHICLE,gate[0],gate[1],gate[2])==curve);
                if (mode==TRACK_LOST && elapsed()>500) playing(0);
            }
            if (mode==MISSED_GATE) sim.car[1]+=10.f;
            if ((mode==PLAYBACK_LOST && elapsed()>500) || elapsed()>5451) playing(0);
            if (!sim.wet && elapsed()>=4160) {
                gta4_pass953_wet(VEHICLE+0x1000,gate[0],gate[1],gate[2]);
                gta4_pass953_wet(VEHICLE,origin[0],origin[1],origin[2]);
                if (mode!=FOREIGN_WET) gta4_pass953_wet(VEHICLE,gate[0],gate[1],gate[2]);
                sim.wet=1;
            }
        }
        fold_teleport_poll(&cpu,sim.now);
        assert(!rd32(GVA(0x025454DC)) && !memcmp(&cpu,&original,sizeof(cpu)));
        assert(!fold_trip.busy && FS_RD32(&cpu,GTA4_TIB_OFF_LAST_ERROR)==88);
    }
    assert(fold_trip.done && fd_state.dir<0 && access(marker,F_OK));
    assert(sim.rays==((extra&1) ? 441 : 0));
    if (curve) {
        assert(!unlink("fold-pass953-film") && !sim.dock_loads && !sim.walk && !sim.fall);
        assert(!photos && sim.moved==1 && sim.requests==1);
        assert(sim.playbacks==(mode==CURVE ? 2u : 1u) && sim.curve_aimed==(mode==CURVE));
        assert(sim.track_photos==(mode==CURVE ? 2u : 0u));
        assert(!gta4_pass953_wet(VEHICLE,gate[0],gate[1],gate[2]));
    } else if (mode>=TRACK_BOTH) {
        assert(!sim.fall && !unlink("fold-pass953-docks") && !unlink("fold-pass953-film"));
        if (mode>=STRIDE) assert(!unlink("fold-pass953-stride"));
        assert(sim.requests==(mode==TRACK_RELOAD ? 2u : 1u));
        assert(sim.playbacks==(mode==TRACK_OCCUPIED ? 1u : 2u));
        assert(!gta4_pass953_wet(VEHICLE,origin[0],origin[1],origin[2]));
        if (mode==TRACK_LOST || mode==TRACK_BUSY) {
            assert(sim.track_photos==(mode==TRACK_BUSY) && !photos && !sim.dock_loads);
            assert(!sim.walk && !sim.legs && sim.moved==1);
        } else {
            assert(sim.dock_loads==2 && elapsed()>=2280);
            if (mode==TRACK_DRY_SECOND || mode==STRIDE_GAP || mode==STRIDE_BLOCKED) {
                assert(sim.legs==3 && !sim.walk && sim.moved==4 && photos==5);
            } else {
                assert(sim.legs==(mode==TRACK_MISS_RETURN ? 5u : 6u) && sim.walk && sim.moved==5 && photos==10);
                assert(sim.now-sim.walk>=6400);
            }
        }
    } else if (mode>=DOCK_FIRST) {
        assert(!sim.fall && !unlink("fold-pass953-docks"));
        assert(sim.dock_loads==((mode==DOCK_FIRST || mode==DOCK_CHANGED || mode==DOCK_NO_MOTION) ? 1u : 2u));
        if (mode==DOCK_NO_FLOOR || mode==DOCK_CHANGED) {
            assert(!sim.walk && !photos && sim.moved==sim.dock_loads+(mode==DOCK_NO_FLOOR ? 1u : 2u));
        } else {
            assert(sim.legs==(mode==DOCK_NO_MOTION ? 1u : 3u));
            assert(sim.walk && sim.now-sim.walk>=(mode==DOCK_NO_MOTION ? 4100 : 5400) && photos==5);
        }
    }
    else if (extra&1) assert(sim.walk && sim.fall && sim.now-sim.fall>=7200 && !unlink("fold-pass953-actors"));
    else assert(!sim.walk && !sim.fall);
    const char *reason=failure[mode];
    if (film.test) {
        assert(!unlink("fold-pass953-film") && !unlink("fold-pass953-compare"));
        assert(trial_stage==-1 && !!sim.dry==film.dry);
        if (film.dry) assert(!unlink("fold-pass953-dry"));
        switch(film.test) {
        case TRANSITION: case STALLED_CLOCK: case WRONG_BLEND: case LONG_TRANSITION:
            assert(!unlink("fold-pass953-transition") && !photos && !film.cuts && !film.rewets);
            if (film.test==WRONG_BLEND) reason="transition-weather";
            else if (film.test==LONG_TRANSITION) {
                assert(!unlink("fold-pass953-transition-long"));
                assert(sim.now-sim.dry>=118000 && sim.now-sim.dry<118100);
                assert(fabs(rdf32(GVA(0x01C6DE98))-.03333)<.001);
            } else {
                assert(sim.now-sim.dry>=42000 && sim.now-sim.dry<42100);
                if (film.test==STALLED_CLOCK) reason="transition-stalled";
            }
            break;
        case UNDERWET: reason="film-start"; assert(!photos); break;
        case BUSY_FRAME: reason="film-busy"; assert(photos==2); break;
        case STILL_WET: reason="film-short"; assert(photos==3); break;
        default:
            assert(film.cuts==2 && film.rewets==film.dry && photos==6);
            assert(sim.now-film.cut>=(film.dry ? 14000u : 6600u));
        }
    } else {
        if (extra&4) assert(photos==6 && trial_stage==-1 && !unlink("fold-pass953-compare"));
        if (extra&2) assert(sim.dry && sim.now-sim.dry>=((extra&4)?14400:16000) && !unlink("fold-pass953-dry"));
        else assert(!sim.dry);
    }
    assert(rdf32(GVA(0x019CFFAC))==.8f && rdf32(GVA(0x019CFFB0))==.5f);
    char line[160];
    FILE *f=fopen(result,"r");
    assert(f && fgets(line,sizeof(line),f) && fgetc(f)==EOF && !fclose(f));
    if (reason) {
        char expected[160];
        snprintf(expected,sizeof(expected),"FAIL %s\n",reason);
        if (strcmp(line,expected)) fprintf(stderr,"trial %d expected %sreceived %s",mode,expected,line);
        assert(!strcmp(line,expected));
    }
    assert(!sim.hidden && !sim.model && !sim.route && !sim.spawned && !sim.playing);
    assert(!sim.weather && !sim.clock && !sim.camera && !sim.active && !sim.propagate);
    assert(!sim.scripted && rd8(GVA(0x01C1E932))==(mode==CAM_BUSY));
    if (!reason) {
        assert(!strcmp(line,"OK 953 769\n") && sim.moved==sim.dock_loads+1+(mode>=DOCK_FIRST)+(mode>=TRACK_BOTH) &&
               sim.destroyed==1 && sim.arms==1);
        check_csv(mode!=FOREIGN_WET);
        if (mode==GOOD && save) {
            assert(!link(csv,"../fold-pass953.csv"));
            if (link(result,"../fold-pass953.result")) {
                unlink("../fold-pass953.csv");
                abort();
            }
        }
    } else {
        assert(sim.arms==(mode==NO_ARM || curve || mode>=DOCK_FIRST || film.test));
        if (mode>=PLAYBACK_LOST || film.test)
            assert(sim.start && sim.destroyed==1);
        else assert(!sim.start);
        if (mode==PLAYBACK_BUSY) assert(rd8(GVA(0x01FE7890)+23)==1);
    }
    /* A second marker cannot start another take in this process lifetime. */
    uint32_t calls=sim.calls;
    touch(marker);
    fold_teleport_poll(&cpu,sim.now+1000);
    assert(sim.calls==calls && !unlink(marker));
    assert(!unlink(result) && !unlink(csv));
}
static void pool(uint32_t p, uint32_t base, uint32_t tags) {
    wr32(p,base); wr32(p+4,tags); wr32(p+8,8); wr32(p+12,0x1000);
}
int main(int argc, char **argv) {
    assert(argc==1 || (argc==2 && !strcmp(argv[1],"--save")));
    assert(!gta4_mem_init());
    assert(!gta4_mem_commit(GTA4_TIB_BASE,GTA4_TIB_STRIDE,GTA4_PROT_RW));
    assert(!gta4_mem_commit(0x400000,0x30000,GTA4_PROT_RW));
    assert(!gta4_mem_commit(GTA4_IMAGE_BASE,GTA4_IMAGE_SIZE,GTA4_PROT_RW));
    cpu.fs_base=GTA4_TIB_BASE;
    uint32_t bottom;
    cpu.esp=gta4_stack_alloc(GTA4_MAIN_STACK_SIZE,&bottom)-64;
    FS_WR32(&cpu,GTA4_TIB_OFF_STACK_BASE,cpu.esp+64);
    FS_WR32(&cpu,GTA4_TIB_OFF_STACK_LIMIT,bottom);
    FS_WR32(&cpu,GTA4_TIB_OFF_LAST_ERROR,88);
    FS_WR32(&cpu,GTA4_TIB_OFF_TID,1);
    original=cpu;
    wr32(GVA(0x019C6F14),0); wr32(GVA(0x01B38808),INFO); wr32(GVA(0x02246F1C),POOL);
    pool(POOL,PED-0x1000,TAGS);
    wr32(INFO+0x598,PED); wr8(TAGS+1,7); wr32(PED+0x20,MATRIX);
    wr32(GVA(0x024DAF04),TABLE); wr32(TABLE,THREAD); wr32(THREAD+4,200);
    wr32(THREAD+8,100); wr32(THREAD+12,1);
    pool(VEHICLES,VEHICLE-0x3000,TAGS+0x10); wr8(TAGS+0x13,1);
    pool(CAMERAS,ROOT_OBJ-0x1000,TAGS+0x20); wr8(TAGS+0x21,2); wr8(TAGS+0x22,3);
    wr32(GVA(0x01C722A4),VEHICLES); wr32(GVA(0x01C8B1A0),CAMERAS);
    wr32(GVA(0x019CE49C),ROOT_OBJ); wr32(GVA(0x01C4D0C4),MANAGER);
    wr32(GVA(0x01C1E92C),UINT32_MAX);
    char dir[]="pass953-XXXXXX", cwd[4096];
    assert(mkdtemp(dir) && !chdir(dir) && getcwd(cwd,sizeof(cwd)));
    assert(!setenv("GTA4_FOLD_FILES",cwd,1));
    invalid_markers();
    reset_pending();
    for (int i=GOOD; i<TRIAL_COUNT; ++i) exercise((enum trial)i,argc==2,0);
    for (int i=1; i<=3; ++i) exercise(GOOD,0,i);
    exercise(GOOD,0,4);
    exercise(GOOD,0,6);
    for (int i=RAIN_FILM;i<=LONG_TRANSITION;i++) {
        memset(&film,0,sizeof film);
        film.test=(enum film_case)i;
        film.dry=i==DRY_FILM || i>=STILL_WET;
        exercise(GOOD,0,film.dry ? 6 : 4);
    }
    fold_teleport_reset();
    assert(!unlink(watch) && !chdir("..") && !rmdir(dir));
    printf("PASS %d carrec953 synthetic scenarios, camera, playback, curve, capture, wet identity, docks, cleanup and refusals\n",
           TRIAL_COUNT+5+LONG_TRANSITION);
    return 0;
}
