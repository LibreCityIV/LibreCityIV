#pragma once
/* Only included in the CE Lab walk build, after the injected pad primitives.
 * Leave the underlying Android axes untouched. A new input event revokes the
 * overlay, even on a packet wrap or an intervening neutral sample. */
uint64_t gta4_monotonic_ms(void);
int gta4_win32_is_shutting_down(void);

static struct {
    uint64_t serial, stamp;
    int16_t lx, ly;
    unsigned reads;
    int active, closing;
    const char *error;
} walk_p1;
static _Thread_local uint64_t walk_snapshot;

static void walk_drop_locked(void) {
    if (walk_p1.active && g_xinput_packet_seq[0]==walk_p1.serial)
        pad_connected_locked(0,0,edge_now_ms());
    walk_p1.active=0;
}

void gta4_walk_close(void) {
    pthread_mutex_lock(&g_inj_lock);
    walk_p1.closing=1;
    if (walk_p1.active) walk_p1.error="walk-close";
    walk_drop_locked();
    pthread_mutex_unlock(&g_inj_lock);
}

void gta4_walk_reset(void) {
    pthread_mutex_lock(&g_inj_lock);
    walk_drop_locked();
    walk_p1.error=NULL;
    pthread_mutex_unlock(&g_inj_lock);
}

static int walk_live_locked(uint64_t now) {
    if (!walk_p1.active) return 0;
    if (walk_p1.serial!=g_xinput_packet_seq[0] || !g_inj_pads[0].connected)
        walk_p1.error="walk-replaced";
    else if (walk_p1.closing || gta4_win32_is_shutting_down())
        walk_p1.error="walk-close";
    else if (now-walk_p1.stamp>=220)
        walk_p1.error="walk-stale";
    if (walk_p1.error) walk_drop_locked();
    return walk_p1.active;
}

const char *gta4_walk_error(void) {
    pthread_mutex_lock(&g_inj_lock);
    walk_live_locked(gta4_monotonic_ms());
    const char *error=walk_p1.closing ? "walk-close" : walk_p1.error;
    pthread_mutex_unlock(&g_inj_lock);
    return error;
}

static int walk_match(const gta4_xinput_state_t *p) {
    return p->packet_number==(uint32_t)walk_p1.serial &&
           p->thumb_lx==walk_p1.lx && p->thumb_ly==-walk_p1.ly &&
           !p->thumb_rx && !p->thumb_ry && !p->left_trigger && !p->right_trigger && !p->buttons;
}

/* The caller has just taken the regular shaped XInput snapshot. Hold the
 * input lock only across its sixteen-byte guest write, never across dispatch.
 * A late reader cannot report a newer command as consumed. */
int gta4_walk_before_ce(const gta4_xinput_state_t *p) {
    if (!walk_snapshot) return 0;
    pthread_mutex_lock(&g_inj_lock);
    if (walk_live_locked(gta4_monotonic_ms()) && walk_p1.serial==walk_snapshot &&
        walk_match(p)) return 1;
    if (!walk_p1.error) walk_p1.error="walk-delivery";
    walk_drop_locked();
    pthread_mutex_unlock(&g_inj_lock);
    return -1;
}

void gta4_walk_after_ce(void) {
    ++walk_p1.reads;
    pthread_mutex_unlock(&g_inj_lock);
}

/* First publish only after observing the unoccupied slot at home. No retry.
 * Every subsequent pose retires exactly one command observed by the game. */
const char *gta4_walk_publish(uint64_t stamp, uint64_t expected, const gta4_xinput_state_t *pad,
                              float x, float y, int finish, unsigned *reads) {
    pthread_mutex_lock(&g_inj_lock);
    uint64_t now=gta4_monotonic_ms();
    const char *error=walk_p1.error;
    *reads=0;
    if (walk_p1.closing || gta4_win32_is_shutting_down()) error="walk-close";
    else if (now-stamp>=220) error="walk-stale";
    else if (!(x*x+y*y<=1.f)) error="walk-axes";
    else if (!error && !pad) {
        if (walk_p1.active || g_inj_pads[0].connected || expected!=g_xinput_packet_seq[0] || x || y)
            error="walk-busy";
        else {
            pad_connected_locked(0,1,edge_now_ms());
            g_inj_pads[0].ever=1;
            walk_p1.active=1;
            walk_p1.serial=g_xinput_packet_seq[0];
        }
    } else if (!error) {
        if (!walk_live_locked(now)) error=walk_p1.error ? walk_p1.error : "walk-replaced";
        else if (!walk_match(pad)) error="walk-sample";
        else if (!walk_p1.reads) error="walk-unread";
        else *reads=walk_p1.reads;
    }
    if (error || finish) walk_drop_locked();
    else {
        walk_p1.stamp=stamp;
        walk_p1.reads=0;
        walk_p1.lx=float_to_s16(x);
        walk_p1.ly=float_to_s16(y);
        if (pad) walk_p1.serial=++g_xinput_packet_seq[0];
    }
    pthread_mutex_unlock(&g_inj_lock);
    return error;
}
