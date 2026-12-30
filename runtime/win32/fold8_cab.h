#pragma once
/* Only entered by taxi trials after a live Roman2 intro. The script owns the
 * car, passenger and destination. Never create or release any of them. */
enum fold_cab_native {
    FD_CAB_BLIP_TYPE = 0x0151C7C0, /* 6A9E5CE5 */
    FD_CAB_BLIP_CAR = 0x0151C720, /* 566D04C2 */
    FD_CAB_DISPLAY = 0x0151C700, /* 1B731C3F */
    FD_CAB_MISSION = 0x01556660, /* 7A422E14 */
    FD_CAB_PASSENGER = 0x01555CF0, /* 5E756B51 */
    FD_CAB_MODEL = 0x0152EF50, /* 0A3D60CE */
};

/* CE 01489AA0 and 01535310 register vehicles and peds respectively.
 * A mission blip alone does not establish ownership of its subject. */
static int fold_cab_owned(uint32_t car, uint32_t passenger) {
    uint32_t list=rd32(GVA(0x01C4D0C4u));
    if (!fold_trip_readable(list,4+256*44)) {fold_drive_fail("cab-list");return 0;}
    int taxi=0, rider=!passenger;
    for (unsigned i=0;i<256;i++) {
        uint32_t e=list+4+i*44;
        if (rd32(e+8)!=story.owner) continue;
        if (rd8(e)==1 && rd32(e+4)==car) taxi=1;
        if (rd8(e)==2 && rd32(e+4)==passenger) rider=1;
        if (taxi && rider) return 1;
    }
    fold_drive_fail(taxi ? "cab-rider-owner" : "cab-car-owner");
    return 0;
}

/* CE ADD_BLIP_FOR_CAR / COORD register the handle with the creating
 * thread (0151B450, 0151B5E0 -> 013996D0). GET_FIRST_BLIP_INFO_ID
 * would disturb the game's shared iterator. Require one live objective
 * of the requested type belonging to this particular Roman2 instance. */
static uint32_t fold_cab_blip(struct fold_drive_call *d, uint32_t type, float *goal) {
    uint32_t list=rd32(GVA(0x01C4D0C4u)), found=0;
    if (!fold_trip_readable(list,4+256*44)) {fold_drive_fail("cab-list");return 0;}
    for (unsigned i=0;i<256;i++) {
        uint32_t e=list+4+i*44;
        if (rd8(e)!=0x12 || rd32(e+8)!=story.owner) continue;
        uint32_t h=rd32(e+4), slot=h&65535;
        if (!h || slot>=1500) continue;
        uint32_t b=rd32(GVA(0x01B1F6F8u)+slot*4);
        if (!fold_trip_readable(b,0x4c) || !rd8(b+8) || rd16(b)!=(h>>16) ||
            rd32(b+4)!=h || FD(CAB_BLIP_TYPE,h)!=type) continue;
        if (story.phase>=RETURNED) {
            /* A hidden coordinate is still returned by GET_BLIP_INFO_ID_TYPE.
             * 01522150 reads display at +4c. Require a radar blip. */
            if (!fold_trip_readable(b,0x50)) {fold_drive_fail("back-display");return 0;}
            uint32_t display=FD(CAB_DISPLAY,h);
            if (display!=2 && display!=4) continue;
        }
        if (found) {fold_drive_fail("cab-ambiguous");return 0;}
        found=h;
        /* 0151F680 reads live coordinates at +30. The car-index
         * handler alone cannot distinguish car from ped blips. */
        if (goal) for (int j=0;j<3;j++) goal[j]=rdf32(b+0x30+j*4);
    }
    return found;
}

/* Removal from one thread's list alone does not retire the handle.
 * Check the original generation as in 012914F0 and 015222E0. */
static int fold_cab_retired(uint32_t h) {
    uint32_t b=rd32(GVA(0x01B1F6F8u)+(h&65535)*4);
    return !b || (fold_trip_readable(b,9) && (rd16(b)!=(h>>16) || !rd8(b+8)));
}

/* 00E29D20 and 00E47020 assume the index or the pointer is already
 * valid. Both model getters then index by a signed model number. */
static uint32_t fold_cab_entity(uint32_t car, uint32_t ped) {
    uint32_t pool=rd32(car ? GVA(0x01C722A4u) : GVA(0x02246F1Cu));
    if (!fold_trip_readable(pool,16)) return 0;
    uint32_t base=rd32(pool), tags=rd32(pool+4), stride=rd32(pool+12);
    if (!base || stride<(car ? 0x1308u : 0xb34u) ||
        (!car && (ped<base || (ped-base)%stride))) return 0;
    uint32_t i=car ? car>>8 : (ped-base)/stride;
    if (i>=16384 || i>=rd32(pool+8) || !fold_trip_readable(tags,i+1) ||
        (rd8(tags+i)&128) || (car && rd8(tags+i)!=(uint8_t)car)) return 0;
    uint64_t p=base+(uint64_t)i*stride;
    if (p>UINT32_MAX || !fold_trip_readable(p,stride) ||
        !fold_trip_readable(rd32(p+0x20),0x3c)) return 0;
    uint32_t model=rd16(p+0x2e);
    if (model>=32768 || !fold_trip_readable(rd32(GVA(0x01C25CD8u)+4*model),64)) return 0;
    return car ? (uint32_t)p : (i<<8)|rd8(tags+i);
}

static uint32_t fold_cab_passenger(struct fold_drive_call *d, uint32_t vehicle) {
    uint32_t car=fd_state.car, seats=rd8(vehicle+0x1070);
    if (!seats || seats>3) {fold_drive_fail("cab-seats");return 0;}
    uint32_t count=impact_out(d,FD_IMPACT_PASSENGERS,car);
    if (!count) return 0;
    if (count!=1) {
        fold_drive_fail("cab-seats");return 0;
    }
    for (uint32_t i=0;i<seats;i++) {
        /* 0155AB20 calls 00E47020 even for a null passenger. */
        uint32_t p=rd32(vehicle+0xf54+4*i);
        if (!p) continue;
        uint32_t h=fold_cab_entity(0,p), out=d->ctx+96;
        if (h && h!=fd_state.ped && fold_trip_readable(rd32(p+0x224),0x2ef)) {
            wr32(out,0);
            FD(CAB_PASSENGER,car,i,out);
            if (rd32(out)==h && FD(DOES_CHAR_EXIST,h) && !FD(IS_CHAR_DEAD,h) &&
                fold_drive_out(d,FD_CAB_MODEL,h)==0x89395fc9u) { /* ig_roman */
                /* 01553DD0 issues 0xb. The task can finish before
                 * the first occupied sample. Observe, never assign. */
                if (!story.roman) {
                    story.rider=p;
                    wr32(out,UINT32_MAX);
                    FD(STORY_TASK,h,0xb,out);
                    if (rd32(out)==1) story.boarding=h;
                }
                return FD(IS_CHAR_SITTING_IN_CAR,h,car) ? h : 0;
            }
        }
        fold_drive_fail("cab-passenger");return 0;
    }
    fold_drive_fail("cab-seats");return 0;
}

/* During the scripted return a role can outlive its ped. A different
 * passenger still has to pass all seat, life, model and ownership checks.
 * Bind once, only after seeing the old pool tag retired and the unique new
 * Roman beside the empty cab while the mission has control. */
static void fold_cab_rejoin(struct fold_drive_call *d, uint32_t vehicle, uint32_t passenger) {
    uint32_t pool=rd32(GVA(0x02246F1Cu)), list=rd32(GVA(0x01C4D0C4u));
    if (!fold_trip_readable(pool,16) || !fold_trip_readable(list,4+256*44)) {
        fold_drive_fail("cab-pool");return;
    }
    uint32_t base=rd32(pool), tags=rd32(pool+4), n=rd32(pool+8), stride=rd32(pool+12);
    uint32_t old=story.roman>>8;
    if (!base || stride<0xb34 || n>16384 || old>=n || !fold_trip_readable(tags,n) ||
        base+(uint64_t)stride*old!=story.rider) {fold_drive_fail("cab-pool");return;}
    /* 00E29D20 compares the tag even when the slot address was reused.
     * Never invoke a native on the retired handle. */
    uint32_t tag=rd8(tags+old), candidate=0, ped=0, matches=0;
    if (tag!=(uint8_t)story.roman) for (unsigned i=0;i<256;i++) {
        uint32_t e=list+4+i*44, h=rd32(e+4), slot=h>>8;
        if (rd8(e)!=2 || rd32(e+8)!=story.owner || !h || slot>=n ||
            (h&128) || rd8(tags+slot)!=(uint8_t)h) continue;
        uint64_t p=base+(uint64_t)stride*slot;
        if (p>UINT32_MAX || fold_cab_entity(0,p)!=h) {fold_drive_fail("cab-pool");return;}
        /* Same bounded model lookup as 01536B90. */
        uint32_t model=rd32(GVA(0x01C25CD8u)+4*rd16(p+0x2e));
        if (rd32(model+0x3c)!=0x89395fc9u) continue;
        ++matches;candidate=h;ped=(uint32_t)p;
    }
    int unique=matches==1 && candidate!=fd_state.ped &&
               candidate!=story.warn.handle[0] && candidate!=story.warn.handle[1];
    if (passenger) {
#if defined(__ANDROID__)
        __android_log_print(ANDROID_LOG_INFO,"FoldDrive",
            "cab rejoin old=%u tag=%u roles=%u approach=%u near=%u seat=%u owner=%u",
            story.roman,tag,matches,story.warn.approach,story.warn.successor,passenger,story.owner);
#endif
        if (unique && passenger==candidate && passenger==story.warn.successor) {
            story.roman=passenger;
            story.rider=ped;
            fd_state.stable=0;
        }
        return;
    }
    /* Diagnostic bits across the neutral polls only. Acceptance still
     * requires all approach checks together on one poll. */
    story.warn.approach|=1u | (tag!=(uint8_t)story.roman ? 2u : 0u) | (unique ? 4u : 0u);
    if (!unique || story.warn.successor || impact_out(d,FD_IMPACT_PASSENGERS,fd_state.car)) return;
    for (unsigned i=0;i<rd8(vehicle+0x1070);i++) if (rd32(vehicle+0xf54+4*i)) return;
    story.warn.approach|=8;
    uint32_t m=rd32(ped+0x20);
    float at[]={rdf32(m+0x30),rdf32(m+0x34),rdf32(m+0x38)};
    float gap=fold_drive_distance(at,fd_state.pos);
    if (!(gap>=1.f && gap<20.f) || !fold_trip_readable(rd32(ped+0x224),0x2ef) ||
        !FD(DOES_CHAR_EXIST,candidate) || FD(IS_CHAR_DEAD,candidate)) return;
    story.warn.approach|=16;
    /* 01538E10 rejects an active entry task (0x2de) before the seat
     * fills. Use the actual link (01538A30) and reject any conflicting
     * car or already seated state. Only a later poll can prove boarding. */
    uint32_t link=rd32(ped+0xb30);
    if (link && link!=vehicle) return;
    if ((rd8(ped+0x26c)&4) && (!link || FD(IS_CHAR_SITTING_IN_CAR,candidate,fd_state.car))) return;
    story.warn.successor=candidate;
}

/* Task IDs from 01553D20 / 0154CB60. Leave cutscene and replacement
 * tasks alone. Neither task is retried or issued to the passenger. */
static int fold_cab_active(struct fold_drive_call *d, int task) {
    uint32_t info=fold_trip_player(fd_state.id), out=d->ctx+96;
    uint32_t brain=info ? rd32(rd32(info+0x598)+0x224) : 0;
    if (!fold_trip_readable(brain,0x2ef)) {
        fold_drive_fail("cab-brain");return 0;
    }
    wr32(out,UINT32_MAX);
    FD(STORY_TASK,fd_state.ped,task,out);
    if (d->failed || rd32(out)>1) return 0;
    /* 014E1180 reports 1 for the first active primary task. Stop
     * following it if another drive of the same type takes its place. */
    if (task==0xf && fd_state.tasked==task) {
        if (!rd32(out)) return !story.drive_task;
        uint32_t current=0;
        for (unsigned i=0;i<5 && !current;i++) current=rd32(brain+0x44+4*i);
        if (!current || (story.drive_task && current!=story.drive_task)) return 0;
        story.drive_task=current;
    }
    return 1;
}

static void fold_cab_release(struct fold_drive_call *d) {
    struct fold_drive_state *s=&fd_state;
    uint32_t ped;
    if (s->tasked && fold_trip_ped(s->id,&ped) && ped==s->ped &&
        !FD0(GET_CURRENT_EPISODE) && FD0(GET_MISSION_FLAG) && fold_story_instances(d)==1 &&
        FD0(STORY_CUT_DONE) && FD(IS_PLAYER_CONTROL_ON,s->id) &&
        FD(DOES_CHAR_EXIST,ped) && !FD(IS_CHAR_DEAD,ped) && fold_cab_active(d,s->tasked))
        FD(CLEAR_CHAR_TASKS,ped);
}

#include "fold8_warn.h"
#include "fold8_return.h"

/* Observe the first incoming call only after the verified exit.
 * 01338E00 -> 01382C60 writes the player ringtone, 01338E20 resets it
 * to ff. Outgoing dial tone uses a different object (01338D30). */
static void fold_cab_phone(struct fold_drive_call *d, uint64_t now, uint32_t player,
                           uint32_t passenger, int control) {
    struct fold_drive_state *s=&fd_state;
    if (!fold_trip_readable(player,0xd31) || fold_drive_distance(s->pos,story.anchor)>2.f ||
        s->speed>=.5f || (story.phase<REPLY && impact_out(d,FD_IMPACT_PASSENGERS,s->car))) {
        fold_drive_fail("phone-car");return;
    }
    int ring=rd8(player+0xd30)!=0xff, call=!!FD0(STORY_PHONE);
    if (s->error) return;
    if (story.phase>=LOOKOUT) {
        int tone=rd32(GVA(0x01C14A60u)+0x3ab0)!=0;
        if (ring || (call && story.phase<DIAL) || (tone && story.phase<PHONE_SELECT)) {
            fold_drive_fail("warn-overlap");return;
        }
        if (story.phase<=PHONE_BOOK) {
            if (story.phase>=PARKED && !control) {fold_drive_fail("warn-control");return;}
            if (story.phase<=PARKED) fold_warn_curb(d,now);
            else fold_warn_menu(d,now);
            return;
        }
        if (story.phase==PHONE_SELECT) {
            if (!tone) return;
            story.phase=DIAL;
            story.voices=story.line=story.lines=0;
            s->deadline=now+12000;
            return;
        }
        if (story.phase==REJOIN) {
            if (call || tone) {fold_drive_fail("warn-overlap");return;}
            if (control && passenger==story.roman && fold_cab_entity(0,story.rider)==story.roman &&
                FD(IS_VEHICLE_ON_ALL_WHEELS,s->car)) {
                if (++s->stable>=3) {
                    story.phase=RETURNED;
                    if (s->story==STORY_WARN) s->story_result="return";
                    else {s->stable=0;s->deadline=now+10000;}
                }
            } else s->stable=0;
            return;
        }
    }
    if (story.phase==CAB_LEFT) {
        if (call || (ring && !s->stable)) {fold_drive_fail("phone-early");return;}
        if (!ring) {s->stable=1;return;}
        story.phase=RING;
        story.since=now;
    } else if (story.phase==RING) {
        if (call || !ring) {fold_drive_fail("phone-missed");return;}
        if (!control || now-story.since<500) return;
        fold_story_press_a();
        story.phase=ANSWER;
        s->deadline=now+8000;
    } else if (call) {
        if (ring || story.phase==ENDED) {fold_drive_fail("phone-overlap");return;}
        /* 0135DD40 supplies player slot 0 and a remote voice in slot 1.
         * 01338B30 copies the active slots and counts the queued lines.
         * 013377A0 advances the index through 0x70-byte entries. */
        uint32_t audio=GVA(0x01C14A60u), n=rd32(GVA(0x01C14A54u));
        int local=rd32(audio+0x2df0)==player;
        int remote=!strncasecmp(GTA4_PTR(audio+0x2e78),"ROMAN",6);
#if defined(__ANDROID__)
        if (story.phase==ANSWER || story.phase==DIAL) __android_log_print(ANDROID_LOG_INFO,"FoldDrive",
            "%s call local=%d roman=%d lines=%u",story.phase==DIAL ? "warn2" : "pick2",local,remote,n);
#endif
        if (!local || !remote) {fold_drive_fail("phone-speaker");return;}
        if (story.phase==ANSWER || story.phase==DIAL) {
            if (n<2 || n>50) {fold_drive_fail("phone-lines");return;}
            story.phase=story.phase==DIAL ? REPLY : TALK;
            story.since=now;
            story.lines=n;
            s->deadline=now+90000;
        }
        uint32_t line=FD0(STORY_LINE);
        if (line==UINT32_MAX && !story.line) return;
        if (n!=story.lines || line>=n || line+1<story.line || line>story.line) {
            fold_drive_fail("phone-line-gap");return;
        }
        uint32_t who=rd32(audio+0x15ec+0x70*line);
        if (who>1) {fold_drive_fail("phone-speaker");return;}
#if defined(__ANDROID__)
        if (line==story.line) __android_log_print(ANDROID_LOG_INFO,"FoldDrive",
            "%s line=%u/%u speaker=%u",story.phase==REPLY ? "warn2" : "pick2",line+1,n,who);
#endif
        story.voices|=1u<<who;
        story.line=line+1;
    } else if (story.phase==TALK || story.phase==REPLY) {
        if (ring || story.voices!=3 || story.line!=story.lines || now-story.since<1000) {
            fold_drive_fail("phone-short");return;
        }
        story.phase=story.phase==REPLY ? REJOIN : ENDED;
        if (story.phase==REJOIN) {s->stable=0;s->deadline=now+30000;}
        story.since=now;
    } else if (story.phase==ENDED) {
        if (ring) fold_drive_fail("phone-overlap");
        else if (now-story.since>=500) {
            if (s->story>=STORY_WARN) {
                story.phase=LOOKOUT;
                s->deadline=now+60000;
            } else s->story_result="call";
        }
    }
}

/* drop2 keeps the original drive. Once the verified pair reaches the
 * marked stop, the mission can take control and end the drive task.
 * A vacant seat alone is not evidence that Roman got out alive. */
static void fold_cab_drop(struct fold_drive_call *d, uint64_t now, uint32_t v,
                          uint32_t passenger, int control) {
    struct fold_drive_state *s=&fd_state;
    float p[3];
    uint32_t goal=fold_cab_blip(d,4,p);
    if (goal && (goal!=s->goal || !(fold_drive_distance(p,story.target)<1.f))) {
        fold_drive_fail("cab-goal-changed");return;
    }
    float range=fold_drive_distance(s->pos,story.target);
    if (story.phase==CAB_MOVED || story.phase==BACK_MOVED) {
        if (!goal) {fold_drive_fail("cab-goal-lost");return;}
        if (!fold_cab_active(d,0xf)) {fold_drive_fail("cab-task");return;}
        if (range>8.f) {
            if (!s->stopped || fold_drive_distance(s->stop_pos,s->pos)>=23.f) {
                s->stopped=now;
                memcpy(s->stop_pos,s->pos,12);
            } else if (now-s->stopped>(story.phase==BACK_MOVED ? 30000 : 78000))
                fold_drive_fail("cab-stalled");
            return;
        }
        if (story.phase==BACK_MOVED) {
            /* Hand control of the stop to IV. Do not clear any task
             * after a cut, script cleanup or return of player control. */
            s->tasked=0;
            story.phase=DEPOT;
            s->stable=0;
            s->deadline=now+45000;
            return;
        }
        story.phase=CAB_STOP;
        s->stable=0;
        s->deadline=now+60000;
    }
    if (!control || !goal || !passenger) s->tasked=0;
    if (range>10.f) {fold_drive_fail("cab-overshoot");return;}
    if (passenger || goal || range>8.f || s->speed>=.5f ||
        !FD(IS_VEHICLE_ON_ALL_WHEELS,s->car) || FD(IS_CAR_WAITING_FOR_WORLD_COLLISION,s->car)) {
        s->stable=0;return;
    }
    if (!fold_cab_retired(s->goal)) {fold_drive_fail("cab-goal-state");return;}
    uint32_t h=story.roman, out=d->ctx+96;
    if (fold_cab_entity(0,story.rider)!=h || !fold_trip_readable(rd32(story.rider+0x224),0x2ef) ||
        !FD(DOES_CHAR_EXIST,h) || FD(IS_CHAR_DEAD,h) ||
        fold_drive_out(d,FD_CAB_MODEL,h)!=0x89395fc9u) {
        fold_drive_fail("cab-rider");return;
    }
    /* 01538E10 also rejects entering/exiting. Only then does 01536740
     * report the ped's own position instead of the vehicle's. */
    if (impact_out(d,FD_IMPACT_PASSENGERS,s->car) || !FD(IS_CHAR_ON_FOOT,h)) {
        s->stable=0;return;
    }
    for (unsigned i=0;i<rd8(v+0x1070);i++) if (rd32(v+0xf54+4*i)) {
        s->stable=0;return;
    }
    FD(GET_CHAR_COORDINATES,h,out,out+4,out+8);
    float at[]={rdf32(out),rdf32(out+4),rdf32(out+8)};
    float gap=fold_drive_distance(s->pos,at);
    if (!(gap>=1.f && gap<20.f)) {s->stable=0;return;}
    if (++s->stable>=3) {
#if defined(__ANDROID__)
        __android_log_print(ANDROID_LOG_INFO,"FoldDrive",
            "drop2 exit range=%.2f gap=%.2f control=%d",range,gap,control);
#endif
        story.phase=CAB_LEFT;
        if (s->story>=STORY_PICK) {
            memcpy(story.anchor,s->pos,12);
            s->stable=0;
            s->deadline=now+90000;
        } else s->story_result="drop";
    }
}

/* Wait for player control before boarding. CSV positions after "board" are of
 * the tagged mission vehicle, including the stationary boarding period. */
static int fold_cab_step(struct fold_drive_call *d, uint64_t now, int playing) {
    struct fold_drive_state *s=&fd_state;
    uint32_t ped;
    if (playing || !FD0(IS_SCREEN_FADED_IN)) {
        if (story.phase!=CAB_CUT) fold_drive_fail("cab-cut");
        return -1;
    }
    if (!fold_trip_ped(s->id,&ped) || ped!=s->ped || rd32(GVA(0x019C6F14u))!=s->id ||
        !FD(DOES_CHAR_EXIST,ped) || FD(IS_CHAR_DEAD,ped) || FD(IS_CHAR_IN_WATER,ped) ||
        FD(IS_WANTED_LEVEL_GREATER,s->id,0)) {fold_drive_fail("cab-player");return -1;}
    int control=!!FD(IS_PLAYER_CONTROL_ON,s->id);
    if ((!control && story.phase<CAB_STOP) || FD0(IS_INTERIOR_SCENE)) {
        if (story.phase!=CAB_CUT) fold_drive_fail("cab-control");
        return -1;
    }
    if (story.phase==CAB_CUT) {
        story.phase=CAB_FIND;
        s->deadline=now+12000;
    }
    if (story.phase==CAB_FIND) {
        fold_drive_position(d,0);
        if (!FD(IS_CHAR_ON_FOOT,ped) || fold_drive_distance(s->pos,(float[]){816,-253,15})>40) {
            fold_drive_fail("cab-start");return -1;
        }
        uint32_t h=fold_cab_blip(d,1,NULL);
        if (!h) return 1;
        s->car=FD(CAB_BLIP_CAR,h);
    }
    uint32_t car=s->car, v=car ? fold_cab_entity(car,0) : 0;
    if (!v || !FD(DOES_VEHICLE_EXIST,car) || !FD(CAB_MISSION,car) ||
        fold_drive_out(d,FD_IMPACT_MODEL,car)!=0x8cd0264cu || /* rom */
        FD(IS_CAR_DEAD,car) || FD(IS_CAR_ON_FIRE,car) || FD(IS_CAR_IN_WATER,car)) {
        fold_drive_fail("cab-car");return -1;
    }
    float player[3];
    memcpy(player,s->pos,sizeof(player));
    fold_drive_position(d,1);
    s->speed=fold_drive_scalar(d,FD_GET_CAR_SPEED);
    uint32_t driver=rd32(v+0xf50), passenger=fold_cab_passenger(d,v);
    if (s->error || !fold_cab_owned(car,story.phase==CAB_STOP ? story.roman : passenger)) return -1;
    if (story.phase==CAB_FIND) {
        if (driver || fold_drive_distance(player,s->pos)>25 || s->speed>=.3f ||
            fold_cab_active(d,0xc) || s->error) {fold_drive_fail("cab-occupied");return -1;}
        FD(TASK_ENTER_CAR_AS_DRIVER,ped,car,14500);
        s->tasked=0xc;
        s->stable=0;
        story.phase=CAB_BOARD;
        s->deadline=now+20000;
        return 1;
    }
    if (driver && (driver!=rd32(fold_trip_player(s->id)+0x598) ||
                   fold_drive_out(d,FD_GET_DRIVER_OF_CAR,car)!=ped)) {
        fold_drive_fail("cab-driver");return -1;
    }
    if (!driver || !FD(IS_CHAR_SITTING_IN_CAR,ped,car) || (!passenger && story.phase<CAB_STOP)) {
        if (story.phase!=CAB_BOARD) fold_drive_fail("cab-lost");
        return 1;
    }
    if (story.phase==REJOIN && story.roman!=story.warn.successor && passenger!=story.roman &&
        (passenger || !control)) {
        fold_cab_rejoin(d,v,passenger);
        if (s->error) return -1;
    }
    if (story.roman && passenger && story.roman!=passenger) {fold_drive_fail("cab-swap");return -1;}
    if (story.phase==CAB_BOARD) {
        s->tasked=0;
        story.roman=passenger;
        story.phase=CAB_PAIR;
        s->deadline=now+15000;
    }
    if (story.phase==CAB_PAIR) {
        if (s->speed<.3f && FD(IS_VEHICLE_ON_ALL_WHEELS,car) &&
            !FD(IS_CAR_WAITING_FOR_WORLD_COLLISION,car)) ++s->stable; else s->stable=0;
        if (s->stable<10) return 1;
        float p[3];
        s->goal=fold_cab_blip(d,4,p);
        if (!s->goal) return 1;
        float range=fold_drive_distance(s->pos,p);
        if (!(range>200 && range<1100) || fold_cab_active(d,0xf) || s->error) {
            fold_drive_fail("cab-goal");return -1;
        }
        FD(TASK_CAR_DRIVE_TO_COORD_NOT_AGAINST_TRAFFIC,ped,car,
           FD_F(p[0]),FD_F(p[1]),FD_F(p[2]),FD_F(10.f),0,0x8cd0264cu,1,FD_F(4.f),0);
        memcpy(story.anchor,s->pos,12);
        memcpy(story.target,p,12);
#if defined(__ANDROID__)
        if (s->story>=STORY_DROP) __android_log_print(ANDROID_LOG_INFO,"FoldDrive",
            "drop2 target %.2f,%.2f,%.2f range=%.2f",p[0],p[1],p[2],range);
#endif
        s->tasked=0xf;
        s->stable=0;
        story.phase=CAB_DRIVE;
        s->deadline=now+45000;
    } else {
        if (fold_drive_distance(s->previous,s->pos)>1.f+.025f*(now-s->sample)) {
            fold_drive_fail("cab-jump");return -1;
        }
        if (story.phase>=RETURNED) {
            if (!control || passenger!=story.roman || fold_cab_entity(0,story.rider)!=story.roman) {
                fold_drive_fail(control ? "back-rider" : "back-control");return -1;
            }
            if (FD(STORY_STAT,253)!=1 || FD(STORY_STAT,254)!=story.failed || s->error) {
                fold_drive_fail("back-early");return -1;
            }
            if (story.phase==RETURNED) {fold_cab_return(d,now);return control;}
        } else if (story.phase>=CAB_LEFT) {
            fold_cab_phone(d,now,driver,passenger,control);
            return control;
        }
        if (story.phase>=CAB_MOVED && story.phase!=BACK_DRIVE) {
            fold_cab_drop(d,now,v,passenger,control);
            return control;
        }
        if (!fold_cab_active(d,0xf)) {fold_drive_fail("cab-task");return -1;}
        float target[3];
        if (fold_cab_blip(d,4,target)!=s->goal ||
            (story.phase==BACK_DRIVE && !(fold_drive_distance(target,story.target)<1.f))) {
            fold_drive_fail("cab-goal-lost");return -1;
        }
        if (story.drive_task && s->speed>=2.f && FD(IS_VEHICLE_ON_ALL_WHEELS,car)) ++s->stable;
        else s->stable=0;
        if (s->stable>=5 && fold_drive_distance(story.anchor,s->pos)>=20.f) {
            story.phase=story.phase==BACK_DRIVE ? BACK_MOVED : CAB_MOVED;
            if (s->story>=STORY_DROP) s->deadline=now+(story.phase==BACK_MOVED ? 180000 : 240000);
            else s->story_result="ride";
        }
    }
    return 1;
}
