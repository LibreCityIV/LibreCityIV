#pragma once

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <mutex>

// Micro-HUD only. A complete sample and its slot count must be published
// together, even across a restart or concurrent Present callbacks.
class FrameTimes {
    static constexpr size_t capacity = 128;
    std::mutex mutex_;
    uint32_t samples_[capacity]{};
    size_t next_ = 0, count_ = 0;

public:
    void reset() {
        std::lock_guard<std::mutex> lock(mutex_);
        next_ = count_ = 0;
    }

    void record(int64_t delta_ns) {
        if (delta_ns <= 0 || delta_ns > 500000000LL) return;
        std::lock_guard<std::mutex> lock(mutex_);
        samples_[next_] = static_cast<uint32_t>(delta_ns / 1000LL);
        next_ = (next_ + 1) % capacity;
        if (count_ < capacity) ++count_;
    }

    void read(float *out_fps, float *out_p99_ms) {
        uint32_t sorted[capacity];
        size_t count;
        {
            std::lock_guard<std::mutex> lock(mutex_);
            count = count_;
            std::copy_n(samples_, count, sorted);
        }
        float fps = 0, p99_ms = 0;
        if (count) {
            uint64_t sum = 0;
            for (size_t i = 0; i < count; ++i) sum += sorted[i];
            std::sort(sorted, sorted + count);
            const double avg = static_cast<double>(sum) / count;
            if (avg > 1.0) fps = static_cast<float>(1000000.0 / avg);
            p99_ms = static_cast<float>(sorted[count * 99u / 100u]) / 1000.0f;
        }
        if (out_fps) *out_fps = fps;
        if (out_p99_ms) *out_p99_ms = p99_ms;
    }
};
