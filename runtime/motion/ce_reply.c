#include "ce_reply.h"
#include "../core/cpu.h"

/* Identify the generated action, not the shared hook result or a row index. */
static unsigned reply_binding(uint32_t action) {
    unsigned command;
    switch (rd32(action)) {
    case 0xB2F3E598u: command = 1; break; /* MotionReplyR */
    case 0x4C1317D8u: command = 2; break; /* MotionReplyL */
    default: return 0;
    }
    const uint32_t attack = action + 0x48, block = action + 0x60;
    if (rd32(action + 12) != 1 || rd32(action + 0x38) != 0xE2E6A20Du ||
        rd32(action + 0x3c) != 0x3B8F078Au || rd32(action + 0x44) != 1 ||
        rd8(attack) != 1 || rd32(attack + 4) != command || rd32(attack + 8) != 5 ||
        rd8(block) != 1 || rd32(block + 4) != 6 || rd32(block + 8) != 2 ||
        rd32(attack + 20) != 0x3E4CCCCDu || rd32(block + 20) != 0x3E4CCCCDu ||
        rd32(action + 0xc8) != (command == 1 ? 0x31F6BFEDu : 0x72F4AC31u))
        return 0;
    return 58 + command;
}

static int same_sample(uint32_t return_pc, uint32_t term, uint32_t pad, int adaptive) {
    /* Second term of AND/OR. The AND above requires a successful first term.
     * Exclude the separate 197 ms experiment and the ordinary dodge path. */
    if (return_pc != GVA(0x0172FC06u) || term < 0x60 ||
        (pad != GVA(0x01B0E700u) && pad != GVA(0x01B15C08u)))
        return 0;
    const unsigned binding = reply_binding(term - 0x60);
    if (!binding) return 0;
    const uint32_t strike = pad + 0x2698 + 16 * binding, guard = pad + 0x2698 + 16 * 63;
    unsigned s = rd8(strike + 8), g = rd8(guard + 8);
    const uint32_t sr = rd32(strike + 12), gr = rd32(guard + 12);
    if (s >= 64 || g >= 64 || !sr || !gr) return 0;

    const uint32_t now = rd32(sr + 8 * s + 4);
    uint32_t newer = 0, prior = 0;
    int down = 0, pressed = 0;
    for (unsigned i = 0; i < 64; ++i) {
        const uint32_t t = rd32(sr + 8 * s + 4);
        if (!t || t != rd32(gr + 8 * g + 4) || (i && t >= newer) || now - t > 200)
            return 0;
        if (i == 1) prior = t;
        const int punch = (rd8(sr + 8 * s) ^ rd8(strike + 4)) >= 128;
        const int cover = (rd8(gr + 8 * g) ^ rd8(guard + 4)) >= 128;
        if (down && !punch) {
            if (!adaptive) {
                /* Original trial. Keep the interval from the press itself. */
                const unsigned gap = newer - t;
                const unsigned gate = 200 - (gap < 33 ? gap : 33);
                return cover && prior - t < gate && now - t >= gate;
            }
            pressed = 1;
        }
        /* Walk back to the last held guard. It must precede the punch
         * edge, so releasing on the punch is fine, re-guarding is not.
         * Let CE's recoil window decide the first usable tick. */
        if (cover) {
            if (!pressed || i == 63) return 0;
            const uint32_t older = rd32(sr + 8 * ((s + 63) & 63) + 4);
            return older && older < t && older == rd32(gr + 8 * ((g + 63) & 63) + 4);
        }
        /* Don't attribute two taps to the same guard release. */
        if (pressed && punch) return 0;
        down = punch;
        newer = t;
        s = (s + 63) & 63;
        g = (g + 63) & 63;
    }
    return 0;
}

int gta4_reply_same_sample(uint32_t return_pc, uint32_t term, uint32_t pad) {
    return same_sample(return_pc, term, pad, 0);
}

int gta4_reply_adaptive(uint32_t return_pc, uint32_t term, uint32_t pad) {
    return same_sample(return_pc, term, pad, 1);
}
