/* Interleave one joystick event after the reader releases the input lock.
 * A state-only update between two reads must not reuse a packet number. */
#include <pthread.h>
static int update_after_unlock(pthread_mutex_t *lock);
#define pthread_mutex_unlock update_after_unlock
#include "../../runtime/input/sdl_rp6_input.c"
#undef pthread_mutex_unlock

static int pending;
static gta4_xinput_state_t *sample;

static int update_after_unlock(pthread_mutex_t *lock) {
    int rc = pthread_mutex_unlock(lock);
    if (!rc && lock == &g_inj_lock && pending) {
        pending = 0;
        gta4_input_inject_pad_axis(0, 0, -1.0f);
    }
    if (!rc && lock == &g_inj_lock && sample) {
        gta4_xinput_state_t *dst = sample;
        sample = NULL;
        if (!gta4_sdl_get_xinput_state(0, dst)) abort();
    }
    return rc;
}

#if defined(GTA4_FOLD8_CE) && defined(__ANDROID__)
/* The joystick serial belongs to the slot, not the physical controller.
 * Reuse the low XInput packet deliberately after a disconnect. */
static void check_lab_motion(void) {
    gta4_xinput_state_t p;
    for (int action=GTA4_LAB_REVERSE_LEFT;action<=GTA4_LAB_BRAKE;action++) {
        gta4_input_clear_injected();
        uint64_t before=gta4_input_p1_serial();
        gta4_input_set_pad_connected(0,0);
        if (gta4_input_lab_p1(before,action) ||
            gta4_input_lab_p1(gta4_input_p1_serial(),action) ||
            gta4_sdl_get_xinput_state(0,&p)) abort();
        uint64_t absent=gta4_input_p1_serial();
        if (!gta4_input_lab_p1_connected(absent,1)) abort();
        gta4_input_set_pad_connected(0,0);
        if (gta4_input_lab_p1_connected(absent,1)) abort();
        gta4_input_set_pad_connected(0,1);
        if (gta4_input_lab_p1_connected(absent+1,0)) abort();
        pthread_mutex_lock(&g_inj_lock);
        g_xinput_packet_seq[0]=before+(1ull<<32);
        pthread_mutex_unlock(&g_inj_lock);
        if (!gta4_sdl_get_xinput_state(0,&p) || p.packet_number!=(uint32_t)before ||
            gta4_input_lab_p1(before,action) || gta4_input_lab_p1_connected(before,0)) abort();
        uint64_t current=gta4_input_p1_serial();
        if (!gta4_input_lab_p1(current,action) || !gta4_sdl_get_xinput_state(0,&p) ||
            p.left_trigger!=((action==GTA4_LAB_REVERSE_LEFT || action==GTA4_LAB_REVERSE) ? 255 : 0) ||
            p.right_trigger!=(action==GTA4_LAB_BRAKE ? 255 : 0) ||
            p.thumb_lx!=((action==GTA4_LAB_REVERSE_LEFT || action==GTA4_LAB_COAST_LEFT) ? -32767 : 0)) abort();
        gta4_input_inject_pad_button(0,0,1);
        if (gta4_input_lab_p1(current+1,GTA4_LAB_NEUTRAL) ||
            !gta4_sdl_get_xinput_state(0,&p) || !p.buttons || p.thumb_lx ||
            p.left_trigger || p.right_trigger) abort();
        /* Simulate a competing input exactly as the guarded write unlocks. */
        gta4_input_clear_injected();
        current=gta4_input_p1_serial();
        pending=1;
        if (!gta4_input_lab_p1(current,action) || pending ||
            !gta4_sdl_get_xinput_state(0,&p) || p.thumb_lx!=-32767 ||
            p.left_trigger || p.right_trigger || gta4_input_lab_p1(current+1,action)) abort();
    }
}
#endif

int main(void) {
    gta4_xinput_state_t a, b, c;
    gta4_input_inject_pad_axis(0, 0, 1.0f);
    if (!gta4_sdl_get_xinput_state(0, &a)) return 1;
    pending = 1;
    if (!gta4_sdl_get_xinput_state(0, &b) || pending) return 1;
    if (!gta4_sdl_get_xinput_state(0, &c)) return 1;
    if (a.thumb_lx != 32767 || c.thumb_lx != -32767 || a.packet_number == c.packet_number)
        return 1;
    if ((b.thumb_lx != a.thumb_lx || b.packet_number != a.packet_number) &&
        (b.thumb_lx != c.thumb_lx || b.packet_number != c.packet_number)) {
        fprintf(stderr, "XInput packet:axis mismatch %u:%d %u:%d %u:%d\n",
                a.packet_number, a.thumb_lx, b.packet_number, b.thumb_lx, c.packet_number, c.thumb_lx);
        return 1;
    }
    /* Poll at the first unlock during a turn. Digital L2 stays held. */
    const float axes[6] = {1, .5f, -1, -.5f, -1, .5f};
    gta4_input_inject_pad_axis(0, 4, 1.0f);
    if (!gta4_sdl_get_xinput_state(0, &c)) return 1;
    sample = &a;
    gta4_input_inject_pad_motion(0, axes, -1, 1, 4500);
    if (sample || a.packet_number != c.packet_number + 1 ||
        a.thumb_lx != 32767 || a.thumb_ly != -16384 ||
        a.thumb_rx != -32767 || a.thumb_ry != 16384 ||
        a.left_trigger != 255 || a.right_trigger != 127 ||
        a.buttons != (GTA4_XINPUT_DPAD_UP | GTA4_XINPUT_DPAD_RIGHT)) return 1;
    if (!gta4_sdl_get_xinput_state(0, &b) || b.packet_number != a.packet_number) return 1;

    gta4_input_inject_pad_motion(0, axes, -1, -1, 4500);
    gta4_input_edge_ev_t edges[3];
    if (gta4_sdl_pop_pad_events(0, edges, 3, 0) != 2 ||
        edges[0].ofs != 0x3b || edges[0].data != 0x80 ||
        edges[1].ofs != 0x20 || edges[1].data != 4500) return 1;
    /* Focus loss can precede native pause. Read at the first unlock. */
    const float neutral[6] = {0};
    sample = &c;
    gta4_input_inject_pad_motion(0, neutral, 0, 0, -1);
    if (sample || c.buttons || c.thumb_lx || c.thumb_ly || c.thumb_rx || c.thumb_ry ||
        c.left_trigger || c.right_trigger) return 1;
    gta4_input_set_pad_connected(1, 0);
    gta4_input_clear_injected();
    if (gta4_sdl_get_gamepad_count() != 1 || gta4_sdl_get_xinput_state(1, &b) ||
        !gta4_sdl_get_xinput_state(0, &b) || b.packet_number != c.packet_number + 1) return 1;
#if defined(GTA4_FOLD8_CE) && defined(__ANDROID__)
    check_lab_motion();
#endif
    puts("PASS: CE joystick axes, trigger edges and D-pad share one XInput snapshot");
    return 0;
}
