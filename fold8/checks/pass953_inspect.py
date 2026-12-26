"""Audit one private carrec953 take offline. A wet event alone cannot establish a ripple."""
import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path
import re
import stat

import frame_diff
import playground_perfetto as trace


FIELDS = "phase frame game_ms car play_ms x y z speed cam_x cam_y cam_z fov weather wet".split()
CAMERA = (917, -561, 15.2)
ORIGIN = (858.914, -573.987, 13.416)
GATE = (911.105, -554.148, 13.708)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def regular(path, limit=96 * 1024**2):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= limit,
            f"{path.name}: expected a nonempty regular file within size limit")
    return path


def scene(root, *, gate_only=False):
    result = regular(root / "fold-pass953.result", 256).read_bytes()
    if gate_only:
        require(result in (b"FAIL docks-no-floor\n", b"FAIL world-changed\n"),
                "expected a failed dock survey after the drive")
        # A failed run has no final car handle. Check that the entire CSV
        # belongs to one nonzero vehicle, including playback start and end.
        car = None
    elif result.startswith(b"FAIL "):
        raise ValueError("scene failed: " + result[5:].decode("ascii").strip())
    else:
        ok = re.fullmatch(rb"OK 953 ([1-9][0-9]{0,9})\n", result)
        require(ok, "missing successful carrec953 result")
        car = int(ok[1])
    samples = []
    with regular(root / "fold-pass953.csv", 1024**2).open(encoding="ascii", newline="") as src:
        reader = csv.reader(src, strict=True)
        require(next(reader, None) == FIELDS, "unexpected scene header")
        for line, row in enumerate(reader, 2):
            require(len(row) == len(FIELDS), f"bad scene row {line}")
            s = dict(zip(FIELDS, row))
            for key in ("frame", "game_ms", "car", "play_ms", "weather", "wet"):
                require(s[key].isdigit() and len(s[key]) <= 10 and int(s[key]) < 2**32,
                        f"bad {key} at row {line}")
                s[key] = int(s[key])
            for key in ("x", "y", "z", "speed", "cam_x", "cam_y", "cam_z", "fov"):
                require(re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", s[key]), f"bad {key} at row {line}")
                s[key] = float(s[key])
                require(abs(s[key]) <= 10000, f"out of range {key} at row {line}")
            if car is None:
                car = s["car"]
            require(car and s["car"] == car and s["weather"] == 4 and s["speed"] >= 0
                    and s["game_ms"] != 0xFFFFFFFF, f"invalid scene state at row {line}")
            camera = (s["cam_x"], s["cam_y"], s["cam_z"])
            require(math.dist(camera, CAMERA) <= .35 + 1e-10 and abs(s["fov"] - 50) <= 1,
                    f"camera drift at row {line}")
            if samples:
                prev = samples[-1]
                require(s["frame"] > prev["frame"] and
                        all(s[k] >= prev[k] for k in ("game_ms", "play_ms", "wet")),
                        f"repeated frame or reversed counters at row {line}")
            samples.append(s)

    phases = [s["phase"] for s in samples]
    require(phases[:2] == ["start", "run"] and phases[-2:] == ["run", "done"]
            and [phase for phase in phases if phase != "run"] == ["start", "capture", "done"],
            "incomplete scene phases")
    start, done = samples[0], samples[-1]
    origin = (start["x"], start["y"], start["z"])
    require(start["frame"] > 0 and start["play_ms"] == 0 and start["wet"] == 0
            and start["speed"] <= .4 and math.dist(origin, ORIGIN) <= 1.6 + 1e-10,
            "invalid playback start")
    capture = samples[phases.index("capture")]
    distance = math.dist((capture["x"], capture["y"], capture["z"]), GATE)
    require(4100 <= capture["play_ms"] <= 4500 and distance < 2 and capture["speed"] > 0,
            "missed moving capture gate")
    require(start["game_ms"] < capture["game_ms"] < done["game_ms"], "stalled game clock")
    require(4750 <= done["play_ms"] <= 5500 and done["frame"] >= capture["frame"] + 5,
            "incomplete playback")
    return start, capture, done, len(samples), distance


def check_image(path):
    with regular(path).open("rb") as stream:
        require(stream.readline(8) == b"P6\n", "expected FoldInputs P6")
        match = re.fullmatch(rb"([1-9][0-9]{0,4}) ([1-9][0-9]{0,4})\n", stream.readline(32))
        require(match and stream.readline(8) == b"255\n", "bad PPM header")
        width, height = map(int, match.groups())
        require(path.stat().st_size == stream.tell() + width * height * 3, "bad PPM length")
        return width, height


def captures(folder, first, capture, last):
    require(stat.S_ISDIR(folder.lstat().st_mode), "missing trace directory")
    times, inputs, saved = [0], Counter(), {}
    for n, f in enumerate(trace.rows(regular(folder / "frames.csv"), trace.FRAMES, "capture"), 1):
        require(n == f["frame"] and times[-1] < f["ns"] < 2**63, f"bad frame history at {n}")
        times.append(f["ns"])
        inputs[n] = f["inputs"]
        require(not f["hr"] and not f["dropped"], f"failed frame {n}")
        if f["capture"] == "ok":
            require(len(saved) < 6 and 2 <= f["events"] <= 196609, f"invalid capture at {n}")
            saved[n] = f
        else:
            # A skipped pre-menu Present has no recording and cannot be part of the take.
            off = f["capture"] == "off" or (n < first and f["capture"] == "skipped")
            require(off and not f["events"], f"partial or skipped frame {n}")

    # The shim counts a Present on entry. The recorder commits it on return,
    # so a clean trace can have at most one outstanding scene frame.
    require(last <= len(times), "scene extends beyond frame history")
    trigger = foot = None
    last_frame = last_ns = 0
    for row in trace.rows(regular(folder / "actions.csv"), trace.ACTIONS, "op"):
        n, ns = row["frame"], row["ns"]
        require(0 < n < len(times) and last_frame <= n and last_ns <= ns and
                times[n-1] <= ns <= times[n], "misordered action or action outside frame")
        last_frame, last_ns = n, ns
        inputs[n] -= 1
        if row["op"] == "pass953.capture":
            require(trigger is None and row["a"] == 953 and row["b"] == capture["game_ms"]
                    and n - capture["frame"] in (0, 1), "wrong or repeated capture marker")
            trigger = n
        if row["op"] == "pass953.foot":
            require(foot is None and trigger is not None and n > max(last, trigger+3) and row["a"] == 953
                    and row["b"] > capture["game_ms"], "bad foot trigger")
            foot = n
            log = regular(folder.parent/"run.log").read_text(errors="replace")
            ids = re.findall(r"IvTrial\s*:\s+foot_capture first=(\d+) ms=(\d+) ", log)
            require(ids == [(str(n+1), str(row["b"]))], "wrong player capture")
    require(trigger is not None and not any(inputs.values()), "missing trigger or input count mismatch")
    wanted = list(range(trigger+1, trigger+4))
    if foot is not None:
        wanted.extend(range(foot+1, foot+4))
    require(list(saved) == wanted, "expected exactly three frames after each trigger")
    expected = {f"{n}.{ext}" for n in saved for ext in ("bin", "ppm")}
    files = {f.name for f in folder.iterdir() if f.suffix in (".bin", ".ppm", ".part")}
    if any(f.endswith("-pre.ppm") for f in files):
        log = regular(folder.parent/"run.log").read_text(errors="replace")
        pairs = re.findall(r"IvTrial\s*:\s+event=ripple_pixels frame=(\d+) draw=(\d+) .*?\bpair=1\b", log)
        require(len(set(n for n, _ in pairs)) == len(pairs) <= 6, "duplicate pixel pairs")
        for frame, draw in pairs:
            require(int(frame) in saved and 0 < int(draw) <= saved[int(frame)]["draws"], "invalid pair")
            for suffix in ("pre", "A"):
                name = f"{frame}-{draw}-{suffix}.ppm"
                require(check_image(folder/name) == (2040, 1540), "invalid surface size")
                expected.add(name)
    require(files == expected, "missing, stale or partial capture files")
    sizes = set()
    for n, f in saved.items():
        events = frame_diff.read(regular(folder / f"{n}.bin"))
        require(len(events) == f["events"] and events[0].frame == n and not events[-1].hr
                and times[n-1] <= events[0].ns <= events[-1].ns <= times[n]
                and sum(1 for _ in frame_diff.draws(events)) == f["draws"],
                f"frame {n} records differ from CSV")
        sizes.add(check_image(folder / f"{n}.ppm"))
    require(len(sizes) == 1, "image dimensions changed")
    return trigger, list(saved), list(sizes.pop())


def inspect(root: Path, *, gate_only=False):
    try:
        require(stat.S_ISDIR(root.lstat().st_mode), "expected a run directory")
        start, capture, done, count, distance = scene(root, gate_only=gate_only)
        trigger, frames, size = captures(root / "trace", start["frame"], capture, done["frame"])
        if gate_only:
            log = regular(root / "run.log").read_text(errors="replace")
            after = list(re.finditer(r"IvTrial\s*:\s+after ms=(\d+) ", log))
            site = re.search(r"IvTrial\s*:\s+docks_load ms=(\d+) site=\d+\b", log)
            stop = log.find("STOP_COMPLETE Stopped cleanly")
            require(len(after) == 1 and int(after[0][1]) == done["game_ms"] and site
                    and int(site[1]) > done["game_ms"] and len(frames) == 3
                    and after[0].start() < site.start() < stop,
                    "drive did not finish before the failed dock survey")
    except (OSError, csv.Error) as error:
        raise ValueError(f"unreadable take: {error}") from error
    sample = {k: capture[k] for k in ("frame", "game_ms", "play_ms", "speed")}
    sample["distance_m"] = round(distance, 4)
    return dict(status="gate_only_docks_failed" if gate_only else "cinematic",
                recording=953, samples=count, trigger_frame=trigger,
                capture=sample, captured_frames=frames[:3], foot_frames=frames[3:], image_size=size, wet_events=done["wet"],
                wet_status="observed" if done["wet"] else "not_observed", ripple_validated=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    try:
        print(json.dumps(inspect(parser.parse_args().directory), indent=2))
    except ValueError as error:
        parser.error(str(error))
