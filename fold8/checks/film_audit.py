"""Audit two continuous 953 weather cuts and their six source backbuffers.

The game checks camera, clock and weather at each pass953_view. The anchors
identify Presents, not exact frames of an independently encoded video.
"""
import csv
import math
from pathlib import Path

import iv_trial
from iv_trial import number
import pass953_inspect as pilot
from pass953_inspect import regular, require
from weather_audit import MODES, WIND, verify_files, verify_log


def series(events, name, start, end):
    rows = [r for r in events[name] if start < r["ms"] < end]
    times = [start, *(r["ms"] for r in rows), end]
    # The hooks log at most every 125 ms. Allow a slow frame at a P6 readback.
    require(rows and all(0 < b-a <= 220 for a, b in zip(times, times[1:])),
            f"missing or out-of-order {name} series")
    return rows


def expected_rain(t, enabled):
    # First pulse of rain_gusts.h, evaluated independently from the C trace.
    x, y, z = WIND
    if not enabled or t <= 768 or t >= 4864:
        return x, y
    u = (t-768)/1792 if t <= 2560 else (4864-t)/2304
    speed = math.hypot(x, y)
    gain = min(-.17*z, -.55*z-speed) * u*u*(3-2*u)/speed
    along = math.sqrt(1-.3**2)
    return x + gain*(along*x+.3*y), y + gain*(along*y-.3*x)


def gust_gain(t, enabled):
    if not enabled or t <= 768 or t >= 4864:
        return 0
    u = (t-768)/1792 if t <= 2560 else (4864-t)/2304
    return u*u*(3-2*u)


def spatial_rain(rows, stage, start, anchors):
    profile = rows[0].get("profile", "1")
    require(profile in ("1", "2") and all(r.get("profile", "1") == profile for r in rows),
            "unknown rain profile")
    scale, x, y = (256, 46, 32) if profile == "2" else (512, 22, 14)
    for r in rows:
        t = r["ms"] - start
        gain = gust_gain(t, stage == 7)
        spacing = scale if gain else 0
        require(r["stage"] == str(stage) and int(r["phase_ms"]) == t and
                tuple(number(r[k]) for k in "xyz") == WIND and
                (number(r["out_x"]), number(r["out_y"])) == WIND[:2] and
                int(r["tech"]) == (4 if gain else 0) and
                number(r["spacing"]) == number(r["spacing_y"]) == spacing and
                abs(number(r["power"])-x*gain) < .00003 and
                abs(number(r["power_y"])-y*gain) < .00003 and number(r["power_z"]) == 0,
                "wrong gust technique, clock, spacing, amplitude or base velocity")
    peak = max(rows, key=lambda r: number(r["power"]))
    for a in anchors:
        near = min(rows, key=lambda r: abs(r["ms"]-start-a["elapsed_ms"]))
        a.update(sample_ms=near["ms"]-start, delta_xy=0, power=number(near["power"]))
    return dict(samples=len(rows), profile=profile, peak_delta_xy=0, peak_power=number(peak["power"]),
                peak_ms=peak["ms"]-start if stage == 7 else None)


def rain(events, stage, start, end, anchors):
    rows = series(events, "fixed_rain", start, end)
    require(not any(start < r["ms"] < end for r in events["rain"]), "unfixed rain during film")
    if any("tech" in r for r in rows):
        require(all("tech" in r for r in rows), "incomplete spatial rain log")
        return spatial_rain(rows, stage, start, anchors)
    def delta(r):
        return math.dist([number(r[k]) for k in ("out_x", "out_y")], WIND[:2])
    for r in rows:
        t = r["ms"]-start
        xy = [number(r[k]) for k in ("out_x", "out_y")]
        expected = expected_rain(t, stage == 7)
        require(r["stage"] == str(stage) and int(r["phase_ms"]) == t and
                tuple(number(r[k]) for k in "xyz") == WIND and
                (tuple(xy) == expected if expected == WIND[:2] else math.dist(xy, expected) < .00002),
                "wrong rain input, clock or gust")
    peak = max(rows, key=delta)
    for a in anchors:
        near = min(rows, key=lambda r: abs(r["ms"]-start-a["elapsed_ms"]))
        a.update(sample_ms=near["ms"]-start, delta_xy=round(delta(near), 6))
    return dict(samples=len(rows), peak_delta_xy=round(delta(peak), 6),
                peak_ms=peak["ms"]-start if stage == 7 else None)


def drying(events, stage, start, end, anchors):
    levels = series(events, "reflection", start, end)
    lights = series(events, "wetpass", start, end)
    for r in levels + lights:
        require(r["mission"] == "0" and number(r["wet"]) == 0 and number(r["original"]) == 0,
                "invalid drying input")
    for r in levels:
        y = number(r["result"])
        require(number(r["strength"]) == .5 and 0 <= y <= .5 and (y > 0) == (stage == 7),
                "invalid reflection")
    for r in lights:
        require(r["resources"] == "1" and r["pc"] in ("01463580", "0146359B") and
                r["result"] == str(stage % 2),
                "wrong wet lighting pass")
    curve = [number(r["result"]) for r in levels]
    model = {}
    if stage == 7:
        # The two reservoirs are not necessarily saturated at the cut. Fit
        # only their initial levels, then test every intervening observation.
        times = [r["ms"]-start for r in levels]
        fast = [2**(-t/5000) for t in times]
        slow = [2**(-t/14000) for t in times]
        det = fast[0]*slow[-1] - fast[-1]*slow[0]
        film = (curve[0]*slow[-1] - curve[-1]*slow[0])/det
        retained = (curve[-1]*fast[0] - curve[0]*fast[-1])/det
        error = max(abs(film*x + retained*y - z) for x, y, z in zip(fast, slow, curve))
        require(0 < film <= .25001 and 0 < retained <= .25001 and error < .00002 and
                all(a > b for a, b in zip(curve, curve[1:])), "unexpected drying curve")
        model = dict(fitted_film=round(4*film, 6), fitted_retained=round(4*retained, 6),
                     max_residual=round(error, 9))
    for a in anchors:
        near = min(levels, key=lambda r: abs(r["ms"]-start-a["elapsed_ms"]))
        a.update(sample_ms=near["ms"]-start, reflection=number(near["result"]))
    return dict(samples=len(levels), light_samples=len(lights), first_reflection=curve[0], last=curve[-1], **model)


def phases(events, arm, done, count):
    iv_trial.startup(events, arm)
    dry = arm == "drying"
    order, duration, settle, offsets = (((7, 6), 14000, 8400, (250, 3500, 11800)) if dry else
                                        ((6, 7), 6600, 1200, (250, 2500, 5700)))
    after, = events["after"]
    cuts, ends, frames = events["film_cut"], events["film_end"], events["film_frame"]
    require(after["actors"] == "0" and after["dry"] == str(int(dry)) and after["ms"] == done["game_ms"]
            and len(cuts) == len(ends) == 2 and len(frames) == 6, "incomplete weather film")
    if dry:
        begin, = events["dry_start"]
        finish, = events["dry_end"]
        require(not events["fixed_rain"] and begin == {k: cuts[0][k] for k in ("ms", "wet")}
                and finish["ms"] == ends[-1]["ms"] and number(finish["wet"]) == 0
                and begin["ms"] < int(finish["crossed"]) <= begin["ms"]+500, "wrong rain to clear cut")
    else:
        require(not events["dry_start"] and not events["dry_end"], "unexpected drying")
    previous, first, result = after["ms"], done["frame"], []
    for i, stage in enumerate(order):
        cut, stop = cuts[i], ends[i]
        start, end = cut["ms"], stop["ms"]
        require(cut["stage"] == str(stage) and cut["dry"] == after["dry"] and
                settle <= start-previous < settle+2000 and duration <= end-start < duration+350 and
                .9 <= number(cut["wet"]) <= 1 and (number(stop["wet"]) == 0 if dry else
                .9 <= number(stop["wet"]) <= 1), "wrong film cut, duration or wetness")
        anchors = []
        for j, target in enumerate(offsets):
            slot = 3*i+j
            f = frames[slot]
            t = f["ms"]-start
            wet = number(f["wet"])
            require(f["slot"] == str(slot) and target <= t < target+350 and first < int(f["first"]) <= count
                    and 0 <= wet <= 1 and (wet == 0 if dry else wet >= .9), "invalid film anchor")
            first = int(f["first"])
            anchors.append(dict(slot=slot, first=first, elapsed_ms=t, wet=wet))
        samples = (drying if dry else rain)(events, stage, start, end, anchors)
        result.append(dict(stage=stage, enabled=stage % 2, start_ms=start, end_ms=end,
                           anchors=anchors, **samples))
        previous = end
    require(len({r.get("profile") for r in result}) == 1, "mismatched rain revisions")
    return result


def audit(take: Path, arm: str) -> dict:
    require(arm in MODES, "unknown weather film")
    try:
        capture = pilot.inspect(take)["captured_frames"]
        _, _, done, _, _ = pilot.scene(take)
        times = verify_files(take, capture, burst=1)
        run = regular(take / "id", 32).read_text().strip()
        require(run.isdecimal() and 0 < int(run) < times[0], "invalid trace id")
        lines = regular(take / "run.log").read_text(errors="replace").splitlines()
        cuts = phases(iv_trial.parse(lines), arm, done, len(times))
        expected = []
        for cut in cuts:
            expected.append("film_cut")
            for a in cut["anchors"]:
                expected.extend(["film_frame", (a["first"], f"shot-{a['slot']}-0.p6")])
            expected.append("film_end")
        verify_log(lines, run, capture, expected)
        return dict(arm=arm, camera="pass953_view", photos=6,
                    order="BA" if arm == "drying" else "AB", phases=cuts)
    except (OSError, KeyError, IndexError, csv.Error) as exc:
        raise ValueError(f"incomplete weather film: {exc}") from exc
