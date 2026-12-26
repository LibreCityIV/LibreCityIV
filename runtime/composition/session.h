#pragma once

#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <functional>
#include <mutex>
#include <thread>

namespace gta4 {

struct SessionResult {
    uint64_t id = 0;
    const char *failure = nullptr; // static description of the first failed stage
    uint32_t exitCode = 0;
    int exitSource = 0;           // gta4_exit_source_t; zero also covers natural return
    int hostError = 0;
    bool entered = false;
    bool cancelled = false;
    bool forced = false;
    bool surfaceFailed = false;
    bool slowWorkers = false;
    bool sectionFailed = false;
    bool profileFailed = false;

    bool clean() const {
        return entered && !failure && !exitCode && !hostError && !cancelled &&
               !forced && !surfaceFailed && !slowWorkers && !sectionFailed && !profileFailed;
    }
};

// The supervisor owns the main guest thread and the deadline for this run.
// Only it can publish Idle, after the guest (including its cleanup) has joined.
class Session {
public:
    enum class Phase { Idle, Loading, Running, Closing, Draining };
    using Work = std::function<void(SessionResult &)>;
    using Action = std::function<void()>;
    using Publish = std::function<void(const SessionResult &)>;

    ~Session();
    bool start(Work work, Action force, Publish publish,
               std::chrono::milliseconds timeout = std::chrono::seconds(3));
    bool enter(uint64_t id);
    bool close(uint64_t id, const Action &post);
    void surfaceTimeout(const Action &force);
    void drain(SessionResult &result);
    Phase phase() const { return phase_.load(std::memory_order_acquire); }
    bool active() const { return phase() != Phase::Idle; }
    uint64_t current() const;
    SessionResult lastResult() const;

    // Finish callbacks before close(). In particular a later HOME must
    // never pause the guest while it is trying to dispatch WM_CLOSE.
    // The callback must not call back into this owner or wait for the guest.
    bool withGuest(const Action &action);

private:
    mutable std::mutex mutex_;
    std::condition_variable changed_;
    std::atomic<Phase> phase_{Phase::Idle};
    uint64_t id_ = 0;
    bool forced_ = false;
    bool surfaceFailed_ = false;
    bool cancelled_ = false;
    std::chrono::steady_clock::time_point closed_;
    std::thread supervisor_;
    SessionResult result_;
};

} // namespace gta4
