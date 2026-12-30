#pragma once
enum { FOLD_DASH_CRUISE=24 };

static int fold_cab_space(struct fold_drive_call *d, uint64_t now, uint32_t v,
                          uint32_t matrix, float x, float y);

/* The first street runs back to the west. Both original departures
 * drove away from the destination before turning. Try one
 * low-speed reverse arc with P1 while the driver still has control.
 * The ordinary return task, if issued, gets no further steering input. */
static int fold_cab_turn(struct fold_drive_call *d, uint64_t now) {
    struct fold_drive_state *s=&fd_state;
    uint32_t v=fold_cab_entity(s->car,0);
    if (!v || s->tasked || d->failed) {fold_drive_fail("turn-car");return 0;}
    /* GET_CAR_HEADING (0155A730) uses this forward vector. The direction
     * of travel alone cannot distinguish a reversing car. */
    uint32_t m=rd32(v+0x20);
    if (!fold_trip_readable(m,0x18)) {fold_drive_fail("turn-axis");return 0;}
    float raw_x=rdf32(m+0x10), raw_y=rdf32(m+0x14), len=hypotf(raw_x,raw_y);
    float dx=story.target[0]-s->pos[0], dy=story.target[1]-s->pos[1], range=hypotf(dx,dy);
    if (!(len>.95f && len<1.01f && range>150.f && dx<0 && dy<0)) {
        fold_drive_fail("turn-axis");return 0;
    }
    float x=raw_x/len, y=raw_y/len;
    float facing=(x*dx+y*dy)/range;
    float along=x*(s->pos[0]-s->previous[0])+y*(s->pos[1]-s->previous[1]);
    if (story.turn.start) story.turn.path+=fold_drive_distance(s->previous,s->pos);
#if defined(__ANDROID__)
    __android_log_print(ANDROID_LOG_INFO,"FoldDrive",
        "turn2 ms=%llu frame=%u forward=%.3f,%.3f facing=%.3f path=%.2f speed=%.2f lt=%d rt=%d",
        (unsigned long long)(now-s->start),s->frame,x,y,facing,story.turn.path,s->speed,
        fold_story_lt(),story.held==HOLD_BRAKE);
#endif
    if (!story.turn.start) {
        if (story.held || s->speed>=.5f || x<.8f || facing>-.7071f) {
            fold_drive_fail("turn-start");return 0;
        }
        story.turn.start=now;
        story.turn.east=x;
        story.turn.north=y;
        if (s->story==STORY_LINE) memcpy(story.anchor,s->pos,sizeof(story.anchor));
    } else {
        float rotation=story.turn.north*x-story.turn.east*y;
        if (now-s->sample>=250 || story.turn.path>15.f || s->speed>5.f ||
            along>.05f || rotation<-.1f ||
            (now-story.turn.start>=2000 && story.turn.path<.5f)) {
            fold_drive_fail("turn-motion");return 0;
        }
    }
    /* Require the nose to point both west and towards the live blip.
     * Keep the original deadline. Do not retry on a missed turn. */
    int aligned=x<-.25f && y<0 && facing>=.866f;
    /* r4save06 handed off facing mostly south (-.439, -.898).
     * Finish more of the westbound turn under P1 before braking.
     * Recheck the same condition after the neutral poll. */
    if (s->story==STORY_WEST) aligned=aligned && x<=-.80f;
    int hold;
    if (!story.held && now>story.turn.start) {
        if (!aligned || s->speed>=.5f) {fold_drive_fail("turn-stop");return 0;}
        if (gta4_win32_is_shutting_down() || gta4_input_p1_serial()!=story.packet) {
            fold_drive_fail("story-pad-change");return 0;
        }
        return 1; /* A full neutral poll before the task. */
    }
    int braking=story.held==HOLD_BRAKE || story.held==HOLD_BRAKE_WAIT;
    if (aligned || braking) {
        /* r4save05: two frames 10 ms apart reported the same rounded
         * path and speed under RT. If the full sample really repeats,
         * release RT immediately. Never infer reverse travel or a stop
         * from a repeat. Only fresh negative travel can reapply RT. */
        int repeat=fold_story_stop() && braking &&
            !memcmp(s->pos,s->previous,sizeof(s->pos)) &&
            raw_x==story.turn.brake_x && raw_y==story.turn.brake_y &&
            s->speed==story.turn.brake_speed;
#if defined(__ANDROID__)
        if (fold_story_stop())
            __android_log_print(ANDROID_LOG_INFO,"FoldDrive",
                "stop2 ms=%llu frame=%u tick=%u along=%.9g repeat=%d waiting=%d",
                (unsigned long long)(now-s->start),s->frame,rd32(GVA(0x01B035B4u)),
                along,repeat,story.held==HOLD_BRAKE_WAIT);
#endif
        if (s->speed<.5f) {fold_story_neutral();return 0;}
        if (repeat) hold=HOLD_BRAKE_WAIT;
        else {
            /* Do not reapply RT on sub-millimetre jitter while neutral. */
            if (along>=0 || (story.held==HOLD_BRAKE_WAIT && along>-.001f)) {
                fold_drive_fail("turn-motion");return 0;
            }
            hold=HOLD_BRAKE;
            if (fold_story_stop()) {
                story.turn.brake_at=now;
                story.turn.brake_x=raw_x;
                story.turn.brake_y=raw_y;
                story.turn.brake_speed=s->speed;
            }
        }
        s->next=now; /* Release RT on the first stopped frame. */
    } else {
        /* Same occupancy query as FoldDrive, a car length behind us.
         * This cannot guarantee clearance of the entire swept volume. */
        if (!fold_cab_space(d,now,v,m,s->pos[0]-5*x,s->pos[1]-5*y)) {
            fold_drive_fail("turn-blocked");return 0;
        }
        /* In r4save03 the rear probe hit after 3.67 m of the arc. On
         * an east-facing start, shift that arc west by one lane. Keep
         * the same probe at every poll and the same 15 m total budget.
         * Never resume the straight after committing to the turn. */
        int line=s->story==STORY_LINE;
        int straight=line && (!story.held || story.held==HOLD_STRAIGHT || story.held==HOLD_ROLL);
        if (straight && (fabsf(y)>.06f || fabsf(s->pos[1]-story.anchor[1])>.5f)) {
            fold_drive_fail("line-axis");return 0;
        }
        if (straight && story.anchor[0]-s->pos[0]<3.5f)
            hold=s->speed<3.f ? HOLD_STRAIGHT : HOLD_ROLL;
        else {
            /* Reserve room to stop once the depot enters the forward half-plane. */
            float limit=line && facing>0 ? 1.5f : 3.f;
            hold=s->speed<limit ? HOLD_REVERSE : HOLD_COAST;
        }
    }
    if (gta4_win32_is_shutting_down()) {fold_drive_fail("turn-exit");return 0;}
    if (hold!=story.held) {
        enum gta4_lab_motion motion=hold==HOLD_BRAKE ? GTA4_LAB_BRAKE :
            hold==HOLD_STRAIGHT ? GTA4_LAB_REVERSE :
            hold==HOLD_ROLL || hold==HOLD_BRAKE_WAIT ? GTA4_LAB_NEUTRAL :
            hold==HOLD_REVERSE ? GTA4_LAB_REVERSE_LEFT : GTA4_LAB_COAST_LEFT;
        if (!gta4_input_lab_p1(story.packet,motion)) {
            fold_drive_fail("story-pad-change");return 0;
        }
        story.held=hold;
        ++story.packet;
    }
    return 0;
}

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
    if ((!story.turn.start && s->speed>=.5f) || !FD(IS_VEHICLE_ON_ALL_WHEELS,s->car) ||
        FD(IS_CAR_WAITING_FOR_WORLD_COLLISION,s->car) || FD0(STORY_PHONE) ||
        fold_cab_active(d,0xf) || s->error) {fold_drive_fail("back-busy");return;}
    if (fold_story_turn() && !fold_cab_turn(d,now)) return;
    if (s->speed>=.5f || story.held) {fold_drive_fail("back-busy");return;}
    /* dash2 changes only argument six of the one return task. CE 0154CB60
     * truncates it before 01509990. Keep the type, traffic mode, destination
     * and stopping behaviour of back2, including the handoff within 8 m. */
    float cruise=fold_story_dash() ? FOLD_DASH_CRUISE : 18.f;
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
    /* foot2 keeps checking the cold state through the walk. */
    if (s->story==STORY_FOOT) return 1;
    if (!s->stable++) story.since=now;
    if (now-story.since>=1000 && s->stable>=6 && !s->error) {
        snprintf(story.outcome,sizeof(story.outcome),"%s 253=%u 254=%u",
                 cold ? "stats" : "passed",passed,failed);
        s->story_result=story.outcome;
    }
    return 1;
}
