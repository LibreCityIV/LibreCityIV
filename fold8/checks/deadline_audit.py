"""Audit Fold8 30 FPS deadlines on the 60 Hz layer. Emit aggregates in input order.

The two step ranges follow from fold8_clock.h for consecutive submissions.
Layer history cannot verify frame IDs, submit times or the actual latch cutoff.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median

import cadence
import road


P = 33_333_333
SEED = 21_000_000
# next = previous + P. If next <= now + 2 ms, now + 21 ms advances by
# at least P + 19 ms. If next > now + P + floor(P/4), the upper bound
# for the short step is exclusive.
LATE_MIN = P + SEED - 2_000_000
EARLY_LIMIT = SEED - P//4


def step(delta):
    if delta < 0:
        raise ValueError("decreasing request on a monotonic Fold8 stream")
    if not delta:
        return "repeat"
    if delta == P:
        return "regular"
    if delta < EARLY_LIMIT:
        return "short"
    if delta >= LATE_MIN:
        return "large"
    return "other"


def histories(root):
    windows = cadence.analyze(root, periods=True)
    if any(not 16_600_000 <= w[k] <= 16_750_000 for w in windows
           for k in ("begin_period_ns", "end_period_ns")):
        raise ValueError("expected 60 Hz histories")
    replaced = {}
    shown = cadence.triplets(root, windows, replacements=replaced)
    # Keep the requested times of zero-ready predecessors. In an overlap,
    # the first group in a later dump can be a suffix of the previous one.
    history = {}
    for i in range(len(windows)+1):
        groups = {}
        for line in (root / f"layer{i:02}.txt").read_text().splitlines()[1:]:
            q, s, _ = map(int, line.split())
            if shown[0][0] <= s < 2**62:
                if not 0 < q <= s or s-q >= 1_000_000_000:
                    raise ValueError("zero, future or stale Fold8 request")
                groups.setdefault(s, []).append(q)
        for j, (s, requests) in enumerate(groups.items()):
            full = history.setdefault(s, requests)
            if requests != (full if j else full[-len(requests):]):
                raise ValueError("inconsistent replacement history")
    if any(history[s][-1] != q or len(history[s]) != 1+replaced.get(s, 0) for s, q, _ in shown):
        raise ValueError("incomplete replacement history")
    # The origin contributes its final request only, never a measured gap.
    return shown, [[shown[0][1]], *(history[s] for s, _, _ in shown[1:])]


def distribution(values):
    if not values:
        return None
    return [round(v/1e6, 6) for v in (min(values), median(values), max(values))]


def analyze(root):
    shown, groups = histories(root)
    raw = [q for group in groups for q in group]
    deltas = [b-a for a, b in zip(raw, raw[1:])]
    counts, shift = Counter(), Counter()
    for delta in deltas:
        kind = step(delta)
        counts[kind] += 1
        shift[kind] += delta-P
    replaced = len(raw)-len(shown)
    # The request steps include replaced buffers. Undo their nominal periods
    # before comparing against the number of distinct display intervals.
    n = len(shown)-1
    duration = shown[-1][0]-shown[0][0]
    edge = (shown[-1][0]-raw[-1]) - (shown[0][0]-raw[0])
    excess = duration-n*P
    if sum(shift.values()) + replaced*P + edge != excess:
        raise ValueError("inconsistent phase accounting")
    # For display i the complete raw request group ends at raw[end[i]].
    end = [0]
    for group in groups[1:]:
        end.append(end[-1]+len(group))
    pairs = sum(deltas[j-1] == P and step(deltas[j]) == "short"
                for i in range(1, n+1) for j in range(end[i-1]+1, end[i]))
    gaps = road.long_intervals(shown)

    def detail(ready_late):
        selected = [i for i in range(1, n+1)
                    if shown[i][0]-shown[i-1][0] > 49_900_000
                    and shown[i][1]-shown[i-1][0] > P
                    and (shown[i][2]-shown[i-1][0] > P) == ready_late]
        def bracketed(i):
            return (1 < i < n and all(len(groups[j]) == 1 for j in (i-1, i, i+1))
                    and shown[i-1][1]-shown[i-2][1] == P
                    and shown[i+1][1]-shown[i][1] == P)

        diff = [shown[i][1]-shown[i-1][1] for i in selected]
        margin = [shown[i-1][0]+P-shown[i][2] for i in selected]
        late = [shown[i][1]-shown[i-1][0]-P for i in selected]
        return dict(n=len(selected), large_step=sum(d >= LATE_MIN for d in diff),
                    large_between_regular_without_replacements=sum(
                        d >= LATE_MIN and bracketed(i) for i, d in zip(selected, diff)),
                    exact_multiple_of_period=sum(d > P and d % P == 0 for d in diff),
                    step_min_median_max_ms=distribution(diff),
                    request_lateness_min_median_max_ms=distribution(late),
                    ready_margin_min_median_max_ms=distribution(margin),
                    margin_below_2ms=sum(0 <= v < 2_000_000 for v in margin),
                    margin_at_least_8ms=sum(v >= 8_000_000 for v in margin),
                    ready_after_previous_request_plus_period=sum(
                        shown[i][2] > shown[i-1][1]+P for i in selected))

    return dict(intervals=n, duration_ns=duration, nominal_period_ns=P,
                short_below_ns=EARLY_LIMIT, large_from_ns=LATE_MIN,
                raw_step_counts=dict(counts), long_intervals=gaps,
                request_only_late=detail(False), both_late=detail(True),
                replaced_rows=replaced, replaced_regular_then_short=pairs,
                phase_ns=dict(raw_step_shift=dict(shift), raw_net=sum(shift.values()),
                              replacement_correction=replaced*P, edge_change=edge,
                              displayed_excess=excess))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path, nargs="+")
    args = parser.parse_args()
    output = []
    for index, root in enumerate(args.runs, 1):
        try:
            output.append(analyze(root))
        except (OSError, ValueError):
            parser.error(f"invalid or incomplete Fold8 deadline history in input {index}")
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
