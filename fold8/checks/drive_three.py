"""Compare two ARM64 builds and Reference 150 on the same ordered moving windows.

All three drives and the clock trace must come from the same boot. Public
output contains aggregates only. By default use the first shared stretch
after 100 m, ending on a 50 m boundary at or before 600 m.
"""
import argparse
import csv
from itertools import combinations
import math
from pathlib import Path
from statistics import mean
import subprocess
import sys
from zoneinfo import ZoneInfo

import cadence
import drive_pairs as pairs
import drive_path


def spread(group, key):
    values = [row[key] for row in group]
    return max(values) - min(values)


def diameter(group):
    return max(pairs.gap(a, b) for a, b in combinations(group, 2))


def match(first, second, third, radius=10, speed_delta=3):
    """Maximize triples then minimize the sum of their 3D diameters.

    A prefix can skip the last item of any one sequence, or use all three.
    Keep just two planes of scores. Neither FPS nor clocks enter the score.
    """
    empty = (0, 0, [])
    previous = [[empty] * (len(third)+1) for _ in range(len(second)+1)]
    for a in first:
        current = [[empty] * (len(third)+1)]
        for j, b in enumerate(second):
            line = [empty]
            possible = pairs.gap(a, b) <= radius and abs(a["speed"]-b["speed"]) <= speed_delta
            for k, c in enumerate(third):
                choices = [previous[j+1][k+1], current[j][k+1], line[-1]]
                group = (a, b, c)
                if possible and spread(group, "speed") <= speed_delta:
                    d = diameter(group)
                    if d <= radius:
                        n, score, groups = previous[j][k]
                        choices.append((n+1, score-d, groups+[group]))
                line.append(max(choices, key=lambda x: x[:2]))
            current.append(line)
        previous = current
    return previous[-1][-1][2]


def segment(paths):
    lengths = []
    for a, b in combinations(paths, 2):
        prefix = drive_path.shared_prefix(a, b)
        if not prefix:
            raise ValueError("no shared route")
        lengths.extend(drive_path.distances(p)[i] for p, i in zip((a, b), prefix[:2]))
    return min(lengths)


def analyze(roots, offsets, zone, limits=None, pad_ms=100):
    if len(roots) != 3 or len({p.resolve() for p in roots}) != 3 or pad_ms < 0:
        raise ValueError("expected three separate drives and nonnegative time margin")
    cadence.same_package(roots[:2])
    paths = [drive_path.read(root/("events.json" if i == 2 else "fold-drive.csv"), i == 2)[0]
             for i, root in enumerate(roots)]
    shared = segment(paths)
    if limits is None:
        limits = (100, min(600, int(shared//50)*50))
    if not 0 <= limits[0] < limits[1] <= shared:
        raise ValueError("segment outside shared route")
    runs = [pairs.moving_windows(root, i == 2, offsets, zone, pad_ms, limits, paths[i])
            for i, root in enumerate(roots)]
    windows, meters = zip(*runs)
    speed = match(*windows)
    for label, groups in [
            ("location", match(*windows, speed_delta=math.inf)),
            ("speed", speed),
            ("speed_and_mhz", [g for g in speed if spread(g, "gpu_mhz") <= 5])]:
        gaps = [diameter(g) for g in groups]
        for i, build in enumerate(("baseline", "candidate", "reference")):
            stats = pairs.summarize([g[i] for g in groups], meters[i])
            count = stats.pop("pairs")
            yield dict(selection=label, build=build, triples=count, pad_ms=pad_ms,
                       from_m=limits[0], to_m=limits[1], shared_m=shared,
                       mean_diameter_m=mean(gaps) if gaps else None,
                       max_diameter_m=max(gaps, default=None),
                       max_speed_delta_mps=max((spread(g, "speed") for g in groups), default=None),
                       max_mhz_delta=max((spread(g, "gpu_mhz") for g in groups), default=None),
                       **stats)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "candidate", "reference", "trace"):
        parser.add_argument("--"+name, type=Path, required=True)
    parser.add_argument("--tool", default="trace_processor_shell")
    parser.add_argument("--log-zone", default="UTC")
    parser.add_argument("--distance-m", type=int, nargs=2)
    parser.add_argument("--pad-ms", type=int, default=100)
    args = parser.parse_args()
    try:
        offsets = pairs.motion.clocks(args.tool, args.trace)
        rows = list(analyze((args.baseline, args.candidate, args.reference), offsets,
                            ZoneInfo(args.log_zone), args.distance_m, args.pad_ms))
    except (OSError, KeyError, TypeError, IndexError, ValueError, OverflowError, csv.Error,
            subprocess.CalledProcessError):
        parser.error("check three recordings, shared segment, same-boot trace and log time zone")
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()})


if __name__ == "__main__":
    main()
