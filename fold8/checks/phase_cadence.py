"""Screen compact CE sprite samples for candidate transitions at normal cadence.

Counts are sprite observations and overlapping three-frame windows, not unique
particles. No live atlas or particle ID is available. Movement refers to the
sampled world position, not player or camera motion. No device access.
"""
import argparse
from collections import Counter, defaultdict
import csv
import itertools
import json
import math
from pathlib import Path
import struct
import zlib

from depth import need
import phase_route
import phase_rules as wp
import phase_sequence as seq

HEADER = struct.Struct("<4I14f")
SPRITE = struct.Struct("<16f")
MAX_NS = 50_000_000
MAX_STEP, SEPARATION, COSINE, SPEED_RATIO = .30, 4, .90, 2


def history(root, cooldown=0):
    frames = {}
    previous = last_ns = 0
    need(cooldown >= 0, "negative capture cooldown")
    skip_until = 0
    captures = {int(p.stem.split(".")[0]) for pattern in ("*.bin", "*.bin.part")
                for p in root.glob(pattern) if p.stem.split(".")[0].isdecimal()}
    with (root / "frames.csv").open(newline="") as stream:
        for row in csv.DictReader(stream):
            n, ns, draws, hr, events, dropped = (int(row[k]) for k in
                                                ("frame", "ns", "draws", "hr", "events", "dropped"))
            need(n > previous and ns > last_ns and min(draws, hr, events, dropped) >= 0,
                 "invalid frame history")
            reason = None
            if n in captures or events or row["capture"] in ("ok", "partial", "failed", "present_error"):
                skip_until = n + cooldown
            if n in captures or row["capture"] != "off" or hr or events or dropped:
                reason = "capture_or_error"
            elif previous and (n != previous+1 or ns-last_ns > MAX_NS):
                reason = "gap"
            elif n <= skip_until:
                reason = "after_capture"
            frames[n] = (ns, draws, reason)
            previous, last_ns = n, ns
    need(frames, "missing frame history")
    return frames


def catalog(ce):
    wp.registers(ce)  # Verify the pinned CTAB slots before decoding inline values.
    rules = phase_route.exhaust_rules(ce, wp.rules(wp.load(ce)[1]))
    lookup = defaultdict(list)
    for r in rules:
        lookup[r["values"]].append(r["name"])
    signatures = phase_route.programs(ce)
    programs = {key: name for (_, key), name in signatures.items()}
    need(len(signatures) == len(programs), "ambiguous PS keys without lengths")
    return lookup, programs


def records(stream, frames, lookup, programs):
    previous = count = 0
    while raw := stream.read(HEADER.size):
        need(len(raw) == HEADER.size, "truncated sprite header")
        n, size, low, high, *regs = HEADER.unpack(raw)
        need(n in frames and n >= previous and 1 <= size <= 85, "invalid sprite frame or count")
        count = count+1 if previous == n else 1
        previous = n
        need(count <= frames[n][1] and all(map(math.isfinite, regs)), "invalid sprite draw")
        data = stream.read(size * SPRITE.size)
        need(len(data) == size * SPRITE.size, "truncated sprite samples")
        samples = list(SPRITE.iter_unpack(data))
        need(all(math.isfinite(v) for p in samples for v in p), "non-finite sprite")
        names = lookup.get(tuple(regs[:-1]), ())
        program = programs.get(low | high << 32)
        label = None
        if len(names) == 1 and program and regs[-1] == 0:
            label = names[0]
            if program != "original":
                label += "/" + program
            if names[0] == wp.TARGET and regs[-2] == 1:
                label += "/c66=1"
        yield n, label, samples
    need(previous, "empty sprite log")


def nearest(left, right):
    """Require a substantial distance margin even for a stationary point."""
    positions = [p[:3] for p in right]
    for i, p in enumerate(left):
        first = second = math.inf
        xyz = p[:3]
        for j, other in enumerate(positions):
            d = math.dist(xyz, other)
            if d < first:
                first, second, index = d, first, j
            elif d < second:
                second = d
        if first <= MAX_STEP and first * SEPARATION < second:
            yield i, index


def mutual(a, b):
    back = dict(nearest(b, a))
    return {i: j for i, j in nearest(a, b) if back.get(j) == i}


def movement(a, b, c, dt1, dt2):
    x, y = math.dist(a[:3], b[:3]), math.dist(b[:3], c[:3])
    if not x and not y:
        return "still"
    if not x or not y or max(x*dt2, y*dt1) > SPEED_RATIO * min(x*dt2, y*dt1):
        return None
    dot = sum((b[i]-a[i])*(c[i]-b[i]) for i in range(3))
    return "moving" if dot >= COSINE*x*y else None


def triangle(p):
    return seq.triangle([dict(weight=p[3], uv=p[i:i+4]) for i in (4, 8, 12)])


def windows(before, middle, after, prior, following, dt1, dt2, stats):
    for i, j in prior.items():
        if j not in following:
            continue
        track = before[i], middle[j], after[following[j]]
        stats["mutual"] += 1
        mode = movement(*track, dt1, dt2)
        if not mode:
            continue
        stats[mode] += 1
        stats[mode + "_gt1_center"] += middle[j][3] > 1
        try:
            cells = [triangle(p) for p in track]
        except ValueError:
            stats["invalid_uv_or_weight"] += 1
            continue
        result = seq.direction(cells)
        stats[result["status"]] += 1
        if result["status"] != "inconclusive":
            stats[result["shared"]] += 1


def analyze(root, lookup, programs, cooldown=0):
    frames = history(root, cooldown)
    totals = Counter()
    stats = defaultdict(lambda: Counter(consistent=0, opposite=0, moving=0, moving_gt1_center=0))
    prior, prev, links = {}, {}, {}
    last = 0
    with (root / "sprites.dat").open("rb") as stream:
        rows = records(stream, frames, lookup, programs)
        for n, draws in itertools.groupby(rows, key=lambda row: row[0]):
            totals["frames"] += 1
            ns, _, reason = frames[n]
            current = defaultdict(list)
            for _, label, sprites in draws:
                totals["draws"] += 1
                totals["sprites"] += len(sprites)
                if reason or not label:
                    totals[reason or "unresolved"] += len(sprites)
                    continue
                current[label].extend(sprites)
            if last+1 != n:
                prior, prev, links = {}, {}, {}
            next_links = {}
            for key, group in current.items():
                s = stats[key]
                s["frames"] += 1
                s["samples"] += len(group)
                s["zero"] += sum(p[3] == 0 for p in group)
                s["gt1"] += sum(p[3] > 1 for p in group)
                s["lt0"] += sum(p[3] < 0 for p in group)
                s["max"] = max(s.get("max", -math.inf), *(p[3] for p in group))
                s["same_uv"] += sum(all(p[i:i+2] == p[i+2:i+4] for i in (4, 8, 12)) for p in group)
                if key not in prev:
                    continue
                next_links[key] = mutual(prev[key], group)
                if key in links:
                    windows(prior[key], prev[key], group, links[key], next_links[key],
                            frames[n-1][0]-frames[n-2][0], ns-frames[n-1][0], s)
            last, prior, prev, links = n, prev, current, next_links
    return dict(cooldown=cooldown, totals=totals, candidates=stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ce", required=True, type=Path)
    parser.add_argument("--trace", required=True, type=Path)
    parser.add_argument("--cooldown", type=int, default=0,
                        help="also drop N frames after each full capture")
    args = parser.parse_args()
    try:
        print(json.dumps(analyze(args.trace, *catalog(args.ce), args.cooldown), indent=2, allow_nan=False))
    except (OSError, KeyError, TypeError, ValueError, csv.Error, zlib.error, struct.error) as error:
        parser.error(str(error))
