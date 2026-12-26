"""Align falls and stills by game time. Keep negative outcomes and guard failures."""
from collections import Counter, defaultdict
import csv
import math
import re

import iv_trial
from pass953_inspect import check_image, regular, require
from scene_script import compile_scene


def poses(take, scene):
    compile_scene(scene)
    log = regular(take/"run.log").read_text(errors="replace")
    events = iv_trial.parse(log.splitlines())
    count = len(scene["poses"])
    falls = events["fall"] + events["repeat"]
    require(len(events["pose"]) == len(falls) == count and len(events["pose_frame"]) == count*3,
            "incomplete wall series")
    end, = events["recovered"]
    x, y, z, nx, ny = scene["site"]
    side, distance, height = scene["camera"]
    targets = (x+distance*nx-side*ny, y+distance*ny+side*nx, z+height)
    directory = take/"trace"
    require(set(p.name for p in directory.glob("shot-*.p6")) ==
            {f"shot-{n}-0.p6" for n in range(3*count)}, "incomplete pose images")
    dumps = Counter(re.findall(r"Dumped frame #(\d+) .*?/(shot-\d+-\d.p6)\s*$", log, re.M))
    with regular(directory/"frames.csv").open() as f:
        frames = {int(r["frame"]): r for r in csv.DictReader(f)}
    report = []
    previous_frame = 0
    for i, (gap, angle) in enumerate(scene["poses"]):
        start, fall = events["pose"][i], falls[i]
        stop = (events["pose"] + [end])[i+1]["ms"]
        require(int(start["take"]) == int(fall.get("take", "0")) == i and fall["accepted"] == "1"
                and start["ms"]+1150 <= fall["ms"] <= stop-5600, "fall order")
        require(abs(float(start["gap"])-gap) < .001 and float(start["heading"]) == angle and
                math.dist([float(start[k]) for k in ("x", "y")], [x+(gap-.8)*nx, y+(gap-.8)*ny]) < .02 and
                math.dist([float(start["eye_"+k]) for k in "xyz"], targets) < .03, "wrong wall setup")
        rows = [r for r in events["actor"] if fall["ms"] <= r["ms"] < stop]
        decisions = [r for r in events["getup"] if fall["ms"] <= r["ms"] < stop]
        require(any(r["ragdoll"] == "1" for r in rows), "no recorded fall")
        images = []
        for j, t in enumerate((1350, 1950, 2600)):
            slot = i*3+j
            shot = events["pose_frame"][slot]
            frame = int(shot["first"])
            ms = shot["ms"] - fall["ms"]
            fn = f"shot-{slot}-0.p6"
            require(int(shot["take"]) == i and int(shot["slot"]) == slot and t <= ms < t+350 and
                    previous_frame < frame and dumps[(str(frame), fn)] == 1 and
                    frames[frame]["capture"] == "off" and frames[frame]["hr"] == "0" and
                    check_image(directory/fn) == (2040, 1540), "invalid pose frame")
            previous_frame = frame
            images.append(dict(frame=frame, elapsed_ms=ms, file=fn, rising=int(shot["rising"])))
        report.append(dict(gap=gap, heading=angle, ms=fall["ms"], samples=len(rows),
                           rising=sum(int(r["rising"]) for r in rows), frames=images,
                           stock=[r["stock"] for r in decisions if "stock" in r],
                           final=[r["final"] for r in decisions if "final" in r], decisions=decisions))
    return report


def docks(take, arm, film=False):
    """Distinguish a valid walk, specific surface contact, draw and recorded strip."""
    log = regular(take/"run.log").read_text(errors="replace")
    e = iv_trial.parse(log.splitlines())
    if not film:
        return lane(take, arm, log, e)
    if e["track_skip"]:
        stop, = e["track_skip"]
        require(not e["track_start"] and not e["track_frame"] and not e["track_end"] and
                (stop["loaded"] == "0" or stop["free"] == "0"), "bad skipped replay")
        replay = dict(status="skipped",loaded=int(stop["loaded"]),free=int(stop["free"]))
    else:
        replay = tracking(take, arm, log, e)
        stop, = e["track_end"]
    require(len(e["docks_walk"]) == len(e["docks_end"]) == 2 and len(e["foot_capture"]) <= 1, "wrong walks")
    reports = []
    previous = stop["ms"]
    for i, (walk, end) in enumerate(zip(e["docks_walk"], e["docks_end"])):
        require(previous < walk["ms"] < end["ms"] and walk["site"] == str(21+i) and
                walk["material"] in ("96", "97") and 19500 <= end["ms"]-walk["ms"] < 19900, "wrong site")
        rows = defaultdict(list, {k: [r for r in a if walk["ms"] <= r.get("ms", -1) <= end["ms"]]
                                  for k, a in e.items()})
        rows["ripple_start"] = e["ripple_start"]
        require(len(rows["docks_photo"]) == 5 and len(rows["docks_leg"]) == 2, "short walk")
        reports.append(lane(take, arm, log, rows, i, already=any(r["first"] for r in reports)))
        previous = end["ms"]
    require(sum(bool(r["first"]) for r in reports) == len(e["foot_capture"]), "orphan trigger")
    return dict(sites=reports, tracking=replay)


def curve(take, arm):
    log = regular(take/"run.log").read_text(errors="replace")
    events = iv_trial.parse(log.splitlines())
    require(not events["track_skip"] and not events["docks_walk"], "missing corner")
    return tracking(take, arm, log, events, curve=True)


def tracking(take, arm, log, e, curve=False):
    start, = e["track_start"]
    stop, = e["track_end"]
    lo, hi = (5110,5400) if curve else (2280,3100)
    require(lo <= int(stop["play"]) < hi and start["ms"] < stop["ms"], "short replay")
    require(len(e["track_frame"]) == 2, "missing tracking shots")
    for n, r in enumerate(e["track_frame"]):
        target = 3750+560*n if curve else 650+950*n
        slot = 12+n
        fn = f"shot-{slot}-0.p6"
        require(start["ms"] < r["ms"] < stop["ms"] and int(r["slot"]) == slot and
                target <= int(r["play"]) < target+300 and check_image(take/"trace"/fn) == (2040, 1540) and
                len(re.findall(r"Dumped frame #"+r["first"]+r" .*?/"+re.escape(fn)+r"\s*$", log, re.M)) == 1,
                "invalid tracking shot")
    wheels = [r for r in e["ripple_contact"] if r["wheel"] == "1" and start["ms"] <= r["ms"] < stop["ms"]]
    submissions = [r for r in e["ripple_submit"] if start["ms"] <= r["ms"] < stop["ms"]]
    if e.get("ripple_start") and e["ripple_start"][0].get("steps_only") == "1":
        require(not submissions and all(r["result"] == "off" for r in wheels), "unexpected tyre wave")
        arm = "stock"
    require(all(int(r["active"]) == int(arm == "ripples") for r in wheels), "wrong wheel arm")
    require(all(r["subject"] == "1" and int(r["wheels"]) == int(r["total"]) > 0 and
                r["feet"] == "0" and int(r["vertices"]) == 6*int(r["total"]) for r in submissions)
            and (arm == "ripples" or not submissions), "mixed wheel sources")
    return dict(status="recorded", wheels=len({r["source"] for r in wheels}),
                outcomes=Counter(r["result"] for r in wheels), submits=len(submissions))


def lane(take, arm, log, e, index=None, already=False):
    walk, = e["docks_walk"]
    end, = e["docks_end"]
    require(walk["site"] == end["site"] and walk["material"] == end["material"] and
            iv_trial.number(walk["wet"]) >= .3 and end["crossed"] == "1" and
            iv_trial.number(end["along"]) >= 1.9 and end["ms"] >= walk["ms"]+7100, "walk missed")
    steps = {(r["ms"], r["step"]): r for r in e["step_raw"] if r["player"] == "1"
             and walk["ms"] <= r["ms"] < end["ms"]}
    puddles = {k: v for k, v in steps.items() if v["material"] in ("96", "97")}
    player = [r for r in e["ripple_contact"] if r.get("player") == "1" and walk["ms"] <= r["ms"] < end["ms"]]
    linked = []
    for r in player:
        key = (r["ms"], r["step"])
        if e.get("ripple_start") and e["ripple_start"][0].get("steps_only") == "1" and int(r["fx"], 16):
            require(r["wheel"] == "0" and r["active"] == "0" and r["result"] == "off", "stock foot FX changed")
            continue
        require(key in steps and steps[key]["material"] == r["material"] and r["wheel"] == "0" and
                int(r["active"]) == int(arm == "ripples"), "wrong player or arm")
        if key in puddles:
            linked.append(r)
    ready = {k for k, v in puddles.items() if v["mode"] in ("2", "3", "4")}
    if any("eligible" in r for r in linked):
        ready &= {(r["ms"], r["step"]) for r in linked if r["eligible"] == "1"}
    if already:
        ready.clear()
    if e["foot_capture"] and e["foot_capture"][0].get("trigger") == "contact":
        outcome = "created" if arm == "ripples" else "off"
        ready &= {(r["ms"], r["step"]) for r in linked if r["result"] == outcome}
    if ready:
        shot, = e["foot_capture"]
        require((shot["ms"], shot["step"]) == min(ready) and int(shot["first"]) > 0, "missed player trigger")
    else:
        require(not e["foot_capture"], "stale player trigger")
    if e["docks_leg"]:
        modes = [(1, 4), (2, 3)] if index is None else [(1, 3), (2, 2)]
        require([(int(r["leg"]), int(r["mode"])) for r in e["docks_leg"]] == modes
                and walk["ms"] < e["docks_leg"][0]["ms"] < e["docks_leg"][1]["ms"] < end["ms"],
                "incomplete return trip")
    submissions = [r for r in e["ripple_submit"] if walk["ms"] <= r["ms"] < end["ms"]]
    require(all(int(r["player"]) == int(r["feet"]) == int(r["total"]) > 0 and
                r["subject"] == "3" and r["wheels"] == "0" and int(r["vertices"]) == 6*int(r["total"])
                for r in submissions), "mixed ripple sources")
    require(arm == "ripples" or not submissions, "unexpected water draw")
    photos = []
    for i, row in enumerate(e["docks_photo"], 5*(index or 0)):
        fn = f"shot-{i}-0.p6"
        require(walk["ms"] <= row["ms"] < end["ms"] and int(row["slot"]) == i and
                check_image(take/"trace"/fn) == (2040, 1540) and
                len(re.findall(r"Dumped frame #"+row["first"]+r" .*?/"+re.escape(fn)+r"\s*$", log, re.M)) == 1,
                "wrong walk frame")
        photos.append(dict(ms=row["ms"]-walk["ms"], file=fn, along=float(row["along"])))
    cuts = [walk["ms"], *(r["ms"] for r in e["docks_leg"]), end["ms"]]
    breakdown = []
    for i, (start, stop) in enumerate(zip(cuts, cuts[1:])):
        moving = {k for k, r in puddles.items() if start <= r["ms"] < stop and r["mode"] in ("2","3","4")}
        taps = [r for r in linked if (r["ms"], r["step"]) in moving]
        breakdown.append(dict(leg=i+1, ms=stop-start, modes=Counter(puddles[k]["mode"] for k in moving),
                              wet_moving=len(moving), outcomes=Counter(r["result"] for r in taps),
                              eligible=sum(r.get("eligible") == "1" for r in taps)
                              if index is not None else None,
                              submissions=sum(start <= r["ms"] < stop for r in submissions)))
    return dict(site=int(walk["site"]), material=int(walk["material"]), offset=float(walk["offset"]),
                breakdown=breakdown,
                steps=len(steps), wet_steps=len(puddles), foot=Counter(r["foot"] for r in puddles.values()),
                modes=Counter(r["mode"] for r in puddles.values()), outcomes=Counter(r["result"] for r in linked),
                submits=len(submissions), photos=photos, legs=1+len(e["docks_leg"]),
                trigger=e["foot_capture"][0].get("trigger","material") if ready else None,
                first=int(e["foot_capture"][0]["first"]) if ready else None)
