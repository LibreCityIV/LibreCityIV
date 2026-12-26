/* Menu timing and home guard in isolation. No game data or rendering needed. */
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static int held, presses, player, busy;
static uint32_t frame;
static float position[3];
static uint32_t gta4_d3d9_get_frame_count(void) { return frame; }
static int fold_trip_ped(uint32_t id, uint32_t *p) {
    (void)id;
    *p = 1;
    return player;
}
static uint32_t fold_trip_player(uint32_t id) { (void)id; return 0x1000; }
static int pass953_cam_idle(void) { return !busy; }
static float fold_drive_distance(const float *a, const float *b) {
    return hypotf(hypotf(a[0]-b[0], a[1]-b[1]), a[2]-b[2]);
}

#define GVA(n) (n)
static uint32_t rd32(uint32_t addr) {
    if (addr == 0x1598) return 0x2000;
    if (addr == 0x2020) return 0x3000;
    return 0;
}
static uint16_t rd16(uint32_t addr) { (void)addr; return 1; }
static uint8_t rd8(uint32_t addr) { (void)addr; return 0; }
static float rdf32(uint32_t addr) {
    assert(addr >= 0x3030 && addr <= 0x3038);
    return position[(addr-0x3030)/4];
}
#define GTA4_TRIAL_LOG(...) ((void)0)

#include "../../runtime/win32/fold8_visual.h"
#include "../../runtime/win32/fold8_visual_camera.h"

void gta4_input_inject_key(uint8_t key, int down) {
    assert(key == GTA4_DIK_RETURN && down != held);
    held = down;
    presses += held;
}
int main(void) {
    assert(!unsetenv("GTA4_MAC_MANUAL"));
    int dir = open(".", O_RDONLY | O_DIRECTORY);
    assert(dir >= 0 && fold_visual_ready(dir, 0) && !held);
    int f = openat(dir, "fold-pass953", O_WRONLY | O_CREAT | O_EXCL, 0600);
    assert(f >= 0 && !close(f));
    frame = 2;
    assert(!fold_visual_ready(dir, 200) && !held);
    frame = 20;
    assert(!fold_visual_ready(dir, 2000) && held);
    fold_visual_release(2100);
    assert(held);
    frame = 21;
    fold_visual_release(2200);
    assert(!held && presses == 1);
    assert(!fold_visual_ready(dir, 5000) && held);
    fold_visual_reset();
    assert(!held && presses == 2);
    assert(!setenv("GTA4_MAC_MANUAL","1",1));
    assert(!fold_visual_ready(dir, 6000) && !fold_visual_ready(dir, 9000));
    assert(!held && presses == 2);
    player = 1;
    assert(!fold_visual_ready(dir, 9200));
    memcpy(position, (float[]){892.438f,-499.805f,19.429f}, sizeof(position));
    assert(!fold_visual_ready(dir, 10000));
    frame += 5;
    assert(!fold_visual_ready(dir, 12000));
    frame += 4;
    busy = 1;
    assert(!fold_visual_ready(dir, 12100));
    busy = 0;
    assert(!fold_visual_ready(dir, 12400));
    frame += 10;
    assert(fold_visual_ready(dir, 14300));
    assert(!held && !unlinkat(dir, "fold-pass953", 0));
    struct fold_visual_camera camera = {.base={1.f,2.f,3.f}, .subject={4.f,5.f,6.f}};
    assert(fold_visual_command(dir,camera.command) && fold_visual_offset(&camera));
    assert(camera.eye[2]==3.f && camera.target[1]==5.f);
    FILE *stream=fopen("camera.txt","wx");
    assert(stream && fputs("0 100 -600 -25 0 0 340\n",stream)>=0 && !fclose(stream));
    assert(fold_visual_command(dir,camera.command) && fold_visual_offset(&camera));
    assert(fabsf(camera.eye[2]-2.4f)<1e-5f && camera.command[6]==340);
    assert(fabsf(camera.target[0]-3.975f)<1e-5f && camera.base[2]==3.f);
    const char *invalid[]={"","0 0 -601 0 0 0 0","0 0 0 0 0 0 701","0 0 0 0 0 0 0\nextra","0 0 0 0 0 0 12"};
    for (unsigned i=0;i<sizeof(invalid)/sizeof(*invalid);i++) {
        stream=fopen("camera.txt","w");
        assert(stream && fputs(invalid[i],stream)>=0 && !fclose(stream));
        assert(!fold_visual_command(dir,camera.command));
    }
    assert(!unlink("camera.txt") && !symlink("missing","camera.txt"));
    assert(!fold_visual_command(dir,camera.command) && !unlink("camera.txt"));
    assert(!close(dir));
    return 0;
}
