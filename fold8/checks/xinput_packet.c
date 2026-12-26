/* Interleave one joystick event after the reader releases the input lock.
 * A state-only update between two reads must not reuse a packet number. */
#include <pthread.h>
static int update_after_unlock(pthread_mutex_t *lock);
#define pthread_mutex_unlock update_after_unlock
#include "../../runtime/input/sdl_rp6_input.c"
#undef pthread_mutex_unlock

static int pending;

static int update_after_unlock(pthread_mutex_t *lock) {
    int rc = pthread_mutex_unlock(lock);
    if (!rc && lock == &g_inj_lock && pending) {
        pending = 0;
        gta4_input_inject_pad_axis(0, 0, -1.0f);
    }
    return rc;
}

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
    puts("PASS: CE joystick axis and XInput packet are sampled together");
    return 0;
}
