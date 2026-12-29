"""Compare Fold8 30 FPS runs at 60 Hz. Keep replaced requests and distinct displays separate."""
import argparse
import csv
from pathlib import Path
import sys

import cadence
import road
from deadline_audit import EARLY_LIMIT, histories, P


FIELDS = ("run windows n seconds fps min_hz max_hz target_pct within_5ms_pct "
          "over_49_9_ms over_66_5_ms replaced ready_to_show_ms ready_to_show_p95_ms "
          "request_to_show_ms cpu_pct gpu_pct gpu_mcycles_per_display").split()


def steps(times, groups):
    if len(times) < 2 or len(times) != len(groups) or len(groups[0]) != 1:
        raise ValueError("incomplete display or request history")
    for (shown, requested, ready), group in zip(times, groups):
        if not group or group[-1] != requested or not 0 < ready <= shown:
            raise ValueError("missing or inconsistent displayed buffer")
    due = [q for group in groups for q in group]
    request = [b-a for a, b in zip(due, due[1:])]
    gaps = [b[0]-a[0] for a, b in zip(times, times[1:])]
    if min(request) < 0 or min(gaps) <= 0:
        raise ValueError("reversed deadlines or non-increasing displays")
    return dict(raw_steps=len(request), raw_exact_33=request.count(P), raw_repeat=request.count(0),
                raw_under_12_667=sum(0 < d < EARLY_LIMIT for d in request),
                raw_under_refresh=sum(0 < d < P//2 for d in request),
                raw_half_step=sum(d in (P//2, P-P//2) for d in request),
                raw_over_49_9=sum(d > 49_900_000 for d in request),
                shown_under_25=sum(d < 25_000_000 for d in gaps),
                ready_to_show_over_P=sum(s-r > P for s, _, r in times[1:]),
                replaced_per_1000_steps=round(1000*(len(request)-len(gaps))/len(request), 3),
                long_per_1000_shown=round(1000*sum(d > 49_900_000 for d in gaps)/len(gaps), 3))


def analyze(root):
    summary = next(road.analyze(root, False))
    times, groups = histories(root)
    extra = steps(times, groups)
    if (summary["section"] != "all" or summary["n"] != len(times)-1
            or summary["n"]+summary["replaced"] != extra["raw_steps"]):
        raise ValueError("road and request counts disagree")
    fields = FIELDS + [name for name in summary if name.startswith("long_ready_")]
    return {**{key: summary[key] for key in fields}, **extra}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path, nargs="+")
    args = parser.parse_args()
    if len({root.name for root in args.runs}) != len(args.runs):
        parser.error("specify unique run names")
    try:
        cadence.same_package(args.runs)
        rows = [analyze(root) for root in args.runs]
    except (ValueError, OSError, IndexError, OverflowError) as error:
        parser.error(error.strerror if isinstance(error, OSError) else str(error))
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()})


if __name__ == "__main__":
    main()
