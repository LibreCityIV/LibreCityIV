"""Summarize a private CE FoldProfiler CSV. All durations use nanoseconds."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path

FIELDS = ("frame tid path called hr start_ns cpu_ns backend_ns backend_cpu_ns "
          "diag_ns diag_cpu_ns pause_before pause_after draws states hits constants").split()
COUNTERS = ("states", "hits", "constants")
SLOW = 50_000_000


def rows(stream, metadata, pauses):
    for line in stream:
        if not line.startswith("# "):
            yield line
            continue
        key, value = line[2:].rstrip().split("=", 1)
        if key == "pause":
            ns, epoch = map(int, value.split(","))
            pauses.append(dict(ns=ns, epoch=epoch, paused=bool(epoch % 2)))
        else:
            metadata[key] = value


def stats(samples):
    ordered = sorted(samples)
    n = len(ordered)
    return dict(count=n, p50=ordered[(n*50-1)//100][0], p95=ordered[(n*95-1)//100][0],
                max=ordered[-1][0], max_frame=ordered[-1][1])


def summarize(stream, first=1, last=None):
    metadata, pauses, paths = {}, [], Counter()
    frames = csv.DictReader(rows(stream, metadata, pauses))
    if frames.fieldnames != FIELDS:
        raise ValueError("unexpected FoldProfiler header")
    samples = defaultdict(list)
    outliers, breaks, failed, skipped, thread_changes = [], [], [], [], []
    prev, first_seen = None, None
    for raw in frames:
        if None in raw or None in raw.values():
            raise ValueError("incomplete CSV row")
        r = {k: v if k == "path" else None if not v and k in COUNTERS else int(v, 0)
             for k, v in raw.items()}
        frame = r["frame"]
        if frame < first or (last is not None and frame > last):
            prev = None
            continue
        if r["path"] not in ("sc", "dev") or r["called"] not in (0, 1):
            raise ValueError(f"invalid Present on frame {frame}")
        if first_seen is None:
            first_seen = frame
        last_seen = frame
        paths[r["path"]] += 1
        if r["hr"] & 0x80000000:
            failed.append(dict(frame=frame, hr=raw["hr"]))
        if not r["called"]:
            skipped.append(frame)
        for key in ("backend_ns", "backend_cpu_ns", "diag_ns", "diag_cpu_ns", "draws", *COUNTERS):
            if r[key] is not None and (r["called"] or not key.startswith("backend")):
                samples[key].append((r[key], frame))
        if prev is not None:
            start = prev["frame"]
            gap = r["start_ns"] - prev["start_ns"]
            outside = gap - prev["backend_ns"] - prev["diag_ns"]
            if frame != start+1 or gap <= 0 or outside < 0:
                breaks.append(dict(start=start, end=frame, gap_ns=gap))
            else:
                samples["gap_ns"].append((gap, frame))
                samples["outside_ns"].append((outside, frame))
                paused = prev["pause_before"] != r["pause_before"] or bool(prev["pause_before"] % 2)
                if not paused:
                    samples["foreground_gap_ns"].append((gap, frame))
                cpu = None
                if prev["tid"] != r["tid"]:
                    thread_changes.append(frame)
                elif r["cpu_ns"] >= prev["cpu_ns"]:
                    cpu = r["cpu_ns"] - prev["cpu_ns"]
                    samples["gap_cpu_ns"].append((cpu, frame))
                if gap > SLOW or paused:
                    outliers.append(dict(start=start, end=frame, gap_ns=gap, cpu_ns=cpu,
                                         paused=paused, outside_ns=outside,
                                         backend_ns=prev["backend_ns"], diag_ns=prev["diag_ns"],
                                         backend_cpu_ns=prev["backend_cpu_ns"],
                                         diag_cpu_ns=prev["diag_cpu_ns"],
                                         path=prev["path"], tid=prev["tid"], hr=hex(prev["hr"]),
                                         end_counters={k: r[k] for k in ("draws", *COUNTERS)}))
        prev = r
    if not paths:
        raise ValueError("no frames in requested range")
    gaps = samples.get("gap_ns", ())
    return dict(metadata=metadata, pauses=pauses, paths=paths, failed=failed, skipped=skipped,
                first=first_seen, last=last_seen,
                complete=metadata.get("end") == "1" and metadata.get("dropped") == "0"
                and metadata.get("limited") == "0" and not breaks
                and first_seen == first and (last is None or last_seen == last),
                breaks=breaks, thread_changes=thread_changes,
                stats={key: stats(data) for key, data in samples.items()},
                over_50ms=sum(t > SLOW for t, _ in gaps),
                over_66666us=sum(t > 66_666_000 for t, _ in gaps),
                over_2s=sum(t > 2_000_000_000 for t, _ in gaps), outliers=outliers)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--first", type=int, default=1)
    parser.add_argument("--last", type=int)
    args = parser.parse_args()
    try:
        with args.csv.open(encoding="utf-8", newline="") as src:
            report = summarize(src, args.first, args.last)
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2, ensure_ascii=False))
