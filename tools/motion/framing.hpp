#pragma once
#include <cmath>

namespace motion {

// Offline comparison only. One accepted CE update before the original
// pitch clamp. The increment is in radians per reference step, not per second.
struct Framing {
    float fov_degrees, pitch, increment;
};

inline Framing retime_lock(Framing before, Framing stock, float seconds, bool stock_lock) {
    // The caller must establish uninterrupted, unmodified unarmed lock-on.
    // These identities alone cannot detect another owner at equilibrium.
    if (!stock_lock || seconds == 1.f / 30.f)
        return stock;
    auto valid = [](Framing x) {
        return x.fov_degrees > 0.f && x.fov_degrees < 180.f
            && std::isfinite(x.pitch) && std::isfinite(x.increment);
    };
    constexpr float target = 45.f;
    if (!(seconds >= 0.f && seconds <= 1.f / 15.f) || !valid(before) || !valid(stock)
            || std::abs(stock.fov_degrees - (before.fov_degrees + target) * .5f) > 1e-5f
            || std::abs(stock.pitch - (before.pitch + stock.increment)) > 1e-6f)
        return stock;
    if (seconds == 0.f)
        return before;

    // Fractional power of the measured 30 Hz update with a held axis.
    // Infer this tick's drive from CE, leaving all input curves to the game.
    const float r = seconds * 30.f;
    const float zoom = 1.f - std::exp2(-r);
    const float decay = 1.f - std::pow(.75f, r);
    const float offset = before.fov_degrees - target;
    const float drive = (stock.increment - .75f * before.increment) / before.fov_degrees;
    const float steady = 4.f * drive * target;
    const float coupled = -4.f * drive * offset;
    const float remainder = before.increment - steady - coupled;

    Framing result{
        before.fov_degrees - offset * zoom,
        before.pitch + (steady * r + coupled * zoom + 3.f * remainder * decay),
        before.increment - (coupled * zoom + remainder * decay)
    };
    return valid(result) ? result : stock;
}

} // namespace motion
