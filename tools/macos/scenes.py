"""Stage an isolated CE scene, or audit Mac game events without touching a device."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "fold8/checks"))
import bench_review
import bench_run
import engine_bench
import film_audit
import frame_diff
import iv_ripple_draw
import iv_trial
import pass953_inspect
from pass953_inspect import regular, require
from scene_script import compile_scene

WALL = ROOT / "fold8/playground/wall-motion.json"
# The weather shots already alternate stock and enabled in the same process.
# Repeating their job is useful for measuring variation between stock cuts.
JOBS = {
    "gusts": ("rain-film", "rain-film"),
    "drying": ("road-film", "road-film"),
    "transition": ("road-film",),
    "wheel": ("wheel-base", "wheel-film"),
    "step": ("walk-base", "walk-film"),
    "getup": ("wall-off", "wall"),
}
WEATHER = ("gusts", "drying")
STOCK = ("wheel", "getup", "transition")


def plan(case, variant=None, wall=None, *, archive=False, full=False, stride=False):
    require(not stride or case == "step", "stride requires step")
    require(not full or case == "transition", "long cut requires transition")
    if variant is None:
        variant = "A" if case in STOCK else "B"
    require(case not in STOCK or variant == "A" or (archive and case != "transition"),
            "only stock A is available for this scene")
    require(case in JOBS and variant in ("A", "B"), "invalid visual scene or variant")
    require(wall is None or case == "getup", "only getup uses a wall shot list")
    job = JOBS[case][variant == "B"]
    _, arm, *options = bench_run.JOBS[job]
    if stride:
        options.append("stride")
    if case == "transition":
        arm = "stock"
        options.append("transition")
        if full:
            options.append("transition-long")
    scene = None
    if "wall" in options:
        scene = json.loads(regular(Path(wall or WALL), 4096).read_text())
        compile_scene(scene)
    markers = ["fold-watch", *("fold-pass953-"+x for x in options if x != "wall")]
    if arm != "stock":
        markers.append(engine_bench.CASES[case]["marker"])
    markers.append("fold-pass953")
    order = {"gusts": "AB", "drying": "BA"}.get(case, variant)
    shots = json.loads(bench_review.SHOTS.read_text())["scenes"]
    shot = [shots["drying"], f"stock-transition-{118 if full else 42}s"] if case == "transition" else shots[case]
    if stride:
        shot = [shot, "long-runup"]
    return dict(case=case, arm=arm, job=job, order=order, markers=markers, wall=scene,
                scope="mac_visual", recipe=bench_review.digest(shot))


def stage(case, out, variant=None, wall=None, *, full=False, stride=False):
    """Create one new marker directory. The caller copies its own profile afterwards."""
    recipe = plan(case, variant, wall, full=full, stride=stride)
    out = Path(out)
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    if recipe["wall"] is not None:
        (out/"fold-pass953-scene").write_text(compile_scene(recipe["wall"]), encoding="ascii")
    (out/"scene.json").write_text(json.dumps(recipe, indent=2, allow_nan=False)+"\n")
    for marker in recipe["markers"]:
        (out/marker).touch(mode=0o600, exist_ok=False)
    return recipe


def window(start, end):
    lo, hi = int(start["host_frame"]), int(end["host_frame"])
    require(0 < lo < hi and start["ms"] < end["ms"], "missing or reversed scene anchors")
    return dict(first=lo, last=hi, start_ms=start["ms"], end_ms=end["ms"])


def water(events, left, right, arm, foot, straight=False, *, free_walk=False):
    def within(kind):
        return [r for r in events[kind] if left["ms"] <= r["ms"] < right["ms"]]

    contacts = [r for r in within("ripple_contact") if r["wheel"] == str(int(not foot))]
    if foot:
        require(left["site"] == right["site"] and left["material"] in ("96", "97"),
                "wrong puddle site")
        if free_walk:
            require(right.get("manual") == "1" and right["crossed"] in ("0","1"),
                    "expected manual puddle walk")
        else:
            require("manual" not in right and right["crossed"] == "1"
                    and left["material"] == right["material"], "walk missed the selected puddle")
        contacts = [r for r in contacts if r["player"] == "1" and r["material"] in ("96", "97")]
    else:
        low, high = (2280, 3100) if straight else (5110, 5400)
        require(low <= int(right["play"]) < high, "missed the recorded segment")
        require(abs(right["ms"]-left["ms"]-int(right["play"])) <= 105, "recording clock drift")
        frames = events["track_frame"]
        targets = (650, 1600) if straight else (3750, 4310)
        require(len(frames) == len(targets) and all(
            f["slot"] == str(12+i) and target <= int(f["play"]) < target+300 and
            left["ms"] < f["ms"] < right["ms"] and
            abs(f["ms"]-left["ms"]-int(f["play"])) <= 105
            for i, (f, target) in enumerate(zip(frames, targets))
        ), "missing car camera anchors")
    draws = within("ripple_submit")
    kind, subject = ("player", "3") if foot else ("wheels", "1")
    require(all(int(r["active"]) == int(arm == "ripples") for r in contacts), "wrong contact setting")
    require(all(r["subject"] == subject and 0 < int(r[kind]) == int(r["total"]) <= 48
                and int(r["vertices"]) == 6*int(r["total"]) for r in draws),
            "other contacts in the selected draw")
    require(not draws or arm == "ripples", "unexpected water draw in stock run")
    created = [r for r in contacts if r["result"] == "created"]
    trigger = created if arm == "ripples" else contacts
    return dict(**window(left, right), site=left.get("site", "straight" if straight else "curve"), outcomes=Counter(r["result"] for r in contacts),
                submits=len(draws), cues=[int(r["host_frame"]) for r in trigger],
                observed=bool(trigger and (draws or arm == "stock")))


def wall_cuts(events, scene):
    poses, falls = events["pose"], events["fall"] + events["repeat"]
    require(len(poses) == len(falls) == len(scene["poses"]), "missing wall attempts")
    stop, = events["recovered"]
    results = []
    for i, (start, fall) in enumerate(zip(poses, falls)):
        end = poses[i+1] if i+1 < len(poses) else stop
        require(int(start["take"]) == i and fall["accepted"] == "1" and start["ms"] <= fall["ms"] < end["ms"],
                "unconfirmed fall")
        rows = [r for r in events["getup"] if fall["ms"] <= r["ms"] < end["ms"]]
        stock = [r["stock"] for r in rows if "stock" in r]
        final = [r["final"] for r in rows if "final" in r]
        changed = len(stock) == len(final) == 1 and stock != final
        blocked = any(r.get("sweep") == "0" or r.get("standing") == "0" for r in rows if "clip" in r)
        results.append(dict(**window(fall, end), take=i, stock=stock, final=final,
                            changed=changed, blocked=blocked, observed=bool(stock)))
    return results


def water_program(out):
    """FoldInputs samples identify the actual water shader, not its visibility."""
    frames = []
    for path in sorted(out.glob("fold-traces/*/*.bin")):
        for draw in frame_diff.draws(frame_diff.read(path)):
            call, states = draw.call, draw.states
            if call.op != "dev_draw_primitive" or call.args[1] != 5 or "state.shader" not in states:
                continue
            shader = states["state.shader"].args
            if shader[1:4] != iv_ripple_draw.VS or states["state.depth"].args[11:15] != (1, 3, 0, 240):
                continue
            require(shader[5:8] == iv_ripple_draw.PS,
                    f"{path.name}: water shader {shader[5:8]} differs from Fold")
            require(call.hr == 0 and states["state.vb0"].args[2] == 36 and
                    states["state.viewport"].args[11:15] == (1, 5, 6, 1),
                    f"{path.name}: incorrect water strip or blending")
            frames.append(int(path.stem))
    require(frames, "missing FoldInputs evidence for water shader")
    return dict(pixel_shader=iv_ripple_draw.PS, sampled_frames=sorted(set(frames)))


def rain_programs(out, events, phases):
    """Match both sampled particle passes to the original CE effect bytecode."""
    signatures = {(2436, 1118428949, 3852840181): 2, (2600, 1972229422, 3946130094): 3}
    traces = events["gust_trace"]
    require(len(traces) == len(phases) == 2 and not events["gust_fallback"], "missing gust traces or fallback")
    slots = []
    for phase, trace, expected in zip(phases, traces, (2, 3)):
        first = int(trace["first"])
        require(first == phase["anchors"][1]["first"] and
                2500 <= trace["ms"] - phase["start_ms"] < 2850, "off-peak rain trace")
        observed = []
        for n in range(first, first+3):
            path, = out.glob(f"fold-traces/*/{n}.bin")
            before = len(observed)
            for draw in frame_diff.draws(frame_diff.read(path)):
                shader = draw.states.get("state.shader")
                if shader and shader.args[5:8] in signatures:
                    require(draw.call.hr == 0, "failed particle draw")
                    observed.append(signatures[shader.args[5:8]])
            require(len(observed) == before + 1 and observed[-1] == expected,
                    f"expected one rain PS {expected} in frame {n}, got {observed[before:]}")
        slots.append(dict(first=first, pixel_slot=expected, draws=len(observed)))
    return slots


def clearing(events, start_ms, end_ms, fade):
    """Audit the shared avenue weather change, independently of pixel visibility."""
    clock = events.get("clearing", [])
    requests = events.get("clearing_request", [])
    require(len(requests) == 1 and
            20000 <= requests[0]["ms"]-start_ms == int(requests[0]["t"]) <= 23000,
            "expected one clearing request at the turn of the hour")
    require(end_ms-start_ms >= 148000 and clock and clock[0]["ms"] == start_ms and
            start_ms+147000 <= clock[-1]["ms"] <= start_ms+150000 and
            all(0 < b["ms"]-a["ms"] <= 1300 for a,b in zip(clock,clock[1:])),
            "incomplete clearing clock")
    wet = 1.
    for r in clock:
        elapsed = r["ms"]-start_ms
        h,m = int(r["hour"]),int(r["minute"])
        value,blend = map(iv_trial.number,(r["wet"],r["blend"]))
        expected = 1. if h == 21 else 1.-blend if h == 22 else 0.
        edge = r["ms"] == requests[0]["ms"] and h == 22 and m == 0 and value == 1.
        pair = (r["old"], r["next"])
        require(0 <= m < 60 and abs(((h-21)*60 + m-49)*2000-elapsed) <= 2300 and
                0 <= value <= wet+.00001 and 0 <= blend <= 1 and
                (abs(value-expected) < .001 or edge) and
                (h != 21 or pair == ("4","4")) and
                (h != 22 or pair == ("4","1") or (edge and pair == ("4","4"))),
                "unexpected clearing time or weather")
        wet = value
    require(wet == 0., "rain did not end")
    # Keep the older pass953 stock check strict. A clearing take may
    # change c72.y, but never the wet-pass decision or its dry endpoint.
    levels, lights = (film_audit.series(events, name, start_ms, start_ms+145000)
                      for name in ("reflection","wetpass"))
    require(all(r["mission"] == "0" and r["original"] == r["result"] for r in lights)
            and lights[0]["result"] == "1" and lights[-1]["result"] == "0" and
            all(iv_trial.number(r["wet"]) <= .1 for r in lights if r["result"] == "0"),
            "wet pass changed while clearing")
    gains = []
    for r in levels:
        wet, strength, old, new = map(iv_trial.number,(r[k] for k in ("wet","strength","original","result")))
        require(r["mission"] == "0" and 0 <= wet <= 1 and 0 < strength <= 1 and
                abs(old-wet*strength) < .00001 and old <= new <= strength and
                (old == new or (fade and .1 < wet < 1)), "unexpected clearing reflection")
        gains.append((new-old,r["ms"]-start_ms))
    peak, at = max(gains)
    require(bool(peak) == fade and iv_trial.number(levels[-1]["result"]) == 0.,
            "missing fade or residual reflection")
    off = next(r["ms"] for r in lights if r["result"] == "0")
    return dict(peak=round(peak,6), peak_ms=at if peak else None, off_ms=off-start_ms,
                reflections=len(levels), wet_passes=len(lights))


def transition(events, done, full=False):
    start, = events["transition_start"]
    end, = events["transition_end"]
    samples = events["transition_sample"]
    require(done["game_ms"] < start["ms"] and len(samples) == (118 if full else 42) and
            samples[-1]["ms"] == end["ms"] and samples[-1]["wet"] == end["wet"],
            "incomplete natural transition")
    level = iv_trial.number(start["wet"])
    require(.99 <= level <= 1, "transition did not start in rain")
    for i, row in enumerate(samples, 1):
        t = row["ms"] - start["ms"]
        wet, blend = map(iv_trial.number, (row["wet"], row["blend"]))
        hour = 22 if full else 21
        correct_time = (int(row["hour"]) == hour and row["minute"] == "59" if row["next"] == "4"
                        else int(row["hour"]) == hour+1 and 0 <= int(row["minute"]) < 60)
        require(correct_time and i*1000 <= t < i*1000+300 and int(row["elapsed"]) == t and
                row["old"] == "4" and row["next"] in ("4", "1") and 0 <= wet <= level + .00001 and
                0 <= blend <= 1 and abs(wet-(1 if row["next"] == "4" else 1-blend)) < .001,
                "unexpected clock or weather interpolation")
        level = wet
    require(0 < level < .95 and samples[-1]["next"] == "1", "weather stalled")
    levels, lights = (film_audit.series(events, name, start["ms"], end["ms"])
                      for name in ("reflection", "wetpass"))
    require(all(r["mission"] == "0" and r["original"] == r["result"] for r in levels + lights),
            "altered stock lighting")
    require(all(abs(iv_trial.number(r["result"]) - .5*iv_trial.number(r["wet"])) < .00001
                for r in levels), "unexpected stock reflection coefficient")
    off = [r for r in lights if r["result"] == "0"]
    if full:
        require(level < .1 and off and lights[0]["result"] == "1" and
                all(iv_trial.number(r["wet"]) <= .1 for r in off), "did not cross wet lighting cutoff")
    return dict(**window(start, end), variant="A", observed=True, wet_start=float(start["wet"]),
                wet_end=level, first_off_ms=off[0]["ms"]-start["ms"] if off else None,
                reflections=len(levels), wet_passes=len(lights))


def audit(out, log=None):
    """Validate the game trigger and its timeline. Video visibility is a separate check."""
    out = Path(out)
    recipe = json.loads(regular(out/"scene.json", 16384).read_text())
    case, arm = recipe["case"], recipe["arm"]
    full = "fold-pass953-transition-long" in recipe["markers"]
    stride = "fold-pass953-stride" in recipe["markers"]
    expected = plan(case, recipe["order"][0], archive=True, full=full, stride=stride)
    require(all(recipe[k] == v for k, v in expected.items() if k != "wall"), "wrong recipe for this build")
    if case == "getup":
        require(compile_scene(recipe["wall"]) == regular(out/"fold-pass953-scene", 99).read_text(), "wall mismatch")
    start, _, done, _, _ = pass953_inspect.scene(out)
    lines = regular(Path(log or out/"run.log")).read_text(errors="replace").splitlines()
    events = iv_trial.parse(lines)
    require(not events["log_error"], "invalid log record")
    checks = iv_trial.summarize(events, arm, start["game_ms"], done["game_ms"], done["wet"])
    if case == "transition":
        cuts = [transition(events, done, full)]
    elif case in WEATHER:
        # The existing event checker compares entire event dictionaries. Strip
        # only host instrumentation for this check, retaining the actual timeline.
        bare = defaultdict(list, {name: [{k: v for k, v in r.items() if k not in ("host_ms", "host_frame")}
                                          for r in rows] for name, rows in events.items()})
        limit = max(int(r["host_frame"]) for r in events["film_end"])
        checks["weather"] = film_audit.phases(bare, arm, done, limit)
        if case == "gusts" and "peak_power" in checks["weather"][0]:
            checks["rain_programs"] = rain_programs(out, events, checks["weather"])
        cuts = [dict(**window(a, b), variant="B" if a["stage"] == "7" else "A", observed=True)
                for a, b in zip(events["film_cut"], events["film_end"])]
    elif case == "step":
        if events["track_start"]:
            left, = events["track_start"]
            right, = events["track_end"]
            require(left["ms"] > done["game_ms"] and not events["track_skip"], "invalid car replay")
            stock_tyres = events["ripple_start"][0].get("steps_only") == "1"
            checks["straight"] = water(events, left, right, "stock" if stock_tyres else arm, False, straight=True)
        require(len(events["docks_walk"]) == len(events["docks_end"]) == 2, "incomplete puddle pair")
        cuts = [water(events, left, right, arm, True)
                for left, right in zip(events["docks_walk"], events["docks_end"])]
        require([c["site"] for c in cuts] == ["21", "22"], "wrong puddles")
        for cut in cuts:
            steps = {r["step"]: r["mode"] for r in events["step_raw"] if r["player"] == "1"
                     and cut["start_ms"] <= r["ms"] < cut["end_ms"]}
            modes = Counter(steps[r["step"]] for r in events["ripple_contact"]
                            if cut["start_ms"] <= r["ms"] < cut["end_ms"] and r.get("eligible") == "1"
                            and r.get("player") == "1" and r["step"] in steps)
            cut["contact_modes"] = dict(modes)
            if stride:
                require(any(r["site"] == cut["site"] and r["leg"] == "1" for r in events["docks_stride"]),
                        "missing run observations")
                cut["running_contact"] = bool(modes["3"] + modes["4"])
    elif case == "wheel":
        left, = events["track_start"]
        right, = events["track_end"]
        cuts = [water(events, left, right, arm, False)]
    else:
        cuts = wall_cuts(events, recipe["wall"])
    triggered = all(c["observed"] for c in cuts)
    if arm == "ripples" and triggered:
        checks["water_program"] = water_program(out)
        if case == "step":
            # pass953_await_step arms once on the transition from car to
            # walking. The 953 gate also has a trace, before the first site.
            samples = checks["water_program"]["sampled_frames"]
            require(any(cuts[0]["first"] <= f <= cuts[0]["last"] for f in samples),
                    "missing water shader sample at first wet step")
    if case == "getup" and arm == "getup":
        triggered = any(c["changed"] and c["blocked"] for c in cuts)
    return dict(scope="mac_visual_events", case=case, order=recipe["order"], triggered=triggered,
                cuts=cuts, checks=checks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="cmd", required=True)
    for cmd in ("plan", "stage"):
        sub = subs.add_parser(cmd)
        sub.add_argument("case", choices=JOBS)
        sub.add_argument("--variant", choices=("A", "B"), help="weather always records both")
        sub.add_argument("--wall", type=Path)
        if cmd == "stage":
            sub.add_argument("--out", type=Path, required=True)
    sub = subs.add_parser("audit")
    sub.add_argument("out", type=Path)
    sub.add_argument("--log", type=Path)
    args = parser.parse_args()
    try:
        if args.cmd == "audit":
            result = audit(args.out, args.log)
        elif args.cmd == "stage":
            result = stage(args.case, args.out, args.variant, args.wall)
        else:
            result = plan(args.case, args.variant, args.wall)
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0 if result.get("triggered", True) else 2
    except (OSError, KeyError, ValueError, IndexError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())
