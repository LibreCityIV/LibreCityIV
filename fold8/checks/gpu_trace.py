"""Summarize private Turnip pass records and Fold8 DXVK counter batches.

Use the same start/end fields as the earlier Reference 150 passes.py. Per-pass
times exclude gaps between passes. A thread's DXVK endFrame is not a GPU
clock, so these two streams are never joined by line number.
"""
import argparse
from collections import Counter
import csv
from pathlib import Path
import re
import sys

FIELDS = ("frames passes full four loads stores discards copies inline_tries "
          "active eligible no_m10 layout inlined").split()
ROW = re.compile(r"^\s*(\d+)\s+[+-]?\d+:\s*(start|end)_render_pass\s+(.*)$")
KEY = re.compile(r"(?:^|,\s*)([A-Za-z_]\w*)=")


def fields(text):
    keys = list(KEY.finditer(text))
    return {k[1]: text[k.end():keys[i+1].start() if i+1 < len(keys) else None].strip()
            for i, k in enumerate(keys)}


def passes(lines):
    opened = None
    last = 0
    for line in lines:
        if line.startswith(("+----- NS", "ELAPSED:")) and opened:
            raise ValueError("unclosed pass in batch")
        if "_render_pass" not in line:
            continue
        row = ROW.fullmatch(line.rstrip("\n"))
        if not row:
            raise ValueError("malformed Turnip pass")
        stamp = int(row[1])
        if row[2] == "start":
            if opened or stamp < last:
                raise ValueError("overlapping or unordered passes")
            opened = stamp, fields(row[3])
        else:
            if not opened or stamp <= opened[0]:
                raise ValueError("unpaired pass")
            start, first = opened
            end = fields(row[3])
            mode = {"true": "gmem", "false": "sysmem"}[end["tiledRender"]]
            w, h, draws = int(first["width"]), int(first["height"]), int(end["drawCount"])
            if min(w, h) <= 0 or draws < 0:
                raise ValueError("invalid render pass")
            yield w, h, int(first.get("attachment_count", 0)), mode, draws, stamp-start
            last = stamp
            opened = None
    if opened:
        raise ValueError("truncated trace")


def batches(lines):
    algorithms = set()
    for line in lines:
        if "TU_AUTOTUNE: Algorithm: " in line:
            algorithms.add(line.split("TU_AUTOTUNE: Algorithm: ")[1].split(",")[0])
        if "Fold8Pass: v1 " not in line:
            continue
        nums = list(map(int, line.split("Fold8Pass: v1 ")[1].split()))
        if len(nums) != len(FIELDS) or min(nums) < 0 or nums[0] != 30:
            raise ValueError("malformed DXVK counters")
        data = dict(zip(FIELDS, nums))
        if not (data["four"] <= data["full"] <= data["passes"] and
                data["inlined"] <= data["eligible"] <= data["active"] <=
                data["inline_tries"] <= data["copies"] and
                max(data["no_m10"], data["layout"]) <= data["eligible"]):
            raise ValueError("inconsistent DXVK counters")
        if len(algorithms) != 1:
            raise ValueError("missing or inconsistent Turnip algorithm")
        yield next(iter(algorithms)), data


def aggregate(root):
    with (root/"run.log").open(errors="replace") as log:
        records = list(batches(log))
    if not records or len({a for a, _ in records}) != 1:
        raise ValueError("no coherent DXVK stream")
    for group, test in (("all", lambda d: True), ("four_each", lambda d: d["four"] == d["frames"])):
        rows = [d for _, d in records if test(d)]
        if rows:
            yield dict(run=root.name, algorithm=records[0][0], group=group,
                       **{k: sum(row[k] for row in rows) for k in FIELDS})


def families(source):
    groups = {}
    for w, h, attachments, mode, draws, duration in passes(source):
        row = groups.setdefault((w, h, attachments, mode), Counter())
        row.update(count=1, ns=duration, draws=draws)
    if not groups:
        raise ValueError("empty trace")
    for (w, h, attachments, mode), row in sorted(groups.items(), key=lambda x: -x[1]["ns"]):
        yield dict(width=w, height=h, attachments=attachments, mode=mode, **row)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--logs", nargs="+", type=Path)
    source.add_argument("--trace", type=Path)
    args = parser.parse_args()
    if args.trace:
        with args.trace.open() as stream:
            rows = list(families(stream))
    else:
        rows = [row for root in args.logs for row in aggregate(root)]
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
