#pragma once

#include <cstdint>
#include <mutex>
#include <optional>

// BatteryManager CURRENT_NOW is signed microamps (positive into battery).
// EXTRA_VOLTAGE is millivolts. Neither signal measures an individual rail.
// The clock here is CLOCK_MONOTONIC, the same clock used for Present gaps.
class BatteryMeter {
public:
    using Watts = std::optional<double>;
    // Current polls run at 500 ms. Allow two missed polls. Voltage and plug
    // status arrive separately in ACTION_BATTERY_CHANGED and can go stale.
    static constexpr int64_t max_gap_ns = 1500000000;
    static constexpr int64_t max_status_ns = 60000000000LL;
    struct Snapshot {
        int32_t plugged = -1;
        int64_t sample_ns = 0, status_ns = 0;
        Watts battery_w, drain_w;
        int64_t active_ns = 0, covered_ns = 0;
        uint64_t samples = 0, valid = 0;
        double joules = 0;

        Watts average() const {
            if (!covered_ns) return {};
            return joules * 1e9 / covered_ns;
        }
    };

    // Preserve the most recent broadcast when a new game starts in the
    // same Activity. A replacement Activity must supply its own status.
    void reset(bool active, int64_t now) {
        std::lock_guard<std::mutex> lock(mutex_);
        data_ = {};
        active_since_ = active ? now : 0;
    }

    void detach() {
        std::lock_guard<std::mutex> lock(mutex_);
        status_ns_ = 0;
        clearSample();
    }

    void setActive(bool active, int64_t now) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (active == (active_since_ > 0)) return;
        data_.active_ns += elapsed(now);
        active_since_ = active ? now : 0;
        clearSample();
    }

    void status(int32_t mv, int32_t ua, int32_t plugged, int64_t now) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (!fresh(now, status_ns_, max_status_ns) || plugged != plugged_) clearSample();
        status_ns_ = now;
        plugged_ = plugged;
        mv_ = mv;
        sample(ua, now);
    }

    void current(int32_t ua, int64_t now) {
        std::lock_guard<std::mutex> lock(mutex_);
        sample(ua, now);
    }

    Snapshot read(int64_t now) {
        std::lock_guard<std::mutex> lock(mutex_);
        auto out = data_;
        out.active_ns += elapsed(now);
        out.status_ns = status_ns_;
        if (fresh(now, status_ns_, max_status_ns)) out.plugged = plugged_;
        if (out.plugged < 0 || !fresh(now, data_.sample_ns, max_gap_ns)) {
            out.battery_w.reset();
            out.drain_w.reset();
        }
        return out;
    }

private:
    std::mutex mutex_;
    int32_t mv_ = 0, plugged_ = -1;
    int64_t status_ns_ = 0, active_since_ = 0;
    Snapshot data_;

    static bool fresh(int64_t now, int64_t then, int64_t limit) {
        return then > 0 && now >= then && now - then <= limit;
    }

    int64_t elapsed(int64_t now) const {
        return active_since_ && now > active_since_ ? now - active_since_ : 0;
    }

    void clearSample() {
        data_.battery_w.reset();
        data_.drain_w.reset();
        data_.sample_ns = 0;
    }

    void sample(int32_t ua, int64_t now) {
        if (!active_since_) return;
        ++data_.samples;
        const auto previous = data_.drain_w;
        const int64_t last = data_.sample_ns;
        data_.battery_w.reset();
        data_.drain_w.reset();
        if (now < active_since_ || (last && now <= last)) return;
        data_.sample_ns = now;
        if (ua == INT32_MIN || mv_ <= 0 || plugged_ < 0 ||
            !fresh(now, status_ns_, max_status_ns)) return;
        data_.battery_w = static_cast<double>(mv_) * ua / 1e9;
        if (plugged_ || ua >= 0) return;
        data_.drain_w = -*data_.battery_w;
        ++data_.valid;
        if (previous && fresh(now, last, max_gap_ns)) {
            data_.covered_ns += now - last;
            data_.joules += 0.5 * (*previous + *data_.drain_w) * ((now - last) / 1e9);
        }
    }
};
