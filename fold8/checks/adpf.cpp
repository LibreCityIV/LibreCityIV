#include <cassert>
#include <cstdio>
#include <thread>
#define GTA4_JNI_LOGI(...) ((void)0)
#define GTA4_JNI_LOGW(...) ((void)0)
#include "../../android/app/src/main/cpp/fold8_adpf.h"
#include "../../runtime/d3d9_bridge/fold8_work.h"

extern "C" void fake_game_threads(int32_t main, int32_t render);
struct APerformanceHintManager {} manager;
struct APerformanceHintSession {} session;
static bool available = true;
static int status, sessions, closed, calls;
static int32_t render_tid;
static int64_t actual;

static APerformanceHintSession *start(APerformanceHintManager *m, const int32_t *ids,
                                      size_t n, int64_t target) {
    assert(m == &manager && ids[0] == 101 && target == 28000000);
    assert(n == (render_tid ? 2 : 1));
    if (render_tid) assert(ids[1] == render_tid);
    assert(sessions == closed);
    ++sessions;
    return &session;
}

static int report(APerformanceHintSession *s, int64_t ns) {
    assert(s == &session && sessions > closed);
    actual = ns;
    ++calls;
    return status;
}

int main() {
    uint64_t last = 0;
    assert(!fold_frame_work(&last, 100, 150, 1));
    assert(fold_frame_work(&last, 170, 490, 1) == 20);
    assert(!fold_frame_work(&last, 510, 550, 0));
    assert(!fold_frame_work(&last, 570, 600, 1));
    assert(!fold_frame_work(&last, 620, 610, 1));
    assert(!fold_frame_work(&last, 650, 700, 1));
    assert(!fold_frame_work(&last, 550, 630, 1)); // Older callback completed out of order.
    assert(fold_frame_work(&last, 720, 780, 1) == 20);

    fold8_adpf::Api api{[] { return available ? &manager : nullptr; }, start, report,
        [](APerformanceHintSession *s) { assert(s == &session); ++closed; }};
    auto incomplete = api;
    incomplete.report = nullptr;
    fold8_adpf::configure(incomplete);
    fake_game_threads(101, 0);
    assert(!sessions);
    available = false;
    fold8_adpf::configure(api);
    fake_game_threads(101, 0);
    assert(!sessions);
    available = true;
    fake_game_threads(101, 0);
    int32_t audio = 500;
    gta4_sched_attach_adpf_threads(&audio, 1, 0);
    gta4_sched_register_worker_tid(501);
    fake_game_threads(101, 101);
    assert(sessions == 1 && !closed);
    fake_game_threads(101, render_tid = 202);
    fake_game_threads(101, render_tid = 303);
    fake_game_threads(101, 303);
    assert(sessions == 3 && closed == 2);

    auto frame = [](uint64_t ns) { gta4_sched_on_frame_end(ns, 30); };
    frame(12345);
    frame(0);
    frame(250000001);
    assert(!calls);
    frame(16000000);
    assert(calls == 1 && actual == 16000000);
    gta4_sched_adpf_pause(1);
    frame(30000000);
    gta4_sched_adpf_pause(0);
    frame(50000000);
    assert(calls == 1);
    status = 22;
    frame(14000000);
    frame(18000000);
    assert(calls == 2 && actual == 14000000 && closed == 3);
    gta4_sched_stats_t stats{};
    gta4_sched_get_stats(&stats);
    assert(!stats.adpf_active && stats.adpf_reports == 1);
    gta4_sched_shutdown_adpf();
    fold8_adpf::configure(api);
    gta4_sched_attach_adpf_threads(nullptr, 0, 28000000);
    assert(sessions == 3);
    fake_game_threads(101, render_tid = 0);
    gta4_sched_get_stats(&stats);
    assert(stats.adpf_active && !stats.adpf_reports);
    gta4_sched_shutdown_adpf();
    assert(sessions == 4 && closed == 4);

    // A worker can present a different scene, and then hand Present back to
    // the main game thread. No worker ID may remain in the replacement session.
    status = 0;
    fold8_adpf::configure(api);
    fake_game_threads(101, render_tid = 202);
    frame(12345);
    frame(13200000);
    assert(calls == 3);
    render_tid = 0;
    fake_game_threads(101, 101);
    frame(15600000);
    assert(sessions == 6 && closed == 5 && calls == 3);
    frame(14300000);
    assert(calls == 4 && actual == 14300000);

    // The test callbacks use plain counters so ThreadSanitizer also verifies
    // that the scheduler serializes report, close and create across restart.
    std::thread render([&] {
        for (int i = 0; i < 20000; ++i) frame(12345678);
    });
    std::thread activity([&] {
        for (int i = 0; i < 2000; ++i) {
            gta4_sched_adpf_pause(i % 2);
            gta4_sched_get_stats(&stats);
        }
    });
    for (int i = 0; i < 300; ++i) {
        gta4_sched_shutdown_adpf();
        fold8_adpf::configure(api);
        fake_game_threads(101, 101);
    }
    render.join();
    activity.join();
    gta4_sched_shutdown_adpf();
    assert(sessions == 306 && closed == sessions);
    puts("PASS: ADPF threads, pacing, lifecycle, missing API and error cleanup");
}
