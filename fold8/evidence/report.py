"""Recompute the display-interval table from the archived road summaries."""

import csv
from pathlib import Path
import sys


def report(source):
    # Other radii and speed filters reuse the same drive. Never pool them.
    bands = (("100", "300"), ("300", "500"), ("500", "750"))
    platforms = ("ARM64", "Winlator")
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
        if records["ARM64", "band", a, b][0] != records["Winlator", "band", a, b][0]:
            raise ValueError(f"unpaired road windows at {a}–{b} m")
    return "\n".join(output)


if __name__ == "__main__":
    try:
        with Path(__file__).with_name("deep-pairs.csv").open(encoding="utf-8", newline="") as src:
            print(report(src))
    except (OSError, csv.Error, KeyError, ValueError, TypeError) as error:
        sys.exit(f"Invalid deep-pairs.csv: {error}")
