"""Match FoldProfiler, Vulkan and SurfaceFlinger on the Fold8 CE build.

Report only counts, durations and rates. A skipped buffer needs two sequential
setBuffer events and a latch of only the latter in one SF composition.
"""
import argparse
from bisect import bisect_right
from collections import Counter
import csv
import io
import json
from pathlib import Path
import re
import subprocess

import cadence
import present


SQL = """
SELECT count(*) ticks, cast(median(clock_value-ts) as integer) off,
       max(clock_value-ts)-min(clock_value-ts) drift,
       (SELECT coalesce(sum(abs(value)),0) FROM stats WHERE severity='data_loss') lost
FROM clock_snapshot WHERE clock_name='MONOTONIC';
SELECT s.ts,s.dur,s.name,p.pid FROM slice s
JOIN thread_track b ON b.id=s.track_id JOIN thread t USING(utid) JOIN process p USING(upid)
WHERE (p.name='com.gta4recomp.fold8' AND s.name='QueuePresentKHR')
   OR (p.name='/system/bin/surfaceflinger' AND (
       s.name GLOB 'setBuffer *SurfaceView*com.gta4recomp.fold8/*(BLAST)#* - [0-9]*'
    OR s.name GLOB 'latchBuffer *SurfaceView*com.gta4recomp.fold8/*(BLAST)#* - [0-9]*'
    OR s.name GLOB 'NextFrameInterval *_Hz'
    OR s.name GLOB 'voteType=*SurfaceView*com.gta4recomp.fold8/*(BLAST)#*'))
ORDER BY s.ts;
SELECT a.ts,a.ts+a.dur shown,a.jank_type jank FROM actual_frame_timeline_slice a
JOIN process p USING(upid)
WHERE a.layer_name IS NULL AND a.dur>0 AND p.name='/system/bin/surfaceflinger'
ORDER BY a.ts;
"""


def query_sql(root):
    """Legacy trace-only exports target the original package. A layer identifies the lab app."""
    layer = root/"layer"
    if not layer.exists():
        return SQL
    package = cadence.native_package(layer.read_text().strip())
    return SQL.replace(cadence.PACKAGE, package)


def gaps(stamps):
    dt = [b-a for a, b in zip(stamps, stamps[1:])]
    if not dt or min(dt) <= 0:
        raise ValueError("missing or nonmonotone timestamps")
    return dict(count=len(dt), max_ns=max(dt), over_49_9_ms=sum(x > 49_900_000 for x in dt))


def deliveries(events):
    """Match only the numbered transaction and latch slices for one SurfaceView."""
    pending, blocks = [], []
    layer = latched = previous = None
    for event in events:
        name, ts = event["name"], int(event["ts"])
        if name.startswith("NextFrameInterval "):
            if pending:
                if latched is None or ts - pending[0][1] > 10_000_000:
                    raise ValueError("incomplete or ambiguous composition")
                blocks.append((int(name.split()[1].split("_")[0]), pending, latched))
            pending, latched = [], None
        elif name.startswith(("setBuffer ", "latchBuffer ")):
            kind, suffix = name.split(" ", 1)
            surface, number = suffix.rsplit(" - ", 1)
            if not cadence.LAYER.fullmatch(surface) or layer not in (None, surface):
                raise ValueError("wrong or changing game layer")
            layer = surface
            n = int(number)
            if latched is not None:
                raise ValueError("multiple latches or missing boundary")
            if kind == "setBuffer":
                if previous is not None and n != previous+1:
                    raise ValueError("nonconsecutive buffer numbers")
                previous = n
                pending.append((n, ts))
            elif not pending or pending[-1][0] != n:
                raise ValueError("latch does not match last setBuffer")
            else:
                latched = ts
    if pending or not blocks:
        raise ValueError("unclosed or missing composition")
    return blocks


def latch_gaps(blocks, frames, sent):
    """Compare the same two latched buffers at each stage, even across a replacement."""
    rows = []
    for (_, left, first), (_, right, last) in zip(blocks, blocks[1:]):
        if last - first <= 49_900_000:
            continue
        a, t0 = left[-1]
        b, t1 = right[-1]
        # A queued buffer can predate the trace. Do not infer the missing time.
        covered = a in sent and b in sent
        rows.append(dict(first=a, last=b, replaced=b-a-1,
                         present_ns=frames[b-1]-frames[a-1] if covered else None,
                         queue_ns=sent[b]-sent[a] if covered else None,
                         set_ns=t1-t0, latch_ns=last-first))
    return rows


def summarize(profile, clocks, events, display, *, details=False):
    if (len(clocks) != 1 or int(clocks[0]["ticks"]) < 2 or int(clocks[0]["lost"]) or
            int(clocks[0]["drift"]) > 100_000):
        raise ValueError("trace loss or clock drift")
    offset = int(clocks[0]["off"])
    info = present.summarize(profile)
    if (not info["complete"] or info["pauses"] or info["failed"] or info["skipped"] or
            info["thread_changes"] or len(info["paths"]) != 1):
        raise ValueError("need a complete unpaused FoldProfiler session")
    profile.seek(0)
    frames = [int(r["start_ns"]) for r in csv.DictReader(present.rows(profile, {}, []))]
    queue = [r for r in events if r["name"] == "QueuePresentKHR"]
    if len({r["pid"] for r in queue}) != 1 or not display:
        raise ValueError("missing display frames or ambiguous process")
    submits = [int(r["ts"])+offset for r in queue]
    # This build queues once per Present. Check the relationship before
    # comparing ordinals to the layer's frame numbers.
    ids = [bisect_right(frames, t) for t in submits]
    if (ids[0] < 1 or ids[-1] >= len(frames) or
            ids != list(range(ids[0], ids[-1]+1)) or
            any(t-frames[n-1] > 10_000_000 for n, t in zip(ids, submits))):
        raise ValueError("cannot align QueuePresentKHR with Present")
    blocks = deliveries(events)
    latches = [t for _, _, t in blocks]
    span = int(display[-1]["ts"])-int(display[0]["ts"])
    short = span-(submits[-1]-submits[0]) > 500_000_000
    if abs(blocks[0][1][0][0]-ids[0]) > 1 or abs(blocks[-1][1][-1][0]-ids[-1]) > 1:
        raise ValueError("buffer and submit boundaries disagree")
    by_rate = {}
    separations = []
    sent = dict(zip(ids, submits))
    for hz, group, _ in blocks:
        counts = by_rate.setdefault(hz, dict(buffers=0, latched=0, replaced=0))
        counts["buffers"] += len(group)
        counts["latched"] += 1
        counts["replaced"] += len(group)-1
        for n, ts in group:
            if n in sent and not 0 <= ts+offset-sent[n] < 100_000_000:
                raise ValueError("invalid submit to setBuffer delay")
        separations.extend(b-a for (_, a), (_, b) in zip(group, group[1:]))
    votes = Counter()
    for r in events:
        if r["name"].startswith("voteType="):
            vote = re.search(r"fps=(\d+(?:\.\d+)?) Hz", r["name"])
            if not vote:
                raise ValueError("unrecognized frame rate vote")
            votes[vote[1]] += 1
    result = dict(clock_spread_ns=int(clocks[0]["drift"]), display_frames=len(display),
                  gfx_window_shorter=short, queue_span_ns=submits[-1]-submits[0],
                  present=gaps(frames[ids[0]-1:ids[-1]]), queue=gaps(submits),
                  latch=gaps(latches), max_paired_set_gap_ns=max(separations, default=None),
                  votes_hz=dict(votes), next_interval_hz=by_rate)
    if details:
        result["latch_gaps"] = latch_gaps(blocks, frames, sent)
    return result


def analyze(root, tool, *, details=False):
    result = subprocess.run([tool, "query", "--no-agent", "--quiet", "--format", "csv",
                             root / "trace.pftrace", query_sql(root)], check=True, capture_output=True, text=True)
    tables = [list(csv.DictReader(io.StringIO(s))) for s in result.stdout.strip().split("\n\n")]
    if len(tables) != 3:
        raise ValueError("unexpected trace_processor output")
    profile, = root.glob("fold-profiler-*.csv")
    with profile.open() as stream:
        return summarize(stream, *tables, details=details)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tool", default="trace_processor_shell")
    parser.add_argument("--latch-gaps", action="store_true",
                        help="report paired buffer timings for latch intervals over 49.9 ms")
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(analyze(args.run, args.tool, details=args.latch_gaps), indent=2))
    except (OSError, KeyError, ValueError, csv.Error, subprocess.CalledProcessError) as error:
        parser.error(str(error))
