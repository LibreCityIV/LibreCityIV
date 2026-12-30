#pragma once
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Optional Mac CE trial, linked with the L_00DE93E0 wrapper.
 * One game-thread call per tick. Supply the guest CPed, game time in ms
 * and selected effects during free movement on foot with no weapon.
 * Pass flags=0 at scene exit or whenever another task takes over. */
enum {
    /* CURB + TURN also carries uphill running effort into the shoulders. */
    GTA4_STRIDE_STOP = 1, GTA4_STRIDE_CURB = 2, GTA4_STRIDE_TURN = 4,
    GTA4_STRIDE_BREATH = 8,
    GTA4_STRIDE_ARMS = 16  /* Running start and STOP with empty hands. */
};
void gta4_stride_sample(uint32_t ped, uint32_t ms, int flags);

/* Instead of sample during a free, unarmed approach. Pass the current
 * IS_PLAYER_TARGETTING_CHAR for the opponent. Switch to guard (or clear)
 * on the player's first action, including a hit without a target. */
void gta4_stride_approach(uint32_t ped, uint32_t ms, int lock);

#if defined(GTA4_MAC_CITY) && defined(GTA4_MAC_DUEL_PROBE)
/* Optional observation during a short hook and its recoil. Supply the
 * target CPed each tick, zero outside that move and at scene exit. */
void gta4_stride_probe_arm(uint32_t ped, uint32_t ms);

/* Independent, opt-in render repair. Supply the target before the hit,
 * every tick through recovery. Pass (0,0) on disable or scene exit. */
void gta4_stride_sleeve(uint32_t ped, uint32_t ms);
#endif

/* Instead of the walking sample, for one seated occupant of a forward
 * moving car. Pass the current GET_CAR_SPEED (m/s). Disable at exit,
 * crash, aiming, ragdoll or any loss of IS_CHAR_SITTING_IN_CAR. */
enum { GTA4_SEAT_ACCEL = 1, GTA4_SEAT_BUMP = 2 };
void gta4_stride_seated(uint32_t ped, uint32_t ms, float speed, int flags);

/* Instead of the walking sample, once per tick during unarmed melee.
 * Pass the player's current task result, including zero, never the
 * selector's candidate. Disable on loss of control or exit. */
enum {
    GTA4_GUARD_IMPACT = 1, GTA4_GUARD_SLIP = 2,
    GTA4_GUARD_ENTRY = 4,  /* Brake and prepare the arm for an opening punch or high block. */
    GTA4_GUARD_RECEIVE = 8 /* Separate live task call below. */
};
void gta4_stride_guard(uint32_t ped, uint32_t ms, uint32_t result, int flags);

/* Choose one site per unarmed duel comparison. The existing L_01664590
 * site edits the incoming clip. Before L_01665730, actor at sp+4 and
 * task in ecx, the mixer can still set both rates. Return one on edit. */
int gta4_stride_receive(uint32_t player, uint32_t actor, uint32_t result,
                        uint32_t clip, uint32_t opponent_result);
int gta4_stride_receive_start(uint32_t player, uint32_t actor, uint32_t task,
                              uint32_t opponent, uint32_t opponent_result);
/* Optional reverse direction at the early site. Only for the live,
 * unarmed opponent of the player. Supply the player's current result. */
int gta4_stride_jab_target(uint32_t player, uint32_t actor, uint32_t task,
                           uint32_t opponent, uint32_t player_result);

/* Optional exchanges. Compare consecutive live unarmed samples of the
 * same pair, including hits taken only by the player. Pass the opaque
 * result to trade_start on the next tick at 01665730 for either actor.
 * Clear it on exit, a gap or a change of target. */
uint32_t gta4_stride_trade(uint32_t own, uint32_t other, unsigned h, unsigned k,
                           unsigned previous_h, unsigned previous_k);
/* Optional opponent-only interruption. Same live pair and timing as
 * trade. Pass the nonzero token to trade_start on the next tick. */
uint32_t gta4_stride_body_hit(uint32_t own, uint32_t other, unsigned h, unsigned k,
                              unsigned previous_h, unsigned previous_k);
/* Independent, same protocol. A standing MotionCover opponent blocks a
 * straight. Leave the player's block and IV's stock cover untouched. */
uint32_t gta4_stride_cover_hit(uint32_t own, uint32_t other, unsigned h, unsigned k,
                               unsigned previous_h, unsigned previous_k);
/* Right uppercut during the opponent's left hook reaction. Reuse the
 * existing mixer handoff, independently of hits received by the player. */
uint32_t gta4_stride_combo_hit(uint32_t own, uint32_t other, unsigned h, unsigned k,
                               unsigned previous_h, unsigned previous_k);
/* Separate opt-in for hits before combat and the interrupted low right.
 * Sample while the same nearby unarmed opponent is fighting. Pass the
 * player's melee and target flags. Use trade_start only on the next tick. */
uint32_t gta4_stride_entry_hit(uint32_t own, uint32_t other, int fighting, int lock);
int gta4_stride_trade_start(uint32_t player, uint32_t actor, uint32_t task,
                            uint32_t opponent, uint32_t trade);

/* Count changed render palettes, not stops or simulation ticks. */
unsigned gta4_stride_applied(void);

#ifdef __cplusplus
}
#endif
