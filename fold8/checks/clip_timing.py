"""Join FoldProfiler with simpleperf report-sample --show-callchain, CLOCK_MONOTONIC.

Only attribute samples from GTA4_Main inside the CE replay block rollover.
Do not infer a stall from a helper used elsewhere or from the nearest peak.
"""
import argparse
import csv
import json
from pathlib import Path
import re

import cadence
import present


def sample_window(stream, *, lab=False):
    header = {}
    row = None
    caller_file = None
    stamps, markers = [], []
    tids = set()
    main = resolved = 0
    for line in stream:
        if line.rstrip() in ("sample:", "lost_situation:"):
            if row is not None:
                if row["event_type"] != "cpu-clock:u":
                    raise ValueError("unexpected sample event")
                t = int(row["time"])
                stamps.append(t)
                if row["thread_name"] == "GTA4_Main":
                    tids.add(int(row["thread_id"]))
                    main += 1
                    if row["file"].endswith("/libgta4recomp.so"):
                        resolved += bool(re.fullmatch(r"L_[0-9A-F]{8}", row["symbol"]))
                        if row["symbol"] == "L_012E39E0":
                            row["rollover"] = True
                    if row["rollover"]:
                        markers.append(t)
            row = {"rollover": False} if line.startswith("sample:") else None
            caller_file = None
        elif line.startswith("    "):
            if line.startswith("    file: "):
                caller_file = line.strip()
            elif (row is not None and line.strip() == "symbol: L_012E39E0" and
                  caller_file and caller_file.endswith("/libgta4recomp.so")):
                row["rollover"] = True
            elif line.startswith("    vaddr_in_file: "):
                caller_file = None
        elif line.startswith("  ") and ": " in line:
            key, value = line[2:].rstrip("\r\n").split(": ", 1)
            if row is None:
                header[key] = value
            else:
                row[key] = value
    expected = cadence.LAB_PACKAGE if lab else cadence.PACKAGE
    if (header.get("app_package_name") != expected or
            header.get("event_type") != "cpu-clock:u" or header.get("trace_offcpu") != "false" or
            header.get("lost_count") != "0" or int(header.get("sample_count", -1)) != len(stamps)
            or row is not None or len(tids) != 1 or not resolved):
        raise ValueError("incomplete or unsymbolized game profile")
    return min(stamps), max(stamps), main, resolved, sorted(markers)


def report(profile, samples, *, lab=False):
    info = present.summarize(profile)
    if (not info["complete"] or info["pauses"] or info["failed"] or info["skipped"] or
            info["thread_changes"] or len(info["paths"]) != 1 or
            any(o["paused"] for o in info["outliers"])):
        raise ValueError("require a complete unpaused single-path session")
    first, last, main, resolved, markers = sample_window(samples, lab=lab)
    profile.seek(0)
    frames = [(int(r["start_ns"]), int(r["frame"])) for r in csv.DictReader(present.rows(profile, {}, []))
              if first <= int(r["start_ns"]) <= last]
    if len(frames) < 2:
        raise ValueError("no whole interval in sample window")
    index = slow = marked = both = 0
    events = []
    for (a, _), (b, frame) in zip(frames, frames[1:]):
        while index < len(markers) and markers[index] < a:
            index += 1
        start = index
        while index < len(markers) and markers[index] < b:
            index += 1
        n = index-start
        long = b-a > present.SLOW
        slow += long
        marked += bool(n)
        both += bool(n) and long
        if n or long:
            events.append(dict(frame=frame, gap_ns=b-a, samples=n,
                               first_offset_ns=markers[start]-a if n else None,
                               last_offset_ns=markers[index-1]-a if n else None))
    return dict(first=frames[0][1], last=frames[-1][1], intervals=len(frames)-1,
                duration_ns=frames[-1][0]-frames[0][0], main_samples=main, resolved_guest=resolved,
                rollover_samples=len(markers), over_50ms=slow, with_rollover=marked,
                over_50ms_with_rollover=both, events=events)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument("samples", type=Path)
    parser.add_argument("--lab", action="store_true", help="require the isolated Lab package")
    args = parser.parse_args()
    try:
        with args.profile.open() as profile, args.samples.open() as samples:
            print(json.dumps(report(profile, samples, lab=args.lab), indent=2))
    except (OSError, KeyError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
