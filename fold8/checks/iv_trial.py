"""Audit the requested feature against actual startup and CE observations in a 953 run."""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import re

import pass953_inspect as pilot
from pass953_inspect import require

ARMS = ("stock", "gusts", "drying", "ripples", "getup")


def parse(lines):
    events = defaultdict(list)
    for line in lines:
        match = re.search(r"\bIvTrial\s*:\s+(.*)", line)
        if not match:
            continue
        name, *fields = match[1].split()
        event = {}
        for token in fields:
            k, v = token.split("=", 1)
            require(k not in event and v, "bad diagnostic field")
            event[k] = v
        if "ms" in event:
            event["ms"] = int(event["ms"])
        events[name.removeprefix("event=")].append(event)
    return events


def startup(events, arm):
    weather, = events["weather"]
    ripple, = events["ripple_start"]
    motion, = events["getup_start"]
    actual = [weather["gusts"], weather["reflections"], ripple["enabled"], motion["enabled"]]
    require(arm in ARMS and actual == [str(int(a == arm)) for a in ARMS[1:]],
            "actual startup differs from requested arm")


def number(x):
    v = float(x)
    require(math.isfinite(v), "non-finite sample")
    return v


def summarize(events, arm, first, last, expected_wet):
    startup(events, arm)

    def within(name, start, end):
        return [r for r in events[name] if start <= r["ms"] <= end]

    speeds = []
    rain = within("rain", first, last)
    for r in rain:
        require(r["mission"] == "0" and number(r["z"]) == number(r["out_z"]), "wrong rain Z or mission")
        delta = math.hypot(number(r["out_x"]) - number(r["x"]), number(r["out_y"]) - number(r["y"]))
        require(arm == "gusts" or delta == 0, "unexpected rain change")
        speeds.append(delta)
    report = dict(arm=arm, rain_samples=len(speeds), rain_xy_changed=sum(s>0 for s in speeds),
                  rain_peak_delta=round(max(speeds), 6) if speeds else None,
                  rain_z=sorted({number(r["z"]) for r in rain}))

    contacts = within("ripple_contact", first, last)
    wheels = [r for r in contacts if r["wheel"] == "1"]
    require(len(wheels) == expected_wet, "wheel counter and log disagree")
    end = last
    if events["after"]:
        after, = events["after"]
        require(after["ms"] == last, "wrong playback end")
        if after["actors"] == "1":
            walk, = events["walk"]
            fall, = events["fall"]
            recovered, = events["recovered"]
            end = recovered["ms"]
            require(last < walk["ms"] < fall["ms"] < end and fall["accepted"] == "1",
                    "incomplete fall sequence")
            actors = within("actor", fall["ms"], end)
            choices = within("getup", fall["ms"], end)
            require(all(r.get("enabled", str(int(arm == "getup"))) == str(int(arm == "getup"))
                        for r in choices), "different selector setting")
            require(arm == "getup" or not any("final" in r or "sweep" in r for r in choices),
                    "unexpected alternative test")
            report["motion"] = dict(
                down_samples=sum(r["ragdoll"] == "1" for r in actors),
                rising_samples=sum(r["rising"] == "1" for r in actors),
                control_at_last_sample=bool(actors and actors[-1]["control"] == "1"),
                stock=[r["stock"] for r in choices if "stock" in r],
                final=[r["final"] for r in choices if "final" in r],
                tests=[r for r in choices if not ("stock" in r or "final" in r)])
            raw = within("step_raw", walk["ms"], end)
            steps = [r for r in raw if r["player"] == "1"]
            report["step_materials"] = Counter(r["material"] for r in steps)
            report["walk_materials"] = Counter(r["material"] for r in steps if r["ms"] < fall["ms"])
            report["player_water_steps"] = sum(r["water"] == "1" for r in steps)
            report["road"] = within("road", walk["ms"], end)
        if events.get("transition_start"):
            require(arm == "stock" and after["dry"] == "1" and after["actors"] == "0" and
                    not any(events.get(k) for k in ("dry_start", "dry_end", "film_cut", "switch", "fixed_rain")),
                    "natural transition must be stock")
        elif after["dry"] == "1":
            begin, = events["dry_start"]
            finish, = events["dry_end"]
            require(end <= begin["ms"] < finish["ms"], "out-of-order drying")
            reflections = within("reflection", begin["ms"], finish["ms"])
            passes = within("wetpass", begin["ms"], finish["ms"])
            changed = 0
            held = []
            for r in reflections + passes:
                require(r["mission"] == "0", "mission during drying")
                if number(r["original"]) == number(r["result"]):
                    continue
                require(arm == "drying", "unexpected change in stock lighting")
                if "resources" in r:
                    require(r["resources"] == "1" and r["result"] == "1" and number(r["wet"]) <= .1,
                            "unjustified wet pass")
                    held.append(r["ms"]-begin["ms"])
                else:
                    changed += 1
            crossed = int(finish["crossed"])
            require(not crossed or begin["ms"] <= crossed <= finish["ms"], "bad threshold time")
            levels = []
            for target in (1000, 5000, 15000, 30000, 60000):
                if not reflections:
                    break
                sample = min(reflections, key=lambda row: abs(row["ms"]-begin["ms"]-target))
                elapsed = sample["ms"]-begin["ms"]
                if abs(elapsed-target) <= 150:
                    levels.append(dict(elapsed_ms=elapsed, wet=number(sample["wet"]),
                                       original=number(sample["original"]), result=number(sample["result"])))
            report["drying"] = dict(start_wet=number(begin["wet"]), end_wet=number(finish["wet"]),
                                    first_poll_below_ms=crossed-begin["ms"] if crossed else None,
                                    samples=len(reflections), changed=changed, levels=levels,
                                    light_samples=len(passes), held=len(held),
                                    last_held_ms=max(held, default=None))

    feet = [r for r in within("ripple_contact", last, end) if r["wheel"] == "0"]
    for row in wheels + feet:
        require(arm == "ripples" or (row["active"] == "0" and row["result"] == "off"),
                "unexpected active contact")
    submitted = within("ripple_submit", first, end)
    require(not submitted or arm == "ripples", "unexpected ripple draw")
    for row in submitted:
        require(min(int(row["wheels"]), int(row["feet"])) >= 0
                and 0 < int(row["wheels"]) + int(row["feet"]) <= int(row["total"]) <= 48
                and int(row["vertices"]) == 6 * int(row["total"]), "inconsistent vertex count")
    if events["ripple_start"][0].get("steps_only") == "1":
        require(all(r["active"] == "0" and r["result"] == "off"
                    for r in events["ripple_contact"] if r["wheel"] == "1" or int(r["fx"], 16)) and
                all(r["wheels"] == "0" and r["feet"] == r["total"] for r in events["ripple_submit"]),
                "unexpected extra wave from stock particles")
        require(all(r["material"] in ("96", "97") and r["wheel"] == "0" and arm == "ripples"
                    for r in events["ripple_contact"] if r["active"] == "1"), "non-puddle ripple")
    report["water"] = dict(wheels=len({r["source"] for r in wheels}),
                           wheel_events=Counter(r["result"] for r in wheels),
                           nearby_steps=Counter(r["result"] for r in feet),
                           puddle_steps=sum(r["material"] in ("96", "97") for r in feet),
                           wheel_submits=sum(int(r["wheels"]) > 0 for r in submitted),
                           wheel_vertices=sum(6*int(r["wheels"]) for r in submitted),
                           submitted_vertices=sum(int(r["vertices"]) for r in submitted),
                           nearby_step_submits=sum(int(r["feet"]) > 0 for r in submitted),
                           skipped=len(within("ripple_skip", first, end)))
    return report


def audit(path, arm):
    report = pilot.inspect(path)
    start, _, done, _, _ = pilot.scene(path)
    log = pilot.regular(path / "run.log").read_text(errors="replace")
    require("STOP_COMPLETE Stopped cleanly" in log, "clean stop missing")
    events = parse(log.splitlines())
    result = summarize(events, arm, start["game_ms"], done["game_ms"], done["wet"])
    if result["rain_samples"]:
        # Paired inputs and outputs on the same CE call. Other takes can have different wind.
        t = report["capture"]["game_ms"]
        row = min((r for r in events["rain"] if start["game_ms"] <= r["ms"] <= done["game_ms"]),
                  key=lambda r: abs(r["ms"]-t))
        result["rain_near_capture"] = dict(offset_ms=row["ms"]-t,
                                           xy=[number(row[k]) for k in ("x", "y")],
                                           out_xy=[number(row[k]) for k in ("out_x", "out_y")])
    result.update(capture=report["capture"], frames=report["captured_frames"],
                  scope="diagnostic_observations_only")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("take", type=Path)
    parser.add_argument("--arm", required=True, choices=ARMS)
    args = parser.parse_args()
    try:
        print(json.dumps(audit(args.take, args.arm), indent=2, allow_nan=False))
    except (ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))
