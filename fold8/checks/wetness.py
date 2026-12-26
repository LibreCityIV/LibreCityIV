"""Synthetic road wetness and ripple probe. Run with python3 -B fold8/checks/wetness.py.

Peak, hold, smooth fade and re-entry inspired by gta4-rtx timecycle.cpp:
https://github.com/xoxor4d/gta4-rtx/blob/08e228fd69f9a53f2b0ba39049767ae092393e76/src/gta4/modules/timecycle.cpp#L59-L156
The bridge mask and ripple response are local hypotheses. Durations are
short test values, not recovered CE settings. No game inputs are read.
"""
from dataclasses import dataclass
from itertools import cycle
import math


HOLD, FADE, RIPPLE_HALF_LIFE = 1.0, 4.0, 0.125


@dataclass
class Road:
    wet: float = 0.0
    ripple: float = 0.0
    peak: float = 0.0
    elapsed: float = 0.0

    def advance(self, dt, rain, *, rain_ahead, exposed=True, paused=False):
        """One interval in seconds. Rain is the synthetic normalized weather signal."""
        if not math.isfinite(dt) or dt < 0 or not 0 <= rain <= 1:
            raise ValueError("invalid weather sample")
        if paused or dt == 0:
            return
        dt = min(dt, 0.25)  # Bound the effect of a hitch as in the donor.
        # Full peak retention. Weak returning rain starts from the residual
        # level, so a partially dry road never jumps back to its old peak.
        if rain > self.wet or (rain_ahead and rain > 0):
            self.peak = max(rain, self.wet)
            self.elapsed = 0.0
        elif not rain_ahead or self.elapsed > 0:
            self.elapsed += dt
        x = min(1.0, max(0.0, (self.elapsed - HOLD) / FADE))
        self.wet = max(rain, self.peak * (1 - x*x*(3 - 2*x)))
        # Only the impact response changes under cover. No new road material
        # or spatially persistent water map is assumed.
        target = rain if exposed else 0.0
        self.ripple = target + (self.ripple - target) * 2 ** (-dt / RIPPLE_HALF_LIFE)


# Duration in wall seconds, weather level, event. Pause interrupts drying.
SCENE = ((1, 0, "dry"), (1, 1, "rain"), (1, 1, "bridge"), (1, 1, "rain"),
         (2, 0, "cleared"), (1, 0, "pause"), (1, 0, "drying"),
         (1, 0.25, "rain again"), (5, 0, "cleared"))

# Integer clock avoids cumulative error in observation and event times.
# All schedules land on the same half-second marks without forced substeps.
SCHEDULES = {"30 Hz": (4,), "60 Hz": (2,), "120 Hz": (1,), "variable": (1, 2, 4, 5)}


def simulate(steps):
    road = Road()
    ticks = 0
    intervals = cycle(steps)
    yield 0, "start", 0.0, 0.0
    for seconds, rain, event in SCENE:
        end = ticks + 120 * seconds
        while ticks < end:
            length = next(intervals)
            if not 0 < length <= end - ticks:
                raise ValueError("step crosses a weather event")
            road.advance(length / 120, rain, rain_ahead=rain > 0,
                         exposed=event != "bridge", paused=event == "pause")
            ticks += length
            if ticks % 60 == 0:
                yield ticks / 120, event, road.wet, road.ripple


def deviation(reference, samples):
    if [r[:2] for r in reference] != [s[:2] for s in samples]:
        raise ValueError("missing or misaligned samples")
    return max(abs(r[i] - s[i]) for r, s in zip(reference, samples) for i in (2, 3))


if __name__ == "__main__":
    baseline = list(simulate(SCHEDULES["30 Hz"]))
    print("Synthetic    interval     road wetness           rain ripples")
    for time, event, wet, ripple in baseline:
        print(f"{time:4.1f}s  {event:12} {wet:.4f} {'#' * round(15*wet):15} "
              f"{ripple:.4f} {'#' * round(15*ripple)}")
    for label, steps in SCHEDULES.items():
        error = deviation(baseline, list(simulate(steps)))
        print(f"{label:8} max absolute error vs 30 Hz = {error:.3g}")
