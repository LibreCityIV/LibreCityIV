"""Choose one private marker from normal, complete walks of the SAME APK.

Without --post-check choose fold-autotune. With --post-check choose
fold-gpu-trace (use or default) for the PS12 build, using its readbacks.
No device access or writes to installed preferences.
"""
import argparse
import csv
import math
from pathlib import Path
import re
import sys

import cadence
import ce_fold_ab
import gpu_post_check
import road


MODES = ("default", "bandwidth", "profiled", "profiled_imm", "prefer_gmem", "prefer_sysmem")


def identity(root):
    # The APK hash comes from the install check on the host. The tuning
    # option comes from inside the process, after parsing the private marker.
    launch = root.with_suffix(".log").read_text()
    hashes = re.findall(r"^target ([a-f0-9]{64})$", launch, re.M)
    if len(hashes) != 1 or "matched settings on temporary copy" not in launch:
        raise ValueError("missing installed APK hash or matched settings")
    return hashes[0], (root/"game.cfg").read_bytes()


def controls(log, post):
    controls = re.findall(r"Fold8 GPU autotune=(\w+) trace=(\w+)", log)
    if post and all(s not in log for s in ("Fold8 GPU", "Fold8Post", "Fold8Shader", "Fold8Pass:")):
        # With both markers absent the loader leaves the environment alone.
        return "center", "default"
    if len(controls) != 1 or controls[0][0] not in MODES or controls[0][1] != "use":
        raise ValueError("expected one normal shader run without tracing")
    cse = re.findall(r"Fold8Shader: capture=0 applied=(\d+) skipped=\d+ saved=0 failed=(\d+)", log)
    center = bool(re.search(r"Fold8Post: PS12 center=1 n=\d+ c79.w=3f800000 force=0", log))
    if bool(cse) == center or (cse and (any(int(e) for _, e in cse) or not any(int(n) for n, _ in cse))):
        raise ValueError("ambiguous or missing shader activity")
    if post:
        if not center or controls != [("default", "use")] or "Fold8PostCheck:" in log:
            raise ValueError("expected PS12 without readback or driver overrides")
        return "center", "use"
    return ("center" if center else "cse"), controls[0][0]


def training(root, post=False):
    log = (root/"run.log").read_text(errors="replace")
    shader, mode = controls(log, post)
    info = ce_fold_ab.analyze(root)
    if (not info["clean_stop"] or info["window_first_c"] is None or
            info["session_status_max"] >= 3 or info["session_peak_c"] >= 45):
        raise ValueError("incomplete or hot run")
    return dict(apk=identity(root), shader=shader, mode=mode,
                start=info["window_first_c"], skin_source=info["skin_source"],
                rows=list(road.analyze(root, False)))


def select(runs):
    # Do not recommend a policy based on one lucky part of a route, or
    # convert a frequency change alone into a GPU cost improvement.
    if (len(runs) < 2 or runs[0]["mode"] != "default" or
            len({r["mode"] for r in runs}) != len(runs)):
        raise ValueError("expected default followed by distinct overrides")
    base = runs[0]
    best = base
    for run in runs:
        if (run["apk"] != base["apk"] or run["shader"] != base["shader"] or
                run["skin_source"] != base["skin_source"] or abs(run["start"]-base["start"]) > 1 or
                [r["section"] for r in run["rows"]] != ["all", "first_half", "second_half"]):
            raise ValueError("incomparable controls")
        improved = True
        for row, ref in zip(run["rows"], base["rows"]):
            cycles = row["gpu_mcycles_per_display"]
            if not cycles or not math.isfinite(cycles) or cycles <= 0:
                raise ValueError("missing or invalid cycles")
            improved &= (cycles < ref["gpu_mcycles_per_display"] and
                         row["over_49_9_ms"] <= ref["over_49_9_ms"] and
                         round(row["p99_ms"], 3) <= round(ref["p99_ms"], 3) and
                         row["target_pct"] >= ref["target_pct"])
        if improved and run["rows"][0]["gpu_mcycles_per_display"] < best["rows"][0]["gpu_mcycles_per_display"]:
            best = run
    return best["mode"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", type=Path, nargs="+")
    parser.add_argument("--post-check", type=Path, help="PS12 readback directory, then plain and use walks")
    parser.add_argument("--csv", action="store_true", help="print records instead of marker")
    args = parser.parse_args()
    cadence.same_package(args.roots)
    runs = [training(p, bool(args.post_check)) for p in args.roots]
    if args.post_check:
        gpu_post_check.check(args.post_check)
        if identity(args.post_check) != runs[0]["apk"]:
            raise ValueError("readback APK or game settings differ")
    mode = select(runs)
    if not args.csv:
        print(mode)
        return
    keys = ("run", "section", "n", "gpu_mcycles_per_display", "target_pct", "p99_ms", "over_49_9_ms")
    writer = csv.DictWriter(sys.stdout, fieldnames=("mode", *keys, "selected"), lineterminator="\n")
    writer.writeheader()
    for r in runs:
        for row in r["rows"]:
            writer.writerow(dict(mode=r["mode"], **{k: row[k] for k in keys}, selected=int(r["mode"] == mode)))


if __name__ == "__main__":
    main()
