"""Validate the PS12 A/B readbacks for the same frames as FoldBatch check."""
import argparse
import csv
from pathlib import Path
import re
import sys

import launch_stop
import shadow_gate


def pixels(lines, frames):
    rows = []
    for line in lines:
        if "Fold8PostCheck:" not in line:
            continue
        found = re.fullmatch(r"frame=(\d+) pixels=(\d+) diff=(\d+) varied=(\d+)",
                             line.partition("Fold8PostCheck:")[2].strip())
        if not found:
            raise ValueError("unverified draw")
        frame, size, diff, varied = map(int, found.groups())
        if size != 2040*1540 or diff or not 0 < varied < size:
            raise ValueError(f"invalid or differing PS12 output for frame {frame}")
        rows.append(dict(frame=frame, pixels=size, diff=diff, varied=varied))
    if not frames or [r["frame"] for r in rows] != frames:
        raise ValueError("missing, duplicate or unmatched readbacks")
    return rows


def check(root):
    path, = root.glob("fold-shadow-*.csv")
    shadow = shadow_gate.report(path.read_bytes())
    lines = (root/"run.log").read_text(errors="replace").splitlines()
    launch_stop.verify(lines)
    if (shadow["stencil_diff"] or not any("Fold8Post: PS12 center=1 " in s for s in lines)
            or not any("Fold8Post: PS12 center=0 " in s and "force=1" in s for s in lines)):
        raise ValueError("expected identical shadows, active PS12 and forced original")
    return pixels(lines, shadow["frames"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    records = check(parser.parse_args().root)
    writer = csv.DictWriter(sys.stdout, fieldnames=records[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
