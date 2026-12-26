#pragma once
/* Optional IV take after the recorded drive. Two lanes with measured material
 * 97 faces in the collision data of Bohan, close to the curb.
 * Bring the streaming origin with us under fade. Check the actual
 * floor and the entire lane before staging or exposing the walk. */
#if defined(__ANDROID__) || defined(GTA4_MAC_VISUAL) || defined(FOLD_DOCKS_TEST)
static const struct dock_lane {
    unsigned id;
    float x,y,z,dx,dy;
} dock_lanes[] = {
    {21,1385.55f,1625.60f,16.864f,0,1},
    {22,1369.60f,1631.35f,16.864f,1,0}
};

static struct dock_state {
    enum { DOCK_FADE,DOCK_LOAD,DOCK_PROBE,DOCK_READY,DOCK_REVEAL,DOCK_WALK } phase;
    uint64_t until;
    uint32_t walk_ms, note;
    unsigned place, tries, material, photos, leg;
    float x,y,z,offset;
    int crossed;
} docks;
static void pass953_docks_reset(void) { memset(&docks,0,sizeof docks); }

/* The long take keeps the first walk-in and final stop in the frame.
 * The two turns are farther out so the return can reach a steady run. */
/* Site 22 has a curb just past the normal endpoint. Its original
 * crossing is the walking control even in the running trial. */
static int dock_long(void) { return pass953.stride && !docks.place; }
static float dock_turn(void) { return dock_long() ? 5.4f : 2.7f; }

/* Check the long axis and a clear camera line. With both sites exhausted,
 * accept an ordinary CONCRETE lane only as a separate wet-FX control. */
static int dock_probe(struct fold_drive_call *d,const struct dock_lane *p,float offset,int concrete) {
    float x=p->x-offset*p->dy,y=p->y+offset*p->dx,z=p->z;
    float reach=dock_turn();
    int half=dock_long() ? 12 : 6;
    struct fold_survey_site h;
    unsigned hits=0,wet=0,centre=0,hard=0;
    for (int i=-half;i<=half && !d->failed;i++) {
        float a=x+.45f*i*p->dx,b=y+.45f*i*p->dy;
        if (!survey_ray(d,a,b,z+1.85f,a,b,z-.3f,&h) || fabsf(h.z-z)>.09f) continue;
        ++hits;
        if (!i) {centre=h.material; docks.z=h.z;}
        if (h.material==96 || h.material==97) ++wet;
        if (h.material==3 || h.material==4 || h.material==5 || h.material==8) ++hard;
    }
    if (!docks.tries || docks.tries%8==0 || wet || concrete)
        PASS953_LOG("docks_probe ms=%u site=%u offset=%.2f hits=%u wet=%u hard=%u centre=%u",
                    pass953.game_ms,p->id,offset,hits,wet,hard,centre);
    if (hits!=(unsigned)(2*half+1) || (concrete ? hard!=hits : (wet<5 || (centre!=96 && centre!=97)))) return 0;
    float *eye=pass953.expected;
    if (!fold_drive_vacant(d,x,y,z+.9f,.55f+reach*p->dx,.55f+reach*p->dy) ||
        survey_ray(d,x-reach*p->dx,y-reach*p->dy,z+.7f,x+reach*p->dx,y+reach*p->dy,z+.7f,&h) ||
        survey_ray(d,x,y,z+.25f,eye[0],eye[1],eye[2],&h) || d->failed) return 0;
    docks.x=x; docks.y=y; docks.material=centre; docks.offset=offset;
    return 1;
}

static void pass953_docks(struct fold_drive_call *d,uint64_t now) {
    struct fold_drive_state *s=&fd_state;
    const struct dock_lane *p=&dock_lanes[docks.place];
    struct dock_lane second={22,1369.4f,1631.f,16.864f,1,0};
    if (pass953.film && docks.place) p=&second;
    uint32_t ped=s->ped,cam=pass953.cam;
    unsigned leg_ms=pass953.film ? 6500 : 4100;
    float staging=dock_long() ? 7.1f : pass953.film ? 4.4f : 4.8f;
    s->next=now+50;
    if (docks.phase==DOCK_FADE) {
        if (!pass953_view(d) || !FD(IS_CHAR_ON_FOOT,ped) || !FD(IS_PLAYER_CONTROL_ON,s->id)) {
            fold_drive_fail("docks-busy"); return;
        }
        FD(DO_SCREEN_FADE_OUT_UNHACKED,300);
        s->hidden=1;
        docks.phase=DOCK_LOAD;
        return;
    }
    if (docks.phase==DOCK_LOAD) {
        if (!FD0(IS_SCREEN_FADED_OUT)) return;
        if (!pass953_camera(cam) || !FD(DOES_CAM_EXIST,cam)) {fold_drive_fail("docks-camera");return;}
        float *eye=pass953.expected;
        float side=pass953.film ? 2.45f : 3.4f;
        eye[0]=p->x-side*p->dy-.85f*p->dx;
        eye[1]=p->y-side*p->dx+.85f*p->dy;
        eye[2]=p->z+(pass953.film ? 2.3f : 3.3f);
        FD(REQUEST_COLLISION_AT_POSN,FD_F(p->x),FD_F(p->y),FD_F(p->z));
        FD(LOAD_SCENE,FD_F(p->x),FD_F(p->y),FD_F(p->z+1.f));
        /* With the player 2 km away LOAD_SCENE alone did not keep
         * either dock collision resident. Stage outside the probe box. */
        FD(SET_CHAR_COORDINATES_NO_OFFSET,ped,FD_F(p->x-staging*p->dx),
           FD_F(p->y-staging*p->dy),FD_F(p->z+1.35f));
        pass953_aim(d,cam,eye,p->x,p->y,p->z+.28f);
        pass953.moved=1;
        docks.phase=DOCK_PROBE;
        docks.tries=0;
        docks.until=now+5500;
        s->next=now+400;
        PASS953_LOG("docks_load ms=%u site=%u x=%.3f y=%.3f z=%.3f eye_x=%.3f eye_y=%.3f eye_z=%.3f",
                    pass953.game_ms,p->id,p->x,p->y,p->z,eye[0],eye[1],eye[2]);
        return;
    }
    if (docks.phase==DOCK_PROBE) {
        if (!pass953_view(d)) {
            if (now>=docks.until) fold_drive_fail("docks-view");
            return;
        }
        if (!docks.tries || docks.tries%8==0) {
            struct fold_survey_site centre={0};
            int found=survey_ray(d,p->x,p->y,p->z+3,p->x,p->y,p->z-4,&centre);
            fold_drive_position(d,0);
            if (s->error || d->failed) return;
            PASS953_LOG("docks_floor ms=%u site=%u found=%d z=%.4f material=%u player_z=%.3f",
                        pass953.game_ms,p->id,found,centre.z,centre.material,s->pos[2]);
            (void)found;
            if (s->pos[2]<p->z-1.8f) {fold_drive_fail("docks-falling"); return;}
            FD(REQUEST_COLLISION_AT_POSN,FD_F(p->x),FD_F(p->y),FD_F(p->z));
        }
        static const float lanes[]={.35f,0,-.35f}, backup[]={0,1.8f,-1.8f,2.4f,-2.4f};
        int concrete=docks.place && docks.tries>=24;
        float offset=concrete ? backup[(docks.tries-24)%5] : lanes[docks.tries%3];
        if (pass953.film) {offset=lanes[(docks.tries+!dock_long())%3]; concrete=0;}
        if (!dock_probe(d,p,offset,concrete)) {
            if (d->failed) return;
            s->next=now+125;
            if (++docks.tries>=24 && !docks.place && !pass953.film) {
                docks.place=1; docks.phase=DOCK_LOAD;
            } else if (docks.tries>=34) fold_drive_fail("docks-no-floor");
            return;
        }
        if (!FD(IS_CHAR_ON_FOOT,ped) || FD(IS_PED_RAGDOLL,ped) || FD(IS_CHAR_GETTING_UP,ped)) {
            fold_drive_fail("docks-busy"); return;
        }
        FD(SET_CHAR_COORDINATES_NO_OFFSET,ped,FD_F(docks.x-2.7f*p->dx),FD_F(docks.y-2.7f*p->dy),FD_F(docks.z+1.12f));
        FD(SET_CHAR_HEADING,ped,FD_F(p->dx ? 270.f : 0.f));
        docks.phase=DOCK_READY;
        docks.until=now+17000;
        s->next=now+450;
        return;
    }
    if (!pass953_view(d)) {fold_drive_fail("docks-view"); return;}
    uint32_t ms=pass953.game_ms;
    fold_drive_position(d,0);
    if (d->failed || s->error) return;
    float ax=s->pos[0]-docks.x, ay=s->pos[1]-docks.y;
    float along=ax*p->dx+ay*p->dy, lateral=ay*p->dx-ax*p->dy;
    if (docks.phase==DOCK_READY || docks.phase==DOCK_REVEAL) {
        if (now>=docks.until) {fold_drive_fail("docks-not-ready");return;}
        if (FD(IS_CHAR_WAITING_FOR_WORLD_COLLISION,ped) || !FD(IS_CHAR_ON_FOOT,ped) ||
            fabsf(s->pos[2]-docks.z-1.f)>.35f || fabsf(along+2.7f)>.45f || fabsf(lateral)>.3f) return;
        if (docks.phase==DOCK_READY) {
            FD(DO_SCREEN_FADE_IN_UNHACKED,400);
            docks.phase=DOCK_REVEAL;
            /* On the first visit the FX callbacks lagged the first
             * complete crossing by four seconds. Keep the world running. */
            s->next=now+6500;
            return;
        }
        if (!FD0(IS_SCREEN_FADED_IN) || !FD(IS_PLAYER_CONTROL_ON,s->id) || rdf32(GVA(0x01C6DE98u))<.3f) return;
        s->hidden=0;
        struct fold_survey_site h;
        if (!survey_ray(d,docks.x,docks.y,docks.z+.12f,docks.x,docks.y,docks.z-.12f,&h) ||
            h.material!=docks.material || fabsf(h.z-docks.z)>.04f) {fold_drive_fail("docks-changed");return;}
        pass953.walking=1;
        docks.walk_ms=ms;
        docks.phase=DOCK_WALK;
        PASS953_LOG("docks_walk ms=%u site=%u material=%u x=%.3f y=%.3f z=%.3f offset=%.2f wet=%.4f",
                    ms,p->id,docks.material,docks.x,docks.y,docks.z,docks.offset,rdf32(GVA(0x01C6DE98u)));
        float reach=dock_turn();
        FD(TASK_GO_STRAIGHT_TO_COORD,ped,FD_F(docks.x+reach*p->dx),FD_F(docks.y+reach*p->dy),FD_F(docks.z+1.f),pass953.film ? 2 : 3,7000);
        return;
    }
    if (fabsf(lateral)<.4f && fabsf(along)<.35f) docks.crossed=1;
    if (ms>=docks.note) {
        PASS953_LOG("docks_actor ms=%u site=%u x=%.3f y=%.3f z=%.3f along=%.3f lateral=%.3f",
                    ms,p->id,s->pos[0],s->pos[1],s->pos[2],along,lateral);
#if defined(GTA4_MAC_VISUAL) || defined(FOLD_DOCKS_TEST)
        if (pass953.stride) {
            /* The requested task mode need not be the current animation.
             * 0130C7BD and 0130C885 gate CE's footstep dispatch upstream
             * of the FX hook. Read existing fields only, never cast a ray. */
            uint32_t info=fold_trip_player(s->id), actor=info ? rd32(info+0x598) : 0;
            if (fold_trip_readable(actor,0xb84))
                PASS953_LOG("docks_stride ms=%u site=%u leg=%u source=%u mode=%u material=%u grounded=%u blocked=%u",
                            ms,p->id,docks.leg,actor,rd32(actor+0xb80),(unsigned)rd8(actor+0x14c),
                            rd8(actor+0x26c)&1u,(rd32(actor+0x28)>>23)&1u);
        }
#endif
        docks.note=ms+125;
    }
    if (docks.photos<5 && ms-docks.walk_ms>=500+(pass953.film ? 620 : 420)*docks.photos) {
        unsigned slot=docks.photos+(pass953.film ? docks.place*5 : 0);
        uint32_t first=gta4_pass953_photo(slot,1);
        if (first) {
            PASS953_LOG("docks_photo ms=%u slot=%u first=%u along=%.3f",ms,slot,first,along);
            ++docks.photos;
        }
    }
    /* Run the same three legs with either feature setting. A single
     * trigger covers the first qualifying player step in either arm. */
    if (docks.leg<2 && ms-docks.walk_ms>=leg_ms*(1+docks.leg)) {
        int reverse=docks.leg==0;
        if (!docks.crossed) {fold_drive_fail("docks-missed");return;}
        if ((reverse ? along : -along)<(dock_long() ? 4.6f : 1.9f) || fabsf(lateral)>.65f ||
            !FD(IS_CHAR_ON_FOOT,ped) || !FD(IS_PLAYER_CONTROL_ON,s->id)) {
            fold_drive_fail("docks-turn"); return;
        }
        float length=reverse ? -dock_turn() : 2.7f;
        ++docks.leg;
        /* IV cuts a wide arc when accelerating into a 180 degree turn.
         * Set the facing at the stationary endpoint before the next task. */
        if (pass953.film)
            FD(SET_CHAR_HEADING,ped,FD_F(p->dx ? (reverse ? 90.f : 270.f) : (reverse ? 180.f : 0.f)));
        int mode=(reverse ? 4 : 3)-(pass953.film ? 1 : 0);
        if (pass953.film) docks.crossed=0;
        PASS953_LOG("docks_leg ms=%u leg=%u mode=%d",ms,docks.leg,mode);
        FD(TASK_GO_STRAIGHT_TO_COORD,ped,FD_F(docks.x+length*p->dx),
           FD_F(docks.y+length*p->dy),FD_F(docks.z+1.f),mode,7000);
    }
    if (ms-docks.walk_ms<(pass953.film ? 3*leg_ms : 13700)) return;
    PASS953_LOG("docks_end ms=%u site=%u material=%u crossed=%d along=%.3f",ms,p->id,docks.material,docks.crossed,along);
    if (!docks.crossed || along<1.9f) {fold_drive_fail("docks-missed");return;}
    if (pass953.film && !docks.place) {
        /* No second recorder trigger. The player's subject stays selected. */
        docks=(struct dock_state){.place=1};
        return;
    }
    s->complete=1;
}
#else
static void pass953_docks_reset(void) {}
static void pass953_docks(struct fold_drive_call *d,uint64_t now) {
    (void)d; (void)now;
    fold_drive_fail("docks-unavailable");
}
#endif
