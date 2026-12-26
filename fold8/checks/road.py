"""Offline Fold8 road runs, including input and long display intervals.

Summarize each run in full and by contiguous window halves. For odd lengths
the second half has one extra window. A single window has no half reports.
"""
import argparse
import csv
from itertools import accumulate
from pathlib import Path
import sys

import cadence
import clock_probe
import versus


def ranges(count, per_window):
    if not 1 <= count <= 120:
        raise ValueError("expected 1 to 120 road windows")
    if per_window:
        for i in range(1, count+1):
            yield "window", i, i
    else:
        yield "all", 1, count
        if count > 1:
            yield "first_half", 1, count//2
            yield "second_half", count//2+1, count


def long_intervals(times):
    """Split long gaps by reported buffer readiness and requested display.

    The third --latency field can be Queue. Use sf_frames.py --history
    with a FrameTracer recording to cross-check against the acquire fence.
    The reference is one nominal frame after the *previous actual display*.
    It is not a hardware latch deadline. These counts do not infer which
    upstream component blocked or whether an earlier buffer was replaced.
    """
    counts = dict(long_ready_late_request_late=0, long_ready_late_request_by_slot=0,
                  long_ready_by_slot_request_late=0, long_ready_by_slot_request_by_slot=0)
    for (prev, _, _), (shown, requested, ready) in zip(times, times[1:]):
        if shown-prev <= 49_900_000:
            continue
        avail = "late" if 30*(ready-prev) > 1_000_000_000 else "by_slot"
        target = "late" if 30*(requested-prev) > 1_000_000_000 else "by_slot"
        counts[f"long_ready_{avail}_request_{target}"] += 1
    return counts


def summarize(times, meters):
    gaps = sorted(b[0]-a[0] for a, b in zip(times, times[1:]))
    n = len(gaps)
    seconds = (times[-1][0]-times[0][0])/1e9
    meter_s = meters[-1][0]-meters[0][0]
    # A freeze can leave the last display well before the meter sample.
    # Measure CPU and GPU over the actual meter span. Only normalize cycles
    # by displays if the spans satisfy the same 200 ms tolerance as versus.
    resources = versus.resources(meters, meter_s, n, strict=False)
    if abs(seconds-meter_s) > .20:
        resources["gpu_mcycles_per_display"] = None
    pooled = clock_probe.pooled([(times, meters[0], meters[-1])])
    shares = {k: v for k, v in pooled.items() if k.startswith("active_")}
    waits = sorted(shown-ready for shown, _, ready in times[1:])
    return dict(n=n, seconds=seconds, meter_s=meter_s, fps=pooled["fps"],
                p95_ms=gaps[(95*n-1)//100]/1e6, p99_ms=gaps[(99*n-1)//100]/1e6,
                max_ms=pooled["max_ms"], over_49_9_ms=pooled["over_49_9_ms"],
                over_66_5_ms=pooled["over_66_5_ms"], target_pct=pooled["target_pct"],
                within_5ms_pct=100*sum(abs(30*g-1_000_000_000) < 150_000_000 for g in gaps)/n,
                ready_to_show_p95_ms=waits[(95*n-1)//100]/1e6,
                **clock_probe.describe(times), **resources, **shares, **long_intervals(times))


def analyze(root, reference, *, per_window=False):
    rows = cadence.analyze(root, periods=True, reference=reference)
    sections = list(ranges(len(rows), per_window))
    replacements = {}
    times = cadence.triplets(root, rows, replacements=replacements)
    edges = [0, *accumulate(r["intervals"] for r in rows)]
    meters = [versus.meter(root / f"meters{i:02}.txt") for i in range(len(rows)+1)]
    for section, first, last in sections:
        selected = rows[first-1:last]
        # Include the preceding display as the interval origin, never as a
        # second observation of readiness, target time or display count.
        block = times[edges[first-1]:edges[last]+1]
        periods = [selected[0]["begin_period_ns"], *(r["end_period_ns"] for r in selected)]
        details = {}
        if per_window:
            details = {k: selected[0][k] for k in ("i", "phase", "overlap", "begin_period_ns",
                                                     "end_period_ns")}
        yield dict(run=rows[0]["run"], platform="Reference 150" if reference else "ARM64",
                   section=section, **details, first=first, last=last, windows=len(selected),
                   active_windows=sum(r["phase"] == "active" for r in selected),
                   replaced=sum(replacements.get(t, 0) for t, _, _ in block[1:]),
                   min_hz=1e9/max(periods), max_hz=1e9/min(periods),
                   **summarize(block, meters[first-1:last+1]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--windows", action="store_true", help="one row per measured window")
    parser.add_argument("--arm", type=Path, nargs="+", default=[])
    parser.add_argument("--reference", type=Path, nargs="+", default=[])
    args = parser.parse_args()
    roots = args.arm + args.reference
    if not roots or len({p.name for p in roots}) != len(roots):
        parser.error("specify unique run names")
    try:
        cadence.same_package(args.arm)
        rows = [r for p in roots for r in analyze(p, p in args.reference, per_window=args.windows)]
    except (ValueError, IndexError, OSError, OverflowError) as exc:
        parser.error(exc.strerror if isinstance(exc, OSError) else str(exc))
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()})


if __name__ == "__main__":
    main()
