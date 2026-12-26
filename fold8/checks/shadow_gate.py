"""Require four matching nonempty R32F and INTZ depth passes per requested frame.

Stencil is counted separately because the pass does not use or clear it.
The input is the unmodified CSV from fold8_shadow_check.h.
"""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

FIELDS = ("frame pass draws groups saved read_ok r32_nonempty_a r32_nonempty_b "
          "z24_nonempty_a z24_nonempty_b r32_diff z24_diff stencil_diff "
          "r32_invalid_a r32_invalid_b match").split()
PIXELS = 1024*1024


def report(data, frames=3):
    if frames < 1:
        raise ValueError("expected frame count must be positive")
    reader = csv.reader(io.StringIO(data.decode("ascii")), strict=True)
    if next(reader, None) != FIELDS:
        raise ValueError("unexpected shadow check header")
    numbers, passes = [], []
    for i, fields in enumerate(reader):
        if (len(fields) != len(FIELDS) or
                any(not v.isdecimal() or int(v) > 0xffffffff for v in fields)):
            raise ValueError(f"invalid shadow check row {i+2}")
        row = dict(zip(FIELDS, map(int, fields)))
        frame, index = row["frame"], row["pass"]
        where = f"frame {frame}, pass {index}"
        if i >= frames*4 or not frame or index != i%4+1:
            raise ValueError(f"unexpected {where}")
        if index == 1:
            if numbers and numbers[-1] >= frame:
                raise ValueError(f"duplicate or out-of-order {where}")
            numbers.append(frame)
        if numbers[-1] != frame:
            raise ValueError(f"incomplete shadow map set before {where}")
        if row["read_ok"] != 1:
            raise ValueError(f"readback failed at {where}")
        groups, saved = row["groups"], row["saved"]
        if not groups or not groups <= saved <= 63*groups or groups+saved > row["draws"]:
            raise ValueError(f"missing or invalid merged groups at {where}")
        # R32F nonempty compares against the first pixel. Depth compares against clear depth.
        for key, limit in (("r32_nonempty", PIXELS-1), ("z24_nonempty", PIXELS)):
            if not 0 < row[key+"_a"] == row[key+"_b"] <= limit:
                raise ValueError(f"invalid {key} coverage at {where}")
        if row["stencil_diff"] > PIXELS:
            raise ValueError(f"invalid stencil count at {where}")
        for key in ("r32_diff", "z24_diff", "r32_invalid_a", "r32_invalid_b"):
            if row[key]:
                raise ValueError(f"{key}={row[key]} at {where}")
        if row["match"] != 1:  # Includes the native check for variation in D24.
            raise ValueError(f"native comparison rejected {where}")
        passes.append(row)
    if len(passes) != 4*frames:
        raise ValueError(f"expected {4*frames} passes, found {len(passes)}")
    totals = {k: sum(row[k] for row in passes) for k in FIELDS
              if k not in ("frame", "pass", "read_ok", "match", "stencil_diff")}
    return dict(match=True, frames=numbers, passes=len(passes), pixels_per_format=PIXELS*len(passes),
                totals=totals, min_r32_nonempty=min(r["r32_nonempty_a"] for r in passes),
                min_z24_nonempty=min(r["z24_nonempty_a"] for r in passes),
                stencil_diff=sum(r["stencil_diff"] for r in passes),
                csv_sha256=hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--frames", type=int, default=3, help="expected number of requested frames")
    args = parser.parse_args()
    try:
        result = report(args.csv.read_bytes(), args.frames)
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
