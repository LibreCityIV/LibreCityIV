#pragma once
/* Optional shelter takes. Include after fold8_visual_shelter.h.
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

static int fold_shelter_loaded(struct fold_drive_call *d, uint32_t ms) {
    struct fold_sign_part *p=&fold_sign.brick;
    if (ms-fold_sign.began>5000) {
        PASS953_LOG("dukes_test ms=%u event=%s handle=%u",ms,
                    p->object ? "body_timeout" : "model_timeout",p->handle);
        return -1;
    }
    if (!FD(HAS_MODEL_LOADED,p->model)) return d->failed ? -1 : 0;
    return 1;
}

static int fold_shelter_prepare(struct fold_drive_call *d, uint32_t ms,
                                float x, float y, float z) {
    struct fold_sign_part *p=&fold_sign.brick;
    int waiting=!!p->object;
    int result=fold_sign_prepare(d,p,x,y,z);
    if (result<0)
        PASS953_LOG("dukes_test ms=%u event=spawn_failed handle=%u object=%d failed=%d",
                    ms,p->handle,!!p->object,d->failed);
    else if ((!waiting && !result) || (waiting && result))
        PASS953_LOG("dukes_test ms=%u event=%s handle=%u elapsed=%u",ms,
                    result ? "body_ready" : "body_pending",p->handle,ms-fold_sign.began);
    return result;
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
    if (!s->phase) {
        int loaded=fold_shelter_loaded(d,ms);
        if (loaded!=1) return loaded;
        if (!fold_drive_vacant(d,s->x,s->y,s->floor,.18f,.18f)) return -1;
        int ready=fold_shelter_prepare(d,ms,s->x,s->y,s->floor+.01f);
        if (ready!=1) return ready;
        fold_sign_unpin(d,p->handle);
        FD(SIGN_PICKABLE,p->handle,1);
        FD(SIGN_RECORD,p->handle,1);
        if (d->failed) return -1;
        fold_shelter_parts(ms,"ready");
        return s->phase=1;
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

/* Private Mac scene with a fresh model. Apply only the shop-window capacity
 * from ld_show_glass3 to the two upper groups of bm_busstop5 once. Other
 * instances of that model can share the definition for this process.
 * The collision solver, cache, joints and fragment list remain IV's. */
static int fold_dukes_display_pending;
static int fold_dukes_display(struct fold_drive_call *d, uint32_t ms) {
    if (!fold_dukes_display_pending) return 1;
    fold_dukes_display_pending=0;
    const struct fold_shelter_site *s=&fold_dukes_stop;
    uint32_t obj=fold_shelter_seen.object, handle=fold_shelter_seen.handle;
    if (fold_shelter_seen.site.model!=s->model || fold_shelter_seen.probed ||
        !obj || fold_sign_object(handle)!=obj || !fold_trip_readable(obj,0x3c) ||
        rd16(obj+0x2e)!=1628) return 0;
    uint32_t type=0, body=0, fields[2]={0};
    unsigned part[2]={0};
    for (int bay=-1;bay<=1;bay++) {
        float y=s->y+bay*s->bay;
        struct fold_shelter_hit hit;
        if (fold_shelter_ray(d,s->x+1.5f,y,s->probe_z,s->x,y,s->probe_z,&hit)!=1) return 0;
        int group, bone;
        uint32_t fragment=0;
        int tag=fold_shelter_tag(hit.body,hit.part,&group,&bone,&fragment);
        if (!fragment || (type && (fragment!=type || hit.body!=body))) return 0;
        type=fragment;
        body=hit.body;
        if (!bay) {
            if (group!=0 || tag!=0 || hit.material!=55) return 0;
            continue;
        }
        if (hit.material!=74 || group!=(bay<0 ? 3 : 1) || tag!=(bay<0 ? 6512 : 6143) ||
            !(fabsf(hit.x-(s->x+.7015f))<.02f)) return 0;
        uint32_t tune=fold_shelter_tune(type,group), page, bytes;
        int prot;
        if (!tune || (tune&3) || rdf32(tune)!=100.f || rdf32(tune+4)!=5250.f ||
            gta4_mem_query(tune,&page,&bytes,&prot)!=1 || prot!=GTA4_PROT_RW ||
            bytes<8 || tune<page || tune-page>bytes-8) return 0;
        fields[bay>0]=tune;
        part[bay>0]=hit.part;
    }
    if (d->failed || fold_sign_object(handle)!=obj || rd32(obj+0x38)!=body ||
        rd32(body+0x64) || fields[0]==fields[1] || part[0]==part[1]) return 0;
    for (unsigned i=0;i<2;++i) wrf32(fields[i]+4,100.f);
    PASS953_LOG("dukes_display ms=%u handle=%u right=%u left=%u old_gate=100 old_base=5250 "
                "gate=100 base_hp=100",ms,handle,part[0],part[1]);
    return 1;
}

static inline void fold_dukes_stand(float p[3], int east) {
    p[0]=fold_dukes_stop.x+(east ? 3.f : -3.f);
    p[1]=fold_dukes_stop.y;
    p[2]=fold_dukes_stop.z+1.06f;
}

/* A stationary observer at +/-3 m never crosses the 1.8 m walking gate.
 * If the street streamed a dummy, check the physical pool once, without
 * passing the dummy handle to a CObject operation. */
static void fold_dukes_recheck(uint32_t ms) {
    if (!fold_shelter_seen.object && !fold_shelter_seen.retried) {
        fold_shelter_seen.retried=1;
        fold_shelter_pool(ms,rd32(GVA(0x01FC2C60u)),0);
    }
}

/* Manual and recorded pickup. The caller owns the ordinary on-foot checks, game
 * input and fold_visual_sign_finish. No island visit or scripted walk.
 * 0 waiting, 1 active, 2 fresh contact after release, -1 stop. */
static inline int fold_dukes_step(struct fold_drive_call *d, uint32_t ms, uint32_t elapsed,
                                  int east, int offer) {
    const struct fold_shelter_site *site=&fold_dukes_stop;
    if (!d || d->failed || !fd_state.ped || (offer!=0 && offer!=1)) return -1;
    if (!elapsed) fold_shelter_observe_at(d,ms,site);
    if (fold_shelter_seen.site.model!=site->model) return -1;
    if (!fold_shelter_seen.object && !fold_shelter_seen.retried) {
        /* Allow the street to settle as for the walking scene. The
         * recorded approach starts at 3300 ms and needs a loose brick. */
        if (elapsed<1500) return 0;
        fold_dukes_recheck(ms);
    }
    fold_shelter_step(d,ms);
    if (!fold_shelter_seen.object) return fold_shelter_seen.retried ? -1 : 0;
    if (offer && !fold_dukes_display(d,ms)) return -1;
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

/* An isolated speed comparison for a take without manual input. One
 * private brick per fresh scene. No pickup, weapon or scripted damage.
 * The ordinary hands-on path above never calls this function. */
static inline int fold_dukes_test(struct fold_drive_call *d, uint32_t ms, uint32_t elapsed,
                                  int east, unsigned mode, int play) {
    struct fold_sign_state *s=&fold_sign;
    struct fold_sign_part *p=&s->brick;
    const struct fold_shelter_site *site=&fold_dukes_stop;
    if (!d || d->failed || play || (mode!=4 && mode!=8) || !fd_state.ped) return -1;
    if (!elapsed && !s->mode) {
        if (p->model || s->board.model) return -1;
        s->mode=mode;
        fold_shelter_observe_at(d,ms,site);
    }
    if (s->mode!=mode || fold_shelter_seen.site.model!=site->model) return -1;
    if (s->phase==3) return 1;
    if (elapsed<5000) return 0; /* Allow the stock street fade to finish. */
    fold_dukes_recheck(ms);
    uint32_t obj=fold_shelter_seen.object;
    if (!obj || fold_sign_object(fold_shelter_seen.handle)!=obj) {
        PASS953_LOG("dukes_test ms=%u event=no_object",ms);
        return -1;
    }
    if (!p->model) {
        static const uint32_t handlers[]={
            FD_SIGN_MODEL,FD_SIGN_CREATE,FD_SIGN_DELETE,FD_SIGN_BODY,FD_SIGN_FREEZE,
            FD_SIGN_INVINCIBLE,FD_SIGN_COLLISION,FD_SIGN_WAKE,FD_SIGN_DYNAMIC,
            FD_SIGN_VELOCITY,FD_SIGN_RECORD,FD_SIGN_HOLDER,FD_SIGN_RETURN
        };
        for (unsigned i=0;i<sizeof(handlers)/sizeof(handlers[0]);++i)
            if (!gta4_dispatch_lookup(handlers[i])) return -1;
        p->model=0xfe520830u;
        s->began=ms;
        FD(REQUEST_MODEL,p->model);
        return d->failed ? -1 : 0;
    }
    if (!s->phase) {
        int loaded=fold_shelter_loaded(d,ms);
        if (loaded!=1) return loaded;
        if (FD0(GET_MISSION_FLAG) || !FD(IS_CHAR_ON_FOOT,fd_state.ped) ||
            fold_drive_out(d,FD_GET_CURRENT_CHAR_WEAPON,fd_state.ped) || d->failed) return -1;
        if (!fold_dukes_display(d,ms)) return -1;
        fold_shelter_glass(d,ms);
        /* The back wall is .70 m east of the centre. The walking survey
         * deliberately stops halfway, so aim across the full width here.
         * Never substitute the central post or the other pane. */
        float side=east ? 1.f : -1.f, x=site->x, y=site->y-site->bay, z=site->probe_z;
        float from=x+side*1.5f, to=x-side*1.5f;
        int waiting=!!p->object;
        if (waiting) {
            int ready=fold_shelter_prepare(d,ms,s->x+side*.50f,y,z-.035f);
            if (ready!=1) return ready;
            if (!fold_sign_has_matrix(p->object)) return -1;
            uint32_t pos=rd32(p->object+0x20)+0x30;
            float bx=rdf32(pos), by=rdf32(pos+4), bz=rdf32(pos+8);
            if (!(fabsf(bx-(s->x+side*.50f))<.03f &&
                  fabsf(by-y)<.03f && fabsf(bz-(z-.035f))<.03f)) {
                PASS953_LOG("dukes_test ms=%u event=brick_moved",ms);
                return -1;
            }
            from=s->x+side*.23f; /* Recheck the panel beyond the brick. */
        }
        struct fold_shelter_hit hit;
        int group,bone;
        uint32_t type;
        if (fold_shelter_ray(d,from,y,z,to,y,z,&hit)!=1 || fabsf(hit.x-x)>.85f ||
            fold_shelter_tag(hit.body,hit.part,&group,&bone,&type)!=6512 || group<=0) {
            PASS953_LOG("dukes_test ms=%u event=no_target east=%d",ms,east);
            return -1;
        }
        for (int j=-1;j<=1;j+=2) {
            struct fold_shelter_hit edge;
            float v=y+j*.10f;
            if (fold_shelter_ray(d,from,v,z,to,v,z,&edge)!=1 ||
                edge.part!=hit.part || fabsf(edge.x-hit.x)>.03f) return -1;
        }
        if (!fold_drive_vacant(d,x,y,site->z,1.8f,.75f)) return -1;
        if (!waiting) {
            s->x=hit.x;
            fold_shelter_parts(ms,"test_before");
            int ready=fold_shelter_prepare(d,ms,s->x+side*.50f,y,z-.035f);
            if (ready!=1) return ready;
        } else if (!(fabsf(hit.x-s->x)<.03f)) {
            PASS953_LOG("dukes_test ms=%u event=panel_moved",ms);
            return -1;
        }
        fold_sign_unpin(d,p->handle);
        if (d->failed) {
            PASS953_LOG("dukes_test ms=%u event=unpin_failed handle=%u",ms,p->handle);
            return -1;
        }
        FD(SIGN_RECORD,p->handle,1);
        int valid=fold_sign_object(p->handle)==p->object && fold_trip_readable(p->object,0x16c);
        int recording=valid ? !!(rd8(p->object+0x118)&0x10) : -1;
        int count=valid ? rd8(p->object+0x150) : -1;
        if (d->failed || recording!=1 || count!=0) {
            PASS953_LOG("dukes_test ms=%u event=record_failed handle=%u bit10=%d n=%d "
                        "failed=%d",ms,p->handle,recording,count,d->failed);
            return -1;
        }
        /* IDE length .215 m, centre .035 above origin. Aim for the
         * same height over ~.39 m of free travel at either speed. */
        float speed=mode==4 ? 3.f : 6.f;
        FD(SIGN_VELOCITY,p->handle,FD_F(-side*speed),FD_F(0.f),FD_F(1.92f/speed));
        if (d->failed) {
            PASS953_LOG("dukes_test ms=%u event=velocity_failed handle=%u",ms,p->handle);
            return -1;
        }
        PASS953_LOG("dukes_test ms=%u event=launch speed=%.1f east=%d bay=-1 "
                    "part=%u tag=6512 x=%.4f",ms,speed,east,hit.part,hit.x);
        s->began=s->last=ms;
        s->phase=1;
        return 1;
    }
    if (!fold_sign_owned(d,p) || !fold_trip_readable(p->object,0x16c)) return -1;
    uint32_t age=ms-s->began;
    if (s->phase==1 && age<=500 && ms!=s->last) {
        int list=fold_shelter_contact(p->object,obj);
        if ((age<=250 || list==1) && fold_sign_has_matrix(p->object)) {
            uint32_t pos=rd32(p->object+0x20)+0x30;
            PASS953_LOG("dukes_test ms=%u event=flight age=%u dt=%u list=%d x=%.4f y=%.4f z=%.4f",
                        ms,age,ms-s->last,list,rdf32(pos),rdf32(pos+4),rdf32(pos+8));
        }
        if (ms-s->last>125 || list<0) s->clipped=1;
        s->last=ms;
        if (list==1 && !s->clipped) {
            fold_shelter_parts(ms,"test_contact");
            s->impact=ms;
            s->phase=2;
            return 2;
        }
    }
    if ((s->phase==2 && ms-s->impact>=250) || (s->phase==1 && age>=750)) {
        fold_shelter_parts(ms,s->phase==2 ? "test_after" : "test_unconfirmed");
        fold_shelter_seen.probed=0;
        fold_shelter_glass(d,ms);
        s->phase=3;
    }
    return d->failed ? -1 : 1;
}
#endif
