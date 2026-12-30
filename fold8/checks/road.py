"""Offline Fold8 road runs, including input and long display intervals.

Summarize each run in full and by contiguous window halves. For odd lengths
the second half has one extra window. A single window has no half reports.
For lap21, keep the full recording and blocks on the six-window CPU grid.
"""
import argparse
import csv
from itertools import accumulate
from pathlib import Path
import sys

import cadence
import clock_probe
import versus


LAP_WINDOWS = 730
LAP_STRIDE = 6


def ranges(count, per_window, *, lap21=False):
    limit = LAP_WINDOWS if lap21 else 120
    if not 1 <= count <= limit:
        raise ValueError(f"expected 1 to {limit} road windows")
    if per_window:
        for i in range(1, count+1):
            yield "window", i, i
    elif lap21:
        yield "recorded", 1, count
        for i in range(0, count, LAP_STRIDE):
            yield "block", i+1, min(i+LAP_STRIDE, count)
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


def process_samples(root, meters, *, lap21=False):
    """Read the process counters bracketed by two /proc/uptime reads."""
    pid = (root / "pid").read_text().strip()
    tick = (root / "clock-tick").read_text().strip()
    if not pid.isdecimal() or int(pid) <= 0 or not tick.isdecimal() or int(tick) <= 0:
        raise ValueError("invalid process or tick rate")
    samples = {}
    previous = None
    for i, meter in enumerate(meters):
        if lap21 and i % LAP_STRIDE and i != LAP_WINDOWS:
            continue
        lines = (root / f"ticks{i:02}.txt").read_text().splitlines()
        if len(lines) != 3:
            raise ValueError("missing process sample bracket")
        # comm can contain spaces and closing parentheses. Number from field 3.
        before, stat, after = lines
        left, close, rest = stat.rpartition(")")
        fields = rest.split()
        if not close or not left.startswith(pid + " (") or len(fields) < 20:
            raise ValueError("unexpected process sample")
        try:
            utime, stime, start = (int(fields[n-3]) for n in (14, 15, 22))
            lo, hi = (float(line.split()[0]) for line in (before, after))
        except (ValueError, IndexError):
            raise ValueError("invalid process counters or timestamps") from None
        if not (0 < meter[0] <= lo <= hi < float("inf") and min(utime, stime, start) >= 0):
            raise ValueError("invalid process sample bounds")
        if previous is not None:
            prev, u, v, _, end = previous
            if start != prev or utime < u or stime < v or lo <= end:
                raise ValueError("restarted process or reversed counters")
        samples[i] = previous = (start, utime, stime, lo, hi)
    return int(tick), samples


def process_cost(process, meters, first, last, displays, seconds):
    """Use cumulative endpoints so a shared boundary cancels within a group."""
    hz, samples = process
    if last not in samples:
        # A stopped lap can end between scheduled samples. Preserve the tail
        # in display and GPU totals without attributing a partial CPU span.
        return dict(process_hz=hz, process_ticks=None, process_cpu_ms=None,
                    process_cpu_ms_per_display=None, process_start_lag_ms=None,
                    process_end_lag_ms=None, process_start_width_ms=None,
                    process_end_width_ms=None)
    _, user, kernel, lo, hi = samples[first-1]
    _, u, k, begin, end = samples[last]
    ticks = u-user + k-kernel
    ms = 1000*ticks/hz
    start_lag = hi-meters[first-1][0]
    end_lag = end-meters[last][0]
    # Same 200 ms span tolerance as the GPU meter. Bound both endpoints too.
    close = max(start_lag, end_lag, abs(begin-hi-seconds), abs(end-lo-seconds)) <= .20
    return dict(process_hz=hz, process_ticks=ticks, process_cpu_ms=ms,
                process_cpu_ms_per_display=ms/displays if close else None,
                process_start_lag_ms=1000*start_lag, process_end_lag_ms=1000*end_lag,
                process_start_width_ms=1000*(hi-lo), process_end_width_ms=1000*(end-begin))


def analyze(root, winlator, *, per_window=False, process=False, lap21=False):
    if lap21:
        if winlator or (root / "lap-request").read_bytes() != b"lap21":
            raise ValueError("expected a native lap21 recording")
        if process and per_window:
            raise ValueError("lap21 process samples cover blocks, not individual windows")
    rows = cadence.analyze(root, periods=True, winlator=winlator)
    sections = list(ranges(len(rows), per_window, lap21=lap21))
    replacements = {}
    times = cadence.triplets(root, rows, replacements=replacements)
    edges = [0, *accumulate(r["intervals"] for r in rows)]
    meters = [versus.meter(root / f"meters{i:02}.txt") for i in range(len(rows)+1)]
    samples = process_samples(root, meters, lap21=lap21) if process else None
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
        if samples:
            details.update(process_cost(samples, meters, first, last, len(block)-1,
                                        (block[-1][0]-block[0][0])/1e9))
        yield dict(run=rows[0]["run"], platform="Winlator" if winlator else "ARM64",
                   section=section, **details, first=first, last=last, windows=len(selected),
                   active_windows=sum(r["phase"] == "active" for r in selected),
                   replaced=sum(replacements.get(t, 0) for t, _, _ in block[1:]),
                   min_hz=1e9/max(periods), max_hz=1e9/min(periods),
                   **summarize(block, meters[first-1:last+1]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--windows", action="store_true", help="one row per measured window")
    parser.add_argument("--lap21", action="store_true", help="native lap21 coverage and six-window blocks")
    parser.add_argument("--process", action="store_true", help="include per-boundary game CPU ticks")
    parser.add_argument("--arm", type=Path, nargs="+", default=[])
    parser.add_argument("--winlator", type=Path, nargs="+", default=[])
    args = parser.parse_args()
    roots = args.arm + args.winlator
    if not roots or len({p.name for p in roots}) != len(roots):
        parser.error("specify unique run names")
    try:
        cadence.same_package(args.arm)
        rows = [r for p in roots for r in analyze(
            p, p in args.winlator, per_window=args.windows, process=args.process, lap21=args.lap21)]
    except (ValueError, IndexError, OSError, OverflowError) as exc:
        parser.error(exc.strerror if isinstance(exc, OSError) else str(exc))
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()})


if __name__ == "__main__":
    main()
