"""Run from the repo root with python3 -B fold8/checks/foot_roll.py

Synthetic rigid sole on one moving deck. Contacts are known, overlap at
"both" and end in air. No contact detection, skeleton, IK or device timing.
Drift is measured separately for each planted marker, so the worst phase
need not span the entire injected slip. All internal units are metres and seconds.
"""
import math

import motion_contact as mc
from motion_lock import LIMIT, STEPS, ToeLock

LENGTH = .2


def world(row, x, y, z):
    qx, qy, qz, qw = row[7:11]
    delta = mc.local((x, y, z), (0, 0, 0), (-qx, -qy, -qz, qw))
    return [a+b for a, b in zip(row[4:7], delta)]


def roll(steps, first, slip):
    last = "heel" if first == "toe" else "toe"
    for row in mc.fixture(steps, 0):
        t = row[1]
        mode = first if t < .5 else "both" if t < .6 else last if t < .85 else "air"
        angle = .25 * min(1, max(1-t/.5, 0, (t-.6)/.25))
        x, z = 1 + slip*min(t/.8, 1), max(0, t-.85)
        toe, heel = world(row, x, 0, z), world(row, x-LENGTH, 0, z)
        dx, dz = LENGTH*math.cos(angle), LENGTH*math.sin(angle)
        pivot = last if mode == "air" else mode
        if pivot == "toe":
            heel = world(row, x-dx, 0, z+dz)
        elif pivot == "heel":
            toe = world(row, x-LENGTH+dx, 0, z+dz)
        row[2], row[11:] = mode, toe + heel
        yield row


def correct(rows):
    """Track a shared pivot in this fixture's uninterrupted, single-support roll."""
    lock = ToeLock()
    cursor = (0., 0.)
    previous = marker = None
    for row in rows:
        mode = row[2]
        if mode in ("toe", "heel"):
            marker = slice(11, 14) if mode == "toe" else slice(14, 17)
        if marker is None or (previous and previous[3] != row[3]):
            raise ValueError("expected an initial pivot and one continuous deck")
        # Keep the prior marker during overlap. On exit, compare the new
        # pivot with its own position during overlap, never with the old pivot.
        if previous is not None and mode != "air":
            a = mc.local(previous[marker], previous[4:7], previous[7:11])
            b = mc.local(row[marker], row[4:7], row[7:11])
            cursor = tuple(c+y-x for c, x, y in zip(cursor, a, b))
        previous = row
        point = world(row, *cursor, 0)
        proxy = row.copy()
        proxy[2] = "air" if mode == "air" else "toe"
        proxy[11:14] = point
        target = lock.target(proxy, eligible=True)
        shift = [a-b for a, b in zip(target, point)]
        yield row[:11] + [v+d for v, d in zip(row[11:], shift*2)]


def worst(rows):
    result = mc.analyze(rows)
    if not result["complete"] or len(result["phases"]) != 2:
        raise ValueError("expected one continuous plant per marker")
    return max(phase["drift_m"] for phase in result["phases"])


def toe_control(steps, next_mode):
    """Direct ToeLock input on flat ground. Only toe and air are supported."""
    lock = ToeLock()
    for frame, t, *_ in mc.fixture(steps, 0):
        x = .02 * min(t/.4, 1)
        mode = "toe" if t <= .5 else next_mode
        row = [frame, t, mode, "ground", 0, 0, 0, 0, 0, 0, 1, x, 0, 0, x-LENGTH, 0, 0]
        target = lock.target(row, eligible=True)
        if t > .5:
            return math.dist(target, previous)
        previous = target


def trial(steps, first, slip):
    raw = list(roll(steps, first, slip))
    fixed = list(correct(raw))
    before, after = worst(raw), worst(fixed)
    length_error = max(abs(math.dist(r[11:14], r[14:])-LENGTH) for r in raw + fixed)
    shift = max(math.dist(a[11:14], b[11:14]) for a, b in zip(raw, fixed))
    if length_error > 1e-12 or abs(shift-min(slip, LIMIT)) > 1e-12:
        raise ValueError("sole length changed or incorrect peak correction")
    # For these three inputs the second plant has the largest residual.
    # It starts at .5 s, after 5/8 of the total slip.
    expected = max(0, slip-LIMIT) - max(0, slip*.5/.8-LIMIT)
    if abs(after-expected) > 1e-12:
        raise ValueError("unexpected residual drift")
    if (slip == 0 and before > 1e-12) or (slip and after >= before):
        raise ValueError("unexpected control drift or no improvement")
    return before, after, length_error


if __name__ == "__main__":
    print("Direct ToeLock first-frame jump in mm after 20 mm slip")
    for timing, steps in STEPS.items():
        both, air = (toe_control(steps, mode) for mode in ("both", "air"))
        print(f"{timing:14} toe -> both {1000*both:.4f}    toe -> air {1000*air:.4f}")
    print("Synthetic mm   first   slip   worst phase before -> after   length error")
    for timing, steps in STEPS.items():
        for first in ("heel", "toe"):
            for slip in (0, .02, .05):
                a, b, error = trial(steps, first, slip)
                print(f"{timing:14} {first:5} {1000*slip:6.0f} {1000*a:19.4f} -> "
                      f"{1000*b:7.4f} {1000*error:14.3g}")
