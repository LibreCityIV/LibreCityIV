"""Screen-space preflight for Playground bursts. Never align images or grade the effect."""
import argparse
import csv
import hashlib
from itertools import combinations
import json
import math
from pathlib import Path
import sys

import playground as pg
import playground_perfetto

WIDTH, HEIGHT = 2040, 1540
HEADER = f"P6\n{WIDTH} {HEIGHT}\n255\n".encode()


def read(path):
    import cv2
    import numpy as np
    # FoldInputs writes one specific P6 layout. Check size before decoding.
    with path.open("rb") as src:
        pg.require(src.read(len(HEADER)) == HEADER, "unexpected FoldInputs image")
        raw = src.read(WIDTH * HEIGHT * 3 + 1)
    pg.require(len(raw) == WIDTH * HEIGHT * 3, "incomplete or oversized image")
    rgb = np.frombuffer(raw, np.uint8).reshape(HEIGHT, WIDTH, 3)
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)


def measure(a, b, limit, *, bottom=HEIGHT//2):
    """Track points above a fixed row, including any moving objects in that region."""
    import cv2 as cv
    import numpy as np
    mask = np.zeros_like(a)
    mask[60:bottom, 60:-60] = 255
    p = cv.goodFeaturesToTrack(a, 350, .01, 24, mask=mask, blockSize=7)
    if p is None:
        return dict(status="insufficient", tracks=0, cells=0)
    opts = dict(winSize=(31, 31), maxLevel=4)
    q, ok, err = cv.calcOpticalFlowPyrLK(a, b, p, None, **opts)
    r, back, _ = cv.calcOpticalFlowPyrLK(b, a, q, None, **opts)
    inside = ((q >= 0) & (q < [WIDTH, bottom])).all(axis=2)
    keep = (ok & back & inside & (np.linalg.norm(r-p, axis=2) < 1) & (err < 12)).ravel().astype(bool)
    start = p[keep, 0]
    cells = (start / [WIDTH/4, bottom/2]).astype(int) @ [1, 4]
    occupied = int((np.bincount(cells, minlength=8) >= 3).sum())
    result = dict(status="insufficient", tracks=len(start), cells=occupied)
    if len(start) >= 40 and occupied >= 5:
        d = np.linalg.norm(q[keep, 0] - start, axis=1)
        median, p90 = np.quantile(d, [.5, .9])
        result.update(status="drift" if p90 > limit else "within_budget",
                      median_px=round(float(median), 3), p90_px=round(float(p90), 3))
    return result


def runs(spec, roots):
    # Re-audit every receipt. Reject a relabelled copy even in a different directory.
    original = spec["variant"] == "original"
    pg.require((original and 2 <= len(roots) <= 4) or (not original and len(roots) == 1),
               "supply 2..4 independent original roots or one A/B/A2 archive")
    seen, entries = set(), []
    for i, root in enumerate(roots, 1):
        for run in pg.series(spec, root)["runs"]:
            path = root / ("play-" + run["arm"])
            playground_perfetto.export(path)
            trace = path / "trace"
            digest = hashlib.sha256((trace / "frames.csv").read_bytes()).digest()
            pg.require(digest not in seen, "duplicate frame timeline")
            seen.add(digest)
            entries.append((f"run{i}" if original else run["arm"], trace, run["capture"]))
    return entries


def compare(spec, roots, limit):
    pg.require(math.isfinite(limit) and limit > 0, "expected positive finite pixel budget")
    entries = runs(spec, roots)
    rows = []

    def add(pair, group, index, src, dst, x, y):
        stats = measure(read(src / f"{x}.ppm"), read(dst / f"{y}.ppm"), limit)
        rows.append(dict(pair=pair, group=group, index=index, frames=[x, y], **stats))

    # Keep adjacent-frame motion separate from differences across processes.
    for name, src, groups in entries:
        for group, frames in enumerate(groups, 1):
            for i, (x, y) in enumerate(zip(frames, frames[1:]), 1):
                add([name, name], group, i, src, src, x, y)
    for (name, src, left), (other, dst, right) in combinations(entries, 2):
        for group, (lframes, rframes) in enumerate(zip(left, right, strict=True), 1):
            for i, (x, y) in enumerate(zip(lframes, rframes, strict=True), 1):
                add([name, other], group, i, src, dst, x, y)
    states = {row["status"] for row in rows}
    status = "insufficient" if "insufficient" in states else (
        "drift" if "drift" in states else "within_budget")
    return dict(status=status, scope="screen_motion_only", scenario_sha256=pg.plan(spec)["sha256"],
                p90_limit_px=limit, comparisons=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path)
    parser.add_argument("--root", type=Path, nargs="+", required=True)
    parser.add_argument("--max-px", type=float, default=2.0, help="exploratory p90 budget")
    args = parser.parse_args()
    try:
        report = compare(pg.read(args.scenario), args.root, args.max_px)
        print(json.dumps(report, indent=2, allow_nan=False))
        return 0 if report["status"] == "within_budget" else 1
    except (ImportError, OSError, ValueError, TypeError, KeyError, IndexError, OverflowError, csv.Error) as error:
        print(json.dumps(dict(status="invalid", error=str(error))))
        return 2


if __name__ == "__main__":
    sys.exit(main())
