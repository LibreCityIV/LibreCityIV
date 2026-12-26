#pragma once

#include "../core/cpu.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef enum {
    GTA4_GUEST_RETURNED, GTA4_GUEST_EXITED, GTA4_GUEST_CANCELLED,
    GTA4_GUEST_MISSING_ENTRY, GTA4_GUEST_TLS_INTERRUPTED, GTA4_GUEST_HOST_ERROR
} gta4_guest_return_t;

/* Runs on the main guest thread. No platform callback may enter guest code.
 * The caller owns cpu, the stack and TIB until all workers have drained. */
gta4_guest_return_t gta4_guest_run(CPU *cpu, int (*admit)(void *),
                                  void (*dispatching)(uint32_t), void *context);

#ifdef __cplusplus
}
#endif
