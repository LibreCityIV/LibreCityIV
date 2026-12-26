#ifndef GTA4_LIFTED_REGISTERS_H
#define GTA4_LIFTED_REGISTERS_H

#include "cpu.h"

/* Evaluate the push source (including ESP) before changing the local ESP.
 * Like _gta4_push32/_gta4_pop32, wrap the guest address before adding m. */
static inline void gta4_local_push32(uint8_t *m, uint32_t base, uint32_t *esp, uint32_t v) {
    *esp -= 4;
    _gta4_wr32(m, base + *esp, v);
}

static inline uint32_t gta4_local_pop32(uint8_t *m, uint32_t base, uint32_t *esp) {
    uint32_t v = _gta4_rd32(m, base + *esp);
    *esp += 4;
    return v;
}

#endif
