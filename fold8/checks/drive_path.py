"""Compare two private 190 s FoldDrive recordings. Output relative aggregates only."""
import argparse
import csv
from itertools import accumulate, groupby
import json
import math
from pathlib import Path
import re
from typing import NamedTuple


LIMIT_MS = 190_000
SUSTAINED_MS = 21 * 60_000
MOVING_MPS = .65
STOP_MS = 5_000
RADIUS_M = 15  # Includes the three legal starting spaces, 6.5 m apart.
PHASES = ["loaded", "door", "parked", "seat", "start"]


class Invalid(ValueError):
    pass


def check(condition, message):
    if not condition:
        raise Invalid(message)


def goals():
    header = Path(__file__).resolve().parents[2] / "runtime/win32/fold8_drive.h"
    table = header.read_text().split("fold_drive_goals[][3] = {", 1)[1].split("};", 1)[0]
    points = [tuple(map(float, s.split(","))) for s in re.findall(r"\{([^{}]+)\}", table)]
    check(len(points) == 30 and all(len(p) == 3 for p in points), "route definition")
    return points


class Point(NamedTuple):
    ms: int
    pos: tuple
    speed: float
    signal: bool


def point(data, ms, car):
    xyz = data.get("pos", data)
    pos = tuple(float(xyz[k]) for k in "xyz")
    speed = float(data["speed"])
    check(int(data["car"]) == car and car != 0, "vehicle changed")
    check(all(abs(x) <= 10000 for x in pos) and math.isfinite(speed) and speed >= 0,
          "invalid position or speed")
    check(data["signal"] in ("0", "1", False, True), "invalid signal")
    return Point(ms, pos, speed, data["signal"] in ("1", True))


def continuous(a, b):
    # Same continuity bound as the two drivers. Do not repair a teleport.
    limit = 5 + 1.5*max(a.speed, b.speed)*(b.ms-a.ms)/1000
    check(math.dist(a.pos, b.pos) <= limit, "discontinuous drive")


def read(path, reference, *, sustained=False):
    with path.open() as src:
        events = json.load(src) if reference else list(csv.DictReader(src))
    return parse(events, reference, sustained=sustained)


def parse(events, reference, *, sustained=False, laps=False):
    check(not laps or sustained, "laps require a sustained drive")
    check(not (sustained and reference), "sustained mode is native only")
    limit = SUSTAINED_MS if sustained else LIMIT_MS
    phases = [e["phase"] for e in events]
    tail = ["done", "released"] if reference else ["done"]
    check(phases[:5] == PHASES and phases[-len(tail):] == tail and "drive" in phases,
          "incomplete drive or phase failure")
    if reference:
        check(events[-1]["data"] is True, "release failure")
        check([e["seq"] for e in events] == list(range(1, len(events)+1)) and
              len({e["run"] for e in events}) == 1, "mixed or missing events")
    order = [int(e["epoch_ms" if reference else "frame"]) for e in events]
    check(order == sorted(order), "reversed event order")
    elapsed = [int(e["elapsed_ms"]) for e in events[4:]]
    check(0 <= elapsed[0] < limit and elapsed == sorted(elapsed), "reversed drive clock")
    if reference:
        check(len({t-ms for t, ms in zip(order[4:], elapsed)}) == 1, "inconsistent drive clock")
    route = goals()
    car = int(events[2].get("data", events[2])["car"])
    points, reached = [], []
    goal = None if reference else 0
    for e in events[2:-1] if reference else events[2:]:
        phase = e["phase"]
        data = e["data"] if reference else e
        ms = int(e["elapsed_ms"] or 0)
        if phase in ("parked", "seat", "start"):
            p = point(data, 0, car)
            check(p.speed < .4, "moving before departure")
            if phase == "parked":
                parked = p
            else:
                continuous(parked, p)
            if phase == "start":
                check(reference or int(data["goal"]) == 0, "wrong first goal")
                points.append(p)
            continue
        check(phase in ("drive", "done") or (reference and phase == "destination"),
              "unexpected drive event")
        previous = points[-1]
        # ARM logs the old goal in the sample that triggers the switch, then
        # the new goal on the next row. CLEO logs a separate destination event.
        if not reference or phase == "destination":
            new = int(data["goal"])
            if reference:
                check(0 <= new < len(route) and tuple(data["pt"]) == route[new],
                      "wrong destination")
                why = "start" if goal is None else "retry" if new == goal else "next"
                check(data["why"] == why, "wrong assignment reason")
            if goal is None:
                check(new == 0, "wrong first goal")
            elif new != goal:
                expected = 2 if laps and goal == 6 else (goal+1) % len(route)
                distance = math.dist(previous.pos[:2], route[goal][:2])
                check(new == expected and (distance < 23 if laps else distance <= 23.001),
                      "skipped or distant goal")
                if previous.ms <= limit:
                    reached.append(previous.ms)
            goal = new
            if phase == "destination":
                continue
        p = point(data, ms, car)
        continuous(previous, p)
        if phase == "done":
            # CLEO takes a fresh sample after its loop condition. It can cross
            # the deadline in the few milliseconds after the last drive note.
            if reference and previous.ms < limit <= ms:
                points.append(p)
            break
        check(int(data["goal"]) == goal, "unassigned goal")
        check(previous.ms < ms and previous.ms < limit, "out-of-order drive sample")
        points.append(p)

    prev, last = points[-2:]
    check(last.ms >= limit, "short drive")
    # The final poll can be slightly later than requested. Keep only the fraction
    # of that segment inside the common time budget, never count done twice.
    fraction = (limit-prev.ms)/(last.ms-prev.ms)
    pos = tuple(a+(b-a)*fraction for a, b in zip(prev.pos, last.pos))
    points[-1] = last._replace(ms=limit, pos=pos)
    return points, reached


def distances(points):
    return list(accumulate((math.dist(a.pos, b.pos) for a, b in zip(points, points[1:])),
                           initial=0.0))


def shared_prefix(a, b):
    """Monotone discrete Fréchet reachability. Waiting does not break the match.

    Maximize the shorter distance covered, then prefer the nearest endpoint.
    No later intersection can reconnect two paths after a genuine split.
    """
    sa, sb = distances(a), distances(b)
    prev = [0.0] + [math.inf]*len(b)
    best = None
    for i, p in enumerate(a):
        cur = [math.inf]
        for j, q in enumerate(b):
            least = min(prev[j], prev[j+1], cur[-1])
            sep = math.dist(p.pos, q.pos)
            cost = max(least, sep)
            cur.append(cost)
            if cost <= RADIUS_M:
                candidate = (min(sa[i], sb[j]), -sep, i, j, cost)
                if best is None or candidate > best:
                    best = candidate
        prev = cur
    if prev[-1] <= RADIUS_M:
        return len(a)-1, len(b)-1, prev[-1]
    return best[2:] if best else None


def summarize(points, reached):
    total = points[-1].ms
    length = distances(points)[-1]
    # Assign the preceding interval to the end sample, as in the driving loop.
    moving = lights = 0
    stops = []
    segments = zip(points, points[1:])
    for active, group in groupby(segments, key=lambda pair: pair[1].speed >= MOVING_MPS):
        intervals = list(group)
        start = intervals[0][0].ms
        ms = intervals[-1][1].ms - start
        if active:
            moving += ms
        else:
            red = sum(q.ms-p.ms for p, q in intervals if q.signal)
            lights += red
            if ms >= STOP_MS:
                stops.append(dict(start_s=start/1000, duration_s=ms/1000, signal_s=red/1000))
    targets = [ms/1000 for ms in reached if ms <= total]
    return dict(seconds=total/1000, distance_m=round(length, 2),
                max_gap_ms=max((b.ms-a.ms for a, b in zip(points, points[1:])), default=0),
                mean_kmh=round(3600*length/total, 2) if total else None,
                moving_s=moving/1000, stopped_s=(total-moving)/1000, signal_s=lights/1000,
                goals_reached=len(targets), goals_s=targets, stops=stops)


def compare(arm, win):
    a, ga = arm
    w, gw = win
    report = dict(phases=PHASES+["drive", "done"], reference_released=True,
                  duration_s=LIMIT_MS/1000, moving_mps=MOVING_MPS, long_stop_s=STOP_MS/1000,
                  radius_m=RADIUS_M, arm=summarize(a, ga), reference=summarize(w, gw),
                  common=None)
    matched = shared_prefix(a, w)
    if matched is not None:
        i, j, separation = matched
        complete = i == len(a)-1 and j == len(w)-1
        report["common"] = dict(complete=complete, max_separation_m=round(separation, 2))
        if not complete:
            report["common"].update(arm=summarize(a[:i+1], ga), reference=summarize(w[:j+1], gw))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", type=Path, required=True, help="Fold8 fold-drive.csv")
    parser.add_argument("--reference", type=Path, required=True, help="CLEO events.json")
    args = parser.parse_args()
    try:
        result = compare(read(args.arm, False), read(args.reference, True))
    except Invalid as exc:
        parser.error(str(exc))
    except (OSError, ValueError, TypeError, IndexError, KeyError, AttributeError, OverflowError, csv.Error):
        parser.error("cannot parse drive records")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
