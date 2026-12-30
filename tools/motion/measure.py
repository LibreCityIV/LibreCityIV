"""Measure one labelled foot with its support and leg, without changing the source.

No argument runs synthetic controls. For private data use --csv file.csv. The
first columns are motion_contact.HEADER. Append world-space hip, knee, ankle
and an independent 0/1 eligibility flag. Start a new file at actor replacement.
"""
import argparse
import csv
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "fold8/checks"))
import foot_roll
import motion_contact

HEADER = motion_contact.HEADER + [joint+axis for joint in ("hip_", "knee_", "ankle_")
                                  for axis in "xyz"] + ["eligible"]
MODES = {"air": 0, "heel": 1, "toe": 2, "both": 3}


def compile_filter(where):
    exe = where / "pose-filter"
    subprocess.run(["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-O2",
                    HERE / "pose_filter.cpp", "-o", exe], check=True)
    return exe


def subtract(a, b):
    return [x-y for x, y in zip(a, b, strict=True)]


def fixture(steps, first, slip):
    """Fit two equal-length segments to the existing heel/toe test on a moving support."""
    for row in foot_roll.roll(steps, first, slip):
        toe, heel = [motion_contact.local(row[k:k+3], row[4:7], row[7:11]) for k in (11, 14)]
        x, _, z = subtract(toe, heel)
        c, s = x / foot_roll.LENGTH, z / foot_roll.LENGTH
        ankle = [heel[0]+.06*c-.08*s, 0, heel[2]+.06*s+.08*c]
        hip = [.85, 0, .92]
        dx, _, dz = subtract(ankle, hip)
        r = math.hypot(dx, dz)
        h = math.sqrt(.46**2 - r*r/4)
        knee = [hip[0]+dx/2-h*dz/r, 0, hip[2]+dz/2+h*dx/r]
        yield row + [x for point in (hip, knee, ankle) for x in foot_roll.world(row, *point)] + [1]


def evaluate(exe, rows):
    """Never infer a plant, a gap-free trace, or an eligible frame from velocity."""
    surfaces, stream, before, limbs = {}, [], [], []
    excluded = 0
    for row in rows:
        if len(row) != len(HEADER) or row[2] not in MODES or str(row[26]) not in ("0", "1"):
            raise ValueError("invalid contact, eligibility, or column count")
        i, t = int(row[0]), float(row[1])
        values = list(map(float, row[4:26]))
        if i < 0 or i >= 2**64 or not math.isfinite(t) or not all(map(math.isfinite, values)):
            raise ValueError("invalid sample")
        # Give each external lifetime ID a distinct local integer.
        surface = str(row[3]).strip()
        if not surface:
            raise ValueError("missing support identity")
        sid = surfaces.setdefault(surface, len(surfaces)+1)
        before.append([i, t, row[2], surface] + values[:13])
        limbs.append(values[13:])
        excluded += int(row[26]) == 0
        stream.append(" ".join(map(str, (i, t, MODES[row[2]], sid, row[26], *values))))
    source = motion_contact.analyze(before)
    result = subprocess.run([exe], input="\n".join(stream)+"\n", capture_output=True,
                            check=True, text=True, timeout=30)
    after = []
    error = shift = 0.
    limited = resets = singular = 0
    for i, (row, pose, line) in enumerate(zip(before, limbs, result.stdout.splitlines(), strict=True)):
        numbers = list(map(float, line.split()))
        if len(numbers) != 15 or not all(map(math.isfinite, numbers)):
            raise ValueError("invalid output")
        after.append(row[:11] + numbers[:6])
        hip, knee, ankle = pose[:3], pose[3:6], pose[6:9]
        new_knee, new_ankle = numbers[6:9], numbers[9:12]
        for a,b,c,d in ((hip,knee,hip,new_knee), (knee,ankle,new_knee,new_ankle),
                        (row[11:14], row[14:17], numbers[:3], numbers[3:6])):
            error = max(error, abs(math.dist(a,b)-math.dist(c,d)))
        shift = max(shift, math.dist(ankle, new_ankle))
        resets += int(numbers[12] and i > 0)
        limited += int(numbers[13])
        singular += int(numbers[14])
    adjusted = motion_contact.analyze(after)
    return dict(samples=len(before), complete=source["complete"] and adjusted["complete"],
                resets=resets, excluded=excluded, limited=limited, singular=singular,
                peak_ankle_m=shift, length_error_m=error, before=source, after=adjusted)


def controls(exe):
    report = []
    for name, steps in foot_roll.STEPS.items():
        for first in ("heel", "toe"):
            for mm in (0, 20, 50):
                result = evaluate(exe, fixture(steps, first, mm/1000))
                row = {k:v for k,v in result.items() if k not in ("before", "after")}
                for side in ("before", "after"):
                    phases = result[side]["phases"]
                    row[side+"_mm"] = max(p["drift_m"] for p in phases)*1000
                report.append(dict(rate=name, first=first, slip_mm=mm, **row))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        exe = compile_filter(Path(work))
        if args.csv:
            with args.csv.open(newline="", encoding="utf-8-sig") as src:
                rows = csv.reader(src, strict=True)
                if next(rows, []) != HEADER:
                    parser.error("expected " + ",".join(HEADER))
                result = evaluate(exe, rows)
                print(json.dumps(result, indent=2, allow_nan=False))
                return 0 if result["complete"] else 1
        print(json.dumps(controls(exe), indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, csv.Error, subprocess.SubprocessError, OverflowError) as exc:
        sys.exit(f"invalid input or probe failure: {exc}")
