"""Check FrameTracer coverage against FoldProfiler for one numbered SurfaceView.

Queue inside the same-numbered Present checks consistency of independent counters.
--history checks exact display timestamps. The third latency column can match
Queue instead of AcquireFenceSignaled. Never fill gaps from a nearby timestamp.
"""
import argparse
import csv
import json
from pathlib import Path

import cadence
import deadline_audit
import present
import road


QUEUE, READY, LATCH, SHOWN = STAGES = ('Queue', 'AcquireFenceSignaled', 'Latch', 'PresentFenceSignaled')


def query_sql(layer):
    """Return two Trace Processor queries for sf-quality and sf-frames.csv."""
    cadence.native_package(layer)
    return Path(__file__).with_suffix('.sql').read_text().format(layer=layer)


def summarize(clock, rows, profile, history=None):
    lo, hi = int(clock['min_ns']), int(clock['max_ns'])
    if (int(clock['clocks']) < 2 or int(clock['lost']) or
            hi-lo != int(clock['drift']) or not 0 <= hi-lo <= 100_000):
        raise ValueError('trace loss or clock drift')
    events = {k: {} for k in STAGES}
    layers = set()
    for row in rows:
        if row['name'] not in events:
            continue
        layers.add(row['layer_name'])
        stage, f = events[row['name']], int(row['f'])
        if f <= 0 or f in stage:
            raise ValueError('unnumbered or ambiguous FrameTracer event')
        stage[f] = int(row['ts'])
    if len(layers) != 1:
        raise ValueError('need one exact SurfaceView')
    layer, = layers
    cadence.native_package(layer)
    numbers = set().union(*events.values())
    first, last = min(numbers), max(numbers)

    def missing(ids):
        # Inclusive ranges, including gaps where every event is absent.
        edges = [first-1, *sorted(ids), last+1]
        return [[a+1, b-1] for a, b in zip(edges, edges[1:]) if b > a+1]

    info = present.summarize(profile)
    if (not info['complete'] or info['pauses'] or info['thread_changes'] or
            info['failed'] or info['skipped'] or len(info['paths']) != 1):
        raise ValueError('need one complete unpaused Present stream')
    profile.seek(0)
    matched = set()
    for p in csv.DictReader(present.rows(profile, {}, [])):
        f, start = int(p['frame']), int(p['start_ns'])
        q = events[QUEUE].get(f)
        if (q is not None and not int(p['pause_before']) and not int(p['pause_after'])
                and start <= q-hi <= q-lo <= start+int(p['backend_ns'])):
            matched.add(f)

    result = dict(first=first, last=last, clock_spread_ns=hi-lo, queue_in_present=len(matched),
                  unmatched_queue=sorted(events[QUEUE].keys()-matched), stages={})
    for name, stamps in events.items():
        ids = matched.intersection(stamps)
        gaps = {f: stamps[f]-stamps[f-1] for f in ids if f-1 in ids}
        if name in (QUEUE, SHOWN) and any(dt <= 0 for dt in gaps.values()):
            raise ValueError('repeated or reversed queue or display')
        result['stages'][name] = dict(
            observed=len(stamps), missing=missing(stamps), matched=len(ids), intervals=len(gaps),
            min_median_max_ms=deadline_audit.distribution(gaps.values()),
            long_frames=sorted(f for f, dt in gaps.items() if dt > 49_900_000))
    if history is not None:
        expected, times = history
        if layer != expected:
            raise ValueError('different SurfaceView')
        ready = {s: r for s, _, r in times}
        # Display history and the display fence belong to SurfaceFlinger.
        # Queue can be asynchronous to D3D Present. Keep the CPU cross-check
        # separate and accept only exact observations at either clock endpoint.
        exact = [(f, s-d, d) for f, s in events[SHOWN].items()
                 for d in {lo, hi} if s-d in ready]
        if (len(ready) != len(times) or len({f for f, _, _ in exact}) != len(exact) or
                len({s for _, s, _ in exact}) != len(exact)):
            raise ValueError('ambiguous display timestamps')
        ordered = sorted(exact)
        if any(b[1] <= a[1] for a, b in zip(ordered, ordered[1:])):
            raise ValueError('reversed display timestamps')
        acquire = {s: events[READY][f]-d for f, s, d in exact if f in events[READY]}
        # A queued buffer can still be rendering. Classify a queue substitution
        # only with a distinct, observed acquire timestamp on this exact frame.
        queued = [acquire[s]-ready[s] for f, s, d in exact
                  if s in acquire and f in events[QUEUE] and ready[s] == events[QUEUE][f]-d < acquire[s]]
        result['history'] = summary = dict(
            displays=len(times), exact_shown=len(exact), observed_acquire=len(acquire),
            without_present_match=[f for f, _, _ in ordered if f not in matched],
            exact_pairs=sum(t == ready[s] for s, t in acquire.items()),
            queue_as_ready=len(queued),
            queue_to_acquire_ms=deadline_audit.distribution(queued))
        if len(acquire) == len(times) and all(0 < t <= s for s, t in acquire.items()):
            summary['acquire_to_show_ms'] = deadline_audit.distribution(
                [s-t for s, t in acquire.items()])
            summary['acquire_split'] = road.long_intervals(
                [(s, request, acquire[s]) for s, request, _ in times])
    return result


def analyze(root, *, history=False):
    with (root/'sf-quality').open() as stream:
        clock, = csv.DictReader(stream)
    profile, = root.glob('fold-profiler*.csv')
    reference = None
    if history:
        reference = ((root/'layer').read_text().strip(),
                     cadence.triplets(root, cadence.analyze(root), replacements={}))
    with profile.open() as p, (root/'sf-frames.csv').open() as raw:
        return summarize(clock, csv.DictReader(raw), p, reference)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--history', action='store_true')
    args = parser.parse_args()
    try:
        print(json.dumps(analyze(args.run, history=args.history), indent=2))
    except (OSError, KeyError, ValueError, TypeError, csv.Error) as error:
        parser.error(str(error))
