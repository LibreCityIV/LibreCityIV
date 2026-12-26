#pragma once

#include "cpu.h"
#include "../../runtime/motion/ce_pose.h"

/* Synthetic 80-joint skeleton. The tag table is sorted by tag, while
 * the matrix array deliberately follows a different order. Reserve 0x3000
 * guest bytes. Mask at base, instance at base + 0x100. */
static inline void ce_test_skeleton(uint32_t base, const CEPose *pose) {
    static const struct { uint16_t tag, joint; } map[] = {
        {0x1a1, CE_POSE_PELVIS}, {0x1a3, CE_POSE_L_KNEE}, {0x1a4, CE_POSE_L_FOOT},
        {0x1a8, CE_POSE_R_KNEE}, {0x1a9, CE_POSE_R_FOOT}, {0x4b2, CE_POSE_SPINE},
        {0x4b3, CE_POSE_SPINE1}, {0x4b5, CE_POSE_HEAD}, {0x4c1, CE_POSE_L_SHOULDER},
        {0x4c2, CE_POSE_L_ELBOW}, {0x4c3, CE_POSE_L_HAND}, {0x4c8, CE_POSE_R_SHOULDER},
        {0x4c9, CE_POSE_R_ELBOW}, {0x4d0, CE_POSE_R_HAND},
        {0x36a0, CE_POSE_SPINE2}, {0x36a1, CE_POSE_SPINE3}
    };
    const uint32_t skel = base + 0x100, data = base + 0x180, tags = base + 0x200;
    const uint32_t weights = base + 0x300, bones = base + 0x500;
    memset(GTA4_PTR(base), 0, 0x3000);
    wr32(base + 0x0c, weights);
    wr16(base + 0x10, 80);
    wr32(base + 0x14, data);
    wr32(skel + 4, data);
    wr32(skel + 0x14, bones);
    wr16(data + 0x14, 80);
    wr32(data + 0x1c, 2);
    wr32(data + 0x20, tags);
    wr16(data + 0x24, CE_POSE_COUNT);
    for (unsigned i = 0; i < CE_POSE_COUNT; ++i) {
        unsigned index = (i * 7 + 1) % 80, joint = map[i].joint;
        uint32_t root = bones + index * 64;
        wr16(tags + 4*i, map[i].tag);
        wr16(tags + 4*i + 2, index);
        if (joint < CE_POSE_L_SHOULDER) wrf32(weights + index*4, 1);
        wrf32(root, 1);
        wrf32(root + 0x14, 1);
        wrf32(root + 0x28, 1);
        wrf32(root + 0x30, pose->points[joint].x);
        wrf32(root + 0x34, pose->points[joint].y);
        wrf32(root + 0x38, pose->points[joint].z);
    }
}
