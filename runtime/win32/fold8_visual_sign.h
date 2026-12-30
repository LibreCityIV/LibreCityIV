#pragma once
/* Mac Visual, offline CE 1.2.0.59. Include inside pass953 after FoldDrive's
 * actor and native checks. All props are private. Only the optional watch
 * call may ask a designated scene extra to glance at a departing prop.
 * The caller owns the camera, input, world guard, take and unconditional exit.
 * Handler addresses verified against the IV SDK hashes with motion_handoff. */
enum fold_sign_native {
    FD_SIGN_CREATE = 0x01390730,       /* 75C51A26 CREATE_OBJECT_NO_OFFSET */
    FD_SIGN_DELETE = 0x01390910,       /* 62FE6290 */
    FD_SIGN_MODEL = 0x01390DF0,        /* 5CC55619 */
    FD_SIGN_BODY = 0x013909A0,         /* 39587D51 */
    FD_SIGN_FREEZE = 0x01390B20,       /* 7CA8382B */
    FD_SIGN_INVINCIBLE = 0x01391DC0,   /* 1D2F46AE */
    FD_SIGN_COLLISION = 0x01391C60,    /* 24A40229 */
    FD_SIGN_TOUCH = 0x0152FE70,        /* 3AB06137 IS_CHAR_TOUCHING_OBJECT */
    FD_SIGN_MOVE = 0x01391C80,         /* 52FD30EB */
    FD_SIGN_QUATERNION = 0x01391EA0,   /* 71270D73 */
    FD_SIGN_WAKE = 0x013919C0,         /* 378531F8 */
    FD_SIGN_DYNAMIC = 0x01391CE0,      /* 2C591CCD */
    FD_SIGN_VELOCITY = 0x01391D80,     /* 41ED206B */
    FD_SIGN_SPIN = 0x01391D40,         /* 1C7C4B89 */
    FD_SIGN_CAR_TOUCH = 0x01556E20,    /* 06CD4EB4 IS_VEHICLE_TOUCHING_OBJECT */
    FD_SIGN_PICKABLE = 0x01391C20,     /* 2DDE3785 SET_OBJECT_AS_STEALABLE */
    FD_SIGN_RECORD = 0x01391EE0,       /* 0CA93513 */
    FD_SIGN_HOLDER = 0x01390EF0,       /* 755D6DF8 GET_PED_OBJECT_IS_ATTACHED_TO */
    FD_SIGN_IMPACT = 0x01391610,       /* 6A2E514F IS_OBJECT_TOUCHING_OBJECT */
    FD_SIGN_RETURN = 0x013917C0,       /* 493B655B MARK_OBJECT_AS_NO_LONGER_NEEDED */
    FD_SIGN_BUSY = 0x0152FCF0,         /* 5DDB09F8 IS_CHAR_RESPONDING_TO_ANY_EVENT */
    FD_SIGN_COMBAT = 0x01530130,       /* 020106D6 IS_PED_IN_COMBAT */
    FD_SIGN_MELEE = 0x0152FB80,        /* 68855BE7 IS_CHAR_IN_MELEE_COMBAT */
    FD_SIGN_LOOK = 0x01549FE0          /* 27C740D0 TASK_LOOK_AT_OBJECT */
};

struct fold_sign_part { uint32_t model, handle, object; };
static struct fold_sign_state {
    struct fold_sign_part board, brick;
    uint32_t began, last, impact;
    float x, y, floor;
    unsigned mode;
    int phase, touched, rearmed, settled, left_pivot;
    uint32_t car, vehicle, sample_ms;
    float car_x, car_y;
    int clipped;
    uint32_t carried_ms;
    int carried, departed;
    uint32_t released_ms;
} fold_sign;

static uint32_t fold_sign_object(uint32_t handle) {
    return pass953_object(rd32(GVA(0x01FC2C60u)),handle);
}

static int fold_sign_has_matrix(uint32_t object) {
    return fold_trip_readable(object,0x24) && fold_trip_readable(rd32(object+0x20),0x40);
}

static int fold_sign_owned(struct fold_drive_call *d, const struct fold_sign_part *p) {
    return p->object && fold_sign_object(p->handle)==p->object &&
           fold_drive_out(d,FD_SIGN_MODEL,p->handle)==p->model && !d->failed;
}

static void fold_visual_sign_finish(struct fold_drive_call *d) {
    struct fold_sign_part *pieces[]={ &fold_sign.brick, &fold_sign.board };
    for (unsigned i=0;i<sizeof(pieces)/sizeof(pieces[0]);++i) {
        struct fold_sign_part *p=pieces[i];
        if (fold_sign_owned(d,p)) {
            wr32(d->ctx+96,p->handle);
            /* Leave a carried prop to IV if the take ends during pickup. */
            if (p==&fold_sign.brick && FD(SIGN_HOLDER,p->handle))
                FD(SIGN_RETURN,d->ctx+96);
            else FD(SIGN_DELETE,d->ctx+96);
        }
        if (p->model) FD(MARK_MODEL_AS_NO_LONGER_NEEDED,p->model);
    }
    fold_sign=(struct fold_sign_state){0};
}

/* CE can queue the body after CREATE (014A4EBA, 0138FDE0). Return 0
 * while pending, 1 when pinned, -1 on failure. Keep the original handle
 * for the next poll and for cleanup, including on timeout. */
static int fold_sign_prepare(struct fold_drive_call *d, struct fold_sign_part *p,
                             float x, float y, float z) {
    if (!p->object) {
        uint32_t out=d->ctx+96;
        wr32(out,UINT32_MAX);
        FD(SIGN_CREATE,p->model,FD_F(x),FD_F(y),FD_F(z),out,0);
        if (d->failed || !rd32(out) || rd32(out)==UINT32_MAX) return -1;
        p->handle=rd32(out);
        p->object=fold_sign_object(p->handle);
    }
    if (!fold_sign_owned(d,p)) return -1;
    if (!FD(SIGN_BODY,p->handle)) return d->failed ? -1 : 0;
    FD(SIGN_FREEZE,p->handle,1);
    FD(SIGN_INVINCIBLE,p->handle,1);
    FD(SIGN_COLLISION,p->handle,1);
    return d->failed ? -1 : 1;
}

static int fold_sign_spawn(struct fold_drive_call *d, struct fold_sign_part *p,
                           float x, float y, float z) {
    return fold_sign_prepare(d,p,x,y,z)==1;
}

/* The sign includes its own legs. The free take settled with its origin
 * .680 m above the road, well beyond the panel's IDE half-height .319.
 * Tip onto the far pair of feet. The near pair swings away from the
 * player and lands on the road again, leaving the sign turned. */
static void fold_sign_swing(struct fold_drive_call *d, uint32_t elapsed) {
    struct fold_sign_state *s=&fold_sign;
    if (s->settled) return;
    s->settled=elapsed>=800;
    float t=.001f*(float)elapsed;
    float u=fminf(1.f,t/.8f);
    float turn=u*u*(3.f-2.f*u);
    float roll=0;
    if (!s->settled) {
        float a=.18f+expf(-3.9f*t)*(.44f*sinf(11.f*t)-.18f*cosf(11.f*t));
        roll=.8f*a*(1.f-turn*turn);
    }
    float yaw=.21f*turn;
    float arm=.46f*cosf(roll)-.68f*sinf(roll);
    float side=s->left_pivot ? -1.f : 1.f;
    float x=s->x+side*(.46f-arm*cosf(yaw));
    float y=s->y+arm*sinf(yaw);
    float z=s->floor+.46f*sinf(roll)+.68f*cosf(roll);
    uint32_t h=s->board.handle;
    FD(SIGN_MOVE,h,FD_F(x),FD_F(y),FD_F(z));
    /* Rz(-yaw) Ry(roll). The lettering faces -Y in the spawn pose. */
    float sr=side*sinf(.5f*roll), cr=cosf(.5f*roll);
    float sy=side*sinf(.5f*yaw), cy=cosf(.5f*yaw);
    FD(SIGN_QUATERNION,h,FD_F(sy*sr),FD_F(cy*sr),FD_F(-sy*cr),FD_F(cy*cr));
}

static void fold_sign_unpin(struct fold_drive_call *d, uint32_t h) {
    FD(SIGN_INVINCIBLE,h,0);
    FD(SIGN_WAKE,h,1);
    FD(SIGN_FREEZE,h,0);
    FD(SIGN_DYNAMIC,h,1);
}

static int fold_sign_release(struct fold_drive_call *d, float ux, float uy, float speed) {
    struct fold_sign_part *p=&fold_sign.board;
    fold_sign_unpin(d,p->handle);
    FD(SIGN_VELOCITY,p->handle,FD_F(ux*speed),FD_F(uy*speed),FD_F(.65f));
    /* CE scales local spin by 50 * simulation dt before handing
     * it to the body. Linear velocity has no such conversion. */
    float dt=rdf32(GVA(0x01B035BCu));
    if (dt>=.001f && dt<=.25f && fold_sign_has_matrix(p->object)) {
        float w=4.4f/(50.f*dt);
        /* Convert the same world spin to the leaning board's local axes. */
        uint32_t m=rd32(p->object+0x20);
        FD(SIGN_SPIN,p->handle,FD_F(w*(ux*rdf32(m+4)-uy*rdf32(m))),
           FD_F(w*(ux*rdf32(m+20)-uy*rdf32(m+16))),
           FD_F(w*(ux*rdf32(m+36)-uy*rdf32(m+32))));
    }
    if (d->failed || !FD(SIGN_BODY,p->handle)) return -1;
    fold_sign.released_ms=fold_sign.last;
    PASS953_LOG("sign_release ms=%u",fold_sign.last);
    return fold_sign.phase=3;
}

/* 0 off (no objects), 1 fixed control, 2 loose mounting, 3 free from spawn.
 * Use a level, empty site. Supply surface Z, approach the board from -Y.
 * Returns -1 on failure, 0 while loading, 1 ready, 2 loose, 3 torn free.
 * Both controls stay at 1. In mode 3 IV alone handles every contact.
 * Call finish before leaving the scene, including on an aborted take. */
static int fold_visual_sign_step(struct fold_drive_call *d, uint32_t ms, unsigned mode,
                                 float x, float y, float ground_z) {
    struct fold_sign_state *s=&fold_sign;
    if (!mode) {
        if (s->mode) fold_visual_sign_finish(d);
        return 0;
    }
    if (mode>3 || d->failed || !fd_state.ped || FD0(GET_MISSION_FLAG) ||
        !FD(IS_CHAR_ON_FOOT,fd_state.ped)) return -1;
    if (!s->mode) {
        if (!isfinite(x) || !isfinite(y) || !isfinite(ground_z)) return -1;
        /* A missing lifted handler aborts FoldDrive before its cleanup. */
        static const uint32_t handlers[]={
            FD_SIGN_CREATE, FD_SIGN_DELETE, FD_SIGN_MODEL, FD_SIGN_BODY, FD_SIGN_FREEZE,
            FD_SIGN_INVINCIBLE, FD_SIGN_COLLISION, FD_SIGN_TOUCH, FD_SIGN_MOVE,
            FD_SIGN_QUATERNION, FD_SIGN_WAKE, FD_SIGN_DYNAMIC, FD_SIGN_VELOCITY, FD_SIGN_SPIN
        };
        for (unsigned i=0;i<sizeof(handlers)/sizeof(handlers[0]);++i) {
            if (!gta4_dispatch_lookup(handlers[i])) {
                PASS953_LOG("sign_missing ms=%u va=%08x",ms,handlers[i]);
                return -1;
            }
        }
        s->mode=mode;
        s->began=ms;
        s->x=x;
        s->y=y;
        s->floor=ground_z;
        s->board.model=0x2A839A55u; /* caution_sign */
        FD(REQUEST_MODEL,s->board.model);
        return d->failed ? -1 : 0;
    }
    if (mode!=s->mode) return -1;
    if (!s->phase) {
        if (ms-s->began>5000) return -1;
        if (!FD(HAS_MODEL_LOADED,s->board.model)) return d->failed ? -1 : 0;
        if (!fold_drive_vacant(d,s->x,s->y+.65f,s->floor,.85f,1.35f)) return -1;
        if (!fold_sign_spawn(d,&s->board,s->x,s->y,s->floor+.68f)) return -1;
        if (mode==3) {
            fold_sign_unpin(d,s->board.handle);
            if (d->failed) return -1;
        }
        PASS953_LOG("sign_ready ms=%u mode=%u",ms,mode);
        s->last=ms;
        return s->phase=1;
    }
    if (ms==s->last) return s->phase;
    s->last=ms;
    if (!fold_sign_owned(d,&s->board)) return -1;
    uint32_t h=s->board.handle;
    if (s->phase==3) return 3;
    int touch=!!FD(SIGN_TOUCH,fd_state.ped,h);
    if (d->failed) return -1;
    int began=touch && !s->touched;
    s->touched=touch;
    if (began) PASS953_LOG("sign_touch ms=%u phase=%d armed=%d",ms,s->phase,s->rearmed);
    if (mode!=2) return 1;
    if (s->phase==1 && began) {
        /* The city step already sampled the player. Pick the support
         * once, keeping the original right pivot for central bumps. */
        s->left_pivot=fd_state.pos[0]>s->x+.12f;
        s->impact=ms;
        s->phase=2;
    } else if (s->phase==2) {
        /* Do not count contact chatter or the swinging board retreating
         * from a stationary player. Require an actual step back. */
        if (!touch && !s->rearmed && ms-s->impact>=200) {
            uint32_t out=d->ctx+96;
            FD(GET_CHAR_COORDINATES,fd_state.ped,out,out+4,out+8);
            if (!d->failed && rdf32(out+4)<s->y-.9f) {
                s->rearmed=1;
                PASS953_LOG("sign_rearmed ms=%u",ms);
            }
        }
        if (began && s->rearmed) return fold_sign_release(d,0,1,2.15f);
        /* The native rotation handler needs a live object matrix. */
        if (!fold_sign_has_matrix(s->board.object)) return -1;
        fold_sign_swing(d,ms-s->impact);
    }
    return d->failed ? -1 : s->phase;
}

/* Optional drive-by. The caller supplies one scene car, the player remains
 * on foot. Only the car's own contact list can trigger the break. Do not
 * change its flags or use a near miss as evidence of a collision. */
static inline int fold_visual_sign_traffic(struct fold_drive_call *d, uint32_t ms,
                                          unsigned mode, float x, float y, float ground_z,
                                          uint32_t car) {
    int phase=fold_visual_sign_step(d,ms,mode,x,y,ground_z);
    struct fold_sign_state *s=&fold_sign;
    if (phase<=0 || phase==3) return phase;
    if (!car) {
        s->car=0;
        return phase;
    }
    uint32_t v=pass953_object(rd32(GVA(0x01C722A4u)),car);
    if (!v || !fold_sign_has_matrix(v)) return -1;
    if (car!=s->car && !gta4_dispatch_lookup(FD_SIGN_CAR_TOUCH)) return -1;
    uint32_t m=rd32(v+0x20), elapsed=ms-s->sample_ms;
    float cx=rdf32(m+0x30), cy=rdf32(m+0x34);
    if (!isfinite(cx) || !isfinite(cy)) return -1;
    int continuous=car==s->car && v==s->vehicle && elapsed<=125;
    if (continuous && !elapsed) return phase;
    float dx=cx-s->car_x, dy=cy-s->car_y;
    s->car=car;
    s->vehicle=v;
    s->sample_ms=ms;
    s->car_x=cx;
    s->car_y=cy;
    int hit=!!FD(SIGN_CAR_TOUCH,car,s->board.handle);
    if (d->failed) return -1;
    int began=hit && continuous && !s->clipped;
    s->clipped=hit;
    if (!began) return phase;
    float travel=sqrtf(dx*dx+dy*dy), speed=1000.f*travel/(float)elapsed;
    PASS953_LOG("sign_car ms=%u speed=%.2f",ms,speed);
    if (mode!=2 || !(speed>=2.f && speed<=25.f)) return phase;
    return fold_sign_release(d,dx/travel,dy/travel,fminf(4.f,.45f*speed));
}

/* Optional throw from the south. The player chooses whether to pick up and
 * throw the brick. No input, weapon, task or attachment is set here. */
static inline int fold_visual_sign_throw(struct fold_drive_call *d, uint32_t ms,
                                        unsigned mode, float x, float y, float ground_z) {
    int phase=fold_visual_sign_step(d,ms,mode,x,y,ground_z);
    struct fold_sign_state *s=&fold_sign;
    struct fold_sign_part *p=&s->brick;
    if (!mode || phase<0 || phase==3) return phase;
    if (!p->model) {
        if (!gta4_dispatch_lookup(FD_SIGN_PICKABLE) || !gta4_dispatch_lookup(FD_SIGN_RECORD) ||
            !gta4_dispatch_lookup(FD_SIGN_HOLDER) || !gta4_dispatch_lookup(FD_SIGN_IMPACT) ||
            !gta4_dispatch_lookup(FD_SIGN_RETURN)) return -1;
        p->model=0xFE520830u; /* cj_proc_brick, stock ThrownWeaponInfo grip */
        FD(REQUEST_MODEL,p->model);
        return d->failed ? -1 : 0;
    }
    if (!phase) return 0;
    if (!p->object) {
        if (ms-s->began>5000) return -1;
        if (!FD(HAS_MODEL_LOADED,p->model)) return d->failed ? -1 : 0;
        float bx=s->x+.40f, by=s->y-1.85f, bz=s->floor+.01f;
        if (!fold_drive_vacant(d,bx,by,bz,.18f,.12f) ||
            !fold_sign_spawn(d,p,bx,by,bz)) return -1;
        fold_sign_unpin(d,p->handle);
        FD(SIGN_PICKABLE,p->handle,1);
        FD(SIGN_RECORD,s->board.handle,1);
        PASS953_LOG("sign_brick ms=%u",ms);
        return d->failed ? -1 : phase;
    }
    if (!fold_sign_owned(d,p)) return -1;
    uint32_t holder=FD(SIGN_HOLDER,p->handle);
    if (d->failed) return -1;
    if (holder) {
        if (holder==fd_state.ped && !s->carried) PASS953_LOG("sign_carry ms=%u",ms);
        s->carried=holder==fd_state.ped;
        s->carried_ms=ms;
        return phase;
    }
    if (!s->carried || ms-s->carried_ms>1500) {
        s->carried=0;
        return phase;
    }
    if (!FD(SIGN_IMPACT,s->board.handle,p->handle)) return d->failed ? -1 : phase;
    s->carried=0;
    PASS953_LOG("sign_hit ms=%u phase=%d",ms,phase);
    if (mode!=2) return phase;
    if (phase==2) return fold_sign_release(d,0,1,2.15f);
    s->impact=ms;
    return s->phase=2;
}

/* After a successful step in a clear, open shot. Pass only a scene extra
 * and its original pointer, or zeroes to observe departure without a look.
 * A release request alone is insufficient. Leave competing reactions alone. */
static inline void fold_visual_sign_watch(struct fold_drive_call *d, uint32_t ms,
                                          uint32_t npc, uint32_t original) {
    struct fold_sign_state *s=&fold_sign;
    if (d->failed || s->phase!=3 || s->last!=ms || s->departed ||
        ms-s->released_ms>750 || !fold_sign_has_matrix(s->board.object)) return;
    uint32_t b=rd32(s->board.object+0x20);
    float x=rdf32(b+0x30), y=rdf32(b+0x34), z=rdf32(b+0x38);
    float dx=x-s->x, dy=y-s->y;
    /* Even at peak tilt the mounted centre stays within 30 cm in plan. */
    if (!isfinite(x) || !isfinite(y) || !isfinite(z) ||
        (dx*dx+dy*dy<.09f && z>s->floor+.48f)) return;
    s->departed=1;
    PASS953_LOG("sign_departed ms=%u dx=%.2f dy=%.2f z=%.2f",ms,dx,dy,z);
    if (!npc || npc==fd_state.ped || !original ||
        pass953_object(rd32(GVA(0x02246F1Cu)),npc)!=original ||
        !fold_trip_readable(original,0xbf8) || !fold_sign_has_matrix(original) ||
        !fold_trip_readable(rd32(original+0x224),0x320)) return;
    /* CE's look manager can replace an equal-priority request. Require
     * the original owner and an empty slot even for coordinate targets. */
    if (rd32(original+0xbf0)!=original || rd32(original+0xbf4)) return;
    uint32_t m=rd32(original+0x20);
    dx=x-rdf32(m+0x30);
    dy=y-rdf32(m+0x34);
    if (!(dx*dx+dy*dy<=36.f && dx*rdf32(m+0x10)+dy*rdf32(m+0x14)>0.f)) return;
    if (!gta4_dispatch_lookup(FD_SIGN_BUSY) || !gta4_dispatch_lookup(FD_SIGN_COMBAT) ||
        !gta4_dispatch_lookup(FD_SIGN_MELEE) || !gta4_dispatch_lookup(FD_SIGN_LOOK)) return;
    if (FD(IS_CHAR_DEAD,npc) || !FD(IS_CHAR_ON_FOOT,npc) || FD(IS_PED_RAGDOLL,npc) ||
        FD(IS_CHAR_GETTING_UP,npc) || FD(SIGN_BUSY,npc) ||
        FD(SIGN_COMBAT,npc) || FD(SIGN_MELEE,npc) || d->failed) return;
    FD(SIGN_LOOK,npc,s->board.handle,1100,0);
    PASS953_LOG("sign_look_request ms=%u",ms);
}
