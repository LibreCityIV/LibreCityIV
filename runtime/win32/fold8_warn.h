#pragma once
/* warn2, after the first real two-sided call. Watch the mission's second
 * car. A parked ambient Willard or an empty seat is not a warning cue. */
static const char *fold_warn_timeout(void) {
    switch (story.phase) {
    case LOOKOUT: return !story.warn.seen ? "warn-no-car" :
                         story.warn.seen==1 ? "warn-no-willard" : "warn-no-pair";
    case APPROACHING: return "warn-no-stop";
    case PARKED: return "warn-no-exit";
    case PHONE_UP: return "warn-no-menu";
    case PHONE_MENU: return "warn-no-book";
    case PHONE_BOOK: return "warn-no-roman";
    case PHONE_SELECT: return "warn-no-tone";
    case DIAL: return "warn-no-answer";
    case REJOIN: return "warn-no-return";
    default: return "warn-call";
    }
}

static void fold_warn_curb(struct fold_drive_call *d, uint64_t now) {
    struct fold_drive_state *s=&fd_state;
    uint32_t list=rd32(GVA(0x01C4D0C4u)), h=0, v=0;
    if (!fold_trip_readable(list,4+256*44)) {fold_drive_fail("cab-list");return;}
    for (unsigned i=0;i<256;i++) {
        uint32_t e=list+4+i*44, car=rd32(e+4);
        if (rd8(e)!=1 || rd32(e+8)!=story.owner || car==s->car) continue;
        uint32_t entity=fold_cab_entity(car,0);
        if (!entity || !FD(DOES_VEHICLE_EXIST,car)) continue;
        if (!story.warn.seen) story.warn.seen=1;
        if (fold_drive_out(d,FD_IMPACT_MODEL,car)!=0x737daec2u) continue; /* willard */
        if (h) {fold_drive_fail("warn-ambiguous");return;}
        v=entity; h=car;
    }
    if (s->error) return;
    if (!h && story.phase==LOOKOUT) return;
    if (!v || (story.warn.car && h!=story.warn.car) || !FD(CAB_MISSION,h) || FD(IS_CAR_DEAD,h)) {
        fold_drive_fail("warn-car");return;
    }
    uint32_t matrix=rd32(v+0x20), word=fold_drive_out(d,FD_GET_CAR_SPEED,h);
    float pos[]={rdf32(matrix+0x30),rdf32(matrix+0x34),rdf32(matrix+0x38)}, speed;
    memcpy(&speed,&word,4);
    float gap=fold_drive_distance(s->pos,pos);
    if (!isfinite(gap) || !(speed>=0 && speed<80)) {fold_drive_fail("warn-motion");return;}
    if (story.warn.car && fold_drive_distance(pos,story.warn.previous)>1.f+.05f*(now-s->sample)) {
        fold_drive_fail("warn-jump");return;
    }
    memcpy(story.warn.previous,pos,sizeof(pos));
    if (story.phase==LOOKOUT) {
        uint32_t seats=rd8(v+0x1070), rider=0;
#if defined(__ANDROID__)
        if (story.warn.seen==1) __android_log_print(ANDROID_LOG_INFO,"FoldDrive",
            "warn2 first car=%u distance=%.2f speed=%.2f seats=%u",h,gap,speed,seats);
#endif
        story.warn.seen=2;
        if (gap>100 || speed<1.5f || seats>3 || !rd32(v+0xf50) ||
            impact_out(d,FD_IMPACT_PASSENGERS,h)!=1) return;
        for (unsigned i=0;i<seats;i++) if (rd32(v+0xf54+4*i)) rider=rd32(v+0xf54+4*i);
        for (unsigned i=0;i<2;++i) {
            uint32_t p=i ? rider : rd32(v+0xf50), id=fold_cab_entity(0,p);
            if (!id || id==s->ped || id==story.roman || (i && id==story.warn.handle[0]) ||
                !fold_trip_readable(rd32(p+0x224),0x2ef) || !FD(DOES_CHAR_EXIST,id) ||
                FD(IS_CHAR_DEAD,id) || !FD(IS_CHAR_SITTING_IN_CAR,id,h)) return;
            if (!fold_cab_owned(h,id)) return;
            story.warn.ped[i]=p; story.warn.handle[i]=id;
        }
        story.warn.car=h;
        story.warn.distance=gap;
        story.since=now;
        story.phase=APPROACHING;
        s->deadline=now+35000;
    } else if (story.phase==APPROACHING) {
        if (speed>=.6f || gap>40 || story.warn.distance-gap<3 || now-story.since<300) return;
        story.phase=PARKED;
        story.warn.stopped=now;
        s->deadline=now+8000;
    } else {
        if (speed>=1 || gap>40) {fold_drive_fail("warn-departed");return;}
        if (rd32(v+0xf50) || impact_out(d,FD_IMPACT_PASSENGERS,h)) return;
        for (unsigned i=0;i<2;i++) {
            uint32_t p=story.warn.ped[i], id=story.warn.handle[i];
            if (fold_cab_entity(0,p)!=id || !fold_trip_readable(rd32(p+0x224),0x2ef) ||
                !fold_cab_owned(h,id) || !FD(DOES_CHAR_EXIST,id) || FD(IS_CHAR_DEAD,id)) {
                fold_drive_fail("warn-actor");return;
            }
            if (!FD(IS_CHAR_ON_FOOT,id)) return;
            uint32_t m=rd32(p+0x20);
            float at[]={rdf32(m+0x30),rdf32(m+0x34),rdf32(m+0x38)};
            if (!(fold_drive_distance(pos,at)<16)) {fold_drive_fail("warn-distant");return;}
        }
        if (now-story.warn.stopped<200) return;
        /* Open from a closed phone only. Leave all menu choices to the
         * following polls, after P1 has gone back to neutral. */
        if (fold_story_count(d,1) || s->error) {fold_drive_fail("warn-phone-open");return;}
        gta4_input_inject_pad_motion(0,(const float[6]){0},0,0,0);
        story.held=HOLD_UP;
        ++story.packet;
        story.phase=PHONE_UP;
        story.since=now;
        story.warn.screen=UINT32_MAX;
        s->stable=0;
        s->next=now;
        s->deadline=now+3500;
    }
#if defined(__ANDROID__)
    __android_log_print(ANDROID_LOG_INFO,"FoldDrive",
        "warn2 phase=%d car=%u pair=%u,%u distance=%.2f speed=%.2f",story.phase,
        h,story.warn.handle[0],story.warn.handle[1],gap,speed);
#endif
}

/* The normal translator (01255BE0 -> 01255AE0) writes its last bank
 * at +25c. Follow its search order without changing that shared state.
 * 01256C30 returns a byte offset, including a valid offset of zero. */
enum { UI_MENU=1, UI_SELECT=2, UI_BOOK=4, UI_ROMAN=8, UI_CALL=16 };
enum { UI_MAIN=1, UI_BANK=2, UI_WIDE=4, UI_SLOT=8, UI_FORMAT=16, UI_MISSING=32 };
static uint32_t fold_warn_text(uint32_t key, unsigned *sources) {
    uint32_t g=GVA(0x01AFBFF0u);
    for (int i=-1;i<14;i++) {
        if (i>=0 && (!rd8(g+0x261) || !rd8(g+0xf0+i))) continue;
        uint32_t index=i<0 ? g : g+0x10+8*i;
        uint32_t table=rd32(index), lo=0, hi=rd32(index+4);
        if (!hi) continue;
        if (hi>65536 || !fold_trip_readable(table,8*hi)) return 0;
        while (lo<hi) {
            uint32_t mid=(lo+hi)/2, row=table+8*mid, k=rd32(row+4);
            if (key<k) hi=mid;
            else if (key>k) lo=mid+1;
            else {
                uint32_t base=rd32(i<0 ? g+8 : g+0x80+8*i), p=base+rd32(row);
                *sources|=i<0 ? UI_MAIN : UI_BANK;
                return base && p>=base ? p : 0;
            }
        }
    }
    return 0;
}

/* IV's Russian GXT uses font indices even in 16-bit cells. Resolve
 * the five stock labels in the current main bank, without decoding,
 * caching guest pointers across polls, or assuming a locale. */
static void fold_warn_words(struct fold_drive_call *d, uint32_t words[5]) {
    static const char keys[5][16]={"CP_NAV_MENU","CP_NAV_SELECT","CP_OPT_PBOOK",
                                   "CONT_F1","CP_NAV_CALL"};
    for (unsigned i=0;i<5;i++) {
        unsigned bank=0;
        memcpy(GTA4_PTR(d->ctx+112),keys[i],16);
        uint32_t p=fold_warn_text(FD(GET_HASH_KEY,d->ctx+112),&bank);
        words[i]=bank==UI_MAIN && fold_trip_readable(p,40) && rd16(p) ? p : 0;
    }
}

/* 012DAD40 renders the translated label at +48, then substitutes wide
 * strings (+58) and literal slots (+74) through 0128B560 and 012DB8C0.
 * Only accept a whole word or one complete ~a~/~e~ substitution. Never
 * search arbitrary arguments for a name, or log text, keys or hashes. */
static unsigned fold_warn_label(struct fold_drive_call *d, uint32_t q,
                                const uint32_t words[5], unsigned *sources) {
    if (!memchr(GTA4_PTR(q+0x48),0,16)) return 0;
    uint32_t p=fold_warn_text(FD(GET_HASH_KEY,q+0x48),sources);
    if (!fold_trip_readable(p,8)) {*sources|=UI_MISSING;return 0;}
    if ((rd16(p)&0x7fff)=='~') {
        uint16_t token=rd16(p+2)&0x7fff;
        if ((token!='a' && token!='e') || (rd16(p+4)&0x7fff)!='~' || rd16(p+6)) {
            *sources|=UI_FORMAT;return 0;
        }
        uint32_t wide=rd32(q+0x58), slot=rd32(q+0x74);
        if (wide && !rd32(q+0x5c) && slot==UINT32_MAX) {
            p=wide;
            *sources|=UI_WIDE;
        } else if (!wide && slot<192 && rd32(q+0x78)==UINT32_MAX) {
            p=GVA(0x01B6B280u)+slot*200;
            *sources|=UI_SLOT;
        } else {*sources|=UI_FORMAT;return 0;}
    }
    if (!fold_trip_readable(p,40)) {*sources|=UI_MISSING;return 0;}
    unsigned match=0;
    for (unsigned i=0;i<5;i++) if (words[i]) {
        for (unsigned j=0;j<40;j+=2) {
            uint16_t c=rd16(p+j);
            if (c!=rd16(words[i]+j)) break;
            if (!c) {
                if (match) return 0;
                match=1u<<i;
                break;
            }
        }
    }
    return match;
}

/* CE 011FC4C0 allocates the VM globals, 011FDB49 indexes them in
 * words. IV-SDK's base-game phone state is global 91. A wrong layout
 * must not enable an input or expose unrelated script data. */
static unsigned fold_warn_page(void) {
    uint32_t p=rd32(GVA(0x02249B3Cu));
    if (rd32(GVA(0x02249B38u))<=91 || !fold_trip_readable(p,92*4)) return 0;
    uint32_t page=rd32(p+91*4);
    return page>=1000 && page<=1029 ? page : 0;
}

/* 012D92B0 resets all 256 entries each tick. 012DAD40 consumes them
 * per render target. Never accept HUD hints or labels from older ticks. */
static void fold_warn_menu(struct fold_drive_call *d, uint64_t now) {
    struct fold_drive_state *s=&fd_state;
    unsigned active=fold_story_count(d,1);
    uint32_t hud=rd32(GVA(0x01B1D804u)), count=rd32(GVA(0x01B6B230u)), target=0;
    if (active>1 || (!active && story.phase!=PHONE_UP) || !fold_trip_readable(hud,0x544) || count>256) {
        fold_drive_fail("warn-screen");return;
    }
    uint32_t tick=rd32(GVA(0x01B761C0u)), contact=0;
    unsigned ui=0, labels=0, phone=0, sources=0, page=fold_warn_page();
    uint32_t words[5];
    int fresh=tick==rd32(GVA(0x01B03604u)) && tick!=story.warn.tick;
    if (active && fresh) {
        story.warn.tick=tick;
        /* GET_MOBILE_PHONE_RENDER_ID has an out parameter. The CE
         * registration at 00F7694D uses 011FFD40 directly. */
        uint32_t out=d->ctx+96;
        wr32(out,UINT32_MAX);
        FD(STORY_PHONE_RENDER,out);
        target=rd32(out);
        fold_warn_words(d,words);
        for (unsigned i=0;i<count;i++) {
            uint32_t q=GVA(0x01B7E5B0u)+i*0x7c, render=rd32(q+0xc);
            if (render==rd32(hud+0x540) || !rd8(q+0x48)) continue;
            ++labels;
            if (target==UINT32_MAX || render!=target) continue;
            ++phone;
            unsigned label=fold_warn_label(d,q,words,&sources);
            if (!label) continue;
            if (label==UI_ROMAN && contact) {
                fold_drive_fail("warn-ambiguous");return;
            }
            if (label==UI_ROMAN) contact=q;
            ui|=label;
        }
    }
    if (s->error) return;
    uint32_t screen=ui|(active<<8)|(fresh<<9)|(!!labels<<10)|(!!phone<<11)|(sources<<12)|(page<<18);
    if (screen!=story.warn.screen) {
        if ((screen^story.warn.screen)&0xfff) s->stable=0;
        story.warn.screen=screen;
#if defined(__ANDROID__)
        __android_log_print(ANDROID_LOG_INFO,"FoldDrive",
            "warn2 screen=%u phase=%d entries=%u labels=%u active=%u fresh=%d phone=%u sources=%u page=%u",
            ui,story.phase,count,labels,active,fresh,phone,sources,page);
#endif
    }
    unsigned expected=story.phase==PHONE_UP ? UI_MENU :
                      story.phase==PHONE_MENU ? UI_BOOK|UI_SELECT : UI_ROMAN|UI_CALL;
    unsigned wanted=story.phase==PHONE_UP ? 1002 : story.phase==PHONE_MENU ? 1011 : 1012;
    if (page!=wanted || (ui&expected)!=expected ||
        (story.phase!=PHONE_BOOK && (ui&(UI_CALL|UI_ROMAN))) ||
        (story.phase==PHONE_UP && (ui&(UI_BOOK|UI_SELECT)))) {
        s->stable=0;return;
    }
    if (story.phase!=PHONE_UP && target!=story.warn.render) {fold_drive_fail("warn-target");return;}
    /* This early profile has a single contact. Reject another row in
     * the same column, even if Roman is also visible. */
    if (contact) for (unsigned i=0;i<count;i++) {
        uint32_t q=GVA(0x01B7E5B0u)+i*0x7c;
        if (q==contact || rd32(q+0xc)!=target || !rd8(q+0x48) ||
            rd32(q+0x40)!=rd32(contact+0x40)) continue;
        if (!fold_warn_label(d,q,words,&sources)) {fold_drive_fail("warn-contacts");return;}
    }
    if (s->error || ++s->stable<2 || now-story.since<300) return;
    story.warn.render=target;
    fold_story_press_a();
    ++story.phase;
    story.since=now;
    s->stable=0;
    s->next=now;
    s->deadline=now+3000;
}
