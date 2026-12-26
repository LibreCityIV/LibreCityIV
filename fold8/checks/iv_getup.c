/* Synthetic poses, local metres. No clip IDs or game assets. */
#include "iv_getup.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>

static void exit_capsules(void) {
    IVGetupEntry candidate[] = {{.01f, 0}, {.0225f, 1}, {.0144f, 1}, {.09f, 1}};
    assert(iv_getup_entry(candidate, 4, 0) == 2);
    assert(iv_getup_entry(candidate, 4, 1) == 1);
    candidate[2].clear = -1;
    assert(iv_getup_entry(candidate, 4, 0) == 0);
    candidate[2].clear = 0;
    assert(iv_getup_entry(candidate, 4, 0) == 1);
    candidate[1].clear = 0;
    assert(iv_getup_entry(candidate, 4, 0) == 0); /* last pose too far */
    candidate[1] = (IVGetupEntry){NAN, 1};
    assert(iv_getup_entry(candidate, 4, 0) == 0);
}

int main(void) {
    exit_capsules();
    IVGetupPose start = {
        .bone = {
            {0, 0, .20f}, {0, .66f, .22f},
            {-.18f, .42f, .22f}, {.18f, .42f, .22f},
            {-.25f, .26f, .19f}, {.25f, .26f, .19f},
            {-.25f, .10f, .12f}, {.25f, .10f, .12f},
            {-.14f, -.3f, .24f}, {.14f, -.3f, .24f},
            {-.14f, -.6f, .06f}, {.14f, -.6f, .06f}
        },
        .planted = (1u << IVG_L_FOOT) | (1u << IVG_R_FOOT)
    };
    IVGetupPose rise[3][2];
    IVGetupClip clips[3];
    for (unsigned i = 0; i < 3; ++i) {
        rise[i][0] = rise[i][1] = start;
        rise[i][1].bone[IVG_PELVIS].z = .32f;
        if (i != 2) {
            rise[i][1].bone[IVG_L_HAND] = (IVGetupVec){-.58f, .2f, .06f};
            rise[i][1].planted |= 1u << IVG_L_HAND;
        }
        if (i != 1) {
            rise[i][1].bone[IVG_R_HAND] = (IVGetupVec){.58f, .2f, .06f};
            rise[i][1].planted |= 1u << IVG_R_HAND;
        }
        clips[i] = (IVGetupClip){.poses = rise[i], .count = 2};
    }
    IVGetupPlane walls[] = {{{1,0,0}, -.42f}, {{-1,0,0}, -.42f}};
    IVGetupScene s = {
        .generation = 1, .free_roam = 1, .can_choose = 1, .uninterrupted = 1,
        .geometry_known = 1, .pose = start, .clips = clips, .clip_count = 3,
        .floor_min_x = -1, .floor_max_x = 1, .floor_min_y = -1, .floor_max_y = 1,
        .max_entry_error = .1f, .max_slide = .05f, .contact_tolerance = .005f
    };
    for (unsigned i = 0; i < IVG_BONES; ++i) s.radius[i] = .06f;
    s.radius[IVG_HEAD] = s.radius[IVG_PELVIS] = .12f;
    assert(!iv_getup_choose(&s, NULL).changed);
    s.planes = walls;
    s.plane_count = 1;
    IVGetupChoice right = iv_getup_choose(&s, NULL);
    assert(right.changed && right.clip == 2 && right.shift_x == 0);
    s.planes = &walls[1];
    assert(iv_getup_choose(&s, &right).clip == 1);
    s.planes = walls;
    s.plane_count = 2;
    assert(!iv_getup_choose(&s, &right).changed);

    s.plane_count = 1;
    s.free_roam = 0;
    assert(!iv_getup_choose(&s, NULL).changed);
    s.free_roam = 1;
    s.geometry_known = 0;
    assert(!iv_getup_choose(&s, NULL).changed);
    s.geometry_known = 1;
    s.uninterrupted = 0;
    assert(!iv_getup_choose(&s, NULL).changed);
    s.uninterrupted = 1;
    s.floor_max_x = .56f; /* missing support under the right palm */
    assert(!iv_getup_choose(&s, NULL).changed);
    s.floor_max_x = 1;
    rise[2][1].bone[IVG_R_FOOT].x += .08f;
    assert(!iv_getup_choose(&s, NULL).changed);
    rise[2][1].bone[IVG_R_FOOT] = start.bone[IVG_R_FOOT];
    walls[0].distance = -.60f;
    clips[0].max_shift_x = .05f;
    s.clip_count = 1;
    IVGetupChoice shifted = iv_getup_choose(&s, NULL);
    assert(shifted.changed && shifted.clip == 0 && fabsf(shifted.shift_x - .04f) < 1e-5f);
    s.max_slide = .02f;
    assert(!iv_getup_choose(&s, NULL).changed);

    /* Two equally good sides under a low ceiling. Only a fresh hint wins. */
    s.clip_count = 3;
    walls[0] = (IVGetupPlane){{0,0,-1}, -.7f};
    rise[0][1].bone[IVG_HEAD].z = .65f;
    ++s.tick;
    assert(iv_getup_choose(&s, &right).clip == 2);
    ++s.tick;
    assert(iv_getup_choose(&s, &right).clip == 1);
    ++s.generation;
    --s.tick;
    assert(iv_getup_choose(&s, &right).clip == 1);
    puts("IV get-up: exit ranking, support, wall clearance and cancellation passed");
    return 0;
}
