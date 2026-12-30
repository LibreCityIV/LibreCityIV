// Mac technical stand. No tasks, camera changes, input injection or cleanup.
static struct {
    uint32_t failed, key, owner;
    uint64_t since;
    int held;
    float anchor[3];
    struct {
        int ready, started, outside_stick;
        float outside_m, last_stick[3];
    } foot;
} story;

enum { STORY_RIDE=3 }; // Neither control is a cab run.
static void fold_story_reset(void) { memset(&story,0,sizeof story); }
static void fold_story_release(struct fold_drive_call *d) { (void)d; }

/* Kit reader and the branch's passive witness are inserted here. */

static void fold_story_step(struct fold_drive_call *d, uint64_t now) {
    struct fold_drive_state *s=&fd_state;
    const float home[]={892.438f,-499.805f,19.429f};
    s->next=now+50;
    if (now>=s->deadline) {fold_drive_fail("foot-timeout");return;}
    if (s->start && now-s->sample>=500) {fold_drive_fail("story-gap");return;}
    // Visual's frontend can identify the apartment while CE is still fading.
    // Wait with a neutral pad only before the first campaign observation.
    if (!s->start && (!FD0(IS_SCREEN_FADED_IN) || !FD(IS_PLAYER_CONTROL_ON,FD0(GET_PLAYER_ID)))) {
        if (!s->retries++) GTA4_TRIAL_LOG("MacFoot waiting for frontend fade and control");
        return;
    }
    if (FD0(GET_CURRENT_EPISODE) || FD0(IS_PAUSE_MENU_ACTIVE) || FD0(GET_MISSION_FLAG) ||
        fold_story_instances(d) || !FD0(STORY_CUT_DONE) || !FD0(IS_SCREEN_FADED_IN)) {
        fold_drive_fail("stats-world");return;
    }
    uint32_t passed=FD(STORY_STAT,253), failed=FD(STORY_STAT,254);
    if (passed!=(uint32_t)s->story || failed) {fold_drive_fail("stats-changed");return;}
    if (!s->start) s->start=now;
    uint32_t id=rd32(GVA(0x019C6F14u)), ped;
    if (!fold_trip_ped(id,&ped) || (s->ped && (id!=s->id || ped!=s->ped)) ||
        FD0(GET_PLAYER_ID)!=id || fold_drive_out(d,FD_GET_PLAYER_CHAR,id)!=ped ||
        !FD(DOES_CHAR_EXIST,ped) || FD(IS_CHAR_DEAD,ped) || FD(IS_CHAR_IN_WATER,ped)) {
        fold_drive_fail("stats-player");return;
    }
    s->id=id;
    s->ped=ped;
    if (!FD(IS_PLAYER_PLAYING,id) || !FD(IS_PLAYER_CONTROL_ON,id) ||
        FD(IS_CHAR_WAITING_FOR_WORLD_COLLISION,ped)) {
        fold_drive_fail("stats-control");return;
    }
    uint32_t out=d->ctx+96, camera=rd32(GVA(0x019CE49Cu));
    if (!fold_trip_readable(camera,0x64)) {fold_drive_fail("foot-camera");return;}
    wr32(out,UINT32_MAX);
    FD(PARK_GET_ROOT_CAM,out);
    uint32_t root=rd32(out);
    if (!fold_park_camera(root,camera) || !FD(PARK_DOES_CAM_EXIST,root)) {
        fold_drive_fail("foot-root");return;
    }
    wr32(out+8,0x7FC00000u);
    FD(PARK_GET_CAM_ROT,root,out,out+4,out+8);
    float yaw=rdf32(out+8);
    if (!isfinite(yaw) || fabsf(yaw)>360.f || camera!=rd32(GVA(0x019CE49Cu))) {
        fold_drive_fail("foot-yaw");return;
    }
    gta4_xinput_state_t pad={0};
    if (!gta4_sdl_get_xinput_state(0,&pad)) {fold_drive_fail("foot-pad");return;}
    const char *phase=fold_story_foot(d,now,home,&pad,1);
    if (!phase || s->error || d->failed) return;
    char line[256];
    int n=snprintf(line,sizeof line,"%s,%llu,%u,%u,%.5f,%.5f,%.5f,%.4f,%u,%d,%d,%.4f,%u,%u,%llu\n",
                   phase,(unsigned long long)(now-s->start),s->frame,rd32(GVA(0x01B035B4u)),
                   s->pos[0],s->pos[1],s->pos[2],yaw,pad.packet_number,pad.thumb_lx,pad.thumb_ly,
                   story.foot.outside_m,passed,failed,clock_gettime_nsec_np(CLOCK_MONOTONIC)/1000000ull);
    if (n<=0 || n>=(int)sizeof line || write(s->csv,line,n)!=n) fold_drive_fail("csv-write");
    s->sample=now;
    memcpy(s->previous,s->pos,12);
    ++s->observations;
}
