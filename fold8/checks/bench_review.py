"""Offline shot planner and reader for the original 953 evidence, never a device controller."""
import hashlib
import json
from pathlib import Path
import re

import playground as pg

HERE = Path(__file__).resolve().parent
SHOTS = HERE.parent / "playground/shots.json"
EVIDENCE = HERE.parent / "evidence/iv-features-fold.json"

# This adapter understands only the 953 triplets captured BEFORE actors and drying.
# It cannot award a visual pass. New receipts need an event-to-frame link.
PAIRS = {
    "gusts": [("stock1", "gust1", "gusts")],
    "drying": [("stock1", "wet1", "drying")],
    "wheel": [("stock2", "ripple1", "ripples")],
    "step": [("stock2", "ripple1", "ripples")],
    "getup": [("stock2", "getup1", "getup"), ("stock3", "getup2", "getup")],
}
COMMON = ["event.clock_link", "view.project", "capture.pre_roll", "session.recovery"]
SERIES = ("A0", "A1", "B", "A2")
TOKEN = re.compile(r"[a-z][a-z0-9_.]{0,63}")


def digest(value):
    canonical = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


def validate(shot):
    pg.keys(shot, "title question mode search cue event match views window_ms marks_ms metric controls needs")
    for field in ("title", "question", "event", "metric"):
        pg.require(isinstance(shot[field], str) and shot[field].strip(), field)
    pg.require(shot["mode"] in ("live", "input") and isinstance(shot["cue"], str)
               and TOKEN.fullmatch(shot["cue"]), "unknown mode or bad cue")
    for field in ("search", "match", "views", "controls", "needs"):
        values = shot[field]
        pg.require(isinstance(values, list) and 1 <= len(values) <= 16 and
                   all(isinstance(s, str) and s.strip() for s in values) and
                   len(set(values)) == len(values), field)
    pg.require(len(shot["views"]) == 2, "need gameplay and detail views")
    pg.require(all(TOKEN.fullmatch(k) for k in shot["match"] + shot["needs"]), "bad observation")
    window, marks = shot["window_ms"], shot["marks_ms"]
    pg.require(isinstance(window, list) and len(window) == 2 and
               all(type(n) is int for n in window) and -10000 <= window[0] < 0 < window[1] <= 120000,
               "bad window")
    pg.require(isinstance(marks, list) and 3 <= len(marks) <= 32 and
               all(type(t) is int for t in marks) and marks == sorted(set(marks)) and
               window[0] <= marks[0] < 0 < marks[-1] <= window[1] and 0 in marks,
               "need ordered marks before, at and after cue")


def compile_shot(name, shot, catalog):
    validate(shot)
    marker = catalog["cases"][name]["marker"]
    recipe = dict(version=1, case=name, marker=marker, shot=shot,
                  required=sorted(set(COMMON + shot["needs"])),
                  series=[dict(arm=k, enabled=[marker] if k == "B" else []) for k in SERIES],
                  attempts_per_candidate=2)
    return dict(recipe, recipe_sha256=digest(recipe))


def route(recipe, events):
    """Model bounded search and qualification. Events are synthetic test inputs, not evidence."""
    if "restore_unknown" in events or "owner_changed" in events:
        return dict(action="recover")
    index = attempt = arm = 0
    scouting = True
    for event in events:
        if event in ("unavailable", "budget", "thermal"):
            return dict(action="defer")
        if scouting:
            if event == "miss":
                attempt += 1
                if attempt == recipe["attempts_per_candidate"]:
                    index += 1
                    attempt = 0
                if index == len(recipe["shot"]["search"]):
                    return dict(action="no_site")
            elif event == "found":
                scouting = False
            else:
                raise ValueError("expected search result")
        else:
            if event in ("miss", "input_drift", "obstructed", "incomplete"):
                # Never replace the B arm with the most convenient of multiple takes.
                return dict(action="reject_block", arm=SERIES[arm], reason=event)
            if event in ("invariant_failed", "no_effect"):
                pg.require(event != "no_effect" or SERIES[arm] == "B", "no effect only applies to B")
                return dict(action="record_failure", arm=SERIES[arm], reason=event,
                            verify_return=SERIES[arm] == "B")
            pg.require(event == SERIES[arm], "wrong arm order")
            arm += 1
            if arm == len(SERIES):
                return dict(action="analyse")
    if scouting:
        return dict(action="scout", candidate=index, attempt=attempt+1)
    return dict(action="record", candidate=index, arm=SERIES[arm])


def simulation(recipe):
    """Illustrate decisions with the same bounded policy used by the tests."""
    limit = recipe["attempts_per_candidate"]
    return {key: route(recipe, steps) for key, steps in {
        "start": [], "miss": ["miss"] * limit, "ready": ["found", "A0", "A1"],
        "drift": ["found", "A0", "input_drift"],
        "no_effect": ["found", "A0", "A1", "no_effect"],
        "restore": ["restore_unknown"]
    }.items()}


def legacy(name, a, b):
    """Report only observations supported by the archived schema."""
    reasons = []
    if name == "gusts":
        x, y = (r["rain_near_capture"] for r in (a, b))
        delta = [round(v-u, 3) for u, v in zip(x["xy"], y["xy"], strict=True)]
        if x["xy"] != y["xy"]:
            reasons.append("wind_mismatch")
        phases = [(r["capture"]["game_ms"] + r["rain_near_capture"]["offset_ms"]) % 65536
                  for r in (a, b)]
        if phases[0] != phases[1]:
            reasons.append("phase_mismatch")
        note = f"У метки исходный ветер различался на {delta} по XY. Фазы {phases[0]} и {phases[1]} мс."
    elif name == "drying":
        reasons.append("before_drying")
        note = (f'Есть {b["drying"]["samples"]} отсчётов отражения. Все три игровых снимка B '
                'сделаны при проезде, до перехода к ясной погоде.')
    elif name == "step":
        materials = [r["walk_materials"] for r in (a, b)]
        if any(not m for m in materials):
            reasons.append("missing_foot_log")
        elif any(not (m.get("96", 0) + m.get("97", 0)) for m in materials):
            reasons.append("missed_puddle")
        n = sum(sum(m.values()) for m in materials)
        hits = sum(m.get("96", 0) + m.get("97", 0) for m in materials)
        note = f"За время ходьбы в двух дублях зарегистрировано {n} шагов игрока. На материалах 96 и 97 — {hits}."
        reasons.append("before_walk")
    elif name == "wheel":
        frames = b["d3d9"]["frames"]
        pg.require([f["frame"] for f in frames] == b["frames"], "different draw frames")
        reasons.append("stunt_no_support")
        if not b["d3d9"]["pixel_visibility_checked"]:
            reasons.append("no_final_rgb")
        note = (f'Вызовов D3D9 с рябью в B — {sum(f["draws"] for f in frames)}. '
                'Машина скользит на боку. Участие выбранного колеса на опоре не установлено.')
    else:
        motion = b["motion"]
        if any(t.get("skip") == "guard" for t in motion["tests"]):
            reasons.append("selector_skipped")
            note = "Задача подъёма отсечена фильтром до проверки препятствия."
        elif any(t.get("standing") == t.get("sweep") == "1" and "clip" in t for t in motion["tests"]):
            reasons.append("clear_path")
            note = (f'Свободное место. Клип IV → итог с флажком — '
                    f'{"/".join(motion["stock"])} → {"/".join(motion["final"])}. Это контроль.')
        else:
            note = "Нет независимой пробы штатного пути до выбора альтернативы."
            reasons.append("missing_stock_probe")
    if name in ("gusts", "wheel"):
        pair = b["pair"]
        rows = pair["upper_half"]
        pg.require([row["frames"] for row in rows] == [list(p) for p in zip(a["frames"], b["frames"])],
                   "different pair frames")
        if any(r["p90_px"] is None or r["p90_px"] > pair["p90_limit_px"] for r in rows):
            reasons.append("background_drift")
    return dict(note=note, reasons=reasons + ["no_event_window"])


def review(catalog, selected=None):
    spec, archive = (json.loads(p.read_bytes(), object_pairs_hook=pg.unique) for p in (SHOTS, EVIDENCE))
    pg.require(type(spec["version"]) is int and spec["version"] == 1 and
               set(spec["scenes"]) == set(catalog["cases"]) == set(PAIRS) and
               catalog["order"] == list(SERIES),
               "review scene coverage")
    pg.require(archive["scene"] == "IV carrec953" and archive["scope"] == "diagnostic only",
               "use the 953 adapter only for its archive")
    pg.require(selected is None or selected in PAIRS, "unknown case")
    runs, scenes = archive["runs"], []
    for name, shot in spec["scenes"].items():
        if selected and name != selected:
            continue
        recipe = compile_shot(name, shot, catalog)
        comparisons = []
        for off, on, arm in PAIRS[name]:
            a, b = runs[off], runs[on]
            pg.require(a["arm"] == "stock" and b["arm"] == arm and
                       a["apk_sha256"] == b["apk_sha256"] and
                       all(r["restored"] is True and len(r["frames"]) == 3 for r in (a, b)),
                       "invalid 953 arms or recovery")
            comparisons.append(dict(a=off, b=on, **legacy(name, a, b)))
        scenes.append(dict(**recipe, archive=comparisons, simulation=simulation(recipe)))
    used = {c[k] for s in scenes for c in s["archive"] for k in ("a", "b")}
    return dict(scope="offline_design", device_execution=False, archive_sha256=digest(archive),
                recorded_on=archive["date_msk"], runs=len(used), frames=sum(len(runs[k]["frames"]) for k in used),
                prior_aborts=archive["aborted_before_launch"], scenes=scenes)


def gallery(report, path):
    pg.require(not path.resolve().is_relative_to(pg.ROOT), "write outside the clone")
    template = (HERE / "bench_review.html").read_text(encoding="utf-8")
    payload = json.dumps(report, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    with path.open("x", encoding="utf-8") as stream:
        stream.write(template.replace("/*REPORT*/", payload))
