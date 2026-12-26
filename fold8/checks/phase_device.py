"""Reproduce aggregate sprite checks from private device runs, entirely offline.

Each NAME is a directory under --root with trace/frames.csv and numbered .bin
files. fog-step and exhaust-step are trials. Other names expect the original
inputs unless explicitly qualified as NAME=fog or NAME=exhaust. --save writes
phase-device.json inside each run. CSV always goes to stdout.
bin_status concerns shader and scalar selection only. An original run checks
exhaust at 4 against a second rule. Stream windows overlap and never certify
particle identity. Empty stream fields mean no compact log was provided.
"""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import re
import sys
import zlib

from depth import need
import frame_diff
import phase_cadence
import phase_inputs
import phase_route
import phase_rules as wp

DEFAULTS = {"fog-step": "fog", "exhaust-step": "exhaust"}


def selection(text):
    name, sep, requested = text.partition("=")
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", name):
        raise argparse.ArgumentTypeError("expected a direct run directory name")
    mode = requested if sep else DEFAULTS.get(name, "original")
    if mode not in ("original", "fog", "exhaust"):
        raise argparse.ArgumentTypeError("expected original, fog or exhaust")
    return name, mode


def captures(trace, slots, rules, programs):
    with (trace / "frames.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    frames = {int(r["frame"]): r for r in rows}
    need(len(frames) == len(rows) and not any(trace.glob("*.bin.part"))
         and all(r["capture"] in ("off", "ok") for r in rows), "duplicate or incomplete capture")
    paths = sorted(trace.glob("*.bin"), key=lambda p: int(p.stem))
    numbers = [int(p.stem) for p in paths]
    need(numbers and numbers == [n for n, r in frames.items() if r["capture"] == "ok"],
         "capture list differs from frames.csv")
    result, last = [], 0
    for path, n in zip(paths, numbers):
        need(path.name == f"{n}.bin" and not path.is_symlink(), "invalid frame path")
        events = frame_diff.read(path)
        row = frames[n]
        count = int(row["draws"])
        need(events[0].frame == n and last < events[0].ns <= events[-1].ns
             and events[-1].args == (count, 0) and len(events) == int(row["events"])
             and not int(row["hr"]) and not int(row["dropped"]), "invalid frame history")
        last = events[-1].ns
        audited = {r["draw"]: r for r in phase_inputs.audit(events)}
        for item in phase_route.observe(events, None, slots, rules, programs):
            capture = audited.pop(item["draw"], None)
            if capture:
                capture.pop("samples", None)
                item["capture"] = capture
            result.append(item)
        need(not audited, "unmatched original PS")
    return numbers, result


def check_route(name, mode, frames, rows):
    rule = "fog" if mode == "fog" else wp.TARGET
    report = phase_route.evaluate(rows, rule, mode != "original")
    ambiguous = [r for r in rows if len(r["candidates"]) != 1]
    names = sorted({s for r in ambiguous for s in r["candidates"]})
    bad = report["unexpected"] - len(ambiguous)
    status = "ok" if report["ok"] else "insufficient"
    if bad or ambiguous:
        status = "mismatch" if bad else "unresolved"
    matched = Counter((r["candidates"][0], r["program"], r["gSoftness"])
                      for r in rows if len(r["candidates"]) == 1)
    windows = sum(a+2 == b+1 == c for a, b, c in zip(frames, frames[1:], frames[2:]))
    seen = Counter(r["capture"]["status"] for r in rows if "capture" in r)
    return dict(run=name, expect=mode, bin_status=status, bins=len(frames), bin_windows=windows,
                draws=len(rows), target=report["target"], control=report["control"], wrong=bad,
                ambiguous=len(ambiguous), names="|".join(names[:3]),
                fog_original=sum(v for (k, p, _), v in matched.items() if k == "fog" and p == "original"),
                fog_ps5=sum(v for (k, p, _), v in matched.items() if k == p == "fog"),
                exhaust_4=matched[wp.TARGET, "original", 4], exhaust_1=matched[wp.TARGET, "original", 1],
                sampled=seen["sampled"], missed=sum(seen.values())-seen["sampled"])


def compact_summary(report):
    groups = report["candidates"] if report else {}
    fog = Counter(groups.get("fog", {}))
    exhaust = Counter(groups.get(wp.TARGET, {}))
    breath = Counter(groups.get("ped_breath", {}))
    counts = Counter()
    for stats in groups.values():
        counts.update(stats)
    values = dict(stream_samples=counts["samples"], stream_unresolved=report["totals"].get("unresolved", 0) if report else 0,
                  windows=counts["moving"]+counts["still"], consistent=counts["consistent"],
                  opposite=counts["opposite"], fog=fog["samples"], fog_zero=fog["zero"],
                  exhaust=exhaust["samples"], exhaust_zero=exhaust["zero"],
                  breath=breath["samples"], breath_gt1=breath["gt1"], breath_zero=breath["zero"],
                  breath_max=round(breath["max"], 6) if breath else "",
                  breath_moving=breath["moving"], moving_gt1=breath["moving_gt1_center"],
                  breath_zw_to_xy=breath["zw->xy"], breath_xy_to_zw=breath["xy->zw"])
    return values if report else dict.fromkeys(values, "")


def analyze(ce, root, runs, save=False):
    need(len({name for name, _ in runs}) == len(runs), "duplicate run")
    slots, programs = wp.registers(ce), phase_route.programs(ce)
    rules = phase_route.exhaust_rules(ce, wp.rules(wp.load(ce)[1]))
    catalog = phase_cadence.catalog(ce)
    results = []
    for name, mode in runs:
        folder = root / name
        trace = folder / "trace"
        need(not folder.is_symlink() and not trace.is_symlink(), "external trace")
        numbers, rows = captures(trace, slots, rules, programs)
        summary = check_route(name, mode, numbers, rows)
        cadence = None
        if (trace / "sprites.dat").exists():
            cadence = phase_cadence.analyze(trace, *catalog, cooldown=30)
        summary.update(compact_summary(cadence))
        if save:
            dest = folder / "phase-device.json"
            need(not dest.is_symlink(), "external report")
            data = dict(summary=summary, frames=numbers, draws=rows, cadence=cadence)
            dest.write_text(json.dumps(data, indent=2, allow_nan=False)+"\n")
        results.append(summary)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ce", required=True, type=Path)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--save", action="store_true")
    parser.add_argument("runs", type=selection, nargs="+")
    args = parser.parse_args()
    try:
        rows = analyze(args.ce, args.root, args.runs, args.save)
        out = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
        out.writeheader()
        out.writerows(rows)
    except (OSError, KeyError, TypeError, ValueError, csv.Error, zlib.error) as error:
        parser.error(str(error))
