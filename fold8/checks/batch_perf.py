"""Compare ABBA blocks from one FoldBatch run with the same session's FoldProfiler.

Each block drops its own warmup. Counters cover every retained frame. Timing
covers only adjacent starts within a block, even when the next block keeps
the same mode. Differences are B (enabled) minus A (baseline), in ns.
Optional GPU measurements cover every retained frame, independent of the
order in which the timestamp queries completed. Only warmup can have gaps.
"""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
from statistics import median

import present

FIELDS = "frame block enabled hr draws focused groups saved_draws errors".split()
VALIDATION = ("shader_checks", "stream_checks", "state_checks", "layout_checks", "pack_ns")
CPU_STAGES = ("admit_cpu_ns", "sources_cpu_ns", "pack_cpu_ns", "upload_cpu_ns", "send_cpu_ns")
REJECTED = ("reject_sources", "reject_pack", "reject_upload", "reject_bind")
SAMPLED = ("cpu_sample", "cpu_reads", "clock64_ns", *CPU_STAGES, "single", *REJECTED)
CACHE = ("cache_hits", "cache_carried", "packed_bytes")
WINDOW = ("window_sample", "cascades_cpu_ns")
GPU_FIELDS = "frame begin_ticks end_ticks frequency_hz disjoint gpu_ns valid".split()
TIMES = ("gap_ns", "gap_cpu_ns", "outside_ns", "outside_cpu_ns",
         "backend_ns", "backend_cpu_ns", "diag_ns", "diag_cpu_ns")
ABBA = (0, 1, 1, 0)


def read_batch(stream, block_frames, cycles):
    table = csv.DictReader(stream, strict=True)
    names = table.fieldnames or []
    if (names[:len(FIELDS)] != FIELDS or len(set(names)) != len(names)
            or any(not k.isidentifier() or k in present.FIELDS or k in TIMES or k == "gpu_ns"
                   for k in names[len(FIELDS):])):
        raise ValueError("unexpected FoldBatch header")
    extended = any(k in names for k in VALIDATION)
    if extended and not all(k in names for k in VALIDATION):
        raise ValueError("incomplete FoldBatch validation counters")
    profiled = any(k in names for k in SAMPLED + WINDOW)
    if profiled and (not extended or not all(k in names for k in SAMPLED + CACHE + WINDOW)):
        raise ValueError("incomplete FoldBatch CPU counters")
    rows = []
    for i, raw in enumerate(table):
        if None in raw or any(not v or not v.isascii() or not v.isdecimal() for v in raw.values()):
            raise ValueError(f"invalid FoldBatch row {i+1}")
        row = {k: int(v) for k, v in raw.items()}
        frame = row["frame"]
        block = i // block_frames
        enabled = ABBA[block % 4]
        if (not frame or (i and frame != rows[-1]["frame"]+1) or row["block"] != block
                or row["enabled"] != enabled):
            raise ValueError(f"invalid ABBA sequence at frame {frame}")
        groups, focused = row["groups"], row["focused"]
        if profiled:
            sample = enabled and i % 10 == 0
            rejected = sum(row[k] for k in REJECTED)
            resolved = groups + row["reject_upload"] + row["reject_bind"]
            if (row["cpu_sample"] != sample or (not sample and any(row[k] for k in SAMPLED))
                    or row["window_sample"] != (i % 10 == 5)
                    or bool(row["cascades_cpu_ns"]) != bool(row["window_sample"])
                    or (not enabled and any(row[k] for k in CACHE))
                    or (sample and (not row["clock64_ns"] or row["cpu_reads"] < 5*groups
                                    or row["cache_hits"] + row["cache_carried"] > resolved
                                    or focused + row["single"] + 2*rejected > row["draws"]))):
                raise ValueError(f"inconsistent FoldBatch CPU counters at frame {frame}")
        if extended and (any(row[k] > row["draws"] or (groups and not row[k]) for k in VALIDATION[:-1])
                         or (not enabled and any(row[k] for k in VALIDATION))):
            raise ValueError(f"inconsistent validation counters at frame {frame}")
        if (row["hr"] or row["errors"] or not 2*groups <= focused <= 64*groups
                or focused > row["draws"] or row["saved_draws"] != focused-groups
                or (not enabled and groups)):
            raise ValueError(f"failed draw or inconsistent FoldBatch counters at frame {frame}")
        rows.append(row)
    expected = 4*cycles*block_frames
    if len(rows) != expected:
        raise ValueError(f"expected {expected} FoldBatch frames, got {len(rows)}")
    return rows, ["draws", *present.COUNTERS, "focused", "groups", "saved_draws", *names[len(FIELDS):]]


def join_profile(stream, rows):
    info = present.summarize(stream)
    meta = info["metadata"]
    if (meta.get("version") != "1" or not info["complete"] or info["failed"] or info["skipped"]
            or info["last"] < rows[-1]["frame"]):
        raise ValueError("require a complete, successful FoldProfiler session covering all blocks")
    stream.seek(0)
    first, last = rows[0]["frame"], rows[-1]["frame"]
    previous = None
    for raw in csv.DictReader(present.rows(stream, {}, []), strict=True):
        frame = int(raw["frame"])
        if not first <= frame <= last:
            continue
        row = rows[frame-first]
        if int(raw["hr"], 0) or row["draws"] != int(raw["draws"]) or not int(raw["tid"]):
            raise ValueError(f"FoldBatch / Present mismatch at frame {frame}")
        for key in present.FIELDS:
            if key not in ("path", "hr"):
                if not raw[key].isascii() or not raw[key].isdecimal():
                    raise ValueError(f"invalid {key} at frame {frame}")
                row[key] = int(raw[key])
        row["path"] = raw["path"]
        if (row["pause_before"] % 2 or row["pause_before"] != row["pause_after"]
                or (previous and any(row[k] != previous[k] for k in ("pause_before", "tid", "path")))):
            raise ValueError(f"pause, thread or Present path change at frame {frame}")
        if previous:
            # The prior backend and diagnostic calls fall in the current start-to-start interval.
            row["gap_ns"] = row["start_ns"] - previous["start_ns"]
            row["gap_cpu_ns"] = row["cpu_ns"] - previous["cpu_ns"]
            for unit in ("ns", "cpu_ns"):
                row["outside_"+unit] = (row["gap_"+unit] - previous["backend_"+unit]
                                        - previous["diag_"+unit])
                if row["gap_"+unit] <= 0 or row["outside_"+unit] < 0:
                    raise ValueError(f"overlapping or reversed {unit} at frame {frame}")
            if (row.get("cpu_sample") and sum(row[k] for k in CPU_STAGES) > row["outside_cpu_ns"]
                    or row.get("cascades_cpu_ns", 0) > row["outside_cpu_ns"]):
                raise ValueError(f"FoldBatch CPU exceeds Render interval at frame {frame}")
        previous = row
    if any(rows[0]["start_ns"] <= p["ns"] <= rows[-1]["start_ns"] for p in info["pauses"]):
        raise ValueError("pause event inside ABBA run")
    return meta


def join_gpu(stream, rows, windows):
    reader = csv.reader(stream, strict=True)
    if next(reader, None) != GPU_FIELDS:
        raise ValueError("unexpected GPU timestamp header")
    expected = {r["frame"] for r in rows}
    measured = {r["frame"] for window in windows for r in window}
    seen, invalid, disjoint, frequencies = set(), set(), set(), set()
    samples = {}
    for fields in reader:
        if (len(fields) != len(GPU_FIELDS) or
                any(not v.isascii() or not v.isdecimal() or int(v) >= 1 << 64 for v in fields)):
            raise ValueError(f"invalid GPU row {reader.line_num}")
        frame, begin, end, hz, split, ns, valid = map(int, fields)
        if frame not in expected or frame in seen:
            raise ValueError(f"unexpected or duplicate GPU frame {frame}")
        seen.add(frame)
        if split > 1 or valid > 1:
            raise ValueError(f"invalid GPU flags at frame {frame}")
        if split:
            disjoint.add(frame)
        if not valid or split:
            invalid.add(frame)
            continue
        if not hz or begin >= end or not ns:
            raise ValueError(f"invalid GPU timestamps at frame {frame}")
        # Match ShadowTimer's integer rounding, including when absolute ticks exceed 2**53.
        if ns != ((end-begin)*1_000_000_000 + hz//2)//hz:
            raise ValueError(f"GPU tick conversion mismatch at frame {frame}")
        frequencies.add(hz)
        samples[frame] = ns
    missing = expected-seen
    unpaired = measured-samples.keys()
    if unpaired or 100*len(samples) < 99*len(expected):
        raise ValueError(f"GPU received {len(seen)}/{len(expected)}, valid {len(samples)}, "
                         f"missing {len(missing)}, invalid {len(invalid)}, disjoint {len(disjoint)}, "
                         f"measured {len(measured)-len(unpaired)}/{len(measured)}, "
                         f"first unavailable frames {sorted(missing | invalid)[:8]}")
    for window in windows:
        for r in window:
            r["gpu_ns"] = samples[r["frame"]]
    return dict(expected=len(expected), received=len(seen), valid=len(samples),
                measured=len(measured), missing_frames=sorted(missing), invalid_frames=sorted(invalid),
                disjoint_frames=sorted(disjoint), frequencies_hz=sorted(frequencies))


def source(a, b, key):
    return a if key.startswith(("backend", "diag")) else b


def summarize(windows, counters):
    frames = [r for window in windows for r in window]
    intervals = [(a, b) for window in windows for a, b in zip(window, window[1:])]
    times = {}
    for key in TIMES:
        sources = (source(a, b, key) for a, b in intervals)
        values = [(r[key], r["frame"]) for r in sources]
        times[key] = dict(present.stats(values), mean=sum(v for v, _ in values)/len(values))
    if "gpu_ns" in frames[0]:
        values = [(r["gpu_ns"], r["frame"]) for r in frames]
        times["gpu_ns"] = dict(present.stats(values), mean=sum(v for v, _ in values)/len(values))
    if "window_sample" in frames[0]:
        values = [(r["cascades_cpu_ns"], r["frame"]) for r in frames if r["window_sample"]]
        if not values or (frames[0]["enabled"] and not any(r["cpu_sample"] for r in frames)):
            raise ValueError(f"no retained FoldBatch CPU samples in block {frames[0]['block']}")
        times["cascades_cpu_ns"] = dict(present.stats(values), mean=sum(v for v, _ in values)/len(values))
    totals = {k: sum(r[k] for r in frames) for k in counters}
    if not totals["draws"] or (frames[0]["enabled"] and not totals["saved_draws"]):
        raise ValueError(f"no draws or no actual batching in block {frames[0]['block']}")
    # Charge all sampled work, including failed groups, to draws saved on
    # those same retained frames. Pool counts before dividing across blocks.
    sampled = [r for r in frames if r.get("cpu_sample")]
    saved = sum(r["saved_draws"] for r in sampled)
    cost = None
    if saved:
        stages = {k: sum(r[k] for r in sampled) for k in CPU_STAGES}
        cost = {k: ns / saved for k, ns in stages.items()}
        cost["total"] = sum(stages.values()) / saved
    return dict(frames=len(frames), intervals=len(intervals), times=times, totals=totals,
                cpu_ns_per_saved_draw=cost,
                present_per_second=1e9/times["gap_ns"]["mean"],
                frames_with_savings=sum(bool(r["saved_draws"]) for r in frames),
                saved_pct_of_draws=100*totals["saved_draws"]/totals["draws"],
                over_50ms=sum(b["gap_ns"] > present.SLOW for _, b in intervals),
                over_66666us=sum(b["gap_ns"] > 66_666_000 for _, b in intervals),
                over_2s=sum(b["gap_ns"] > 2_000_000_000 for _, b in intervals))


def difference(a, b):
    times = {}
    for key in a["times"]:
        x, y = a["times"][key], b["times"][key]
        delta = {m: y[m]-x[m] for m in ("mean", "p50", "p95", "max")}
        delta["mean_pct"] = 100*delta["mean"]/x["mean"] if x["mean"] else None
        times[key] = delta
    return dict(times=times, totals={k: b["totals"][k]-v for k, v in a["totals"].items()},
                over_50ms=b["over_50ms"]-a["over_50ms"])


def report(batch, profile, block_frames=150, warmup=30, cycles=2, gpu=None):
    if cycles < 1 or warmup < 0 or block_frames-warmup < 2:
        raise ValueError("need at least one ABBA cycle and two measured frames per block")
    rows, counters = read_batch(batch, block_frames, cycles)
    metadata = join_profile(profile, rows)
    windows = [rows[i+warmup:i+block_frames] for i in range(0, len(rows), block_frames)]
    coverage = {} if gpu is None else dict(gpu=join_gpu(gpu, rows, windows))
    blocks, outliers = [], []
    for i, window in enumerate(windows):
        first, last = window[0], window[-1]
        blocks.append(dict(block=i, enabled=first["enabled"], first=first["frame"],
                           last=last["frame"], **summarize([window], counters)))
        for a, b in zip(window, window[1:]):
            if b["gap_ns"] > present.SLOW:
                outliers.append(dict(block=i, start=a["frame"], end=b["frame"],
                                     end_counters={k: b[k] for k in counters},
                                     **{k: source(a, b, k)[k] for k in TIMES}))
    modes = {mode: summarize([w for w in windows if w[0]["enabled"] == flag], counters)
             for flag, mode in enumerate("AB")}
    pairs = []
    for i in range(0, len(blocks), 2):
        a, b = (i, i+1) if i % 4 == 0 else (i+1, i)
        pairs.append(dict(A=a, B=b, **difference(blocks[a], blocks[b])))
    paired = {}
    for key in modes["A"]["times"]:
        values = [pair["times"][key]["mean"] for pair in pairs]
        paired[key] = dict(lower_in_B=sum(v < 0 for v in values), median=median(values),
                           min=min(values), max=max(values))
    return dict(metadata=metadata, first=rows[0]["frame"], last=rows[-1]["frame"],
                tid=rows[0]["tid"], path=rows[0]["path"], cycles=cycles,
                block_frames=block_frames, warmup=warmup, **modes,
                B_minus_A=difference(modes["A"], modes["B"]), paired_mean_deltas_ns=paired,
                pairs_B_minus_A=pairs, blocks=blocks, outliers=outliers, **coverage)


def block_csv(result, name):
    """Portable block and pooled statistics without timestamps, paths or thread IDs."""
    if not name.isascii() or not name.isidentifier():
        raise ValueError("use a short ASCII identifier for the run")
    keys = ("frames", "intervals", "frames_with_savings", "over_50ms", "over_66666us",
            "present_per_second", "saved_pct_of_draws")
    counters = ("draws", "focused", "groups", "saved_draws")
    times = ("gap_ns", "gap_cpu_ns", "outside_cpu_ns", "gpu_ns")
    if "shader_checks" in result["B"]["totals"]:
        counters += VALIDATION
    if "cpu_sample" in result["B"]["totals"]:
        counters += SAMPLED + CACHE + WINDOW
        times += ("cascades_cpu_ns",)
    stats = ("mean", "p50", "p95", "max")
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["run", "block", "enabled", "first", "last", *keys, *counters,
                     *(f"{t}_{s}" for t in times for s in stats)])

    def row(block, enabled, r):
        writer.writerow([name, block, enabled, r.get("first", ""), r.get("last", ""),
                         *(r[k] for k in keys), *(r["totals"][k] for k in counters),
                         *(r["times"].get(t, {}).get(s, "") for t in times for s in stats)])

    for r in result["blocks"]:
        row(r["block"], r["enabled"], r)
    for enabled, arm in enumerate("AB"):
        row("all", enabled, result[arm])
    return stream.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("profile", type=Path)
    parser.add_argument("--gpu", type=Path, help="GPU CSV, all measured frames and >=99%% overall required")
    parser.add_argument("--block-frames", type=int, default=150)
    parser.add_argument("--warmup", type=int, default=30)
    parser.add_argument("--cycles", type=int, default=2)
    parser.add_argument("--blocks", metavar="RUN", help="export block and pooled CSV under this run name")
    args = parser.parse_args()
    try:
        batch, profile = args.batch.read_bytes(), args.profile.read_bytes()
        gpu = args.gpu.read_bytes() if args.gpu else None
        result = report(io.StringIO(batch.decode()), io.StringIO(profile.decode()),
                        args.block_frames, args.warmup, args.cycles,
                        gpu=io.StringIO(gpu.decode()) if gpu is not None else None)
        result["batch_sha256"] = hashlib.sha256(batch).hexdigest()
        result["profile_sha256"] = hashlib.sha256(profile).hexdigest()
        if gpu is not None:
            result["gpu_sha256"] = hashlib.sha256(gpu).hexdigest()
        output = block_csv(result, args.blocks) if args.blocks is not None else json.dumps(result, indent=2) + "\n"
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
    print(output, end="")
