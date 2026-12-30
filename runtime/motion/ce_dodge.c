/* CE 1.2.0.59, opt-in. Let the first pressed sample own the existing
 * 200 ms player dodge window. The caller still evaluates the opponent,
 * distance, contact phase, available animations and the winning action. */
#include "../core/cpu.h"

void __real_L_0172D6A0(CPU *c);

#ifdef GTA4_MAC_REPLY
#include "ce_reply.h"
#include "../host/fold8_trial.h"
static int adaptive;
/* Set by the dedicated Mac host before starting any game threads. */
void gta4_mac_reply_timing(int latest) { adaptive = latest; }
#else
static int player_dodge(uint32_t term) {
    const uint32_t action = term - 0x48u;
    if (rd8(term) != 1 || rd32(term + 4) != 6 || rd32(term + 8) != 5 ||
        rd32(term + 20) != 0x3E4CCCCDu || rd8(term + 24) != 0 ||
        rd32(action + 4) != 20 || rd32(action + 12) != 1 ||
        rd32(action + 0x38) != 0xE2E6A20Du || /* unarmed */
        rd32(action + 0x3C) != 0x3B8F078Au || /* Melee */
        rd32(action + 0x8C) != 1)             /* check opponent phase */
        return 0;
    /* Result names, independent of row order. Leave custom moves alone. */
    switch (rd32(action + 0xC8)) {
    case 0x4B84D107u: /* Dodge_R_Res */
    case 0x08244132u: /* Dodge_L_Res */
    case 0x0D691107u: /* Dodge_Back_Res */
    case 0xE9AA36C4u: /* Dodge_bl_Back_Res */
    case 0x229E7680u: /* Dodge_bl_R_Res */
    case 0xBA768437u: /* Dodge_Club_Back_Res */
    case 0xB21C278Fu: /* Dodge_Club_L_Res */
    case 0xCFDDB043u: /* Dodge_Club_R_Res */
    case 0x8AA12BA8u: /* Dodge_Gun_Back_Res */
    case 0x490234E4u: /* Dodge_Long_L_Res */
    case 0x9256814Cu: /* Dodge_Long_R_Res */
        return 1;
    default:
        return 0;
    }
}

static int edge_in_window(uint32_t pad, uint32_t older) {
    /* On expiry L_013D9C00 leaves the first excluded index in ECX.
     * Validate the actual pair as well. A full ring with no transition
     * can take the same exit with an unrelated register value. */
    const uint32_t control = pad + 0x2698u + 16 * 63;
    const uint32_t head = rd8(control + 8), ring = rd32(control + 12);
    if (older >= 64 || head >= 64 || head == older || !ring)
        return 0;
    const uint32_t a = ring + 8 * older;
    const uint32_t b = ring + 8 * ((older + 1) & 63);
    const uint32_t now = rd32(ring + 8 * head + 4);
    const uint32_t before = rd32(a + 4), press = rd32(b + 4);
    /* Ignore empty, discontinuous or backwards histories. */
    if (!before || press <= before || press - before > 200 ||
        now < press || now - press > 200 || now - before <= 200)
        return 0;
    const uint8_t invert = rd8(control + 4);
    return (rd8(a) ^ invert) < 128 && (rd8(b) ^ invert) >= 128;
}

#endif

void __wrap_L_0172D6A0(CPU *c) {
    const uint32_t sp = STACK_BASE(c) + c->esp;
#ifdef GTA4_MAC_REPLY
    /* Mac comparison only. Leave dodge and every successful input intact.
     * The CE function reuses its argument, save the entry values first. */
    const uint32_t caller = rd32(sp), term = c->ecx, pad = rd32(sp + 4);
    __real_L_0172D6A0(c);
    if (!(c->eax & 255) && (adaptive ? gta4_reply_adaptive(caller, term, pad)
                                  : gta4_reply_same_sample(caller, term, pad))) {
        c->eax |= 1;
        GTA4_TRIAL_LOG("duel_reply ms=%u act=%08x adaptive=%d", rd32(GVA(0x01B035B4u)),
                       rd32(term - 0x60), adaptive);
    }
#else
    if (rd32(sp) != 0x0172FBE0u) { /* first term of an AND in L_0172F9F0 */
        __real_L_0172D6A0(c);
        return;
    }
    /* The original reuses its first stack argument as scratch space. */
    const uint32_t term = c->ecx, pad = rd32(sp + 4);
    __real_L_0172D6A0(c);
    if (!(c->eax & 255) && pad && player_dodge(term) && edge_in_window(pad, c->ecx))
        c->eax |= 1; /* caller immediately tests AL */
#endif
}
