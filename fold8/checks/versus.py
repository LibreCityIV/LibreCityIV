"""Fold8 CE and isolated Reference 150. Analyze private samples, print aggregates only."""
import argparse
import csv
import math
from pathlib import Path
import sys

import cadence


# SM-F971B, in the observed order of gpu_available_frequencies.
MHZ = (1300, 1200, 1100, 1050, 1000, 902, 826, 726, 646, 578, 500, 461,
       422, 382, 342, 282, 222, 191, 160)


def meter(path):
    rows = path.read_text().splitlines()
    if len(rows) != 5 or not rows[4].startswith("cpu "):
        raise ValueError("expected uptime, MHz, gpubusy, gpu_clock_stats and aggregate cpu")
    uptime, idle = map(float, rows[0].split())
    clocks = list(map(int, rows[3].split()))
    cpu = list(map(int, rows[4].split()[1:9]))  # guest times are already included
    if (len(clocks) != len(MHZ) or len(cpu) != 8 or min(clocks + cpu) < 0 or
            not math.isfinite(uptime) or uptime <= 0 or not math.isfinite(idle) or idle < 0):
        raise ValueError("invalid counters")
    return uptime, clocks, cpu, idle


def resources(samples, seconds, count, *, strict=True):
    for (t, g, c, a), (u, h, d, b) in zip(samples, samples[1:]):
        # iowait can decrease. Reject an aggregate reset, not a single iowait tick.
        if u <= t or b < a or any(x > y for x, y in zip(g, h)) or sum(d) <= sum(c):
            raise ValueError("counter reset or reversed sample")
    t, g, c, a = samples[0]
    u, h, d, b = samples[-1]
    dt = u-t
    if abs(seconds-dt) > .20:
        raise ValueError("display and counter spans disagree")
    ticks = [y-x for x, y in zip(c, d)]
    busy = sum(ticks[i] for i in (0, 1, 2, 5, 6))
    # 8 CPUs and USER_HZ=100 on this device. Reject partial CPU histories.
    coverage = sum(ticks)/(800*dt)
    valid_cpu = .95 <= coverage <= 1.05
    if not 0 <= busy <= sum(ticks) or (strict and not valid_cpu) or b-a > 8*dt+.02:
        raise ValueError("unexpected CPU accounting")
    active = [(y-x)/1e6 for x, y in zip(g, h)]
    gpu = sum(active)
    if not 0 < gpu <= dt*1.03:
        raise ValueError("unexpected KGSL active time")
    cycles = sum(t*f for t, f in zip(active, MHZ))
    # Keep display and GPU samples intact even if a short CPU sample is suspect.
    return dict(cpu_pct=100*busy/sum(ticks) if valid_cpu else None,
                cpu_ticks_pct=100*coverage, nonidle_pct=100*(1-(b-a)/(8*dt)),
                gpu_pct=100*gpu/dt,
                gpu_mhz=cycles/gpu, gpu_mcycles_per_display=cycles/count)


def summarize(windows, meters, first, last, *, strict=True):
    gaps = sorted(g for window in windows[first-1:last] for g in window)
    count = len(gaps)
    seconds = sum(gaps)/1e9
    info = resources(meters[first-1:last+1], seconds, count, strict=strict)

    def near_target(tolerance_ms):
        # Compare integer nanoseconds against the exact 1/30 s period.
        limit = 30_000_000*tolerance_ms
        return 100*sum(abs(30*g-1_000_000_000) < limit for g in gaps)/count

    return dict(first=first, last=last, n=count, seconds=seconds, fps=count/seconds,
                p95_ms=gaps[(95*count-1)//100]/1e6, p99_ms=gaps[(99*count-1)//100]/1e6,
                max_ms=gaps[-1]/1e6, over_49_9_ms=sum(g > 49_900_000 for g in gaps),
                over_66_5_ms=sum(g > 66_500_000 for g in gaps),
                target_pct=near_target(1), within_5ms_pct=near_target(5),
                **info)


def analyze(root, reference, *, per_window=False):
    windows = []
    rows = cadence.analyze(root, periods=True, reference=reference, intervals=windows)
    if len(rows) != 42 or [r["i"] for r in rows if r["phase"] == "active"] != [15, 29]:
        raise ValueError("expected 42 windows and two W inputs at 15 and 29")
    if any(not 16_600_000 <= r[key] <= 16_750_000 for r in rows
           for key in ("begin_period_ns", "end_period_ns")):
        raise ValueError("not a 60 Hz session")
    meters = [meter(root / f"meters{i:02}.txt") for i in range(len(rows)+1)]
    if per_window:
        for i, row in enumerate(rows):
            part = summarize(windows, meters, i+1, i+1, strict=False)
            yield dict(**row, platform="Reference 150" if reference else "ARM64",
                       **{k: part[k] for k in ("fps", "p99_ms", "target_pct", "within_5ms_pct", "cpu_pct",
                                                "cpu_ticks_pct", "nonidle_pct",
                                                "gpu_pct", "gpu_mhz", "gpu_mcycles_per_display")})
        return
    for first, last in ((1, 42), (3, 42), (3, 14)):
        yield dict(run=root.name, platform="Reference 150" if reference else "ARM64",
                   **summarize(windows, meters, first, last))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--windows", action="store_true", help="one row per display window")
    parser.add_argument("--arm", type=Path, nargs="+", required=True)
    parser.add_argument("--reference", type=Path, nargs="+", required=True)
    args = parser.parse_args()
    names = [p.name for p in args.arm + args.reference]
    if len(names) != len(set(names)):
        parser.error("duplicate run name")
    try:
        cadence.same_package(args.arm)
        rows = [r for win, group in [(False, args.arm), (True, args.reference)]
                for root in group for r in analyze(root, win, per_window=args.windows)]
    except (ValueError, IndexError, OSError) as exc:
        parser.error(exc.strerror if isinstance(exc, OSError) else str(exc))
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()})


if __name__ == "__main__":
    main()
