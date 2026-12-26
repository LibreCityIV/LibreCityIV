"""Scheduler state between QueuePresentKHR entries for successive shown buffers.

Intervals include work for other pipeline stages. Runnable waits are possible
scheduling clues and do not establish which work delayed a displayed frame.
The previous display plus one game period is a proxy for the next slot.
"""
import argparse
from bisect import bisect_right
from collections import Counter
import csv
import io
import json
from pathlib import Path
from statistics import median
import subprocess

import cadence
from deadline_audit import histories, P
import deadline_trace as trace


THREADS = ("GTA4_Main", "GTA4_Render", "dxvk-submit", "dxvk-cs", "dxvk-frame")
STATES = {"Running": "running", "R": "runnable", "R+": "runnable", "S": "sleeping", "D": "blocked"}
SQL = """
SELECT p.upid,t.utid,t.name,s.ts FROM slice s
JOIN thread_track b ON b.id=s.track_id JOIN thread t USING(utid) JOIN process p USING(upid)
WHERE p.name='com.gta4recomp.fold8' AND s.name='QueuePresentKHR' ORDER BY s.ts;
SELECT p.upid,t.utid,t.name,s.ts,s.dur,s.state FROM thread_state s
JOIN thread t USING(utid) JOIN process p USING(upid)
WHERE p.name='com.gta4recomp.fold8' AND t.name IN """ + str(THREADS) + """
  AND s.dur>0 ORDER BY s.ts;
"""


def partition(edges, owner, states):
    """Clip each state to half-open windows and require gapless per-thread coverage."""
    if len(edges) < 2 or any(a >= b for a, b in zip(edges, edges[1:])):
        raise ValueError("invalid queue boundaries")
    process, submit = owner
    identities = {"dxvk-submit": submit}
    windows = {name: [Counter() for _ in edges[1:]] for name in THREADS}
    covered = dict.fromkeys(THREADS, edges[0])
    waiting = Counter()
    for pid, tid, name, stamp, duration, state in states:
        start = max(int(stamp), edges[0])
        end = min(int(stamp)+int(duration), edges[-1])
        if end <= start:
            continue
        if (pid != process or name not in windows or identities.setdefault(name, tid) != tid
                or state not in STATES or start != covered[name]):
            raise ValueError("missing, overlapping or ambiguous thread state")
        covered[name] = end
        while start < end:
            i = bisect_right(edges, start)-1
            stop = min(end, edges[i+1])
            row = windows[name][i]
            row[STATES[state]] += stop-start
            if STATES[state] == "runnable":
                waiting[name] += stop-start
                row["longest"] = max(row["longest"], waiting[name])
            if state == "R+":
                row["preempted"] += stop-start
            if stop == edges[i+1] or STATES[state] != "runnable":
                waiting[name] = 0
            start = stop
    if any(v != edges[-1] for v in covered.values()) or len(set(identities.values())) != len(THREADS):
        raise ValueError("incomplete thread coverage")
    return windows


def describe(values):
    values = sorted(values)
    n = len(values)
    return dict(mean_ms=round(sum(values)/n/1e6, 6), median_ms=median(values)/1e6,
                p95_ms=values[(95*n-1)//100]/1e6, max_ms=values[-1]/1e6)


def summarize(frames, windows, *, deadlines=False):
    groups = {"regular_1ms": [], "request_only": [], "both_late": []}
    if deadlines:
        groups.update(ready_only=[], neither_late=[])
    intervals = []
    for i, (a, b) in enumerate(zip(frames, frames[1:])):
        intervals.append(b["queue"]-a["queue"])
        gap = b["shown"]-a["shown"]
        if abs(gap-P) < 1_000_000:
            groups["regular_1ms"].append(i)
        elif gap > 49_900_000:
            # Keep unknown observations in other_intervals, never treat them as on time.
            if deadlines and not all(type(b.get(k)) is int and 0 < b[k] <= b["shown"]
                                     for k in ("requested", "ready")):
                continue
            slot = a["shown"]+P
            if b["requested"] > slot:
                groups["both_late" if b["ready"] > slot else "request_only"].append(i)
            elif deadlines:
                groups["ready_only" if b["ready"] > slot else "neither_late"].append(i)
    result = dict(intervals=len(intervals), coverage_ns_per_thread=sum(intervals),
                  other_intervals=len(intervals)-sum(map(len, groups.values())))
    for key, ids in groups.items():
        if not ids:
            result[key] = dict(n=0)
            continue
        gaps = [intervals[i] for i in ids]
        threads = {}
        for name, rows in windows.items():
            selected = [rows[i] for i in ids]
            threads[name] = dict(
                running=describe([r["running"] for r in selected]),
                runnable=describe([r["runnable"] for r in selected]),
                sleeping=describe([r["sleeping"] for r in selected]),
                blocked_total_ns=sum(r["blocked"] for r in selected),
                running_pct=round(100*sum(r["running"] for r in selected)/sum(gaps), 4),
                runnable_pct=round(100*sum(r["runnable"] for r in selected)/sum(gaps), 4),
                preempted_pct=round(100*sum(r["preempted"] for r in selected)/sum(gaps), 4),
                runnable_total_ge_2ms=sum(r["runnable"] >= 2_000_000 for r in selected),
                runnable_single_ge_2ms=sum(r["longest"] >= 2_000_000 for r in selected),
                longest_runnable_ms=max(r["longest"] for r in selected)/1e6)
        # A long wait can affect several threads in one interval. Count
        # intervals with at least one such wait only once.
        stalls = sum(any(windows[t][i]["longest"] >= 2_000_000
                         for t in ("GTA4_Main", "GTA4_Render", "dxvk-submit")) for i in ids)
        result[key] = dict(n=len(ids), queue_gap=describe(gaps), threads=threads,
                           any_main_render_submit_single_ge_2ms=stalls,
                           replaced_rows=sum(frames[i+1]["buffers"]-1 for i in ids))
    return result


def analyze(root, tool, *, deadlines=False):
    times, requests = histories(root)
    layer = (root/"layer").read_text().strip()
    if not cadence.LAYER.fullmatch(layer):
        raise ValueError("invalid game layer")
    result = subprocess.run([tool, "query", "--no-agent", "--quiet", "--format", "csv",
                             root/"trace.pftrace", trace.SQL.replace("LAYER", layer)+SQL],
                            text=True, capture_output=True, check=True)
    clocks, displays, events, calls, state_rows = result.stdout.strip().split("\n\n")
    clock, display, event, queue = [list(csv.DictReader(io.StringIO(s)))
                                    for s in (clocks, displays, events, calls)]
    frames, raw, _ = trace.match(times, requests, clock, display, event)
    offset = int(clock[0]["off"])
    edges = [f["queue"]-offset for f in frames]
    measured = [q for q in queue if edges[0] <= int(q["ts"]) <= edges[-1]]
    (pid, tid, name), = {(q["upid"], q["utid"], q["name"]) for q in measured}
    if name != "dxvk-submit" or [int(q["ts"]) for q in measured] != [q-offset for _, q in raw]:
        raise ValueError("unexpected submit thread or missing queue call")
    states = csv.reader(io.StringIO(state_rows))
    if next(states) != ["upid", "utid", "name", "ts", "dur", "state"]:
        raise ValueError("unexpected scheduler fields")
    return summarize(frames, partition(edges, (pid, tid), states), deadlines=deadlines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tool", default="trace_processor_shell")
    parser.add_argument("--deadlines", action="store_true",
                        help="split display gaps over 49.9 ms by late request and late buffer")
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(analyze(args.run, args.tool, deadlines=args.deadlines), indent=2))
    except (OSError, ValueError, IndexError, KeyError, subprocess.CalledProcessError) as error:
        parser.error(f"incomplete scheduler trace ({type(error).__name__})")
