#pragma once

/* Diagnostic-only. A scope follows an input through support, duplicate and
 * edge checks. Keep only its kind with the ring after the callback returns. */
#ifdef GTA4_PASS953
#include "../host/fold8_trial.h"
#ifdef GTA4_TRIAL_LOG
#define RIPPLE_LOG(...) GTA4_TRIAL_LOG(__VA_ARGS__)
#else
#include <stdio.h>
#define RIPPLE_LOG(...) do { fprintf(stderr, __VA_ARGS__); fputc('\n', stderr); } while (0)
#endif
typedef struct {
    int kind; /* 1 reserved for stock wheel scene, 2 nearby foot, 3 tracked player */
    const char *result;
} RippleTrial;
extern _Thread_local RippleTrial gta4_ripple_trial;
#define RIPPLE_RESULT(name) (gta4_ripple_trial.result = (name))
#else
#define RIPPLE_LOG(...) ((void)0)
#define RIPPLE_RESULT(name) ((void)0)
#endif
