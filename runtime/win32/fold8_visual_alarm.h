#pragma once
/* Mac Visual, private parked car only. Include after fold8_visual_rain.h.
 * The caller owns a fresh empty car through rain_car and deletes it on exit.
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
