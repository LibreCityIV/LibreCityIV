#pragma once
/* Mac Visual only, in the existing offline pass953 actor take. No gameplay
 * hook: both actors still use IV's decision, collision and animation code. */
#include "../input/sdl_rp6_input.h"
#ifdef GTA4_MAC_CITY
#include "../motion/ce_stride.h"
#endif

enum fold_duel_native {
    FD_CREATE_CHAR = 0x0152E6B0,             /* 4A673763 */
    FD_DELETE_CHAR = 0x0152E940,             /* 0E3B49BF */
    FD_GET_CHAR_HEALTH = 0x0152EE50,         /* 4B6C2256 */
    FD_GET_CHAR_MODEL = 0x0152EF50,          /* 0A3D60CE */
    FD_GET_CURRENT_CHAR_WEAPON = 0x01560E40, /* 5AB8289F */
    FD_GET_PED_BONE_POSITION = 0x0152F460,   /* 43475BB3 */
    FD_IS_CHAR_IN_MELEE_COMBAT = 0x0152FB80, /* 68855BE7 */
    FD_IS_CHAR_PLAYING_ANIM = 0x0152FCC0,    /* 673E4CD2 */
    FD_IS_PLAYER_TARGETTING_CHAR=0x015425F0, /* 58A6457C */
    FD_REMOVE_ALL_CHAR_WEAPONS = 0x01561110, /* 6BA520F0 */
    FD_SET_CURRENT_CHAR_WEAPON = 0x015611F0, /* 6CF44DD6 */
    FD_TASK_COMBAT = 0x015494A0,             /* 1F157FD3 */
};

static struct fold_duel_state {
    uint32_t model, npc, object, weapon;
    uint32_t born, start, release, next, fallen, watch;
    uint32_t last, answer, react;
    uint32_t health_ms, previous_player, previous_target;
    unsigned previous_h, previous_k;
    unsigned presses;
    int pad, button, counter, early, delayed, jab, opening_left, right, reply, feint, transfer, chain;
    int street, across, exchange, play, hold_lock, guard_motion, run_in, entered, arm_frames, sleeve;
} duel;

/* Only the result (e.g. Block_High) survives into the task. Record the
 * exact winning action before that conversion. Do not query a second time:
 * the selector consumes a random number. The archive owns the original. */
static uint32_t duel_participants[2];
#ifdef GTA4_MAC_CITY
static uint32_t duel_receive_npc;
enum { DUEL_TRADE = 16, DUEL_INTERRUPTED = 32, DUEL_FIRST = 64, DUEL_COMBO = 128,
       DUEL_EDGES = DUEL_TRADE | DUEL_INTERRUPTED | DUEL_FIRST | DUEL_COMBO };
/* The next pair of CE tasks may start in either order. The high word is
 * the single live sample authorizing the transition. A shove can be harmless. */
static uint64_t duel_trade;
#endif

int gta4_fall_tracked(uint32_t task, uint32_t ped);
void __real_L_0165BE90(CPU *c);
void __wrap_L_0165BE90(CPU *c) {
    const uint32_t npc=__atomic_load_n(&duel_participants[1],__ATOMIC_ACQUIRE);
    const uint32_t task=c->ecx;
    if (npc && rd32(STACK_BASE(c)+c->esp+4)==npc && fold_trip_readable(task,0x58)) {
        uint32_t child=rd32(task+8);
        PASS953_LOG("duel_next ms=%u same=%d used=%u group=%u anim=%u child=%d actor=%d "
                    "caller=%d hp=%.1f",
            rd32(GVA(0x01B035B4u)),gta4_fall_tracked(task,npc),
            rd8(task+0x28),rd32(task+0x18),rd32(task+0x1c),!!child,
            rd32(task+0x2c)==__atomic_load_n(&duel_participants[0],__ATOMIC_ACQUIRE),
            rd32(STACK_BASE(c)+c->esp)==0x0151144Au,rdf32(npc+0x1f0));
    }
    __real_L_0165BE90(c);
}
void __real_L_01732050(CPU *c);
void __wrap_L_01732050(CPU *c) {
    uint32_t npc=__atomic_load_n(&duel_participants[1],__ATOMIC_ACQUIRE);
    if (!npc) { __real_L_01732050(c); return; }
    const uint32_t sp=STACK_BASE(c)+c->esp, actor=rd32(sp+20), target=rd32(sp+40);
    const uint32_t player=__atomic_load_n(&duel_participants[0],__ATOMIC_ACQUIRE);
    int pair=(actor==player && target==npc) || (actor==npc && target==player);
    unsigned lock=rd8(sp+44), idle=rd8(sp+16);
    __real_L_01732050(c);
    if (pair && c->eax && fold_trip_readable(c->eax,0xd0)) {
        uint32_t result=rd32(c->eax+0xcc);
        PASS953_LOG("duel_choice ms=%u npc=%d idle=%u lock=%u act=%08x result=%08x",
            rd32(GVA(0x01B035B4u)),actor==npc,idle,lock,rd32(c->eax),
            result && fold_trip_readable(result,4) ? rd32(result) : 0);
    }
}

/* IV passes multiple candidate contacts for a single strike. A call alone
 * is not a hit. Keep the two history flags, then measure health separately. */
#if defined(GTA4_MAC_CITY) && defined(GTA4_MAC_VISUAL)
static int fold_shelter_tag(uint32_t body, unsigned part, int *group, int *bone,
                            uint32_t *fragment);
#endif
void __real_L_01665A30(CPU *c);
void __wrap_L_01665A30(CPU *c) {
    uint32_t npc=__atomic_load_n(&duel_participants[1],__ATOMIC_ACQUIRE);
    if (npc) {
        const uint32_t player=__atomic_load_n(&duel_participants[0],__ATOMIC_ACQUIRE);
        const uint32_t sp=STACK_BASE(c)+c->esp, actor=rd32(sp+4), target=rd32(sp+8), hit=rd32(sp+12);
        if (((actor==player && target==npc) || (actor==npc && target==player)) &&
            fold_trip_readable(hit,0x54)) {
            /* The same child number can denote different surfaces. Keep the
             * material, witness point and normal used by this IV contact.
             * Only resolve a bone on the target's own live fragment. */
            unsigned part=rd16(hit+0x52);
            int same=0, tag=-1;
#if defined(GTA4_MAC_CITY) && defined(GTA4_MAC_VISUAL)
            uint32_t body=fold_trip_readable(target,0x7b8) ? rd32(target+0x7b4) : 0;
            if (body && body==rd32(hit) && fold_trip_readable(body,0x70) && rd32(body+12)==target) {
                int group,bone;
                uint32_t fragment;
                same=1;
                if (rd32(body+0x64)) tag=fold_shelter_tag(body,part,&group,&bone,&fragment);
            }
#endif
            PASS953_LOG("duel_contact ms=%u npc=%d part=%u known=%u paired=%u mat=%u same_body=%d tag=%d "
                        "point=%.4f,%.4f,%.4f normal=%.4f,%.4f,%.4f",
                rd32(GVA(0x01B035B4u)),actor==npc,part,(unsigned)rd8(sp+16),(unsigned)rd8(sp+20),
                (unsigned)rd8(hit+0x48),same,tag,rdf32(hit+16),rdf32(hit+20),rdf32(hit+24),
                rdf32(hit+32),rdf32(hit+36),rdf32(hit+40));
        }
    }
    __real_L_01665A30(c);
}

static void duel_release_input(void) {
    if (duel.pad) {
        if (duel.release) gta4_input_inject_pad_button(0,duel.button,0);
        gta4_input_inject_pad_axis(0,4,0);
        duel.release=0;
        duel.pad=0;
    }
}

static void fold_visual_melee_reset(void) {
    __atomic_store_n(&duel_participants[1],0,__ATOMIC_RELEASE);
#ifdef GTA4_MAC_CITY
    __atomic_store_n(&duel_receive_npc,0,__ATOMIC_RELEASE);
    __atomic_store_n(&duel_trade,0,__ATOMIC_RELEASE);
    if (duel.arm_frames) gta4_stride_probe_arm(0,0);
    if (duel.sleeve) gta4_stride_sleeve(0,0);
    if (duel.guard_motion) gta4_stride_guard(0,0,0,0);
#endif
    duel_release_input();
    duel=(struct fold_duel_state){0};
}

static uint32_t duel_object(uint32_t ped) {
    return pass953_object(rd32(GVA(0x02246F1Cu)),ped);
}

static int duel_owns(struct fold_drive_call *d) {
    return duel.object && duel_object(duel.npc)==duel.object && FD(DOES_CHAR_EXIST,duel.npc) &&
           fold_drive_out(d,FD_GET_CHAR_MODEL,duel.npc)==duel.model;
}

static void fold_visual_melee_release(struct fold_drive_call *d) {
    if (duel_owns(d)) {
        wr32(d->ctx+96,duel.npc);
        FD(DELETE_CHAR,d->ctx+96);
    }
    if (duel.weapon && !FD0(GET_MISSION_FLAG) && FD(DOES_CHAR_EXIST,fd_state.ped) &&
        !FD(IS_CHAR_DEAD,fd_state.ped)) FD(SET_CURRENT_CHAR_WEAPON,fd_state.ped,duel.weapon,1);
    if (duel.model) FD(MARK_MODEL_AS_NO_LONGER_NEEDED,duel.model);
    fold_visual_melee_reset();
}

/* Read a result name from IV's live task list, independently of the
 * animation player and damage. Bound the walk, including corrupt cycles. */
static uint32_t duel_result(uint32_t ptr) {
    if (!ptr || !fold_trip_readable(ptr,0x228)) return 0;
    uint32_t ai=rd32(ptr+0x224);
    if (!ai || !fold_trip_readable(ai,0x2e4)) return 0;
    uint32_t node=rd32(ai+0x2e0);
    for (unsigned i=0;i<32 && node && fold_trip_readable(node,0x20);++i) {
        if (rd32(node+4)==0x1b1) return rd32(node+0x1c);
        node=rd32(node+0xc);
    }
    return 0;
}

#ifdef GTA4_MAC_CITY
/* The CE mixer consumes the pending task at 0166581A, before the tick
 * observed below. Setting just the incoming track later would discard
 * the old pose in one tick. Leave every other duel on the original path. */
void __real_L_01665730(CPU *c);
void __wrap_L_01665730(CPU *c) {
    uint32_t npc=__atomic_load_n(&duel_receive_npc,__ATOMIC_ACQUIRE);
    uint64_t edge=__atomic_load_n(&duel_trade,__ATOMIC_ACQUIRE);
    uint32_t target=__atomic_load_n(&duel_participants[1],__ATOMIC_ACQUIRE);
    if (target && (npc==target || edge)) {
        uint32_t player=__atomic_load_n(&duel_participants[0],__ATOMIC_ACQUIRE);
        uint32_t task=c->ecx, actor=rd32(STACK_BASE(c)+c->esp+4);
        if ((actor==player || actor==target) && player && task && fold_trip_readable(task,0x50)) {
            uint32_t result=rd32(task+0x14);
            uint32_t key=result && fold_trip_readable(result,4) ? rd32(result) : 0;
            if (key==0x320c2c27u && npc==target) {
                uint32_t action=duel_result(actor==npc ? player : npc);
                int changed=actor==npc ? gta4_stride_jab_target(player,actor,task,npc,action) :
                                         gta4_stride_receive_start(player,actor,task,npc,action);
                PASS953_LOG("duel_receive ms=%u other=%08x changed=%d rate=%.2f site=start npc=%d",
                            rd32(GVA(0x01B035B4u)),action,changed,rdf32(task+0x4c),actor==npc);
            } else if (edge && key) {
                uint32_t now=rd32(GVA(0x01B035B4u)), sample=(uint32_t)(edge>>32);
                if (now-sample<=100) {
                    int changed=gta4_stride_trade_start(player,actor,task,target,(uint32_t)edge);
                    PASS953_LOG("duel_trade ms=%u hit=%u npc=%d result=%08x changed=%d rate=%.2f",
                                now,sample,actor==target,key,changed,rdf32(task+0x4c));
                }
            }
        }
    }
    __real_L_01665730(c);
}
#endif

/* Observe the action task in IV's own update of paired damage. The public
 * task list above contains only a summary. Do not treat it as the live
 * clip owner or infer that a marker by itself caused damage. */
void __real_L_01664590(CPU *c);
void __wrap_L_01664590(CPU *c) {
    const uint32_t npc=__atomic_load_n(&duel_participants[1],__ATOMIC_ACQUIRE);
    if (!npc) { __real_L_01664590(c); return; }
    const uint32_t player=__atomic_load_n(&duel_participants[0],__ATOMIC_ACQUIRE);
    const uint32_t task=c->ecx, actor=rd32(STACK_BASE(c)+c->esp+4);
    if ((actor!=npc && actor!=player) || !task || !fold_trip_readable(task,0x5d)) {
        __real_L_01664590(c);
        return;
    }
    const uint32_t result=rd32(task+0x14), clip=rd32(task+0x24);
    const uint32_t id=result && fold_trip_readable(result,4) ? rd32(result) : 0;
    const unsigned before=rd8(task+0x5c)>>7;
    const uint32_t ms=rd32(GVA(0x01B035B4u));
    const int live=clip && fold_trip_readable(clip,0x78) && rd16(clip+0x44)==1 && rd32(clip+0x40);
    const uint32_t events=live ? rd32(clip+0x74) : 0;
    const float t=live ? rdf32(clip+0x4c) : -1.f, w=live ? rdf32(clip+0x58) : 0.f;
    __real_L_01664590(c);
    PASS953_LOG("duel_clip ms=%u npc=%d result=%08x phase=%.5f weight=%.5f events=%08x applied=%u,%u",
                ms,actor==npc,id,t,w,events,before,(unsigned)(rd8(task+0x5c)>>7));
}

/* Use the selector's own read-only pad lookup. Script press time, CPad
 * sample time and the first accepted move can be three different ticks. */
void L_013BB350(CPU *c);
static void duel_input(struct fold_drive_call *d, uint32_t ms, uint32_t player) {
    if (!player || d->failed) return;
    CPU *c=d->cpu;
    c->ecx=player;
    c->esp=d->ctx;
    push32(c,0x0EFFFFFEu);
    L_013BB350(c);
    if (c->esp!=d->ctx) {fold_drive_fail("duel-pad");return;}
    uint32_t pad=c->eax;
    if (pad!=GVA(0x01B0E700u) && pad!=GVA(0x01B15C08u)) return;
    static const unsigned bindings[]={59,60,63};
    for (unsigned i=0;i<3;i++) {
        uint32_t control=pad+0x2698+16*bindings[i];
        unsigned head=rd8(control+8), invert=rd8(control+4);
        uint32_t ring=rd32(control+12);
        if (head>=64 || !fold_trip_readable(ring,64*8)) continue;
        uint32_t prev=ring+8*((head+63)&63), cur=ring+8*head;
        if ((rd8(prev)^invert)<128 && (rd8(cur)^invert)>=128)
            PASS953_LOG("duel_press ms=%u control=%u before=%u press=%u",ms,bindings[i],
                        rd32(prev+4),rd32(cur+4));
        if (duel.transfer && bindings[i]==63 && (rd8(prev)^invert)>=128 && (rd8(cur)^invert)<128)
            PASS953_LOG("duel_up ms=%u control=63 before=%u up=%u",ms,rd32(prev+4),rd32(cur+4));
    }
}

/* Like the route check, take the staged vector from the native context.
 * The two forearm segments run from forearm origin to hand origin. */
static void duel_pose(struct fold_drive_call *d, uint32_t ms) {
    static const unsigned tags[]={0x4b5,0x4c2,0x4c3,0x4c9,0x4d0,0x4c3,0x4d0};
    float p[7][3];
    const uint32_t out=d->ctx+96;
    for (unsigned i=0;i<7;++i) {
        memset(GTA4_PTR(out),0,12);
        FD(GET_PED_BONE_POSITION,i<5 ? duel.npc : fd_state.ped,tags[i],0,0,0,out);
        if (d->failed || rd32(d->ctx+12)!=1 || rd32(d->ctx+16)!=out) return;
        memcpy(p[i],GTA4_PTR(d->ctx+32),12);
        if (!(fold_drive_distance(p[i],fd_state.pos)<9.f)) return;
    }
#define DUEL_POINT(i) p[i][0],p[i][1],p[i][2]
    PASS953_LOG("duel_pose ms=%u head=%.4f,%.4f,%.4f left=%.4f,%.4f,%.4f,%.4f,%.4f,%.4f "
                "right=%.4f,%.4f,%.4f,%.4f,%.4f,%.4f fists=%.4f,%.4f,%.4f,%.4f,%.4f,%.4f",
                ms,DUEL_POINT(0),DUEL_POINT(1),DUEL_POINT(2),DUEL_POINT(3),DUEL_POINT(4),
                DUEL_POINT(5),DUEL_POINT(6));
#undef DUEL_POINT
    /* A bone centre is not a contact point. Check the road below each
     * centre independently, only near the two observed KO handovers. */
    if (duel.fallen && ms-duel.fallen>=2200 && ms-duel.fallen<=4350) {
        struct fold_survey_site floor[5];
        for (unsigned i=0;i<5;i++) {
            const float x=p[i][0], y=p[i][1], z=p[i][2];
            if (!survey_ray(d,x,y,z+.6f,x,y,z-1.6f,&floor[i])) return;
        }
        PASS953_LOG("duel_floor ms=%u z=%.4f,%.4f,%.4f,%.4f,%.4f mat=%u,%u,%u,%u,%u",
            ms,floor[0].z,floor[1].z,floor[2].z,floor[3].z,floor[4].z,
            floor[0].material,floor[1].material,floor[2].material,floor[3].material,floor[4].material);
    }
}

static void duel_press(uint32_t ms, unsigned key) {
    duel.button=key ^ !!gta4_input_get_effective_swap();
    gta4_input_inject_pad_button(0,duel.button,1);
    duel.release=ms+(key ? 100 : 1);
    PASS953_LOG("duel_key ms=%u key=%u",ms,key);
}

/* Tap A once, either immediately or after 160 ms of the same wind-up.
 * The player still has to get an actual dodge before trying a reply. */
static void duel_counter(uint32_t ms, uint32_t player, uint32_t npc, int ready) {
    uint32_t old=duel.last;
    duel.last=npc;
    if (npc!=old || player || !ready || duel.release) duel.react=0;
    int dodge=player==0x08244132u || (!duel.opening_left && player==0x4B84D107u);
    int blocked=player==0x2A8B556Eu || player==0x167CD08Fu;
    if (duel.transfer && duel.release && !duel.presses) {
        /* Hold A through a real block. Ask for exactly one change on the
         * same poll. Only the subsequent CPad edges can confirm it. */
        if (!ready || dodge || (!blocked && duel.answer)) {
            gta4_input_inject_pad_button(0,duel.button,0);
            duel.release=duel.answer=0;
        } else if (blocked) {
            if (!duel.answer) duel.answer=ms+125;
            if (ms>=duel.answer) {
                gta4_input_inject_pad_button(0,duel.button,0);
                duel_press(ms,duel.transfer);
                duel.presses=1;
            }
        }
        return;
    }
    if (duel.transfer && (duel.presses || blocked)) return;
    int answer=duel.reply ? blocked : dodge;
    /* Recording only. Try IV's own second press during a hook recoil.
     * The next dodge still alternates B/Y as in read-jab. */
    unsigned follow=duel.chain ? (player==0x695F51E9u ? 3u : player==0x13A035F9u ? 1u : 0u) : 0u;
    if (!ready || !(answer || follow)) duel.answer=0;
    if (!ready || duel.release) return;
    if (answer || follow) {
        /* In the block drill, tap once while the arms are still recoiling.
         * Never force the response, or repeat it after recovery. */
        if (!duel.answer) duel.answer=ms+((duel.reply || follow) ? 125u : 550u);
        if (ms>=duel.answer) {
            duel_press(ms,follow ? follow : (duel.presses++ & 1) ? 3 : 1);
            duel.answer=UINT32_MAX;
        }
    } else if (!player) {
        /* read-left waits for a jab even before the first reply.
         * Other attacks may land. Never steer the NPC. */
        if (duel.jab && (duel.opening_left || duel.presses) && npc!=0xFB079A68u) return;
        if (duel.right && duel.presses && npc!=0xF8CA225Du && npc!=0x80FFEF3Eu) return;
        if (npc!=old && (npc==0xFB079A68u || npc==0xF8CA225Du ||
            npc==0xE7ED0493u || npc==0x80FFEF3Eu))
            duel.react=ms+(duel.delayed ? 160u : 0u);
        if (duel.react && ms>=duel.react) {
            duel_press(ms,0);
            if (duel.transfer) duel.release=ms+2000;
            duel.react=0;
        }
    }
}

static void fold_visual_melee_step(struct fold_drive_call *d, uint64_t now, uint32_t ms) {
    struct fold_drive_state *s=&fd_state;
    const uint32_t out=d->ctx+96, ped=s->ped;
    s->next=now;
    if (!duel.model) {
        if (!FD(IS_PLAYER_CONTROL_ON,s->id) || !FD(IS_CHAR_ON_FOOT,ped)) {
            fold_drive_fail("duel-control");return;
        }
        const char *opponent=getenv("GTA4_MAC_DUEL_OPPONENT");
        const char *name="M_M_FACTORY_01";
        uint32_t expected=0x2FB107C1u;
        if (opponent && !strcmp(opponent,"bouncer")) {
            name="M_Y_BOUNCER_01"; expected=0x95DCB0F5u;
        } else if (opponent && !strcmp(opponent,"builder")) {
            name="M_Y_CONSTRUCT_01"; expected=0xD4F6DA2Au;
        } else if (opponent && strcmp(opponent,"factory")) {
            fold_drive_fail("duel-opponent");return;
        }
        memcpy(GTA4_PTR(out),name,strlen(name)+1);
        uint32_t model=FD(GET_HASH_KEY,out);
        if (model!=expected) {fold_drive_fail("duel-model");return;}
        FD(REQUEST_MODEL,model);
        duel.model=model;
        const char *input=getenv("GTA4_MAC_DUEL_INPUT");
        duel.play=input && !strcmp(input,"play");
        if (duel.play && !duel.street) {fold_drive_fail("play-camera");return;}
        const char *run_in=getenv("GTA4_MAC_RUN_IN");
        if (run_in) {
            if (!duel.play || strcmp(run_in,"1")) {fold_drive_fail("run-in");return;}
            duel.run_in=1;
        }
        const char *hold=getenv("GTA4_MAC_HOLD_LOCK");
        if (hold) {
            if (!duel.street || duel.play || strcmp(hold,"1")) {fold_drive_fail("hold-input");return;}
            duel.hold_lock=1;
        }
#ifdef GTA4_MAC_CITY
        const char *sleeve=getenv("GTA4_MAC_SLEEVE");
        if (sleeve) {
            if (!duel.street || strcmp(sleeve,"1")) {fold_drive_fail("sleeve-input");return;}
            duel.sleeve=1;
        }
        const char *frames=getenv("GTA4_MAC_ARM_FRAMES");
        if (frames) {
            if (!duel.street || duel.play || strcmp(frames,"1")) {fold_drive_fail("arm-input");return;}
            duel.arm_frames=1;
        }
#endif
        const char *guard=getenv("GTA4_MAC_GUARD_MOTION");
        if (guard) {
#ifdef GTA4_MAC_CITY
            if (!duel.street || !*guard || strlen(guard)>3 ||
                strspn(guard,"0123456789")!=strlen(guard) || *guard=='0' || atoi(guard)>255) {
                fold_drive_fail("guard-motion");return;
            }
            duel.guard_motion=atoi(guard);
#else
            fold_drive_fail("guard-host");return;
#endif
        }
        duel.opening_left=input && !strcmp(input,"read-left");
        duel.chain=input && !strcmp(input,"read-chain");
        duel.jab=duel.chain || duel.opening_left || (input && !strcmp(input,"read-jab"));
        duel.right=input && !strcmp(input,"read-right");
        duel.delayed=duel.jab || duel.right || (input && !strcmp(input,"read"));
        duel.transfer=input && !strcmp(input,"release") ? 1 :
                      input && !strcmp(input,"release-y") ? 3 : 0;
        duel.reply=duel.transfer || (input && !strcmp(input,"reply"));
        duel.exchange=input && !strcmp(input,"exchange");
        duel.feint=duel.exchange || (input && !strcmp(input,"feint"));
        duel.counter=duel.delayed || duel.reply || (input && !strcmp(input,"counter"));
        duel.early=input && !strcmp(input,"early");
        /* Turn the existing camera away from the car gate. Allow the
         * root camera to settle before tracking the two actors. */
        fold_drive_position(d,0);
        if (s->error) return;
        if (!duel.street) {
            const float eye[]={s->pos[0]-2.85f,s->pos[1]-2.75f,s->pos[2]+.85f};
            pass953_aim(d,pass953.cam,eye,s->pos[0],s->pos[1]+.65f,s->pos[2]+.1f);
        }
        s->next=now+400;
        s->deadline=now+60000;
        return;
    }
    fold_drive_position(d,0);
    if (s->error) return;
    if (!duel.npc) {
        if (!FD(HAS_MODEL_LOADED,duel.model)) return;
        /* Stay outside the player's own occupancy envelope. Let IV set
         * the fighting distance on approach instead of forcing a pose. */
        const float gap=duel.run_in ? 5.2f : 2.2f;
        float x=s->pos[0]-(duel.across ? gap : 0.f);
        float y=s->pos[1]+(duel.across ? 0.f : gap), z=s->pos[2];
        if (!fold_drive_vacant(d,x,y,z-.5f,.32f,.32f)) {
            if (ms-pass953.since>4000) fold_drive_fail("duel-occupied");
            return;
        }
        wr32(out,0);
        FD(CREATE_CHAR,4,duel.model,FD_F(x),FD_F(y),FD_F(z),out,1);
        duel.npc=rd32(out);
        duel.object=duel_object(duel.npc);
        if (!duel.npc || !duel_owns(d)) {fold_drive_fail("duel-spawn");return;}
        FD(REMOVE_ALL_CHAR_WEAPONS,duel.npc);
        duel.weapon=fold_drive_out(d,FD_GET_CURRENT_CHAR_WEAPON,ped);
        if (duel.weapon) FD(SET_CURRENT_CHAR_WEAPON,ped,0,1);
        FD(SET_CHAR_HEADING,ped,FD_F(duel.across ? 90.f : 0.f));
        FD(SET_CHAR_HEADING,duel.npc,FD_F(duel.across ? 270.f : 180.f));
        duel.born=ms;
        PASS953_LOG("duel_spawn ms=%u rules=%u model=%08x street=%d across=%d hold=%d guard=%d run_in=%d sleeve=%d",
                    ms,(unsigned)rd16(GVA(0x020AC9C4u)),duel.model,duel.street,duel.across,
                    duel.hold_lock,duel.guard_motion,duel.run_in,duel.sleeve);
        return;
    }
    uint32_t npc=duel.npc;
    if (!duel_owns(d)) {
#ifdef GTA4_MAC_CITY
        if (duel.sleeve) gta4_stride_sleeve(0,0);
#endif
        fold_drive_fail("duel-lost");return;
    }
#ifdef GTA4_MAC_CITY
    /* The bad draw can precede both the damage and the ragdoll flag.
     * Select only this verified opponent, including during recovery. */
    if (duel.sleeve) gta4_stride_sleeve(duel.object,ms);
#endif
    const int dead=!!FD(IS_CHAR_DEAD,npc);
    if (!duel.start) {
        if (dead) {fold_drive_fail("duel-lost");return;}
        if (ms-duel.born<350 || FD(IS_CHAR_WAITING_FOR_WORLD_COLLISION,npc)) return;
        if (fold_drive_out(d,FD_GET_CURRENT_CHAR_WEAPON,ped) ||
            fold_drive_out(d,FD_GET_CURRENT_CHAR_WEAPON,npc)) {fold_drive_fail("duel-weapon");return;}
        __atomic_store_n(&duel_participants[0],duel_object(ped),__ATOMIC_RELEASE);
        __atomic_store_n(&duel_participants[1],duel.object,__ATOMIC_RELEASE);
        FD(TASK_COMBAT,npc,ped);
        duel.start=ms;
        if (duel.play) {
            PASS953_LOG("duel_play ms=%u",ms);
        } else {
            duel.pad=1;
            duel.next=ms+550;
            gta4_input_inject_pad_axis(0,4,1.f);
        }
    }
    if (duel.release && ms>=duel.release) {
        gta4_input_inject_pad_button(0,duel.button,0);
        duel.release=0;
    }
    int lock=!dead && FD(IS_PLAYER_TARGETTING_CHAR,s->id,npc);
    int a=!!FD(IS_CHAR_IN_MELEE_COMBAT,ped), b=!dead && FD(IS_CHAR_IN_MELEE_COMBAT,npc);
    unsigned h=fold_drive_out(d,FD_GET_CHAR_HEALTH,ped),k=fold_drive_out(d,FD_GET_CHAR_HEALTH,npc);
    FD(GET_CHAR_COORDINATES,npc,out,out+4,out+8);
    float pos[3]={rdf32(out),rdf32(out+4),rdf32(out+8)};
    float distance=fold_drive_distance(pos,s->pos);
    if (duel.play && distance>=6.f) {s->complete=1;return;}
    if (!(distance<6.f)) {fold_drive_fail("duel-distance");return;}
    /* Track both fighters up to the hit. Leave the scripted camera at
     * that point while IV changes the reference position of the body. */
    if (!duel.fallen && !duel.street) {
        const float x=(pos[0]+s->pos[0])*.5f, y=(pos[1]+s->pos[1])*.5f, z=(pos[2]+s->pos[2])*.5f;
        const float eye[]={x-2.85f,y-3.40f,z+.85f};
        pass953_aim(d,pass953.cam,eye,x,y,z+.10f);
        if (s->error) return;
    }
    memcpy(GTA4_PTR(out),"MELEE_UNARMED_BASE",sizeof "MELEE_UNARMED_BASE");
    memcpy(GTA4_PTR(out+20),"Block",sizeof "Block");
    int block=!dead && FD(IS_CHAR_PLAYING_ANIM,npc,out,out+20);
    uint32_t own=duel_result(duel_object(ped)), other=duel_result(duel.object);
#ifdef GTA4_MAC_CITY
    /* A sleeve can separate for one draw even if the target stays up.
     * Keep observing after the action clears, through the low-health exit
     * and the first recovery. No tracking in hands-on or ordinary clips. */
    if (duel.arm_frames) {
        int observe=!dead && k && (own || k<=140);
        gta4_stride_probe_arm(observe ? duel.object : 0,ms);
        if (observe) {
            int down=!!FD(IS_PED_RAGDOLL,npc);
            PASS953_LOG("duel_body ms=%u ragdoll=%d",ms,down);
        }
    }
    if (duel.guard_motion) {
        /* Use only the first unarmed approach. A reaction also ends it,
         * including a hit the player takes without locking on. */
        if (own) duel.entered=1;
        int approach=(duel.guard_motion & GTA4_GUARD_ENTRY) && !duel.entered;
        int engaged=lock && a && b && distance<3.f;
        uint32_t first=(duel.guard_motion & DUEL_FIRST) && b && distance<3.f && h>99 && k>99 ?
                       gta4_stride_entry_hit(own,other,a,lock) : 0;
        int safe=(approach || engaged || first) && h && k && !dead && !duel.fallen &&
                 !FD0(GET_MISSION_FLAG) && FD(IS_PLAYER_CONTROL_ON,s->id) &&
                 FD(IS_CHAR_ON_FOOT,ped) && !FD(IS_PED_RAGDOLL,ped) && !FD(IS_PED_RAGDOLL,npc) &&
                 !fold_drive_out(d,FD_GET_CURRENT_CHAR_WEAPON,ped) &&
                 !fold_drive_out(d,FD_GET_CURRENT_CHAR_WEAPON,npc);
        uint32_t player=duel_object(ped);
        int live=(approach || engaged) && safe;
        if (!safe || d->failed || !player || !duel.object) first=0;
        if (duel.guard_motion & GTA4_GUARD_RECEIVE)
            __atomic_store_n(&duel_receive_npc,live && !d->failed && !approach ?
                             duel.object : 0,__ATOMIC_RELEASE);
        if (duel.guard_motion & DUEL_EDGES) {
            int ready=live && !d->failed && !approach && player && duel.object;
            uint32_t pair=first;
            if (!first && ready && duel.health_ms && ms>duel.health_ms && ms-duel.health_ms<=100 &&
                player==duel.previous_player && duel.object==duel.previous_target) {
                if (k<duel.previous_k && h==duel.previous_h && (duel.guard_motion & DUEL_COMBO))
                    pair=gta4_stride_combo_hit(own,other,h,k,duel.previous_h,duel.previous_k);
                else if (duel.guard_motion & (k==duel.previous_k ? DUEL_INTERRUPTED : DUEL_TRADE))
                    pair=gta4_stride_trade(own,other,h,k,duel.previous_h,duel.previous_k);
            }
            duel.health_ms=ready ? ms : 0;
            duel.previous_h=h;
            duel.previous_k=k;
            duel.previous_player=player;
            duel.previous_target=duel.object;
            __atomic_store_n(&duel_trade,pair ? ((uint64_t)ms<<32)|pair : 0,__ATOMIC_RELEASE);
        }
        if (approach && live && !d->failed) gta4_stride_approach(player,ms,lock);
        else gta4_stride_guard(player,ms,own,live && !d->failed ? duel.guard_motion & ~DUEL_EDGES : 0);
        PASS953_LOG("duel_guard ms=%u live=%d applied=%u approach=%d entry=%d",
                    ms,live,gta4_stride_applied(),approach,!!first);
    }
#endif
    PASS953_LOG("duel ms=%u t=%u d=%.3f lock=%d fight=%d%d hp=%u,%u moves=%08x,%08x block=%d",
        ms,ms-duel.start,distance,lock,a,b,h,k,own,other,block);
    duel_input(d,ms,duel_object(ped));
    duel_pose(d,ms);
    /* A paired result can finish several seconds after HP reaches zero.
     * Leave IV in charge and watch for a late return to the get-up task. */
    if (duel.fallen || !k || dead) {
        if (!duel.fallen) {
            duel.fallen=ms;
            /* Compare letting go with a player who keeps LT down. IV
             * still chooses the target, camera, cut and blend. */
            if (!duel.hold_lock) duel_release_input();
        }
        if (duel.street) {
            uint32_t owner=duel_object(ped);
            int same=owner && fold_trip_readable(owner,0x39c) && rd32(owner+0x398)==duel.object;
            PASS953_LOG("duel_target ms=%u same=%d held=%d",ms,same,duel.pad);
        }
        int down=!!FD(IS_PED_RAGDOLL,npc);
        int rising=!!FD(IS_CHAR_GETTING_UP,npc);
        PASS953_LOG("duel_fall ms=%u t=%u dead=%d ragdoll=%d rising=%d z=%.4f",
                    ms,ms-duel.fallen,dead,down,rising,pos[2]);
        if (ms-duel.fallen>=5500 || h<=55) s->complete=1;
        return;
    }
    /* A real player chooses when to lock on, attack and disengage. No
     * correction to their input is allowed in this path. */
    if (duel.play) {
        if (h<=55 || ms-duel.start>=45000) s->complete=1;
        return;
    }
    /* A head hit can leave a living opponent below 100 HP and out
     * of melee. Watch IV's response without sending a follow-up at
     * the floor. This is a recording cue, not a verdict on a KO. */
    if ((duel.exchange || duel.opening_left || duel.chain) && (duel.watch || (!b && k<100))) {
        if (!duel.watch) {
            duel.watch=ms;
            if (!duel.hold_lock) duel_release_input();
            PASS953_LOG("duel_watch ms=%u held=%d",ms,duel.pad);
        }
        if (ms-duel.watch>=5500 || h<=55) s->complete=1;
        return;
    }
    /* Stop sending inputs at the deadline. The receiver can still be
     * in KO B before its damage marker (left clip lasts about 6.6 s). */
    const unsigned limit=duel.exchange ? 28000u : (duel.jab || duel.right) ? 22000u :
                         duel.delayed ? 16000u : 12000u;
    if (h<=55 || k<=45 || ms-duel.start>=limit) {
        int pending=(duel.delayed || duel.exchange) && (other==0x62223371u || other==0x0EF75F3Du);
        if (h<=55 || k<=45 || !pending || ms-duel.start>=limit+7000u) s->complete=1;
        return;
    }
    if (duel.counter) {
        duel_counter(ms,own,other,lock && FD(IS_PLAYER_CONTROL_ON,s->id));
    } else {
        /* Let the actual block reaction open a manual punch, then return
         * to active fighting. No artificial hits or scripted opponent. */
        if (duel.exchange && ms-duel.start>5200) {
            int ready=lock && FD(IS_PLAYER_CONTROL_ON,s->id);
            if (duel.feint) {
                duel.feint=0; duel.last=duel.react=duel.answer=0;
                duel.delayed=1; duel.next=ms+1600;
            }
            duel.reply=own==0x2A8B556Eu || own==0x167CD08Fu;
            duel_counter(ms,own,other,ready);
            if (ready && !own && !other && !duel.release && distance<=1.55f && ms>=duel.next) {
                duel_press(ms,(duel.presses++ & 1) ? 3 : 1);
                duel.next=ms+1150;
            }
            return;
        }
        /* One tap while starting a jab/cross. Only input changes here.
         * The action table and the game decide whether to take the branch. */
        if (duel.feint && own!=duel.last) {
            duel.last=own;
            duel.react=(own==0xC43CA0E8u || own==0x9C896FEFu) ? ms+45 : 0;
        }
        if (duel.react && ms>=duel.react && !duel.release) {
            duel.react=0;
            if (lock && FD(IS_PLAYER_CONTROL_ON,s->id)) duel_press(ms,0);
        } else if (ms>=duel.next && (duel.early || distance<=1.55f) &&
                   lock && FD(IS_PLAYER_CONTROL_ON,s->id)) {
            duel_press(ms,(duel.presses++ & 1) ? 3 : 1);
            duel.next=ms+1050;
        }
    }
}
