"""Show the historical display comparison or two pairs of Fold8 repeats."""

import argparse
import csv
from pathlib import Path
import sys


def report(source):
    # Other radii and speed filters reuse the same drive. Never pool them.
    bands = (("100", "300"), ("300", "500"), ("500", "750"))
    platforms = ("ARM64", "Reference 150")
    records = {}
    for line, row in enumerate(csv.DictReader(source, strict=True), 2):
        if row["selection"] not in ("location", "band") or row["radius_m"] != "10":
            continue
        if row["pad_ms"] != "100" or row["platform"] not in platforms:
            raise ValueError(f"unrecognized comparison at line {line}")
        key = row["platform"], row["selection"], row["from_m"], row["to_m"]
        if key in records:
            raise ValueError(f"duplicate comparison at line {line}")
        pairs, n, slow = (int(row[k]) for k in ("pairs", "n", "over_49_9_ms"))
        if not (0 < pairs <= n and 0 <= slow <= n):
            raise ValueError(f"invalid window or interval counts at line {line}")
        # Both exported columns round to six decimals.
        seconds = float(row["seconds"])
        if not (seconds > 0 and abs(seconds * float(row["fps"]) - n) < 0.001):
            raise ValueError(f"duration and display rate disagree at line {line}")
        records[key] = pairs, n, slow

    if len(records) != 8:
        raise ValueError("expected one total and three road bands for each platform")
    output = []
    for platform in platforms:
        total = records[platform, "location", "100", "750"]
        parts = [records[platform, "band", a, b] for a, b in bands]
        if total[0] != 40 or total != tuple(map(sum, zip(*parts))):
            raise ValueError(f"inconsistent road totals for {platform}")
        _, n, slow = total
        output.append(f"| {platform} | {slow:,} / {n:,} | {100 * slow / n:.2f}% |")
    for a, b in bands:
        if records["ARM64", "band", a, b][0] != records["Reference 150", "band", a, b][0]:
            raise ValueError(f"unpaired road windows at {a}–{b} m")
    return "\n".join(output)


def lab_repeats(source):
    """Keep control pairs separate. Each uses a different APK and route sample."""
    pairs = [
        ("M1", "0d9bc275e", "63b3ee045efb", ("r2road03", "r2road04")),
        ("Earlier", "f0d148123", "2fda8eb0cf77", ("mroad02", "mroad03")),
    ]
    expected = {name: (label, commit, apk) for label, commit, apk, names in pairs for name in names}
    policy = dict(clips="0", stream="1", absolute_sleep="1", ps12_center="0", probe="ft+sched")
    runs = {}
    for row in csv.DictReader(source, strict=True):
        name = row["run"]
        if name not in expected:
            continue
        if name in runs:
            raise ValueError(f"duplicate run {name}")
        label, commit, apk = expected[name]
        if (row["commit"], row["apk"]) != (commit, apk):
            raise ValueError(f"unexpected control build for {name}")
        # A shared APK alone does not establish a shared timing policy.
        if any(row[key] != value for key, value in policy.items()):
            raise ValueError(f"unexpected control settings for {name}")
        gaps, n = int(row["over_49_9"]), int(row["intervals"])
        if not 0 <= gaps <= n or n <= 0 or f"{1000 * gaps / n:.3f}" != row["gaps_per_1000"]:
            raise ValueError(f"inconsistent gap counts for {name}")
        hz, p99 = float(row["hz"]), float(row["p99_ms"])
        if not (abs(hz * float(row["display_s"]) - n) < 0.1
                and 0 < float(row["p95_ms"]) <= p99 <= float(row["max_ms"])):
            raise ValueError(f"inconsistent display timing for {name}")
        runs[name] = (f"| {label} | {name} | {hz:.2f} | {p99:.2f} | "
                      f'{gaps:,} / {n:,} | {row["gaps_per_1000"]} |')
    if runs.keys() != expected.keys():
        raise ValueError("missing control runs: " + ", ".join(sorted(expected.keys() - runs.keys())))
    return "\n".join(runs[name] for name in expected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab", action="store_true", help="show both pairs of Fold8 repeats")
    lab = parser.parse_args().lab
    name = "lab-drive.csv" if lab else "deep-pairs.csv"
    try:
        with Path(__file__).with_name(name).open(encoding="utf-8", newline="") as src:
            if lab:
                rows = lab_repeats(src)
                print("| Pair | Run | FPS | p99 ms | Gaps >49.9 ms / intervals | Per 1,000 |")
                print("| --- | --- | ---: | ---: | ---: | ---: |")
                print(rows)
            else:
                print(report(src))
    except (OSError, csv.Error, KeyError, ValueError, TypeError) as error:
        sys.exit(f"Invalid {name}: {error}")
