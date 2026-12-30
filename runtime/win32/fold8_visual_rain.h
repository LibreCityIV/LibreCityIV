#pragma once
/* Private Mac take. Walk down the block as a driver passes on a wet street.
 * Only the spawned pedestrian may follow the car with their eyes.
 * IV supplies the contact, avoidance, sound and particle events. */
#include "../weather/iv_street_splash.h"
#include "../weather/iv_wheel_spray.h"

enum rain_native {
    FD_GET_CAR_MODEL = 0x01555BA0,          /* 5FF84497 */
    FD_CREATE_CHAR_INSIDE_CAR = 0x0152E720, /* 2702274D */
    FD_SET_CAR_FORWARD_SPEED = 0x01557580,  /* 65BB0060 */
    FD_FORCE_CAR_LIGHTS = 0x01555870,       /* 71B81DE7 */
    FD_TASK_LOOK_AT_VEHICLE = 0x0154A000,  /* 4A2C5544 */
    FD_TASK_LOOK_AT_COORD = 0x01549FA0,    /* 26E27605 */
    FD_TASK_CAR_TEMP_ACTION = 0x01549310,   /* 11612815 */
};

static struct rain_state {
    uint32_t driver, object;
    int driving, splash, looked;
} rain_take;

/* First island, Road_BkN_20. Original vent placements by the straight
 * section of route 208. The second vent is 18 m further south. */
static void rain_at(float *v,float along,float side) {
    v[0]=1266.f+side;
    v[1]=39.5f+along;
    v[2]=35.69f;
}

static void rain_stand(float *v) {
    rain_at(v,-7,6);
    v[2]+=1.20f;
}

static int rain_car(struct fold_drive_call *d) {
    uint32_t h=fd_state.car;
    return h && pass953.vehicle && pass953_object(rd32(GVA(0x01C722A4u)),h)==pass953.vehicle &&
           FD(DOES_VEHICLE_EXIST,h) && fold_drive_out(d,FD_GET_CAR_MODEL,h)==fd_state.model;
}

static int rain_driver(struct fold_drive_call *d) {
    uint32_t h=rain_take.driver;
    return h && h!=fd_state.ped && h!=duel.npc && rain_take.object &&
           duel_object(h)==rain_take.object && FD(DOES_CHAR_EXIST,h) &&
           fold_drive_out(d,FD_GET_CHAR_MODEL,h)==duel.model;
}

static void rain_release(struct fold_drive_call *d) {
    gta4_street_splash(0,0,0,0,0);
    gta4_street_fx_probe(0);
    if (rain_driver(d)) {
        wr32(d->ctx+96,rain_take.driver);
        FD(DELETE_CHAR,d->ctx+96);
    }
    if (rain_car(d)) FD(FORCE_CAR_LIGHTS,fd_state.car,0);
    else fd_state.car=0; /* keep FoldDrive away from a recycled handle */
    rain_take=(struct rain_state){0};
}

static int rain_ground(struct fold_drive_call *d, float *v,float u,float r) {
    struct fold_survey_site hit;
    rain_at(v,u,r);
    if (!survey_ray(d,v[0],v[1],v[2]+2,v[0],v[1],v[2]-2,&hit)) return 0;
    v[2]=hit.z;
    PASS953_LOG("rain_ground u=%.2f r=%.2f z=%.2f mat=%u",u,r,v[2],hit.material);
    return 1;
}

/* The dry drive-by uses the same cast and lifetime, without the lights
 * override, rain callbacks or a walker on the sidewalk. */
static int street_driver(struct fold_drive_call *d,const float *v,float heading) {
    struct fold_drive_state *s=&fd_state;
    const uint32_t out=d->ctx+96;
    wr32(out,0);
    FD(CREATE_CAR,s->model,FD_F(v[0]),FD_F(v[1]),FD_F(v[2]+.55f),out,1);
    s->car=rd32(out);
    pass953.vehicle=pass953_object(rd32(GVA(0x01C722A4u)),s->car);
    if (!rain_car(d) || fold_drive_out(d,FD_GET_DRIVER_OF_CAR,s->car)) {
        fold_drive_fail("rain-car");return 0;
    }
    FD(SET_CAR_HEADING,s->car,FD_F(heading));
    FD(SET_CAR_ON_GROUND_PROPERLY,s->car);
    FD(CHANGE_CAR_COLOUR,s->car,27,27);
    wr32(out,0);
    FD(CREATE_CHAR_INSIDE_CAR,s->car,4,duel.model,out);
    rain_take.driver=rd32(out);
    rain_take.object=duel_object(rain_take.driver);
    if (!rain_driver(d)) {fold_drive_fail("rain-driver");return 0;}
    return 1;
}

static int street_driver_valid(struct fold_drive_call *d) {
    uint32_t car=fd_state.car, driver=rain_take.driver;
    return rain_car(d) && rain_driver(d) && !FD(IS_CHAR_DEAD,driver) &&
           FD(IS_CHAR_SITTING_IN_CAR,driver,car) && fold_drive_out(d,FD_GET_DRIVER_OF_CAR,car)==driver;
}

static int rain_spawn(struct fold_drive_call *d) {
    struct fold_drive_state *s=&fd_state;
    const uint32_t out=d->ctx+96;
    float p[3],v[3];
    if (!rain_ground(d,p,11.4f,1.52f) || !rain_ground(d,v,22,-.82f)) {
        fold_drive_fail("rain-ground");return 0;
    }
    if (!fold_drive_vacant(d,p[0],p[1],p[2],.55f,.55f) ||
        !fold_drive_vacant(d,v[0],v[1],v[2],2.35f,2.85f)) {
        fold_drive_fail("rain-occupied");return 0;
    }
    if (!street_driver(d,v,180.f)) return 0;
    FD(FORCE_CAR_LIGHTS,s->car,2);
    wr32(out,0);
    FD(CREATE_CHAR,4,duel.model,FD_F(p[0]),FD_F(p[1]),FD_F(p[2]+1.f),out,1);
    duel.npc=rd32(out);
    if (!duel.npc || duel.npc==rain_take.driver || duel.npc==s->ped) {
        fold_drive_fail("rain-walker");return 0;
    }
    duel.object=duel_object(duel.npc);
    if (!duel_owns(d)) {fold_drive_fail("rain-walker-model");return 0;}
    FD(SET_CHAR_HEADING,duel.npc,FD_F(180.f));
    return 0;
}

static int rain_free_to_look(struct fold_drive_call *d) {
    uint32_t npc=duel.npc,p=duel.object;
    return fold_trip_readable(p,0xbf8) && fold_trip_readable(rd32(p+0x224),0x320) &&
        rd32(p+0xbf0)==p && !rd32(p+0xbf4) && FD(IS_CHAR_ON_FOOT,npc) &&
        !FD(IS_PED_RAGDOLL,npc) && !FD(IS_CHAR_GETTING_UP,npc) && !FD(SIGN_BUSY,npc) &&
        !FD(SIGN_COMBAT,npc) && !FD(SIGN_MELEE,npc) && !d->failed;
}

static void rain_walk(struct fold_drive_call *d,uint32_t h,float u,float r) {
    float p[3];
    rain_at(p,u,r);
    FD(TASK_GO_STRAIGHT_TO_COORD,h,FD_F(p[0]),FD_F(p[1]),FD_F(p[2]+.98f),2,15000);
}

static int rain_scene(struct fold_drive_call *d,uint32_t ms) {
    struct fold_drive_state *s=&fd_state;
    const uint32_t out=d->ctx+96;
    if (!duel.model) {
        const uint32_t handlers[]={FD_CREATE_CHAR_INSIDE_CAR,FD_GET_CAR_MODEL,FD_FORCE_CAR_LIGHTS,
            FD_SET_CAR_FORWARD_SPEED,FD_TASK_CAR_TEMP_ACTION,FD_TASK_LOOK_AT_VEHICLE,
            FD_SIGN_BUSY,FD_SIGN_COMBAT,FD_SIGN_MELEE};
        for (unsigned i=0;i<sizeof(handlers)/sizeof(handlers[0]);++i)
            if (!gta4_dispatch_lookup(handlers[i])) {fold_drive_fail("rain-handler");return 0;}
        if ((city.mode&64) && !gta4_dispatch_lookup(FD_TASK_LOOK_AT_COORD)) {
            fold_drive_fail("rain-glance-handler");return 0;
        }
        duel.model=0xDA0E92D1u; /* M_M_BUSINESS_02 */
        FD(REQUEST_MODEL,duel.model);
        return 0;
    }
    if (!s->car) {
        if (!FD(HAS_MODEL_LOADED,duel.model) || !FD(HAS_MODEL_LOADED,s->model)) return 0;
        return rain_spawn(d);
    }
    if (!street_driver_valid(d) || !duel_owns(d) || FD(IS_CHAR_DEAD,duel.npc)) {
        fold_drive_fail("rain-actors");return 0;
    }
    if (!city.began) {
        if (FD(IS_CHAR_WAITING_FOR_WORLD_COLLISION,duel.npc) ||
            FD(IS_CAR_WAITING_FOR_WORLD_COLLISION,s->car) || !FD(IS_VEHICLE_ON_ALL_WHEELS,s->car)) return 0;
        gta4_street_fx_probe(1);
        PASS953_LOG("rain_ready ms=%u car=%08x walker=%08x",ms,s->model,duel.model);
        return 1;
    }
    uint32_t t=ms-city.began;
    if (!city.task && t>=650) {
        if (!city.play) {
            rain_walk(d,s->ped,8,4.6f);
            ++city.commands;
        }
        rain_walk(d,duel.npc,-11,2.1f);
        city.task=1;
    }
    if (!rain_take.driving && t>=4300) {
        /* One speed cue, as in Core's paired impact. IV's idle driver
         * brakes to a stop. Its GoForward task holds a straight line
         * across the junction without a fresh path request per frame. */
        FD(SET_CAR_FORWARD_SPEED,s->car,FD_F(7.f));
        FD(TASK_CAR_TEMP_ACTION,rain_take.driver,s->car,9,2700);
        rain_take.driving=1;
        PASS953_LOG("rain_drive ms=%u",ms);
    }
    if (rain_take.driving==1 && t>=7170) {
        float v[3];
        rain_at(v,-64,-.82f);
        FD(TASK_CAR_DRIVE_TO_COORD_NOT_AGAINST_TRAFFIC,rain_take.driver,s->car,
           FD_F(v[0]),FD_F(v[1]),FD_F(v[2]),FD_F(10.f),0,s->model,1,FD_F(4.f),0);
        rain_take.driving=2;
    }
    FD(GET_CHAR_COORDINATES,duel.npc,out,out+4,out+8);
    float x=rdf32(out), y=rdf32(out+4), z=rdf32(out+8);
    float at[3];
    int event=rain_take.splash ? 0 : gta4_street_pass(pass953.vehicle,ms,x,y,z,
                                                     (city.mode&64) && !rain_take.looked ? at : NULL);
    if (event==GTA4_STREET_APPROACH) {
        int free=rain_free_to_look(d);
        if (free) {
            FD(TASK_LOOK_AT_COORD,duel.npc,FD_F(at[0]),FD_F(at[1]),FD_F(at[2]),800,0);
            rain_take.looked=1;
        }
        PASS953_LOG("rain_glance ms=%u free=%d request=%d x=%.3f y=%.3f z=%.3f",
                    ms,free,free,at[0],at[1],at[2]);
    }
    if (event==GTA4_STREET_SPLASH) {
        rain_take.splash=1;
        int free=rain_free_to_look(d);
        int ask=free && (city.mode&8) && !rain_take.looked;
        if (ask) FD(TASK_LOOK_AT_VEHICLE,duel.npc,s->car,1100,0);
        PASS953_LOG("rain_splash ms=%u free=%d request=%d",ms,free,ask);
    }
    if (!city.previous || ms-city.previous>=100) {
        gta4_street_fx_report(ms);
        FD(GET_CAR_COORDINATES,s->car,out,out+4,out+8);
        PASS953_LOG("rain_pass ms=%u x=%.2f y=%.2f z=%.2f speed=%.2f angle=%.1f "
                    "walk_x=%.2f walk_y=%.2f walk_z=%.2f wet=%.3f",
                    ms,rdf32(out),rdf32(out+4),rdf32(out+8),s->speed,s->heading,
                    x,y,z,rdf32(GVA(0x01C6DE98u)));
    }
    return !d->failed;
}
