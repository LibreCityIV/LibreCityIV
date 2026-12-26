"""Join private FoldDrive and road histories using a same-boot Perfetto trace."""
import argparse
from bisect import bisect_left, bisect_right
import csv
from datetime import datetime
import io
import json
from pathlib import Path
import re
from statistics import median
import subprocess
import sys
from zoneinfo import ZoneInfo

import cadence
import drive_path
import road
import versus


SQL = """
SELECT max(CASE WHEN clock_name='REALTIME' THEN clock_value END) -
       max(CASE WHEN clock_name='BOOTTIME' THEN clock_value END) rb,
       max(CASE WHEN clock_name='BOOTTIME' THEN clock_value END) -
       max(CASE WHEN clock_name='MONOTONIC' THEN clock_value END) bm
FROM clock_snapshot GROUP BY snapshot_id;
"""


def clocks(tool, trace):
    result = subprocess.run([tool, "query", "--no-agent", "--quiet", "--format", "csv",
                             trace, SQL], check=True, capture_output=True, text=True)
    offsets = [(int(r["rb"]), int(r["bm"])) for r in csv.DictReader(io.StringIO(result.stdout))]
    if len(offsets) < 2 or any(max(v)-min(v) > 1_000_000 for v in zip(*offsets)):
        raise ValueError("missing or unstable trace clocks")
    return offsets[0]


def arm_start(root, first_epoch, zone):
    with (root/"fold-drive.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    result = (root/"fold-drive.result").read_text().split()
    if result != ["OK", rows[-1]["car"], rows[-1]["goal"]]:
        raise ValueError("missing or mismatched FoldDrive result")
    frames = [(int(r["frame"]), int(r["elapsed_ms"])) for r in rows
              if r["phase"] in ("start", "drive")]
    if any(b[0] <= a[0] for a, b in zip(frames, frames[1:])):
        raise ValueError("nonmonotone driver frame counter")
    # Logcat threadtime lacks a year. Resolve Dec/Jan against the first meter.
    year = datetime.fromtimestamp(first_epoch, zone).year
    pattern = re.compile(r"(\d\d-\d\d \d\d:\d\d:\d\d\.\d+) .*?\[FOLD8_TELEM\] frame=(\d+)")
    estimates = []
    with (root/"run.log").open(errors="replace") as stream:
        for line in stream:
            match = pattern.match(line)
            if not match:
                continue
            frame = int(match[2])
            j = bisect_left(frames, (frame, 0))
            if not 0 < j < len(frames):
                continue
            a, ma = frames[j-1]
            b, mb = frames[j]
            elapsed = ma + (mb-ma)*(frame-a)/(b-a)
            stamp = datetime.strptime(f"{year}-{match[1]}", "%Y-%m-%d %H:%M:%S.%f")
            logged = stamp.replace(tzinfo=zone).timestamp()
            if abs(logged-first_epoch) > 86400:
                logged = stamp.replace(year=year+(1 if logged < first_epoch else -1), tzinfo=zone).timestamp()
            estimates.append(logged-elapsed/1000)
    if len(estimates) < 100 or max(estimates)-min(estimates) > .150:
        raise ValueError("insufficient or inconsistent telemetry anchors")
    return median(estimates), len(estimates), 1000*(max(estimates)-min(estimates))


def state(points, left, right, lo, hi):
    # Label the preceding sample interval, exactly as in drive_path.summarize.
    states = set()
    moving = 0.0
    for p, q in zip(points, points[1:]):
        if q.ms/1000 <= lo or p.ms/1000 >= hi:
            continue
        active = q.speed >= drive_path.MOVING_MPS
        states.add(active)
        if active:
            moving += max(0, min(q.ms/1000, right)-max(p.ms/1000, left))
    label = "moving" if states == {True} else "stopped" if states == {False} else "mixed"
    if lo < 0 or hi > points[-1].ms/1000:
        label = "mixed"
    return label, moving


def pool(rows, meters):
    n = sum(r["n"] for r in rows)
    seconds = sum(r["seconds"] for r in rows)
    moving = sum(r["moving_s"] for r in rows)
    meter_s = sum(r["meter_s"] for r in rows)
    # Disjoint windows require summing deltas, never first-to-last counters.
    pairs = [(meters[r["i"]-1], meters[r["i"]]) for r in rows]

    def totals(index, width):
        return [sum(b[index][j]-a[index][j] for a, b in pairs) for j in range(width)]

    info = dict.fromkeys(("cpu_pct", "cpu_ticks_pct", "nonidle_pct", "gpu_pct",
                          "gpu_mhz", "gpu_mcycles_per_display"))
    if n:
        base = (0, [0]*len(versus.MHZ), [0]*8, 0)
        end = (meter_s, totals(1, len(versus.MHZ)), totals(2, 8), sum(b[3]-a[3] for a, b in pairs))
        info = versus.resources([base, end], meter_s, n, strict=False)
        if any(r["gpu_mcycles_per_display"] is None for r in rows):
            info["gpu_mcycles_per_display"] = None

    def weighted(key):
        return sum(r["n"]*r[key] for r in rows)/n if n else None

    return dict(windows=len(rows), seconds=seconds, moving_s=moving, stopped_s=seconds-moving,
                meter_s=meter_s, n=n, fps=n/seconds if n else None,
                target_pct=weighted("target_pct"), within_5ms_pct=weighted("within_5ms_pct"),
                over_49_9_ms=sum(r["over_49_9_ms"] for r in rows),
                over_66_5_ms=sum(r["over_66_5_ms"] for r in rows),
                max_ms=max((r["max_ms"] for r in rows), default=None), **info)


def distance_bounds(points, limits):
    """Use only the sampled interior of the requested path length interval."""
    begin, end = limits
    dist = drive_path.distances(points)
    if not 0 <= begin < end <= dist[-1]:
        raise ValueError("distance interval outside recorded trajectory")
    left = bisect_left(dist, begin)
    right = bisect_right(dist, end)-1
    if left >= right:
        raise ValueError("empty distance interval")
    return points[left].ms/1000, points[right].ms/1000


def analyze(root, reference, offsets, zone, pad_ms=100, distance_m=None):
    rb, bm = offsets
    path = root/("events.json" if reference else "fold-drive.csv")
    points, _ = drive_path.read(path, reference)
    rows = list(road.analyze(root, reference, per_window=True))
    meters = [versus.meter(root/f"meters{i:02}.txt") for i in range(len(rows)+1)]
    if reference:
        # drive_path.read has checked epoch-elapsed consistency through release.
        event = json.loads(path.read_text())[4]
        start = (event["epoch_ms"]-event["elapsed_ms"])/1000
        anchors = spread = None
    else:
        start, anchors, spread = arm_start(root, meters[0][0]+rb/1e9, zone)
    origin = cadence.history(root/"layer00.txt")[0][-1]
    shown = [(origin+bm+rb)/1e9-start]
    for r in rows:
        shown.append(shown[-1]+r["seconds"])
    sampled = [m[0]+rb/1e9-start for m in meters]
    skew = [1000*(t-s) for t, s in zip(sampled, shown)]
    if (max(map(abs, skew)) > 100 or min(shown[0], sampled[0]) < 0 or
            max(shown[-1], sampled[-1]) > points[-1].ms/1000):
        raise ValueError("clock mismatch or displays outside drive")
    gap = max(q.ms-p.ms for p, q in zip(points, points[1:]))
    margin = (gap+pad_ms)/1000
    bounds = distance_bounds(points, distance_m) if distance_m else None
    selected = []
    for i, row in enumerate(rows):
        # /proc/uptime truncates each sample to centiseconds.
        lo = min(shown[i], sampled[i])-margin
        hi = max(shown[i+1], sampled[i+1]+.010)+margin
        if bounds and (lo < bounds[0] or hi > bounds[1]):
            continue
        row["motion"], row["moving_s"] = state(points, shown[i], shown[i+1], lo, hi)
        selected.append(row)
    if not selected:
        raise ValueError("no complete windows within distance interval")
    for group in ("all", "moving", "stopped", "mixed"):
        subset = [r for r in selected if group == "all" or r["motion"] == group]
        yield dict(run=rows[0]["run"], platform=rows[0]["platform"], motion=group,
                   start_s=shown[selected[0]["i"]-1], end_s=shown[selected[-1]["i"]],
                   first=selected[0]["i"], last=selected[-1]["i"],
                   from_m=distance_m[0] if distance_m else None, to_m=distance_m[1] if distance_m else None,
                   pad_ms=pad_ms, sample_gap_ms=gap,
                   telem_anchors=anchors, telem_spread_ms=spread,
                   meter_minus_sf_min_ms=min(skew), meter_minus_sf_max_ms=max(skew),
                   **pool(subset, meters))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tool", default="trace_processor_shell")
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--log-zone", default="UTC", help="IANA time zone of Android logcat")
    parser.add_argument("--pad-ms", type=int, default=100)
    parser.add_argument("--distance-m", type=int, nargs=2, metavar=("START", "END"),
                        help="full windows inside path length range, after checking route agreement")
    parser.add_argument("--arm", type=Path, nargs="+", default=[])
    parser.add_argument("--reference", type=Path, nargs="+", default=[])
    args = parser.parse_args()
    roots = args.arm + args.reference
    if not roots or len(set(p.name for p in roots)) != len(roots) or args.pad_ms < 0:
        parser.error("specify unique run names and a nonnegative padding")
    try:
        cadence.same_package(args.arm)
        offsets = clocks(args.tool, args.trace)
        zone = ZoneInfo(args.log_zone)
        rows = [r for p in roots for r in analyze(
            p, p in args.reference, offsets, zone, args.pad_ms, args.distance_m)]
    except (OSError, KeyError, TypeError, IndexError, ValueError, OverflowError, csv.Error,
            subprocess.CalledProcessError):
        parser.error("check drive logs, time zone, counters and same-boot trace")
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()})


if __name__ == "__main__":
    main()
