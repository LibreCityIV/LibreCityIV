#pragma once

#include "../../tools/android/fold8_frame_event.h"
#include <pthread.h>
#include <string.h>

#ifdef __APPLE__
/* Mach-O also needs a definition when no receiver is linked. */
__attribute__((weak)) uint64_t gta4_android_frame_v1(const EventV1 *event) {
    (void)event;
    return 0;
}
#else
extern uint64_t gta4_android_frame_v1(const EventV1 *) __attribute__((weak));
#endif

/* The process opts in once. Session changes and nested BEGIN/END belong
 * to the receiver, so a dropped BEGIN must still be followed by END. */
static int fold_frame_mode; /* 0 uninitialized, -1 disabled, 1 enabled */

static void fold_frame_hello(void) {
    const EventV1 hello = { .size = sizeof(EventV1), .kind = FOLD8_FRAME_HELLO };
    Fold8FrameHookV1 hook = gta4_android_frame_v1;
    int enabled = hook && hook(&hello) == 1;
    __atomic_store_n(&fold_frame_mode, enabled ? 1 : -1, __ATOMIC_RELEASE);
}

static inline void fold_frame_event(uint32_t kind, uint32_t frame, int swapchain,
                                    int has_result, uint32_t hr) {
    static pthread_once_t once = PTHREAD_ONCE_INIT;
    int mode = __atomic_load_n(&fold_frame_mode, __ATOMIC_ACQUIRE);
    if (!mode) {
        pthread_once(&once, fold_frame_hello);
        mode = __atomic_load_n(&fold_frame_mode, __ATOMIC_ACQUIRE);
    }
    if (mode != 1) return;
    EventV1 event = { .size = sizeof(EventV1), .kind = kind, .frame = frame,
        .flags = (swapchain ? FOLD8_FRAME_SC : 0) | (has_result ? FOLD8_FRAME_RESULT : 0) };
    if (has_result) memcpy(&event.result, &hr, sizeof(hr));
    gta4_android_frame_v1(&event);
}
