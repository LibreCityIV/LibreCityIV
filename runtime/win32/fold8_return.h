#pragma once
enum { FOLD_DASH_CRUISE=24 };

/* back2 starts with the entire warn2 sequence. The old shop blip is
 * retired and Roman has boarded the same taxi again. Use only a fresh
 * visible coordinate from that same script. A pursuer blip can coexist
 * with the destination. Its disappearance does not establish a win. */
static void fold_cab_return(struct fold_drive_call *d, uint64_t now) {
    struct fold_drive_state *s=&fd_state;
    float p[3];
    uint32_t goal=fold_cab_blip(d,4,p);
    if (!goal && !s->stable) return;
    if (!s->stable) {
        /* The observed entrance is only a sanity check, never a waypoint. */
        if (goal==s->goal || !(fold_drive_distance(p,story.depot)<50.f) ||
            !(fold_drive_distance(s->pos,p)>200.f)) {
            fold_drive_fail("back-destination");return;
        }
        s->goal=goal;
        memcpy(story.target,p,12);
        s->stable=1;
        return;
    }
    if (goal!=s->goal || !(fold_drive_distance(p,story.target)<1.f)) {
        fold_drive_fail("back-changed");return;
    }
    if (s->speed>=.5f || !FD(IS_VEHICLE_ON_ALL_WHEELS,s->car) ||
        FD(IS_CAR_WAITING_FOR_WORLD_COLLISION,s->car) || FD0(STORY_PHONE) ||
        fold_cab_active(d,0xf) || s->error) {fold_drive_fail("back-busy");return;}
    /* dash2 changes only argument six of the one return task. CE 0154CB60
     * truncates it before 01509990. Keep the type, traffic mode, destination
     * and stopping behaviour of back2, including the handoff within 8 m. */
    float cruise=s->story==STORY_DASH ? FOLD_DASH_CRUISE : 18.f;
    FD(TASK_CAR_DRIVE_TO_COORD_NOT_AGAINST_TRAFFIC,s->ped,s->car,
       FD_F(p[0]),FD_F(p[1]),FD_F(p[2]),FD_F(cruise),0,0x8cd0264cu,2,FD_F(3.f),0);
    memcpy(story.anchor,s->pos,12);
    memcpy(story.target,p,12);
    story.drive_task=0; /* The first trip's task must not be reused as evidence. */
    s->tasked=0xf;
    s->stable=0;
    s->stopped=0;
    s->deadline=now+45000;
    story.phase=BACK_DRIVE;
#if defined(__ANDROID__)
    __android_log_print(ANDROID_LOG_INFO,"FoldDrive",
        "back2 target %.2f,%.2f,%.2f 253=1 254=%u",p[0],p[1],p[2],story.failed);
#endif
}

/* The mission can take control, remove its entities and update the
 * counters in different ticks. After observing the pair at the depot,
 * sample only the player and outcome. stat2 uses the same witness on
 * a separate launch. Slot provenance belongs to the host. */
static int fold_story_outcome(struct fold_drive_call *d, uint64_t now, uint32_t mission,
                              uint32_t count, int playing) {
    struct fold_drive_state *s=&fd_state;
    int cold=story.phase==STATS;
    uint32_t passed=FD(STORY_STAT,253), failed=FD(STORY_STAT,254);
    if (failed>INT32_MAX || (passed!=2 && (cold || passed!=1)) ||
        ((!cold || s->start) && failed!=story.failed)) {
        fold_drive_fail("stats-changed");return -1;
    }
    if (cold && !s->start) {
        s->start=now;
        story.failed=failed;
    }
    if (mission || count || playing || !FD0(IS_SCREEN_FADED_IN) || passed!=2 ||
        (!cold && !fold_cab_retired(s->goal))) {
        if (cold || s->stable) fold_drive_fail("stats-world");
        return -1;
    }
    uint32_t id=rd32(GVA(0x019C6F14u)), ped;
    if (!fold_trip_ped(id,&ped) || (s->ped && (id!=s->id || ped!=s->ped)) ||
        FD0(GET_PLAYER_ID)!=id || fold_drive_out(d,FD_GET_PLAYER_CHAR,id)!=ped ||
        !FD(DOES_CHAR_EXIST,ped) || FD(IS_CHAR_DEAD,ped) || FD(IS_CHAR_IN_WATER,ped)) {
        fold_drive_fail("stats-player");return -1;
    }
    s->id=id;
    s->ped=ped;
    if (!FD(IS_PLAYER_PLAYING,id) || !FD(IS_PLAYER_CONTROL_ON,id) ||
        FD(IS_CHAR_WAITING_FOR_WORLD_COLLISION,ped)) {
        if (cold || s->stable) fold_drive_fail("stats-control");
        return -1;
    }
    if (!cold) {
        fold_drive_position(d,0);
        if (fold_drive_distance(s->pos,story.target)>40.f) {
            fold_drive_fail("back-distant");return -1;
        }
    }
    if (!s->stable++) story.since=now;
    if (now-story.since>=1000 && s->stable>=6 && !s->error) {
        snprintf(story.outcome,sizeof(story.outcome),"%s 253=%u 254=%u",
                 cold ? "stats" : "passed",passed,failed);
        s->story_result=story.outcome;
    }
    return 1;
}
