#include "../../runtime/composition/session.h"
#include "../../android/app/src/main/cpp/frame_times.h"
#include "../../android/app/src/main/cpp/battery_meter.h"
#include "../../android/app/src/main/cpp/suspend_marker.h"
#include "../../android/app/src/main/cpp/fold8_window.h"

#include <atomic>
#include <cassert>
#include <cstdio>
#include <thread>

using namespace std::chrono_literals;
using gta4::Session;
using gta4::SessionResult;

template<class Predicate>
void waitFor(Predicate predicate) {
    const auto deadline = std::chrono::steady_clock::now() + 3s;
    while (!predicate()) {
        assert(std::chrono::steady_clock::now() < deadline);
        std::this_thread::yield();
    }
}

static void surfaceLoss() {
    FoldWindow surface;
    uint32_t generation;
    int a, b;
    auto fail = [](uint32_t) { assert(false); };
    assert(!surface.view() && !surface.wait(0));
    for (int op = 0; op < 4; ++op) {
        const auto id = surface.publish(&a);
        assert(surface.wait(0));
        surface.pause(true);
        assert(!surface.wait(0));
        surface.pause(false);
        assert(!surface.beginPresent([] { return false; }));
        // Device creation, Reset, Present, and a pending DXVK submission
        // outliving its caller must each delay release of the old window.
        if (op < 2) {
            assert(surface.borrow(&generation) == &a && generation == id);
        } else {
            assert(surface.beginPresent([] { return true; }));
            if (op == 3) {
                assert(surface.borrow(&generation) == &a && generation == id);
                surface.release();
            }
        }
        std::atomic<bool> timeout{false}, detached{false};
        std::thread ui([&] {
            auto *old = surface.revoke(0ms, [&](uint32_t users) {
                assert(users == 1 && !surface.view() && !surface.wait(0));
                timeout = true;
            });
            assert(old == &a);
            detached = true;
            assert(surface.publish(&b) > id);
        });
        waitFor([&] { return timeout.load(); });
        assert(!detached && !surface.borrow(&generation) && surface.generation() != id);
        surface.release(op == 2 ? nullptr : &a);
        ui.join();
        assert(surface.view() == &b && surface.borrow(&generation) == &b && generation > id);
        surface.release(&b);
        assert(surface.revoke(0ms, fail) == &b && !surface.revoke(0ms, fail));
    }
    std::thread waiting([&] { assert(!surface.beginPresent([] { return true; })); });
    surface.stop(true);
    waiting.join();
    surface.publish(&b);
    assert(!surface.borrow(&generation) && !surface.wait(0));
    surface.stop(false);
    assert(surface.wait(0) && surface.revoke(0ms, fail) == &b);

    // The launcher resizes the Surface while the guest waits to present.
    // Replacing it must neither resume the guest nor hold up Stop.
    for (bool stop : {false, true}) {
        surface.publish(&a);
        surface.pause(true);
        std::atomic<bool> waitingForResume{false};
        std::thread render([&] {
            bool ready = surface.beginPresent([&] { waitingForResume = true; return true; });
            assert(ready == !stop);
            if (ready) surface.release(&b);
        });
        waitFor([&] { return waitingForResume.load(); });
        assert(surface.revoke(0ms, fail) == &a);
        surface.publish(&b);
        assert(!surface.wait(0));
        if (stop) surface.stop(true);
        else surface.pause(false);
        render.join();
        assert(surface.revoke(0ms, fail) == &b);
    }
}

static void suspendMarker() {
    int (*capture)(const char *, const void *, size_t) = [](const char *name, const void *buf, size_t n) {
        assert(std::string(name) == "/files/fold-suspend.txt");
        const std::string text(static_cast<const char *>(buf), n);
        assert(text == "FOLD_SUSPEND_V1\nreason=low_battery_5pct\nmonotonic_ms=45\nsession=1\npresents=2\n");
        return 0;
    };
    assert(WriteSuspendMarker("/files", 1, 5, 45, 2, capture));
    assert(!WriteSuspendMarker("/files", 1, -1, 45, 2, [](const char *, const void *buf, size_t n) {
        assert(std::string(static_cast<const char *>(buf), n).find("reason=background_30s\n") != std::string::npos);
        return -1;
    }));
    assert(!WriteSuspendMarker("", 1, 5, 45, 2, capture));
    assert(!WriteSuspendMarker("/files", 0, 5, 45, 2, capture));
    assert(!WriteSuspendMarker("/files", 1, 6, 45, 2, capture));
    assert(!WriteSuspendMarker(std::string(1024, 'x'), 1, 5, 45, 2, capture));
}

static void batteryIntervals() {
    constexpr int64_t s = 1000000000;
    BatteryMeter meter;
    meter.reset(true, s);
    meter.current(-500000, s);
    assert(!meter.read(s).drain_w);
    meter.status(4000, INT32_MIN, 0, 2*s);
    assert(!meter.read(2*s).battery_w);
    meter.status(4000, 500000, 1, 3*s);
    auto out = meter.read(3*s);
    assert(out.battery_w == 2.0 && !out.drain_w);
    meter.current(-500000, 4*s);
    assert(meter.read(4*s).battery_w == -2.0 && !meter.read(4*s).drain_w);
    meter.status(4000, -500000, 0, 5*s);
    assert(!meter.read(5*s).average());
    meter.current(-1000000, 5*s + s/2);
    meter.current(-500000, 7*s);
    out = meter.read(7*s);
    assert(out.covered_ns == 2*s && out.joules == 6.0 && out.average() == 3.0);
    assert(out.active_ns == 6*s && out.valid == 3 && out.samples == 7);
    meter.current(INT32_MIN, 7*s + s/2);
    meter.current(-500000, 8*s);
    meter.current(-500000, 10*s);  // missed polls
    assert(!meter.read(12*s).drain_w);
    meter.setActive(false, 12*s);
    meter.current(-500000, 12*s + s/4);
    meter.setActive(true, 12*s + s/2);
    meter.current(-500000, 13*s);
    meter.status(4000, -500000, 1, 13*s + s/4);
    meter.status(4000, -500000, 0, 13*s + s/2);
    out = meter.read(14*s);
    assert(out.covered_ns == 2*s && out.active_ns == 13*s - s/2);
    meter.status(0, -500000, 0, 14*s);
    meter.current(-500000, 15*s);
    assert(!meter.read(15*s).battery_w);
    meter.status(4000, -500000, 0, 16*s);
    meter.reset(true, 17*s);
    meter.current(-500000, 17*s);
    out = meter.read(17*s);
    assert(out.drain_w == 2.0 && !out.joules && !out.covered_ns && !out.average());
    meter.current(-500000, 77*s);
    assert(!meter.read(77*s).battery_w && meter.read(77*s).plugged == -1);
    meter.status(4000, -500000, 0, 78*s);
    meter.detach();
    meter.current(-500000, 79*s);
    assert(!meter.read(79*s).drain_w && !meter.read(79*s).average());
}

static void presentIntervals() {
    FrameTimes times;
    int64_t now = 1;
    auto complete = [&](int64_t delta) {
        const auto token = times.begin(now);
        now += delta;
        times.end(token, now);
    };
    times.reset(true);
    assert(!times.read(now).count);
    complete(0);
    for (int i = 0; i < 99; ++i) complete(33333333);
    complete(400000000);
    auto stats = times.read(now);
    assert(stats.count == 100 && stats.p99_ms > 33.33f && stats.p99_ms < 33.34f);
    assert(stats.max_ns == 400000000 && !stats.stalls);

    times.reset(true);
    complete(0);
    for (int i = 0; i < 99; ++i) complete(33333333);
    const auto held = times.begin(now);
    assert(times.read(now + 499999999).fps > 29);
    stats = times.read(now + 500000000);
    assert(!stats.fps && stats.pending_ns == 500000000 && !stats.stalls);
    now += 1000000000;
    times.end(held, now);
    stats = times.read(now);
    assert(stats.stalls == 1 && stats.max_ns == 1000000000 && !stats.partial_stalls);
    assert(stats.fps > 23.25f && stats.fps < 23.26f && stats.p99_ms < 34);
    complete(500000000);
    assert(times.read(now).p99_ms == 500);
    for (int i = 0; i < 128; ++i) complete(10000000);
    stats = times.read(now);
    assert(stats.count == 128 && stats.p99_ms == 10 && stats.fps == 100);
    assert(stats.stalls == 2 && stats.max_ns == 1000000000);

    const auto stale = times.begin(now);
    times.setActive(false, now + 100);
    now += 8000000000LL;
    assert(!times.begin(now) && !times.read(now).pending_ns);
    times.setActive(true, now);
    complete(1000);
    times.end(stale, now + 1000000000);
    complete(20000000);
    stats = times.read(now);
    assert(stats.count == 1 && stats.fps == 50 && stats.stalls == 2);
    assert(!stats.partial_stalls);
    times.setActive(false, now + 1500000000);
    times.setActive(false, now + 4000000000);
    stats = times.read(now + 5000000000LL);
    assert(!stats.count && !stats.pending_ns && stats.partial_stalls == 1);
    assert(stats.max_ns == 1500000000 && stats.stalls == 2);

    times.reset(true);
    complete(500000001);
    stats = times.read(now);
    assert(stats.partial_stalls == 1 && !stats.count && !stats.stalls);
    const auto oldSession = times.begin(now);
    times.reset(true);
    complete(0);
    times.end(oldSession, now + 1);
    complete(20000000);
    const auto start = now;
    std::thread writer([&]{
        for (int i = 0; i < 10000; ++i) complete(20000000);
    });
    for (int i = 0; i < 1000; ++i) {
        stats = times.read(start);
        assert(stats.fps == 50 && stats.p99_ms == 20 && !stats.partial_stalls);
    }
    writer.join();
}

int main() {
    suspendMarker();
    surfaceLoss();
    Session guest;
    auto never = [] { assert(false); };
    const auto done = [&](const SessionResult &r) {
        assert(guest.phase() == Session::Phase::Draining && guest.current() == r.id);
    };
    const auto idle = [&] { return !guest.active(); };
    assert(!guest.close(0, never));
    std::atomic<bool> loading{true}, returned{false}, release{false};
    auto run = [&](SessionResult &r) {
        waitFor([&] { return !loading; });
        r.entered = guest.enter(r.id);
        if (r.entered) waitFor([&] { return returned.load(); });
        guest.drain(r);
        waitFor([&] { return release.load(); });
    };
    assert(guest.start(run, never, done, 0ms));
    const auto first = guest.current();
    assert(first && !guest.start(run, never, done));
    assert(guest.close(first, never) && !guest.close(first, never));
    assert(!guest.enter(first) && !guest.withGuest(never));
    release = true;
    loading = false;
    waitFor(idle);
    assert(guest.lastResult().cancelled && !guest.lastResult().entered && !guest.lastResult().clean());

    release = false;
    assert(guest.start(run, never, done));
    waitFor([&] { return guest.phase() == Session::Phase::Running; });
    const auto second = guest.current();
    assert(second > first && !guest.close(first, never));
    int posts = 0;
    assert(guest.close(second, [&] { posts++; }));
    // HOME after Stop cannot put Win32 back to sleep before WM_CLOSE.
    assert(!guest.withGuest(never));
    assert(!guest.close(second, never) && posts == 1);
    returned = true;
    waitFor([&] { return guest.phase() == Session::Phase::Draining; });
    // A worker still owns the guest stack. Restart and callbacks are blocked.
    assert(guest.active() && !guest.start(run, never, done) && !guest.withGuest(never));
    release = true;
    waitFor(idle);
    assert(guest.lastResult().clean() && guest.lastResult().id == second);

    returned = false;
    std::atomic<bool> forced{false};
    assert(guest.start(run, [&] { returned = true; forced = true; }, done, 0ms));
    waitFor([&] { return guest.phase() == Session::Phase::Running; });
    assert(guest.close(guest.current(), [] {}));
    waitFor(idle);
    assert(forced && guest.lastResult().forced && !guest.lastResult().clean());

    returned = false;
    assert(guest.start(run, never, done));
    waitFor([&] { return guest.phase() == Session::Phase::Running; });
    guest.surfaceTimeout([&] { returned = true; });
    guest.surfaceTimeout(never);
    waitFor(idle);
    assert(guest.lastResult().surfaceFailed && guest.lastResult().forced && !guest.lastResult().clean());

    // A concurrent stop is either cancellation or a single WM_CLOSE. The
    // late timeout of the previous run can never reach a new guest.
    for (int i = 0; i < 100; ++i) {
        returned = false;
        loading = true;
        bool posted = false;
        assert(guest.start(run, never, done));
        const auto id = guest.current();
        std::thread stop([&]{ assert(guest.close(id, [&]{ posted = true; })); });
        loading = false;
        stop.join();
        returned = true;
        waitFor(idle);
        assert(guest.lastResult().entered == posted && guest.lastResult().cancelled == !posted);
    }

    presentIntervals();
    batteryIntervals();
    puts("PASS: window retirement, load cancellation, one close, timeout, drain, stale session, restart, concurrent HUD snapshots");
}
