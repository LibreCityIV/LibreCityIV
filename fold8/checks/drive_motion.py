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


def arm_start(root, first_epoch, zone, mono_to_epoch_ns=None):
    """Return epoch, anchor count (2 direct, >=100 legacy) and spread in ms."""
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
    ref = datetime.fromtimestamp(first_epoch, zone)

    def epoch(stamp):
        year = ref.year + (ref.month == 12 and stamp.startswith("01-")) - (
            ref.month == 1 and stamp.startswith("12-"))
        return datetime.strptime(f"{year}-{stamp}", "%Y-%m-%d %H:%M:%S.%f").replace(tzinfo=zone).timestamp()

    date = r"(\d\d-\d\d \d\d:\d\d:\d\d\.\d+)"
    boundary = re.compile(date + r"\s+([1-9]\d*)\s+([1-9]\d*)\s+I\s+FoldDrive\s*:\s*"
                                 r"(start|done) frame=(\d+)(?: mono_ms=([1-9]\d*))?(?:\s|$)")
    pattern = re.compile(date + r" (?: *(\d+)\s+\d+\s+)?.*?\[FOLD8_TELEM\] frame=(\d+)")
    marks, telemetry = [], []
    with (root/"run.log").open(errors="replace") as stream:
        for line in stream:
            if "FoldDrive" in line and re.search(r"\bFoldDrive\s*:", line):
                mark = boundary.match(line)
                if (not mark or line.count("frame=") != 1
                        or line.count("mono_ms") != int(mark[6] is not None)):
                    raise ValueError("invalid FoldDrive boundary")
                marks.append(mark)
            elif "[FOLD8_TELEM]" in line and (match := pattern.match(line)):
                telemetry.append(match)
    if marks:
        # fold_drive_note logs the same counter as its CSV row. The final
        # drive and done share one poll, even when release work delays logging.
        if [m[4] for m in marks] != ["start", "done"] or marks[0][3] != marks[1][3]:
            raise ValueError("ambiguous FoldDrive boundaries")
        first, last = (int(m[5]) for m in marks)
        endpoints = [(r["phase"], int(r["frame"])) for r in rows if r["phase"] in ("start", "done")]
        if (endpoints != [("start", first), ("done", last)] or rows[-1]["phase"] != "done"
                or frames[0] != (first, 0) or frames[-1] != (last, int(rows[-1]["elapsed_ms"]))):
            raise ValueError("mismatched FoldDrive boundaries")
        pids = {m[2] for m in marks}
        pids.update(m[2] for m in telemetry if m[2])
        for path in root.glob("fold-profiler-*.csv"):
            if name := re.fullmatch(r"fold-profiler-(\d+)-\d+\.csv", path.name):
                pids.add(name[1])
        if (root/"pid").is_file():
            pids.add((root/"pid").read_text().strip())
        if len(pids) != 1:
            raise ValueError("mixed FoldDrive processes")
        start, done = (epoch(m[1]) for m in marks)
        if any(m[6] for m in marks):
            # The first AI assignment can take several ms before logcat.
            # Compare exactly in the same clock that produced elapsed_ms.
            if mono_to_epoch_ns is None or not all(m[6] for m in marks):
                raise ValueError("incomplete FoldDrive monotonic anchors")
            first_ms, last_ms = (int(m[6]) for m in marks)
            if last_ms-first_ms != frames[-1][1]:
                raise ValueError("mismatched FoldDrive elapsed time")
            stamps = [(int(m[6])*1_000_000+mono_to_epoch_ns)/1e9 for m in marks]
            # Cross-check the epoch against logcat within the motion margin.
            if any(not -2 <= round((log-t)*1000) <= 100 for log, t in zip((start, done), stamps)):
                raise ValueError("inconsistent FoldDrive monotonic clocks")
            start, done = stamps
        # Older logs have only threadtime. Both clocks truncate to ms.
        drift = abs(round(done*1000)-round(start*1000)-frames[-1][1])
        if drift > 2 or not start <= first_epoch <= done:
            raise ValueError("inconsistent FoldDrive clocks")

    estimates = []
    for match in telemetry:
        frame = int(match[3])
        j = bisect_left(frames, (frame, 0))
        if not 0 < j < len(frames):
            continue
        a, ma = frames[j-1]
        b, mb = frames[j]
        logged = epoch(match[1])
        if marks:
            # Catch a common shift of both marks. The frame counter can
            # stall anywhere between polls, so check only the bracket.
            if not ma-150 <= round((logged-start)*1000) <= mb+150:
                raise ValueError("telemetry outside FoldDrive interval")
            continue
        elapsed = ma + (mb-ma)*(frame-a)/(b-a)
        estimates.append(logged-elapsed/1000)
    if marks:
        return start, 2, drift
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


def analyze(root, winlator, offsets, zone, pad_ms=100, distance_m=None):
    rb, bm = offsets
    path = root/("events.json" if winlator else "fold-drive.csv")
    points, _ = drive_path.read(path, winlator)
    rows = list(road.analyze(root, winlator, per_window=True))
    meters = [versus.meter(root/f"meters{i:02}.txt") for i in range(len(rows)+1)]
    if winlator:
        # drive_path.read has checked epoch-elapsed consistency through release.
        event = json.loads(path.read_text())[4]
        start = (event["epoch_ms"]-event["elapsed_ms"])/1000
        anchors = spread = None
    else:
        start, anchors, spread = arm_start(root, meters[0][0]+rb/1e9, zone, rb+bm)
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
    parser.add_argument("--winlator", type=Path, nargs="+", default=[])
    args = parser.parse_args()
    roots = args.arm + args.winlator
    if not roots or len(set(p.name for p in roots)) != len(roots) or args.pad_ms < 0:
        parser.error("specify unique run names and a nonnegative padding")
    try:
        cadence.same_package(args.arm)
        offsets = clocks(args.tool, args.trace)
        zone = ZoneInfo(args.log_zone)
        rows = [r for p in roots for r in analyze(
            p, p in args.winlator, offsets, zone, args.pad_ms, args.distance_m)]
    except (OSError, KeyError, TypeError, IndexError, ValueError, OverflowError, csv.Error,
            subprocess.CalledProcessError):
        parser.error("check drive logs, time zone, counters and same-boot trace")
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()})


if __name__ == "__main__":
    main()
