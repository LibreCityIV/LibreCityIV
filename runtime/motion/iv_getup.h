#pragma once

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* CE already compared the poses and tested the exit capsules. The caller
 * checks ownership and supplies only interchangeable entries with valid
 * floor support. An untested exit keeps the original selection. */
typedef struct {
    float error;  /* weighted mean square pose error, m^2 */
    int clear;    /* 1 free, 0 blocked, -1 unknown */
} IVGetupEntry;
unsigned iv_getup_entry(const IVGetupEntry *entries, unsigned count, unsigned stock);

/* All positions are in one fixed pose-local frame, in metres. X points
 * right, Y forward and Z up. The static supporting surface is at Z = 0. */
typedef struct { float x, y, z; } IVGetupVec;
enum {
    IVG_PELVIS, IVG_HEAD, IVG_L_SHOULDER, IVG_R_SHOULDER,
    IVG_L_ELBOW, IVG_R_ELBOW, IVG_L_HAND, IVG_R_HAND,
    IVG_L_KNEE, IVG_R_KNEE, IVG_L_FOOT, IVG_R_FOOT, IVG_BONES
};

typedef struct {
    IVGetupVec bone[IVG_BONES]; /* centres of the body spheres */
    unsigned planted;          /* 1u << IVG_* for supporting hands and feet */
} IVGetupPose;

typedef struct {
    const IVGetupPose *poses;   /* entry through recovery, in playback order */
    unsigned count;
    /* Only the lateral placement already permitted by IV at this entry.
     * Zeroes forbid repositioning. The offset is constant within the clip. */
    float min_shift_x, max_shift_x;
} IVGetupClip;

/* Verified convex free space. For each boundary dot(inward, p) >= distance.
 * The inward normal has unit length. Include overhead and oblique obstacles. */
typedef struct { IVGetupVec inward; float distance; } IVGetupPlane;

typedef struct {
    /* Change generation on actor/task/slot change, interruption, or a change
     * of clip identities/order. Use a nonzero generation and a simulation tick. */
    uint64_t generation;
    uint32_t tick;
    /* Each gate must be explicitly 1, including on repeated evaluations. */
    int free_roam, can_choose, uninterrupted, geometry_known;
    IVGetupPose pose;
    float radius[IVG_BONES];
    float floor_min_x, floor_max_x, floor_min_y, floor_max_y;
    float max_entry_error, max_slide, contact_tolerance;
    const IVGetupPlane *planes;
    unsigned plane_count;
    const IVGetupClip *clips;   /* solely the entries IV allows at this instant */
    unsigned clip_count, stock;
} IVGetupScene;

typedef struct {
    uint64_t generation;
    uint32_t tick;
    unsigned clip;             /* index into the same list, never a game ID */
    float shift_x;
    int changed;
} IVGetupChoice;

/* Synchronous, read-only. Set geometry_known only for fresh static probes
 * covering the body sweep and supported floor. Keep the original decision
 * unless changed is set and ownership is still valid at the same tick.
 * Previous may be NULL. Never create a task or move the actor directly. */
IVGetupChoice iv_getup_choose(const IVGetupScene *scene, const IVGetupChoice *previous);

#ifdef __cplusplus
}
#endif
