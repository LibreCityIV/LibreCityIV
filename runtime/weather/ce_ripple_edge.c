/* IV CE 1.2.0.59. Sample the collision material only for an accepted
 * puddle footstep. No collision or material access from the draw loop. */
#include "ce_ripple_edge.h"
#include "ripple_trial.h"
#include "../core/mem.h"
#include "../core/tls_seh.h"

void L_00E57C10(CPU *c);
void L_013E4510(CPU *c);

/* 01682BC0 takes the low byte of a packed material. 01682BF0 indexes
 * the array, and 013809ED reads its FX group. Verify both stock puddles
 * before relying on their indices. Material 98 is open water. */
static int puddle_table(void) {
    uint32_t m = rd32(GVA(0x02248968u));
    if (!m || rd32(m) != GVA(0x0186E9C4u) || rd16(m + 0x18) <= 97) return 0;
    uint32_t rows = rd32(m + 0x14);
    return rows && rd16(rows + 96*0x3C + 0x20) == 34 && rd16(rows + 97*0x3C + 0x20) == 34;
}

enum { ERROR = -1, OUTSIDE = 0, INSIDE = 1 };

/* Mirror the short vertical query at 0165DB48..0165DBA9. The second
 * argument is an absolute end height. The hit is a 16-byte aligned 0x60
 * byte object. Use a short segment to avoid a different floor or bridge. */
static int probe(CPU *c, uint32_t tmp, float x, float y, float z) {
    uint32_t hit = tmp + 0x10;
    c->esp = tmp;
    c->ecx = hit;
    push32(c, 0x0165DB4Du);
    L_00E57C10(c);
    if (c->esp != tmp) return ERROR;
    wrf32(tmp, x);
    wrf32(tmp + 4, y);
    wrf32(tmp + 8, z + 0.12f);
    push32(c, 4);
    push32(c, 6);
    push32(c, hit);
    push32(c, 0);
    c->esp -= 4;
    wrf32(c->esp, z - 0.12f);
    push32(c, tmp);
    push32(c, 0x0165DB9Eu);
    L_013E4510(c);
    if (c->esp != tmp - 24) return ERROR;
    if (!R8L(c->eax)) return OUTSIDE;
    uint8_t material = rd8(hit + 0x48);
    return (material == 96 || material == 97) && fabsf(rdss(hit + 0x18) - z) <= 0.04f;
}

RippleBounds gta4_ce_ripple_edge(CPU *c, uint32_t now, float x, float y, float z,
                                 float slope_x, float slope_y) {
    /* One wet centre per tick. If the first sole missed the puddle,
     * let the other try with the remaining eight rays. */
    enum { FRESH, RETRY, DONE };
    static _Thread_local uint32_t last;
    static _Thread_local int state, busy;
    int prior = last == now ? state : FRESH;
    /* An unavailable query cannot establish that the moving foot is
     * still over water. Never fall back to a full quad on the curb. */
    const RippleBounds none = {0};
    if (!c || busy) return none;
    if (prior == DONE) {
        /* No ray reached this sole. A previous contact consumed the tick. */
        RIPPLE_RESULT("tick_limit");
        return none;
    }
    if (c != gta4_tls_get_current_cpu() ||
            c->fs_base < GTA4_TIB_BASE || c->fs_base >= GTA4_TIB_END ||
            FS_RD32(c, GTA4_TIB_OFF_TID) != 1) return none;
    uint32_t low = FS_RD32(c, GTA4_TIB_OFF_STACK_LIMIT);
    if (!low || c->esp < low || c->esp - low < 0x20000 ||
            c->esp > FS_RD32(c, GTA4_TIB_OFF_STACK_BASE) ||
            !rd32(GVA(0x01C49C78u)) || !puddle_table()) return none;

    busy = 1;
    last = now;
    unsigned char saved[offsetof(CPU, ic)];
    memcpy(saved, c, sizeof saved);
    uint32_t error = FS_RD32(c, GTA4_TIB_OFF_LAST_ERROR);
    uint32_t tmp = (c->esp - 0x70) & ~15u;
    RippleBounds result = none;
    int center = probe(c, tmp, x, y, z);
    state = center == OUTSIDE && prior == FRESH ? RETRY : DONE;
    if (center == INSIDE) {
        /* Four outer samples, then bisect failed sides only. A second
         * centre costs one bisection. Keep the nearest known wet side. */
        static const int axis[4][2] = {{1,0}, {-1,0}, {0,1}, {0,-1}};
        float wet[4] = {0}, limit[4] = {0.55f, 0.55f, 0.55f, 0.55f};
        unsigned rays = prior == RETRY ? 2 : 1; /* centres already sampled */
        for (unsigned pass = 0; pass < 3; ++pass) {
            /* A quad needs both width and depth. Refine the missing axis
             * first. If both half-rays miss, spend the last ray closer to
             * the sole instead of extending an otherwise empty strip. */
            unsigned first = (wet[0] || wet[1]) && !wet[2] && !wet[3] ? 2 : 0;
            /* With no far hit and +X wet, establish Y before extending X.
             * Keep the last ray for short -Y if the half-rays missed.
             * A retry has one fewer ray, so skip the -Y half-ray. */
            int no_far_hit = pass == 1 && !wet[0] && !wet[1] && !wet[2] && !wet[3];
            for (unsigned side = 0; side < 4 && rays < 9; ++side) {
                if (pass == 1 && rays == 8 && side >= 2 && !wet[first] && !wet[first+1]) break;
                unsigned i = first ^ side;
                if (no_far_hit && wet[0]) {
                    if (side == 1) i = 2;  /* +Y */
                    else i = rays == 8 && (wet[2] || wet[3]) ? 1 : 3;  /* -X or -Y */
                }
                if (wet[i] == limit[i]) continue;
                float d = pass ? (wet[i] + limit[i]) * 0.5f : limit[i];
                if (no_far_hit && prior == RETRY && i == 3) d *= 0.5f;
                float a = d * axis[i][0], b = d * axis[i][1];
                int hit = probe(c, tmp, x + a, y + b, z + slope_x*a + slope_y*b);
                if (hit == ERROR) goto restore;
                ++rays;
                if (hit == INSIDE) wet[i] = d;
                else limit[i] = d;
            }
        }
        result = (RippleBounds){wet[0], wet[1], wet[2], wet[3]};
    }
restore:
    memcpy(c, saved, sizeof saved);
    FS_WR32(c, GTA4_TIB_OFF_LAST_ERROR, error);
    busy = 0;
    return result;
}
