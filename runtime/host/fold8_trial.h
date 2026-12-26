#pragma once

/* One event grammar for logcat, the Mac capture timeline and offline audits.
 * A synthetic test build without either host keeps its original log policy. */
#if defined(GTA4_PASS953) && defined(__ANDROID__)
#include <android/log.h>
#define GTA4_TRIAL_LOG(...) __android_log_print(ANDROID_LOG_INFO, "IvTrial", __VA_ARGS__)
#elif defined(GTA4_PASS953) && defined(GTA4_MAC_VISUAL)
#include <stdint.h>
#include <stdio.h>
#include <stdarg.h>

#ifdef __cplusplus
extern "C" {
#endif
uint32_t gta4_d3d9_get_frame_count(void);
uint64_t gta4_monotonic_ms(void);
#ifdef __cplusplus
}
#endif

/* Capture counters before writing. A single fprintf prevents events on the
 * render, script and animation threads from splicing their fields together. */
static inline void gta4_mac_trial_log(const char *format, ...) __attribute__((format(printf,1,2)));
static inline void gta4_mac_trial_log(const char *format, ...) {
    unsigned frame = gta4_d3d9_get_frame_count();
    unsigned long long ms = gta4_monotonic_ms();
    char line[1536];
    va_list ap;
    va_start(ap, format);
    int size = vsnprintf(line, sizeof(line), format, ap);
    va_end(ap);
    if (size < 0 || (size_t)size >= sizeof(line))
        fprintf(stderr, "IvTrial: log_error size=%d\n", size);
    else
        fprintf(stderr, "IvTrial: %s host_frame=%u host_ms=%llu\n", line, frame, ms);
}
#define GTA4_TRIAL_LOG(...) gta4_mac_trial_log(__VA_ARGS__)
#endif
