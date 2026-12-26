"""Pair moving FoldDrive windows by midpoint location. Print aggregates only.

Select the largest ordered one-to-one match, then the least total 3D separation.
Clock subsets and distance bands split the existing 10 m match. Changes of
radius or speed tolerance recompute the match without looking at GPU or FPS.
With --arm-other the rows are ARM64_A (--arm) and ARM64_B (--arm-other).
Both runs must share the trace's boot and Android log time zone.
"""
import argparse
from bisect import bisect_left
import csv
import math
from pathlib import Path
from statistics import mean
import subprocess
import sys
from zoneinfo import ZoneInfo

import cadence
import drive_motion as motion
import drive_path
import road
import versus


def interpolate(points, axis, values, t):
    """Interpolate XYZ and one more value along time or path length."""
    j = max(1, bisect_left(axis, t))
    k = (t-axis[j-1])/(axis[j]-axis[j-1])
    a = (*points[j-1].pos, values[j-1])
    b = (*points[j].pos, values[j])
    return tuple(x+k*(y-x) for x, y in zip(a, b))


def moving_windows(root, win, offsets, zone, pad_ms, limits, points):
    whole, moving, _, _ = motion.analyze(root, win, offsets, zone, pad_ms, limits)
    rows = list(road.analyze(root, win, per_window=True))
    meters = [versus.meter(root/f"meters{i:02}.txt") for i in range(len(rows)+1)]
    times = [p.ms/1000 for p in points]
    distances = drive_path.distances(points)

    def sample(t):
        return interpolate(points, times, distances, t)

    margin = (whole["sample_gap_ms"]+pad_ms)/1000
    first = whole["first"]-1
    left = whole["start_s"]
    # Express meter boundaries relative to the same display as drive_motion.
    origin = cadence.history(root/f"layer{first:02}.txt")[0][-1]
    start_boot = (origin+offsets[1])/1e9-left
    selected = []
    for r in rows[first:whole["last"]]:
        i = r["i"]
        right = left+r["seconds"]
        lo = min(left, meters[i-1][0]-start_boot)-margin
        hi = max(right, meters[i][0]-start_boot+.010)+margin
        state, r["moving_s"] = motion.state(points, left, right, lo, hi)
        if state == "moving":
            x, y, z, r["distance"] = sample((left+right)/2)
            r["pos"] = (x, y, z)
            r["speed"] = (sample(right)[3]-sample(left)[3])/r["seconds"]
            selected.append(r)
        left = right
    if len(selected) != moving["windows"] or sum(r["n"] for r in selected) != moving["n"]:
        raise ValueError("motion selection mismatch")
    return selected, meters


def gap(a, b):
    return math.dist(a["pos"], b["pos"])


def match(arm, win, radius=10, speed_delta=math.inf, *, compatible=None):
    # Each prefix can skip either endpoint or add both. The cost excludes
    # GPU readings, number of displays and performance of those displays.
    empty = (0, 0, [])
    previous = [empty]*(len(win)+1)
    for a in arm:
        current = [empty]
        for j, b in enumerate(win):
            options = [current[-1], previous[j+1]]
            d = gap(a, b)
            if (d <= radius and abs(a["speed"]-b["speed"]) <= speed_delta
                    and (compatible is None or compatible(a, b))):
                n, score, pairs = previous[j]
                options.append((n+1, score-d, pairs+[(a, b)]))
            current.append(max(options, key=lambda x: x[:2]))
        previous = current
    return previous[-1][2]


def selections(arm, win, limits, *, joint=False):
    pairs = match(arm, win)
    yield "location", 10, limits, pairs
    # Group by mean distance travelled at the two temporal midpoints.
    # Merge a final remainder under 100 m into the preceding band.
    left, end = limits
    for right in [*range(left+200, end-99, 200), end]:
        band = [(a, b) for a, b in pairs if left <= (a["distance"]+b["distance"])/2 < right]
        yield "band", 10, (left, right), band
        left = right
    for radius in (5, 15):
        yield "location", radius, limits, match(arm, win, radius)
    speed_pairs = match(arm, win, speed_delta=3)
    yield "speed_delta_le_3_mps", 10, limits, speed_pairs
    if joint:
        # A sensitivity check on the speed-matched subset. Do not rematch
        # on frequency or measured frame times.
        yield "speed_delta_le_3_mps_and_mhz_delta_le_5", 10, limits, [
            (a, b) for a, b in speed_pairs if abs(a["gpu_mhz"]-b["gpu_mhz"]) <= 5]
    yield "mhz_delta_le_5", 10, limits, [
        (a, b) for a, b in pairs if abs(a["gpu_mhz"]-b["gpu_mhz"]) <= 5]
    for pct in (90, 95, 100):
        yield f"both_282_ge_{pct}_pct", 10, limits, [
            (a, b) for a, b in pairs if min(a["active_282_pct"], b["active_282_pct"]) >= pct]


def summarize(rows, meters):
    pooled = motion.pool(rows, meters)
    # Sum active microseconds at each frequency before taking ratios.
    active = [sum(meters[r["i"]][1][j]-meters[r["i"]-1][1][j] for r in rows)
              for j in range(len(versus.MHZ))]
    us = sum(active)
    shares = {f"active_{f}_pct": 100*active[versus.MHZ.index(f)]/us if us else None
              for f in (222, 282, 342)}
    cycles = sum(t*f for t, f in zip(active, versus.MHZ))
    return dict(pairs=len(rows), speed_mps=mean(r["speed"] for r in rows) if rows else None,
                replaced=sum(r["replaced"] for r in rows),
                gpu_mcycles_per_s=cycles/1e6/pooled["meter_s"] if rows else None,
                gpu_active_ms_per_display=us/1000/pooled["n"] if rows else None,
                **shares, **{k: v for k, v in pooled.items()
                             if k not in ("windows", "moving_s", "stopped_s", "nonidle_pct")})


def check_route(a, b, limits):
    common = drive_path.shared_prefix(a, b)
    if not common or min(drive_path.distances(a)[common[0]],
                         drive_path.distances(b)[common[1]]) < limits[1]:
        raise ValueError("requested segment outside shared route")


def analyze(arm, win, offsets, zone, pad_ms=100, limits=(100, 750), *, other_is_arm=False):
    # Keep the original API and output for comparisons against Reference 150.
    platforms = ("ARM64_A", "ARM64_B") if other_is_arm else ("ARM64", "Reference 150")
    if other_is_arm:
        cadence.same_package((arm, win))
    a = drive_path.read(arm/"fold-drive.csv", False)[0]
    b = drive_path.read(win/("fold-drive.csv" if other_is_arm else "events.json"), not other_is_arm)[0]
    check_route(a, b, limits)
    ar, am = moving_windows(arm, False, offsets, zone, pad_ms, limits, a)
    wr, wm = moving_windows(win, not other_is_arm, offsets, zone, pad_ms, limits, b)
    if max(am[0][0], wm[0][0]) <= min(am[-1][0], wm[-1][0]):
        raise ValueError("overlapping or repeated drives")
    for label, radius, (start, end), pairs in selections(ar, wr, limits, joint=other_is_arm):
        gaps = [gap(x, y) for x, y in pairs]
        for side, (platform, meters) in enumerate(zip(platforms, (am, wm))):
            yield dict(selection=label, platform=platform, radius_m=radius, pad_ms=pad_ms,
                       from_m=start, to_m=end, mean_gap_m=mean(gaps) if gaps else None,
                       max_gap_m=max(gaps, default=None),
                       **summarize([pair[side] for pair in pairs], meters))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tool", default="trace_processor_shell")
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--log-zone", default="UTC")
    parser.add_argument("--pad-ms", type=int, default=100)
    parser.add_argument("--distance-m", type=int, nargs=2, default=(100, 750))
    parser.add_argument("--arm", type=Path, required=True)
    other = parser.add_mutually_exclusive_group(required=True)
    other.add_argument("--reference", type=Path)
    other.add_argument("--arm-other", type=Path, help="another native FoldDrive recording (ARM64_B)")
    args = parser.parse_args()
    if args.pad_ms < 0 or not 0 <= args.distance_m[0] < args.distance_m[1]:
        parser.error("invalid padding or distance range")
    try:
        offsets = motion.clocks(args.tool, args.trace)
        rows = list(analyze(args.arm, args.arm_other or args.reference, offsets, ZoneInfo(args.log_zone),
                            args.pad_ms, args.distance_m, other_is_arm=args.arm_other is not None))
    except (OSError, KeyError, TypeError, IndexError, ValueError, OverflowError, csv.Error,
            subprocess.CalledProcessError):
        parser.error("check distinct drives, shared route, time zone, counters and same-boot trace")
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()})


if __name__ == "__main__":
    main()
