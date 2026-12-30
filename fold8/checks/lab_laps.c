/* Drive the real private marker handler in the existing synthetic CE world. */
#define main drive_tests
#include "fold_drive.c"
#undef main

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
    lap_test(GO);
    puts("PASS lap21 retries, no displacement, failed return and continuous laps");
    return 0;
}
