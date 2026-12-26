"""Join one FoldBatch ABBA session, FoldProfiler, shadow and GPU phase timings.

Output only aggregate CSV. GPU timestamps include potential gaps in the queue.
The start is the first RT0 transition. The final marker precedes DXVK Present.
"""
import argparse
import csv
from pathlib import Path
from statistics import mean, median
import sys

import batch_perf


FIELDS = ("frame rt_ticks begin_ticks c1_ticks c2_ticks c3_ticks end_ticks "
          "backbuffer_ticks present_ticks frequency_hz disjoint backbuffer valid").split()
METRICS = ("rt_to_present", "before_shadows", "shadows", "c1", "c2", "c3", "c4",
           "after_shadows", "to_backbuffer", "backbuffer_to_present")


def samples(phases, gpu, required):
    gpu.seek(0)
    shadow = {int(r["frame"]): {k: int(v) for k, v in r.items()}
              for r in csv.DictReader(gpu, strict=True)}
    table = csv.reader(phases, strict=True)
    if next(table, None) != FIELDS:
        raise ValueError("unexpected phase header")
    valid, seen, rates = {}, set(), set()
    for fields in table:
        if (len(fields) != len(FIELDS) or
                any(not s.isascii() or not s.isdecimal() or int(s) >= 1 << 64 for s in fields)):
            raise ValueError(f"invalid phase row {table.line_num}")
        frame, rt, start, c1, c2, c3, end, bb, stop, hz, jump, found, ok = map(int, fields)
        if frame not in shadow or frame in seen:
            raise ValueError("unmatched or repeated phase frame")
        seen.add(frame)
        row = shadow[frame]
        if ((start, end, hz, jump) != tuple(row[k] for k in
                ("begin_ticks", "end_ticks", "frequency_hz", "disjoint")) or
                found > 1 or ok > 1 or (not found and bb)):
            raise ValueError("inconsistent shadow or phase samples")
        if not ok:
            continue
        if (not row["valid"] or jump or not hz or
                not rt <= start < c1 < c2 < c3 < end <= stop or
                (found and not end <= bb <= stop)):
            raise ValueError("invalid or reversed GPU markers")
        rates.add(hz)
        values = (stop-rt, start-rt, end-start, c1-start, c2-c1, c3-c2, end-c3,
                  stop-end, bb-end if found else None, stop-bb if found else None)
        valid[frame] = {key: (ticks*1_000_000_000+hz//2)//hz if ticks is not None else None
                        for key, ticks in zip(METRICS, values)}
    if len(rates) != 1:
        raise ValueError("missing or changing GPU timestamp frequency")
    if seen != shadow.keys() or not required <= valid.keys() or 100*len(valid) < 99*len(shadow):
        raise ValueError(f"phase coverage incomplete, measured {len(required & valid.keys())}/{len(required)}")
    return valid


def summarize(block, mode, rows, available, expected):
    result = dict(block=block, enabled=mode, frames=len(rows), valid_total=available,
                  expected_total=expected,
                  backbuffer_frames=sum(r["to_backbuffer"] is not None for r in rows))
    for key in METRICS:
        values = sorted(r[key] for r in rows if r[key] is not None)
        # A partial identification of the backbuffer must not silently change
        # which frames contribute to a mean relative to the parent interval.
        complete = len(values) == len(rows)
        result[key+"_ms"] = mean(values)/1e6 if complete else None
        result[key+"_p50_ms"] = median(values)/1e6 if complete else None
        result[key+"_p95_ms"] = values[(95*len(values)-1)//100]/1e6 if complete else None
    result["shadow_share_pct"] = 100*result["shadows_ms"]/result["rt_to_present_ms"]
    return result


def report(batch, profile, gpu, phases, block_frames=150, warmup=30, cycles=2):
    source = batch_perf.report(batch, profile, block_frames, warmup, cycles, gpu=gpu)
    blocks = source["blocks"]
    ranges = [range(b["first"], b["last"]+1) for b in blocks]
    required = {i for ids in ranges for i in ids}
    data = samples(phases, gpu, required)
    expected = source["gpu"]["expected"]
    if 100*len(data) < 99*expected:
        raise ValueError("less than 99% valid phase measurements")
    modes = [[], []]
    out = []
    for block, frames in zip(blocks, ranges):
        rows = [data[i] for i in frames]
        mode = block["enabled"]
        modes[mode].extend(rows)
        out.append(summarize(block["block"], mode, rows, len(data), expected))
    for mode, rows in enumerate(modes):
        out.append(summarize("all", mode, rows, len(data), expected))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("profile", type=Path)
    parser.add_argument("--gpu", type=Path, required=True)
    parser.add_argument("--phases", type=Path, required=True)
    args = parser.parse_args()
    try:
        with args.batch.open() as batch, args.profile.open() as profile, \
                args.gpu.open() as gpu, args.phases.open() as phases:
            rows = report(batch, profile, gpu, phases)
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(exc.strerror if isinstance(exc, OSError) else str(exc))
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()})


if __name__ == "__main__":
    main()
