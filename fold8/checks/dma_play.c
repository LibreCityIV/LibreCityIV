/* Use OpenAL Soft's synchronous loopback. No game inputs or physical audio device. */
#ifdef NDEBUG
#error "This check needs assertions"
#endif
#define AL_ALEXT_PROTOTYPES
#include "../../runtime/audio/dsound_openal_shim.c"
#include <assert.h>
#include <sys/mman.h>

uint8_t *g_gta4_mem_base;
int gta4_sched_pin_role(gta4_thread_role_t role) { (void)role; return 0; }

static ALint offset(ALuint src) {
    ALint x = -1;
    alGetSourcei(src, AL_SAMPLE_OFFSET, &x);
    assert(alGetError() == AL_NO_ERROR);
    return x;
}

static void check_recovery(uint64_t stale, uint64_t stopped, uint64_t refills,
                           uint64_t requested, uint64_t queued) {
    gta4_audio_dma_stats_t stats;
    gta4_audio_get_dma_stats(&stats);
    assert(stats.underruns == stale + refills);
    assert(g_dma_recovery.stale_pulls == stale && g_dma_recovery.al_stopped == stopped);
    assert(g_dma_recovery.stop_refills == refills);
    assert(g_dma_recovery.silence_requested == requested && g_dma_recovery.silence_queued == queued);
}

static void check_report(void) {
    FILE *f = tmpfile();
    assert(f);
    dma_report_locked(f);
    rewind(f);
    char line[512];
    assert(fgets(line, sizeof(line), f) && fgetc(f) == EOF);
    assert(!strncmp(line, "[audio/dma] rms_dbfs=", sizeof("[audio/dma] rms_dbfs=") - 1));
    assert(strstr(line, " underruns=2 out_of_order=0 deadlocks=0 al_err=0"
                        " stale_pulls=1 al_stopped=1 stop_refills=1"
                        " silence_requested=5 silence_queued=5 output_xruns=na\n"));
    fclose(f);
}

static void drain(ds_buffer_t *b, int expect_marker) {
    float out[256 * 6 * 2];
    assert(b->al_q_count == 6);
    alcRenderSamplesSOFT(g_al_device, out, 256 * 6);
    if (expect_marker) {
        /* Verify at the loopback mixer, downstream of submission. Allow
         * mixer latency at both edges of the first 256-frame buffer. */
        int heard = 0;
        for (unsigned i = 0; i < 512 * 2; i++) heard |= fabsf(out[i]) > 0.05f;
        assert(heard);
        for (unsigned i = 1024 * 2; i < 1536 * 2; i++) assert(fabsf(out[i]) < 0.001f);
    }
    ALint state = 0;
    alGetSourcei(b->al_source, AL_SOURCE_STATE, &state);
    assert(state == AL_STOPPED);
    reclaim_stream_buffers_locked(b);
    assert(!b->al_q_count && !g_dma_al_err);
}

static void check_restarts(ds_buffer_t *b) {
    drain(b, 1);
    /* With no queue there is no state query. A full refill then sees a
     * stopped source but needs no extra silence and charges no underrun. */
    dma_restart_locked(b, 0);
    check_recovery(1, 1, 1, 5, 5);
    for (int i = 0; i < 6; ++i) {
        b->dma_slice_fresh[b->dma_pull_pos / b->dma_slice_bytes] = 1;
        assert(dma_pull_one_slice_locked(b, 1));
    }
    dma_restart_locked(b, 0);
    check_recovery(1, 2, 1, 5, 5);
    alSourcePause(b->al_source);
    dma_restart_locked(b, 6);
    check_recovery(1, 2, 1, 5, 5);
    drain(b, 0);

    /* Both causes can coincide. A missing slot limits the silence added. */
    assert(dma_pull_one_slice_locked(b, 1));
    unsigned gap = (b->al_q_tail + 2) % GTA4_DS_STREAM_QUEUE_BUFS;
    ALuint saved = b->al_queue_bufs[gap];
    b->al_queue_bufs[gap] = 0;
    dma_restart_locked(b, 0);
    b->al_queue_bufs[gap] = saved;
    assert(b->al_q_count == 3 && !g_dma_al_err);
    check_recovery(2, 3, 2, 10, 7);
    /* Another observation of the same stop, not a distinct outage. */
    dma_restart_locked(b, 0);
    assert(b->al_q_count == 6 && !g_dma_al_err);
    check_recovery(2, 4, 3, 13, 10);

    /* A rejected AL submission still advances the legacy software queue.
     * Use a disposable copy so the normal resume check keeps a valid ring. */
    ds_buffer_t bad = *b;
    assert(!alIsBuffer(UINT32_MAX));
    bad.al_queue_bufs[bad.al_q_tail] = UINT32_MAX;
    assert(!dma_prime_silence_locked(&bad, 1));
    ALint actual = 0;
    alGetSourcei(b->al_source, AL_BUFFERS_QUEUED, &actual);
    assert(actual == 6 && bad.al_q_count == 7 && g_dma_al_err == 1);
    assert(alGetError() == AL_NO_ERROR);
}

static int pause_on_query(uint32_t event) {
    assert(event == 7 || event == 8);
    gta4_audio_set_paused(1);
    return 0;
}

static void check_admission(ds_buffer_t *b) {
    b->dma_ring_count = 2;
    b->dma_ring_notifies[0].event_handle = 7;
    b->dma_ring_notifies[1].event_handle = 8;
    b->dma_next_notify_idx = 0;
    b->dma_notify_credits = 1;
    dma_fire_cand_t c = {.buf = b, .gen = b->gen, .ring_count = 2,
                         .ring_events = {7, 8}, .next_ev = 7};
    uint64_t before = g_notify_events_fired;
    gta4_audio_register_event_query_hook(pause_on_query);
    dma_dispatch_notification(&c);
    assert(gta4_audio_is_paused() && b->dma_notify_credits == 1 && !b->dma_next_notify_idx);
    gta4_audio_register_event_query_hook(NULL);
    gta4_audio_set_paused(0);
    g_dma_stop = 1;
    dma_dispatch_notification(&c);
    assert(g_notify_events_fired == before && b->dma_notify_credits == 1);
    g_dma_stop = 0;
    dma_dispatch_notification(&c);
    assert(g_notify_events_fired == before + 1 && !b->dma_notify_credits && b->dma_next_notify_idx == 1);
}

/* Block the real DMA worker inside a fake device start, without using a
 * speaker. A new BACK, HOME or Stop may arrive before the call completes. */
#include <stdatomic.h>
static atomic_int entered, ready;
static void wait_ms(void) { nanosleep(&(struct timespec){0,1000000}, NULL); }
int gta4_heap_free(uint32_t p) { assert(p == 0x10000); return 1; }
static void ALC_APIENTRY park_device(ALCdevice *d) { assert(d == g_al_device); }
static void ALC_APIENTRY resume_device(ALCdevice *d) {
    assert(pthread_equal(pthread_self(), g_dma_thread) && d == g_al_device);
    int call = atomic_fetch_add(&entered, 1) + 1;
    while (atomic_load(&ready) < call) wait_ms();
}
static void *close_during_start(void *unused) {
    (void)unused;
    gta4_audio_shutdown();
    return NULL;
}
static void check_resume(ds_buffer_t *b) {
    alarm(12);
    g_dma_started = 0;
    assert(b->playing);
    g_al_inited = 1;
    p_alcDevicePauseSOFT = park_device;
    p_alcDeviceResumeSOFT = resume_device;
    gta4_audio_set_paused(1);
    assert(!gta4_audio_resume_on_dma());
    pthread_mutex_lock(&g_al_lock);
    ensure_dma_thread_locked();
    g_notify_active_streams = 1;
    pthread_mutex_unlock(&g_al_lock);
    assert(!gta4_audio_resume_on_dma());
    pthread_mutex_lock(&g_al_lock);
    g_notify_active_streams = 0;
    pthread_mutex_unlock(&g_al_lock);
    ALint before = offset(b->al_source);
    for (int i = 1; i <= 4; ++i) {
        gta4_audio_set_paused(1);
        assert(gta4_audio_resume_on_dma());
        while (atomic_load(&entered) < i) wait_ms();
        assert(gta4_audio_is_paused()); /* The lock is free during restart. */
        assert(gta4_audio_resume_on_dma()); /* coalesce */
        if (i == 4) {
            pthread_t t;
            assert(!pthread_create(&t,NULL,close_during_start,NULL));
            for (;;) {
                pthread_mutex_lock(&g_al_lock);
                int closing = g_dma_stop;
                pthread_mutex_unlock(&g_al_lock);
                if (closing) break;
                wait_ms();
            }
            atomic_store(&ready,i);
            assert(!pthread_join(t,NULL) && !g_al_device && !g_dma_started);
            break;
        }
        if (i > 1) gta4_audio_set_paused(1);
        if (i > 1) {
            /* The output can call back before its start returns. */
            float out[192*2] = {0};
            alcRenderSamplesSOFT(g_al_device,out,192);
            ALint cursor = offset(b->al_source);
            if (cursor != before)
                fprintf(stderr,"muted cursor moved %d -> %d\n",before,cursor);
            assert(cursor == before);
        }
        if (i == 3) assert(gta4_audio_resume_on_dma());
        atomic_store(&ready,i);
        for (;;) {
            pthread_mutex_lock(&g_al_lock);
            int busy = g_resume_busy || g_resume_wanted;
            pthread_mutex_unlock(&g_al_lock);
            if (!busy) break;
            wait_ms();
        }
        ALfloat gain = -1;
        alGetListenerf(AL_GAIN,&gain);
        assert(gta4_audio_is_paused() == (i == 2));
        assert(gain == (i == 2 ? 0.f : 1.f));
        pthread_mutex_lock(&g_al_lock);
        ALint st;
        alGetSourcei(b->al_source,AL_SOURCE_STATE,&st);
        assert(st == AL_PLAYING);
        assert(offset(b->al_source) == before && b->al_q_count >= 6);
        pthread_mutex_unlock(&g_al_lock);
    }
    assert(atomic_load(&entered) == 4);
    alarm(0);
}

int main(void) {
    const uint32_t obj = GTA4_COM_ARENA_BASE, sp = 0x12000;
    g_gta4_mem_base = mmap(NULL, obj + 16384, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    assert(g_gta4_mem_base != MAP_FAILED);
    const ALCint attrs[] = {ALC_FORMAT_CHANNELS_SOFT, ALC_STEREO_SOFT,
        ALC_FORMAT_TYPE_SOFT, ALC_FLOAT_SOFT, ALC_FREQUENCY, 48000, 0};
    g_al_device = alcLoopbackOpenDeviceSOFT(NULL);
    assert(g_al_device);
    g_al_ctx = alcCreateContext(g_al_device, attrs);
    assert(g_al_ctx && alcMakeContextCurrent(g_al_ctx));

    ds_buffer_t *b = &g_ds_sec[0];
    b->used = b->gen = b->is_dma_ring = b->is_streaming = 1;
    b->channels = b->src_channels = 2;
    b->src_block_align = 4;
    b->sample_rate = 48000;
    b->al_format = AL_FORMAT_STEREO16;
    b->guest_buf_va = 0x10000;
    b->dma_slice_count = 7;
    b->dma_slice_bytes = 1024;
    b->buf_bytes = 7168;
    alGenSources(1, &b->al_source);
    alGenBuffers(GTA4_DS_STREAM_QUEUE_BUFS, b->al_queue_bufs);
    g_dma_started = 1; /* Step synchronously. */
    wr32(obj + 8, DS_OBJ_BUF << 16);
    wr32(obj + 12, b->gen);
    wr32(sp + 4, obj);
    wr32(sp + 16, DSBPLAY_LOOPING);
    CPU c = {.esp = sp};
    dsbuf_Play(&c);
    assert(b->al_q_count == 8);
    check_recovery(0, 0, 0, 0, 0);
    /* A secondary format change would mix incompatible queued OpenAL buffers.
     * The same PCM request must still reach a primary buffer. */
    const uint32_t wfx = 0x13000;
    wr16(wfx, 1); wr16(wfx + 2, 1); wr32(wfx + 4, 44100);
    wr32(wfx + 8, 88200); wr16(wfx + 12, 2); wr16(wfx + 14, 16);
    wr32(sp + 8, wfx);
    c.esp = sp;
    dsbuf_SetFormat(&c);
    assert(c.eax == 0x88780032u && b->sample_rate == 48000 &&
           b->src_channels == 2 && b->al_format == AL_FORMAT_STEREO16);
    g_ds_primary.used = g_ds_primary.gen = g_ds_primary.is_primary = 1;
    wr32(obj + 8, (DS_OBJ_BUF << 16) | 0xffffu);
    c.esp = sp;
    dsbuf_SetFormat(&c);
    assert(c.eax == DS_OK && g_ds_primary.sample_rate == 44100 &&
           g_ds_primary.src_channels == 1 && g_ds_primary.al_format == AL_FORMAT_MONO16);
    wr32(obj + 8, DS_OBJ_BUF << 16);
    wr32(sp + 8, 0);
    float samples[384 * 2];
    alcRenderSamplesSOFT(g_al_device, samples, 384);
    ALint before = offset(b->al_source);
    uint64_t tick = b->dma_last_tick_ns;
    assert(b->looping);
    wr32(sp + 16, 0);
    c.esp = sp;
    dsbuf_Play(&c);
    ALint after = offset(b->al_source);
    int preserved = b->dma_last_tick_ns == tick && !b->looping;
    c.esp = sp;
    dsbuf_Stop(&c);
    c.esp = sp;
    dsbuf_Play(&c);
    ALint resumed = offset(b->al_source);
    c.esp = sp;
    wr32(sp + 8, b->buf_bytes - 1);
    dsbuf_SetCurrentPosition(&c);
    uint32_t pos = b->dma_pull_pos;
    assert(dma_pull_one_slice_locked(b, 1));
    dma_restart_locked(b, 8);
    check_recovery(1, 0, 0, 0, 0);
    printf("Play=%d->%d resume=%d seek=%u pulled=%llu\n", before, after, resumed, pos,
           (unsigned long long)b->dma_last_pull_bytes);
    int ok = before == 384 && after == before && resumed == before && preserved && pos == 7164 &&
             b->dma_last_pull_bytes == 4 && b->dma_pull_pos == 0 && !g_dma_al_err;
    /* A missing queue slot must stop the tick before consuming fresh audio. */
    ALuint slot = b->al_queue_bufs[b->al_q_tail];
    b->al_queue_bufs[b->al_q_tail] = 0;
    b->dma_slice_fresh[0] = 1;
    dma_pull_one_slice_locked(b, 1);
    ok = ok && b->dma_slice_fresh[0] && b->dma_last_pull_bytes == 4;
    b->al_queue_bufs[b->al_q_tail] = slot;
    /* Drain before DMA's next tick. A repeated Play must not send already
     * processed audio back to the mixer. */
    for (unsigned i = 0; i < 8; ++i) alcRenderSamplesSOFT(g_al_device, samples, 384);
    ALint processed = 0, state = 0;
    alGetSourcei(b->al_source, AL_SOURCE_STATE, &state);
    alGetSourcei(b->al_source, AL_BUFFERS_PROCESSED, &processed);
    assert(state == AL_STOPPED && processed > 0 && (unsigned)processed == b->al_q_count);
    tick = b->dma_last_tick_ns;
    c.esp = sp;
    dsbuf_Play(&c);
    reclaim_stream_buffers_locked(b);
    ok = ok && b->playing && b->al_q_count == 0 && b->dma_last_tick_ns == tick && !g_dma_al_err;
    /* Play after the completed buffers have been removed must still leave
     * recovery to DMA. No new priming, credits, clock or pull reset. */
    uint32_t credits = b->dma_notify_credits;
    c.esp = sp;
    dsbuf_Play(&c);
    ok = ok && b->playing && !b->al_q_count && b->dma_last_pull_bytes == 4 &&
         b->dma_notify_credits == credits && b->dma_last_tick_ns == tick && !g_dma_al_err;
    check_admission(b);

    /* The mixer drains after DMA's first reclamation but before the refill.
     * OpenAL reports BOTH the old block and the fresh one as processed. */
    dma_prime_silence_locked(b, 1);
    alSourcePlay(b->al_source);
    reclaim_stream_buffers_locked(b);
    uint32_t previous = b->al_q_count;
    uint64_t completed = b->stream_completed_bytes;
    alcRenderSamplesSOFT(g_al_device, samples, 384);
    b->src_bits = 16;
    memset(GTA4_PTR(b->guest_buf_va), 0x20, b->dma_slice_bytes);
    assert(previous == 1 && dma_pull_one_slice_locked(b, 1));
    alGetSourcei(b->al_source, AL_BUFFERS_PROCESSED, &processed);
    assert(processed == 2);
    dma_restart_locked(b, previous);
    alGetSourcei(b->al_source, AL_SOURCE_STATE, &state);
    assert(state == AL_PLAYING && b->stream_completed_bytes == completed + 1024 &&
           b->al_q_count == 6 && !g_dma_al_err);
    check_recovery(1, 1, 1, 5, 5);
    check_report();
    check_restarts(b);
    check_resume(b);
    check_recovery(0, 0, 0, 0, 0);
    munmap(g_gta4_mem_base, obj + 16384);
    return ok ? 0 : 1;
}
