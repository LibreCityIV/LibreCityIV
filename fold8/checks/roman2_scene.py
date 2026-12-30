"""Locate the late Roman2 descent and junction in a Roman2-Observed return.

Use the first crossing of each road section, never the mission outcome, speed,
gap or maneuver type. Frame numbers bracket the guest polls. They do not
measure display cadence. Coverage describes the trajectory only. Observer
samples use half-open time intervals. A type of -1 means unknown.
"""
import argparse
import csv
import hashlib
import io
from itertools import groupby, pairwise
import json
import math
from pathlib import Path
from typing import NamedTuple

from drive_path import check


class Poll(NamedTuple):
    ms: int
    frame: int
    pos: tuple


def read(root, name):
    data = (root / f"{name}.csv").read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    check(f"{name} {digest}" in (root / "README.md").read_text(), f"{name} digest")
    return list(csv.DictReader(io.StringIO(data.decode())))


def road(rows):
    last = None
    for row in rows:
        if row["phase"] != "driving-back":
            check(last is None, "return interrupted")
            continue
        p = Poll(int(row["game_ms"]), int(row["frame"]),
                 tuple(float(row["game_" + k]) for k in "xyz"))
        check(all(abs(x) <= 10000 for x in p.pos), "bad position")
        check(all(row[k] == "1" for k in ("mission", "instances", "control")) and
              all(row[k] == "0" for k in ("cut_ms", "stick_x", "stick_y")), "drive state")
        if last:
            dt = p.ms - last.ms
            check(0 < dt < 500 and p.frame > last.frame, "poll gap or order")
            # Same jump guard as fold_cab_step, with rounded CSV coordinates.
            check(math.dist(last.pos, p.pos) <= 1.002 + .025 * dt, "position jump")
        yield p
        last = p


def paired(points, observations):
    polls = {(p.ms, p.frame) for p in points}
    first, last = points[0], points[-1]
    samples = []
    for r in observations:
        ms, frame = int(r["ms"]), int(r["frame"])
        if not (first.ms <= ms < last.ms or first.frame <= frame < last.frame):
            continue
        check((ms, frame) in polls and r["phase"] == "driving-back"
              and r["edge"] == "none", "unpaired observer")
        check(not samples or int(samples[-1]["ms"]) < ms, "observer order")
        samples.append(r)
    return samples


def section(points, observations, complete):
    first, last = points[0], points[-1]
    samples = [r for r in observations if first.ms <= int(r["ms"]) < last.ms]
    stamps = [int(r["ms"]) for r in samples]
    gaps = [(int(r["gap_dm"]), int(r["frame"])) for r in samples if int(r["gap_dm"]) >= 0]
    return dict(complete=complete, frames=[first.frame, last.frame], ms=last.ms-first.ms,
                path_m=round(sum(math.dist(p.pos, q.pos) for p, q in pairwise(points)), 2),
                drop_m=round(first.pos[2]-last.pos[2], 2),
                polls=len(points), observations=len(samples),
                max_observer_gap_ms=max(b-a for a, b in pairwise([first.ms, *stamps, last.ms])),
                gap_samples=len(gaps), min_gap_m=min(gaps)[0]/10 if gaps else None,
                min_gap_frame=min(gaps)[1] if gaps else None,
                types=[k for k, _ in groupby(int(r.get("kind", -1)) for r in samples)])


def analyze(rows, observations):
    points = []
    # First southbound crossing on the street near X=910, then the turn west.
    # A different approach or exit is outside this scene. Retain the slow
    # approach, any reversing, and the complete delay before the first exit.
    start = split = end = None
    for a, b in pairwise(road(rows)):
        i = len(points)
        points.append(b)
        x, y, z = b.pos
        if start is None:
            if a.pos[1] > -110 >= y:
                check(all(abs(p.pos[0]-910) <= 10 and abs(p.pos[2]-27) <= 4
                          for p in (a, b)), "different approach")
                start = i
        elif split is None:
            check(abs(x-910) <= 10 and y <= -100 and 14 <= z <= 31, "different descent")
            if y <= -220:
                split = i
        else:
            check(-250 <= y <= -210 and x <= 925 and abs(z-18) <= 4, "different junction")
            if x <= 895:
                check(max(a.pos[1], y) <= -230, "different exit")
                end = i
                break
    if start is None:
        return {"coverage": "not reached"}
    observations = paired(points[start:], observations)
    result = {"coverage": "complete" if end is not None else "partial"}
    for name, lo, hi in (("descent", start, split), ("junction", split, end)):
        if lo is not None:
            stop = hi + 1 if hi is not None else len(points)
            result[name] = section(points[lo:stop], observations, hi is not None)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="sanitized return with README and two CSVs")
    root = parser.parse_args().directory
    try:
        print(json.dumps(analyze(read(root, "trajectory"), read(root, "observations")), indent=2))
    except (OSError, KeyError, TypeError, ValueError, csv.Error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
