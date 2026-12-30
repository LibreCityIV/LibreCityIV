"""Check the lap21 route. Supply the actual training drives to test the first descent."""
import argparse
from bisect import bisect_right
import csv
import filecmp
import json
import math
from pathlib import Path
from typing import NamedTuple

import drive_pairs
import drive_path as road
from drive_path import check
import present


class Sample(NamedTuple):
    ms: float
    pos: tuple
    speed: float
    signal: bool
    heading: float
    goal: int
    frame: int


def progress(points):
    """Check travel independently of speed, traffic lights and task retries."""
    origin = points[0]
    for prev, p in zip(points, points[1:]):
        check(240 <= p.ms-prev.ms < 500, "gap in drive coverage")
        check(p.ms-origin.ms <= 78_000, "no travel at %d ms" % p.ms)
        if math.dist(origin.pos[:2], p.pos[:2]) >= 23:
            origin = p


def recording(folder, laps):
    for name in ("fold-drive", "fold-drive.result.tmp"):
        marker = folder / name
        check(not marker.exists() and not marker.is_symlink(), "unfinished request")
    result = (folder / "fold-drive.result").read_text()
    check(result.startswith("OK "), "failed attempt " + result.strip()[:160])
    with (folder / "fold-drive.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream, strict=True))
    points, reached = road.parse(rows, False, sustained=laps, laps=laps)
    check(all(r["phase"] == "drive" for r in rows[5:-1]) and int(rows[4]["elapsed_ms"]) == 0
          and rows[4]["frame"] == rows[3]["frame"],
          "incomplete drive sequence")
    # FoldDrive writes done in the last poll, possibly after changing goal.
    done = rows[-1]
    check(result == f"OK {done['car']} {done['goal']}\n" and
          all(done[k] == rows[-2][k] for k in done if k not in ("phase", "goal")), "result mismatch")
    summary = road.summarize(points, reached)
    # Include the actual final poll (even just beyond 190 s) in the training path.
    points[-1] = road.point(done, int(done["elapsed_ms"]), int(done["car"]))
    progress(points)
    samples = [Sample(*p, float(r["heading"]), int(r["goal"]), int(r["frame"]))
               for p, r in zip(points, rows[4:-1])]
    check(all(math.isfinite(s.heading) for s in samples), "invalid heading")
    check(samples[0].frame > 0 and all(a.frame < b.frame for a, b in zip(samples, samples[1:])),
          "repeated drive frame")
    return samples, reached, summary


def interpolate(samples, ms):
    i = max(1, min(len(samples)-1, bisect_right(samples, ms, key=lambda s: s.ms)))
    a, b = samples[i-1:i+1]
    k = (ms-a.ms)/(b.ms-a.ms)
    check(0 <= k <= 1, "outside motion coverage")
    return a._replace(ms=ms, pos=tuple(x+k*(y-x) for x, y in zip(a.pos, b.pos)),
                      speed=a.speed+k*(b.speed-a.speed),
                      heading=a.heading+k*math.remainder(b.heading-a.heading, 360))


def interval(samples, lo, hi):
    clip = [interpolate(samples, lo), *(p for p in samples if lo < p.ms < hi), interpolate(samples, hi)]
    return [p._replace(ms=p.ms-lo) for p in clip]


def motion_deltas(left, right):
    # Between successive polls of either run, differences are linear.
    # Keep turns continuous across north, even when the cars turn opposite ways.
    times = sorted({p.ms for p in left+right})
    a, b = left[0], right[0]
    angle = math.remainder(a.heading-b.heading, 360)
    pos = speed = heading = 0
    for t in times:
        x, y = interpolate(left, t), interpolate(right, t)
        angle += math.remainder(x.heading-a.heading, 360)-math.remainder(y.heading-b.heading, 360)
        pos = max(pos, math.dist(x.pos, y.pos))
        speed = max(speed, abs(x.speed-y.speed))
        heading = max(heading, abs(angle))
        a, b = x, y
    return pos, speed, heading


def section(samples):
    """One full approach to goals 4, 5 and 6. Use disjoint moving windows."""
    check(len(samples) >= 2, "missing section")
    times = [s.ms for s in samples]
    windows = []
    for ms in range(times[0], times[-1]-1700, 1700):
        if ms < road.LIMIT_MS:
            continue
        a, b = bisect_right(times, ms)-1, bisect_right(times, ms+1700)
        span = samples[a:b+1]
        if span[0].goal != span[-1].goal or any(s.signal or s.speed < road.MOVING_MPS for s in span):
            continue
        if math.dist(span[0].pos[:2], span[-1].pos[:2])*1000 < road.MOVING_MPS*(times[b]-times[a]):
            continue
        if any(math.dist(p.pos[:2], q.pos[:2])*1000 < road.MOVING_MPS*(q.ms-p.ms)
               for p, q in zip(span, span[1:])):
            continue
        p = interpolate(span, ms+850)
        windows.append(dict(ms=ms, pos=p.pos, speed=p.speed, h=p.heading, g=p.goal,
                            clip=interval(span, ms, ms+1700)))
    return windows


def matching(a, b):
    def same(p, q):
        if p["g"] != q["g"] or abs(math.remainder(p["h"]-q["h"], 360)) > 10:
            return False
        pos, speed, heading = motion_deltas(p["clip"], q["clip"])
        return pos <= 10 and speed <= 3 and heading <= 10

    pairs = drive_pairs.match(a, b, 10, 3, compatible=same)
    counts = [sum(p["g"] == g for p, q in pairs) for g in (4, 5, 6)]
    check(len(pairs) >= 50 and 3*len(pairs) >= 2*max(len(a), len(b)) and min(counts) >= 10,
          f"insufficient matched motion {counts} in {len(a)}, {len(b)} windows")
    return dict(moving=[len(a), len(b)], matched=len(pairs), goals_4_5_6=counts), pairs


def compare(a, b):
    return matching(a, b)[0]


def descent(samples):
    """Last two polls on the first goal 6 bracket entry. Keep a fixed 17 seconds."""
    check(len(samples) >= 2, "short approach")
    a, b = samples[-2:]
    target = road.goals()[6][:2]
    d, e = (math.dist(q.pos[:2], target) for q in (a, b))
    check(d >= 23 > e, "unobserved crossing")
    lo = a.ms+(b.ms-a.ms)*(d-23)/(d-e)-17500
    hi = lo+17000
    for p, q in zip(samples, samples[1:]):
        if q.ms > lo and p.ms < hi:
            check(not (p.signal or q.signal), "traffic signal during descent")
            check(8 <= p.speed <= 15 and 8 <= q.speed <= 15, "outside descent speed band")
            speed = math.dist(p.pos, q.pos)*1000/(q.ms-p.ms)
            course = math.degrees(math.atan2(p.pos[0]-q.pos[0], q.pos[1]-p.pos[1]))
            facing = p.heading+math.remainder(q.heading-p.heading, 360)/2
            check(abs(speed-(p.speed+q.speed)/2) <= 1 and abs(math.remainder(course-facing, 360)) <= 3,
                  "motion inconsistent with speed or heading")
    clip = interval(samples, lo, hi)
    length = road.distances(clip)[-1]
    travel = sum((x.speed+y.speed)*(y.ms-x.ms)/2000 for x, y in zip(clip, clip[1:]))
    drop = clip[0].pos[2]-clip[-1].pos[2]
    check(lo > road.LIMIT_MS and 198 <= length <= 204 and abs(length-travel) <= 1, "travel")
    check(5 <= drop <= 6, "wrong descent")
    return dict(elapsed_ms=[lo, hi], length_m=length, drop_m=drop), clip


def differences(left, right):
    pos, speed, heading = motion_deltas(left, right)
    check(pos <= 2 and speed <= 1 and heading <= 2, "different first descents")
    return dict(max_m=pos, max_mps=speed, max_deg=heading)


def separation(clip, training):
    """Minimum XY distance between polylines, including crossings and stops."""
    def side(a, b, p):
        return (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])

    def distance(a, b, p):
        dx, dy = b[0]-a[0], b[1]-a[1]
        if not (dx or dy):
            return math.dist(a, p)
        k = ((p[0]-a[0])*dx+(p[1]-a[1])*dy)/(dx*dx+dy*dy)
        k = min(1, max(0, k))
        return math.hypot(p[0]-a[0]-k*dx, p[1]-a[1]-k*dy)

    x, y = [[s.pos[:2] for s in path] for path in (clip, training)]
    best = math.inf
    for a, b in zip(x, x[1:]):
        for c, d in zip(y, y[1:]):
            if side(a, b, c)*side(a, b, d) < 0 and side(c, d, a)*side(c, d, b) < 0:
                return 0
            best = min(best, distance(a, b, c), distance(a, b, d), distance(c, d, a), distance(c, d, b))
    return best


def origin(folder, samples):
    """Estimate elapsed zero in CLOCK_MONOTONIC. Frame f brackets a poll with f+1."""
    clocks = {s.frame: s.ms*1_000_000 for s in samples}
    profiles = list(folder.glob("fold-profiler-*.csv"))
    check(len(profiles) == 1, "need one FoldProfiler recording")
    low, high, previous, i = -math.inf, math.inf, 0, 0
    metadata, pauses, paths = {}, [], set()
    with profiles[0].open() as stream:
        frames = csv.DictReader(present.rows(stream, metadata, pauses))
        check(frames.fieldnames == present.FIELDS, "unexpected FoldProfiler header")
        for i, row in enumerate(frames, 1):
            stamp = int(row["start_ns"])
            check(None not in row and None not in row.values() and row["path"] in ("sc", "dev")
                  and stamp > previous and int(row["frame"]) == i and row["called"] == "1"
                  and int(row["hr"], 0) == 0 and row["pause_before"] == row["pause_after"] == "0",
                  "interrupted Present")
            paths.add((row["tid"], row["path"]))
            previous = stamp
            if i in clocks:
                low = max(low, stamp-clocks[i]-1_000_000)
            if i-1 in clocks:
                high = min(high, stamp-clocks[i-1]+1_000_000)
    check(i > max(clocks) and len(paths) == 1 and not pauses and metadata.get("end") == "1"
          and metadata.get("dropped") == metadata.get("limited") == "0", "incomplete frame coverage")
    check(0 <= high-low < 40_000_000, "inconsistent drive clock")
    return [low, high]


def observe(folder, training=()):
    samples, reached, summary = recording(folder, True)
    # Goals 0..6 once, then 2..6 until the time limit. Do not select the
    # most favourable lap or include the return and its approach to goal 3.
    spans = [(reached[i-3], reached[i]) for i in range(6, len(reached), 5)]
    check(len(spans) >= 2 and spans[-1][1] >= 960_000, "missing late repeat")
    tail = road.SUSTAINED_MS-reached[-1]
    prior = [reached[i]-reached[i-1] for i in range(len(reached)-5, 6, -5)]
    check(tail <= max(prior)+78_000, "unfinished final approach")
    early, late = [section([s for s in samples if lo < s.ms <= hi]) for lo, hi in (spans[0], spans[-1])]
    report = dict(sections_ms=spans, tail_ms=tail, first_last=compare(early, late),
                  drive=summary, holdout=None)
    clip = None
    if training:
        holdout, clip = descent([s for s in samples if reached[5] < s.ms <= reached[6]])
        gaps = [separation(clip, path) for path in training]
        check(min(gaps) > 23, f"overlap with training route at {min(gaps):.2f} m")
        report["holdout"] = dict(holdout, training_distance_m=gaps, origin_ns=origin(folder, samples))
    return report, early, late, clip


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("run", type=Path)
    cli.add_argument("repeat", type=Path, nargs="?")
    cli.add_argument("--training", action="append", type=Path, default=[], help="190 s drive, once per training")
    args = cli.parse_args()
    try:
        training = [recording(folder, False)[0] for folder in args.training]
        a, early, late, x = observe(args.run, training)
        report = {"run": a}
        if args.repeat:
            check(not filecmp.cmp(args.run / "fold-drive.csv", args.repeat / "fold-drive.csv", shallow=False),
                  "repeat must be independent")
            b, first, last, y = observe(args.repeat, training)
            check(len(a["sections_ms"]) == len(b["sections_ms"]), "different late lap numbers")
            report.update(repeat=b, early=compare(early, first), late=compare(late, last))
            if training:
                report["descent"] = differences(x, y)
    except road.Invalid as exc:
        cli.error(str(exc))
    except (OSError, ValueError, TypeError, csv.Error, KeyError, IndexError, OverflowError):
        cli.error("missing or malformed recording")
    print(json.dumps(report, allow_nan=False))


if __name__ == "__main__":
    main()
