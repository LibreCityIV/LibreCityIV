#include "../../runtime/composition/session.h"
#include "../../android/app/src/main/cpp/frame_times.h"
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

    FrameTimes window;
    float fps, p99;
    window.read(&fps, &p99);
    assert(fps == 0 && p99 == 0);
    for (int i = 0; i < 128; ++i) window.record(10000000);
    window.record(40000000);
    window.read(&fps, &p99);
    assert(p99 == 10 && fps > 97 && fps < 98);
    window.record(40000000);
    window.read(&fps, &p99);
    assert(p99 == 40);
    window.reset();
    window.record(0);
    window.record(500000001);
    window.record(20000000);
    std::thread writer([&]{
        for (int i = 0; i < 10000; ++i) window.record(20000000);
    });
    for (int i = 0; i < 1000; ++i) {
        window.read(&fps, &p99);
        assert(fps == 50 && p99 == 20);
    }
    writer.join();
    puts("PASS: window retirement, load cancellation, one close, timeout, drain, stale session, restart, concurrent HUD snapshots");
}
