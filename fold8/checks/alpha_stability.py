"""Screen a fixed A8 mip correction across the archived color multipliers.

The fit uses c39.x=1 only. Hold out all other values. Assume vertex alpha
one, no compression or lighting, and the same diagonal sweep as alpha_coverage.
CSV columns show changes from the plain mip in percentage points or counts.
Positive means worse. With --summary, count regressions by method and split.
The optional CE input is read only.
"""
import argparse
from bisect import bisect_left
from collections import Counter
import csv
from itertools import accumulate
import math
from pathlib import Path
import sys
import zlib

import alpha_coverage as ac
import plant_alpha

SURVEY = Path(__file__).resolve().parents[1] / "evidence/visual-survey.csv"
METRICS = ("error", "swing", "jump", "empty", "jump4", "empty4")


def multipliers(rows):
    """Keep distinct observed float values. All four reference histograms agree."""
    seen = {}
    for r in rows:
        if r["scene"] != "road":
            continue
        run = r["run"]
        counts = {}
        for pair in r["color_c39_x"].split():
            x, count = pair.split("=")
            x, count = float(x), int(count)
            if not 0 < x <= 1 or x in counts or count <= 0:
                raise ValueError("invalid color multiplier histogram")
            counts[x] = count
        if run in seen or sum(counts.values()) != int(r["color"]):
            raise ValueError("unexpected reference run or draw count")
        seen[run] = counts
    if (set(seen) != set("ABCD") or any(c != seen["A"] for c in seen.values())
            or 1 not in seen["A"] or len(seen["A"]) < 2):
        raise ValueError("review reference road multipliers")
    return sorted(seen["A"], reverse=True)


def match(tile, base):
    """Match empirical cumulative distributions, rounding to A8 after interpolation.

    Compare skimage.exposure.match_histograms, histogram_matching.py v0.25.2.
    Synthetic checks do not require NumPy/SciPy.
    """
    freq, ref = Counter(tile), Counter(base)
    values = sorted(ref)
    cdf = list(accumulate(ref[v] for v in values))
    mapping = bytearray(256)
    total = 0
    for x in sorted(freq):
        total += freq[x]
        rank = total * len(base) / len(tile)
        i = bisect_left(cdf, rank)
        hi, lo = values[i], values[max(0, i-1)]
        mapping[x] = round(hi - (cdf[i] - rank) / ref[hi] * (hi - lo))
    return tile.translate(mapping)


def measure(data, n, cutoff, factor, target):
    stats = ac.motion(data, n, cutoff, factor)
    stats["error"] = abs(ac.coverage(data, n, cutoff) - target)
    return stats


def compare(base, xs):
    n = math.isqrt(len(base))
    if n*n != len(base) or n < 16 or n & (n-1):
        raise ValueError("expected a square power-of-two A8 tile, side >= 16")
    if 1 not in xs or not all(0 < x <= 1 for x in xs):
        raise ValueError("need a unit reference and valid multipliers")
    targets = {x: ac.coverage(base, n, 45/x) for x in xs}
    tile = base
    for factor in (2, 4, 8, 16):
        tile = ac.downsample(tile, n)
        n //= 2
        scale, scaled, _ = ac.fit(tile, n, 45, targets[1])
        matched = match(tile, base)
        for x, target in targets.items():
            plain = measure(tile, n, 45/x, factor, target)
            for name, trial in (("fit", scaled), ("cdf", matched)):
                change = measure(trial, n, 45/x, factor, target)
                delta = {k: change[k] - plain[k] for k in METRICS}
                yield dict(factor=factor, method=name, scale=scale if name == "fit" else "",
                           c39_x=x, holdout=int(x != 1), **delta,
                           worse=" ".join(k for k in METRICS if delta[k] > 0))


def summary(rows):
    """Count cases with any regression once, even if several metrics worsen."""
    for method in ("fit", "cdf"):
        for holdout in (0, 1):
            group = [r for r in rows if r["method"] == method and r["holdout"] == holdout]
            failures = [r for r in group if r["worse"]]
            levels = {(r["tile"], r["factor"]) for r in failures}
            yield [method, holdout, len(group), len(failures), len(levels),
                   *(sum(r[k] > 0 for r in group) for k in METRICS)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ce", type=Path, help="also check two CE grass masks with Pillow 13.0.0")
    parser.add_argument("--summary", action="store_true", help="print counts of regressions")
    args = parser.parse_args()
    try:
        with SURVEY.open(newline="") as stream:
            xs = multipliers(csv.DictReader(stream))
        tiles = {"grid": ac.grid()}
        if args.ce:
            tiles.update(plant_alpha.masks(args.ce))
        rows = [dict(tile=name, **row) for name, tile in tiles.items() for row in compare(tile, xs)]
        writer = csv.writer(sys.stdout, lineterminator="\n")
        if args.summary:
            writer.writerow(["method", "holdout", "cases", "worse", "worse_tile_levels", *METRICS])
            writer.writerows(summary(rows))
            return
        writer.writerow(["tile", "factor", "method", "scale", "c39_x", "holdout",
                         "error_pp", "swing_pp", "jump_pp", "empty", "jump4_pp", "empty4", "worse"])
        for row in rows:
            changes = [row[k] if k.startswith("empty") else f"{100 * row[k]:.6f}" for k in METRICS]
            writer.writerow([row["tile"], row["factor"], row["method"], row["scale"],
                             row["c39_x"], row["holdout"], *changes, row["worse"]])
    except (OSError, ValueError, ImportError, zlib.error, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
