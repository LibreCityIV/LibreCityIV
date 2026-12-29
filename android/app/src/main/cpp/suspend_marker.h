#pragma once

#include <cstdint>
#include <string>

// Keep diagnostics outside the profile. A successful write says nothing about
// which mission or slot the game last saved.
inline bool WriteSuspendMarker(const std::string &files, uint64_t session, int battery_pct,
                               uint64_t time_ms, uint32_t presents,
                               int (*write_file)(const char *, const void *, size_t)) {
    if (files.empty() || !session || battery_pct < -1 || battery_pct > 5) return false;
    const std::string path = files + "/fold-suspend.txt";
    if (path.size() >= 1024) return false;
    const std::string text = std::string("FOLD_SUSPEND_V1\nreason=") +
        (battery_pct < 0 ? "background_30s" : "low_battery_" + std::to_string(battery_pct) + "pct") +
        "\nmonotonic_ms=" + std::to_string(time_ms) +
        "\nsession=" + std::to_string(session) +
        "\npresents=" + std::to_string(presents) + "\n";
    return write_file(path.c_str(), text.data(), text.size()) == 0;
}
