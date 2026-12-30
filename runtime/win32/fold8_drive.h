#pragma once
#include <errno.h>

/* Diagnostic-only, same CE 1.2.0.59 handlers and route as FoldDrive/native.
 * Each entry below is a lifted VA with its L_011FE820 registration hash.
 * No operation, model, route or guest pointer is supplied by the marker. */
enum fold_drive_native {
    FD_CLEAR_CHAR_TASKS = 0x01548A00, /* 4AB470F3 */
    FD_CREATE_CAR = 0x01555370, /* 2F1D6843 */
    FD_DOES_CHAR_EXIST = 0x0152E9A0, /* 46531797 */
    FD_DOES_VEHICLE_EXIST = 0x015556A0, /* 67A42263 */
    FD_DO_SCREEN_FADE_IN_UNHACKED = 0x01516A30, /* 5F9218C3 */
    FD_DO_SCREEN_FADE_OUT_UNHACKED = 0x01516A50, /* 42D250A7 */
    FD_FORCE_TIME_OF_DAY = 0x01567190, /* 0B9B5070 */
    FD_FORCE_WEATHER_NOW = 0x015242A0, /* 63737D31 */
    FD_GET_CAR_COORDINATES = 0x015559A0, /* 2D432EAB */
    FD_GET_CAR_HEADING = 0x01555B20, /* 46803CFA */
    FD_GET_CAR_PITCH = 0x01555BE0, /* 61EE5C9A */
    FD_GET_CAR_ROLL = 0x01555C00, /* 09C95A65 */
    FD_GET_CAR_SPEED = 0x01555C40, /* 16DD2D00 */
    FD_GET_CHAR_COORDINATES = 0x0152ED70, /* 2B5C06E6 */
    FD_GET_CURRENT_EPISODE = 0x015243A0, /* 7D7619D2 */
    FD_GET_DRIVER_OF_CAR = 0x01555E50, /* 22457083 */
    FD_GET_HASH_KEY = 0x01524520, /* 68FF7165 */
    FD_GET_MISSION_FLAG = 0x015245F0, /* 2BC64736 */
    FD_PARK_DOES_CAM_EXIST = 0x015169E0, /* 46953225 */
    FD_PARK_GET_ROOT_CAM = 0x01516CB0, /* 75E005F1 */
    FD_PARK_GET_CAM_POS = 0x01516BB0, /* 60C22E93 */
    FD_PARK_GET_CAM_ROT = 0x01516BD0, /* 51A06698 */
    FD_PARK_GET_CAM_FOV = 0x01516B30, /* 7BF4652D */
    FD_PARK_GET_CURRENT_WEATHER = 0x015243D0, /* 27E421EA */
    FD_PARK_GET_TIME_OF_DAY = 0x01567240, /* 384B3876 */
    FD_GET_PLAYER_CHAR = 0x01541ED0, /* 511454A9 */
    FD_GET_PLAYER_ID = 0x01541F30, /* 62E319C6 */
    FD_HAS_MODEL_LOADED = 0x015473B0, /* 4E61480A */
    FD_IS_AREA_OCCUPIED = 0x015247E0, /* 5BE1238D */
    FD_IS_CAR_DEAD = 0x01556680, /* 2AAB340A */
    FD_IS_CAR_IN_WATER = 0x01556900, /* 0FF342B2 */
    FD_IS_CAR_ON_FIRE = 0x01556960, /* 189A2BB1 */
    FD_IS_CAR_STOPPED_AT_TRAFFIC_LIGHTS = 0x01556A30, /* 141B23A9 */
    FD_IS_CAR_UPSIDEDOWN = 0x01556B70, /* 2E291239 */
    FD_IS_CAR_WAITING_FOR_WORLD_COLLISION = 0x01556B90, /* 6EA72622 */
    FD_IS_CHAR_DEAD = 0x0152F730, /* 6A6B4F18 */
    FD_IS_CHAR_IN_CAR = 0x0152FB40, /* 7D037B40 */
    FD_IS_CHAR_IN_WATER = 0x0152FBE0, /* 7B1F0130 */
    FD_IS_CHAR_ON_FOOT = 0x0152FC80, /* 10A86CF4 */
    FD_IS_CHAR_SITTING_IN_CAR = 0x0152FDD0, /* 309C265B */
    FD_IS_CHAR_WAITING_FOR_WORLD_COLLISION = 0x0152FF50, /* 51453EA2 */
    FD_IS_INTERIOR_SCENE = 0x01524970, /* 61DA102E */
    FD_IS_PAUSE_MENU_ACTIVE = 0x0151CD30, /* 6C4568A7 */
    FD_IS_PLAYER_CONTROL_ON = 0x015423F0, /* 30CD2F1F */
    FD_IS_PLAYER_PLAYING = 0x01542530, /* 08274BA4 */
    FD_IS_SCREEN_FADED_IN = 0x01516EF0, /* 5E0713B2 */
    FD_IS_SCREEN_FADED_OUT = 0x01516F10, /* 59EE3A11 */
    FD_IS_VEHICLE_ON_ALL_WHEELS = 0x01556E00, /* 4D460265 */
    FD_IS_WANTED_LEVEL_GREATER = 0x015426B0, /* 7DA4736D */
    FD_LOAD_SCENE = 0x01547480, /* 39F62BFB */
    FD_MARK_CAR_AS_NO_LONGER_NEEDED = 0x01557050, /* 20C76FD1 */
    FD_MARK_MODEL_AS_NO_LONGER_NEEDED = 0x015474E0, /* 00FA0E33 */
    FD_RELEASE_TIME_OF_DAY = 0x01567260, /* 2AD2206E */
    FD_RELEASE_WEATHER = 0x01524CD0, /* 3A115D9D */
    FD_REQUEST_COLLISION_AT_POSN = 0x01547550, /* 12ED0BC9 */
    FD_REQUEST_MODEL = 0x015475D0, /* 502B5185 */
    FD_SET_CAM_BEHIND_PED = 0x015172B0, /* 48740598 */
    FD_SET_CAR_HEADING = 0x01557600, /* 75E40528 */
    FD_SET_CAR_ON_GROUND_PROPERLY = 0x01557740, /* 0E717E98 */
    FD_SET_CHAR_COORDINATES_NO_OFFSET = 0x015312A0, /* 57C758F0 */
    FD_SET_CHAR_HEADING = 0x015315A0, /* 46B5523B */
    FD_SET_RANDOM_SEED = 0x01524FC0, /* 1BA8350B */
    FD_TASK_CAR_DRIVE_TO_COORD_NOT_AGAINST_TRAFFIC = 0x01549100, /* 483A62AB */
    FD_TASK_ENTER_CAR_AS_DRIVER = 0x015496D0, /* 5BF03315 */
};

static const float fold_drive_goals[][3] = {
    {1115.75, -568.375, 12.59375},
    {1191.875, -358.375, 20.0625},
    {1265.875, 61.875, 36.75},
    {1340.75, 106.75, 30.484375},
    {1467.75, 349.5, 10.328125},
    {1335.625, 603.375, 34.546875},
    {1494.875, 445.375, 28.015625},
    {1570.75, 711, 27},
    {1710.25, 864.625, 15.09375},
    {1546.875, 840, 15.515625},
    {1371.5, 898.125, 12.90625},
    {1212.125, 703.375, 36.078125},
    {1131.375, 624.125, 37.828125},
    {1075.25, 900.125, 30.65625},
    {1001.875, 762.125, 27.0625},
    {842.125, 811, 8.8125},
    {952.5, 552.25, 21.3125},
    {1299.625, 459.5, 24.828125},
    {1438.5, 355.625, 17.203125},
    {1149.75, 355, 26.765625},
    {1098, 52.75, 33.046875},
    {973.75, -122.875, 23.0625},
    {942.75, -303.5, 17.75},
    {842, -8.625, 24.921875},
    {943, 220, 26.96875},
    {982.875, 446.875, 15},
    {812.75, 218.875, 5.1875},
    {748.125, 14.625, 4.765625},
    {776, -247.25, 5.015625},
    {912, -381.5, 16.015625},
};

enum fold_drive_stage {
    FD_LOAD, FD_MODEL, FD_FADE, FD_ROAD, FD_WALK, FD_SETTLE, FD_VISIBLE,
    FD_ENTER, FD_DRIVING
};
#if defined(__ANDROID__) || defined(GTA4_TEST_STORY)
#define FOLD_STORY
static int fold_story_marker(int dir, const char *bytes);
static void fold_story_reset(void);
#endif
#ifdef GTA4_PASS953
static void fold_pass953_reset(void);
static int fold_pass953_open(int dir, uint64_t now);
#endif
static struct fold_drive_state {
#ifdef GTA4_PASS953
    int pass953, complete;
    uint32_t released_car;
#endif
    int impact, story;
    int dir, csv, hidden, model_requested, forced, tasked, signal, park, park_gap, rainy;
    struct { int enabled; uint64_t since; float x,y; } lap;
    enum fold_drive_stage stage;
    uint64_t next, deadline, start, assigned, stopped, last_signal, sample, streaming;
    uint32_t ped, id, car, model, thread_id, frame;
    unsigned stable, goal, retries, observations, duration_ms;
    float pos[3], previous[3], speed, heading, previous_speed, stop_pos[3];
    const char *error, *story_result;
} fd_state = {.dir=-1, .csv=-1};

static void fold_drive_reset(void) {
#ifdef FOLD_STORY
    if (fd_state.story) fold_story_reset();
#endif
#ifdef GTA4_PASS953
    fold_pass953_reset();
#endif
    if (fd_state.csv >= 0) close(fd_state.csv);
    if (fd_state.dir >= 0) close(fd_state.dir);
    fd_state = (struct fold_drive_state){.dir=-1, .csv=-1};
}

static void fold_drive_fail(const char *error) {
    if (!fd_state.error) fd_state.error = error;
}
#if defined(__ANDROID__) && defined(GTA4_FOLD8_CE) && defined(__aarch64__)
#include "fold8_wvp_block_route.h"
static int fold_drive_lab_files(void);
#endif
static void fold_drive_note(const char *phase, uint64_t now) {
    struct fold_drive_state *s = &fd_state;
    if (s->park || s->story) return; /* Separate observation formats. */
#if defined(__ANDROID__)
    /* Sample the existing pool counters at the route boundaries only. */
    if (s->start && (strcmp(phase,"start")==0 || strcmp(phase,"done")==0 || strcmp(phase,"fail")==0)) {
#if defined(FOLD_WVP_BLOCKS)
        int original_errno=errno;
        int edge=fold_wvp_block_edge(s->dir,!strcmp(phase,"start"),fold_drive_lab_files());
        if (edge) __android_log_print(ANDROID_LOG_INFO,"FoldWvpBlock","edge=%d",edge);
        errno=original_errno;
#endif
        gta4_stream_stats_t pool;
        gta4_stream_get_stats(&pool);
        __android_log_print(ANDROID_LOG_INFO, "FoldDrive",
            "%s frame=%u mono_ms=%llu stream_bytes=%llu peak_bytes=%llu dontneed_calls=%llu dontneed_bytes=%llu",
            phase, s->frame, (unsigned long long)now,
            (unsigned long long)pool.alloc_bytes, (unsigned long long)pool.peak_bytes,
            (unsigned long long)pool.dontneed_calls, (unsigned long long)pool.dontneed_bytes);
    }
#endif
    char line[256];
    int n = snprintf(line, sizeof(line), "%s,%llu,%u,%u,%u,%.4f,%.4f,%.4f,%.3f,%.3f,%d\n",
                     phase, (unsigned long long)(s->start ? now-s->start : 0),
                     s->frame, s->car, s->goal, s->pos[0], s->pos[1], s->pos[2],
                     s->speed, s->heading, s->signal);
    if (n <= 0 || n >= (int)sizeof(line) || write(s->csv, line, n) != n)
        fold_drive_fail("csv-write");
}
static void fold_drive_finish(uint64_t now) {
    const char *tmp = "fold-drive.result.tmp";
    const char *result = "fold-drive.result";
    int dir = fd_state.dir;
    uint32_t first = fd_state.car, second = fd_state.goal;
    if (fd_state.story) {
        if (!fd_state.story_result) fold_drive_fail("no-intro");
        if (fd_state.csv >= 0 && close(fd_state.csv)) fold_drive_fail("csv-close");
        fd_state.csv = -1;
    }
    if (fd_state.park) {
        tmp = "fold-park.result.tmp";
        result = "fold-park.result";
        second = fd_state.observations;
        if (!second) fold_drive_fail("park-empty");
        if (fd_state.park_gap) fold_drive_fail("park-gap");
        if (fd_state.csv >= 0 && close(fd_state.csv)) fold_drive_fail("csv-close");
        fd_state.csv = -1;
    }
#ifdef GTA4_PASS953
    if (fd_state.pass953) {
        tmp = "fold-pass953.result.tmp";
        result = "fold-pass953.result";
        first = 953;
        second = fd_state.car ? fd_state.car : fd_state.released_car;
        if (fd_state.csv >= 0 && close(fd_state.csv)) fold_drive_fail("csv-close");
        fd_state.csv = -1;
    } else
#endif
    fold_drive_note(fd_state.error ? "fail" : "done", now);
    unlinkat(dir, tmp, 0);
    int f = openat(dir, tmp, O_CREAT|O_EXCL|O_WRONLY|O_NOFOLLOW|O_CLOEXEC, 0600);
    if (f >= 0) {
        char line[160];
        int n = fd_state.error ? snprintf(line, sizeof(line), "FAIL %s\n", fd_state.error)
              : fd_state.story ? snprintf(line, sizeof(line), "OK Roman2 %s %u\n",
                                          fd_state.story_result, fd_state.observations)
                               : snprintf(line, sizeof(line), "OK %u %u\n", first, second);
        int ok = n > 0 && n < (int)sizeof(line) && write(f, line, n) == n;
        if (close(f) || !ok || renameat(dir, tmp, dir, result))
            unlinkat(dir, tmp, 0);
    }
    fold_drive_reset();
    fold_trip.done = 1;
}

static int fold_drive_lab_files(void) {
    /* Same internal files directory check as the IV Lab shader probe.
     * The launcher supplies it only for the base campaign. */
    const char *path=getenv("GTA4_FOLD_FILES");
    static const char suffix[]="/com.gta4recomp.fold8.lab3/files";
    size_t n=path ? strlen(path) : 0;
    return n>=sizeof(suffix)-1 && !strcmp(path+n-(sizeof(suffix)-1),suffix);
}

static int fold_impact_marker(const char *bytes);

/* Return true only if this invocation took ownership of dir. A stale CSV
 * blocks a new drive until the host collects the previous run. */
static int fold_drive_open(int dir, uint64_t now) {
    int impact = 0;
    struct stat st;
    int park = !fstatat(dir, "fold-park", &st, AT_SYMLINK_NOFOLLOW);
    if (park) {
        /* Preserve uncollected data and leave the request unconsumed.
         * The collector must see the marker disappear before using OK. */
        const char *conflicts[] = {"fold-drive", "fold-pass953", "fold-play", "fold-teleport",
                                   "fold-park.csv", "fold-park.result", "fold-park.result.tmp"};
        for (size_t i=0;i<sizeof(conflicts)/sizeof(*conflicts);++i)
            if (!fstatat(dir,conflicts[i],&st,AT_SYMLINK_NOFOLLOW) || errno!=ENOENT) return 0;
    }
#ifdef GTA4_PASS953
    if (!fstatat(dir, "fold-pass953", &st, AT_SYMLINK_NOFOLLOW))
        return fold_pass953_open(dir, now);
#endif
    const char *marker = park ? "fold-park" : "fold-drive";
    if (fstatat(dir, marker, &st, AT_SYMLINK_NOFOLLOW) || !S_ISREG(st.st_mode) ||
        st.st_uid != getuid() || st.st_nlink != 1) return 0;
    /* The host stages the five-byte alternatives atomically. */
    int lap = 0, story = 0;
    if (st.st_size) {
        if (st.st_size != 5) return 0;
        int f = openat(dir, marker, O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
        if (f < 0) return 0;
        struct stat opened;
        char bytes[6];
        int ok = !fstat(f, &opened) && opened.st_dev == st.st_dev &&
                 opened.st_ino == st.st_ino && opened.st_nlink == 1 &&
                 read(f, bytes, sizeof(bytes)) == 5;
        if (close(f) || !ok) return 0;
        if (park) impact = fold_impact_marker(bytes);
        else lap = !memcmp(bytes, "lap21", 5);
#ifdef FOLD_STORY
        if (!park && !lap) story = fold_story_marker(dir, bytes);
#endif
        if (!impact && !lap && !story && memcmp(bytes, park ? "rainy" : "21min", 5)) return 0;
    }
    if (unlinkat(dir, marker, 0)) return 0;
    fd_state.duration_ms = !park && st.st_size ? 1260000 : 190000;
    fd_state.impact = impact;
    fd_state.story = story;
    if (impact) fd_state.duration_ms = 15000;
    fd_state.rainy = park && st.st_size && !impact;
    fd_state.lap.enabled = lap;
    fd_state.park = park;
    fd_state.dir = dir;
    fd_state.deadline = now + 15000;
    if (!park && !story) unlinkat(dir, "fold-drive.result", 0);
    fd_state.csv = openat(dir, park ? "fold-park.csv" : "fold-drive.csv",
                          O_CREAT|O_EXCL|O_WRONLY|O_NOFOLLOW|O_CLOEXEC, 0600);
    #define PARK_FIELDS "observed_ns,end_ns,frame,x,y,z,speed,cam_x,cam_y,cam_z,rot_x,rot_y,rot_z,fov,weather,minute,mission,other_vehicle_slots"
    const char *header = impact ? PARK_FIELDS
        ",event,game_ms,issued,touch,gap_cm,a_cms,b_cms,hp_a,hp_b,source\n" :
        park ? PARK_FIELDS "\n" : story ?
        "phase,elapsed_ms,frame,x,y,z,control,mission,roman2,cut_ms,lx,ly\n" :
        "phase,elapsed_ms,frame,car,goal,x,y,z,speed,heading,signal\n";
    #undef PARK_FIELDS
    if (fd_state.csv < 0 || write(fd_state.csv, header, strlen(header)) != (ssize_t)strlen(header)) {
        fold_drive_fail("csv-open");
        fold_drive_finish(now);
    }
    return 1;
}

/* The model manager and task dispatcher require a real current script thread
 * (012DB860 -> 011FD060; 012DBD60 reads +9e/+a0). PeekMessage normally
 * runs outside script ticks. Borrow a live CE thread only for this batch,
 * pin its ID, then restore the previous context before returning to the pump.
 * The array and stride come from CE's own iterator L_011FEF70. */
static uint32_t fold_drive_thread(void) {
    uint32_t threads = rd32(GVA(0x024DAF04u)), count = rd16(GVA(0x024DAF08u));
    if (!count || count > 2048 || !fold_trip_readable(threads, 4*count)) return 0;
    for (uint32_t i=0; i<count; ++i) {
        uint32_t t = rd32(threads+4*i);
        if (!fold_trip_readable(t, 0xa4u) || !rd32(t+4) || !rd32(t+8) || rd32(t+12)>1)
            continue;
        if (fd_state.thread_id && rd32(t+4) != fd_state.thread_id) continue;
        fd_state.thread_id = rd32(t+4);
        return t;
    }
    return 0;
}

struct fold_drive_call { CPU *cpu; uint32_t ctx; int failed; };
static uint32_t fold_drive_native(struct fold_drive_call *d, uint32_t va,
                                  const uint32_t *args, size_t count) {
    if (d->failed) return 0;
    uint32_t ctx = d->ctx;
    CPU *c = d->cpu;
    if (count > 16 || !gta4_dispatch_lookup(va)) {
        d->failed = 1;
        fold_drive_fail("handler");
        return 0;
    }
    memset(GTA4_PTR(ctx), 0, 96);
    wr32(ctx,ctx+16); wr32(ctx+4,(uint32_t)count); wr32(ctx+8,ctx+32);
    if (count) memcpy(GTA4_PTR(ctx+32),args,count*4);
    c->esp = ctx;
    push32(c,ctx);
    push32(c,0x0EFFFFFEu);
    dispatch(c,va);
    if (c->esp != ctx-4) {
        d->failed = 1;
        fold_drive_fail("stack");
        return 0;
    }
    return rd32(ctx+16);
}
static uint32_t fold_drive_float(float value) {
    uint32_t word;
    memcpy(&word,&value,4);
    return word;
}

#define FD_F(v) fold_drive_float(v)
#define FD0(name) fold_drive_native(d,FD_##name,NULL,0)
#define FD(name,...) fold_drive_native(d,FD_##name, (const uint32_t[]){__VA_ARGS__}, \
                                     sizeof((const uint32_t[]){__VA_ARGS__})/sizeof(uint32_t))
static uint32_t fold_drive_out(struct fold_drive_call *d, uint32_t va, uint32_t arg) {
    uint32_t out = d->ctx+96;
    wr32(out,0);
    fold_drive_native(d,va,(const uint32_t[]){arg,out},2);
    return rd32(out);
}
static float fold_drive_scalar(struct fold_drive_call *d, uint32_t va) {
    uint32_t word = fold_drive_out(d,va,fd_state.car);
    float v; memcpy(&v,&word,4);
    if (!isfinite(v)) fold_drive_fail("bad-scalar");
    return v;
}
static void fold_drive_position(struct fold_drive_call *d, int car) {
    uint32_t out = d->ctx+96;
    if (car) FD(GET_CAR_COORDINATES,fd_state.car,out,out+4,out+8);
    else FD(GET_CHAR_COORDINATES,fd_state.ped,out,out+4,out+8);
    for (int i=0; i<3; ++i) {
        float v = rdf32(out+4*i);
        if (!isfinite(v) || fabsf(v)>10000.f) fold_drive_fail("bad-position");
        fd_state.pos[i]=v;
    }
}
static float fold_drive_distance(const float *a, const float *b) {
    float x=a[0]-b[0], y=a[1]-b[1], z=a[2]-b[2];
    return sqrtf(x*x+y*y+z*z);
}
static int fold_drive_vacant(struct fold_drive_call *d, float x, float y, float z, float w, float h) {
    return !FD(IS_AREA_OCCUPIED,FD_F(x-w),FD_F(y-h),FD_F(z-1),FD_F(x+w),FD_F(y+h),
               FD_F(z+2),0,1,1,0,0) && !d->failed;
}
static void fold_drive_assign(struct fold_drive_call *d, uint64_t now) {
    const float *p = fold_drive_goals[fd_state.goal];
    FD(TASK_CAR_DRIVE_TO_COORD_NOT_AGAINST_TRAFFIC,fd_state.ped,fd_state.car,
       FD_F(p[0]),FD_F(p[1]),FD_F(p[2]),FD_F(14.f),0,fd_state.model,1,FD_F(4.f),0);
    fd_state.assigned=now;
}

#ifdef GTA4_PASS953
#include "fold8_pass953.h"
#endif
#include "fold8_park.h"
#ifdef FOLD_STORY
#include "fold8_story.h"
#endif
static void fold_drive_step(struct fold_drive_call *d, uint64_t now) {
    struct fold_drive_state *s=&fd_state;
#ifdef FOLD_STORY
    if (s->story) {fold_story_step(d,now);return;}
#endif
    const float home[] = {892.438f,-499.805f,19.429f};
    const float x=957.025f, y=-634.25f, z=13.28125f;
    const float door[] = {x-2.25f,y-6.75f,z+1.05f};
    uint32_t expected;
    s->next=now+100;
    if (now >= s->deadline) {
#if defined(GTA4_MAC_VISUAL) && defined(GTA4_PASS953)
        GTA4_TRIAL_LOG("timeout stage=%u ms=%llu frame=%u", (unsigned)s->stage, (unsigned long long)now, s->frame);
#endif
        fold_drive_fail("phase-timeout");
        return;
    }
    if (!fold_trip_player(rd32(GVA(0x019C6F14u)))) { fold_drive_fail("no-player"); return; }
    uint32_t id=FD0(GET_PLAYER_ID);
    if (!fold_trip_ped(id,&expected) || fold_drive_out(d,FD_GET_PLAYER_CHAR,id)!=expected ||
        (s->ped && s->ped!=expected) || FD0(GET_CURRENT_EPISODE) || FD0(GET_MISSION_FLAG) ||
        FD0(IS_PAUSE_MENU_ACTIVE) || !FD(DOES_CHAR_EXIST,expected) || FD(IS_CHAR_DEAD,expected) ||
        FD(IS_CHAR_IN_WATER,expected) || FD(IS_WANTED_LEVEL_GREATER,id,0)) {
#if defined(GTA4_PASS953) && (defined(__ANDROID__) || defined(GTA4_MAC_VISUAL))
        if (s->pass953 && !d->failed && s->ped && FD(DOES_CHAR_EXIST,s->ped)) {
            int mission=!!FD0(GET_MISSION_FLAG), wanted=!!FD(IS_WANTED_LEVEL_GREATER,id,0);
            int dead=!!FD(IS_CHAR_DEAD,s->ped), water=!!FD(IS_CHAR_IN_WATER,s->ped);
            GTA4_TRIAL_LOG("world ms=%u mission=%d wanted=%d dead=%d water=%d",
                        pass953.game_ms,mission,wanted,dead,water);
        }
#endif
        fold_drive_fail("world-changed"); return;
    }
    uint32_t ped=s->ped=expected;
    s->id=id;
    if (s->stage<FD_ENTER && !FD(IS_CHAR_ON_FOOT,ped)) { fold_drive_fail("not-on-foot"); return; }
    uint32_t car=s->car;
    if (car && (!FD(DOES_VEHICLE_EXIST,car) || FD(IS_CAR_DEAD,car) ||
                FD(IS_CAR_IN_WATER,car) || FD(IS_CAR_ON_FIRE,car))) {
        fold_drive_fail("car-lost"); return;
    }
    if (car) {
        fold_drive_position(d,1);
        s->speed=fold_drive_scalar(d,FD_GET_CAR_SPEED);
        s->heading=fold_drive_scalar(d,FD_GET_CAR_HEADING);
        if (s->error) return;
    }
#ifdef GTA4_PASS953
    if (s->pass953) {
        fold_pass953_step(d,now,home);
        return;
    }
#endif
    switch (s->stage) {
    case FD_LOAD:
        fold_drive_position(d,0);
        if (s->error || fold_drive_distance(s->pos,home)>3.f) {fold_drive_fail("not-home");return;}
        if (!FD0(IS_INTERIOR_SCENE) || !FD0(IS_SCREEN_FADED_IN) || !FD(IS_PLAYER_CONTROL_ON,id) ||
            FD(IS_CHAR_WAITING_FOR_WORLD_COLLISION,ped)) return;
        if (s->park && !fold_park_handlers()) {fold_drive_fail("park-handler");return;}
        fold_drive_note("loaded",now);
        memcpy(GTA4_PTR(d->ctx+112),"SULTAN",7);
        s->model=FD(GET_HASH_KEY,d->ctx+112);
        if (s->model!=0x39DA2754u) {fold_drive_fail("model");return;}
        FD(REQUEST_MODEL,s->model); s->model_requested=1;
        FD(FORCE_TIME_OF_DAY,s->rainy ? 22 : 14,49);
        FD(FORCE_WEATHER_NOW,s->rainy ? 4 : 0); s->forced=1;
        FD(SET_RANDOM_SEED,128752);
        s->stage=FD_MODEL; s->deadline=now+8000; return;
    case FD_MODEL:
        if (!FD(HAS_MODEL_LOADED,s->model)) return;
        FD(DO_SCREEN_FADE_OUT_UNHACKED,350); s->hidden=1;
        s->stage=FD_FADE; s->deadline=now+3000; return;
    case FD_FADE:
        if (!FD0(IS_SCREEN_FADED_OUT)) return;
        FD(REQUEST_COLLISION_AT_POSN,FD_F(x),FD_F(y),FD_F(z));
        FD(LOAD_SCENE,FD_F(x),FD_F(y),FD_F(z));
        s->stage=FD_ROAD; s->next=now+320; s->deadline=now+8000; return;
    case FD_ROAD:
        fold_drive_position(d,0);
        if (s->error || fold_drive_distance(s->pos,home)>6.f) {fold_drive_fail("moved");return;}
        if (!fold_drive_vacant(d,door[0],door[1],z,.55f,.55f)) return;
        FD(SET_CHAR_COORDINATES_NO_OFFSET,ped,FD_F(door[0]),FD_F(door[1]),FD_F(door[2]));
        FD(SET_CHAR_HEADING,ped,FD_F(338.f)); FD(SET_CAM_BEHIND_PED,ped);
        s->stage=FD_WALK; s->next=now+360; s->deadline=now+9000; return;
    case FD_WALK:
        if (FD0(IS_INTERIOR_SCENE) || FD(IS_CHAR_WAITING_FOR_WORLD_COLLISION,ped)) return;
        fold_drive_position(d,0);
        if (s->error || fold_drive_distance(s->pos,door)>1.8f) {fold_drive_fail("street");return;}
        for (int i=0;i<(s->park ? 1 : 3);i++) {
            float cy=y+i*6.5f;
            if (!fold_drive_vacant(d,x,cy,z,1.6f,3.f)) continue;
            if (!FD(HAS_MODEL_LOADED,s->model)) {fold_drive_fail("model-unloaded");return;}
            fold_drive_note("door",now);
            uint32_t out=d->ctx+96;
            wr32(out,0);
            FD(CREATE_CAR,s->model,FD_F(x),FD_F(cy),FD_F(z+.55f),out,1);
            s->car=rd32(out);
            if (!s->car || !FD(DOES_VEHICLE_EXIST,s->car)) {fold_drive_fail("spawn");return;}
            FD(SET_CAR_HEADING,s->car,FD_F(0.f));
            FD(SET_CAR_ON_GROUND_PROPERLY,s->car);
            s->stage=FD_SETTLE; s->deadline=now+7500; return;
        }
        return;
    case FD_SETTLE:
        if (FD(IS_VEHICLE_ON_ALL_WHEELS,car) && !FD(IS_CAR_WAITING_FOR_WORLD_COLLISION,car) &&
            s->speed<.22f && fabsf(s->pos[2]-z)<1.5f &&
            fabsf(fold_drive_scalar(d,FD_GET_CAR_ROLL))<8 &&
            fabsf(fold_drive_scalar(d,FD_GET_CAR_PITCH))<12) ++s->stable;
        else s->stable=0;
        if (s->stable<6) return;
        if (fold_drive_out(d,FD_GET_DRIVER_OF_CAR,car)) {fold_drive_fail("occupied");return;}
        fold_drive_note("parked",now);
        FD(DO_SCREEN_FADE_IN_UNHACKED,500);
        s->stage=FD_VISIBLE; s->next=now+850; s->deadline=now+4000; return;
    case FD_VISIBLE:
        if (!FD0(IS_SCREEN_FADED_IN) || !FD(IS_PLAYER_CONTROL_ON,id)) return;
        s->hidden=0;
        FD(TASK_ENTER_CAR_AS_DRIVER,ped,car,14500); s->tasked=1;
        s->stable=0; s->stage=FD_ENTER; s->deadline=now+15500; return;
    case FD_ENTER:
        if (FD(IS_CHAR_SITTING_IN_CAR,ped,car) && fold_drive_out(d,FD_GET_DRIVER_OF_CAR,car)==ped &&
            FD(IS_VEHICLE_ON_ALL_WHEELS,car) && !FD(IS_CAR_WAITING_FOR_WORLD_COLLISION,car) &&
            s->speed<.3f) ++s->stable;
        else s->stable=0;
        if (s->stable<10) return;
        fold_drive_note("seat",now);
        s->stage=FD_DRIVING; s->start=s->sample=now; s->deadline=now+s->duration_ms+15000;
        memcpy(s->previous,s->pos,sizeof(s->pos));
        if (s->park) {s->next=now;return;}
        if (s->lap.enabled) {
            s->lap.since=now; s->lap.x=s->pos[0]; s->lap.y=s->pos[1];
        }
        fold_drive_assign(d,now);
        fold_drive_note("start",now);
        s->next=now+240; return;
    case FD_DRIVING: break;
    }
    if (!FD(IS_CHAR_IN_CAR,ped,car)) {fold_drive_fail("not-in-car");return;}
    if (fold_drive_out(d,FD_GET_DRIVER_OF_CAR,car)!=ped) {fold_drive_fail("driver-changed");return;}
    if (FD(IS_CAR_UPSIDEDOWN,car)) {fold_drive_fail("upside-down");return;}
    if (fabsf(fold_drive_scalar(d,FD_GET_CAR_ROLL))>=60) {fold_drive_fail("car-roll");return;}
    if (s->park) {
        /* A pause can skip the pump. Retain the full recording, flag
         * missing coverage at finish without diagnosing a frame stall. */
        if (now-s->sample>=500) s->park_gap=1;
        s->sample=now;
        if (s->speed >= .3f || fold_drive_distance(s->previous,s->pos) > .5f)
            fold_drive_fail("park-moved");
        else if (!s->error) fold_park_observe(d);
        s->next=now; /* At most one observation per new frame. */
        return;
    }
    uint64_t gap=now-s->sample;
    if (fold_drive_distance(s->previous,s->pos)>5.f+fmaxf(s->speed,s->previous_speed)*gap*.0015f) {
        fold_drive_fail("discontinuity");return;
    }
    s->streaming=FD(IS_CAR_WAITING_FOR_WORLD_COLLISION,car) ? s->streaming+gap : 0;
    if (s->streaming>=2500) {fold_drive_fail("streaming");return;}
    s->signal=!!FD(IS_CAR_STOPPED_AT_TRAFFIC_LIGHTS,car);
    if (s->signal) s->last_signal=now;
    if (s->speed>=.65f) s->stopped=0;
    else if (!s->stopped || fold_drive_distance(s->stop_pos,s->pos)>2.f) {
        s->stopped=now;
        memcpy(s->stop_pos,s->pos,sizeof(s->pos));
    }
    s->sample=now; s->previous_speed=s->speed; s->next=now+240;
    memcpy(s->previous,s->pos,sizeof(s->pos));
    fold_drive_note("drive",now);
    /* A retry, cycling lights and spinning wheels cannot reset this clock. */
    if (s->lap.enabled) {
        if (now-s->lap.since>78000) {fold_drive_fail("no-travel");return;}
        if (hypotf(s->pos[0]-s->lap.x,s->pos[1]-s->lap.y)>=23.f) {
            s->lap.since=now; s->lap.x=s->pos[0]; s->lap.y=s->pos[1];
        }
    }
    const float *pt=fold_drive_goals[s->goal];
    if (hypotf(s->pos[0]-pt[0],s->pos[1]-pt[1])<23 && now-s->assigned>1800) {
        if (s->lap.enabled && s->goal==6) s->goal=2;
        else s->goal=(s->goal+1)%(sizeof(fold_drive_goals)/sizeof(fold_drive_goals[0]));
        s->retries=0;
        fold_drive_assign(d,now);
    } else if (s->stopped && now-s->stopped>3*26000) {
        /* A green interval shorter than the 12 s grace can mask a standstill
         * indefinitely. Allow the full three attempts' time even at lights. */
        fold_drive_fail("road-blocked");
    } else if (s->stopped && now-s->stopped>26000 && !s->signal &&
               (!s->last_signal || now-s->last_signal>12000)) {
        if (s->retries>=2) {fold_drive_fail("road-blocked");return;}
        ++s->retries; s->stopped=0;
        fold_drive_assign(d,now);
    }
}
static void fold_drive_release(struct fold_drive_call *d) {
    struct fold_drive_state *s=&fd_state;
#ifdef FOLD_STORY
    if (s->story) {fold_story_release(d);return;}
#endif
#ifdef GTA4_PASS953
    if (s->pass953) fold_pass953_release(d);
#endif
    if (s->start && s->impact) fold_impact_release(d);
    if (s->hidden) FD(DO_SCREEN_FADE_IN_UNHACKED,350);
    int alive=s->car && FD(DOES_VEHICLE_EXIST,s->car);
    if (s->tasked && alive && !FD0(GET_MISSION_FLAG) && FD(DOES_CHAR_EXIST,s->ped) &&
        !FD(IS_CHAR_DEAD,s->ped) && FD(IS_CHAR_IN_CAR,s->ped,s->car) &&
        fold_drive_out(d,FD_GET_DRIVER_OF_CAR,s->car)==s->ped) FD(CLEAR_CHAR_TASKS,s->ped);
    if (s->forced) { FD0(RELEASE_TIME_OF_DAY); FD0(RELEASE_WEATHER); }
    if (alive) {
        wr32(d->ctx+96,s->car);
        FD(MARK_CAR_AS_NO_LONGER_NEEDED,d->ctx+96);
    }
    if (s->model_requested) FD(MARK_MODEL_AS_NO_LONGER_NEEDED,s->model);
}
#undef FD
#undef FD0
#undef FD_F

static void fold_drive_poll(CPU *c, uint64_t now) {
    struct fold_drive_state *s=&fd_state;
#ifdef FOLD_STORY
    /* A busy script, repeated frame or lost context can bypass the step. */
    if (s->story && story.held && now-s->sample>=500) {
        fold_drive_fail("story-gap");
        fold_drive_finish(now);
        return;
    }
#endif
    if (now<s->next) return;
    uint32_t frame=gta4_d3d9_get_frame_count();
    if (frame==s->frame && now<s->deadline) return;
    s->frame=frame;
    const uint32_t active=GVA(0x025454dcu);
    if (rd32(active)) {
        if (now>=s->deadline) {fold_drive_fail("script-busy");fold_drive_finish(now);}
        return;
    }
    uint32_t thread=fold_drive_thread();
    if (!thread) {fold_drive_fail("no-thread");fold_drive_finish(now);return;}
    fold_trip.busy=1;
    CPU *saved=malloc(sizeof(*saved));
    uint32_t bottom=0, top=saved ? gta4_stack_alloc(GTA4_MIN_THREAD_STACK_SIZE,&bottom) : 0;
    if (!top) {
        free(saved);
        fold_drive_fail("no-stack"); fold_drive_finish(now); fold_trip.busy=0; return;
    }
    memcpy(saved,c,sizeof(*saved));
    const uint32_t tib=c->fs_base, error=rd32(tib+GTA4_TIB_OFF_LAST_ERROR);
    uint32_t old[3];
    memcpy(old,GTA4_PTR(tib),sizeof(old));
    wr32(tib+GTA4_TIB_OFF_SEH,UINT32_MAX);
    wr32(tib+GTA4_TIB_OFF_STACK_BASE,top);
    wr32(tib+GTA4_TIB_OFF_STACK_LIMIT,bottom);
    struct fold_drive_call call={c,top-128,0};
    wr32(active,thread);
    fold_drive_step(&call,now);
    int finish=s->error || (s->start && now-s->start>=s->duration_ms);
    if (s->story) finish=s->error || s->story_result;
#ifdef GTA4_PASS953
    if (s->pass953) finish=s->error || s->complete;
#endif
    if (finish && !call.failed) fold_drive_release(&call);
    wr32(active,0);
    memcpy(c,saved,sizeof(*c));
    memcpy(GTA4_PTR(tib),old,sizeof(old));
    wr32(tib+GTA4_TIB_OFF_LAST_ERROR,error);
    gta4_stack_free(bottom,GTA4_MIN_THREAD_STACK_SIZE);
    free(saved);
    if (finish) fold_drive_finish(now);
    fold_trip.busy=0;
}
