"""Verify one alternating 953 weather take and bind the eighteen P6s to its log.

The second series uses the live pass953_view guard. The CSV covers the earlier
car recording only. Weather samples bracket each shot, not each displayed pixel.
"""
import csv
import hashlib
from pathlib import Path
import re

import iv_trial
import pass953_inspect as pilot
from pass953_inspect import regular, require
import playground_perfetto as trace


MODES = ("gusts", "drying")
WIND = (4.025018, 8.502787, -25.)
GUST = (6.508382, 10.91948)


def sources(take, burst=3):
    root = take / "trace"
    groups = [[root / f"shot-{i}-{j}.p6" for j in range(burst)] for i in range(6)]
    require(not root.is_symlink() and set(root.glob("shot-*.p6")) == {p for g in groups for p in g},
            f"expected six shots with {burst} P6 frames each")
    return [[regular(p) for p in g] for g in groups]


def verify_files(take, capture, burst=3):
    root = take / "trace"
    expected = {"frames.csv", "actions.csv"}
    expected.update(f"{n}.{ext}" for n in capture for ext in ("bin", "ppm"))
    for group in sources(take, burst):
        for path in group:
            require(pilot.check_image(path) == (2040, 1540), "unexpected weather shot resolution")
            expected.add(path.name)
    require({p.name for p in root.iterdir()} == expected, "wrong trace contents")
    # Use the checksums collected on the device, including each filename.
    for line in regular(take / "native.sha256", 8192).read_text().splitlines():
        digest, name = line.split("  ./")
        require(name in expected, "unexpected or repeated checksum")
        expected.remove(name)
        require(hashlib.sha256(regular(root / name).read_bytes()).hexdigest() == digest,
                f"trace checksum mismatch for {name}")
    require(not expected, "incomplete device checksums")
    return [r["ns"] for r in trace.rows(root / "frames.csv", trace.FRAMES, "capture")]


def verify_log(lines, run, capture, sequence):
    """Check exact ordering of the request, frame numbers, filenames and process."""
    starts = [line.split("[FoldTrace] start ", 1)[1] for line in lines if "[FoldTrace] start " in line]
    require(len(starts) == 1 and starts[0].endswith("/fold-traces/" + run), "trace changed")
    observed, processes = [], set()
    for line in lines:
        if not re.search(r"IvTrial\s*:|Dumped frame|\[FoldTrace\]|STOP_COMPLETE", line):
            continue
        pid = line.split()[2]  # logcat threadtime
        require(pid.isdecimal(), "expected threadtime PID")
        processes.add(pid)
        stage = re.search(r"IvTrial\s*:\s+(after|compare_start|switch|shot|compare_end|film_cut|film_frame|film_end)\b", line)
        if stage:
            observed.append(stage[1])
        elif "Dumped frame" in line:
            dump = re.search(r"Dumped frame #(\d+) \(2040x1540, fmt=21\) to (\S+)/([^/]+)$", line)
            require(dump and dump[2] == starts[0], "invalid frame dump or trace directory")
            observed.append((int(dump[1]), dump[3]))
        elif "STOP_COMPLETE" in line:
            require(line.endswith("STOP_COMPLETE Stopped cleanly"), "unclean stop")
            observed.append("stop")
    expected = [(n, f"{n}.ppm.part") for n in capture] + ["after", *sequence, "stop"]
    require(len(processes) == 1 and observed == expected,
            "mixed processes, missing or misordered weather frames")


def verify_order(lines, run, capture, first):
    expected = ["compare_start"]
    for i, n in enumerate(first):
        expected.extend(["switch", "shot"])
        expected.extend((n+j, f"shot-{i}-{j}.p6") for j in range(3))
    verify_log(lines, run, capture, expected + ["compare_end"])


def samples(events, name, ms):
    # Logging is throttled to 125 ms. Require support on both sides of
    # the request and a contiguous window covering the following burst.
    rows = [r for r in events[name] if -200 <= r["ms"]-ms <= 400]
    offsets = [r["ms"]-ms for r in rows]
    require(offsets and offsets[0] <= 0 and offsets[-1] >= 180 and
            all(0 < b-a <= 220 for a, b in zip(offsets, offsets[1:])),
            f"missing or out-of-order {name} samples around shot")
    return rows


def rain(row, stage):
    source = tuple(iv_trial.number(row[k]) for k in ("x", "y", "z"))
    result = tuple(iv_trial.number(row[k]) for k in ("out_x", "out_y"))
    if "tech" in row:
        enabled = stage % 2
        require(row["stage"] == str(stage) and row["phase_ms"] == "2560" and row["profile"] == "2"
                and source == WIND and result == WIND[:2] and int(row["tech"]) == 4*enabled
                and iv_trial.number(row["spacing"]) == iv_trial.number(row["spacing_y"]) == 256*enabled
                and iv_trial.number(row["power"]) == 46*enabled and iv_trial.number(row["power_y"]) == 32*enabled
                and iv_trial.number(row["power_z"]) == 0, "wrong spatial gust at fixed peak")
        return
    require(row["stage"] == str(stage) and row["phase_ms"] == "214102" and source == WIND and
            result == (GUST if stage % 2 else WIND[:2]), "wrong fixed rain phase, input or output")


def lighting(events, ms, enabled):
    light = samples(events, "wetpass", ms)
    levels = samples(events, "reflection", ms)
    for r in light + levels:
        require(r["mission"] == "0" and iv_trial.number(r["wet"]) == 0 and
                iv_trial.number(r["original"]) == 0, "wrong drying input")
    for r in light:
        require(r["pc"] in ("01463580", "0146359B") and r["resources"] == "1"
                and r["result"] == enabled, "wrong lighting pass")
    for r in levels:
        v = iv_trial.number(r["result"])
        require(iv_trial.number(r["strength"]) == .5 and 0 <= v <= .5 and (v > 0) == (enabled == "1"),
                "wrong reflection level")
    nearest = min(levels, key=lambda r: abs(r["ms"]-ms))
    return dict(reflection=iv_trial.number(nearest["result"]), offset_ms=nearest["ms"]-ms,
                light_samples=len(light), reflection_samples=len(levels))


def verify_phases(events, arm, done, times):
    iv_trial.startup(events, arm)
    after, = events["after"]
    start, = events["compare_start"]
    end, = events["compare_end"]
    t0 = start["ms"]
    dry = arm == "drying"
    require(after["actors"] == "0" and after["ms"] == done["game_ms"] < t0 and
            after["dry"] == start["dry"] == str(int(dry)) and
            14400 <= end["ms"]-t0 < 16800 and end["shots"] == "6", "wrong weather sequence")
    changes, shots = events["switch"], events["shot"]
    require(len(changes) == len(shots) == 6 and changes[0]["ms"] == t0, "expected six switches and shots")
    if dry:
        begin, = events["dry_start"]
        finish, = events["dry_end"]
        require(not events["fixed_rain"] and begin["ms"] == t0 and finish["ms"] == end["ms"] and
                iv_trial.number(begin["wet"]) == 1 and iv_trial.number(finish["wet"]) == 0 and
                t0 <= int(finish["crossed"]) <= shots[0]["ms"], "missing rain to clear transition")
    else:
        require(not events["dry_start"] and not events["dry_end"], "unexpected drying")
        for row in events["fixed_rain"]:
            i = int(row["stage"])
            # CE can still sample the outgoing phase at the very same tick as a switch.
            require(0 <= i < 6 and changes[i]["ms"] <= row["ms"] <= (changes+[end])[i+1]["ms"],
                    "rain outside phase")
            rain(row, i)
    previous, results = done["frame"], []
    for i, (change, shot) in enumerate(zip(changes, shots)):
        base, ms, first, enabled = t0+2400*i, shot["ms"], int(shot["first"]), str(i % 2)
        require(change["stage"] == shot["stage"] == str(i) and
                change["enabled"] == shot["enabled"] == enabled and shot["count"] == "3" and
                base <= change["ms"] < ms and 1300 <= ms-base <= 1650 and
                previous < first and first+2 <= len(times), "invalid switch or photo request")
        previous = first+2
        require(times[first+1]-times[first-1] <= 250_000_000, "photo burst too long")
        item = dict(stage=i, enabled=int(enabled), first=first, elapsed_ms=ms-t0)
        if dry:
            item.update(lighting(events, ms, enabled))
        else:
            rows = samples(events, "fixed_rain", ms)
            for r in rows:
                rain(r, i)
            item.update(fixed_samples=len(rows), out_xy=GUST if i % 2 else WIND[:2])
        results.append(item)
    return results


def audit(take: Path, arm: str) -> dict:
    require(arm in MODES, "unknown weather mode")
    try:
        capture = pilot.inspect(take)["captured_frames"]
        _, _, done, _, _ = pilot.scene(take)
        times = verify_files(take, capture)
        run = regular(take / "id", 32).read_text().strip()
        require(run.isdecimal() and 0 < int(run) < times[0], "invalid trace id")
        lines = regular(take / "run.log").read_text(errors="replace").splitlines()
        phases = verify_phases(iv_trial.parse(lines), arm, done, times)
        verify_order(lines, run, capture, [p["first"] for p in phases])
        result = dict(arm=arm, camera="pass953_view", photos=18, phases=phases)
        if arm == "gusts":
            result.update(input_xyz=WIND, phase_ms=214102)
        return result
    except (OSError, KeyError, IndexError, csv.Error) as exc:
        raise ValueError(f"incomplete weather take: {exc}") from exc
