"""One private Mac Visual melee take or a player-controlled preview on a copied save."""
import argparse
from collections import Counter
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time

import city_mods
import guard
import roster
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "macos"))
import bench
from ce_hooks import CITY, DODGE, DUEL, IMG_LIST, IMG_MEMBER, RECEIVE
from fragment_survey import model_id
import iv_trial


def reaction_edges(rows, results=("DAM_Block_Left_Res", "DAM_Block_Right_Res")):
    """Observed exits from a result, even if a requested follow-up failed."""
    starts = {f"{model_id(name):08x}" for name in results}
    previous = None
    for row in rows:
        player, _ = row["moves"].split(",")
        if previous in starts and player != previous:
            yield dict(ms=row["ms"], before=previous, after=player)
        previous = player


def fall_poses(fall, poses, end):
    """Keep distinct host frames at the same game time. Never bridge a missing pose."""
    if not fall or int(fall[-1]["t"]) < end:
        return []
    expected = [(r["ms"], r["host_frame"]) for r in fall if 1000 <= int(r["t"]) <= end]
    points = {(r["ms"], r["host_frame"]): r for r in poses}
    if len(points) != len(poses) or any(k not in points for k in expected):
        return []
    return [points[k] for k in expected]


def late_rise(fall, poses):
    """Head height regained 1–4 s after zero HP. This is not a get-up signal."""
    samples = fall_poses(fall, poses, 4000)
    if len(samples) < 2:
        return None
    lowest = float("inf")
    rise = 0.
    for row in samples:
        z = float(row["head"].split(",")[2])
        bench.require(math.isfinite(z), "invalid head height")
        lowest = min(lowest, z)
        rise = max(rise, z-lowest)
    return round(rise*1000)


def wrist_step(fall, poses):
    """Largest observed wrist displacement, with the actual sample interval."""
    def wrist(row, side):
        xyz = tuple(map(float, row[side].split(",")[3:]))
        bench.require(len(xyz) == 3 and all(map(math.isfinite, xyz)), "invalid wrist pose")
        return xyz

    points = fall_poses(fall, poses, 5500)
    if len(points) < 2:
        return None
    step, a, b, side = max(((math.dist(wrist(a, side), wrist(b, side)), a, b, side)
                           for a, b in zip(points, points[1:]) for side in ("left", "right")),
                          key=lambda entry: entry[0])
    return dict(mm=round(1000*step), interval_ms=b["ms"]-a["ms"],
                end_ms=b["ms"]-fall[0]["ms"], side=side)


def fixed_camera(fall, trajectory):
    """Same logged eye, requested target and FOV across the wrist measurement."""
    samples = fall_poses(fall, trajectory, 5500)
    if len(samples) < 2:
        return None
    fields = ("eye_x", "eye_y", "eye_z", "target_x", "target_y", "target_z", "fov")
    views = {tuple(float(row[key]) for key in fields) for row in samples}
    bench.require(all(all(map(math.isfinite, v)) and 0 < v[-1] < 180 for v in views),
                  "invalid duel camera")
    return len(views) == 1


def paired_task(events, start):
    """Only join the measured receiver, its one copy and the same dispatch."""
    groups = [events.get(k, []) for k in ("duel_die", "duel_clone", "duel_next")]
    if any(len(group) != 1 for group in groups):
        return None
    (hit,), (copy,), (dispatch,) = groups
    expected = {"62223371": "476", "0ef75f3d": "475"}.get(hit["result"])
    if (expected is None or any(row["group"] != "609" or row["anim"] != expected
                                for row in (hit, copy, dispatch))
            or any(dispatch.get(key) != "1" for key in ("same", "child", "actor", "caller"))
            or dispatch.get("used") != "0"
            or hit["ms"] != start or not start <= copy["ms"] < dispatch["ms"]):
        return None
    verdicts = events.get("paired_fall", [])
    if len(verdicts) > 1 or any((r["ms"], r["host_frame"]) != (dispatch["ms"], dispatch["host_frame"])
                                or r["allow"] not in ("0", "1") for r in verdicts):
        return None
    return dict(result=hit["result"], copy_ms=copy["ms"]-start,
                dispatch_ms=dispatch["ms"]-start,
                admitted=verdicts[0]["allow"] == "1" if verdicts else None)


def fall_summary(events):
    fall = events["duel_fall"]
    if not fall:
        return None
    ms = fall[0]["ms"]
    times = [r["ms"] for r in fall]
    bench.require(times == [r["ms"] for r in events["duel"][-len(fall):]] and
                  times == sorted(times) and all(t-ms == int(r["t"]) for t,r in zip(times,fall)),
                  "missing post-hit samples")
    bench.require(all(r["ms"] < ms for r in events["duel_key"]), "input during recovery")
    def first(key):
        return next((r["ms"]-ms for r in fall if r[key] == "1"), None)
    return dict(start=ms, elapsed=times[-1]-ms, dead=first("dead"), paired=paired_task(events, ms),
                ragdoll=first("ragdoll"), rising=first("rising"),
                fixed_camera=fixed_camera(fall, events.get("trajectory", [])),
                head_rise_mm=late_rise(fall, events["duel_pose"]),
                wrist_step=wrist_step(fall, events["duel_pose"]))


def street_props(events, name):
    """Keep live objects distinct from apparent placements in the dummy pool."""
    model = f"{model_id(name[:-4]):08x}"
    scans = events.get("street_scan", [])
    limits = [events[k][0]["ms"] for k in ("city_start", "city_end")]
    bench.require([r["ms"] for r in scans] == limits and all(
        r["model"] == model and r["objects"] == r["dummies"] == "1" for r in scans),
        "incomplete street prop observation")
    seen = set()
    props = events.get("street_prop", [])
    for row in props:
        key = row["ms"], row["dummy"], row["handle"]
        bench.require(row["ms"] in limits and row["model"] == model and row["dummy"] in ("0", "1")
                      and key not in seen and all(math.isfinite(float(row[k])) for k in "xyz"),
                      "invalid street prop placement")
        seen.add(key)
    return props


def exchange_watch(events, hold_lock=False):
    """Audit the recording cue separately from IV's zero-health or death path."""
    rows = events["duel"]
    falls = events.get("duel_fall", [])
    cue = next((r["ms"] for r in rows if (not falls or r["ms"] < falls[0]["ms"]) and
                r["fight"] in ("10", "00") and 0 < int(r["hp"].split(",")[1]) < 100), None)
    markers = events.get("duel_watch", [])
    if cue is None:
        bench.require(not markers, "unexpected end of exchange")
        return None
    bench.require(len(markers) == 1 and markers[0]["ms"] == cue and
                  markers[0]["held"] == str(int(hold_lock)), "missing exchange release")
    bench.require(all(r["ms"] < cue for r in events["duel_key"]), "input after end of exchange")
    elapsed = rows[-1]["ms"] - cue
    bench.require(elapsed >= 5500 or int(rows[-1]["hp"].split(",")[0]) <= 55,
                  "short exchange follow-through")
    return dict(start=cue, elapsed=elapsed)


def contact_surfaces(events):
    """Keep candidate surfaces separate from actual loss of health in the same game tick."""
    hits = events.get("duel_contact", [])
    fields = {"mat","same_body","tag","point","normal"}
    if not any(fields.intersection(r) for r in hits):
        return None  # Older takes only recorded the part number.
    rows = events["duel"]
    losses = {}
    for before, after in zip(rows, rows[1:]):
        for i, (a, b) in enumerate(zip(before["hp"].split(","), after["hp"].split(","))):
            if int(a) > int(b):
                losses[after["ms"],i] = int(a)-int(b)
    groups = {}
    for r in hits:
        bench.require(fields.issubset(r) and r["npc"] in ("0","1") and r["known"] in ("0","1")
                      and r["same_body"] in ("0","1") and 0 <= int(r["mat"]) <= 255 and
                      -1 <= int(r["tag"]) < 65536 and (r["tag"] == "-1" or r["same_body"] == "1"),
                      "invalid contact surface")
        point = tuple(map(float,r["point"].split(",")))
        normal = tuple(map(float,r["normal"].split(",")))
        bench.require(len(point) == len(normal) == 3 and all(map(math.isfinite,point+normal)),
                      "invalid contact vector")
        if r["known"] == "0":
            # npc is the attacker. Do not select a single cause when IV
            # reported multiple contacts for the same target in a tick.
            groups.setdefault((r["ms"],1-int(r["npc"])),[]).append(
                dict(part=int(r["part"]),material=int(r["mat"]),same_body=r["same_body"]=="1",
                     bone_tag=int(r["tag"]),point=point,normal=normal))
    return [dict(ms=ms,target="npc" if i else "player",loss=losses.get((ms,i),0),surfaces=surfaces)
            for (ms,i),surfaces in groups.items()]


def slip_commands(profile):
    """Count only the added commands, including the optional low-health Y."""
    return sum(profile in modes for modes in (guard.SLIP_HOOK, guard.RIGHT_HOOK, guard.LATE_LEFT))


def summarize(events, trial, after_block=False, feint=False, *, contact=0):
    iv_trial.startup(events, "stock")
    bench.require(len(events["duel_spawn"]) == 1, "expected one scripted opponent")
    spawn = events["duel_spawn"][0]
    extra = 5*trial + int(after_block or feint) + 2*after_block + int(feint) + int(contact)
    bench.require(int(spawn["rules"]) == 1186 + extra, "wrong live action count")
    rows = events["duel"]
    bench.require(rows and any(r["lock"] == "1" for r in rows), "no lock on the scripted opponent")
    bench.require(events["duel_key"] and events["duel_press"], "no observed CPad press")
    bench.require(events["duel_pose"] and events["duel_choice"], "missing pose or melee decision")
    clips = events["duel_clip"]
    bench.require(clips and all(r["applied"] in ("0,0", "0,1", "1,1") for r in clips),
                  "missing clip or inconsistent task update")
    guard_ids = {f"{model_id('MotionGuard'+kind):08x}" for kind, _, _ in guard.MOVES}
    block = f"{model_id('MotionCover_Res'):08x}"
    added = [r for r in events["duel_choice"] if r["act"] in guard_ids]
    bench.require(all(trial and r["npc"] == "1" and r["result"] == block for r in added),
                  "unexpected guard decision")
    # Continuations need not pass through the idle selector. Report the
    # actual transition in either build, independent of the player's intent.
    straight = reaction_edges(rows, ("Jab_Res", "cross_R_Res"))
    intro = f"{model_id('Block_High_Intro_Res'):08x}"
    # Keep these observations separate. A decision need not play and a
    # candidate contact need not become damage. Repeated polls are samples.
    changes = [r["ms"] for prev, r in zip(rows, rows[1:]) if r["hp"] != prev["hp"]]
    return dict(elapsed_ms=rows[-1]["ms"]-rows[0]["ms"],
                commands=len(events["duel_key"]), press_samples=len(events["duel_press"]),
                choices=dict(Counter(r["act"] for r in events["duel_choice"])),
                recoil_exits=list(reaction_edges(rows)), clip_samples=len(clips),
                applied_ms=[r["ms"] for r in clips if r["applied"] == "0,1"],
                marker_samples=sum(bool(int(r["events"], 16) & 0x200) for r in clips),
                guard_ms=[r["ms"] for r in added], block_samples=sum(r["block"]=="1" for r in rows),
                straight_to_guard_ms=[r["ms"] for r in straight if r["after"] == intro],
                pose_samples=len(events["duel_pose"]), contacts=len(events["duel_contact"]),
                fresh_ms=[r["ms"] for r in events["duel_contact"] if r["known"] == "0"],
                contact_ticks=contact_surfaces(events),
                health_change_ms=changes, fall=fall_summary(events),
                health=[rows[0]["hp"],rows[-1]["hp"]])


def release_sample(events, drill):
    """Keep a missed response as a failed take. A key request is not a pad edge."""
    key, control = ("1", "59") if drill == "release" else ("3", "60")
    commands = [r for r in events["duel_key"] if r["key"] != "0"]
    if len(commands) != 1 or commands[0]["key"] != key:
        return None
    requested = commands[0]["ms"]
    presses = {(int(r["before"]), int(r["press"])) for r in events["duel_press"]
               if r["control"] == control and r["ms"] >= requested}
    releases = {(int(r["before"]), int(r["up"])) for r in events["duel_up"]
                if r["control"] == "63" and r["ms"] >= requested}
    if len(presses) != 1 or not presses.issubset(releases):
        return None
    before, sample = next(iter(presses))
    if not 0 < before <= requested < sample:
        return None
    return dict(control=int(control), requested=requested, before=before, sample=sample)


def input_hooks(symbols, mode, adaptive):
    """The dodge and reply hosts share one CE call but change different conditions."""
    hooked = " T ___wrap_"+DODGE+"\n" in symbols
    same_sample = " T _gta4_reply_same_sample\n" in symbols
    bench.require(not adaptive or (same_sample and " T _gta4_mac_reply_timing\n" in symbols),
                  "build Mac Visual with --duel --melee-reply for adaptive timing")
    bench.require(not same_sample or (hooked and mode in ("reply", "both", "full-control")),
                  "use a dedicated 200 ms reply table with --melee-reply")
    return hooked and not same_sample, same_sample


OPPONENTS = {"factory": "M_M_FACTORY_01", "bouncer": "M_Y_BOUNCER_01", "builder": "M_Y_CONSTRUCT_01"}
CITY_LIMITS = {"stride": 31, "sign": 4, "rain": 255, "shelter": 1, "dukes": 16,
               "crossing": 47, "avenue": 39, "puddle": 2, "hydrant": 1, "parked": 7}
RAIN_ACTORS = ("rain", "crossing")
WET_STREETS = (*RAIN_ACTORS, "avenue", "puddle", "parked")


def dukes_body(rows, first, last):
    if not rows:
        return
    pending, ready = rows
    bench.require(pending["event"] == "body_pending" and ready["event"] == "body_ready" and
                  pending["handle"] == ready["handle"] and first <= pending["ms"] < ready["ms"] == last
                  and 0 <= int(pending["elapsed"]) < int(ready["elapsed"]) <= 5000 and
                  int(ready["elapsed"])-int(pending["elapsed"]) == last-pending["ms"],
                  "different or delayed brick body")


def dukes_removed(parts, part):
    """Only one child may disappear, at contact or during its follow-up."""
    i = int(part)
    bench.require(0 <= i < 64 and len(parts) >= 3, "invalid collision child")
    masks = [int(p["live"],16) for p in parts]
    bench.require(all(0 <= bits < 1<<64 for bits in masks), "invalid collision mask")
    start = masks[0]
    target = 1 << i
    expected = start ^ target
    return bool(start & target and all(bits == start for bits in masks[:-2])
                and masks[-2] in (start,expected) and masks[-1] == expected)


def dukes_probe(events, mode, start, end, across, physical):
    """Keep a staged velocity probe separate from a real pickup and throw."""
    events_test = events["dukes_test"]
    at = 2 if events_test and events_test[0]["event"] == "body_pending" else 0
    launch, *flight = events_test[at:]
    parts = events["shelter_parts"]
    labels = [r["event"] for r in parts]
    confirmed = labels == ["test_before", "test_contact", "test_after"]
    bench.require(confirmed or labels == ["test_before", "test_unconfirmed"], "incomplete test impact")
    t = launch["ms"]
    dukes_body(events_test[:at], parts[0]["ms"], t)
    bench.require(launch["event"] == "launch" and start+5000 <= parts[0]["ms"] <= t < parts[-1]["ms"] <= end
                  and parts[0]["ms"] == events_test[0]["ms"]
                  and launch["east"] == across and launch["bay"] == "-1" and launch["tag"] == "6512"
                  and float(launch["speed"]) == (3 if mode == 4 else 6), "wrong test launch")
    bench.require(physical and len({r.get("handle") for r in physical+parts}) == 1
                  and all(r.get("live") for r in parts), "missing live test shelter")
    prev = t
    for r in flight:
        bench.require(r["event"] == "flight" and 0 < r["ms"]-prev == int(r["dt"]) <= 125
                      and r["ms"]-t == int(r["age"]) <= 500, "interrupted test flight")
        prev = r["ms"]
    if confirmed:
        bench.require(flight and flight[-1]["list"] == "1" and parts[1]["ms"] == prev
                      and parts[-1]["ms"] >= prev+250, "unconfirmed test contact")
    panes = [p for p in events["shelter_pane"] if p["handle"] == parts[0]["handle"] and p["east"] == "1"]
    before = [p for p in panes if p["ms"] <= t and p["bay"] == "-1"]
    bench.require(before and before[-1].get("part") == launch["part"] and before[-1].get("tag") == "6512"
                  and before[-1].get("mat") == "74", "wrong test target")
    after = {p["bay"]:p for p in panes if p["ms"] == end}
    bench.require(set(after) == {"-1","0","1"}, "missing final pane samples")
    # Loss of a contact or a changed part number alone does not prove a hole.
    return dict(test_contact=confirmed, test_parts_changed=parts[0]["live"] != parts[-1]["live"],
                test_opening=confirmed and dukes_removed(parts, launch["part"]) and
                after["-1"]["state"] == "miss" and after["0"].get("mat") == "55" and
                after["1"].get("tag") == "6143" and after["1"].get("mat") == "74")


def dukes_replay(pad, parts, start, end):
    """Keep recorded controller input distinct from the direct velocity tests."""
    stages = [int(p["stage"]) for p in pad]
    bench.require(stages in ([1,2,3,4,8], [1,2,3,4,5,8], list(range(1,9)))
                  and all(start <= p["ms"] <= end for p in pad)
                  and all(a["ms"] < b["ms"] for a,b in zip(pad,pad[1:]))
                  and parts and parts[0]["event"] == "ready" and parts[0]["ms"] <= pad[0]["ms"],
                  "incomplete brick replay")
    for p in pad:
        if int(p["stage"]) in (5,6):
            history = [q["event"] for q in parts if q["ms"] <= p["ms"]]
            bench.require(p["held"] == "1" and history[-1:] == ["held"], "empty hand at aim or release")
    if any(p["event"] == "contact" for p in parts):
        bench.require(6 in stages and any(q["event"] == "released" and q["ms"] >= pad[5]["ms"] for q in parts),
                      "no throw before contact")


def dukes_glass(parts, panes, end):
    """Assess one ordinary hand throw, including a final check on both neighbours."""
    hit, after = parts[-2:]
    bench.require(hit["event"] == "contact" and after["event"] == "after" and
                  int(hit["ms"])+250 <= after["ms"] < end and len({p["handle"] for p in parts}) == 1,
                  "missing follow-up for the thrown brick")
    rays = [r for r in panes if r["handle"] == hit["handle"] and r["east"] == "1"]
    before = [r for r in rays if r["ms"] < hit["ms"]]
    bench.require(before, "missing glass before the throw")
    def row(t):
        found = [r for r in rays if r["ms"] == t]
        bench.require(len(found) == 3 and {p["bay"] for p in found} == {"-1","0","1"},
                      "incomplete shelter panels")
        return {p["bay"]:p for p in found}
    original = row(before[-1]["ms"])
    samples = [row(t) for t in (after["ms"], end)]
    base = original["-1"]
    bench.require(base.get("tag") == "6512" and base.get("mat") == "74" and
                  all(r["0"].get("mat") == "55" and r["1"].get("tag") == "6143" and
                      r["1"].get("mat") == "74" for r in (original,*samples)), "wrong neighbour")
    # A missing collision shape by itself does not identify a broken pane.
    opening = (dukes_removed(parts, base["part"]) and
               all(r["-1"]["state"] == "miss" and r["1"].get("hp") == original["1"]["base_hp"]
                   and r["1"]["base_hp"] == original["1"]["base_hp"] for r in samples))
    result = dict(brick_opening=opening)
    for bay, key in (("-1","pane"), ("1","neighbour")):
        final = samples[-1][bay]
        if final.get("tag") == original[bay].get("tag") and final.get("mat") == "74" and "hp" in final:
            capacity, hp = float(original[bay]["base_hp"]), float(final["hp"])
            bench.require(0 <= hp <= capacity < math.inf and capacity == float(final["base_hp"]),
                          "invalid panel strength")
            result[key+"_capacity"] = capacity
            result[key+"_remaining"] = hp
    return result


def dukes_display(events, parts, physical):
    """Confirm both initial definitions from independent rays before a pickup or launch."""
    setting, = events["dukes_display"]
    bench.require(parts and physical and setting["handle"] == parts[0]["handle"] == physical[0]["handle"]
                  and physical[0]["ms"] <= setting["ms"] <= parts[0]["ms"]
                  and physical[0]["index"] == "1628" and setting["old_gate"] == "100"
                  and setting["old_base"] == "5250" and setting["gate"] == "100" and setting["base_hp"] == "100",
                  "late or unexpected shop-window setting")
    panes = [p for p in events["shelter_pane"] if p["ms"] == setting["ms"] and p["east"] == "1"
             and p["handle"] == setting["handle"]]
    bench.require(len(panes) == 3 and {p["bay"] for p in panes} == {"-1","0","1"}
                  and setting["right"] != setting["left"], "ambiguous shop-window setting")
    for r in panes:
        if r["bay"] == "0":
            bench.require(r["mat"] == "55" and r["group"] == "0", "wrong post")
            continue
        key, tag, group = ("right", "6512", "3") if r["bay"] == "-1" else ("left", "6143", "1")
        bench.require(r["part"] == setting[key] and r["group"] == group and r["tag"] == tag
                      and r["mat"] == "74" and r["gate"] == setting["gate"] and
                      r["base_hp"] == setting["base_hp"] and "hp" not in r, "wrong initial pane")
    return [int(setting["right"]), int(setting["left"])]


def hydrant_result(events, start, end, across, manual):
    """Report independent evidence. Missing bodies and occlusion never count as a clear ray."""
    site, = events["hydrant_site"]
    fixture, = events["shelter_instance"]
    drive, = events["hydrant_drive"]
    touches = events.get("hydrant_touch", [])
    walk = events.get("hydrant_walk", [])
    lanes = {"285": ("0.65","2.75"), "60": ("0.65","2.75"),
             "270": ("0.95","3.05"), "276": ("0.80","2.90")}
    heading = site.get("heading","285")
    bench.require(heading in lanes and across in ("0","1") and site["gap"] == lanes[heading][int(across)] and
                  site["ms"] <= start["ms"] < fixture["ms"] < drive["ms"] < end["ms"] and
                  fixture["state"] == "found" and fixture["model"] == "57f336ca" and
                  fixture["index"] == "1031" and math.dist([float(fixture[k]) for k in ("x","y","z")],
                  [934.64178,-562.13879,13.04]) < .2, "wrong curb object")
    bench.require(len(walk) == int(end["commands"]) <= int(not manual) and
                  all(drive["ms"] < r["ms"] < end["ms"] for r in walk) and
                  not events.get("rain_pass") and not events.get("duel_key"), "unexpected street input")
    handle = fixture["handle"]
    probes, parts = events["hydrant_probe"], events["shelter_parts"]
    order = ["before"] + (["contact"] if touches else []) + ["after","late"]
    bench.require([r["event"] for r in probes] == order and
                  [(r["ms"],r["event"]) for r in parts] == [(r["ms"],r["event"]) for r in probes] and
                  probes[0]["ms"] == fixture["ms"] and drive["ms"] < probes[-2]["ms"] < probes[-1]["ms"]
                  <= end["ms"] and all(r["ray"] in ("-2","-1","0","1") for r in probes) and
                  len(touches) <= 1 and all(r["handle"] == handle and
                  drive["ms"] <= r["ms"] == probes[1]["ms"] < probes[-2]["ms"] for r in touches),
                  "inconsistent curb observations")
    masks = []
    for r in parts:
        if r.get("state") == "unknown":
            masks.append(None)
            continue
        n, mask = int(r["n"]), int(r["live"],16)
        bench.require(r["handle"] == handle and 0 < n <= 64 and 0 <= mask < 1<<n, "invalid hydrant slots")
        masks.append(mask)
    lost = None
    if None not in (masks[0],*masks[-2:]) and parts[0]["n"] == parts[-2]["n"] == parts[-1]["n"]:
        lost = (masks[0] & ~(masks[-2] | masks[-1])).bit_count()
    cars = events["hydrant_car"]
    bench.require(cars and all(r["fall"] in ("0","1") and r["rise"] in ("0","1") and
                  start["ms"] < r["ms"] <= end["ms"] and all(math.isfinite(float(r[k]))
                  for k in ("x","y","z","speed","heading")) for r in cars) and
                  any(drive["ms"] <= r["ms"] < probes[-2]["ms"] and float(r["speed"]) >= 5
                      for r in cars), "no moving car")
    result = dict(listed_contact=bool(touches), lost_slots=lost, walk=bool(walk),
                  clear_ray=[probes[i]["ray"] for i in (0,-2,-1)] == ["1","0","0"],
                  ragdoll=any(r["fall"] == "1" for r in cars))
    # Contact lists are optional in CE. A single readable list is weaker
    # evidence than two. Do not equate missing counters with zero hits.
    counters = ("checked", "unknown", "body_hits", "single")
    if any(k in r for r in cars for k in counters):
        if not any("single" in r for r in cars):
            counters = counters[:-1]
        previous = dict.fromkeys(counters, 0)
        for r in cars:
            bench.require(all(k in r for k in counters), "incomplete vehicle contact counts")
            current = {k:int(r[k]) for k in counters}
            d = {k:v-previous[k] for k,v in current.items()}
            bench.require(min(d.values()) >= 0 and
                          d["unknown"] + max(d["body_hits"], d.get("single", 0)) <= d["checked"] and
                          (not d["checked"] or manual or (walk and r["ms"] > walk[0]["ms"])),
                          "invalid vehicle contact counts")
            previous = current
        result["ped_vehicle"] = previous
    if walk and "parked" in walk[0]:
        r, = (r for r in cars if r["ms"] == walk[0]["ms"])
        x,y = float(r["x"]),float(r["y"])
        parked = walk[0]["parked"]
        distance = math.hypot(x-934.64178, y+562.13879)
        bench.require(walk[0]["ms"] >= start["ms"] + 7200 and
                      ((parked == "0" and distance >= 3.999) or
                       (parked == "1" and distance <= 4.001 and
                        abs(x-934.64178) >= 2.699 and float(r["speed"]) <= .1)),
                      "walk before the approach cleared")
        result["parked"] = parked == "1"
    if "hydrant_source" in events:
        # Older recordings have no query. Keep "absent" distinct from an inactive source.
        source = events["hydrant_source"]
        bench.require(source and source[0]["ms"] == probes[0]["ms"] and
                      source[-1]["ms"] == probes[-1]["ms"] and
                      all(r["active"] in ("0","1") for r in source) and
                      all(a["ms"] < b["ms"] for a,b in zip(source,source[1:])) and
                      all(a["active"] != b["active"] for a,b in zip(source,source[1:-1])),
                      "incomplete hydrant source observation")
        result["source"] = [[r["ms"]-start["ms"],int(r["active"])] for r in source]
    return result


def parked_result(events, start, end, hands_on, block_drive=None):
    ready, = events.get("parked_ready", ())
    cars = events.get("parked_car", [])
    trace = events.get("parked_trip", [])
    block = events.get("parked_block", [])
    pov, radio = events.get("parked_pov", []), events.get("parked_radio", [])
    key = events.get("parked_key", [])
    bench.require(block_drive == "cabin" or not (pov or key or radio), "unexpected radio control")
    bench.require(bool(block) == bool(block_drive), "missing or unexpected second block")
    if block_drive:
        option, = block
        bench.require(not hands_on and block_drive in ("wait","lights","cabin") and option["option"] == block_drive
                      and option["ms"] <= start["ms"] and end["ms"]-start["ms"] >= 33000,
                      "wrong second block or player control")
    bench.require(ready["ms"] == start["ms"] and ready["car"] == "39da2754" and
                  ready["mode"] == "0" and 0 <= float(ready["speed"]) < .22 and
                  cars and cars[0]["ms"] == start["ms"] and cars[0]["driver"] == "0" and
                  cars[0]["wheels"] == "1" and 0 <= end["ms"]-cars[-1]["ms"] < 300 and
                  all(0 < b["ms"]-a["ms"] < 300 for a,b in zip(cars,cars[1:])) and
                  all(r["driver"] in ("0","1") and r["seated"] in ("0",r["driver"]) and
                      0 <= float(r["speed"]) < math.inf for r in cars), "missing parked Sultan")
    driven = [r for r in cars if r["seated"] == "1"]
    result = dict(seated_samples=len(driven), peak_speed=max((float(r["speed"]) for r in driven), default=0))
    if hands_on:
        bench.require(not trace, "recorded controls during a player visit")
        return result
    expected = ["enter","seated","gas","brake"]
    if block_drive:
        expected += ["wait","first","second","resume","slow"]
    bench.require([r["event"] for r in trace] == expected + ["leave","out"] and
                  start["ms"] < trace[0]["ms"] and trace[-1]["ms"] < end["ms"] and
                  all(a["ms"] < b["ms"] for a,b in zip(trace,trace[1:])), "unfinished parking trip")
    enter,seat,gas,brake,*stops,leave,out = trace
    bench.require(all(r["foot"]=="1" and r["driver"]==r["seated"]=="0" for r in (enter,out)) and
                  0 < float(enter["gap"]) <= 3.9 and 0 < seat["ms"]-enter["ms"] <= 10000 and
                  all(r["foot"]=="0" and r["driver"]==r["seated"]==r["wheels"]=="1"
                      for r in trace[1:-1]) and
                  all(0 <= float(r["speed"]) <= .4 for r in (seat,gas,leave)) and
                  gas["ms"]-seat["ms"] >= 650 and 3.0 <= float(brake["speed"]) <= 10,
                  "unconfirmed seat, launch or stop")
    drive = [r for r in cars if gas["ms"] <= r["ms"] <= leave["ms"]]
    bench.require(len(drive)>=5 and all(r["seated"]=="1" for r in drive) and
                  all(math.dist([float(r[k]) for k in "xyz"], [float(q[k]) for k in "xyz"]) <=
                      .25 + .001*(q["ms"]-r["ms"])*max(float(r["speed"]),float(q["speed"]))
                      for r,q in zip(drive,drive[1:])), "missing driver or discontinuous movement")
    metres = float(drive[-1]["y"])-float(drive[0]["y"])
    bench.require(metres >= 4, "parked car did not travel down the street")
    if block_drive:
        wait,first,second,resume,slow = stops
        held = [r for r in drive if wait["ms"] <= r["ms"] <= resume["ms"]]
        bench.require(held and all(0 <= float(r["speed"]) <= .6 for r in held + stops[:-1]) and
                      first["ms"]-wait["ms"] >= 500 and second["ms"]-first["ms"] >= 1850 and
                      resume["ms"]-second["ms"] >= 1350 and resume["ms"]-start["ms"] >= 19200 and
                      5 < float(slow["speed"]) < 20 and metres >= 32,
                      "missing stop or second acceleration")
        result.update(block_drive=block_drive, stopped_ms=resume["ms"]-wait["ms"])
        if block_drive == "cabin":
            tuned = next((r["ms"] for r in radio if r["ms"] > gas["ms"] and
                          r["station"] != radio[0]["station"]), None)
            hold, field = (key,"x") if key else (pov,"down" if pov and "down" in pov[0] else "left")
            early = field == "down" and hold[0]["ms"] == seat["ms"]
            anchor = seat["ms"] if early else tuned
            bench.require(not (key and pov) and anchor is not None and
                          all(len({"x","left","down"}.intersection(r)) == 1 for r in hold) and
                          [r.get(field) for r in hold] == ["1","0"] and hold[0]["ms"] == anchor and
                          1650 <= hold[1]["ms"]-anchor < 1800 and
                          radio and enter["ms"] < radio[0]["ms"] <= seat["ms"] and
                          radio[-1]["ms"] == out["ms"] and
                          all(0 < b["ms"]-a["ms"] <= 150 for a,b in zip(radio,radio[1:])) and
                          all(r["seated"] == "1" for r in radio if seat["ms"] <= r["ms"] <= leave["ms"]),
                          "missing radio control or samples")
            result.update(radio_input=field, radio_hold="seat" if early else "station",
                          stations=sorted({int(r["station"]) for r in radio}),
                          track_ids=sorted({r["track"] for r in radio}))
    result.update(entry_ms=seat["ms"]-enter["ms"], forward_m=round(metres,2),
                  exit_ms=out["ms"]-leave["ms"])
    return result


def city_result(events, street, name, mode, *, hands_on=False, sunset=False, display_glass=False,
                roam_minutes=0, ff_emissive=False, ff_meter=False, block_drive=None, clearing=None, night_clock=False):
    bench.require(not roam_minutes or (hands_on and name == "avenue" and roam_minutes in (1,5,15)),
                  "free drive requires a playable avenue")
    bench.require(display_glass == bool(events.get("dukes_display")) and
                  (not display_glass or name == "dukes" and mode in (1,3,4,8,16)),
                  "missing or unexpected shop-window setting")
    rain = name in WET_STREETS
    if sunset or hands_on or events.get("city_light"):
        light, = events["city_light"]
        expected = ("17", "49", "1") if sunset else ("21" if rain else "14", "49", "4")
        bench.require((light["hour"], light["minute"], light["weather"]) == expected, "wrong city light")
    if name == "puddle":
        bench.require(not sunset and street == "along" and mode in (0,1,2),
                      "walk along the puddle lane")
        iv_trial.startup(events, "ripples" if mode else "stock")
        bench.require(events["ripple_start"][0].get("contrast", "0") == str(int(mode == 2)),
                      "wrong ripple contrast")
    elif rain:
        weather, = events["weather"]
        ripple, = events["ripple_start"]
        motion, = events["getup_start"]
        actual = [weather["gusts"], weather["reflections"], ripple["enabled"], motion["enabled"]]
        expected = [str(int(bool(mode & bit))) for bit in (1, 16, 16, 0)]
        if clearing == "fade":
            expected[1] = "2"
        bench.require(actual == expected,
                      "rain profile mismatch")
    else:
        iv_trial.startup(events, "stock")
    if name in RAIN_ACTORS:
        ready, = events["rain_ready"]
        drive, = events["rain_drive"]
        bench.require(ready["ms"] < drive["ms"] and ready["car"] == "39da2754" and
                      ready["walker"] == f"{model_id('M_M_BUSINESS_02'):08x}", "wrong rain actors")
    camera, = events["street"]
    start, = events["city_start"]
    end, = events["city_end"]
    across = str(int(street == "across"))
    bench.require(camera["camera"] == "game" and camera["across"] == across and
                  start["across"] == across and start["name"] == name and start["mode"] == str(mode)
                  and camera["ms"] <= start["ms"] < end["ms"] and not events.get("duel_spawn"),
                  "wrong street take")
    duration = end["ms"]-start["ms"]
    bench.require(duration == int(end["t"]) and duration >= (60000*(roam_minutes or 1) if hands_on else 15000),
                  "incomplete street take")
    if hands_on:
        play, = events["city_play"]
        bench.require(play["ms"] == start["ms"] and int(play.get("roam_ms",0)) == roam_minutes*60000 and
                      end.get("commands") == "0" and
                      not events.get("sign_approach") and not events.get("shelter_walk") and
                      not events.get("duel_key"),
                      "expected manual movement without scripted inputs")
    else:
        bench.require(not events.get("city_play"), "unexpected player session")
    moves = int(end["applied"])
    bench.require((name in ("stride", "crossing", "avenue", "hydrant", "parked") and mode) or not moves,
                  "unexpected skin changes")
    summary = dict(elapsed_ms=duration, palettes=moves, sign_contacts=len(events.get("sign_touch", [])),
                   detached=bool(events.get("sign_release")), departed=bool(events.get("sign_departed")))
    bench.require(bool(events.get("clearing")) == bool(clearing), "missing or unexpected weather transition")
    if clearing:
        import scenes
        bench.require(name == "avenue" and street == "along" and clearing in ("stock","fade"),
                      "wrong clearing scene")
        summary["clearing"] = scenes.clearing(events,start["ms"],end["ms"],clearing=="fade")
        if not hands_on:
            samples = events["city_pos"]
            bench.require(samples and samples[0]["ms"] == start["ms"] and
                          0 <= end["ms"]-samples[-1]["ms"] < 300 and
                          all(0 < b["ms"]-a["ms"] < 300 for a,b in zip(samples,samples[1:])) and
                          all(r["foot"] == "1" and math.hypot(float(r["x"])-1272.,
                              float(r["y"])-32.5) <= .05 for r in samples),
                          "moved away from the clearing comparison point")
    clocks = events.get("night_clock", [])
    bench.require(bool(clocks) == bool(events.get("night_start")) == night_clock, "wrong clock selection")
    if night_clock:
        night, = events["night_start"]
        bench.require(name in ("avenue","parked") and street == "along" and not clearing and
                      night["ms"] == camera["ms"] < start["ms"] and
                      (int(night["hour"]),int(night["minute"])) == (21,49) and
                      [r["ms"] for r in clocks] == [r["ms"] for r in events["avenue"]],
                      "missing night before the first street frame")
        for r in clocks:
            h, m = int(r["hour"]), int(r["minute"])
            elapsed = ((h-21)*60 + m-49) % 1440
            bench.require(0 <= h < 24 and 0 <= m < 60 and 0 <= float(r["wet"]) <= 1 and
                          abs(elapsed*2000 - (r["ms"]-night["ms"])) <= 2300,
                          "night clock drifted or stopped")
        summary["night_clock"] = dict(samples=len(clocks), last=[int(clocks[-1][k]) for k in ("hour","minute")],
                                      wet=float(clocks[-1]["wet"]))
    meter = events.get("street_meter", [])
    views = events.get("meter_view", [])
    bench.require(bool(meter) == bool(views) == ff_meter, "unexpected or missing FF view reset")
    if ff_meter:
        reset, = meter
        one,two = views
        bench.require(name in ("parked", "avenue") and camera["ms"] < reset["ms"] <= start["ms"] and
                      reset.get("left") == "0" and 0 < int(one["frame"]) < int(two["frame"]) and
                      all(v["draw"] == v["restore"] == "0" and 1 <= float(v["adapt"]) < 100 for v in views),
                      "incomplete FF exposure at the start of the street")
        summary["metered_frames"] = len(views)
    depth = events.get("ff_emissive", [])
    bench.require(bool(depth) == ff_emissive, "unexpected or missing FF emissive trial")
    if ff_emissive:
        first, last = depth
        bench.require(first["ms"] == start["ms"] and first["changed"] == "0" and
                      last["ms"] == end["ms"] and int(last["changed"]) > 0,
                      "no emissive commands in the selected street")
        summary["emissive_commands"] = int(last["changed"])
    if name == "hydrant":
        summary.update(hydrant_result(events, start, end, across, hands_on))
    if name == "puddle":
        from scenes import water
        left, = events["puddle_start"]
        right, = events["puddle_end"]
        bench.require(left["site"] == "21" and left["ms"] == start["ms"] and right["ms"] == end["ms"]
                      and not events.get("rain_ready") and not events.get("rain_drive"),
                      "unexpected puddle lane or actors")
        if hands_on:
            bench.require(not events.get("ripple_pixels") and not events.get("foot_capture"),
                          "unexpected readback on a free walk")
            summary["crossed"] = right["crossed"] == "1"
        summary["foot"] = water(events, left, right, "ripples" if mode else "stock", True,
                                free_walk=hands_on)
    if name == "shelter":
        entry, = events["shelter_visit"]
        leave, = events["shelter_leave"]
        arrival = events.get("shelter_arrival", [])
        bench.require(entry["active"] == leave["active"] == "0" and
                      entry["prior"] == leave["restored"] == "4" and len(arrival) <= 17 and
                      (not arrival or arrival[0]["ms"]-start["ms"] <= 500) and
                      all(b["ms"]-a["ms"] >= 900 for a,b in zip(arrival,arrival[1:])) and
                      all(e["stars"] == "6" and e["active"] == "0" and
                          start["ms"] <= e["ms"] <= end["ms"] for e in arrival),
                      "incomplete island visit")
        floor, = events["shelter_floor"]
        samples = events["shelter_instance"]
        bench.require(2 <= len(samples) <= 3, "missing bus shelter observations")
        first, last = samples[0], samples[-1]
        visits = events.get("shelter_walk", [])
        steps = [(int(r["t"]),float(r["x"]),float(r["y"])) for r in events["city_pos"]]
        bench.require(steps and steps[0][0] == 0 and 0 <= duration-steps[-1][0] <= 180 and
                      all(0 < b[0]-a[0] <= 180 and math.dist(a[1:], b[1:]) <= 1.2
                          for a,b in zip(steps,steps[1:])), "discontinuous bus shelter walk")
        start_x, goal_x = ("133.800", "127.800") if street == "across" else ("127.800", "133.800")
        bench.require(floor["x"] == start_x and floor["y"] == "895.470" and
                      [r["east"] for r in events["shelter_line"]] == ["0","1"] and
                      [(r["leg"],r["x"],r["y"]) for r in visits] ==
                      ([] if hands_on else [("1",goal_x,"895.470"), ("2",start_x,"895.470")]),
                      "wrong bus shelter route")
        bench.require(first["ms"] == start["ms"] and last["ms"] == end["ms"] and
                      all(p["model"] == "d52508a6" for p in samples) and
                      all(a["ms"] <= b["ms"] for a,b in zip(samples,samples[1:])),
                      "missing bus shelter observations")
        # A CDummyObject can become a CObject. Pool keys may never be
        # compared across the pools, even if they happen to match.
        pose = all(p["state"] in ("found","dummy") and p["matrix"] == "1" and
                   p["index"] == first["index"] and
                   all(abs(float(p[k])-val) < .01 for k,val in
                       (("x",130.8008),("y",895.4729),("z",13.71104))) and
                   .99 <= abs(float(p["m10"])) <= 1.001 and
                   abs(float(first["m10"])-float(p["m10"])) < .01 for p in samples)
        side = (1 if float(first["m10"]) > 0 else -1) if pose else None
        same = pose and all(p["state"] == "found" and p["handle"] == first["handle"] for p in samples)
        summary["shelter_side"] = side if same else None
        summary["placement_side"] = side
        physical = [p for p in samples if p["state"] == "found"]
        contacts = events.get("shelter_contact", [])
        for r in contacts:
            bench.require(first["ms"] <= r["ms"] <= last["ms"] and
                          (r.get("state") in ("unavailable","lost") or
                           (r["list"] in ("-1","0","1") and r["ref"] in ("-1","0","1") and
                            any(p["ms"] <= r["ms"] and p["handle"] == r["handle"] for p in physical))),
                          "invalid bus shelter contact")
        summary["listed_contact"] = any(r.get("list") == "1" for r in contacts)
    testing = name == "dukes" and mode in (4,8)
    replay = name == "dukes" and mode == 16 and not hands_on
    bench.require(not events.get("dukes_pad") or replay, "unexpected controller script")
    bench.require(not events.get("dukes_test") or (name == "dukes" and (testing or replay or mode & 1 and hands_on)),
                  "unexpected test launch")
    if name == "dukes":
        bench.require(not any(events.get("shelter_"+k) for k in ("visit", "leave", "arrival", "walk"))
                      and (int(end["commands"]) == len(events.get("dukes_pad", []))),
                      "unexpected scripted Dukes action")
        samples = events["shelter_instance"]
        bench.require(2 <= len(samples) <= 3 and samples[0]["ms"] == start["ms"] and
                      samples[-1]["ms"] == end["ms"] and all(p["model"] == "4bca75ef" for p in samples),
                      "wrong Dukes shelter")
        physical = [p for p in samples if p["state"] == "found"]
        parts = events.get("shelter_parts", [])
        brick = events.get("dukes_brick", [])
        if display_glass:
            summary["display_parts"] = dukes_display(events, parts, physical)
        if testing:
            bench.require(not hands_on and not brick, "no manual test launch")
            summary.update(dukes_probe(events, mode, start["ms"], end["ms"], across, physical))
            parts = []
        elif events.get("dukes_test"):
            bench.require(brick and parts, "incomplete brick setup")
            dukes_body(events["dukes_test"], brick[0]["ms"], parts[0]["ms"])
        if replay:
            dukes_replay(events.get("dukes_pad", []), parts, start["ms"], end["ms"])
        bench.require(len(brick) <= 1 and (not (brick or parts) or ((mode & 1 and hands_on or replay) and brick)),
                      "unexpected loose brick")
        for r in brick:
            side = 1 if street == "across" else -1
            bench.require(any(p["ms"] <= r["ms"] <= end["ms"] for p in physical)
                          and abs(float(r["x"])-1817.1581-side*1.40) < .02
                          and abs(float(r["y"])-638.1862-side*.75) < .02
                          and abs(float(r["z"])-27.7458) < .5, "unexpected brick placement")
        sequence = [p["event"] for p in parts]
        bench.require(not sequence or (sequence[0] == "ready" and sequence.count("ready") == 1
                      and all(brick[0]["ms"] <= p["ms"] <= end["ms"] for p in parts)),
                      "no ready brick")
        held = released = contact = False
        for event in sequence:
            if event == "held":
                held, released = True, False
            elif event == "released":
                bench.require(held, "release before pickup")
                held, released = False, True
            elif event == "contact":
                bench.require(released, "contact before release")
                released, contact = False, True
            elif event == "after":
                bench.require(contact, "missing brick contact")
                contact = False
            elif event == "unconfirmed":
                bench.require(released, "unconfirmed contact before release")
                released = False
            else:
                bench.require(event == "ready", "unknown brick state")
        bench.require(all(abs(float(p[k])-v) < .02 for p in physical
                          for k,v in (("x",1817.1581),("y",638.1862),("z",27.7458))),
                      "unexpected Dukes placement")
        summary["physical_shelter"] = bool(physical)
        summary["brick_ready"] = any(p["event"] == "ready" for p in parts)
        if hands_on and mode & 1:
            bench.require(summary["brick_ready"], "missing loose brick at the Dukes shelter")
        summary["brick_held"] = any(p["event"] == "held" for p in parts)
        summary["brick_released"] = "released" in sequence
        summary["brick_contact"] = any(p["event"] == "contact" for p in parts)
        if replay and summary["brick_contact"]:
            summary.update(dukes_glass(parts, events["shelter_pane"], end["ms"]))
    if name in ("shelter", "dukes"):
        drips, stops = events.get("shelter_drips", []), events.get("shelter_drips_end", [])
        dukes = name == "dukes"
        if mode & (2 if dukes else 1):
            bench.require(len(stops) == 1 and stops[0]["cleared"] == "1" and len(drips) <= 1,
                          "incomplete shelter emitter cleanup")
            for r in drips:
                x,y,z,offset = (1817.1581,638.1862,27.7458,.75) if dukes else (130.8008,895.4729,13.71104,.93)
                lip = x + (offset if street == "across" else -offset)
                bench.require(any(p["ms"] == r["ms"] for p in physical) and r["started"] in ("0","1")
                              and abs(float(r["x"])-lip) < .02 and abs(float(r["y"])-y-1.25) < .02
                              and 2.33 <= float(r["roof_z"])-z <= 2.64, "unexpected roof position")
            summary["started_drips"] = bool(drips and drips[0]["started"] == "1")
            bench.require(stops[0]["active"] == "0" or
                          (stops[0]["active"] == "1" and summary["started_drips"]), "unknown shelter emitter")
        else:
            bench.require(not drips and not stops, "unexpected shelter emitter in control")
    if name in WET_STREETS and not mode & 32:
        bench.require(all(int(r.get("plume",0)) == 0 for r in events.get("city_fx", [])),
                      "plume size changed during a native-radius pass")
    if name != "parked":
        bench.require(not block_drive and not any(events.get(k) for k in
                      ("parked_ready","parked_car","parked_trip","parked_stage","parked_block",
                       "parked_radio","parked_pov","parked_key")),
                      "unexpected staged car")
    else:
        bench.require(street=="along" and not sunset and mode in (0,7), "wrong parking scene")
        if events.get("parked_stage"):
            staged, = events["parked_stage"]
            bench.require(staged["ms"] < camera["ms"], "vehicle appeared after the fade started")
            summary["parked_before_fade_ms"] = camera["ms"]-staged["ms"]
        summary.update(parked_result(events,start,end,hands_on,block_drive))
    if name in ("avenue", "parked"):
        street_start, = events["avenue_start"]
        rows = events["avenue"]
        bench.require(mode in (0,7,39) and street_start["ms"] == start["ms"] and
                      street_start["rules"] == ("1196" if mode else "1186") and
                      not any(events.get(k) for k in ("rain_ready", "rain_drive", "rain_pass", "rain_splash",
                                                       "sign_ready", "duel_key", "shelter_walk")) and
                      (int(end["commands"]) == 0 if hands_on else int(end["commands"]) > 0),
                      "unexpected staged avenue")
        bench.require(rows and rows[0]["ms"] == start["ms"] and rows[-1]["ms"] == end["ms"]
                      and all(int(r["cars"]) >= 0 and int(r["people"]) >= 1 and
                              0 < float(r["traffic"]) < math.inf and 0 <= float(r["parked"]) < math.inf
                              for r in rows), "traffic disabled or pools unavailable")
        fx = events["city_fx"]
        bench.require([r["ms"] for r in rows] == [r["ms"] for r in fx], "missing street FX counters")
        summary.update(loaded_cars=max(int(r["cars"]) for r in rows),
                       loaded_people=max(int(r["people"]) for r in rows),
                       street_effects={key:int(fx[-1][key]) for key in ("road","puddle","wake","plume")})
        if roam_minutes:
            samples = events["city_pos"]
            bench.require(samples and samples[0]["ms"] == start["ms"] and
                          all(r.get("foot") in ("0","1") for r in samples),
                          "missing player travel state")
            summary.update(roam_minutes=roam_minutes, on_foot=sum(r["foot"]=="1" for r in samples),
                           off_foot=sum(r["foot"]=="0" for r in samples))
    if name == "crossing":
        site, = events["crossing_site"]
        board, = events["sign_ready"]
        bench.require(mode in (0,15,47) and site["rules"] == ("1196" if mode else "1186")
                      and board["mode"] == "3" and site["ms"] <= board["ms"] <= start["ms"]
                      and not events.get("sign_approach") and not events.get("duel_key")
                      and end["commands"] == ("0" if hands_on else "1"),
                      "wrong crossing rules or movement")
        impacts, board_path = events.get("sign_car", []), events.get("sign_position", [])
        bench.require(not summary["detached"] and not summary["departed"] and
                      all(drive["ms"] <= r["ms"] <= end["ms"] and
                          0 <= float(r["speed"]) < math.inf for r in impacts) and
                      len(board_path) >= 2 and start["ms"] < board_path[0]["ms"] < drive["ms"] and
                      drive["ms"] < board_path[-1]["ms"] <= end["ms"] and
                      all(r["phase"] == "1" and abs(float(r["up"])) <= 1.01 and
                          math.isfinite(float(r["x"])) and math.isfinite(float(r["y"])) for r in board_path),
                      "missing or scripted board motion")
        # A contact list is sampled after the solver. The board may have
        # moved on an earlier frame or the player may have pushed it first.
        def xy(row):
            return float(row["x"]), float(row["y"])

        summary.update(vehicle_contacts=len(impacts),
                       sign_offset_m=round(math.dist(xy(board_path[0]), xy(board_path[-1])), 3),
                       sign_up=float(board_path[-1]["up"]))
    if name in RAIN_ACTORS:
        hits = events.get("rain_splash", [])
        approach = events.get("rain_glance", [])
        passage = events["rain_pass"]
        if mode & 128:
            updates = [int(r["plume"]) for r in events.get("city_fx", [])
                       if start["ms"] <= r["ms"] <= end["ms"]]
            bench.require(name == "rain" and mode & 32 and updates and
                          updates == sorted(updates) and updates[0] == 0,
                          "invalid trailing spray recording")
            summary["trail_updates"] = updates[-1]
        bench.require(ready["ms"] == start["ms"] < drive["ms"] < end["ms"] and
                      any(drive["ms"] < r["ms"] <= end["ms"] and float(r["speed"]) >= 5
                          for r in passage), "missing moving car")
        bench.require(len(approach) <= 1 and all(mode & 64 and mode & 8 and
                      drive["ms"] <= r["ms"] < (hits or [end])[0]["ms"] and
                      r["free"] in ("0", "1") and r["request"] == r["free"] and
                      all(math.isfinite(float(r[k])) for k in ("x", "y", "z"))
                      for r in approach), "bad approach glance")
        early = bool(approach and approach[0]["request"] == "1")
        bench.require(len(hits) <= 1 and all(drive["ms"] <= r["ms"] < end["ms"] and
                      r["free"] in ("0", "1") and
                      r["request"] == str(int(not early and bool(mode & 8) and r["free"] == "1"))
                      for r in hits), "bad look request")
        summary.update(splash=bool(hits), approach_request=early,
                       look_request=early or bool(hits and hits[0]["request"] == "1"))
    return summary


MUTUAL, INTERRUPTED, FIRST_HIT, COMBO = 16, 32, 64, 128
EDGES = MUTUAL | INTERRUPTED | FIRST_HIT | COMBO


def check_trades(events, guard_motion):
    """Reconstruct eligibility from adjacent samples, before either task changes."""
    starts = events.get("duel_trade", [])
    if not starts:
        return
    bench.require(guard_motion & EDGES, "unexpected hit transition")
    moves = {"9c896fef,f8ca225d": ("027479ca", "027479ca"),
             "31f6bfed,ec7d2427": ("94a590b3", "41b7e5cd")}
    interrupted = {"9c896fef,f8ca225d": "027479ca", "027479ca,e7ed0493": "bfeb0ffb",
                   "bfeb0ffb,ec7d2427": "94a590b3", "41b7e5cd,220ddb00": "c9a8d740"}
    combo = {"c4cf6699,bfeb0ffb":"94a590b3", "ec87d52a,41b7e5cd":"c9a8d740"}
    live = {r["ms"] for r in events["duel_guard"] if r["live"] == "1" and r.get("approach","0") == "0"}
    samples = events["duel"]
    eligible = {}
    # A shove before lock need not cost any health. Require IV's exact
    # pair of actions and the next incoming player task on this tick.
    entry = {("01","0","00000000,34d37bbd"): "5ce748e1",
             ("01","0","00000000,fb079a68"): "320c2c27",
             ("01","0","00000000,f8ca225d"): "027479ca",
             ("01","1","00000000,f8ca225d"): "027479ca",
             ("01","1","00000000,14134882"): "93ea53db",
             ("11","1","5f7c662e,34d37bbd"): "5ce748e1"}
    pending = {r["ms"] for r in events["duel_guard"] if r.get("entry") == "1"}
    if guard_motion & FIRST_HIT:
        for hit, after in zip(samples,samples[1:]):
            if hit["ms"] not in pending:
                continue
            expected = entry.get((hit["fight"],hit["lock"],hit["moves"]))
            bench.require(expected and min(map(int,hit["hp"].split(","))) > 99
                          and 0 <= float(hit["d"]) <= 3, "unexpected first hit")
            eligible[hit["ms"]] = (after["ms"],(expected,None))
    for before, hit, after in zip(samples, samples[1:], samples[2:]):
        t = hit["ms"]
        if before["ms"] not in live or t not in live or not 0 < t-before["ms"] <= 100:
            continue
        h, k = map(int, hit["hp"].split(","))
        a, b = map(int, before["hp"].split(","))
        if (guard_motion & COMBO and h == a and h > 99 and 125 <= k < b
                and hit["moves"] in combo and hit["lock"] == "1" and hit["fight"] == "11"
                and 0 <= float(hit["d"]) < 3):
            eligible[t] = (after["ms"], (None, combo[hit["moves"]]))
            continue
        if not (99 < h < a and 99 < k <= b):
            continue
        if k < b and guard_motion & MUTUAL and hit["moves"] in moves:
            eligible[t] = (after["ms"], moves[hit["moves"]])
        elif k == b and guard_motion & INTERRUPTED and hit["moves"] in interrupted:
            eligible[t] = (after["ms"], (interrupted[hit["moves"]], None))
    changed = set()
    for row in starts:
        t = int(row["hit"])
        bench.require(t in eligible and t <= row["ms"] <= min(t+100, eligible[t][0])
                      and row["npc"] in ("0","1") and row["changed"] in ("0","1"), "wrong hit transition")
        if row["changed"] == "1":
            key = t, int(row["npc"])
            bench.require(key not in changed and eligible[t][1][key[1]] == row["result"]
                          and float(row["rate"]) == 16, "wrong hit blend")
            changed.add(key)


def check_view(events, street, opponent, hold_lock=False, guard_motion=0, run_in=False, sleeve=False):
    """Reject an old host or a camera fallback before comparing the two takes."""
    spawn, = events["duel_spawn"]
    bench.require(spawn.get("hold", "0") == str(int(hold_lock)) and
                  spawn.get("run_in", "0") == str(int(run_in)) and
                  spawn.get("sleeve", "0") == str(int(sleeve)) and
                  (sleeve or not events.get("duel_sleeve")) and
                  spawn.get("guard", "0") == str(guard_motion), "wrong street combat options")
    if guard_motion:
        bench.require(events.get("duel_guard"), "no live guard observations")
        approach = [int(g.get("approach", "0")) for g in events["duel_guard"]]
        bench.require(all(a in (0, 1) for a in approach) and approach == sorted(approach, reverse=True) and
                      (guard_motion & 4 or not any(approach)), "unexpected repeated approach")
    check_trades(events, guard_motion)
    for r in events.get("duel_receive", []):
        allowed = ("c43ca0e8", "9f660a0b") if r.get("npc") == "1" else ("fb079a68", "12bf2c27")
        bench.require(guard_motion & 8 and r.get("npc") in ("0","1") and r.get("site") == "start" and
                      r["changed"] in ("0", "1") and
                      (r["changed"] == "0" or (r["other"] in allowed and float(r["rate"]) == 16)),
                      "wrong incoming jab")
    if hold_lock and events.get("duel_fall"):
        targets = events.get("duel_target", [])
        bench.require(len(targets) == len(events["duel_fall"]) and
                      all(r["held"] == "1" for r in targets), "script released LT during fall")
    if street or opponent != "factory" or "street" in spawn:
        bench.require(spawn.get("model") == f"{model_id(OPPONENTS[opponent]):08x}" and
                      spawn.get("street") == str(int(bool(street))) and
                      spawn.get("across") == str(int(street == "across")),
                      "wrong actor or camera in the take")
    views = events.get("street", [])
    if street:
        bench.require(len(views) == 1 and views[0].get("camera") == "game" and
                      views[0].get("across") == spawn["across"] and views[0]["ms"] < spawn["ms"],
                      "missing gameplay camera")
    else:
        bench.require(not views, "unexpected gameplay camera")


def player_preview(paths, out, size, street, opponent, guard_motion=0, *, city=None, mode=None, sunset=False,
                   run_in=False, display_glass=False, sleeve=False, roam_minutes=0, ff_emissive=False,
                   ff_meter=False, clearing=None, night_clock=False):
    """Keep SDL input. No video, mix recording or scheduled player actions."""
    env = dict(os.environ, GTA4_MAC_WATCH="1")
    for k in ("GTA4_MAC_FD", "DXVK_CONFIG", "DXVK_CONFIG_FILE", "DXVK_HUD", "DXVK_FILTER_DEVICE_NAME"):
        env.pop(k, None)
    command = [paths["host"], paths["game"], out, paths["vk"], *map(str, size)]
    with (out/"main.log").open("x+b", buffering=0) as log, subprocess.Popen(
            command, env=env, stdout=log, stderr=log) as child:
        end = time.monotonic()+325+60*roam_minutes
        position = 0
        try:
            while child.poll() is None and not (out/"fold-pass953.result").exists():
                if (out.parent/"stop").exists() or (out/"stop").exists():
                    break
                position = bench.check_graphics(log, position)
                bench.require(time.monotonic() < end, "guest timeout")
                time.sleep(.25)
        finally:
            bench.stop(child,out)
        bench.check_graphics(log, position)
    bench.require(child.returncode == 0, f"guest exit {child.returncode}")
    result = out/"fold-pass953.result"
    if not result.is_file():
        return dict(status="closed")
    status = result.read_text().strip()
    bench.require(status.startswith("OK "), status)
    events = iv_trial.parse((out/"main.log").read_text(errors="replace").splitlines())
    if city:
        return dict(status="played", observed=city_result(events, street, city, mode,
                                                         hands_on=True, sunset=sunset, display_glass=display_glass,
                                                         roam_minutes=roam_minutes, ff_emissive=ff_emissive,
                                                         ff_meter=ff_meter, clearing=clearing, night_clock=night_clock))
    check_view(events, street, opponent, guard_motion=guard_motion, run_in=run_in, sleeve=sleeve)
    bench.require(len(events["duel_play"]) == 1 and not events["duel_key"],
                  "expected the player to control the fight")
    result = dict(status="played", sampled_presses=len(events["duel_press"]))
    if sleeve:
        result["sleeve_repairs"] = len(events.get("duel_sleeve", []))
    return result


STREET_HEIGHTS = (540,720,900,1080)
STREET_DETAIL = ("textures", "filter", "both")


def view_size(street, height):
    if height is None:
        return (960,540) if street else (640,360)
    bench.require(street and height in STREET_HEIGHTS, "choose a supported height with --street")
    return (height*16//9, height)


def street_preferences(events, detail):
    rows = events.get("street_detail", [])
    if not rows and detail is None:
        return None  # Older control host.
    street = events.get("street", [])
    bench.require(len(rows) == len(street) == 1 and rows[0]["ms"] == street[0]["ms"],
                  "missing or duplicated street preferences")
    tex, af = (int(rows[0][key]) for key in ("texture","aniso"))
    bench.require(0 <= tex <= 2 and 0 <= af <= 4 and
                  (detail not in ("textures","both") or tex == 2) and
                  (detail not in ("filter","both") or af == 4),
                  f"unexpected IV settings for {detail} (texture {tex}, filter {af})")
    return dict(texture=tex, aniso=af)


def run(config, host, out, trial, drill, after_block=False, profile=None, *, adaptive=False,
        street=None, opponent="factory", wave=False, left_only=False, city_mode=None,
        hold_lock=False, guard_motion=0, layer=None, mod_pack=None, watch=None, sunset=False,
        hands_on=False, run_in=False, scene_clock=False, high_shadows=False, foot_frames=False, ff_emissive=False,
        display_glass=False, arm_frames=False, sleeve=False, roam_minutes=0, ff_meter=False, block_drive=None,
        street_height=None, street_detail=None, clearing=None, night_clock=False):
    size = view_size(street,street_height)
    bench.require(street_detail is None or (street and layer and street_detail in STREET_DETAIL),
                  "material controls require a street comparison")
    bench.require("GTA4_MAC_MANUAL" not in os.environ, "unset GTA4_MAC_MANUAL")
    bench.require(not out.is_symlink(), "use a new directory")
    out = out.resolve()
    bench.require(not out.exists() and out.parent.is_dir(), "choose a fresh private take outside the clone")
    bench.require(not any((k/".git").exists() for k in out.parents), "do not store takes under Git")
    paths = bench.verify({**config, "runs": str(out), "host": str(host)})
    bench.require(not any(out.is_relative_to(paths[k]) for k in ("vk","support")), "output inside inputs")
    symbols = subprocess.check_output(["xcrun","nm","-g",paths["host"]], text=True)
    bench.require(all(" T ___wrap_"+h+"\n" in symbols for h in DUEL), "build Mac Visual with --duel")
    bench.require(not (out.parent/"stop").exists(), "takes paused")
    bench.require(not profile or not (trial or after_block), "use a profile or the individual flags")
    mode = profile or {(False, False): "stock", (True, False): "guard",
                       (False, True): "reply", (True, True): "both"}[trial, after_block]
    dodge, same_sample = input_hooks(symbols, mode, adaptive)
    bench.require(street in (None, "along", "across") and opponent in OPPONENTS,
                  "unknown street take")
    bench.require(drill != "play" or (street and not wave), "use --input play with --street and no --wave")
    bench.require(not run_in or drill == "play", "use --run-in only with --input play")
    city = drill in CITY_LIMITS
    bench.require(not night_clock or (drill in ("avenue","parked") and street == "along" and layer
                  and not (clearing or scene_clock or sunset)), "select one avenue clock")
    bench.require(not clearing or (clearing in ("stock","fade") and drill == "avenue" and
                  street == "along" and layer and not scene_clock and not sunset and
                  (not hands_on or roam_minutes in (5,15))),
                  "clearing requires an avenue along the street with the running clock, or 5/15 minutes of play")
    bench.require(not sleeve or (street and not city and layer in ("experimental", "remake") and
                  " T _gta4_stride_sleeve\n" in symbols),
                  "sleeve repair requires an experimental street fight on a city host")
    bench.require(not arm_frames or (street and not city and drill != "play" and
                  " T _gta4_stride_probe_arm\n" in symbols), "arm frames require a recorded street fight on a city host")
    bench.require(block_drive is None or (drill == "parked" and not hands_on and
                  block_drive in ("wait","lights","cabin")), "record the second block only in a parked take")
    bench.require(not foot_frames or (drill == "puddle" and not hands_on),
                  "foot frames require a recorded puddle walk")
    if display_glass:
        bench.require(drill == "dukes" and city_mode in (1,3,4,8,16) and layer in ("experimental","remake"),
                      "shop-window glass requires a Dukes brick and an experimental layer")
        bench.require(hands_on or watch == "bm_busstop5.wft", "record with --watch-member bm_busstop5.wft")
    bench.require(not (hands_on and drill == "shelter"), "shelter is a scripted map comparison")
    bench.require(not hands_on or (city and street and not wave and not watch),
                  "use --hands-on only on a street without --wave or --watch-member")
    bench.require(not roam_minutes or (hands_on and layer and drill == "avenue" and
                                       roam_minutes in (1,5,15)),
                  "use --roam-minutes only with --hands-on --input avenue and a comparison layer")
    bench.require(not sunset or drill in ("sign", "stride", "shelter", "dukes", "hydrant"), "use --sunset for a dry street")
    bench.require(not hold_lock or (street and drill != "play" and not city),
                  "hold LT only in a scripted street fight")
    bench.require(not guard_motion or (guard_motion in range(1,256) and street and not city and
                  (not guard_motion & COMBO or " T _gta4_stride_combo_hit\n" in symbols) and
                  (not guard_motion & FIRST_HIT or " T _gta4_stride_entry_hit\n" in symbols) and
                  (not guard_motion & EDGES or (" T _gta4_stride_trade_start\n" in symbols and
                                             " T ___wrap_"+RECEIVE+"\n" in symbols)) and
                  (not guard_motion & 8 or (" T _gta4_stride_receive_start\n" in symbols and
                                            " T _gta4_stride_jab_target\n" in symbols and
                                            " T ___wrap_"+RECEIVE+"\n" in symbols)) and
                  (not guard_motion & 4 or " T _gta4_stride_approach\n" in symbols) and
                  all(" T ___wrap_"+h+"\n" in symbols for h in CITY) and
                  " T _gta4_stride_guard\n" in symbols), "use a --duel --city host for guard motion")
    if city:
        bench.require(street and opponent == "factory" and city_mode is not None and
                      0 <= city_mode <= CITY_LIMITS[drill], "use --street and an explicit street mode")
        bench.require(drill != "parked" or (street == "along" and not wave and layer),
                      "use a comparison layer along the parking lane without --wave")
        if drill in ("crossing", "avenue", "parked") and city_mode:
            bench.require(city_mode in (CITY_LIMITS[drill], CITY_LIMITS[drill] & ~32) and mode == "contact"
                          and dodge and left_only and not same_sample,
                          "use contact --left-only for crossing 15/47, parked 7 or avenue 7/39")
        else:
            bench.require(mode == "stock" and not (dodge or same_sample or left_only), "use stock melee")
        bench.require(all(" T ___wrap_"+h+"\n" in symbols for h in CITY), "build --duel --city")
        bench.require(drill != "puddle" or street == "along", "puddle requires a walk along the lane")
        bench.require(drill != "dukes" or not city_mode & 1 or hands_on, "use --hands-on for the loose brick")
        bench.require(drill != "dukes" or city_mode <= 3 or (city_mode in (4,8,16) and not hands_on),
                      "Dukes 4, 8 and 16 only support separate recorded tests")
        bench.require(drill != "rain" or not city_mode & 64 or city_mode & 8,
                      "early glance requires pedestrian reactions")
        bench.require(drill != "rain" or not city_mode & 128 or city_mode & 32,
                      "trailing spray requires the tyre plume")
    else:
        bench.require(city_mode is None, "unexpected street mode")
    bench.require(not any(k in os.environ for k in ("GTA4_MAC_STREET", "GTA4_MAC_STREET_DETAIL",
                                                   "GTA4_MAC_WAVE", "GTA4_MAC_MODS",
                                                   "GTA4_MAC_LEFT_ONLY", "GTA4_MAC_DUEL_OPPONENT",
                                                   "GTA4_MAC_CITY", "GTA4_MAC_CITY_MODE",
                                                   "GTA4_MAC_HOLD_LOCK", "GTA4_MAC_GUARD_MOTION",
                                                   "GTA4_MAC_SUNSET", "GTA4_MAC_RUN_IN", "FOLD_MOD_WATCH",
                                                   "GTA4_MAC_FF_SCENE_CLOCK", "GTA4_MAC_FF_HIGH_SHADOWS",
                                                   "GTA4_MAC_FF_EMISSIVE", "GTA4_MAC_FF_METER", "GTA4_MAC_BLOCK_DRIVE",
                                                   "GTA4_MAC_FOOT_TRACE", "GTA4_MAC_DISPLAY_GLASS",
                                                   "GTA4_MAC_WATCH_PROP", "GTA4_MAC_ARM_FRAMES",
                                                   "GTA4_MAC_SLEEVE", "GTA4_MAC_ROAM_MINUTES",
                                                   "GTA4_MAC_CLEARING", "GTA4_MAC_NIGHT_CLOCK")),
                  "choose street options on the command line")
    if watch is not None:
        city_mods.watch_name(watch)
        bench.require(city and layer and " T ___wrap_"+IMG_MEMBER+"\n" in symbols,
                      "select a city scene and a layer with a member-aware --mods build")
    if layer:
        bench.require(street and not any((paths["game"]/name).exists() for name in ("update", "plugins")),
                      "use an isolated IV street copy without overlays")
    changes = (city_mode != (3 if drill == "sign" else 0)) if city else (
        mode != "stock" or dodge or same_sample or left_only or guard_motion or sleeve)
    if drill == "dukes" and city_mode in (1,4,8,16):
        changes = display_glass  # same loose brick or recorded input in the controls
    pack = city_mods.layer_inputs(layer, mod_pack, changes or clearing == "fade")
    bench.require(not ff_emissive or (city and pack and pack["tier"] == "shaders" and
                  " T _gta4_ff_emissive_depth\n" in symbols),
                  "use an --ff-emissive lift with a FusionFix street and its shaders")
    bench.require(not ff_meter or (drill in ("parked", "avenue") and pack and pack["tier"] == "shaders" and
                  " T _gta4_ff_meter_view\n" in symbols),
                  "use --ff-meter on a FusionFix avenue or parked visit with its shaders")
    if pack:
        bench.require(" T ___wrap_"+IMG_LIST+"\n" in symbols, "build --duel --city --mods")
        bench.require(pack.get("effect") not in city_mods.RAIN_EFFECTS or drill in WET_STREETS,
                      "the rain comparison needs a wet street")
    bench.require((" T _ff_start\n" in symbols) == bool(pack and pack["tier"] == "shaders"),
                  "shader pack and --ff512 host must be selected together")
    bench.require(not (scene_clock or high_shadows) or (city and pack and pack["tier"] == "shaders"),
                  "select a city scene with an FF shader pack")
    hour = 17 if sunset else 21 if drill in WET_STREETS else 14
    settings = dict(scene_hour=hour if scene_clock else None, high_shadows=high_shadows)
    if drill in WET_STREETS and pack and pack["tier"] == "shaders":
        bench.require(not city_mode & 16, "extended wet pass and ripples are only verified on IV shaders")
    table = guard.generate(roster.loose(paths["game"]), mode) if mode != "stock" else None
    recipe = bench.stage(paths,out,"getup","A")
    if table is not None:
        with (out/"motion-guard.csv").open("xb") as f:
            f.write(table)
    inputs = bench.signature(paths,recipe,None,size)
    inputs.update(mode=mode,dodge=dodge,same_sample=same_sample,drill=drill)
    inputs.update(street=street, opponent=opponent, wave=wave, left_only=left_only)
    if street_detail:
        inputs["street_detail"] = street_detail
    if clearing:
        inputs["clearing"] = clearing
    if night_clock:
        inputs["night_clock"] = True
    inputs.update(hold_lock=hold_lock, guard_motion=guard_motion, run_in=run_in)
    if layer:
        inputs.update(layer=layer, pack=pack)
    if city:
        inputs["city_mode"] = city_mode
        if drill == "puddle":
            inputs["foot_frames"] = foot_frames
        if drill == "dukes":
            inputs["display_glass"] = display_glass
            if display_glass:
                inputs["glass_initial"] = dict(min_damage_force=100, damage_health=100)
        inputs["sunset"] = sunset
        inputs["hands_on"] = hands_on
        if ff_emissive:
            inputs["ff_emissive"] = True
        if ff_meter:
            inputs["ff_meter"] = True
        if block_drive:
            inputs["block_drive"] = block_drive
        if roam_minutes:
            inputs["roam_minutes"] = roam_minutes
        inputs.update(settings)
    if arm_frames:
        inputs["arm_frames"] = True
    if sleeve:
        inputs["sleeve"] = True
    if watch:
        inputs["member"] = watch
    if same_sample:
        inputs["reply_timing"] = "adaptive" if adaptive else "initial"
    meta = dict(status="started", inputs=inputs)
    bench.write(out/"duel.json", meta)
    environment = {"GTA4_MAC_DUEL": mode, "GTA4_MAC_DUEL_INPUT": "play" if hands_on else drill}
    if pack:
        environment["GTA4_MAC_MODS"] = str(mod_pack.resolve())
    if watch:
        environment["FOLD_MOD_WATCH"] = watch
        if drill == "stride" and watch.lower().endswith(".wft"):
            environment["GTA4_MAC_WATCH_PROP"] = f"{model_id(watch[:-4]):08x}"
    if sunset:
        environment["GTA4_MAC_SUNSET"] = "1"
    if high_shadows:
        environment["GTA4_MAC_FF_HIGH_SHADOWS"] = "1"
    if scene_clock:
        environment["GTA4_MAC_FF_SCENE_CLOCK"] = "1"
    if ff_emissive:
        environment["GTA4_MAC_FF_EMISSIVE"] = "1"
    if ff_meter:
        environment["GTA4_MAC_FF_METER"] = "1"
    if block_drive:
        environment["GTA4_MAC_BLOCK_DRIVE"] = block_drive
    if arm_frames:
        environment["GTA4_MAC_ARM_FRAMES"] = "1"
    if sleeve:
        environment["GTA4_MAC_SLEEVE"] = "1"
    if roam_minutes:
        environment["GTA4_MAC_ROAM_MINUTES"] = str(roam_minutes)
    if clearing:
        environment["GTA4_MAC_CLEARING"] = clearing
    if night_clock:
        environment["GTA4_MAC_NIGHT_CLOCK"] = "1"
    if foot_frames:
        environment["GTA4_MAC_FOOT_TRACE"] = "1"
    if display_glass:
        environment["GTA4_MAC_DISPLAY_GLASS"] = "1"
    environment["GTA4_MAC_DUEL_OPPONENT"] = opponent
    if hold_lock:
        environment["GTA4_MAC_HOLD_LOCK"] = "1"
    if guard_motion:
        environment["GTA4_MAC_GUARD_MOTION"] = str(guard_motion)
    if run_in:
        environment["GTA4_MAC_RUN_IN"] = "1"
    if city:
        environment.update(GTA4_MAC_CITY=drill, GTA4_MAC_CITY_MODE=str(city_mode))
    if street:
        environment["GTA4_MAC_STREET"] = street
    if street_detail:
        environment["GTA4_MAC_STREET_DETAIL"] = street_detail
    if wave:
        environment["GTA4_MAC_WAVE"] = "1"
    if left_only:
        environment["GTA4_MAC_LEFT_ONLY"] = "1"
    if same_sample:
        environment["GTA4_MAC_REPLY_TIMING"] = inputs["reply_timing"]
    before = {key: os.environ.get(key) for key in environment}
    try:
        os.environ.update(environment)
        if drill == "play" or hands_on:
            result = player_preview(paths,out,size,street,opponent,guard_motion,
                                    city=drill if city else None, mode=city_mode, sunset=sunset, run_in=run_in,
                                    display_glass=display_glass, sleeve=sleeve, roam_minutes=roam_minutes,
                                    ff_emissive=ff_emissive, ff_meter=ff_meter, clearing=clearing,
                                    night_clock=night_clock)
            if layer and result["status"] == "played":
                log = (out/"main.log").read_text(errors="replace")
                meta["opened"] = city_mods.receipt(log, pack, size=size, **settings)
                meta["materials"] = street_preferences(iv_trial.parse(log.splitlines()), street_detail)
            meta.update(result)
            return result
        bench.record(paths,out,size,325,False)
        frames = bench.recorded_frames(out, inputs["size"])
        log = (out/"main.log").read_text(errors="replace")
        if layer:
            meta["opened"] = city_mods.receipt(log, pack, size=size, **settings)
        if watch:
            meta["member"] = city_mods.selection(log, watch)
        events = iv_trial.parse(log.splitlines())
        if layer:
            meta["materials"] = street_preferences(events, street_detail)
        if city:
            summary = city_result(events, street, drill, city_mode, sunset=sunset,
                                  display_glass=display_glass, ff_emissive=ff_emissive, ff_meter=ff_meter,
                                  block_drive=block_drive, clearing=clearing, night_clock=night_clock)
            if "GTA4_MAC_WATCH_PROP" in environment:
                summary["placements"] = street_props(events, watch)
            if drill == "puddle":
                if not foot_frames:
                    bench.require(not events.get("foot_capture") and not events.get("ripple_pixels")
                                  and not any(out.glob("fold-traces/*/*.bin")), "unexpected diagnostic in walk")
                elif city_mode and pack and pack["tier"] == "shaders":
                    from ripple_pixels import mac_step
                    summary["water_pixels"] = mac_step(out, events, log)
                else:
                    bench.require(len(events["foot_capture"]) == 1 and not events.get("ripple_pixels")
                                  and len(list(out.glob("fold-traces/*/*.bin"))) == 3, "missing step control")
            first = int(events["city_start"][0]["host_frame"])
            last = int(events["city_end"][0]["host_frame"])
        else:
            summary = summarize(events, *guard.options(mode), contact=slip_commands(mode))
            check_view(events, street, opponent, hold_lock, guard_motion, sleeve=sleeve)
            if sleeve:
                summary["sleeve_repairs"] = len(events.get("duel_sleeve", []))
            if drill in ("exchange","read-left","read-chain"):
                summary["watch"] = exchange_watch(events, hold_lock)
            if arm_frames:
                summary["arm_frames"] = len({r["host_frame"] for r in events.get("duel_arm", [])})
            else:
                bench.require(not events.get("duel_arm"), "unexpected arm recording")
            if guard_motion:
                summary["guard_palettes"] = int(events["duel_guard"][-1]["applied"])
            if guard_motion & EDGES:
                summary["trade_blends"] = sum(r["changed"] == "1" for r in events.get("duel_trade", []))
            first, last = (int(events["duel"][i]["host_frame"]) for i in (0,-1))
        if wave:
            bench.require((out/"scene.wav").is_file() and (out/"scene.wav").stat().st_size > 192000,
                          "missing game mix")
        if drill in ("release", "release-y"):
            summary["release_sample"] = release_sample(events, drill)
        if same_sample:
            summary["reply_grants"] = events["duel_reply"]
            bench.require(all(r.get("adaptive", "0") == str(int(adaptive)) for r in events["duel_reply"]),
                          "wrong live reply timing")
        captured = [r[0] for r in frames if first <= r[0] <= last]
        bench.require(first <= last and captured == list(range(first,last+1)), "incomplete street recording")
        meta.update(status="recorded", frames=len(frames), observed=summary)
        return summary
    except KeyboardInterrupt:
        meta.update(status="cancelled")
        raise
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, IndexError, subprocess.SubprocessError) as e:
        meta.update(status="failed", reason=str(e))
        raise
    finally:
        for key, value in before.items():
            if value is None:
                os.environ.pop(key,None)
            else:
                os.environ[key] = value
        bench.write(out/"duel.json", meta)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", type=Path, default=bench.CONFIG)
    p.add_argument("--host", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--layer", choices=city_mods.LAYERS, help="content and gameplay comparison")
    p.add_argument("--mod-pack", type=Path, help="verified city_mods.py pack for Enhanced or Remake")
    p.add_argument("--watch-member", help="observe one CE archive member at both ends of a city take")
    p.add_argument("--sunset", action="store_true", help="sunny 17:49 control for a dry street")
    p.add_argument("--scene-clock", action="store_true", help="use CE forced time for FF weather too")
    p.add_argument("--night-clock", action="store_true", help="start IV's live street clock at 21:49 before fade-in")
    p.add_argument("--clearing", choices=("stock","fade"),
                   help="let the 21:49 rain end on IV's clock, standing still unless playing manually")
    p.add_argument("--ff-emissive", action="store_true", help="use FF's emissive depth rule during the street")
    p.add_argument("--ff-meter", action="store_true", help="measure the new view twice during the initial FF fade")
    p.add_argument("--block-drive", choices=("wait","lights","cabin"),
                   help="wait for a second acceleration. Lights holds pad X twice, cabin also tries keyboard X at ignition")
    p.add_argument("--foot-frames", action="store_true", help="capture the first valid puddle step, may stall")
    p.add_argument("--arm-frames", action="store_true", help="trace NPC arms during contact and low-health exits, may stall")
    p.add_argument("--sleeve", action="store_true", help="repair a bilateral arm draw reset on the street opponent")
    p.add_argument("--display-glass", action="store_true",
                   help="try IV shop-window strength on two upper panels in a private Dukes brick scene")
    p.add_argument("--high-shadows", action="store_true", help="request and verify CE Very High shadows")
    p.add_argument("--hands-on", action="store_true", help="control the player for a minute in a city scene")
    p.add_argument("--roam-minutes", type=int, choices=(1,5,15), default=0,
                   help="walk or drive with live traffic on a playable avenue")
    p.add_argument("--guard", action="store_true")
    p.add_argument("--after-block", action="store_true", help="enable player replies in the action table")
    p.add_argument("--profile", choices=["stock", *guard.TABLES, *guard.SLIP_HOOK],
                   help="one table, replaces --guard/--after-block")
    p.add_argument("--input", choices=("early", "close", "counter", "read", "read-jab", "read-chain", "read-left",
                                       "read-right", "reply", "release", "release-y", "feint", "exchange",
                                       "play", *CITY_LIMITS), default="close", help="play gives control to the player in a visible window")
    p.add_argument("--city-mode", type=int, help="stride bits 1 stop, 2 curb, 4 turn, 8 breathing, 16 arms. "
                   "Sign 0 off, 1 fixed, 2 mounted, 3 free, 4 miss. Rain bits 1 gust, 2 spray, 4 wake, "
                   "8 look, 16 IV wet reflections and contact ripples, 32 tyre plume, 64 early look with 8, "
                   "128 shift more spray to trailing wheels with 32. "
                   "Shelter 0 original, 1 roof drips. Dukes bits 1 loose brick with --hands-on, 2 roof drips, "
                   "or a recorded IV collision test (4 slow, 8 fast, 16 controller replay). "
                   "Crossing 0 original, 15 rain plus gait and contact melee, 47 with larger spray. "
                   "All use a free sign. Avenue with live traffic and no staged actors: 0 original, "
                   "7 enhanced, 39 with larger spray. "
                   "Puddle 0 original, 1 foot rings, 2 stronger rings, recorded or hands-on. "
                   "Hydrant 0 original, 1 gait on foot. Across shifts the driver away from the pipe.")
    p.add_argument("--street", choices=("along", "across"), help="IV camera and normal targeting")
    p.add_argument("--street-height", type=int, choices=STREET_HEIGHTS,
                   help="native 16:9 rendering for --street, default 960 x 540")
    p.add_argument("--street-detail", choices=STREET_DETAIL,
                   help="request High textures, 16x filtering or both for one street visit")
    p.add_argument("--opponent", choices=OPPONENTS, default="factory")
    p.add_argument("--wave", action="store_true", help="save the game's OpenAL mix in the private take")
    p.add_argument("--left-only", action="store_true", help="keep stock physics for the right KO B")
    p.add_argument("--hold-lock", action="store_true", help="keep the scripted LT down during the fall")
    p.add_argument("--run-in", action="store_true", help="start a playable duel 5.2 metres apart")
    p.add_argument("--guard-motion", type=int, choices=range(256), default=0, metavar="0..255",
                   help="recoil (1), dodge (2), approach (4), jab (8), mutual hits (16), "
                        "interruptions (32), first hit or shove (64), hook to uppercut (128) or their sum")
    p.add_argument("--adaptive", action="store_true", help="use recent intervals in the Mac reply trial")
    args = p.parse_args()
    try:
        observed = run(json.loads(args.config.read_text()), args.host, args.out,
                       args.guard, args.input, args.after_block, args.profile, adaptive=args.adaptive,
                       street=args.street, street_height=args.street_height, street_detail=args.street_detail,
                       opponent=args.opponent, clearing=args.clearing, night_clock=args.night_clock,
                       wave=args.wave, left_only=args.left_only,
                       city_mode=args.city_mode, hold_lock=args.hold_lock, guard_motion=args.guard_motion,
                       layer=args.layer, mod_pack=args.mod_pack, watch=args.watch_member, sunset=args.sunset,
                       hands_on=args.hands_on, run_in=args.run_in, scene_clock=args.scene_clock,
                       high_shadows=args.high_shadows, foot_frames=args.foot_frames, display_glass=args.display_glass,
                       ff_emissive=args.ff_emissive, ff_meter=args.ff_meter, block_drive=args.block_drive,
                       arm_frames=args.arm_frames, sleeve=args.sleeve, roam_minutes=args.roam_minutes)
        print(json.dumps(observed, indent=2))
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, IndexError, subprocess.SubprocessError) as error:
        p.error(str(error))
