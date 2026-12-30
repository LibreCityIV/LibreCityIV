#pragma once
#include "fold8_shadow_box.h"
#include <cerrno>
#include <ctime>
#include <string_view>

namespace fold_batch::box {
// Same warm-up and replay contract as the short trial. Hold each subsequent
// arm for two nominal 51-display samples. Only complete, interior counter
// intervals are analyzed. The two orders occupy opposite halves of the drive.
struct Meter : Trial {
    static constexpr U span = 102, arms = 40, total = warm + span * arms;
    enum class Mode { Invalid, Same, Forward, Reverse };
    static constexpr Mode parse(std::string_view value) {
        if (value == "boxaa102") return Mode::Same;
        if (value == "boxab102") return Mode::Forward;
        if (value == "boxba102") return Mode::Reverse;
        return Mode::Invalid;
    }
    static constexpr Arm arm(U n, Mode mode) {
        if (mode == Mode::Invalid || n >= total) return Stock;
        if (n < warm) return Trial::arm(n);
        U i = (n - warm) / span;
        return (bool(i & 1u) ^ (i >= arms / 2) ^ (mode == Mode::Reverse)) ? Remove : Stock;
    }

    // Recorded after Present on every third boundary, including the end
    // of warm-up. Measure the uncertainty of each process clock sample.
    // The boot clock maps the shell's counter samples to the profiler.
    struct Point {
        uint64_t before{}, boot{}, process{}, after{};
        bool valid(uint64_t previous) const {
            return before && boot && process > previous && after >= before;
        }
    };
    template<class Read> static Point sample(Read read) {
        int saved = errno;
        Point r{read(0), read(1), read(2), read(0)};
        errno = saved;
        return r;
    }
#if defined(__ANDROID__)
    static Point sample() {
        return sample([](unsigned i) -> uint64_t {
            static constexpr clockid_t ids[] = { CLOCK_MONOTONIC, CLOCK_BOOTTIME, CLOCK_PROCESS_CPUTIME_ID };
            timespec ts{};
            if (clock_gettime(ids[i], &ts) || ts.tv_sec < 0 || ts.tv_nsec < 0 || ts.tv_nsec >= 1000000000)
                return 0;
            return uint64_t(ts.tv_sec) * 1000000000 + uint64_t(ts.tv_nsec);
        });
    }
#endif
};
} // namespace fold_batch::box
