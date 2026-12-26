#pragma once
#include "ce_pose.h"

/* Samples in the clip's root frame, including the entry pose. */
enum { CE_GETUP_SAMPLES = 6 };
typedef struct { CEPose pose[CE_GETUP_SAMPLES]; } CEGetupPhases;

void gta4_ce_phases_start(int enabled);
int gta4_ce_phases_read(uint32_t item, CEGetupPhases *out);
