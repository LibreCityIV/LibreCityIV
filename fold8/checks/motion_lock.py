"""Offline XY toe target on a rigid support. No skeleton, root motion or IK solve.

Contact state inspired by https://www.theorangeduck.com/page/inverse-kinematics-foot-locking
Release uses zero initial offset velocity and exact exp, following the spring in
https://github.com/orangeduck/Motion-Matching/blob/57b7250e0d34a4e456a34d47e24c2f05fdcc711e/spring.h#L129-L141
"""
import math

import motion_contact as mc

# Synthetic control values in metres and seconds. TAU = 1 / natural angular frequency.
LIMIT, TAU, MAX_DT = .03, .05, .1
STEPS = {"30 Hz": (4,), "60 Hz": (2,), "120 Hz": (1,), "variable": (1, 2, 4, 5)}


class ToeLock:
    """One foot. Inputs are numeric motion_contact rows with an external state gate."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.previous = self.anchor = self.released = None
        self.offset = (0., 0.)

    def target(self, row, *, eligible):
        frame, time, mode, support = row[:4]
        q = row[7:11]
        if (not eligible or mode not in ("toe", "air") or not support.strip()
                or not math.isfinite(time) or not all(map(math.isfinite, row[4:]))
                or abs(math.hypot(*q)-1) > 1e-4):
            self.reset()
            return row[11:14]
        if self.previous:
            f, t, s = self.previous
            if frame != f+1 or not 0 < time-t <= MAX_DT+1e-12 or support != s:
                self.reset()
        self.previous = frame, time, support
        toe = row[11:14]
        p = mc.local(toe, row[4:7], q)[:2]
        if self.anchor is not None and mode == "air":
            self.released = time, self.offset
            self.anchor = None
        if self.released is not None:
            start, delta = self.released
            u = (time-start)/TAU
            self.offset = tuple(d * (1+u) * math.exp(-u) for d in delta)
        if mode == "toe":
            if self.anchor is None:
                # A quick replant retains the current residual without a position jump.
                self.anchor = tuple(v+d for v, d in zip(p, self.offset))
                self.released = None
            delta = tuple(a-v for a, v in zip(self.anchor, p))
            scale = LIMIT/max(LIMIT, math.hypot(*delta))
            self.offset = tuple(scale*d for d in delta)
        # Rotate the tangent displacement back to world. Leave local height free.
        x, y, z, w = q
        shift = mc.local((*self.offset, 0), (0, 0, 0), (-x, -y, -z, w))
        return [v+d for v, d in zip(toe, shift)]


def trial(steps, slip):
    """Reuse the moving deck. Drift until 400 ms, lift at 500 ms after a short hold."""
    before, after, offset = [], [], {}
    lock = ToeLock()
    for row in mc.fixture(steps, 0):
        t = row[1]
        a, d = math.pi*t/2, slip*min(t/.4, 1)
        if t >= .5:
            row[2] = "air"
        for k in (11, 14):
            row[k] += d*math.cos(a)
            row[k+1] += d*math.sin(a)
            row[k+2] += max(t-.5, 0)*.1
        target = lock.target(row, eligible=True)
        before.append(row)
        after.append(row[:11] + target + row[14:])
        offset[t] = math.dist(target, row[11:14])
    raw, = mc.analyze(before)["phases"]
    fixed, = mc.analyze(after)["phases"]
    return raw, fixed, offset


if __name__ == "__main__":
    print("Synthetic drift (m) and correction remaining at 0, 100, 200, 500 ms from release (m)")
    for name, steps in STEPS.items():
        for drift in (0, .02, .05):
            a, b, values = trial(steps, drift)
            release = " ".join(f"{values[t]:.7g}" for t in (.5, .6, .7, 1))
            print(f"{name:8} {a['drift_m']:.7g} -> {b['drift_m']:.7g}    {release}")
