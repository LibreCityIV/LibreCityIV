#ifndef GTA4_FOLD8_WORK_H
#define GTA4_FOLD8_WORK_H

#include <stdint.h>

/* Wall time of game work between completed presents. Exclude both the
 * backend Present and the host frame pacer. Drop gaps across a failed frame. */
static inline uint64_t fold_frame_work(uint64_t *last_end, uint64_t start,
                                       uint64_t end, int valid) {
    uint64_t completed = valid && end >= start ? end : 0;
    uint64_t previous = __atomic_load_n(last_end, __ATOMIC_RELAXED);
    do {
        /* An earlier callback can resume after another thread published a
         * later Present. Do not count the intervening Present as game work. */
        if (completed && completed < previous) return 0;
    } while (!__atomic_compare_exchange_n(last_end, &previous, completed, 0,
                                          __ATOMIC_RELAXED, __ATOMIC_RELAXED));
    return completed && previous && start > previous ? start - previous : 0;
}
#endif
