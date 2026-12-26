#pragma once
/* Move the camera with the near rear wheel on the flatter part of the same
 * recording. A second playback keeps the validated fixed-camera pass intact.
 * Observe only the original car. Stop before the turn and release its handle. */
static void pass953_tracking(struct fold_drive_call *d, uint64_t now) {
    struct fold_drive_state *s=&fd_state;
    const uint32_t car=s->car, cam=pass953.cam, out=d->ctx+96;
    int curve=pass953.curve;
    if (!pass953_view(d) || !FD(IS_CHAR_ON_FOOT,s->ped) || !FD(IS_PLAYER_CONTROL_ON,s->id) ||
        fold_drive_out(d,FD_GET_DRIVER_OF_CAR,car) ||
        pass953_object(rd32(GVA(0x01C722A4u)),car)!=pass953.vehicle) {
        fold_drive_fail("tracking-view"); return;
    }
    s->next=now;
    if (!pass953.started) {
        if (FD(IS_PLAYBACK_GOING_ON_FOR_CAR,car)) {fold_drive_fail("tracking-busy");return;}
        int loaded=!!FD(HAS_CAR_RECORDING_BEEN_LOADED,953);
        if (loaded && !pass953_route(d)) {fold_drive_fail("tracking-route");return;}
        int free_lane=fold_drive_vacant(d,pass953_origin[0],pass953_origin[1],pass953_origin[2],3.2f,1.9f);
        if (d->failed) return;
        if (!loaded || !free_lane) {
            if (!pass953.stages++) {
                PASS953_LOG("track_wait ms=%u loaded=%d free=%d",pass953.game_ms,loaded,free_lane);
                if (!loaded) FD(REQUEST_CAR_RECORDING,953);
            }
            if (pass953.game_ms-pass953.since<4400) {s->next=now+180;return;}
            if (curve) {fold_drive_fail("curve-unavailable");return;}
            /* A missed replay must stay visible in the report. Walks are
             * independent and can still be collected under the same lease. */
            PASS953_LOG("track_skip ms=%u loaded=%d free=%d",pass953.game_ms,loaded,free_lane);
            wr32(out,car);
            FD(MARK_CAR_AS_NO_LONGER_NEEDED,out);
            s->released_car=car;
            s->car=0;
            return;
        }
        for (unsigned i=0;i<24;i++)
            if (rd8(GVA(0x01FE7890u)+i)) {fold_drive_fail("playback-busy");return;}
        FD(START_PLAYBACK_RECORDED_CAR,car,953);
        pass953.started=1;
        pass953.play=0;
        if (curve) {
            __atomic_store_n(&pass953_curve_car,pass953.vehicle,__ATOMIC_RELEASE);
            /* The straight road had almost no wet FX. Look down at the
             * inner tyre as it settles back onto the crosswalk. */
            float *eye=pass953.expected;
            eye[0]=906.2f; eye[1]=-553.55f; eye[2]=16.4f;
            pass953_aim(d,cam,eye,908.7f,-555.f,13.13f);
            pass953.moved=1;
        } else __atomic_store_n(&pass953_tracking_car,pass953.vehicle,__ATOMIC_RELEASE);
        PASS953_LOG("track_start ms=%u car=%u",pass953.game_ms,car);
        return;
    }
    if (!pass953_owns_slot(pass953.vehicle) || !FD(IS_PLAYBACK_GOING_ON_FOR_CAR,car) ||
        FD(GET_CURRENT_PLAYBACK_NUMBER_FOR_CAR,car)!=953) {fold_drive_fail("tracking-lost");return;}
    float elapsed=pass953_number(FD(FIND_TIME_POSITION_IN_RECORDING,car));
    if (!(elapsed>=0 && elapsed<(curve ? 5400 : 3100)) || (uint32_t)(elapsed+.5f)<pass953.play) {
        fold_drive_fail("tracking-clock");return;
    }
    pass953.play=(uint32_t)(elapsed+.5f);
    if (pass953.play>=(curve ? 5110u : 2280u)) {
        __atomic_store_n(&pass953_curve_car,0,__ATOMIC_RELEASE);
        __atomic_store_n(&pass953_tracking_car,0,__ATOMIC_RELEASE);
        FD(STOP_PLAYBACK_RECORDED_CAR,car);
        pass953.started=0;
        wr32(out,car);
        FD(MARK_CAR_AS_NO_LONGER_NEEDED,out);
        s->released_car=car;
        s->car=0;
        if (curve) s->complete=1;
        PASS953_LOG("track_end ms=%u play=%u",pass953.game_ms,pass953.play);
        return;
    }
    if (!curve) {
        float x=s->pos[0],y=s->pos[1],z=s->pos[2],*eye=pass953.expected;
        eye[0]=x-4.1f; eye[1]=y-3.1f; eye[2]=z+1.85f;
        pass953_aim(d,cam,eye,x-2.85f,y-.68f,z-.28f);
        pass953.moved=1;
    }
    unsigned target=curve ? 3750+560*pass953.shots : 650+950*pass953.shots;
    if (pass953.shots<2 && pass953.play>=target) {
        unsigned slot=12+pass953.shots;
        uint32_t first=gta4_pass953_photo(slot,1);
        if (!first) {fold_drive_fail("tracking-busy");return;}
        PASS953_LOG("track_frame ms=%u slot=%u first=%u play=%u",pass953.game_ms,slot,first,pass953.play);
        ++pass953.shots;
    }
}
