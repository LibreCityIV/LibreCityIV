#pragma once
/* Empty fold-park marker instead of fold-drive. After normal seating in
 * the first parking space, observe 190 s with the live gameplay camera.
 * No driving task, scripted camera or traffic controls. Only use a complete
 * fold-park.csv with a matching fold-park.result (OK <car> <row count>). */
#include <time.h>
#include "fold8_impact.h"

/* Refuse unavailable observation handlers before changing the world. */
static int fold_park_handlers(void) {
    static const uint32_t ids[]={FD_PARK_GET_ROOT_CAM, FD_PARK_DOES_CAM_EXIST,
        FD_PARK_GET_CAM_POS, FD_PARK_GET_CAM_ROT, FD_PARK_GET_CAM_FOV,
        FD_PARK_GET_CURRENT_WEATHER, FD_PARK_GET_TIME_OF_DAY};
    for (size_t i=0;i<sizeof(ids)/sizeof(*ids);++i)
        if (!gta4_dispatch_lookup(ids[i])) return 0;
    return !fd_state.impact || fold_impact_handlers();
}

/* Same pool layout as pass953_object. Verify the live root and its slot
 * before the game dereferences the handle. */
static int fold_park_camera(uint32_t root, uint32_t camera) {
    uint32_t pool=rd32(GVA(0x01C8B1A0u)), i=root>>8;
    if ((root & 0x80000080u) || !fold_trip_readable(pool,16)) return 0;
    uint32_t stride=rd32(pool+12), tags=rd32(pool+4);
    return rd32(pool) && stride>=0x64 && i<rd32(pool+8) &&
           rd32(pool)+(uint64_t)i*stride==camera &&
           fold_trip_readable(tags,i+1) && rd8(tags+i)==(uint8_t)root;
}

/* Loaded vehicle slots other than our own across the whole pool. Includes
 * parked vehicles and bikes. Visibility and local density are unknown. */
static int fold_park_others(uint32_t car) {
    uint32_t pool=rd32(GVA(0x01C722A4u)), ego=car>>8;
    if (!fold_trip_readable(pool,16) || !rd32(pool) || !rd32(pool+12)) return -1;
    uint32_t n=rd32(pool+8), tags=rd32(pool+4);
    if (n>16384 || ego>=n || (car & 0x80) || !fold_trip_readable(tags,n) ||
        rd8(tags+ego)!=(uint8_t)car) return -1;
    int total=0;
    for (uint32_t i=0;i<n;++i) total+=i!=ego && !(rd8(tags+i)&0x80);
    return total;
}

struct fold_view {
    float v[7];
    uint32_t root, weather, minute, mission;
    int others;
};

static const char *fold_read_view(struct fold_drive_call *d, struct fold_view *view) {
    uint32_t out=d->ctx+96, camera=rd32(GVA(0x019CE49Cu));
    if (!fold_trip_readable(camera,0x64)) return "park-camera";
    wr32(out,UINT32_MAX);
    FD(PARK_GET_ROOT_CAM,out);
    uint32_t root=rd32(out);
    view->root=root;
    if (!fold_park_camera(root,camera) || !FD(PARK_DOES_CAM_EXIST,root)) return "park-root";
    float *v=view->v;
    for (int i=0;i<7;++i) wr32(out+4*i,0x7FC00000u);
    FD(PARK_GET_CAM_POS,root,out,out+4,out+8);
    FD(PARK_GET_CAM_ROT,root,out+12,out+16,out+20);
    FD(PARK_GET_CAM_FOV,root,out+24);
    memcpy(v,GTA4_PTR(out),sizeof(view->v));
    for (int i=0;i<7;++i) if (!isfinite(v[i])) return "park-view";
    if (v[6]<=0 || v[6]>=180 || camera!=rd32(GVA(0x019CE49Cu))) return "park-view";
    wr32(out,UINT32_MAX);
    FD(PARK_GET_CURRENT_WEATHER,out);
    view->weather=rd32(out);
    wr32(out,UINT32_MAX); wr32(out+4,UINT32_MAX);
    FD(PARK_GET_TIME_OF_DAY,out,out+4);
    uint32_t h=rd32(out), m=rd32(out+4);
    view->mission=fd_state.park ? FD0(GET_MISSION_FLAG) : 0; /* Already checked on the drive. */
    view->others=fold_park_others(fd_state.car);
    if (d->failed || view->weather==UINT32_MAX || h>=24 || m>=60 ||
        view->mission || view->others<0) return "park-world";
    view->minute=h*60+m;
    return NULL;
}

#if defined(__ANDROID__)
#define FOLD_SCENE_LOG(...) __android_log_print(ANDROID_LOG_INFO,"FoldScene",__VA_ARGS__)
#endif

/* lap21 only. Sample near the goal 3 light at most once per second and
 * on each existing drive poll 45 to 23 m from goal 6. Keep the FoldDrive
 * boundaries and CSV unchanged. A missing view leaves the drive running. */
static void fold_lap_view(struct fold_drive_call *d, uint64_t now) {
#ifdef FOLD_SCENE_LOG
    struct fold_drive_state *s=&fd_state;
    if (s->goal!=4 && s->goal!=6) return;
    const float *pt=fold_drive_goals[s->goal==4 ? 3 : 6];
    float distance=hypotf(s->pos[0]-pt[0],s->pos[1]-pt[1]);
    if (distance>45.f || (s->goal==6 && distance<23.f)) return;
    if (s->goal==4) s->lap.view_due=now+1000;
    struct fold_view view;
    const char *error=fold_read_view(d,&view);
    if (error) {
        FOLD_SCENE_LOG("frame=%u missing=%s",s->frame,error);
        return;
    }
    const float *v=view.v;
    FOLD_SCENE_LOG("frame=%u ms=%llu goal=%u weather=%u minute=%u cam=%.2f,%.2f,%.2f "
                   "rot=%.2f,%.2f,%.2f fov=%.2f other_vehicle_slots=%d",
                   s->frame,(unsigned long long)(now-s->start),s->goal,view.weather,view.minute,
                   v[0],v[1],v[2],v[3],v[4],v[5],v[6],view.others);
#else
    (void)d; (void)now;
#endif
}

/* MONOTONIC bounds cover the scene queries. The earlier frame counter
 * and vehicle sample identify the poll, not a confirmed display link. */
static void fold_park_observe(struct fold_drive_call *d) {
    struct fold_drive_state *s=&fd_state;
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC,&ts)) {fold_drive_fail("park-clock");return;}
    uint64_t stamp=(uint64_t)ts.tv_sec*1000000000+ts.tv_nsec;
    struct fold_view view;
    const char *error=fold_read_view(d,&view);
    if (error) {fold_drive_fail(error);return;}
    const float *v=view.v;
    char suffix[64]="";
    if (s->impact) fold_impact_sample(d,view.root,v,view.weather,view.minute,suffix);
    if (clock_gettime(CLOCK_MONOTONIC,&ts)) {fold_drive_fail("park-clock");return;}
    uint64_t end=(uint64_t)ts.tv_sec*1000000000+ts.tv_nsec;
    char line[384];
    int n=snprintf(line,sizeof(line),"%llu,%llu,%u,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g,"
                   "%.9g,%.9g,%.9g,%.9g,%u,%u,%u,%d%s\n",
                   (unsigned long long)stamp,(unsigned long long)end,s->frame,
                   s->pos[0],s->pos[1],s->pos[2],s->speed,
                   v[0],v[1],v[2],v[3],v[4],v[5],v[6],view.weather,view.minute,view.mission,view.others,suffix);
    if (n<=0 || n>=(int)sizeof(line) || write(s->csv,line,n)!=n) fold_drive_fail("csv-write");
    else ++s->observations;
}
