#pragma once
/* Optional hands-on shelter take. Include after fold8_visual_shelter.h.
 * The existing city cleanup owns fold_sign.brick. The shelter is never
 * claimed, marked, unpinned, damaged by script or passed to a native. */

/* Original composite, including the state before any damage cache exists.
 * A bit denotes a populated collision slot, not a glass ID or a clear ray. */
static inline void fold_shelter_parts(uint32_t ms, const char *event) {
    uint32_t obj=fold_shelter_seen.object;
    if (!obj || fold_sign_object(fold_shelter_seen.handle)!=obj ||
        !fold_trip_readable(obj,0x3c)) goto unknown;
    uint32_t body=rd32(obj+0x38);
    if (!fold_trip_readable(body,16) || rd32(body+12)!=obj) goto unknown;
    uint32_t archetype=rd32(body+4);
    if (!fold_trip_readable(archetype,16)) goto unknown;
    uint32_t bound=rd32(archetype+12);
    if (!fold_trip_readable(bound,0x94) || rd8(bound+4)!=12) goto unknown;
    uint32_t list=rd32(bound+0x80), n=rd16(bound+0x90);
    if (!n || n>64 || !fold_trip_readable(list,4*n)) goto unknown;
    unsigned long long live=0;
    for (unsigned i=0;i<n;++i) if (rd32(list+4*i)) live|=1ull<<i;
    PASS953_LOG("shelter_parts ms=%u event=%s handle=%u n=%u live=%016llx",
                ms,event,fold_shelter_seen.handle,n,live);
    return;
unknown:
    PASS953_LOG("shelter_parts ms=%u event=%s state=unknown",ms,event);
}

static int fold_shelter_offer(struct fold_drive_call *d, uint32_t ms,
                              float x, float y, float ground_z) {
    struct fold_sign_state *s=&fold_sign;
    struct fold_sign_part *p=&s->brick;
    uint32_t obj=fold_shelter_seen.object;
    if (d->failed || !fd_state.ped || s->mode || !obj ||
        fold_sign_object(fold_shelter_seen.handle)!=obj) return -1;
    if (!p->model) {
        static const uint32_t handlers[]={
            FD_SIGN_MODEL,FD_SIGN_CREATE,FD_SIGN_DELETE,FD_SIGN_BODY,FD_SIGN_FREEZE,
            FD_SIGN_INVINCIBLE,FD_SIGN_COLLISION,FD_SIGN_WAKE,FD_SIGN_DYNAMIC,
            FD_SIGN_PICKABLE,FD_SIGN_RECORD,FD_SIGN_HOLDER,FD_SIGN_RETURN
        };
        for (unsigned i=0;i<sizeof(handlers)/sizeof(handlers[0]);++i)
            if (!gta4_dispatch_lookup(handlers[i])) return -1;
        if (!(fabsf(ground_z-fold_shelter_seen.site.z)<.5f)) return -1;
        p->model=0xfe520830u; /* cj_proc_brick, stock ThrownWeaponInfo grip */
        s->began=ms;
        s->x=x;
        s->y=y;
        s->floor=ground_z;
        FD(REQUEST_MODEL,p->model);
        return d->failed ? -1 : 0;
    }
    if (!p->object) {
        if (ms-s->began>5000) return -1;
        if (!FD(HAS_MODEL_LOADED,p->model)) return d->failed ? -1 : 0;
        if (!fold_drive_vacant(d,s->x,s->y,s->floor,.18f,.18f) ||
            !fold_sign_spawn(d,p,s->x,s->y,s->floor+.01f)) return -1;
        fold_sign_unpin(d,p->handle);
        FD(SIGN_PICKABLE,p->handle,1);
        FD(SIGN_RECORD,p->handle,1);
        if (d->failed) return -1;
        fold_shelter_parts(ms,"ready");
        return 1;
    }
    if (!fold_sign_owned(d,p) || !fold_trip_readable(p->object,0x16c)) return -1;
    uint32_t holder=FD(SIGN_HOLDER,p->handle);
    if (d->failed) return -1;
    int hit=fold_shelter_contact(p->object,obj);
    int edge=hit==1 && !s->clipped;
    s->clipped=hit!=0;
    if (holder) {
        if (!s->carried && holder==fd_state.ped) fold_shelter_parts(ms,"held");
        s->carried=holder==fd_state.ped;
        s->departed=0;
        s->carried_ms=ms;
    } else if (s->carried) {
        if (!s->departed) fold_shelter_parts(ms,"released");
        s->departed=1;
        if (ms-s->carried_ms>1500) s->carried=0;
        else if (edge) {
            s->carried=s->departed=0;
            fold_shelter_parts(ms,"contact");
            return 2;
        }
    }
    return 1;
}

/* Original #119 hand test. Supply the surveyed ground at the brick. */
static inline int fold_shelter_throw(struct fold_drive_call *d, uint32_t ms,
                                     int from_east, float ground_z) {
    if (fold_shelter_seen.site.model!=fold_shelter_119.model) return -1;
    return fold_shelter_offer(d,ms,fold_shelter_119.x+(from_east ? 2.30f : -2.30f),
                              fold_shelter_119.y,ground_z);
}

#ifdef GTA4_MAC_VISUAL
/* queens_m.wpl #290, bm_busstop5. The 4.09 m frontage has three upper
 * and three lower window groups. Probe the upper row, never assume that
 * the ordering in the text file is the live collision ordering. */
static const struct fold_shelter_site fold_dukes_stop={
    0x4bca75efu,1817.1581f,638.1862f,27.7458f,1.30f,29.14f
};

static inline void fold_dukes_stand(float p[3], int east) {
    p[0]=fold_dukes_stop.x+(east ? 3.f : -3.f);
    p[1]=fold_dukes_stop.y;
    p[2]=fold_dukes_stop.z+1.06f;
}

/* Hands-on only. The caller owns the ordinary on-foot checks, game
 * input and fold_visual_sign_finish. No island visit or scripted walk.
 * 0 waiting, 1 active, 2 fresh contact after release, -1 stop. */
static inline int fold_dukes_step(struct fold_drive_call *d, uint32_t ms, uint32_t elapsed,
                                  int east, int offer) {
    const struct fold_shelter_site *site=&fold_dukes_stop;
    if (!d || d->failed || !fd_state.ped || (offer!=0 && offer!=1)) return -1;
    if (!elapsed) fold_shelter_observe_at(d,ms,site);
    if (fold_shelter_seen.site.model!=site->model) return -1;
    fold_shelter_step(d,ms);
    if (!fold_shelter_seen.object) return fold_shelter_seen.retried ? -1 : 0;
    fold_shelter_glass(d,ms);
    if (d->failed) return -1;
    if (!offer) return 1;

    /* Put the brick ahead and to the right of the expected approach.
     * The player still has to pick it up, aim and throw it in IV. */
    float side=east ? 1.f : -1.f;
    float x=site->x+side*1.40f, y=site->y+side*.75f;
    float ground_z=fold_sign.floor;
    if (!fold_sign.brick.model) {
        struct fold_survey_site floor;
        if (!survey_ray(d,x,y,site->z+.50f,x,y,site->z-.75f,&floor) ||
            !(fabsf(floor.z-site->z)<.5f)) return -1;
        ground_z=floor.z;
        PASS953_LOG("dukes_brick ms=%u x=%.4f y=%.4f z=%.4f",ms,x,y,ground_z);
    }
    int result=fold_shelter_offer(d,ms,x,y,ground_z);
    if (result==2) fold_sign.impact=ms;
    /* A dropped brick and an unrecorded impact both need a control
     * sample. Neither qualifies as a confirmed contact. */
    int after=fold_sign.impact && ms-fold_sign.impact>=250;
    if (result>0 && (after || (fold_sign.departed && !fold_sign.carried))) {
        if (after) fold_sign.impact=0;
        else fold_sign.departed=0;
        fold_shelter_parts(ms,after ? "after" : "unconfirmed");
        fold_shelter_seen.probed=0;
        fold_shelter_glass(d,ms);
    }
    return d->failed ? -1 : result;
}
#endif
