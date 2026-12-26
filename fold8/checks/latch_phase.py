"""Match the 42 rate1 latency windows to game latches and Perfetto DisplayFrames.

Run with --tool /path/to/trace_processor_shell or pass the same three CSV tables
via --parsed. To save a private copy of the input from the repository root, run

  SQL=$(PYTHONPATH=fold8/checks python3 -B -c 'import delivery, sys; print(delivery.query_sql(delivery.Path(sys.argv[1])))' "$RUN")
  "$TP" query --no-agent --quiet --format csv "$RUN/trace.pftrace" "$SQL" > "$RUN/parsed.txt"
"""
import argparse
from bisect import bisect_left, bisect_right
from collections import Counter
import csv
import io
import json
from pathlib import Path
import statistics
import subprocess

import cadence
import delivery
import present


MS = 1_000_000
TOLERANCE = 100_000  # ns, matching --latency to the end of one DisplayFrame
LATCH_WINDOW = 4 * MS
LABELS = {"None": "none", "SurfaceFlinger Stuffing": "stuffing",
          "SurfaceFlinger GPU Deadline Missed": "sf_gpu_deadline_missed"}


def latency(root):
    windows = cadence.analyze(root, periods=True)
    if (len(windows) != 42 or [w["i"] for w in windows if w["phase"] == "active"] != [15, 29]
            or any(w["begin_period_ns"] != 16_666_664 or w["end_period_ns"] != 16_666_664
                   for w in windows)):
        raise ValueError("expected 42 windows with 60 Hz snapshots")
    return cadence.triplets(root, windows)


def regular(ns):
    return abs(ns - 33_333_333) <= MS


def side(ns):
    # Empirical 29.167 and 37.500 ms bands. No assumption about panel frequency.
    return min(abs(ns - 29_166_667), abs(ns - 37_500_000)) <= MS


def distribution(values):
    values = sorted(values)
    return dict(count=len(values), median_ns=statistics.median(values),
                p95_ns=values[(95*len(values)-1)//100])


def summarize(profile, clocks, events, display, times, layer):
    check = delivery.summarize(profile, clocks, events, display)
    blocks = delivery.deliveries(events)
    if (check["gfx_window_shorter"] or any(len(group) != 1 for _, group, _ in blocks)
            or any(int(r["dur"]) < 0 for r in events)
            or not any(r["name"].startswith(f"setBuffer {layer} - ") for r in events)):
        raise ValueError("need complete, unreplaced frames of the recorded game layer")
    offset = int(clocks[0]["off"])
    profile.seek(0)
    frames = [int(r["start_ns"]) for r in csv.DictReader(present.rows(profile, {}, []))]
    queue = [int(e["ts"])+offset for e in events if e["name"] == "QueuePresentKHR"]
    ids = [bisect_right(frames, t) for t in queue]
    if ids != [group[0][0] for _, group, _ in blocks]:
        raise ValueError("queue and latch ordinals differ")
    latches = [ts+offset for _, _, ts in blocks]
    ends = [int(d["shown"])+offset for d in display]
    delivery.gaps(ends)
    stage = {name: [] for name in ("present", "queue", "ready", "display_start", "latch", "shown")}
    labels, skew, from_zero = [], [], 0
    previous = None
    for shown, desired, ready in times:
        j = bisect_left(ends, shown-TOLERANCE)
        if bisect_right(ends, shown+TOLERANCE) != j+1:
            raise ValueError("missing or ambiguous DisplayFrame")
        d = display[j]
        start = int(d["ts"])+offset
        i = bisect_left(latches, start)
        if (d["jank"] == "Dropped Frame" or
                bisect_left(latches, min(ends[j], start+LATCH_WINDOW)) != i+1):
            raise ValueError("expected one game latch in the first 4 ms of a shown DisplayFrame")
        n = ids[i]
        if (previous is not None and n != previous+1 or
                not start <= blocks[i][1][0][1]+offset <= latches[i] < shown):
            raise ValueError("missing buffer or setBuffer outside matched composition")
        previous = n
        skew.append(abs(ends[j]-shown))
        labels.append(LABELS.get(d["jank"], "other"))
        from_zero += desired == (n-1)*33_333_333
        for key, t in zip(stage, (frames[n-1], queue[i], ready, start, latches[i], shown)):
            stage[key].append(t)

    gaps = {}
    summary = {}
    for key, stamps in stage.items():
        dt = [b-a for a, b in zip(stamps, stamps[1:])]
        gaps[key] = dt
        summary[key] = dict(**delivery.gaps(stamps), regular_1ms=sum(map(regular, dt)),
                            side_1ms=sum(map(side, dt)))
    sides = [i for i, dt in enumerate(gaps["shown"]) if side(dt)]
    changes = Counter(f"{labels[i]}_to_{labels[i+1]}" for i in sides)
    delays = [t-l for t, l in zip(stage["shown"], stage["latch"])]
    # Check the two delay bands independently of the trace's jank labels.
    bands = ["under_10ms" if dt < 10*MS else "10_to_under_14ms" if dt < 14*MS else "14ms_or_more"
             for dt in delays]
    clusters = {name: distribution(v for v, label in zip(delays, bands) if label == name)
                for name in sorted(set(bands))}
    groups = {}
    for name in sorted(set(labels)):
        ids = [i for i, label in enumerate(labels) if label == name]
        groups[name] = dict(latch_to_show=distribution(delays[i] for i in ids),
                            start_to_show=distribution(stage["shown"][i]-stage["display_start"][i]
                                                       for i in ids))
    return dict(matched=len(labels), max_display_skew_ns=max(skew),
                clock_spread_ns=check["clock_spread_ns"],
                desired_equals_buffer_minus_one_times_33333333=from_zero,
                intervals=summary, latch_to_show=clusters, by_display_jank=groups,
                side_after_regular_latch=sum(regular(gaps["latch"][i]) for i in sides),
                side_with_delay_band_change=sum(bands[i] != bands[i+1] for i in sides),
                side_transitions=dict(sorted(changes.items())))


def analyze(root, tool, parsed=None):
    text = (parsed.read_text() if parsed else subprocess.run(
        [tool, "query", "--no-agent", "--quiet", "--format", "csv",
         root / "trace.pftrace", delivery.query_sql(root)], capture_output=True, text=True, check=True).stdout)
    tables = [list(csv.DictReader(io.StringIO(s))) for s in text.strip().split("\n\n")]
    if len(tables) != 3:
        raise ValueError("expected three trace_processor CSV tables")
    profile, = root.glob("fold-profiler-*.csv")
    with profile.open() as stream:
        return summarize(stream, *tables, latency(root), (root / "layer").read_text().strip())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--tool", default="trace_processor_shell")
    choice.add_argument("--parsed", type=Path)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(analyze(args.run, args.tool, args.parsed), indent=2))
    except (OSError, KeyError, ValueError, TypeError, csv.Error, subprocess.CalledProcessError) as error:
        parser.error(str(error))
