"""Measure one foot per CSV, one row per captured frame, in metres and seconds.
frame,t_s,contact,support,ox,oy,oz,qx,qy,qz,qw,tx,ty,tz,hx,hy,hz
contact is air, toe, heel or both. The support ID must name the same rigid
surface over time. Its origin lies on the contact plane, its unit quaternion
xyzw maps local to world, local +Z points out of the surface. t and h are
world-space sole markers at the ball and heel, not bone origins. Mark contact
independently of speed. Exit 1 for gaps, single-sample plants or no contact,
2 for invalid data. A complete measurement implies no quality threshold.

Independent toe/heel contacts follow Kovar, Schreiner & Gleicher (2002).
https://research.cs.wisc.edu/graphics/Gallery/kovar.vol/Cleanup/
"""
import argparse
import csv
from itertools import cycle
import json
import math
from pathlib import Path

HEADER = "frame,t_s,contact,support,ox,oy,oz,qx,qy,qz,qw,tx,ty,tz,hx,hy,hz".split(",")


def local(point, origin, q):
    """Apply the inverse rigid transform, including pitch and roll."""
    norm = math.hypot(*q)
    if abs(norm - 1) > 1e-4:
        raise ValueError("expected a unit support quaternion")
    x, y, z, w = (v/norm for v in q)
    a, b, c = (i-j for i, j in zip(point, origin))
    # v + 2 q_xyz cross (q_xyz cross v - w v)
    u, v, r = y*c-z*b-w*a, z*a-x*c-w*b, x*b-y*a-w*c
    return a+2*(y*r-z*v), b+2*(z*u-x*r), c+2*(x*v-y*u)


def measure(marker, samples):
    start, end = samples[0], samples[-1]
    duration = end[1] - start[1]
    heights = [p[2] for _, _, p in samples]
    metrics = dict(marker=marker, first=start[0], last=end[0], duration_s=duration,
                   min_height_m=min(heights), max_height_m=max(heights))
    if len(samples) == 1:  # Keep evidence of short contacts, never infer zero drift.
        return dict(metrics, drift_m=None, path_m=None, mean_m_s=None, peak_m_s=None)
    steps = [(math.dist(a[:2], b[:2]), t-s)
             for (_, s, a), (_, t, b) in zip(samples, samples[1:])]
    path = math.fsum(d for d, _ in steps)
    return dict(metrics, drift_m=max(math.dist(start[2][:2], p[:2]) for _, _, p in samples),
                path_m=path, mean_m_s=path/duration, peak_m_s=max(d/dt for d, dt in steps))


def analyze(rows, max_dt=0.1):
    if not math.isfinite(max_dt) or max_dt <= 0:
        raise ValueError("expected a positive max_dt")
    active = {"toe": [], "heel": []}
    phases, gaps = [], []
    previous = None
    for row in rows:
        if len(row) != len(HEADER):
            raise ValueError("wrong number of columns")
        frame, t, mode, support = int(row[0]), float(row[1]), row[2], row[3].strip()
        coords = list(map(float, row[4:]))
        if (mode not in ("toe", "heel", "air", "both") or not support
                or min(frame, t) < 0 or not all(map(math.isfinite, [t, *coords]))):
            raise ValueError("invalid contact or coordinate")
        split = False
        if previous:
            prev, time, surface = previous
            if frame <= prev or t <= time:
                raise ValueError("frame and time must increase")
            gap = frame != prev + 1 or t-time > max_dt + 1e-12
            if gap:
                gaps.append([prev, frame])
            split = gap or surface != support
        for marker, start in (("toe", 7), ("heel", 10)):
            p = local(coords[start:start+3], coords[:3], coords[3:7])
            planted = mode in (marker, "both")
            if active[marker] and (split or not planted):
                phases.append(measure(marker, active[marker]))
                active[marker].clear()
            if planted:
                active[marker].append((frame, t, p))
        previous = frame, t, support
    if not previous:
        raise ValueError("empty trajectory")
    phases.extend(measure(k, v) for k, v in active.items() if v)
    complete = bool(phases) and not gaps and all(p["duration_s"] > 0 for p in phases)
    return dict(complete=complete, gaps=gaps, phases=phases)


def fixture(steps, slip):
    """1 s on a moving, rotating support. Toe returns to its start. Heel pivots freely."""
    ticks = frame = 0
    for step in cycle(steps):
        t = ticks/120
        a = t*math.pi/2
        distance = 1 + slip*(1-abs(2*t-1))
        tx, ty = t+distance*math.cos(a), -t+distance*math.sin(a)
        yield [frame, t, "toe", "deck", t, -t, t/2, 0, 0, math.sin(a/2), math.cos(a/2),
               tx, ty, t/2, tx-.2*math.cos(2*a), ty-.2*math.sin(2*a), t/2]
        if ticks == 120:
            return
        if not 0 < step <= 120-ticks:
            raise ValueError("invalid fixture step")
        ticks += step
        frame += 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("trajectory", nargs="?", type=Path, help="omit for synthetic controls")
    parser.add_argument("--max-dt", type=float, default=0.1, help="largest valid frame interval in seconds")
    args = parser.parse_args(argv)
    try:
        if args.trajectory is None:
            for timing, steps in (("30 Hz", (4,)), ("60 Hz", (2,)), ("120 Hz", (1,)), ("variable", (1, 2, 4, 5))):
                for slip in (0, 0.02):
                    result = analyze(fixture(steps, slip), args.max_dt)
                    if not result["complete"]:
                        raise ValueError("max_dt too short for synthetic controls")
                    m, = result["phases"]
                    print(f"{timing:8} {slip*100:.0f} cm: drift {m['drift_m']:.6g} m, "
                          f"path {m['path_m']:.6g} m, mean {m['mean_m_s']:.6g} m/s")
            return 0
        with args.trajectory.open(encoding="utf-8-sig", newline="") as stream:
            rows = csv.reader(stream, strict=True)
            if next(rows, []) != HEADER:
                raise ValueError("expected " + ",".join(HEADER))
            result = analyze(rows, args.max_dt)
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0 if result["complete"] else 1
    except (ValueError, OSError, csv.Error, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
