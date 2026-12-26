"""Verify the training inputs and report CE IR counter coverage without raw profiles."""
import argparse
import json
from pathlib import Path
import re
import subprocess

import archive
import pgo
from tools.lift.hot_registers import HOT_FUNCTIONS


def parse(text):
    rows = {}
    pattern = (r"^  L_([0-9A-F]{8}):\n    Hash: (0x[0-9a-f]+)\n"
               r"    Counters: (\d+)\n    Block counts: \[([0-9, ]+)\]$")
    for va, cfg, n, counts in re.findall(pattern, text, re.M):
        values = tuple(map(int, counts.split(",")))
        if va in rows or len(values) != int(n) or not values:
            raise ValueError(f"{va}: duplicate or incomplete counter vector")
        rows[va] = cfg, values
    if not rows or "Instrumentation level: IR" not in text:
        raise ValueError("expected an IR profile with CE functions")
    return rows


def verify_sum(combined, sources):
    if not sources or any(src.keys() != combined.keys() for src in sources):
        raise ValueError("different functions or no training sessions")
    for va, (cfg, values) in combined.items():
        if any(s[va][0] != cfg or len(s[va][1]) != len(values) for s in sources):
            raise ValueError(f"{va}: inconsistent training CFG")
        if tuple(map(sum, zip(*(s[va][1] for s in sources)))) != values:
            raise ValueError(f"{va}: merged counts differ from the sum of sessions")


def summarize(rows):
    # IR instrumentation counts selected CFG edges. A nonzero counter proves
    # activity but the sum of a function's counters is not a call count.
    active = {va for va, (_, values) in rows.items() if any(values)}
    return dict(functions=len(rows), with_nonzero_counter=len(active),
                reviewed_hot_active=len(active.intersection(HOT_FUNCTIONS)),
                counters=sum(len(v) for _, v in rows.values()),
                nonzero_counters=sum(x != 0 for _, v in rows.values() for x in v))


def audit(profile, raw):
    manifest = pgo.read(profile)
    if not raw or len(raw) != len(manifest["runs"]) or {
            p.name: pgo.digest(p) for p in raw} != manifest["runs"]:
        raise ValueError("expected exactly the raw inputs from the merge manifest")
    tool = archive.toolchain() / "llvm-profdata"

    def load(path):
        pgo.check_run(tool, path, manifest["build_id"])
        rows = parse(subprocess.check_output([tool, "show", "--all-functions", "--counts", path],
                                             text=True))
        pgo.check_dispatch(sorted(rows))
        return rows

    combined = load(profile)
    sessions = [load(p) for p in raw]
    verify_sum(combined, sessions)
    return dict(training_build_id=manifest["build_id"], profile_sha256=manifest["sha256"],
                signature=manifest["signature"], sessions=list(map(summarize, sessions)),
                merged=summarize(combined), checked_sum=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument("raw", nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.profile, args.raw), indent=2))
