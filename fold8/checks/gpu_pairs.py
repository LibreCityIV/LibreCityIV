"""Fold8 KGSL and display totals for positional ARM64/Reference 150 pairs.

Read the private versus.py inputs. Emit only numbered runs and aggregates.
Frequency shares refer to active GPU time, not the length of the window.
"""
import argparse
import csv
from dataclasses import dataclass
from pathlib import Path
import sys

import cadence
import versus


@dataclass(frozen=True)
class Window:
    index: int
    elapsed_us: int
    clocks: tuple
    displays: int
    target: int
    busy_us: int
    sampled_us: int

    def at_282(self, minimum):
        # Compare integer microseconds even for the exact 100% selection.
        return 100 * self.clocks[versus.MHZ.index(282)] >= minimum * sum(self.clocks)


def counters(path):
    rows = path.read_text().splitlines()
    elapsed = round(float(rows[0].split()[0]) * 1_000_000)
    busy, sampled = map(int, rows[2].split())
    if not 0 <= busy <= sampled:
        raise ValueError("invalid gpubusy counters")
    return elapsed, tuple(map(int, rows[3].split())), (busy, sampled)


def read_run(root, reference):
    # Reuse the layer, history overlap, schedule, refresh and KGSL reset checks.
    rows = list(versus.analyze(root, reference, per_window=True))
    start, prev, last_busy = counters(root / "meters00.txt")
    result = []
    for row in rows:
        index = row["i"]
        end, cur, reading = counters(root / f"meters{index:02}.txt")
        clocks = tuple(y-x for x, y in zip(prev, cur))
        elapsed = end - start
        if (len(clocks) != len(versus.MHZ) or min(clocks) < 0 or
                not 0 < sum(clocks) <= elapsed * 1.03):
            raise ValueError("invalid KGSL window")
        # gpubusy reports a separate driver interval, not a monotonic total.
        # Omit repeated or overlong readings from this cross-check only.
        busy, sampled = reading if reading != last_busy and reading[1] <= elapsed else (0, 0)
        n = row["intervals"]
        # versus computes this percentage before any CSV rounding.
        target = round(row["target_pct"] * n / 100)
        result.append(Window(index, elapsed, clocks, n, target, busy, sampled))
        start, prev, last_busy = end, cur, reading
    return result


def select(arm, win, selection):
    if [v.index for v in arm] != [v.index for v in win]:
        raise ValueError("unaligned windows")
    if selection == "all":
        return arm, win
    if selection == "before_walk":
        return tuple([v for v in run if 3 <= v.index <= 14] for run in (arm, win))
    threshold = {"quiet": 0, "paired95": 95, "paired100": 100}[selection]
    pairs = [(a, w) for a, w in zip(arm, win) if a.index not in (1, 2, 15, 29)
             and a.at_282(threshold) and w.at_282(threshold)]
    return [a for a, _ in pairs], [w for _, w in pairs]


def summarize(windows):
    # Pool deltas of the selected windows only. Gaps between them never count.
    times = {f: sum(v.clocks[i] for v in windows) for i, f in enumerate(versus.MHZ)}
    active = sum(times.values())
    elapsed = sum(v.elapsed_us for v in windows)
    cycles = sum(t*f for f, t in times.items())
    sampled = sum(v.sampled_us for v in windows)
    n = sum(v.displays for v in windows)

    def pct(part, total):
        return 100 * part / total if total else None

    return dict(windows=len(windows), n=n, meter_s=elapsed/1e6, gpu_active_s=active/1e6,
                gpu_pct=pct(active, elapsed), gpu_mhz=cycles/active if active else None,
                gpu_mcycles_per_display=cycles/(n*1e6) if n else None,
                active_222_pct=pct(times[222], active), active_282_pct=pct(times[282], active),
                active_342_pct=pct(times[342], active),
                active_other_pct=pct(active-times[222]-times[282]-times[342], active),
                target_pct=pct(sum(v.target for v in windows), n),
                gpubusy_pct=pct(sum(v.busy_us for v in windows), sampled),
                gpubusy_s=sampled/1e6, gpubusy_coverage_pct=pct(sampled, elapsed))


def analyze(arm, reference):
    if not arm or len(arm) != len(reference):
        raise ValueError("expected one Reference 150 run per ARM64 run, in matching order")
    if len({p.resolve() for p in arm + reference}) != 2 * len(arm):
        raise ValueError("duplicate run")
    cadence.same_package(arm)
    runs = [(read_run(a, False), read_run(w, True)) for a, w in zip(arm, reference)]
    for selection in ("all", "before_walk", "quiet", "paired95", "paired100"):
        pooled = {"ARM64": [], "Reference 150": []}
        for i, (a, w) in enumerate(runs, 1):
            for platform, subset in zip(pooled, select(a, w, selection)):
                pooled[platform].extend(subset)
                indices = "|".join(str(v.index) for v in subset) if selection.startswith("paired") else ""
                yield dict(selection=selection, pair=i, platform=platform, indices=indices,
                           **summarize(subset))
        for platform, subset in pooled.items():
            yield dict(selection=selection, pair="all", platform=platform, indices="",
                       **summarize(subset))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", type=Path, nargs="+", required=True)
    parser.add_argument("--reference", type=Path, nargs="+", required=True)
    args = parser.parse_args()
    try:
        rows = list(analyze(args.arm, args.reference))
    except (ValueError, IndexError, OSError, OverflowError):
        parser.error("invalid or incomplete GPU comparison inputs")
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()})


if __name__ == "__main__":
    main()
