"""Reproduce the historical cutout and particle survey as CSV.

Blank cutout fields mean no register audit. Histograms use value=count.
An eligible particle draw has a matching upload, not necessarily phase data.
"""
import argparse
from collections import Counter
import csv
from hashlib import sha256
from pathlib import Path
import sys
from zipfile import BadZipFile

import alpha_draws
from depth import need
import frame_diff
import phase_inputs
import visual_archive
import visual_shaders


EXTRA = [f"run{i}" for i in range(14, 23)] + ["compare-ftz/A", "compare-ftz/B", "compare-ftz/B2"]


def histogram(values):
    return " ".join(f"{key}={count}" for key, count in sorted(Counter(values).items()))


def phase(path, run, scene=""):
    events = frame_diff.read(path)
    frame = events[0].frame
    need(frame == int(path.stem), "frame number mismatch")
    draws = phase_inputs.audit(events)
    return dict(run=run, scene=scene, frame=frame, draws=events[-1].args[0],
                bin_sha256=sha256(path.read_bytes()).hexdigest(),
                phase_draws=len(draws), phase_vertices=sum(d["vertices"] for d in draws),
                eligible=sum(d["eligible"] for d in draws),
                phase_status=histogram(d["status"] for d in draws))


def archive_row(src, row, candidates):
    trace, regs = src.with_suffix(".bin"), src.with_suffix(".regs")
    result = phase(trace, row["run"], row["scene"])
    result["regs_sha256"] = sha256(regs.read_bytes()).hexdigest()
    need(all(result[k] == row[k] for k in ("bin_sha256", "regs_sha256"))
         and result["draws"] == int(row["draws"]), "archive reference mismatch")
    audit = alpha_draws.audit(trace, candidates, regs)
    groups = audit["groups"]
    result.update(alpha_groups=len(groups), color=audit["color"], cascade=audit["cascade"],
                  s0_count=audit["s0_count"])
    for role in ("color", "cascade"):
        result[f"{role}_c39_x"] = histogram(f"{d['ps_c39_x']:.9g}" for g in groups for d in g[role])
    return result


def survey(fxc, frames, extra=None):
    files, candidates = visual_shaders.index(fxc)
    need(len(files) == 102 and "gta_cutout_fence.fxc" in files, "expected full CE NV8 directory")
    rows = []
    with visual_archive.REFERENCE.open(newline="") as stream:
        for row in csv.DictReader(stream):
            with visual_archive.inputs(frames, row) as src:
                rows.append(archive_row(src, row, candidates))
    need(len(rows) == 8, "expected eight reference frames")
    if extra:
        for run in EXTRA:
            for path in sorted((extra / run / "trace").glob("[0-9]*.bin")):
                need(path.stem.isdecimal() and path.resolve().is_relative_to(extra.resolve()),
                     "invalid extra frame path")
                rows.append(phase(path, run))
        need(len(rows) > 8, "no additional frames found")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fxc", type=Path, required=True, help="complete CE win32_30_nv8 directory")
    parser.add_argument("--frames", type=Path, required=True, help="Frames directory or Frames.zip")
    parser.add_argument("--extra", type=Path, help="parent of run14..22 and compare-ftz")
    args = parser.parse_args()
    try:
        rows = survey(args.fxc, args.frames, args.extra)
        writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    except (OSError, ValueError, csv.Error, BadZipFile) as exc:
        parser.error(str(exc))
