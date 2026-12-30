#pragma once
/* back2 evidence only. self2, stop2 and west2 also check the existing rear probe.
 * The observers make no script calls, guest writes, result or CSV changes.
 * Bits 1/2 = taxi/Willard, 4/8 = player/Roman, 16/32 = the two people
 * observed at LOOKOUT. valid checks pool identity independently of survival.
 * Seat masks are positive evidence only. -1 denotes an unknown scalar.
 * dead mirrors the CE predicate, including a missing brain during removal.
 * An intact pair in the same car does not establish an active chase task. */

/* CE 0155C290 and 01538320 -> 012DCD20, after validating pool entries. */
static int fold_chase_car_dead(uint32_t v) {
    return (rd32(v+0x28)&0x7c00)==0xc00 || (rd8(v+0xf17)&8);
}

static int fold_chase_ped_dead(uint32_t p) {
    uint32_t state=rd32(p+0xa74);
    return !rd32(p+0x224) || (rd8(p+0x210) && (state==1 || state==2));
}

static void fold_chase_crew(struct fold_chase_sample *q) {
    const uint32_t h[]={fd_state.car,story.warn.car,fd_state.ped,story.roman,
                        story.warn.handle[0],story.warn.handle[1]};
    uint32_t info=fold_trip_player(fd_state.id);
    uint32_t p[]={0,0,info ? rd32(info+0x598) : 0,story.rider,story.warn.ped[0],story.warn.ped[1]};
    const uint32_t model[]={0x8cd0264cu,0x737daec2u,0,0x89395fc9u,0,0};
    for (unsigned i=0;i<6;i++) {
        if (!h[i]) continue;
        if (i<2) p[i]=fold_cab_entity(h[i],0);
        if (!p[i] || (i>=2 && fold_cab_entity(0,p[i])!=h[i])) continue;
        if (model[i]) {
            unsigned index=rd16(p[i]+0x2e);
            if (index>=32768) continue;
            uint32_t m=rd32(GVA(0x01C25CD8u)+4*index);
            if (!fold_trip_readable(m,64) || rd32(m+0x3c)!=model[i]) continue;
        }
        q->valid|=1u<<i;
        if (i>=2 && !rd32(p[i]+0x224)) q->no_brain|=1u<<i;
        if (i<2 ? fold_chase_car_dead(p[i]) : fold_chase_ped_dead(p[i])) q->dead|=1u<<i;
    }

    /* Compare the first primary task with the drive observed by fold_cab_active.
     * The first trip's task is discarded on departure. Never emit its address. */
    if ((q->valid&4) && q->phase>=BACK_DRIVE && story.drive_task) {
        uint32_t brain=rd32(p[2]+0x224), task=0;
        if (fold_trip_readable(brain,0x58)) {
            for (unsigned i=0;i<5 && !task;i++) task=rd32(brain+0x44+4*i);
            q->task=task==story.drive_task;
        }
    }
    uint32_t list=rd32(GVA(0x01C4D0C4u));
    if (q->instances!=1 || q->state<0 || q->state==2 || !fold_trip_readable(list,4+256*44)) return;
    unsigned seen=0, ambiguous=0;
    for (unsigned j=0;j<256;j++) {
        uint32_t e=list+4+j*44;
        if (rd8(e)!=1 && rd8(e)!=2) continue;
        for (unsigned i=0;i<6;i++) {
            unsigned bit=1u<<i;
            if (!(q->valid&bit) || rd8(e)!=(i<2 ? 1 : 2) || rd32(e+4)!=h[i]) continue;
            if ((seen&bit) || rd32(e+8)!=story.owner) ambiguous|=bit;
            seen|=bit;
        }
    }
    q->owned=seen&~ambiguous;
    for (unsigned i=2;i<6;i++) {
        unsigned bit=1u<<i, car=i<4 ? 0 : 1;
        if (!(q->owned&(1u<<car)) || !((q->owned|(q->valid&4))&bit)) continue;
        uint32_t v=p[car], seats=rd8(v+0x1070);
        if (!seats || seats>3 || !(rd8(p[i]+0x26c)&4) || rd32(p[i]+0xb30)!=v) continue;
        int driver=rd32(v+0xf50)==p[i], passenger=0;
        for (unsigned j=0;j<seats;j++) passenger+=rd32(v+0xf54+4*j)==p[i];
        if (driver+passenger!=1) continue;
        if (driver) q->drivers|=bit;
        else q->passengers|=bit;
    }
    /* CE 014BB0C0 can select task+14h. 01487560 copies fields 26..28h
     * into the vehicle record at +E48h. Only sample a live, tagged taxi
     * with the player driving. Cruise and road speed can diverge. */
    if (fold_story_dash() && q->task==1 && (q->drivers&4) && !(q->dead&(1|4))) {
        q->kind=rd8(p[0]+0xe6e);
        q->cruise=rd8(p[0]+0xe6f);
        q->mode=rd8(p[0]+0xe70);
    }
    if ((q->owned&3)!=3) return;
    float pos[2][3];
    for (int i=0;i<2;i++) {
        uint32_t matrix=rd32(p[i]+0x20);
        if (!fold_trip_readable(matrix,0x3c)) return;
        memcpy(pos[i],GTA4_PTR(matrix+0x30),12);
        for (int j=0;j<3;j++)
            if (!isfinite(pos[i][j]) || fabsf(pos[i][j])>10000.f) return;
    }
    q->gap_dm=(int)(10.f*fold_drive_distance(pos[0],pos[1])+.5f);
}

static void fold_chase_emit(const char *line) {
#if defined(__ANDROID__)
    __android_log_print(ANDROID_LOG_INFO,"FoldDrive","%s",line);
#elif defined(FOLD_CHASE_TEST)
    FOLD_CHASE_TEST(line);
#endif
}

/* CE 015247E0 -> 01523BB0 -> 01526810 uses 012CBCC0 with mask 12.
 * The existing visitor receives each accepted entity even though the
 * native only reports a boolean. Observe the same traversal, so a moving
 * obstruction cannot disappear between a hit and a second enumeration.
 * Never change the visitor, list, scan stamps or native result. */
static gta4_lifted_fn fold_area_original;
static _Thread_local struct fold_area_sample {
    CPU *cpu;
    uint32_t top, list, first;
    unsigned seen;
} fold_area;

static void fold_area_visit(CPU *c) {
    struct fold_area_sample *q=&fold_area;
    if (q->cpu==c) {
        int saved=errno;
        if (q->seen<2) ++q->seen;
        if (q->seen==1 && q->top>=1024 && c->esp>=q->top-1024 && c->esp<=q->top-12 &&
            fold_trip_readable(c->esp,12) && rd32(c->esp)==GVA(0x012CF931u)) {
            uint32_t list=GTA4_ARG(c,1);
            if (list>=c->esp+12 && list<=q->top-12 && fold_trip_readable(list,12) &&
                !rd32(list) && rd32(list+4)==2 && !rd32(list+8)) {
                q->list=list;
                q->first=GTA4_ARG(c,0);
            }
        }
        errno=saved;
    }
    fold_area_original(c);
}

/* A retired thread can remain readable after its slot was replaced. */
static int fold_chase_instances(uint32_t t) {
    uint32_t table=rd32(GVA(0x024DAF04u)), n=rd16(GVA(0x024DAF08u));
    if (!n || n>2048 || !fold_trip_readable(table,4*n)) return -1;
    int count=0, matches=0;
    for (unsigned j=0;j<n;j++) {
        uint32_t entry=rd32(table+4*j);
        if (!fold_trip_readable(entry,16)) return -1;
        if (entry==t) ++matches;
        if (rd32(entry+4) && rd32(entry+12)!=2 && rd32(entry+8)==story.chase.program) ++count;
    }
    return matches==1 ? count : -1;
}

static int fold_area_owner(uint32_t v, uint32_t matrix, uint32_t driver) {
    uint32_t t=story.chase.thread;
    if (!story.owner || !fold_trip_readable(t,0x95) || rd32(t+4)!=story.owner ||
        rd32(t+8)!=story.chase.program || rd32(t+12)>1 || !rd8(t+0x94) ||
        !rd8(GVA(0x01B6923Cu)) || story.chase.owner_changed || fold_chase_instances(t)!=1 ||
        fold_cab_entity(fd_state.car,0)!=v || rd32(v+0x20)!=matrix ||
        rd32(v+0xf50)!=driver || !driver) return 0;
    struct fold_chase_sample q={.instances=1,.state=rd32(t+12),.phase=RETURNED};
    fold_chase_crew(&q);
    return (q.valid&13)==13 && !(q.dead&13) && (q.owned&9)==9 &&
           (q.drivers&4) && (q.passengers&8);
}

static int fold_cab_space(struct fold_drive_call *d, uint64_t now, uint32_t v,
                          uint32_t matrix, float x, float y) {
    struct fold_drive_state *s=&fd_state;
    if (!fold_story_self()) return fold_drive_vacant(d,x,y,s->pos[2],1.f,1.f);
    uint32_t driver=rd32(v+0xf50);
    if (fold_area.cpu || !fold_trip.busy || d->failed || !fold_area_owner(v,matrix,driver) ||
        gta4_dispatch_lookup(GVA(0x015276E0u))!=fold_area_visit) return 0;
    fold_area=(struct fold_area_sample){.cpu=d->cpu,.top=d->ctx};
    int empty=fold_drive_vacant(d,x,y,s->pos[2],1.f,1.f);
    struct fold_area_sample q=fold_area;
    fold_area=(struct fold_area_sample){0};
    /* Check CE's own saturated count before reusing the diagnostic
     * guest stack. A missed callback, even a second one, must block. */
    int count=q.list && fold_trip_readable(q.list,12) && rd32(q.list+4)==2 &&
              !rd32(q.list+8) && rd32(q.list)<=2 ? (int)rd32(q.list) : -1;
    int same=q.first && q.first==v;
    int valid=!d->failed && !s->error && !gta4_win32_is_shutting_down() &&
              rd32(d->ctx+16)==(uint32_t)!empty && fold_area_owner(v,matrix,driver);
    int allow=valid && (empty ? !q.seen : q.seen==1 && count==1 && same);
    char line[180];
    int n=snprintf(line,sizeof(line),
        "self2 ms=%llu frame=%u occupied=%d seen=%u count=%d first_self=%d valid=%d allow=%d",
        (unsigned long long)(now-s->start),s->frame,!empty,q.seen,count,same,valid,allow);
    if (n>0 && n<(int)sizeof(line)) fold_chase_emit(line);
    return allow;
}

/* A delta describes the counters only. A shutdown can precede their update
 * even on a normal win. Only fold_story_outcome can accept progress. */
static void fold_chase_cleanup(CPU *c);
static void fold_chase_log(const struct fold_chase_sample *q, int cleanup) {
    const char *edge=cleanup ? "cleanup" : q->owner_changed ? "owner" :
        q->phase==DEPOT ? "depot" : q->instances>1 ? "multiple" :
        !q->flag ? (q->instances ? "flag" : "both") : !q->instances ? "count" : "none";
    const char *delta=q->passed==1 && q->failed>=0 && (uint32_t)q->failed==story.failed+1 ? "failed" :
        q->passed==2 && q->failed==(int)story.failed ? "passed" : "unknown";
    int pair=(q->drivers&48) && (q->passengers&48) && !(q->dead&(2|16|32));
    const char *phase=q->phase==DEPOT ? "depot" : q->phase==BACK_MOVED ? "driving-back" :
                      q->phase==BACK_DRIVE ? "back" : "return";
    char line[384];
    int n=snprintf(line,sizeof(line),
        "back2 observe ms=%llu frame=%u phase=%s edge=%s flag=%u count=%u cut=%d state=%d marked=%d"
        " 253=%d 254=%d base254=%u delta=%s task=%d valid=%u owned=%u dead=%u drivers=%u"
        " passengers=%u crew=%s gap_dm=%d no_brain=%u hook=%d",
        (unsigned long long)q->ms,q->frame,phase,edge,q->flag,q->instances,q->playing,q->state,
        q->marked,q->passed,q->failed,story.failed,delta,q->task,q->valid,q->owned,q->dead,
        q->drivers,q->passengers,pair ? "both" : "unknown",q->gap_dm,q->no_brain,
        gta4_dispatch_lookup(GVA(0x01511B90u))==fold_chase_cleanup);
    if (n<=0 || n>=(int)sizeof(line)) return;
    fold_chase_emit(line);
    /* Keep the established back2 observation schema for the same reader. */
    if (fold_story_dash()) {
        n=snprintf(line,sizeof(line),
            "dash2 ms=%llu frame=%u edge=%s requested=%d kind=%d cruise=%d mode=%d",
            (unsigned long long)q->ms,q->frame,edge,q->phase>=BACK_DRIVE ? FOLD_DASH_CRUISE : -1,
            q->kind,q->cruise,q->mode);
        if (n>0 && n<(int)sizeof(line)) fold_chase_emit(line);
    }
    if (!cleanup) story.chase.logged=q->ms;
}

static void fold_chase_sample(struct fold_chase_sample *q) {
    q->passed=q->failed=q->task=q->gap_dm=-1;
    q->kind=q->cruise=q->mode=-1;
    /* CE 01546380 -> 01546920 -> 01386460 for integer stats 253 and 254. */
    uint32_t stats=GVA(0x01C479C8u);
    if (fold_trip_readable(stats,8)) {
        uint32_t passed=rd32(stats), failed=rd32(stats+4);
        if (passed<=INT32_MAX) q->passed=passed;
        if (failed<=INT32_MAX) q->failed=failed;
    }
    if (q->phase<DEPOT && !q->owner_changed) fold_chase_crew(q);
}

static void fold_chase_observe(uint64_t now, uint32_t flag, uint32_t instances, int playing) {
    int saved=errno;
    struct fold_chase_sample q={
        .ms=now-fd_state.start,.frame=fd_state.frame,.phase=story.phase,
        .flag=flag,.instances=instances,.playing=playing,
        .state=story.chase.state,.marked=story.chase.marked,.owner_changed=story.chase.owner_changed
    };
    fold_chase_sample(&q);
    struct fold_chase_sample *p=&story.chase.last;
    int changed=q.phase!=p->phase || q.flag!=p->flag || q.instances!=p->instances ||
        q.playing!=p->playing || q.state!=p->state || q.marked!=p->marked ||
        q.passed!=p->passed || q.failed!=p->failed || q.task!=p->task ||
        q.valid!=p->valid || q.owned!=p->owned || q.dead!=p->dead ||
        q.drivers!=p->drivers || q.passengers!=p->passengers || q.no_brain!=p->no_brain ||
        q.owner_changed!=p->owner_changed || q.kind!=p->kind || q.cruise!=p->cruise || q.mode!=p->mode;
    /* Preserve the immediately preceding sample if cleanup removed the crew. */
    if (changed && p->ms>story.chase.logged) fold_chase_log(p,0);
    if (changed || q.ms-story.chase.logged>=1000) fold_chase_log(&q,0);
    *p=q;
    errno=saved;
}

/* GtaThread slot 4, before 00F65800 -> 0139A480 can remove the actors
 * and reset the flag. Count the live program entries as in 015119F0.
 * Missing this indirect call is inconclusive. Keep the independent polls. */
static void fold_chase_before(uint32_t t) {
    if (!t || t!=story.chase.thread || !fold_trip_readable(t,0x95) ||
        rd32(t+4)!=story.owner || rd32(t+8)!=story.chase.program || rd32(t+12)>1) return;
    int count=fold_chase_instances(t);
    if (count<0) return;
    struct fold_chase_sample q={
        .ms=gta4_monotonic_ms()-fd_state.start,.frame=gta4_d3d9_get_frame_count(),
        .phase=story.phase,.flag=rd8(GVA(0x01B6923Cu)),.instances=count,.playing=-1,
        .state=rd32(t+12),.marked=rd8(t+0x94)
    };
    fold_chase_sample(&q);
    if (story.chase.last.ms>story.chase.logged) fold_chase_log(&story.chase.last,0);
    fold_chase_log(&q,1);
}

static gta4_lifted_fn fold_chase_original;
static void fold_chase_cleanup(CPU *c) {
    int saved=errno;
    if (!gta4_win32_is_shutting_down() && c==gta4_tls_get_current_cpu() &&
        c->fs_base>=GTA4_TIB_BASE && c->fs_base<GTA4_TIB_END &&
        FS_RD32(c,GTA4_TIB_OFF_TID)==1 && fold_story_returning() &&
        story.phase>=RETURNED && story.phase<=DEPOT && !fold_trip.busy)
        fold_chase_before(c->ecx);
    errno=saved;
    fold_chase_original(c);
}

/* Only at startup, before any guest IC can retain an earlier binding. */
static void fold_chase_install(void) {
    if (!fold_story_lab()) return;
    uint32_t area=GVA(0x015276E0u);
    gta4_lifted_fn visitor=gta4_dispatch_lookup(area);
    if (visitor && visitor!=fold_area_visit) {
        fold_area_original=visitor;
        gta4_dispatch_register_override(area,fold_area_visit);
    }
    uint32_t va=GVA(0x01511B90u);
    gta4_lifted_fn fn=gta4_dispatch_lookup(va);
    if (!fn || fn==fold_chase_cleanup) return;
    fold_chase_original=fn;
    gta4_dispatch_register_override(va,fold_chase_cleanup);
}
