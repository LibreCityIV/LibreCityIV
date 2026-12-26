#pragma once

#include "iv_getup.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Keep the 14 joints sampled by CE, plus both upper arm origins before
 * the matcher drops them. All 16 points must be present. */
enum {
    CE_POSE_PELVIS, CE_POSE_HEAD,
    CE_POSE_SPINE, CE_POSE_SPINE1, CE_POSE_SPINE2, CE_POSE_SPINE3,
    CE_POSE_L_ELBOW, CE_POSE_R_ELBOW, CE_POSE_L_HAND, CE_POSE_R_HAND,
    CE_POSE_L_KNEE, CE_POSE_R_KNEE, CE_POSE_L_FOOT, CE_POSE_R_FOOT,
    CE_POSE_L_SHOULDER, CE_POSE_R_SHOULDER, CE_POSE_COUNT
};

typedef struct { IVGetupVec points[CE_POSE_COUNT]; } CEPose;

/* At 01206D30 entry the arguments are a skeleton instance and its mask.
 * The clip instance is temporary. A decoded pose owns its coordinates. */
int gta4_ce_pose_skeleton(uint32_t skel, uint32_t mask, CEPose *out);
int gta4_ce_pose_compatible(uint32_t first_mask, uint32_t second_mask);
int gta4_ce_pose_world(const CEPose *local, uint32_t matrix, CEPose *out);

#ifdef __cplusplus
}
#endif
