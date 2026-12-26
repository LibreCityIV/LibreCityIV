"""Measure pacing and age of displayed buffers, including matched road windows.

The ready fence is not input time. A replacement is counted at its successor.
No inference about rendering cost of a specific replaced buffer is possible.
"""
import argparse
import csv
from pathlib import Path
import subprocess
import sys
from zoneinfo import ZoneInfo

import cadence
import drive_pairs as dp


def summarize(rows, times, replacements, selected, *, pacing=False):
    if not selected or not selected <= {r["i"] for r in rows}:
        raise ValueError("empty or unknown window selection")
    pos = count = steady = old_steady = long = old = streak = longest = 0
    early_n = early_long = late_short = elapsed = 0
    before_previous = before_two = two_known = 0
    waits = []
    gaps = []
    long_with_replacement = steady_with_replacement = 0
    replaced_with_context = near_long = 0
    for row in rows:
        stop = pos + row["intervals"]
        if row["i"] not in selected:
            streak = 0
            pos = stop
            continue
        start = times[pos][0]
        for j in range(pos+1, stop+1):
            shown, _, ready = times[j]
            gap = shown-times[j-1][0]
            # Use real preceding displays, even just outside the selection.
            # The first measured interval has only one known predecessor.
            before_previous += ready <= times[j-1][0]
            if j >= 2:
                two_known += 1
                before_two += ready <= times[j-2][0]
            elapsed += gap
            wait = shown-ready
            waits.append(wait)
            count += replacements.get(shown, 0)
            regular = abs(30*gap-1_000_000_000) < 30_000_000
            steady += regular
            old += wait > 50_000_000
            old_steady += regular and wait > 50_000_000
            streak = streak+1 if wait > 50_000_000 else 0
            longest = max(longest, streak)
            slow = gap > 49_900_000
            long += slow
            if pacing:
                gaps.append(gap)
                if shown in replacements:
                    long_with_replacement += slow
                    steady_with_replacement += regular
                    # Check actual neighbours in the full recording, including
                    # those just outside the matched windows. Never join cuts.
                    if j >= 3 and j+2 < len(times):
                        replaced_with_context += 1
                        near_long += any(times[k][0]-times[k-1][0] > 49_900_000
                                         for k in range(j-2, j+3))
            # Classify by end of gap relative to last observed display of
            # the preceding dump. This is not a timestamp of collector load.
            if shown-start <= 400_000_000:
                early_n += 1
                early_long += slow
            # A local recovery metric, only for contiguous selected intervals.
            if slow and (j < stop or row["i"]+1 in selected):
                late_short += times[j+1][0]-shown < 26_000_000
        pos = stop
    if pos+1 != len(times) or not waits:
        raise ValueError("bad coverage")
    waits.sort()
    n = len(waits)
    extra = {}
    if pacing:
        # Pool individual gaps. Never bridge excluded windows or average percentiles.
        gaps.sort()
        extra = {f"p{p}_ms": gaps[(p*n-1)//100]/1e6 for p in (95, 99)}
        extra["long_with_replacement"] = long_with_replacement
        extra["steady_with_replacement"] = steady_with_replacement
        extra["replaced_with_context"] = replaced_with_context
        extra["replacement_near_long"] = near_long
    return dict(windows=len(selected), n=n, seconds=elapsed/1e9, displayed_hz=n*1e9/elapsed,
                replaced=count, observed_buffer_hz=(n+count)*1e9/elapsed,
                regular=steady, long=long, long_then_short=late_short,
                early_n=early_n, early_long=early_long, rest_n=n-early_n, rest_long=long-early_long,
                **{f"wait_p{p}_ms": waits[(p*n-1)//100]/1e6 for p in (50, 95, 99)},
                wait_max_ms=waits[-1]/1e6, wait_gt50=old, regular_wait_gt50=old_steady,
                longest_run_gt50=longest, ready_by_previous=before_previous,
                two_known=two_known, ready_by_two_back=before_two, **extra)


def sensitivity(data, other, ids, peers):
    """Keep the original ordered match. Deletions are not independent runs."""
    own = [summarize(*data, {i}) for i in ids]
    opposite = [summarize(*other, {i}) for i in peers]
    cuts = [summarize(*data, set(ids[:i]+ids[i+3:]))
            for i in range(len(ids)-2) if len(ids) > 3]
    return dict(windows_wait_gt50=sum(bool(x["wait_gt50"]) for x in own),
                higher_wait_p95=sum(x["wait_p95_ms"] > y["wait_p95_ms"]
                                    for x, y in zip(own, opposite, strict=True)),
                more_long=sum(x["long"] > y["long"] for x, y in zip(own, opposite)),
                **{f"omit3_{key}_{fn.__name__}": fn((x[key] for x in cuts), default=None)
                   for key in ("wait_p99_ms", "long") for fn in (min, max)})


def analyze(arm, win, offsets, zone):
    limits = (100, 750)
    paths = [dp.drive_path.read(arm/"fold-drive.csv", False)[0],
             dp.drive_path.read(win/"events.json", True)[0]]
    common = dp.drive_path.shared_prefix(*paths)
    if not common or min(dp.drive_path.distances(p)[i] for p, i in zip(paths, common)) < limits[1]:
        raise ValueError("short shared prefix")
    runs, moving = [], []
    for side, root in enumerate((arm, win)):
        rows = cadence.analyze(root, reference=bool(side))
        replacements = {}
        times = cadence.triplets(root, rows, replacements=replacements)
        runs.append((rows, times, replacements))
        moving.append(dp.moving_windows(root, bool(side), offsets, zone, 100, limits, paths[side])[0])
    for key, pairs in (("whole", None), ("paired", dp.match(*moving)),
                       ("speed3", dp.match(*moving, speed_delta=3))):
        for side, data in enumerate(runs):
            selected = {r["i"] for r in data[0]}
            extra = {}
            if pairs is not None:
                ids = [p[side]["i"] for p in pairs]
                selected = set(ids)
                extra = sensitivity(data, runs[1-side], ids, [p[1-side]["i"] for p in pairs])
            yield dict(selection=key, platform=("ARM64", "Reference 150")[side],
                       **summarize(*data, selected), **extra)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tool", default="trace_processor_shell")
    p.add_argument("--trace", type=Path, required=True)
    p.add_argument("--log-zone", required=True)
    p.add_argument("--arm", type=Path, required=True)
    p.add_argument("--reference", type=Path, required=True)
    args = p.parse_args()
    try:
        rows = list(analyze(args.arm, args.reference, dp.motion.clocks(args.tool, args.trace),
                            ZoneInfo(args.log_zone)))
    except (OSError, KeyError, TypeError, IndexError, ValueError, OverflowError, csv.Error,
            subprocess.CalledProcessError):
        p.error("check drive logs, shared route, time zone, counters and same-boot trace")
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[-1].keys(), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()})
