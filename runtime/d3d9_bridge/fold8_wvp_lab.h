#pragma once

#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

#if defined(GTA4_FOLD8_CE) && defined(__aarch64__) && (defined(__ANDROID__) || defined(FOLD_WVP_TEST))
#define FOLD_WVP_LAB 1

#ifdef __cplusplus
extern "C" {
#endif

// One road interval per process. The route controller owns the report stream.
bool gta4_wvp_lab_begin(uint32_t seed);
bool gta4_wvp_lab_finish(FILE *stream);

typedef struct {
    uint64_t epoch, writes, skipped, flushes;
} fold_wvp_stamp;

enum {
    WVP_SOURCE = 1, WVP_OWNER = 2, WVP_BYTES = 4, WVP_MASKS = 8,
    WVP_STATS = 16, WVP_OTHER = 32, WVP_COPIES = 64, WVP_ALIAS = 128
};
typedef struct {
    uint32_t errors, changed_vs, changed_ps;
} fold_wvp_check;

uint64_t gta4_wvp_lab_epoch(void);
fold_wvp_stamp gta4_wvp_lab_stamp(void);
int gta4_wvp_lab_check(uint32_t dev, const float *src, fold_wvp_check *result);

#ifdef __cplusplus
}
#endif
#endif
