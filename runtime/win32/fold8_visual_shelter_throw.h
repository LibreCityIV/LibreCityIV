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

/* Call only when opted in, after the first observation and the on-foot
 * city checks. Supply the surveyed ground at (130.8008 +/- 2.30,895.4729).
 * -1 stop, 0 loading, 1 active, 2 fresh released-prop contact. */
static inline int fold_shelter_throw(struct fold_drive_call *d, uint32_t ms,
                                     int from_east, float ground_z) {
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
        if (!(fabsf(ground_z-13.711f)<.5f)) return -1;
        p->model=0xfe520830u; /* cj_proc_brick, stock ThrownWeaponInfo grip */
        s->began=ms;
        s->x=130.8008f+(from_east ? 2.30f : -2.30f);
        s->y=895.4729f;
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
        s->carried_ms=ms;
    } else if (s->carried) {
        if (ms-s->carried_ms>1500) s->carried=0;
        else if (edge) {
            s->carried=0;
            fold_shelter_parts(ms,"contact");
            return 2;
        }
    }
    return 1;
}
