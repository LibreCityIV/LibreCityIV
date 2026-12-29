"""Correlate Fold8 deadline steps with QueuePresentKHR, SF checks and latches.

The intermediate transaction check is an observation, not a hard latch cutoff.
Requested times identify deferred transactions only on a unique deadline stream.
"""
import argparse
from bisect import bisect_left, bisect_right
import csv
import io
import json
from pathlib import Path
import subprocess

import cadence
from deadline_audit import histories, distribution, P, SEED, LATE_MIN, EARLY_LIMIT


SQL = """
SELECT count(*) ticks, cast(median(clock_value-ts) as integer) off,
       max(clock_value-ts)-min(clock_value-ts) drift,
       (SELECT coalesce(sum(abs(value)),0) FROM stats WHERE severity='data_loss') lost
FROM clock_snapshot WHERE clock_name='MONOTONIC';
SELECT a.ts,a.ts+a.dur shown,a.display_frame_token token
FROM actual_frame_timeline_slice a JOIN process p USING(upid)
WHERE p.name='/system/bin/surfaceflinger' AND a.layer_name IS NULL
  AND a.display_frame_token>0 AND a.dur>0 AND a.jank_type!='Dropped Frame'
ORDER BY a.ts;
SELECT s.ts,s.dur,s.name,s.track_id track FROM slice s
JOIN thread_track b ON b.id=s.track_id JOIN thread t USING(utid) JOIN process p USING(upid)
WHERE (p.name='/system/bin/surfaceflinger' AND t.tid=p.pid AND (
       s.name LIKE 'setBuffer LAYER - %' OR s.name LIKE 'latchBuffer LAYER - %'
    OR s.name LIKE '[LAYER] desiredPresentTime=%' OR s.name GLOB 'commit [0-9]*'
    OR s.name='TransactionHandler:flushTransactions'
    OR s.name GLOB 'not current desiredPresentTime:*'))
   OR (p.name='com.gta4recomp.fold8' AND (s.name='QueuePresentKHR'
    OR s.name GLOB 'acquireNextBufferLocked - *SurfaceView*com.gta4recomp.fold8/*frame=[0-9]*'))
ORDER BY s.ts;
"""


def query_sql(layer, extra=""):
    """Use one validated, exact package for the app, queue and scheduler."""
    package = cadence.native_package(layer)
    return (SQL+extra).replace(cadence.PACKAGE, package).replace("LAYER", layer)


def insert(table, key, value):
    if key in table:
        raise ValueError("ambiguous timestamp or frame number")
    table[key] = value


def match(times, requests, clocks, displays, events):
    clock, = clocks
    drift = int(clock["drift"])
    if int(clock["ticks"]) < 2 or int(clock["lost"]) or not 0 <= drift <= 100_000:
        raise ValueError("clock drift or trace loss")
    offset = int(clock["off"])
    display, active, queues, commits = {}, {}, {}, {}
    for row in displays:
        insert(display, int(row["token"]), (int(row["ts"])+offset, int(row["shown"])+offset))

    current = None
    for e in events:
        name, track = e["name"], e["track"]
        start = int(e["ts"])+offset
        end = start+int(e["dur"])
        if name == "QueuePresentKHR":
            active[track] = (start, end)
        elif name.startswith("acquireNextBufferLocked"):
            # The numbered BLAST acquire is nested in Vulkan on the same thread.
            q, u = active.get(track, (0, 0))
            if q <= start <= end <= u:
                insert(queues, int(name.split("frame=")[1]), (q, u))
        elif name.startswith("commit "):
            current = dict(start=start, end=end, buffers=[], deferred={})
            insert(commits, int(name.split()[1]), current)
        elif current and current["start"] <= start <= current["end"]:
            if name == "TransactionHandler:flushTransactions":
                insert(current, "flush", start)
                current["flush_end"] = end
            elif name.startswith("not current "):
                _, _, _, desired, _, expected = name.split()
                if not current["flush"] <= start <= end <= current["flush_end"]:
                    raise ValueError("deferral outside flush")
                insert(current["deferred"], int(desired), (start, int(expected)))
            elif name.startswith("setBuffer ") and name.split()[-1].isdigit():
                current["buffers"].append((int(name.split()[-1]), start))
            elif name.startswith("latchBuffer "):
                insert(current, "latch", start)
                current["number"] = int(name.split()[-1])
            elif "] desiredPresentTime=" in name:
                insert(current, "desired", int(name.split("] desiredPresentTime=")[1].split()[0]))

    # Match the end of one DisplayFrame. Its token must own the commit and
    # the exact requested time, even where adjacent frames are very close.
    frames = sorted((s, k) for k, (_, s) in display.items() if k in commits and "latch" in commits[k])
    ends = [s for s, _ in frames]
    first = bisect_left(ends, times[0][0]-100_000)
    if first >= len(frames):
        raise ValueError("no matching composition")
    origin = commits[frames[first][1]]["latch"]
    flushes = [c for c in commits.values() if origin < c["start"] <= times[-1][0]]
    if any("flush" not in c or not c["start"] <= c["flush"] <= c["flush_end"] <= c["end"]
           for c in flushes):
        raise ValueError("incomplete transaction check")
    stamps = [c["flush"] for c in flushes]
    pairs, raw = [], []
    previous = None
    for (s, a, r), group in zip(times, requests, strict=True):
        j = bisect_left(ends, s-100_000)
        if bisect_right(ends, s+100_000) != j+1:
            raise ValueError("missing or ambiguous game display")
        shown, token = frames[j]
        c = commits[token]
        b, latch = c["buffers"], c["latch"]
        if (len(group) != len(b) or c["number"] != b[-1][0] or c["desired"] != a
                or not display[token][0] <= c["start"] <= c["flush"] <= c["flush_end"] <= latch <= c["end"]
                or latch >= s or group[-1] != a):
            raise ValueError("inconsistent game buffer or token")
        for desired, (number, applied) in zip(group, b):
            q, u = queues[number]
            if (previous is not None and number != previous+1 or
                    not q <= applied <= latch or applied < c["flush"] or
                    raw and (q <= raw[-1][1] or desired <= raw[-1][0])):
                raise ValueError("nonconsecutive buffer or ambiguous deadline")
            previous = number
            raw.append((desired, q))
        # Inspect the last actual transaction flush between the previous
        # game latch and this commit, including commits without DisplayFrame.
        prior = None
        if pairs:
            j = bisect_left(stamps, c["flush"])-1
            if j >= 0 and stamps[j] > pairs[-1]["latch"]:
                prior = flushes[j]
        pairs.append(dict(shown=s, requested=a, ready=r, queue=q, returned=u,
                          applied=applied, latch=latch, flush=c["flush"], prior=prior, buffers=len(b),
                          skew=abs(s-shown)))
    return pairs, raw, drift


def describe(pairs):
    def metric(first, second):
        return distribution([b[first]-b[second] for _, b in pairs])

    def gaps(key):
        delta = [b[key]-a[key] for a, b in pairs]
        return dict(min_median_max_ms=distribution(delta),
                    over_49_9_ms=sum(d > 49_900_000 for d in delta))

    prior = [b for _, b in pairs if b["prior"]]
    checks = [(b, *b["prior"]["deferred"][b["requested"]]) for b in prior
              if b["requested"] in b["prior"]["deferred"]]
    prior_delta = [b["ready"]-b["prior"]["flush"] for b in prior]
    return dict(n=len(pairs), gaps={k: gaps(k) for k in ("queue", "ready", "applied", "latch", "shown")},
                late_step_and_seed_without_replacement=sum(
                    b["buffers"] == 1 and b["requested"]-a["requested"] >= LATE_MIN
                    and a["requested"]+P <= b["queue"]+2_000_000
                    and abs(b["requested"]-b["queue"]-SEED) <= 100_000 for a, b in pairs),
                request_minus_queue_ms=metric("requested", "queue"),
                ready_minus_queue_ms=metric("ready", "queue"),
                ready_minus_own_flush_ms=metric("ready", "flush"),
                ready_after_own_flush=sum(b["ready"] > b["flush"] for _, b in pairs),
                intermediate_flush=len(prior), without_intermediate_flush=len(pairs)-len(prior),
                returned_by_prior_flush=sum(b["returned"] <= b["prior"]["flush"] for b in prior),
                ready_by_prior_flush=sum(d <= 0 for d in prior_delta),
                ready_over_1ms_after_prior_flush=sum(d > 1_000_000 for d in prior_delta),
                ready_over_4ms_after_prior_flush=sum(d > 4_000_000 for d in prior_delta),
                ready_minus_prior_flush_ms=distribution(prior_delta),
                not_current_exact_request=len(checks),
                ready_by_check=sum(b["ready"] <= ts for b, ts, _ in checks),
                ready_by_expected=sum(b["ready"] <= expected for b, _, expected in checks),
                request_after_expected=sum(b["requested"] > expected for b, _, expected in checks),
                request_minus_expected_ms=distribution([b["requested"]-expected for b, _, expected in checks]))


def summarize(frames, raw, drift):
    # QueuePresentKHR entry follows the clock sample. Treat 100 us as a
    # diagnostic tolerance only, not a guarantee of how DXVK chose a target.
    pairs = list(zip(frames, frames[1:]))
    cases = {}
    for ready in (False, True):
        for request in (False, True):
            name = ("both_late" if ready else "request_only") if request else (
                "ready_only" if ready else "neither_late")
            cases[name] = describe([(a, b) for a, b in pairs if b["shown"]-a["shown"] > 49_900_000
                  and (b["ready"]-a["shown"] > P) == ready and (b["requested"]-a["shown"] > P) == request])
    signatures = {}
    for name in ("large", "short"):
        samples = [(a, b, q) for (a, _), (b, q) in zip(raw, raw[1:])
                   if (b-a >= LATE_MIN if name == "large" else 0 < b-a < EARLY_LIMIT)]
        signatures[name] = dict(n=len(samples), near_seed=sum(abs(b-q-SEED) <= 100_000 for a, b, q in samples),
            threshold_at_queue=sum((a+P <= q+2_000_000 if name == "large" else a > q+P//4)
                                   for a, b, q in samples))
    return dict(matched_displays=len(frames), matched_submissions=len(raw), clock_spread_ns=drift,
                max_display_skew_ns=max(f["skew"] for f in frames), raw_steps=signatures,
                all_intervals=describe(pairs), long_intervals=cases,
                regular_1ms=describe([(a, b) for a, b in pairs if abs(b["shown"]-a["shown"]-P) < 1_000_000]))


def analyze(root, tool):
    times, requests = histories(root)
    layer = (root/"layer").read_text().strip()
    text = subprocess.run([tool, "query", "--no-agent", "--quiet", "--format", "csv",
                           root/"trace.pftrace", query_sql(layer)],
                          check=True, capture_output=True, text=True).stdout
    clock, displays, events = [list(csv.DictReader(io.StringIO(s))) for s in text.strip().split("\n\n")]
    return summarize(*match(times, requests, clock, displays, events))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tool", default="trace_processor_shell")
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(analyze(args.run, args.tool), indent=2))
    except (OSError, ValueError, KeyError, IndexError, subprocess.CalledProcessError) as error:
        parser.error(f"incomplete or inconsistent game trace ({type(error).__name__})")
