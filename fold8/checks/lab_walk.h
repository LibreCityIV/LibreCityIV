/* Use CE's actual import shim and sixteen-byte output in a synthetic world.
 * The test seam can interrupt right after the regular SDL read. */
enum walk_test { WALK_OK, WALK_IDLE, WALK_BUSY, WALK_NO_READ, WALK_DISABLED, WALK_OVERDUE,
                 WALK_RACE, WALK_BUTTON, WALK_STILL, WALK_YAW, WALK_WRONG_SLOT, WALK_MISSION,
                 WALK_FOCUS, WALK_SAME, WALK_CLOSE, WALK_REPLAY, WALK_JUST_FRESH, WALK_SHUTDOWN };
static int interrupt_read;

static int sample_before_ce(int index, gta4_xinput_state_t *out) {
    int ok=gta4_sdl_get_xinput_state(index,out);
    int32_t direct[16];
    gta4_sdl_get_gamepad_state(index,NULL,NULL,(uint8_t *)direct,sizeof(direct));
    assert(!direct[0] && !direct[1]); /* No second, unacknowledged input path. */
    if (interrupt_read==WALK_RACE) gta4_input_inject_pad_axis(0,0,-1);
    if (interrupt_read==WALK_OVERDUE) now_ms+=170; /* Previous command is exactly 220 ms old. */
    if (interrupt_read==WALK_JUST_FRESH) now_ms+=169;
    if (interrupt_read==WALK_SHUTDOWN) shutdown_started=1;
    if (interrupt_read==WALK_CLOSE) gta4_walk_close();
    interrupt_read=0;
    return ok;
}
#define gta4_sdl_get_xinput_state sample_before_ce
#include "../../runtime/input/dinput8_xinput_shim.c"
#undef gta4_sdl_get_xinput_state

static gta4_xinput_state_t guest_read(int expect_ok) {
    CPU guest=cpu;
    guest.esp=0x40f800;
    uint32_t out=guest.esp+32;
    wr32(guest.esp+4,0);wr32(guest.esp+8,out);
    memset(GTA4_PTR(out),0xcd,16);
    shim_XInputGetState(&guest);
    assert(guest.esp==0x40f80c && guest.eax==(expect_ok ? 0 : ERROR_DEVICE_NOT_CONNECTED));
    gta4_xinput_state_t p;
    memcpy(&p,GTA4_PTR(out),16);
    assert(!p.buttons && !p.left_trigger && !p.right_trigger && !p.thumb_rx && !p.thumb_ry);
    if (!expect_ok) assert(!p.packet_number && !p.thumb_lx && !p.thumb_ly);
    return p;
}

static void check_walk_rows(int idle, unsigned delivered) {
    FILE *p=fopen("fold-p1.csv","r"), *d=fopen("fold-drive.csv","r");
    char row[256], witness[256];
    assert(p && d && fgets(row,sizeof row,p) && fgets(witness,sizeof witness,d));
    unsigned n=0, active=0, ms=0, goal=0, last_packet=0;
    float x=0, y=0;
    while (fgets(row,sizeof row,p)) {
        int lx,ly;
        unsigned frame, packet, reads, t, f;
        assert(sscanf(row,"%u,%u,%*u,%*f,%*f,%*f,%*f,%u,%d,%d,%u,%*f,%u,",
                      &ms,&frame,&packet,&lx,&ly,&reads,&goal)==7);
        assert(fgets(witness,sizeof witness,d) && sscanf(witness,"%*[^,],%u,%u,",&t,&f)==2);
        assert(ms==t && frame==f && reads==(n ? 1u : 0u));
        if (n>1) assert(packet==last_packet+1);
        assert(fabsf(lx-32767*x)<1 && fabsf(ly+32767*y)<1);
        assert(sscanf(row,"%*u,%*u,%*u,%*f,%*f,%*f,%*f,%*u,%*d,%*d,%*u,%*f,%*u,%f,%f",&x,&y)==2);
        active+=lx || ly;
        last_packet=packet;
        ++n;
    }
    assert(n && !x && !y && active==delivered && goal==(idle ? 0 : 9));
    if (idle) assert(ms>=44780 && ms<45000 && !active);
    assert(fgetc(d)==EOF && !fclose(p) && !fclose(d));
}

static void walk_case(int test, const char *expected, FILE *recording) {
    fold_teleport_reset();
    foot=FOOT_OK;
    cold=COLD;
    nav=entered=tasks=cleared=arrived=flag=instances=playing=outside=moves=0;
    wr32(MISSION_THREAD+12,2);wr8(0x01b6923c,0);wr32(0x01c2475c,0);
    wr16(BRAIN+0x2ec,7);wr8(BRAIN+0x2ee,7);
    wr32(PASSED_STAT,test==WALK_WRONG_SLOT ? 1 : 2);wr32(FAILED_STAT,0);
    gta4_input_set_pad_connected(0,test==WALK_BUSY);
    memcpy(at,home,sizeof(home));
    unlink("fold-p1.csv");unlink("fold-drive.csv");unlink("fold-drive.result");
    FILE *f=fopen("fold-drive","w");
    assert(f && fputs(test==WALK_IDLE ? "idle2" : "walk2",f)>=0 && !fclose(f));
    char line[256];
    if (recording) assert(fgets(line,sizeof(line),recording));
    now_ms=300;
    ++frames;
    fold_teleport_poll(&cpu,now_ms);
    assert(fd_state.story==(test==WALK_IDLE ? STORY_IDLE : STORY_WALK));
    unsigned delivered=0;
    yaw=-172;
    for (unsigned i=0;i<930 && !fold_trip.done;i++) {
        unsigned elapsed=50*i;
        int lx=0,ly=0;
        float heading=yaw;
        if (recording) {
            assert(fgets(line,sizeof(line),recording));
            assert(sscanf(line,"%*[^,],%u,%*u,%*u,%f,%f,%f,%f,%*u,%d,%d,",
                          &elapsed,&at[0],&at[1],&at[2],&yaw,&lx,&ly)==7);
            outside=!strncmp(line,"foot-out,",9) || !strncmp(line,"foot-stop,",10);
        }
        now_ms=400+elapsed+(test==WALK_JUST_FRESH && i>32 ? 169 : 0);
        ++frames;
        if (i==32) {
            if (test==WALK_MISSION) {flag=1;wr8(0x01b6923c,1);}
            if (test==WALK_BUTTON) gta4_input_inject_pad_button(0,0,1);
            if (test==WALK_FOCUS) gta4_input_clear_injected();
            if (test==WALK_SAME) gta4_input_inject_pad_axis(0,0,0.f);
            if (test==WALK_DISABLED) g_xinput_enabled=0;
            if (test==WALK_RACE || test==WALK_CLOSE || test==WALK_OVERDUE ||
                test==WALK_JUST_FRESH || test==WALK_SHUTDOWN) interrupt_read=test;
        }
        if (i && !(i==32 && (test==WALK_NO_READ || test==WALK_BUTTON || test==WALK_FOCUS))) {
            int ok=!interrupt_read || interrupt_read==WALK_JUST_FRESH;
            gta4_xinput_state_t p=guest_read(ok);
            g_xinput_enabled=1;
            if (recording) assert(abs(p.thumb_lx-lx)<=4 && abs(p.thumb_ly-ly)<=4);
            if (p.thumb_lx || p.thumb_ly) {
                ++delivered;
                if (!recording && test!=WALK_STILL) {
                    float a=heading*.01745329252f, x=p.thumb_lx/32767.f, y=-p.thumb_ly/32767.f;
                    at[0]+=.11f*(x*cosf(a)+y*sinf(a));
                    at[1]+=.11f*(x*sinf(a)-y*cosf(a));
                    if (at[1]<home[1]-5.3f && at[0]>home[0]-3.6f)
                        at[2]=fminf(at[2],fmaxf(15.3f,home[2]-(at[0]-home[0]+3.6f)));
                    outside=at[0]>home[0]+3.6f && at[2]<16;
                }
            }
        }
        if (!recording) yaw=test==WALK_YAW && i==32 ? NAN : remainderf(heading+5.25f,360.f);
        fold_teleport_poll(&cpu,now_ms);
        assert(!nav && !entered && !tasks && !cleared && !moves && !story.held && !story.added);
        assert(!memcmp(&cpu,&original,sizeof(cpu)) && !rd32(0x025454dc));
    }
    f=fopen("fold-drive.result","r");
    assert(fold_trip.done && f && fgets(line,sizeof(line),f) && !fclose(f));
    fprintf(stderr,"walk2 trial %u delivered=%u %s",test,delivered,line);
    assert(!strncmp(line,expected,strlen(expected)));
    if (test==WALK_IDLE || !strncmp(line,"OK ",3)) check_walk_rows(test==WALK_IDLE,delivered);
    if (recording) assert(fgetc(recording)==EOF);
    if (test==WALK_IDLE) assert(!delivered);
    if (test==WALK_OK || test==WALK_REPLAY) assert(delivered>200);
    gta4_xinput_state_t p;
    int connected=gta4_sdl_get_xinput_state(0,&p);
    if (test==WALK_RACE) assert(connected && p.thumb_lx==-32767 && !p.thumb_ly);
    else if (test==WALK_BUTTON) assert(connected && p.buttons && !p.thumb_lx && !p.thumb_ly);
    else if (test==WALK_BUSY || test==WALK_SAME)
        assert(connected && !p.thumb_lx && !p.thumb_ly);
    else assert(!connected);
    shutdown_started=foot=outside=cold=0;
    gta4_input_set_pad_connected(0,0);
}

static void walk_tests(void) {
    unlink("fold-drive.csv");unlink("fold-drive.result");
    FILE *old=fopen("fold-p1.csv","w");
    assert(old && !fclose(old));
    assert(!fold_story_marker(AT_FDCWD,"walk2") && !fold_story_marker(AT_FDCWD,"idle2"));
    assert(!unlink("fold-p1.csv") && fold_story_marker(AT_FDCWD,"walk2")==STORY_WALK);
    const char *file=getenv("GTA4_TEST_FOOT_REPLAY");
    if (file) {
        FILE *recording=fopen(file,"r");
        assert(recording);
        walk_case(WALK_REPLAY,"OK Roman2 walk 253=2 254=0 ",recording);
        fclose(recording);
    }
    walk_case(WALK_OK,"OK Roman2 walk 253=2 254=0 ",NULL);
    walk_case(WALK_IDLE,"FAIL foot-timeout\n",NULL);
    walk_case(WALK_BUSY,"FAIL walk-busy\n",NULL);
    walk_case(WALK_NO_READ,"FAIL walk-unread\n",NULL);
    walk_case(WALK_DISABLED,"FAIL walk-unread\n",NULL);
    walk_case(WALK_JUST_FRESH,"OK Roman2 walk 253=2 254=0 ",NULL);
    walk_case(WALK_SHUTDOWN,"FAIL walk-close\n",NULL);
    walk_case(WALK_OVERDUE,"FAIL walk-stale\n",NULL);
    walk_case(WALK_RACE,"FAIL walk-replaced\n",NULL);
    walk_case(WALK_BUTTON,"FAIL walk-replaced\n",NULL);
    walk_case(WALK_STILL,"FAIL walk-stalled\n",NULL);
    walk_case(WALK_YAW,"FAIL story-camera\n",NULL);
    walk_case(WALK_WRONG_SLOT,"FAIL stats-changed\n",NULL);
    walk_case(WALK_MISSION,"FAIL stats-world\n",NULL);
    walk_case(WALK_FOCUS,"FAIL walk-focus\n",NULL);
    walk_case(WALK_SAME,"FAIL walk-replaced\n",NULL);
    walk_case(WALK_CLOSE,"FAIL walk-close\n",NULL);
}
