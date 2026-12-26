#pragma once

/* Mac visual host only. Android has already verified the apartment before it
 * writes fold-pass953. Mac starts with an immutable staging directory, so
 * keep the request pending through frontend, loading screens and save loads. */
#include "../input/sdl_rp6_input.h"

static struct {
    uint64_t next, settle, release;
    uint32_t first_frame, key_frame, last_player;
    unsigned presses;
    int entered, down, requested;
} fold_visual;

static void fold_visual_reset(void) {
    if (fold_visual.down) gta4_input_inject_key(GTA4_DIK_RETURN, 0);
    memset(&fold_visual, 0, sizeof fold_visual);
}

/* Never poll from a worker, never issue a menu command after a live player
 * appears. Release even if streaming prevented the next frame for a while. */
static void fold_visual_release(uint64_t now) {
    if (fold_visual.down && now >= fold_visual.release &&
        (gta4_d3d9_get_frame_count()!=fold_visual.key_frame || now-fold_visual.release>=1000)) {
        gta4_input_inject_key(GTA4_DIK_RETURN, 0);
        fold_visual.down=0;
    }
}

static int fold_visual_ready(int dir, uint64_t now) {
    struct stat st;
    if (fstatat(dir,"fold-pass953",&st,AT_SYMLINK_NOFOLLOW)) return 1;
    if (!S_ISREG(st.st_mode) || st.st_size || st.st_nlink!=1 || st.st_uid!=getuid()) return 0;
    const uint32_t frame = gta4_d3d9_get_frame_count();
    if (!frame) return 0;
    if (!fold_visual.requested) {
        fold_visual.requested=1;
        fold_visual.next=now+1800;
        GTA4_TRIAL_LOG("frontend state=pending");
    }
    uint32_t id=rd32(GVA(0x019C6F14u)), handle;
    if (!fold_trip_ped(id,&handle)) {
        fold_visual.settle=0;
        const char *manual=getenv("GTA4_MAC_MANUAL");
        if (!fold_visual.entered && (!manual || strcmp(manual,"1")) &&
            frame>=8 && frame!=fold_visual.key_frame && !fold_visual.down &&
            now>=fold_visual.next && fold_visual.presses<20) {
            gta4_input_inject_key(GTA4_DIK_RETURN, 1);
            fold_visual.down=1;
            fold_visual.release=now+180;
            fold_visual.key_frame=frame;
            fold_visual.next=now+3000;
            GTA4_TRIAL_LOG("frontend state=enter press=%u",++fold_visual.presses);
        }
        return 0;
    }
    fold_visual.entered=1;
    /* fold_trip_ped just validated the player, matrix and position extent. */
    uint32_t ped=rd32(fold_trip_player(id)+0x598), m=rd32(ped+0x20);
    const float home[3]={892.438f,-499.805f,19.429f};
    float pos[3]={rdf32(m+0x30),rdf32(m+0x34),rdf32(m+0x38)};
    if (fold_visual.last_player!=handle || now>=fold_visual.next) {
        GTA4_TRIAL_LOG("frontend state=player x=%.3f y=%.3f z=%.3f",pos[0],pos[1],pos[2]);
        fold_visual.next=now+5000;
        fold_visual.last_player=handle;
    }
    if (!(fold_drive_distance(pos,home)<=3.f) || rd32(GVA(0x025454dcu)) ||
        !rd16(GVA(0x024DAF08u)) || rd8(GVA(0x01B6923Cu)) || !pass953_cam_idle()) {
        fold_visual.settle=0;
        return 0;
    }
    if (!fold_visual.settle) {
        fold_visual.settle=now+1800;
        fold_visual.first_frame=frame;
    }
    if (now<fold_visual.settle || frame-fold_visual.first_frame<8) return 0;
    GTA4_TRIAL_LOG("frontend state=home ms=%u",rd32(GVA(0x01B035B4u)));
    return 1;
}
