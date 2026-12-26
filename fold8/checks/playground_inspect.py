"""Analyze an audited Playground series offline. All offsets are recorder frames."""
import json
from pathlib import Path
import sys

BEFORE, AFTER = 12, 60
CHECKS = ("sensor", "clip", "capture")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_report(name, unique):
    limit = 1024 * 1024
    if name == "-":
        raw = sys.stdin.buffer.read(limit + 1)
    else:
        with Path(name).open("rb") as src:
            raw = src.read(limit + 1)
    require(len(raw) <= limit, "report over 1 MiB")
    return json.loads(raw.decode("utf8"), object_pairs_hook=unique)


def number(n):
    return type(n) is int and 0 <= n < 2**32


def validate_run(spec, run):
    """Match captured groups and key edges to the ordered actions in this scenario."""
    origin, groups, moves = run["arrival"], run["capture"], run["walk_relative"]
    require(number(origin) and isinstance(groups, list) and isinstance(moves, list), "bad run")
    last = origin
    walk = capture = 0
    for step in spec["steps"]:
        if step["op"] == "capture":
            ids = groups[capture]
            require(isinstance(ids, list) and len(ids) == step["frames"] and
                    all(map(number, ids)) and last < ids[0] and
                    ids == list(range(ids[0], ids[0] + len(ids))), "bad capture group")
            last = ids[-1]
            capture += 1
        elif step["op"] == "walk":
            down, up = moves[walk]
            require(number(down) and number(up) and last <= origin+down < origin+up < 2**32,
                    "bad walk interval")
            last = origin+up
            walk += 1
            if "capture_on_release" in step:
                count = step["capture_on_release"]
                ids = groups[capture]
                require(isinstance(ids, list) and all(map(number, ids)) and
                        ids == list(range(last+1, last+count+1)), "missed W release capture")
                last = ids[-1]
                capture += 1
    require(capture == len(groups) and walk == len(moves), "step count mismatch")
    offsets = run["capture_relative"]
    require(isinstance(offsets, list) and all(map(number, offsets)) and
            offsets == [g[0]-origin for g in groups], "capture offset mismatch")
    if spec["scene"]["weather"] == "rain":
        require(run["working_z"] == (-20 if run["variant"] == "rain" else -25),
                "rain control mismatch")
    validate_motion(run["motion"], [origin+up for _, up in moves])


def validate_motion(m, releases):
    from motion_source import STOPS
    first, last, samples = m["first"], m["last"], m["logged_samples"]
    empty = first is None and last is None and samples is None
    require(empty or (all(map(number, (first, last, samples))) and 0 < samples <= last-first+1),
            "bad motion range")
    events, changes = m["releases"], m["changes"]
    require(isinstance(changes, list) and isinstance(events, list) and
            len(events) == len(releases), "release count mismatch")
    uncertain = m.get("uncertain", [])
    require(isinstance(uncertain, list), "bad motion gaps")
    for a, b in uncertain:
        require(not empty and number(a) and number(b) and first <= a <= b <= last,
                "motion gap outside observation")
    previous, seen = [], -1
    starts = []
    for c in changes:
        frame, clips = c["frame"], c["clips"]
        require(not empty and number(frame) and seen < frame and first <= frame <= last and
                isinstance(clips, list) and clips == [s for s in STOPS if s in clips],
                "invalid motion change")
        added = [clip for clip in clips if clip not in previous]
        if added and frame > first:
            starts.append((frame, added))
        previous, seen = clips, frame
    for i, (up, event) in enumerate(zip(releases, events)):
        require(number(event["release"]) and event["release"] == up, "W release mismatch")
        if event["status"] == "unobserved":
            continue
        require(not empty and first <= up <= last, "unknown sensor range")
        end = releases[i+1] if i+1 < len(releases) else last+1
        # An unknown bit can appear in the mask without a proven rising edge.
        certain = [(f, names) for f, names in starts if up <= f < end and
                   not any(a <= f <= b for a, b in uncertain)]
        if event["status"] == "no-onset-in-window":
            require(not certain and not any(a < end and b >= up for a,b in uncertain),
                    "unconfirmed absence of clip")
            continue
        frame, names = event["onset"], event["clips"]
        require(event["status"] == "observed" and number(frame) and up <= frame < end and
                isinstance(names, list) and names and
                number(event["frame_difference"]) and event["frame_difference"] == frame-up,
                "clip onset mismatch")
        added = next((values for f, values in starts if f == frame), [])
        require(names == [name for name in added if name in names] and
                (not certain or frame <= certain[0][0]) and
                (any(a <= frame <= b for a,b in uncertain) or added == names),
                "clip flags do not match onset")


def inspect_walk(run, index, before, after):
    motion = run["motion"]
    event = motion["releases"][index]
    up = event["release"]
    lo, hi = up-before, up+after
    first, last = motion["first"], motion["last"]
    complete = first is not None and motion["logged_samples"] == last-first+1
    count = max(0, min(hi, last)-max(lo, first)+1) if complete else None
    captured = [f for group in run["capture"] for f in group if lo <= f <= hi]
    status = event["status"]
    if count and (status == "unobserved" or
                  any(a <= hi and b >= lo for a,b in motion.get("uncertain", []))):
        count = None  # The summary lacks per-frame validity flags.
    if status == "observed" and event["onset"] > hi:
        status = "outside-window"
    checks = dict(sensor=count == before+after+1, clip=status == "observed", capture=bool(captured))
    return dict(arm=run["arm"], release=up, window=[lo, hi], sensor_samples=count,
                sensor_end_relative=None if last is None else last-up,
                clip_status=status, onset=event.get("onset"), clips=event.get("clips", []),
                captured_frames=captured, capture_offsets=[g[0]-up for g in run["capture"]],
                checks=checks)


def spread(offsets):
    return [max(values)-min(values) for values in zip(*offsets)]


def analyze(plan, report, before=BEFORE, after=AFTER, required=()):
    require(number(before) and number(after), "invalid observation window")
    require(report["sha256"] == plan["sha256"], "scenario sha256 mismatch")
    runs, spec = report["runs"], plan["scenario"]
    require(isinstance(runs, list) and [(r["arm"], r["variant"]) for r in runs] ==
            list(plan["series"].items()), "unexpected series")
    for run in runs:
        validate_run(spec, run)
    walks, observations = [], []
    arrival = spread(r["capture_relative"] for r in runs)
    for i in range(len(runs[0]["walk_relative"])):
        group = [inspect_walk(run, i, before, after) for run in runs]
        observations.extend(group)
        walks.append(dict(index=i, arrival_spread=arrival,
                          release_spread=spread(v["capture_offsets"] for v in group), runs=group))
    checks = {k: bool(observations) and all(v["checks"][k] for v in observations) for k in CHECKS}
    missing = [k for k in CHECKS if k in required and not checks[k]]
    return dict(version=1, status="insufficient" if missing else "ok", sha256=plan["sha256"],
                unit="recorder_frame", before=before, after=after, checks=checks, missing=missing,
                arrival_spread=arrival, walks=walks)
