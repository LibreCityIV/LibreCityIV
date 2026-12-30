#pragma once
/* Two empty Sultans observed from the original parked car. No traffic
 * clearing, AI driver, continuous steering, forced damage or slow motion. */
enum fold_impact_native {
    FD_IMPACT_MODEL = 0x01555BA0, /* 5FF84497 */
    FD_IMPACT_PASSENGERS = 0x01556000, /* 5BE30681 */
    FD_IMPACT_HEALTH = 0x01555B40, /* 4D417CD3 */
    FD_IMPACT_SPEED = 0x01557580, /* 65BB0060 */
    FD_IMPACT_TOUCH = 0x01556B10, /* 7B014306 */
    FD_IMPACT_SOURCE = 0x01556540, /* 119A668D */
    FD_IMPACT_VISIBLE = 0x01556980, /* 59E3553F */
    FD_IMPACT_DELETE = 0x015555A0, /* 7F71342D */
};

enum { IMPACT_STILL=1, IMPACT_CRASH };

static int fold_lab_files(void) {
    /* Same internal files directory check as the IV Lab shader probe.
     * The launcher supplies it only for the base campaign. */
    const char *path=getenv("GTA4_FOLD_FILES");
    static const char suffix[]="/com.gta4recomp.fold8.lab/files";
    size_t n=path ? strlen(path) : 0;
    return n>=sizeof(suffix)-1 && !strcmp(path+n-(sizeof(suffix)-1),suffix);
}

static int fold_impact_marker(const char *bytes) {
    if (!fold_lab_files()) return 0;
    if (!memcmp(bytes,"still",5)) return IMPACT_STILL;
    if (!memcmp(bytes,"crash",5)) return IMPACT_CRASH;
    return 0;
}

static struct fold_impact {
    uint64_t progress;
    uint32_t root, first, last;
    uint32_t car[2], stable, launched, closing, contact, hit, rest;
    uint32_t last_touch;
    float previous_y[2];
    int approach, previous_gap, hp[2], separated;
} impact;

static int fold_impact_handlers(void) {
    impact=(struct fold_impact){0};
    const uint32_t handlers[]={FD_IMPACT_MODEL,FD_IMPACT_PASSENGERS,FD_IMPACT_HEALTH,
        FD_IMPACT_SPEED,FD_IMPACT_TOUCH,FD_IMPACT_SOURCE,FD_IMPACT_VISIBLE,FD_IMPACT_DELETE,
        FD_GET_DRIVER_OF_CAR,FD_GET_CAR_SPEED,FD_GET_CAR_COORDINATES,FD_DOES_VEHICLE_EXIST,
        FD_CREATE_CAR,FD_SET_CAR_HEADING,FD_SET_CAR_ON_GROUND_PROPERLY,
        FD_MARK_CAR_AS_NO_LONGER_NEEDED,FD_IS_AREA_OCCUPIED};
    for (unsigned i=0;i<sizeof(handlers)/sizeof(*handlers);i++)
        if (!gta4_dispatch_lookup(handlers[i])) return 0;
    return 1;
}

static uint32_t impact_out(struct fold_drive_call *d, uint32_t va, uint32_t car) {
    uint32_t out=d->ctx+96;
    wr32(out,UINT32_MAX);
    fold_drive_native(d,va,(const uint32_t[]){car,out},2);
    return rd32(out);
}

/* Never delete the observer, a reused slot, or a now occupied vehicle.
 * DELETE_CAR takes a pointer. Verify absence with the saved handle. */
static int impact_own(struct fold_drive_call *d, uint32_t car) {
    /* CE L_00E29D20 uses a signed slot index without a bounds check. */
    uint32_t pool=rd32(GVA(0x01C722A4u)), slot=car>>8;
    if (!car || (car&0x80) || slot==(fd_state.car>>8) || slot>=16384 ||
        !fold_trip_readable(pool,16) || slot>=rd32(pool+8)) return 0;
    uint32_t tags=rd32(pool+4);
    return fold_trip_readable(tags,slot+1) && rd8(tags+slot)==(uint8_t)car &&
           FD(DOES_VEHICLE_EXIST,car) &&
           impact_out(d,FD_IMPACT_MODEL,car)==fd_state.model;
}

static int impact_empty(struct fold_drive_call *d, uint32_t car) {
    return !impact_out(d,FD_GET_DRIVER_OF_CAR,car) && !impact_out(d,FD_IMPACT_PASSENGERS,car);
}

static void fold_impact_release(struct fold_drive_call *d) {
    for (unsigned i=0;i<2;++i) {
        uint32_t car=impact.car[i], out=d->ctx+96;
        if (!car) continue;
        if (!impact_own(d,car)) {fold_drive_fail("impact-lost");continue;}
        if (impact_empty(d,car)) {
            wr32(out,car);
            FD(IMPACT_DELETE,out);
            if (!FD(DOES_VEHICLE_EXIST,car)) continue;
        }
        fold_drive_fail("impact-release");
        if (impact_own(d,car)) {
            wr32(out,car);
            FD(MARK_CAR_AS_NO_LONGER_NEEDED,out);
        }
    }
    impact=(struct fold_impact){0};
}

/* Leave the observed short shot endpoint (965.82, -626.91) outside the lane. */
static const float impact_x=962.f, impact_y=-627.5f;
static float impact_start(unsigned i) {return impact_y+(i ? 4.8f : -4.8f);}

static void impact_spawn(struct fold_drive_call *d) {
    uint32_t out=d->ctx+96, model=fd_state.model;
    if (!FD(HAS_MODEL_LOADED,model) || !fold_drive_vacant(d,impact_x,impact_y,14.f,1.6f,7.6f)) {
        fold_drive_fail("impact-occupied");return;
    }
    for (unsigned i=0;i<2;++i) {
        wr32(out,0);
        FD(CREATE_CAR,model,FD_F(impact_x),FD_F(impact_start(i)),FD_F(13.83125f),out,1);
        uint32_t car=rd32(out);
        if (!impact_own(d,car) || (i && (car>>8)==(impact.car[0]>>8))) {
            fold_drive_fail("impact-spawn");return;
        }
        impact.car[i]=car;
        FD(SET_CAR_HEADING,car,FD_F(i ? 180.f : 0.f));
        FD(SET_CAR_ON_GROUND_PROPERLY,car);
    }
}

struct impact_sample {
    int gap, speed[2], hp[2], touch, source, issued;
};

static void impact_step(struct fold_drive_call *d, uint32_t t, struct impact_sample *r) {
    struct fold_impact *p=&impact;
    int still=fd_state.impact==IMPACT_STILL;
    /* CE's 16 explosion slots must remain empty throughout the run. */
    for (unsigned i=0;i<16;++i) {
        if (rd32(GVA(0x01C88380u)+4*i)) {fold_drive_fail("impact-background");return;}
    }
    if (!fd_state.observations) {impact_spawn(d);return;}

    float pos[2][3];
    int ready=1, grounded=1;
    for (unsigned i=0;i<2;++i) {
        uint32_t car=p->car[i], out=d->ctx+96;
        if (!impact_own(d,car) || !impact_empty(d,car) || FD(IS_CAR_DEAD,car) ||
            FD(IS_CAR_ON_FIRE,car) || FD(IS_CAR_IN_WATER,car)) {
            fold_drive_fail("impact-lost");return;
        }
        for (unsigned j=0;j<3;j++) wr32(out+4*j,0x7fc00000u);
        FD(GET_CAR_COORDINATES,car,out,out+4,out+8);
        memcpy(pos[i],GTA4_PTR(out),12);
        uint32_t bits=impact_out(d,FD_GET_CAR_SPEED,car);
        float speed;
        memcpy(&speed,&bits,4);
        uint32_t hp=impact_out(d,FD_IMPACT_HEALTH,car);
        const float origin[]={impact_x,impact_start(i),13.63f};
        float dist=fold_drive_distance(pos[i],origin);
        if (!(speed>=0 && speed<50 && dist<15.f) || hp>9999) {
            fold_drive_fail("impact-sample");return;
        }
        r->speed[i]=(int)(speed*100.f+.5f);
        r->hp[i]=(int)hp;
        if (speed>.2f || dist>.65f) ready=0;
        if (!p->launched && (!FD(IS_VEHICLE_ON_ALL_WHEELS,car) ||
                             FD(IS_CAR_WAITING_FOR_WORLD_COLLISION,car))) grounded=0;
    }
    uint32_t a=p->car[0], b=p->car[1];
    r->gap=(int)(fold_drive_distance(pos[0],pos[1])*100.f+.5f);
    /* Both handles were just checked. A missing second handle can make
     * HAS_CAR_BEEN_DAMAGED_BY_CAR match an unrelated last damage source. */
    r->touch=!!FD(IMPACT_TOUCH,a,b) || !!FD(IMPACT_TOUCH,b,a);
    r->source=!!FD(IMPACT_SOURCE,a,b);
    if (FD(IMPACT_SOURCE,b,a)) r->source|=2;
    if (fd_state.error) return;
    if (!p->launched) {
        if (r->touch || r->source) {fold_drive_fail("impact-early");return;}
        if (!grounded || !ready || r->gap<925 || r->gap>995) p->stable=0;
        else if (!p->stable) p->stable=t;
        if (t<5000) return;
        if (!p->stable || t-p->stable<750) {
            static char why[120];
            snprintf(why,sizeof(why),"impact-unready grounded=%d A=%.2f,%.2f,%.2f B=%.2f,%.2f,%.2f",
                     grounded,pos[0][0],pos[0][1],pos[0][2],pos[1][0],pos[1][1],pos[1][2]);
            fold_drive_fail(why);return;
        }
        if (!FD(IMPACT_VISIBLE,a) || !FD(IMPACT_VISIBLE,b)) {
            fold_drive_fail("impact-view");return;
        }
        /* Recheck the space between the cars for passing traffic or pedestrians. */
        if (!fold_drive_vacant(d,impact_x,impact_y,14.f,1.6f,1.f)) {
            fold_drive_fail("impact-occupied");return;
        }
        p->launched=t;
        p->previous_gap=r->gap;
        p->previous_y[0]=pos[0][1]; p->previous_y[1]=pos[1][1];
        memcpy(p->hp,r->hp,sizeof(p->hp));
        if (still) return;
        FD(IMPACT_SPEED,a,FD_F(11.f));
        FD(IMPACT_SPEED,b,FD_F(11.f));
        r->issued=2;
        return;
    }
    if (!p->contact && !r->touch && (r->source || memcmp(p->hp,r->hp,sizeof(p->hp)))) {
        fold_drive_fail("impact-early");return;
    }
    if (still) {
        if (!ready || r->gap<925 || r->gap>995 || r->touch || r->source)
            fold_drive_fail("impact-moved");
        return;
    }
    int sum=r->speed[0]+r->speed[1];
    if (r->touch) {
        if (p->separated || (p->last_touch && t-p->last_touch>150)) {
            fold_drive_fail("impact-repeat");return;
        }
        p->last_touch=t;
    } else if (p->contact && r->gap>=550) p->separated=1;
    if (!p->hit) {
        if (t-p->launched>1000) {fold_drive_fail("impact-missing");return;}
        if (!p->contact && r->touch) {
            /* Bound any jump into contact using the last measured closing
             * speed, 50 cm of slack and the drive continuity factor. */
            uint32_t dt=t-p->closing;
            if (!p->closing || !dt || dt>200 || r->gap<300 || r->gap>560 ||
                (p->previous_gap-r->gap-50)*2000>3*p->approach*(int)dt ||
                !FD(IMPACT_VISIBLE,a) || !FD(IMPACT_VISIBLE,b)) {
                fold_drive_fail("impact-unmatched");return;
            }
            p->contact=t;
        }
        if (!p->contact) {
            /* A slow touch after braking is not a crash. Only compare
             * with the sample immediately before first contact. */
            p->closing=0;
            if (r->gap<p->previous_gap && r->gap<880 && r->speed[0]>=700 && r->speed[1]>=700 &&
                pos[0][1]>p->previous_y[0] && pos[1][1]<p->previous_y[1] &&
                pos[0][1]>impact_start(0)+.25f && pos[1][1]<impact_start(1)-.25f &&
                fabsf(pos[0][0]-impact_x)<.75f && fabsf(pos[1][0]-impact_x)<.75f) {
                p->closing=t;
                p->approach=sum;
            }
            p->previous_gap=r->gap;
            p->previous_y[0]=pos[0][1]; p->previous_y[1]=pos[1][1];
            return;
        }
        if (t-p->contact>200) {fold_drive_fail("impact-no-response");return;}
        if (p->approach-sum<600) return;
        p->hit=t;
    }
    if (r->speed[0]>50 || r->speed[1]>50) p->rest=0;
    else if (!p->rest) p->rest=t;
}

static void fold_impact_sample(struct fold_drive_call *d, uint32_t root, const float *v,
                               uint32_t weather, uint32_t minute, char suffix[64]) {
    struct fold_drive_state *s=&fd_state;
    struct fold_impact *p=&impact;
    /* GET_GAME_TIMER reads the millisecond counter at this address. */
    uint32_t ms=rd32(GVA(0x01B035B4u));
    if (!s->observations) {
        p->first=p->last=ms; p->root=root; p->progress=s->sample;
    }
    uint32_t t=ms-p->first;
    if (ms-p->last>=500 || s->park_gap) fold_drive_fail("impact-gap");
    if (ms!=p->last) p->progress=s->sample;
    if (s->sample-p->progress>=500) fold_drive_fail("impact-stalled");
    p->last=ms;

    const float stand[]={957.04f,-634.25f,13.63f}, eye[]={952.60f,-637.16f,14.94f};
    if (weather || minute!=889 || root!=p->root || fold_drive_distance(v,eye)>.15f ||
        fabsf(v[3]+4.13f)>.25f || fabsf(v[4])>.25f || fabsf(v[5]+51.5f)>.8f ||
        fabsf(v[6]-45.f)>.1f || fold_drive_distance(s->pos,stand)>.1f ||
        s->speed<0 || s->speed>.1f || !FD0(IS_SCREEN_FADED_IN) ||
        !FD(IS_PLAYER_CONTROL_ON,s->id)) fold_drive_fail("impact-view");
    struct impact_sample r={0};
    if (!s->error) impact_step(d,t,&r);
    int still=s->impact==IMPACT_STILL;
    if (s->sample-s->start>=s->duration_ms &&
        (t<8000 || (!still && (!p->hit || !p->rest || t-p->rest<3000))))
        fold_drive_fail("impact-incomplete");
    int n=snprintf(suffix,64,",%s,%u,%d,%d,%d,%d,%d,%d,%d,%d",still?"still":"crash",
                   ms,r.issued,r.touch,r.gap,r.speed[0],r.speed[1],r.hp[0],r.hp[1],r.source);
    if (n<0 || n>=64) fold_drive_fail("impact-csv");
}
