"""Cross-check FoldBatch samples against the same session's private Present log."""
import argparse
import csv
import json
from pathlib import Path

import present

FIELDS = ("frame hr draws focused missing invalid limit overlaps group_draws groups hits "
          "repeat_savings source_bytes packed_bytes reused_bytes observer_ns "
          "missing_vb missing_ib missing_layout resets carried carry_bytes resident_bytes pack_ns").split()


def read_samples(stream, frames):
    data = csv.DictReader(stream)
    if data.fieldnames not in (FIELDS, FIELDS[:-4]):
        raise ValueError("unexpected batch header")
    samples = []
    for expected in range(30, len(frames) + 1, 30):
        row = next(data, None)
        if not row or None in row or not all(v and v.isdecimal() for v in row.values()):
            raise ValueError(f"incomplete sample at {expected}")
        s = {k: int(v) for k, v in row.items()}
        if "carried" not in s:  # Frame-local cache from the initial device control.
            s.update(carried=0, carry_bytes=0, resident_bytes=s["packed_bytes"], pack_ns=0)
        if (s["frame"] != expected or frames[expected] != (s["hr"], s["draws"])):
            raise ValueError(f"batch / Present mismatch at {expected}")
        if (not 0 <= s["hits"] + s["carried"] <= s["groups"] <= 512*(1+s["resets"]) + s["hits"]
                or not s["groups"] * 2 <= s["group_draws"] <= s["groups"] * 64
                or s["group_draws"] + s["missing"] > s["focused"]
                or not s["hits"] <= s["repeat_savings"] <= s["group_draws"] - s["groups"]
                or bool(s["hits"]) != bool(s["reused_bytes"])
                or bool(s["carried"]) != bool(s["carry_bytes"])
                or bool(s["groups"] - s["hits"] - s["carried"]) != bool(s["packed_bytes"])
                or s["source_bytes"] > 96 << 20 or s["resident_bytes"] > 16 << 20
                or s["packed_bytes"] + s["carry_bytes"] > (16 << 20) * (1+s["resets"])):
            raise ValueError(f"inconsistent cache accounting at {expected}")
        samples.append(s)
    if not samples or next(data, None) is not None:
        raise ValueError("empty or extra samples")
    return samples


def report(batch, profile, first=1, last=None):
    info = present.summarize(profile)
    if (not info["complete"] or info["skipped"] or info["failed"]
            or info["metadata"].get("batch_requested") != "1"):
        raise ValueError("require a complete, successful Present session with FoldBatch")
    profile.seek(0)
    frames = {int(r["frame"]): (int(r["hr"], 0), int(r["draws"]))
              for r in csv.DictReader(present.rows(profile, {}, []))}
    end = last if last is not None else len(frames)
    if not 1 <= first <= end <= len(frames):
        raise ValueError("invalid frame window")
    rows = [r for r in read_samples(batch, frames) if first <= r["frame"] <= end]
    if not rows:
        raise ValueError("no batch samples in the window")
    totals = {k: sum(r[k] for r in rows) for k in FIELDS
              if k not in ("frame", "hr", "source_bytes", "resident_bytes")}
    return dict(first=rows[0]["frame"], last=rows[-1]["frame"], samples=len(rows),
                peak_source_bytes=max(r["source_bytes"] for r in rows),
                peak_resident_bytes=max(r["resident_bytes"] for r in rows),
                peak_packed_bytes=max(r["packed_bytes"] for r in rows), **totals)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("profile", type=Path)
    parser.add_argument("--first", type=int, default=1)
    parser.add_argument("--last", type=int)
    args = parser.parse_args()
    with args.batch.open() as batch, args.profile.open() as profile:
        print(json.dumps(report(batch, profile, args.first, args.last), indent=2))
