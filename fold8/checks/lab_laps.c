/* Drive the real private marker handler in the existing synthetic CE world. */
#include <stdarg.h>
static void scene_log(const char *fmt, ...) __attribute__((format(printf,1,2)));
#define FOLD_SCENE_LOG scene_log
#define main drive_tests
#include "fold_drive.c"
#undef main

static unsigned light, descent, last_light, missing;
static void scene_log(const char *fmt, ...) {
    char line[256];
    va_list ap;
    va_start(ap,fmt);
    int n=vsnprintf(line,sizeof(line),fmt,ap);
    va_end(ap);
    assert(n>0 && n<(int)sizeof(line) && fd_state.lap.enabled);
    unsigned frame, goal;
    unsigned long long ms;
    if (strstr(line,"missing=park-root")) {++missing;return;}
    assert(sscanf(line,"frame=%u ms=%llu goal=%u",&frame,&ms,&goal)==3);
    assert(frame==frames && ms==now_ms-fd_state.start && goal==fd_state.goal);
    assert(strstr(line,"weather=3 minute=1107 cam=11.00,12.00,13.00 rot=-30.00,-29.00,-28.00 "
                       "fov=62.00 other_vehicle_slots=2"));
    if (goal==4) {
        assert(now_ms-last_light>=1000);
        last_light=now_ms; ++light;
    } else {assert(goal==6); ++descent;}
}

enum case_id { RETRY_LIGHT, WHEEL_SPIN, RETURN, GO };
static void lap_test(enum case_id which) {
    fold_teleport_reset();
    frames=moves=tasks=cleared=entered=hidden=forced=released=0;
    velocity=0;
    trial=which==GO ? TRAFFIC : GOOD;
    memcpy(at,home,sizeof(home));
    unlink("fold-drive.csv");
    FILE *f=fopen("fold-drive","w");
    assert(f && fputs("lap21",f)>=0 && !fclose(f));
    unsigned loops=0, stalled=0;
    for (now_ms=300;now_ms<1285000 && !fold_trip.done;now_ms+=50) {
        ++frames;
        if (tasks) {
            if (which==RETRY_LIGHT && tasks==2) trial=CYCLING_LIGHT;
            if (which==GO || (which==RETURN && tasks<8)) {
                if (which!=GO || now_ms>=50000) {
                    const float *pt=fold_drive_goals[fd_state.goal];
                    float dist=fold_drive_distance(pt,car);
                    velocity=4.f;
                    if (dist>.2f) for (int i=0;i<3;i++) car[i]+=.2f*(pt[i]-car[i])/dist;
                }
            } else {
                if (!stalled) stalled=now_ms;
                velocity=which==WHEEL_SPIN ? 4.f : 0.f;
            }
        }
        unsigned previous=fd_state.goal;
        fold_teleport_poll(&cpu,now_ms);
        if (previous==6 && fd_state.goal==2) ++loops;
        assert(!rd32(0x025454dc) && !memcmp(&cpu,&original,sizeof(cpu)));
        assert(FS_RD32(&cpu,GTA4_TIB_OFF_LAST_ERROR)==88);
    }
    assert(fold_trip.done && fd_state.dir<0 && access("fold-drive",F_OK));
    assert(!hidden && moves==1 && cleared==1 && forced==3 && released==3);
    char line[160];
    f=fopen("fold-drive.result","r");
    assert(f && fgets(line,sizeof(line),f) && !fclose(f));
    if (which==GO) {
        assert(!strncmp(line,"OK 769 ",7) && loops>=2);
    } else {
        assert(!strcmp(line,"FAIL no-travel\n"));
        assert(stalled && now_ms-stalled<79000);
        if (which==RETURN) assert(loops==1);
        if (which==RETRY_LIGHT) assert(tasks==2);
    }
}

int main(void) {
    drive_tests();
    lap_test(RETRY_LIGHT);
    lap_test(WHEEL_SPIN);
    lap_test(RETURN);
    seeds=0;
    lap_test(GO);
    assert(!light && !descent && !missing && seeds==1);
    uint32_t visits=tasks;
    FILE *before=fopen("fold-drive.csv","r");
    assert(before && !mkdir("com.gta4recomp.fold8.lab",0700) && !chdir("com.gta4recomp.fold8.lab"));
    assert(!mkdir("files",0700) && !chdir("files"));
    char cwd[4096];
    assert(getcwd(cwd,sizeof(cwd)) && !setenv("GTA4_FOLD_FILES",cwd,1));
    lap_test(GO);
    assert(light && descent && !missing && seeds==2 && tasks==visits);
    FILE *after=fopen("fold-drive.csv","r");
    assert(after);
    int byte;
    while ((byte=fgetc(before))!=EOF) assert(byte==fgetc(after));
    assert(fgetc(after)==EOF && feof(before) && feof(after));
    assert(!fclose(before) && !fclose(after));
    wr8(CAM_TAG+1,0x80);
    lap_test(GO);
    assert(missing && seeds==3 && tasks==visits);
    puts("PASS lap21 retries, no displacement, failed return and continuous laps");
    return 0;
}
