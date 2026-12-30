"""Display evidence on matched moving sections of a finished lap21 recording."""
import argparse
from bisect import bisect_right
import csv
import json
from pathlib import Path

import cadence
import lab_laps
from drive_path import check
from road import LAP_WINDOWS

WARM_MS = 300_000
SPAN_NS = 1_700_000_000


def warm(samples, sections):
    visits = [(i, lo, hi) for i, (lo, hi) in enumerate(sections, 1) if lo >= WARM_MS]
    check(len(visits) >= 2, "need two complete visits after warm-up")
    a, b = visits[0], visits[-1]
    windows = [lab_laps.section([s for s in samples if lo < s.ms <= hi])
               for _, lo, hi in (a, b)]
    summary, matches = lab_laps.matching(*windows)
    return dict(summary, visits=[a[0], b[0]]), matches


def offsets(shown, bounds, groups):
    """Check each distinct selection, including changes inside the clock bracket."""
    low, high = bounds
    check(0 <= high-low < 40_000_000 and shown and all(a < b for a, b in zip(shown, shown[1:])),
          "invalid time bounds or display order")
    cuts = {low, high}
    for starts in groups:
        check(starts and all(a+SPAN_NS <= b for a, b in zip(starts, starts[1:])),
              "overlapping motion windows")
        check(shown[0] <= starts[0]+low and starts[-1]+high+SPAN_NS <= shown[-1],
              "incomplete display coverage")
        for t in starts:
            for edge in (t, t+SPAN_NS):
                # Include a display exactly at the right boundary. At the left
                # boundary that same display is only the preceding observation.
                i, j = (bisect_right(shown, edge+u) for u in (low, high))
                cuts.update(shown[k]-edge for k in range(i, j))
    return sorted(cuts)


def measure(shown, times, replacements, starts, origin):
    gaps, waits = [], []
    lost = 0
    for start in starts:
        lo = bisect_right(shown, start+origin)
        hi = bisect_right(shown, start+origin+SPAN_NS)
        check(hi > lo, "no displays in one motion window")
        for k in range(lo, hi):
            gaps.append(shown[k]-shown[k-1])
            waits.append(shown[k]-times[k][2])
            lost += replacements.get(shown[k], 0)
    n = len(gaps)
    return dict(n=n, displays_per_s=n*1e9/(len(starts)*SPAN_NS), replaced=lost,
                over_49_9_ms=sum(g > 49_900_000 for g in gaps), over_66_5_ms=sum(g > 66_500_000 for g in gaps),
                max_ms=max(gaps)/1e6, ready_to_show_p95_ms=sorted(waits)[(95*n-1)//100]/1e6)


def evaluate(times, replacements, bounds, matches):
    shown = [t for t, _, _ in times]
    groups = [[x[j]["ms"]*1_000_000 for x in matches] for j in (0, 1)]
    cuts = offsets(shown, bounds, groups)
    report = dict(origin_width_ms=(bounds[1]-bounds[0])/1e6, offsets=len(cuts))
    for label, starts in zip(("first", "last"), groups):
        results = [measure(shown, times, replacements, starts, t) for t in cuts]
        report[label] = {k: [min(r[k] for r in results), max(r[k] for r in results)] for k in results[0]}
    return report


def analyze(folder):
    check((folder / "lap-request").read_bytes() == b"lap21", "expected lap21")
    observed = lab_laps.observe(folder)[0]
    samples = lab_laps.recording(folder, True)[0]
    summary, pairs = warm(samples, observed["sections_ms"])
    bounds = lab_laps.origin(folder, samples)
    rows = cadence.analyze(folder, periods=True)
    check(len(rows) == LAP_WINDOWS, "need a complete lap21 display sequence")
    replacements = {}
    times = cadence.triplets(folder, rows, replacements=replacements)
    return dict(route=observed["first_last"], warm=summary, **evaluate(times, replacements, bounds, pairs))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("run", type=Path)
    args = cli.parse_args()
    try:
        report = analyze(args.run)
    except lab_laps.road.Invalid as exc:
        cli.error(str(exc))
    except (OSError, ValueError, TypeError, csv.Error, KeyError, IndexError, OverflowError):
        cli.error("missing or malformed recording")
    print(json.dumps(report, allow_nan=False))


if __name__ == "__main__":
    main()
