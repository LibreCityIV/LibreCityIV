"""Intersect CE vtable targets with observed IR counters from the two integrated GEN runs.

Patterns overlap. A nonzero counter proves activity at an address, not a call
through a specific vtable, a class instance count, or time spent there.
"""
import argparse
import csv
import json
from pathlib import Path
import re
import subprocess
import sys

import archive
import pgo
import pgo_coverage as coverage
from stack_cost import RTTI, unique_types

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"
PATTERNS = ("NmRs NmRsCBU CTask.*NM CTask CTaskComplexMove CTaskComplexCombat CTaskComplexCar "
            "CEvent CCamScriptInstruction CCam(?!ScriptInstruction) CPed$ CVehicle$ CAutomobile$ "
            "GjkPairDetector phBound fragInst aud crmtRequest crAnimChannel CLoader grc fiDevice "
            "CIkManager GtaThread").split()
FIELDS = ("pattern classes vtables targets single_owner_targets "
          "active_run1 active_run2 active_merged classes_active_merged").split()


def report(tables, run1, run2, merged):
    # Determine ownership globally, including structs and out-of-scope types.
    owners = unique_types(tables)
    for pattern in PATTERNS:
        selected = [t for t in tables if t["class_name"].startswith(".?AV") and
                    re.match(pattern, t["class_name"][4:].partition("@")[0])]
        names = {t["class_name"] for t in selected}
        targets = {"L_" + m[2:] for t in selected for m in t["methods"]}
        unique = targets & owners.keys()
        yield (pattern, len(names), len(selected), len(targets), len(unique),
               len(unique & run1), len(unique & run2), len(unique & merged),
               len({owners[m] for m in unique & merged}))


def activity(profile, raw, tables):
    expected = json.loads((EVIDENCE / "integrated-pgo.json").read_bytes())
    manifest = pgo.read(profile)
    if (len(raw) != 2 or len(manifest["runs"]) != 2 or
            {p.name: pgo.digest(p) for p in raw} != manifest["runs"] or
            manifest["sha256"] != expected["profile_sha256"] or
            manifest["signature"] != expected["signature"] or
            manifest["build_id"] != expected["training_build_id"] or not expected["checked_sum"]):
        raise ValueError("expected the integrated GEN profile and its two original runs")
    tool = archive.toolchain() / "llvm-profdata"

    def load(path):
        pgo.check_run(tool, path, manifest["build_id"])
        rows = coverage.parse(subprocess.check_output(
            [tool, "show", "--all-functions", "--counts", path], text=True))
        pgo.check_dispatch(sorted(rows))
        return rows

    sessions = [load(p) for p in sorted(raw, key=lambda p: p.name)]
    merged = load(profile)
    coverage.verify_sum(merged, sessions)
    if (list(map(coverage.summarize, sessions)) != expected["sessions"] or
            coverage.summarize(merged) != expected["merged"]):
        raise ValueError("incorrect GEN session order or coverage")
    if any(m[2:] not in merged for t in tables for m in t["methods"]):
        raise ValueError("vtable target absent from CE dispatch")
    return [{"L_" + va for va, (_, counts) in rows.items() if any(counts)}
            for rows in (*sessions, merged)]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument("raw", nargs=2, type=Path)
    args = parser.parse_args()
    try:
        tables = json.loads(RTTI.read_bytes())["vtables"]
        rows = list(report(tables, *activity(args.profile, args.raw, tables)))
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(FIELDS)
    out.writerows(rows)
