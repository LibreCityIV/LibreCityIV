#pragma once

#include <atomic>
#include <cassert>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <mutex>
#include <utility>

// Android's main looper serializes publish/revoke. A non-null borrow pins
// the owner's reference until release(), including calls from DXVK threads.
// No external driver call runs with the window mutex held.
class FoldWindow {
    mutable std::mutex mutex_;
    std::condition_variable changed_;
    void *window_ = nullptr;
    uint32_t users_ = 0;
    std::atomic<uint32_t> generation_{1};
    bool accepting_ = false;
    bool stopped_ = false;
    bool paused_ = false;

public:
    uint32_t generation() const { return generation_.load(std::memory_order_acquire); }

    uint32_t publish(void *window) {
        std::lock_guard<std::mutex> lock(mutex_);
        assert(!users_ && !window_);
        window_ = window;
        accepting_ = window != nullptr;
        const auto id = ++generation_;
        changed_.notify_all();
        return id;
    }

    template<class Timeout>
    void *revoke(std::chrono::milliseconds limit, Timeout timeout) {
        std::unique_lock<std::mutex> lock(mutex_);
        if (!window_) return nullptr;
        accepting_ = false;
        ++generation_;
        changed_.notify_all();
        if (!changed_.wait_for(lock, limit, [&] { return users_ == 0; })) {
            const auto pending = users_;
            lock.unlock();
            timeout(pending);
            lock.lock();
            // A timeout requests shutdown. It is never permission to destroy
            // the Surface while a Vulkan or D3D operation is still using it.
            changed_.wait(lock, [&] { return users_ == 0; });
        }
        return std::exchange(window_, nullptr);
    }

    void stop(bool stopped) {
        std::lock_guard<std::mutex> lock(mutex_);
        stopped_ = stopped;
        changed_.notify_all();
    }

    void pause(bool paused) {
        std::lock_guard<std::mutex> lock(mutex_);
        paused_ = paused;
        changed_.notify_all();
    }

    // Legacy presence check. Dereferencing the result needs a live borrow.
    void *view() const {
        std::lock_guard<std::mutex> lock(mutex_);
        return accepting_ && !stopped_ ? window_ : nullptr;
    }

    void *borrow(uint32_t *generation) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (!accepting_ || stopped_) return nullptr;
        ++users_;
        *generation = generation_;
        return window_;
    }

    void release(void *window = nullptr) {
        std::lock_guard<std::mutex> lock(mutex_);
        assert(users_ && (!window || window_ == window));
        if (!users_ || (window && window_ != window)) return;
        if (!--users_ && !accepting_) changed_.notify_all();
    }

    bool wait(uint32_t ms) {
        std::unique_lock<std::mutex> lock(mutex_);
        changed_.wait_for(lock, std::chrono::milliseconds(ms),
                          [&] { return stopped_ || (accepting_ && !paused_); });
        return accepting_ && !stopped_ && !paused_;
    }

    template<class Active>
    bool beginPresent(Active active) {
        std::unique_lock<std::mutex> lock(mutex_);
        while ((!accepting_ || paused_) && !stopped_ && active())
            changed_.wait_for(lock, std::chrono::milliseconds(32));
        if (!accepting_ || paused_ || stopped_ || !active()) return false;
        ++users_;
        return true;
    }
};
