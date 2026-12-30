"""Verify a completed Mac CE diagnostic and report only in-scene counts."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import re
import sys

import bench
from bench import checksum, require, scenes, write

SIZE = [640, 480]
DEVICE_LOST = b"VK_ERROR_DEVICE_LOST"
FILES = ("visibility.csv", "scene.json", "fold-pass953.result", "fold-pass953.csv", "main.log", "audit.json")


REJECT = "unreadable changed nested other_call crossed other_entry".split()
GROUP = "zero one multiple calls repeats same pad_change same_pad".split()
ENTRIES = "entry_zero entry_one entry_multiple".split()
BASE = ("outer sampled zero one multiple calls repeats same all_same empty".split()
        + REJECT + "unscoped pad_change same_pad".split())
GRIDS = [prefix+k for prefix in ("a_", "b_") for k in GROUP]
INITIAL = BASE + GRIDS
FIELDS = BASE + ENTRIES + GRIDS


def counts(path, stride, first, last, stop):
    """Exclude both boundaries. Host Present indices are not physical frames."""
    require(0 < first < last-1 and last < stop <= 32768, "invalid scene boundaries")
    total = Counter()
    with path.open(newline="") as src:
        reader = csv.reader(src)
        header = next(reader, None)
        # The initial host only counted empty calls in aggregate.
        fields = INITIAL if header == ["frame", "stride", *INITIAL] else FIELDS
        require(header == ["frame", "stride", *fields], "visibility schema")
        seen = 0
        for row in reader:
            require(len(row) == len(fields)+2 and all(x.isascii() and x.isdigit() for x in row),
                    "malformed observation")
            frame, mode, *values = map(int, row)
            require(frame == seen and mode == stride, "missing or out-of-order interval or wrong mode")
            seen += 1
            r = dict(zip(fields, values))
            require(stride or not any(values), "inactive control collected samples")
            valid = r["zero"] + r["one"] + r["multiple"]
            require(valid + sum(r[k] for k in REJECT) == r["sampled"] <= r["outer"]
                    and r["all_same"] <= r["multiple"] and r["all_same"] <= r["same"]
                    and (stride != 1 or r["outer"] == r["sampled"]), "scope accounting")
            require(valid or not r["empty"], "empty call without a valid scope")
            if fields is FIELDS:
                zero, one, multiple = (r[k] for k in ENTRIES)
                extra = r["zero"] - zero + multiple - r["multiple"]
                require(zero + one + multiple == valid and zero <= r["zero"]
                        and multiple >= r["multiple"] and extra <= r["empty"]
                        and (multiple or extra == r["empty"]), "entry accounting")
            require(all(r[k] == r["a_"+k] + r["b_"+k] for k in GROUP), "grid accounting")
            for p in ("a_", "b_"):
                g = {k: r[p+k] for k in GROUP}
                require(g["calls"] == g["one"] + g["multiple"] + g["repeats"]
                        and g["repeats"] >= g["multiple"] and (g["multiple"] or not g["repeats"])
                        and g["same_pad"] <= g["same"] <= g["repeats"]
                        and g["same"]-g["same_pad"] <= g["pad_change"] <= g["repeats"]-g["same_pad"],
                        "nonempty preparation accounting")
            if first < frame < last:
                total.update(r)
        require(seen == stop, "incomplete observation")
    require(not stride or total["zero"] + total["one"] + total["multiple"] > 0,
            "no verified object scopes in scene")
    return dict(total)


def finish(path, case, stride, *, replay=False, sessions=0):
    log = path/"main.log"
    done = []
    slot = None
    require(type(sessions) is int and 0 <= sessions <= 4, "invalid session limit")
    with log.open("rb") as stream:
        for line in stream:
            require(DEVICE_LOST not in line, "Vulkan device lost")
            if line.startswith(b"MacVisual admitted"):
                match = re.fullmatch(rb"MacVisual admitted limit=([1-4]) slot=([0-3]) pad=off", line.strip())
                require(match and slot is None and int(match[1]) == sessions and int(match[2]) < sessions,
                        "wrong session admission")
                slot = int(match[2])
            if line.startswith((b"MacVisual done=", b"[host] Reached --max-frames")):
                done.append(line.strip())
    require(not sessions or slot is not None, "missing session admission")
    stop = re.fullmatch(rb"\[host\] Reached --max-frames ([1-9][0-9]*) cleanly; exiting with code 0\.",
                        done[0]) if len(done) == 1 else None
    require(stop, "unclean MacVisual completion")
    result = path/"fold-pass953.result"
    require(result.is_file() and result.read_bytes().startswith(b"OK "), "scene failed or incomplete")
    audit = scenes.audit(path, log)
    if replay:
        require(json.loads((path/"audit.json").read_text()) == json.loads(json.dumps(audit)),
                "scene replay disagrees")
    else:
        write(path/"audit.json", audit)
    require(audit["case"] == case and audit["order"] == "A" and audit["triggered"] and
            audit["cuts"] and all(c["observed"] for c in audit["cuts"]), "scene not observed")
    output = path/"visibility.csv"
    require(output.is_file() and not output.is_symlink() and output.stat().st_size, "missing visibility data")
    cut, = audit["cuts"]
    first, last = cut["first"], cut["last"]
    data = counts(output, stride, first, last, int(stop[1]))
    hashes = None if replay else {f: checksum(path/f) for f in FILES}
    return hashes, first, last, data, slot


def report(path):
    meta = json.loads((path/"take.json").read_text())
    require(meta["scope"] == "mac_rage" and meta["status"] == "ok", "unfinished take")
    case, stride = meta["case"], meta["stride"]
    require(case in ("transition", "wheel") and type(stride) is int and stride in (0,1,16,64),
            "unsupported session")
    require(all((path/f).is_file() and not (path/f).is_symlink() for f in FILES)
            and meta["hashes"] == {f: checksum(path/f) for f in FILES}, "take contents changed")
    inputs = meta["inputs"]
    recipe = scenes.plan(case, "A")
    require(inputs["game"] == bench.CE and inputs["slot"] == bench.SLOT and inputs["social"] == bench.SOCIAL
            and inputs["size"] == SIZE and inputs["recipe"] == recipe["recipe"]
            and inputs["wall"] == recipe["wall"] and inputs["camera"] is None
            and all(isinstance(inputs[k], str) and re.fullmatch("[a-f0-9]{64}", inputs[k])
                    for k in ("binary", "driver")),
            "unexpected inputs")
    sessions = inputs.get("sessions", 0)
    _, first, last, data, slot = finish(path, case, stride, replay=True, sessions=sessions)
    log = (path/"main.log").read_text(errors="replace")
    d3d9 = re.findall(r"Requested Presentation Parameters\s+info:\s+- Width:\s+(\d+)\s+info:\s+- Height:\s+(\d+)", log)
    buffers = re.findall(r"info:\s+Buffer size:\s+(\d+)x(\d+)", log)
    return dict(scope="mac_rage_control" if not stride else "mac_rage_visibility", case=case,
                stride=stride, binary=inputs["binary"], recipe=inputs["recipe"],
                inputs_sha256=bench.digest(inputs), window_request=SIZE,
                last_d3d9_request=list(map(int, d3d9[-1])) if d3d9 else None,
                last_swapchain=list(map(int, buffers[-1])) if buffers else None,
                cpu_intervals=last-first-1, first=first+1, last=last-1,
                measured_nonempty=bool(data["calls"]), counts=data,
                **(dict(session_limit=sessions, session_slot=slot, physical_pad=False) if sessions else {}))


def paired(sample, control):
    require(sample["stride"] and not control["stride"], "expected an observed run and a zero-stride control")
    keys = ("case", "inputs_sha256", "last_d3d9_request", "last_swapchain")
    require(all(sample[k] and sample[k] == control[k] for k in keys), "different or unknown controls")
    return dict(observation=sample, control=control, scope="same_host_and_recipe_only")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("take", type=Path)
    cli.add_argument("--control", type=Path, help="check the same host and recipe with sampling off")
    try:
        args = cli.parse_args()
        observed = report(args.take)
        print(json.dumps(paired(observed, report(args.control)) if args.control else observed, indent=2))
    except (ValueError, KeyError, TypeError, IndexError, OSError, csv.Error) as error:
        sys.exit(f"Invalid Mac visibility observation: {error}")
