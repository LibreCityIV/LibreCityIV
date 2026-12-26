"""Profile repeatable CE street render passes, comparing Turnip policies.

Fold8 outputs to a portrait swapchain after drawing landscape. Delimit
complete frame records by the terminal portrait pass, not CPU wall time.
These are GPU timestamps of the passes only, not wall time or energy.
"""
import argparse
from collections import Counter
import csv
from pathlib import Path
import statistics
import sys

import gpu_trace

FULL = (2040, 1540)
SWAP = (1540, 2040)
MRT = (*FULL, 5)
STEPS = ((1020, 770), (510, 385), (64, 64), (16, 16), (4, 4), (1, 1),
         (1, 1), (510, 385), (510, 385))


def street(frame):
    """Match the CE sequence by shapes and attachment counts, not pass ID."""
    sizes = [r[:2] for r in frame]
    targets = [r[:3] for r in frame]
    if targets.count(MRT) != 1 or sizes.count((1024, 1024)) != 4:
        return None
    geo = targets.index(MRT)
    if sizes[:geo].count((1024, 1024)) != 4:
        return None
    if sizes.count(STEPS[0]) != 1:
        return None
    down = sizes.index(STEPS[0])
    post = down + len(STEPS)
    if (down <= geo or tuple(sizes[down:post]) != STEPS or post >= len(frame)
            or targets[post] != (*FULL, 2) or frame[post][4] != 1):
        return None
    row = Counter()
    for i, (w, h, count, mode, draws, ns) in enumerate(frame):
        if i < geo:
            group = "before"
        elif i == geo:
            group = "mrt"
        elif i < down:
            group = "after_mrt"
        elif i < post:
            group = "reduce"
        elif i == post:
            group = "post"
        elif (w, h) == SWAP:
            group = "present"
        else:
            group = "tail"
        row[group] += ns
        row["total"] += ns
        row["draws"] += draws
        row[mode] += 1
        row["passes"] += 1
        if mode == "gmem":
            row["gmem_ns"] += ns
    return row


def windows(records):
    frame = None
    for op in records:
        if frame is not None:
            frame.append(op)
        if op[:3] == (*SWAP, 1):
            if frame:
                yield street(frame)
            frame = []


def summary(rows):
    if not rows:
        raise ValueError("no complete frames")
    totals = [r["total"] for r in rows]
    s = Counter()
    for row in rows:
        s.update(row)
    n = len(rows)
    return dict(frames=n, draws=round(s["draws"]/n, 2), passes=round(s["passes"]/n, 2),
                gmem_pct=round(100*s["gmem"]/s["passes"], 3),
                gmem_time_pct=round(100*s["gmem_ns"]/s["total"], 3),
                p50_ms=round(statistics.median(totals)/1e6, 4),
                p95_ms=round(sorted(totals)[(n*95-1)//100]/1e6, 4),
                **{k+"_ms": round(s[k]/n/1e6, 4) for k in
                   ("total", "before", "mrt", "after_mrt", "reduce", "post", "tail", "present")})


def analyze(root, count=480, warm=60):
    if count < 4 or count % 4 or warm < 0:
        raise ValueError("use four equal blocks")
    algo = next(gpu_trace.aggregate(root))["algorithm"]
    paths = [p for p in (root/"fold-pass-traces").glob("gpu-*.log") if p.stat().st_size]
    if len(paths) != 1:
        raise ValueError("expected one active GPU stream")
    with paths[0].open() as stream:
        samples = list(windows(gpu_trace.passes(stream)))
    # Keep an uninterrupted time span. Occasional extra passes (copies,
    # UI, etc.) break the exact shape. Report the missing rows explicitly.
    anchor = next((i for i in range(len(samples)-9)
                   if sum(bool(r) for r in samples[i:i+10]) >= 9), None)
    if anchor is None or anchor+warm+count > len(samples):
        raise ValueError(f"{root.name}: no complete street window")
    start = anchor+warm
    for block in range(5):
        a = start if not block else start+(block-1)*count//4
        b = a+(count if not block else count//4)
        kept = [row for row in samples[a:b] if row]
        if len(kept) < (b-a)*0.90:
            raise ValueError("insufficient street coverage")
        yield dict(run=root.name, algorithm=algo, block=block, first=a+1, skipped=b-a-len(kept),
                   **summary(kept))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", type=Path, nargs="+")
    parser.add_argument("--count", type=int, default=480)
    parser.add_argument("--warm", type=int, default=60)
    args = parser.parse_args()
    rows = [r for p in args.roots for r in analyze(p, args.count, args.warm)]
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
