"""Build a private FoldInputs experiment. The USB controller owns the session and calls replay()."""
import argparse
import csv
import difflib
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import tempfile
import time
import unicodedata

import capture
from visual_assets import ROOT, checked_path

SAVED = 0xffffffff
WEATHER = {"saved": SAVED, "clear": 1, "rain": 4, "storm": 7}
PACKET = struct.Struct("<4sIIf")
VARIANTS = ("original", "rain", "fog", "exhaust")
LIMITS = {"wait": ("frames", 1, 900), "capture": ("frames", 1, 3), "walk": ("ms", 100, 1500)}
TOTALS = {"wait": 2400, "capture": 12, "walk": 5000}
LOCATION = "overpass"
MAX_STEPS = 24


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate field {key!r}")
        result[key] = value
    return result


def keys(obj, names):
    require(type(obj) is dict and obj.keys() == set(names.split()), "expected fields " + names)


def validate(spec):
    keys(spec, "version title scene variant steps")
    require(type(spec["version"]) is int and spec["version"] == 1, "expected version 1")
    title = spec["title"]
    require(isinstance(title, str) and title.strip() and len(title) <= 72 and
            not any(unicodedata.category(c) in ("Cc", "Cs") for c in title), "bad title")
    scene = spec["scene"]
    keys(scene, "location weather time heading")
    require(scene["location"] == LOCATION, "unknown location")
    require(type(scene["weather"]) is str and scene["weather"] in WEATHER, "unknown weather")
    clock = scene["time"]
    require(clock == "saved" or (type(clock) is str and
            re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", clock)), "expected HH:MM or saved")
    angle = scene["heading"]
    require(type(angle) in (float, int) and 0 <= angle < 360 and
            struct.unpack("<f", struct.pack("<f", angle))[0] < 360, "heading outside [0,360)")
    require(spec["variant"] in VARIANTS, "unknown variant")
    require(spec["variant"] != "rain" or scene["weather"] == "rain", "rain probe needs rain")
    steps = spec["steps"]
    require(type(steps) is list and 1 <= len(steps) <= MAX_STEPS, "expected 1..24 steps")
    totals = dict.fromkeys(LIMITS, 0)
    for index, step in enumerate(steps):
        op = step.get("op") if type(step) is dict else None
        require(type(op) is str and op in LIMITS, "unknown step")
        unit, low, high = LIMITS[op]
        if op == "walk" and "capture_on_release" in step:
            keys(step, "op ms capture_on_release")
            count = step["capture_on_release"]
            require(type(count) is int and 1 <= count <= 3, "expected 1..3 W release frames")
            require(index == 0 and all(type(s) is dict and s.get("op") == "wait" for s in steps[1:]),
                    "W release requires a single initial walk followed only by waits")
            totals["capture"] += count
        else:
            keys(step, "op " + unit)
        n = step[unit]
        require(type(n) is int and low <= n <= high, f"{op} expects {low}..{high} {unit}")
        totals[op] += n
    require(totals["capture"] and all(n <= TOTALS[k] for k, n in totals.items()),
            "need 1..12 captures, <=5000 ms walking, <=2400 frames waiting")
    return totals


def read(path):
    with path.open("rb") as src:
        data = src.read(16385)
    require(len(data) <= 16384, "scenario too large")
    spec = json.loads(data.decode("utf8"), object_pairs_hook=unique)
    validate(spec)
    return spec


def encode(spec):
    validate(spec)
    scene = spec["scene"]
    at = scene["time"]
    minutes = SAVED if at == "saved" else int(at[:2]) * 60 + int(at[3:])
    release = spec["steps"][0].get("capture_on_release")
    tag = f"PGW{release}".encode("ascii") if release else b"PG01"
    return PACKET.pack(tag, WEATHER[scene["weather"]], minutes, scene["heading"])


def plan(spec):
    totals = validate(spec)
    canonical = json.dumps(spec, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    series = {"A": "original"}
    if spec["variant"] != "original":
        series.update(B=spec["variant"], A2="original")
    return dict(scenario=spec, sha256=hashlib.sha256(canonical).hexdigest(),
                marker=encode(spec).hex(), series=series, captures=totals["capture"],
                seconds_at_30hz=round((totals["wait"]+totals["capture"])/30 + totals["walk"]/1000, 3))


def stage(spec, out, ce=None):
    """No phone access. Only B gets an asset directory. All arms use the same marker."""
    manifest = plan(spec)
    out = out.absolute()
    parent = out.parent.resolve(strict=True)
    require(parent.is_dir() and ".." not in out.parts and
            any(parent.is_relative_to(p.resolve()) for p in (Path(tempfile.gettempdir()), Path("/tmp"))),
            "use a new folder under temporary storage")
    require(not any(parent.is_relative_to(p.resolve()) for p in (ROOT, ce) if p is not None),
            "destination inside input")
    dest = checked_path(parent, Path(out.name), create=True)
    kind = spec["variant"]
    require(kind == "original" or ce is not None, "trial needs --ce")
    dest.mkdir(mode=0o700)
    if kind == "rain":
        import rain_xml
        rain_xml.rehearse({"ce": ce}, "ce", "-20.000000", dest / "B")
    elif kind == "fog":
        import phase_isolate
        phase_isolate.prepare(ce, "fog", dest / "B")
    elif kind == "exhaust":
        import phase_rules
        phase_rules.rehearse(ce, dest / "B")
    (dest / "fold-play").write_bytes(encode(spec))
    (dest / "plan.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+"\n", encoding="utf8")
    return manifest


def patch(root):
    import phase_overlay
    import playground_overlay
    from rain_overlay import HEADER
    original = (root / HEADER).read_text()
    modified = playground_overlay.overlay(original)
    files = phase_overlay.sources(root, stream=True)
    # Give the runner a fresh lower bound every frame instead of a stale 30-frame block.
    trace = (root / phase_overlay.BRIDGE / "fold8_trace.h").read_text()
    files["fold8_trace.h"] = playground_overlay.trace_overlay(trace)
    phase_overlay.patch(root, files)
    sys.stdout.writelines(difflib.unified_diff(original.splitlines(True), modified.splitlines(True),
                                               fromfile=f"a/{HEADER}", tofile=f"b/{HEADER}"))


def confirm(spec, log):
    rows = re.findall(r"\[FoldPlay\] weather=(\d+) minutes=(\d+) heading=(\S+) result=(\S+)", log)
    require(len(rows) == 1, "expected a single FoldPlay acknowledgement")
    w, m, heading, result = rows[0]
    release = re.findall(r"\[FoldPlayRelease\] frames=(\S+)", log)
    count = spec["steps"][0].get("capture_on_release")
    require(release == ([str(count)] if count else []), "wrong W release mode")
    marker = encode(spec)
    require(result == "ok" and PACKET.pack(marker[:4], int(w), int(m), float(heading)) == marker,
            "scene not applied")


def execute(spec, guard, frame, trigger, walk, wait_release=None):
    """The timeline starts after the route has verified the street. Wait is a lower bound."""
    validate(spec)
    require("capture_on_release" not in spec["steps"][0] or wait_release is not None,
            "W release observer missing")
    history = []
    last = -1
    deadline = time.monotonic() + 165

    def now():
        nonlocal last
        guard()
        n = frame()
        require(type(n) is int and n >= max(last, 1), "frame counter restarted")
        if time.monotonic() > deadline:
            raise TimeoutError("scenario deadline")
        last = n
        return n

    for step in spec["steps"]:
        first = now()
        record = dict(step, start=first)
        if step["op"] == "wait":
            while now() - first < step["frames"]:
                time.sleep(.09)
        elif step["op"] == "walk":
            walk(step["ms"])
        if step["op"] == "capture" or "capture_on_release" in step:
            event = "capture_on_release" in step
            count = step["capture_on_release"] if event else step["frames"]
            ids = wait_release(count) if event else trigger(count)
            require(len(ids) == count and ids[0] > first and ids == list(range(ids[0], ids[0]+count)),
                    "wrong capture sequence")
            record["captured"] = ids
        record["end"] = now()
        require(record["end"] >= record.get("captured", [first])[-1], "stale frame history")
        history.append(record)
    return history


def attached_guard(serial, pid, directory, *, phase=True):
    """CLI fallback for an already reserved, isolated test session."""
    require(capture.adb(serial, "get-devpath").startswith(b"usb:"), "USB required")
    require(capture.shell(serial, "getprop ro.product.model") in ("SM-F971B", "SM_F971B"), "wrong model")
    extra = "test -f fold-phase && " if phase else ""
    capture.shell(serial, capture.PREFIX +
                  "sh -c 'cd files && test -d ports_base && test -f fold-watch && " +
                  extra + "test ! -e fold-play && test ! -e fold-drive'")

    def check():
        require(not (directory.parent/"STOP").exists(), "stop requested")
        capture.guard(serial, pid)
        status = capture.shell(serial, "dumpsys thermalservice | grep -E 'Thermal Status:|mName=SKIN,'; "
                               "cmd wifi status | head -1; dumpsys connectivity | grep 'Active default network'")
        thermal = re.search(r"Thermal Status: (\d+)", status)
        skin = re.findall(r"mValue=([\d.]+), [^\n]*?mName=SKIN,", status)
        require(thermal and int(thermal[1]) < 3 and skin and max(map(float, skin)) < 45,
                "temperature unavailable or too high")
        require("Wifi is disabled" in status and "Active default network: none" in status, "not offline")
    return check


def replay(spec, arm, serial, pid, guard, directory):
    """Called inside an existing private offline session after route.py. No lease, install or cleanup here."""
    manifest = plan(spec)
    require(arm in manifest["series"], "unknown arm")
    require(not directory.resolve().is_relative_to(ROOT) and not (directory/"receipt.json").exists()
            and not (directory/"receipt.json").is_symlink(),
            "use a fresh external run directory")
    guard()
    capture.guard(serial, pid)
    route = json.loads((directory / "route/result.json").read_text())
    require(route["ok"] and route["outcome"] == "street" and route["pid"] == pid, "wrong route")
    log = (directory / "run.log").read_text(errors="replace")
    confirm(spec, log)
    run = capture.recent(serial)
    require(re.findall(r"\[FoldTrace\] start \S*/fold-traces/(\d+)", log) == [run], "wrong trace")

    def frame():
        capture.guard(serial, pid)
        line = capture.shell(serial, capture.PREFIX + f"tail -n 1 {capture.TRACES}/{run}/frames.csv")
        return int(line.split(",")[0])

    def trigger(n):
        actual, frames = capture.trigger(serial, pid, n)
        require(run == actual, "trace changed")
        return frames

    def walk(ms):
        capture.guard(serial, pid)
        capture.shell(serial, f"input keyboard keyevent --duration {ms} KEYCODE_W")

    def wait_release(count):
        # The input thread has already signalled the recorder. Never retrigger over USB.
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            guard()
            capture.guard(serial, pid)
            names = set(capture.listing(serial, run))
            done = sorted(int(f[:-4]) for f in names if re.fullmatch(r"[0-9]+\.bin", f)
                          and f[:-4] + ".ppm" in names)
            if len(done) >= count:
                return done
            time.sleep(.25)
        raise TimeoutError("no complete W release capture")

    receipt = dict(sha256=manifest["sha256"], arm=arm, variant=manifest["series"][arm],
                   steps=execute(spec, guard, frame, trigger, walk, wait_release))
    with (directory / "receipt.json").open("x") as dst:
        json.dump(receipt, dst, indent=2)
    return receipt


def csv_rows(file):
    with file.open(newline="") as src:
        return list(csv.DictReader(src))


def fields(log, tag):
    return [dict(re.findall(r"(\w+)=([^\s]+)", row))
            for row in re.findall(r"\[" + tag + r"\] (.+)", log)]


def motion_report(rows, releases):
    """Relate observed clip transitions to the release, never infer foot contact."""
    from motion_source import STOPS

    def clips(mask):
        return [name for i, name in enumerate(STOPS) if mask & (1 << i)]

    transitions, onsets, uncertain = [], [], []
    previous = previous_known = 0
    first = last = samples = None
    for row in rows:
        frame, delta, count = (int(row[k]) for k in ("frame", "delta", "samples"))
        known, playing = (int(row[k], 16) for k in ("known", "playing"))
        if first is None:
            first = frame
        require(frame - first == delta and (last is None or frame > last) and
                (samples is None or 0 < count - samples <= frame - last) and 1 <= count <= delta+1
                and 0 <= known < 64 and 0 <= playing <= 63 and not playing & ~known,
                "inconsistent motion log")
        # FoldMotion logs every state change and the first sample after a gap.
        # Other omitted rows repeat the preceding state.
        if last is not None:
            gap = frame - last - (count - samples)
            if previous_known != 63:
                uncertain.append((last, frame))
            elif gap:
                uncertain.append((frame - gap, frame))
            if gap:
                previous_known = 0
        if known != 63 or (last is None and playing):
            uncertain.append((frame, frame))
        if playing != previous:
            transitions.append(dict(frame=frame, clips=clips(playing)))
        started = playing & previous_known & ~previous
        if started:
            onsets.append((frame, clips(started)))
        previous, previous_known, last, samples = playing, known, frame, count
    events = []
    for i, up in enumerate(releases):
        if first is None or not first <= up <= last:
            events.append(dict(release=up, status="unobserved"))
            continue
        bound = releases[i+1] if i+1 < len(releases) else last + 1
        change = next((event for event in onsets if up <= event[0] < bound), None)
        if change is not None:
            onset, names = change
            events.append(dict(release=up, status="observed", onset=onset,
                               clips=names, frame_difference=onset-up))
        elif bound <= up or any(end >= up and start < bound for start, end in uncertain):
            events.append(dict(release=up, status="unobserved"))
        else:
            events.append(dict(release=up, status="no-onset-in-window"))
    result = dict(first=first, last=last, logged_samples=samples, changes=transitions, releases=events)
    if uncertain:
        result["uncertain"] = [list(span) for span in uncertain]
    return result


def audit(spec, arm, directory):
    """Check receipt against the independently recorded timeline and real CE emitter."""
    manifest = plan(spec)
    variant = manifest["series"][arm]
    trace = directory / "trace"
    log = (directory / "run.log").read_text(errors="replace")
    confirm(spec, log)
    receipt = json.loads((directory / "receipt.json").read_text())
    require(receipt["sha256"] == manifest["sha256"] and receipt["arm"] == arm and
            receipt["variant"] == variant, "receipt from a different experiment")
    route = json.loads((directory / "route/result.json").read_text())
    require(route["ok"] and route["outcome"] == "street", "route failed")
    actions = csv_rows(trace / "actions.csv")
    release = spec["steps"][0].get("capture_on_release")
    armed = [(int(x["a"]), int(x["b"])) for x in actions if x["op"] == "play.arm"]
    require(armed == ([(release, 0)] if release else []), "wrong W release request")
    if release:
        import playground_perfetto
        playground_perfetto.export(directory)  # Verify timestamps, action order and continuous Present.
    arrivals = [int(x["frame"]) for x in actions if x["op"] == "teleport" and x["b"] == "1"]
    require(len(arrivals) == 1, "expected one successful arrival")
    origin = arrivals[0]
    keys_w = [(int(x["frame"]), int(x["b"])) for x in actions
              if x["op"] == "input.key" and x["a"] == "17"]
    frames = csv_rows(trace / "frames.csv")
    ok = [int(x["frame"]) for x in frames if x["capture"] == "ok" and x["hr"] == x["dropped"] == "0"]
    require(not any(trace.glob("*.part")) and
            all(x["capture"] == "off" or (x["capture"] == "ok" and x["hr"] == x["dropped"] == "0")
                for x in frames if int(x["frame"]) >= origin),
            "failed or partial frame")
    require(len(receipt["steps"]) == len(spec["steps"]), "missing steps")
    last = origin
    groups, moves = [], []
    for expected, step in zip(spec["steps"], receipt["steps"]):
        start, end = step["start"], step["end"]
        require(all(expected[k] == step[k] for k in expected) and last <= start <= end,
                "unexpected step or overlapping intervals")
        last = end
        if expected["op"] == "walk":
            require(len(keys_w) >= 2, "missing walk")
            (down, a), (up, b) = keys_w[:2]
            keys_w = keys_w[2:]
            require((a, b) == (1, 0) and start <= down < up <= end + 1, "walk out of order")
            moves.append([down-origin, up-origin])
            if release:
                require(step["captured"] == list(range(up+1, up+release+1)) and up+release <= end,
                        "missed W release capture")
                groups.append(step["captured"])
        elif expected["op"] == "capture":
            ids = step["captured"]
            require(len(ids) == expected["frames"] and ids == list(range(ids[0], ids[0]+len(ids))) and
                    start < ids[0] <= ids[-1] <= end, "wrong capture range")
            groups.append(ids)
        else:
            require(end-start >= expected["frames"], "wait shortened")
    require(not keys_w and ok == [n for group in groups for n in group], "actions or captures differ")
    for ext in ("bin", "ppm"):
        require(sorted(int(f.stem) for f in trace.glob("*."+ext) if f.stem.isdigit() and f.stat().st_size)
                == ok, "missing or extra capture files")
    report = dict(arm=arm, variant=variant, arrival=origin, capture=groups, walk_relative=moves,
                  capture_relative=[group[0]-origin for group in groups])
    if spec["scene"]["weather"] == "rain":
        speed = -20 if variant == "rain" else -25
        rain = [r for r in fields(log, "FoldRainMetrics") if int(r.get("delta", "0")) >= 4]
        require(rain and all(r["prev"] == r["new"] == r["forced"] == "4" and
                float(r["rainZ"]) == float(r["workingZ"]) == speed and float(r["stormZ"]) == -40
                for r in rain), "rain control or rollback failed")
        report.update(working_z=speed, rain_deltas=[int(r["delta"]) for r in rain])
    report["motion"] = motion_report(fields(log, "FoldMotion"), [up+origin for _, up in moves])
    return report


def series(spec, root):
    """Directories below root are play-A, play-B and play-A2, one process per arm."""
    manifest = plan(spec)
    runs = [audit(spec, arm, root/("play-"+arm)) for arm in manifest["series"]]
    return dict(sha256=manifest["sha256"], runs=runs)


class PlaygroundParser(argparse.ArgumentParser):
    def error(self, message):
        if sys.argv[1:2] == ["inspect"]:
            print(json.dumps(dict(status="invalid", error=message)))
            raise SystemExit(2)
        super().error(message)


def main():
    import playground_inspect as inspector
    parser = PlaygroundParser(description=__doc__)
    commands = parser.add_subparsers(dest="cmd", required=True)
    commands.add_parser("capabilities", help="machine-readable scenario and observation limits")
    for cmd in ("plan", "stage", "replay", "audit", "inspect"):
        p = commands.add_parser(cmd)
        p.add_argument("file", type=Path)
        if cmd == "inspect":
            source = p.add_mutually_exclusive_group(required=True)
            source.add_argument("--root", type=Path, help="re-audit original run directories")
            source.add_argument("--report", help="saved audit JSON, or - for stdin")
            p.add_argument("--before", type=int, default=inspector.BEFORE)
            p.add_argument("--after", type=int, default=inspector.AFTER)
            p.add_argument("--require", choices=inspector.CHECKS, nargs="+", default=[])
        if cmd == "stage":
            p.add_argument("--out", type=Path, required=True)
            p.add_argument("--ce", type=Path)
        if cmd == "replay":
            p.add_argument("--arm", required=True, choices=["A", "B", "A2"])
            p.add_argument("--pid", required=True, type=int)
            p.add_argument("--serial", required=True, help="already reserved USB device")
        if cmd in ("audit", "replay"):
            p.add_argument("--root", type=Path, required=True)
    commands.add_parser("patch").add_argument("--root", type=Path, default=ROOT)
    try:
        if (args := parser.parse_args()).cmd == "patch":
            patch(args.root)
            return
        if args.cmd == "capabilities":
            print(json.dumps(dict(version=1, locations=[LOCATION], weather=list(WEATHER),
                time=["saved", "HH:MM"], heading_degrees=dict(min=0, exclusive_max=360),
                variants=VARIANTS, rain_variant_requires_weather="rain", max_steps=MAX_STEPS,
                actions={k:dict(unit=u, min=low, max=high, total_max=TOTALS[k])
                         for k,(u,low,high) in LIMITS.items()}, minimum_capture_frames=1,
                capture_on_release=dict(step="walk", frames=[1, 2, 3], first_offset=1,
                                        sequence="one initial walk, then optional waits", timeout_s=30),
                offline=["plan", "stage", "audit", "inspect", "patch"], device=["replay"],
                inspect=dict(checks=inspector.CHECKS, anchor="W_release", before=inspector.BEFORE,
                             after=inspector.AFTER, exit_codes=dict(ok=0, insufficient=1, invalid=2)),
                unsupported=["free_camera", "simulation_step", "foot_contact"])))
            return
        spec = read(args.file)
        if args.cmd == "inspect":
            report = series(spec, args.root) if args.root else inspector.read_report(args.report, unique)
            result = inspector.analyze(plan(spec), report, args.before, args.after, args.require)
            result["source"] = "audit" if args.root else "summary"
            print(json.dumps(result, ensure_ascii=False))
            return 0 if result["status"] == "ok" else 1
        elif args.cmd == "stage":
            result = stage(spec, args.out, args.ce)
        elif args.cmd == "audit":
            result = series(spec, args.root)
        elif args.cmd == "replay":
            directory = args.root / ("play-" + args.arm)
            guard = attached_guard(args.serial, args.pid, directory)
            result = replay(spec, args.arm, args.serial, args.pid, guard, directory)
        else:
            result = plan(spec)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except (OSError, KeyError, TypeError, ValueError, RecursionError, struct.error,
            IndexError, AttributeError, OverflowError, csv.Error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    sys.exit(main())
