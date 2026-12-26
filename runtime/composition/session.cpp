#include "session.h"

#include <system_error>
#include <utility>

namespace gta4 {

Session::~Session() {
    if (supervisor_.joinable()) supervisor_.join();
}

uint64_t Session::current() const {
    std::lock_guard<std::mutex> lock(mutex_);
    return active() ? id_ : 0;
}

SessionResult Session::lastResult() const {
    std::lock_guard<std::mutex> lock(mutex_);
    return result_;
}

bool Session::start(Work work, Action force, Publish publish, std::chrono::milliseconds timeout) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (active()) return false;
    // The previous supervisor released this lock for the last time at Idle.
    if (supervisor_.joinable()) supervisor_.join();
    const uint64_t id = ++id_;
    cancelled_ = forced_ = surfaceFailed_ = false;
    phase_ = Phase::Loading;
    try {
        supervisor_ = std::thread([this, id, timeout, work = std::move(work),
                                   force = std::move(force), publish = std::move(publish)]() mutable {
            SessionResult res{};
            res.id = id;
            std::thread guest;
            try {
                guest = std::thread([this, &res, work = std::move(work)] {
                    try {
                        work(res);
                    } catch (...) {
                        if (!res.failure) res.failure = "guest thread exception";
                    }
                    drain(res); // also covers early returns before runtime initialization
                });
            } catch (const std::system_error &) {
                res.failure = "guest thread creation";
                drain(res);
            }
            if (guest.joinable()) {
                std::unique_lock<std::mutex> lk(mutex_);
                changed_.wait(lk, [&] { return phase() == Phase::Closing || phase() == Phase::Draining; });
                if (phase() == Phase::Closing &&
                    !changed_.wait_until(lk, closed_ + timeout, [&] {
                        return forced_ || phase() != Phase::Closing;
                    })) {
                    forced_ = true;
                    force();
                }
                lk.unlock();
                guest.join();
            }
            publish(res);
            std::lock_guard<std::mutex> done(mutex_);
            result_ = res;
            phase_ = Phase::Idle;
        });
    } catch (const std::system_error &) {
        result_ = {id, "session supervisor creation"};
        phase_ = Phase::Idle;
        return false;
    }
    return true;
}

void Session::surfaceTimeout(const Action &force) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (!active()) return;
    surfaceFailed_ = true;
    if (phase() == Phase::Loading) {
        cancelled_ = true;
        phase_ = Phase::Draining;
    } else if (phase() != Phase::Draining && !forced_) {
        forced_ = true;
        phase_ = Phase::Closing;
        force();
    }
    changed_.notify_all();
}

bool Session::enter(uint64_t id) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (id != id_ || phase() != Phase::Loading) return false;
    phase_ = Phase::Running;
    return true;
}

bool Session::close(uint64_t id, const Action &post) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (id != id_) return false;
    if (phase() == Phase::Loading) {
        cancelled_ = true;
        phase_ = Phase::Draining;
    } else if (phase() == Phase::Running) {
        phase_ = Phase::Closing;
        closed_ = std::chrono::steady_clock::now();
        post();
    } else {
        return false;
    }
    changed_.notify_all();
    return true;
}

void Session::drain(SessionResult &result) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (result.id != id_ || !active()) return;
    result.cancelled = cancelled_;
    result.forced = forced_;
    result.surfaceFailed = surfaceFailed_;
    phase_ = Phase::Draining;
    changed_.notify_all();
}

bool Session::withGuest(const Action &action) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (phase() != Phase::Running) return false;
    action();
    return true;
}

} // namespace gta4
