#pragma once
/* Mac Visual, private parked car only. Include after fold8_visual_rain.h.
 * The caller owns a fresh empty car through rain_car and releases it on exit.
 * Call after the on-foot world guard. Keep IV's own lights, alarm and timer.
 * 0 reset the observer, 1 arm only, 2 also react to new player damage. */
enum {
    FD_STREET_ARM = 0x01557F20,    /* 0CF76EE0 SET_VEH_ALARM */
    FD_STREET_ALARM = 0x01558300   /* 5E5047AC TRIGGER_VEH_ALARM */
};

static inline int fold_street_alarm(struct fold_drive_call *d, uint32_t ms, unsigned mode) {
    static struct alarm_take {
        uint32_t handle, car, player;
        unsigned mode;
        int credited, finished;
    } s;
    if (!mode) {s=(struct alarm_take){0}; return 0;}
    if (s.finished) return 1;
    uint32_t car=pass953.vehicle, h=fd_state.car;
    if (mode>2 || d->failed || !car || !h || !fd_state.ped ||
        (s.mode && (s.mode!=mode || s.car!=car || s.handle!=h)) ||
        pass953_object(rd32(GVA(0x01C722A4u)),h)!=car ||
        !fold_trip_readable(car,0x1308)) return -1;
    uint32_t ped=pass953_object(rd32(GVA(0x02246F1Cu)),fd_state.ped);
    if (!fold_trip_readable(ped,0x270) || (s.mode && ped!=s.player) ||
        (rd8(ped+0x26c)&4) || rd32(car+0xf50)) return -1;
    unsigned seats=rd8(car+0x1070); /* CE GET_NUMBER_OF_PASSENGERS, 013D9450 */
    if (seats>8) return -1;
    for (unsigned i=0;i<seats;++i) if (rd32(car+0xf54+4*i)) return -1;

    /* On-foot HAS_CAR_BEEN_DAMAGED_BY_CHAR, 0155C110. Never clear the
     * game's attribution. Ignore an old hit, a brush and another attacker. */
    int player=rd32(car+0x1e4)==ped;
    unsigned timer=rd16(car+0xf48);
    if (!s.mode) {
        if ((timer && timer!=0xffff) || !gta4_dispatch_lookup(FD_GET_CAR_MODEL) ||
            !gta4_dispatch_lookup(FD_STREET_ARM) ||
            (mode==2 && !gta4_dispatch_lookup(FD_STREET_ALARM)) ||
            !rain_car(d)) return -1;
        if (!timer) FD(STREET_ARM,h,1);
        if (d->failed || rd16(car+0xf48)!=0xffff) return -1;
        s=(struct alarm_take){h,car,ped,mode,player,0};
        PASS953_LOG("street_alarm ms=%u mode=%u state=armed previous=%u credited=%d",
                    ms,mode,timer,player);
        return 0;
    }
    int fresh=player && !s.credited;
    s.credited=player;
    if (timer==0xffff && !fresh) return 0;
    int request=timer==0xffff && mode==2;
    if (request) {
        uint32_t owner=rd32(car+0x6c);
        if ((owner && !fold_trip_readable(owner,15)) || !rain_car(d)) return -1;
        FD(STREET_ALARM,h);
        if (d->failed) return -1;
    }
    timer=rd16(car+0xf48);
    PASS953_LOG("street_alarm ms=%u mode=%u state=sample fresh=%d request=%d timer=%u",
                ms,mode,fresh,request,timer);
    /* Leave the armed control observable in case IV responds one tick later. */
    s.finished=request || timer!=0xffff;
    return s.finished;
}

#ifdef GTA4_MAC_VISUAL
/* Separate hands-on take on the same wet block as rain_stand. No driver,
 * scripted player input, forced lights, invented sound or street car lookup.
 * Pass953 has already requested the Sultan. FoldDrive releases it on exit. */
static uint32_t fold_parked_handle;

static void fold_parked_finish(struct fold_drive_call *d) {
    fold_street_alarm(d,0,0);
    if (fold_parked_handle && fd_state.car==fold_parked_handle &&
        (!d || d->failed || !rain_car(d))) fd_state.car=0;
    fold_parked_handle=0;
}

/* Call after the on-foot guard, before city.began. 0 settling, 1 ready,
 * -1 abort. Pass started=1 on subsequent ticks, even after the first hit. */
static int fold_parked_step(struct fold_drive_call *d,uint32_t ms,unsigned mode,int started) {
    struct fold_drive_state *s=&fd_state;
    if (!d || d->failed || mode>2 || !s->ped || s->model!=0x39da2754u) return -1;
    if (!fold_parked_handle) {
        if (started || s->car || pass953.vehicle || !gta4_dispatch_lookup(FD_GET_CAR_MODEL) ||
            !FD(HAS_MODEL_LOADED,s->model)) return -1;
        float p[3];
        rain_at(p,14.f,3.25f);
        /* Reject a kerb, missing road or occupied space at the proposed bay. */
        struct fold_survey_site hit;
        for (int i=0;i<5;i++) {
            float x=p[0]+(i ? (i&1 ? .9f : -.9f) : 0.f);
            float y=p[1]+(i ? (i>2 ? 1.65f : -1.65f) : 0.f);
            if (!survey_ray(d,x,y,p[2]+2,x,y,p[2]-2,&hit) || hit.material!=8 ||
                (i && fabsf(hit.z-p[2])>.22f)) return -1;
            if (!i) p[2]=hit.z;
        }
        if (!fold_drive_vacant(d,p[0],p[1],p[2],1.45f,2.85f)) return -1;
        uint32_t out=d->ctx+96;
        wr32(out,0);
        FD(CREATE_CAR,s->model,FD_F(p[0]),FD_F(p[1]),FD_F(p[2]+.55f),out,1);
        if (d->failed || !rd32(out) || rd32(out)==UINT32_MAX) return -1;
        s->car=fold_parked_handle=rd32(out);
        pass953.vehicle=pass953_object(rd32(GVA(0x01C722A4u)),s->car);
        if (!rain_car(d) || fold_drive_out(d,FD_GET_DRIVER_OF_CAR,s->car) || d->failed)
            return -1;
        FD(SET_CAR_HEADING,s->car,FD_F(0.f));
        FD(SET_CAR_ON_GROUND_PROPERLY,s->car);
        return d->failed ? -1 : 0;
    }
    if (s->car!=fold_parked_handle || !pass953.vehicle ||
        pass953_object(rd32(GVA(0x01C722A4u)),s->car)!=pass953.vehicle) return -1;
    if (!started) {
        if (FD(IS_CAR_WAITING_FOR_WORLD_COLLISION,s->car) ||
            !FD(IS_VEHICLE_ON_ALL_WHEELS,s->car) || !(s->speed<.22f)) return d->failed ? -1 : 0;
        if (!rain_car(d) || fold_drive_out(d,FD_GET_DRIVER_OF_CAR,s->car) || d->failed)
            return -1;
        PASS953_LOG("parked_ready ms=%u mode=%u car=%08x speed=%.3f",ms,mode,s->model,s->speed);
    }
    if (mode && fold_street_alarm(d,ms,mode)<0) return -1;
    return 1;
}
#endif
