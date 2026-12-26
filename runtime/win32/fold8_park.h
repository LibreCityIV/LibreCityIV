#pragma once
/* Empty fold-park marker instead of fold-drive. After normal seating in
 * the first parking space, observe 190 s with the live gameplay camera.
 * No driving task, scripted camera or traffic controls. Only use a complete
 * fold-park.csv with a matching fold-park.result (OK <car> <row count>). */
#include <time.h>

/* Resolve only GET_CAM_ROT (engine_bench.py) once, before positioning.
 * Match motion_handoff.registration on the relocated CE .text. Require
 * one registration to L_011FE820 and a lifted camera handler. */
static uint32_t fold_park_rotation(void) {
    uint32_t first=GTA4_IMAGE_BASE+0x1000, end=GTA4_IMAGE_BASE+GTA4_TEXT_MAX_RVA;
    if (!fold_trip_readable(first,end-first)) return 0;
    uint32_t handler=0;
    for (uint32_t p=first+6;p<=end-9;++p) {
        if (rd8(p)!=0x98 || rd32(p)!=0x51A06698u) continue;
        if (handler || rd8(p-6)!=0x68 || rd8(p-1)!=0x68 || rd8(p+4)!=0xe8 ||
            p+9+rd32(p+5)!=0x011FE820u) return 0;
        handler=rd32(p-5);
        if (handler<=FD_PARK_GET_CAM_FOV || handler>=FD_PARK_GET_ROOT_CAM ||
            !gta4_dispatch_lookup(handler)) return 0;
    }
    return handler;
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

/* MONOTONIC bounds cover the scene queries. The earlier frame counter
 * and vehicle sample identify the poll, not a confirmed display link. */
static void fold_park_observe(struct fold_drive_call *d) {
    struct fold_drive_state *s=&fd_state;
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC,&ts)) {fold_drive_fail("park-clock");return;}
    uint64_t stamp=(uint64_t)ts.tv_sec*1000000000+ts.tv_nsec;
    uint32_t out=d->ctx+96, camera=rd32(GVA(0x019CE49Cu));
    if (!fold_trip_readable(camera,0x64)) {fold_drive_fail("park-camera");return;}
    wr32(out,UINT32_MAX);
    FD(PARK_GET_ROOT_CAM,out);
    uint32_t root=rd32(out);
    if (!fold_park_camera(root,camera) || !FD(PARK_DOES_CAM_EXIST,root)) {
        fold_drive_fail("park-root");return;
    }
    float v[7];
    for (int i=0;i<7;++i) wr32(out+4*i,0x7FC00000u);
    FD(PARK_GET_CAM_POS,root,out,out+4,out+8);
    fold_drive_native(d,s->park_rotation,(const uint32_t[]){root,out+12,out+16,out+20},4);
    FD(PARK_GET_CAM_FOV,root,out+24);
    memcpy(v,GTA4_PTR(out),sizeof(v));
    for (int i=0;i<7;++i) if (!isfinite(v[i])) {fold_drive_fail("park-view");return;}
    if (v[6]<=0 || v[6]>=180 || camera!=rd32(GVA(0x019CE49Cu))) {
        fold_drive_fail("park-view");return;
    }
    wr32(out,UINT32_MAX);
    FD(PARK_GET_CURRENT_WEATHER,out);
    uint32_t weather=rd32(out);
    wr32(out,UINT32_MAX); wr32(out+4,UINT32_MAX);
    FD(PARK_GET_TIME_OF_DAY,out,out+4);
    uint32_t h=rd32(out), m=rd32(out+4);
    uint32_t mission=FD0(GET_MISSION_FLAG);
    int others=fold_park_others(s->car);
    if (d->failed || weather==UINT32_MAX || h>=24 || m>=60 || mission || others<0) {
        fold_drive_fail("park-world");return;
    }
    if (clock_gettime(CLOCK_MONOTONIC,&ts)) {fold_drive_fail("park-clock");return;}
    uint64_t end=(uint64_t)ts.tv_sec*1000000000+ts.tv_nsec;
    char line[384];
    int n=snprintf(line,sizeof(line),"%llu,%llu,%u,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g,"
                   "%.9g,%.9g,%.9g,%.9g,%u,%u,%u,%d\n",
                   (unsigned long long)stamp,(unsigned long long)end,s->frame,
                   s->pos[0],s->pos[1],s->pos[2],s->speed,
                   v[0],v[1],v[2],v[3],v[4],v[5],v[6],weather,h*60+m,mission,others);
    if (n<=0 || n>=(int)sizeof(line) || write(s->csv,line,n)!=n) fold_drive_fail("csv-write");
    else ++s->observations;
}
