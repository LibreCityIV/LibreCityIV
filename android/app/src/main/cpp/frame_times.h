#pragma once

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <mutex>

// CPU Present completions only. A successful return can still mean that
// no image was queued. Never infer a display timestamp from these samples.
class FrameTimes {
public:
    static constexpr int64_t stall_ns = 500000000;
    struct Snapshot {
        float fps = 0, p99_ms = 0;
        size_t count = 0;
        int64_t pending_ns = 0;
        int64_t max_ns = 0;
        uint64_t stalls = 0, partial_stalls = 0;
    };

    void reset(bool active) {
        std::lock_guard<std::mutex> lock(mutex_);
        clearSegment(active);
        totals_ = {};
    }

    // Stop the clock at pause, surface loss or shutdown. An unfinished
    // stall is a lower bound. Keep it out of the interval distribution.
    void setActive(bool active, int64_t now) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (active == active_) return;
        partial(elapsed(now));
        clearSegment(active);
    }

    uint64_t begin(int64_t now) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (!active_ || now <= 0) return 0;
        if (!anchor_) anchor_ = now;
        return segment_;
    }

    void end(uint64_t segment, int64_t now) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (!active_ || segment != segment_ || !anchor_ || now < anchor_) return;
        const int64_t delta = now - anchor_;
        anchor_ = now;
        if (!completed_) {
            partial(delta);  // first call has no preceding completion
            completed_ = true;
        } else if (delta) {
            samples_[next_] = delta;
            next_ = (next_ + 1) % capacity;
            if (count_ < capacity) ++count_;
            totals_.max_ns = std::max(totals_.max_ns, delta);
            if (delta >= stall_ns) ++totals_.stalls;
        }
    }

    Snapshot read(int64_t now) {
        int64_t sorted[capacity];
        Snapshot out;
        {
            std::lock_guard<std::mutex> lock(mutex_);
            out = totals_;
            out.pending_ns = elapsed(now);
            out.count = count_;
            std::copy_n(samples_, count_, sorted);
        }
        if (out.count) {
            double sum = 0;
            for (size_t i = 0; i < out.count; ++i) sum += sorted[i];
            std::sort(sorted, sorted + out.count);
            if (out.pending_ns < stall_ns)
                out.fps = static_cast<float>(1e9 * out.count / sum);
            out.p99_ms = static_cast<float>(sorted[(99 * out.count - 1) / 100] / 1e6);
        }
        return out;
    }

private:
    static constexpr size_t capacity = 128;
    std::mutex mutex_;
    int64_t samples_[capacity]{};
    size_t next_ = 0, count_ = 0;
    uint64_t segment_ = 0;
    int64_t anchor_ = 0;
    bool active_ = false, completed_ = false;
    Snapshot totals_;

    void clearSegment(bool active) {
        ++segment_;
        active_ = active;
        completed_ = false;
        anchor_ = 0;
        next_ = count_ = 0;
    }

    int64_t elapsed(int64_t now) const {
        return anchor_ && now > anchor_ ? now - anchor_ : 0;
    }

    void partial(int64_t delta) {
        if (delta >= stall_ns) {
            ++totals_.partial_stalls;
            totals_.max_ns = std::max(totals_.max_ns, delta);
        }
    }
};
