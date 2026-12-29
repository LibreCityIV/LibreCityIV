"""Audit Fold8 30 FPS deadlines. Emit aggregates in input order.

By default read 60 Hz layer histories. Step sizes are historical heuristics,
not the clock's decisions. With --decisions read A3 v1 JSON files instead.
Coverage ends at the last observed queue sequence. A lost tail is unknown.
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
# Historical restart model only. If next <= now + 2 ms, now + 21 ms advances by
# at least P + 19 ms. If next > now + P + floor(P/4), the upper bound
# for the short step is exclusive.
LATE_MIN = P + SEED - 2_000_000
EARLY_LIMIT = SEED - P//4

# FoldPresentClock::Decision v2. ID 0 (None) is not a recorded call.
CLOCK_VERSION = 2
BRANCHES = {1: "seed", 2: "seed_clamp", 3: "regular", 4: "late", 5: "early",
            6: "early_clamp", 7: "repeat", 8: "reset_input", 9: "reset_feedback",
            10: "reset_lead"}
ZERO_RESULT = {"repeat", "reset_input", "reset_feedback", "reset_lead"}


def uint64(value):
    return type(value) is int and 0 <= value < 2**64


def valid_result(branch, sample, target):
    # Check bounds on a reported v2 result, without assigning a branch.
    if branch in ZERO_RESULT:
        return target == 0
    lead = target-sample
    if branch == "late":
        return lead == 2_000_000
    if branch == "seed":
        return lead == SEED
    if branch in ("seed_clamp", "early_clamp"):
        return lead == P
    return 2_000_000 < lead <= P


def decisions(data):
    """Count only direct observations. Never recover a branch from a target delta."""
    if (not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1
            or not uint64(data.get("session")) or not isinstance(data.get("events"), list)):
        raise ValueError("expected one v1 session")
    seen = {}
    branches = Counter()
    last = duplicates = missing = other = invalid = zero = 0
    fields = ("clock_frame", "clock_domain", "sample_ns", "target_ns")
    for row in data["events"]:
        if not isinstance(row, dict) or not isinstance(row.get("kind"), str):
            raise ValueError("invalid event")
        if row["kind"] != "queue":
            continue
        seq = row.get("seq")
        if not uint64(seq) or not seq:
            raise ValueError("invalid queue sequence")
        if seq <= last:
            if seen.get(seq) != row:
                raise ValueError("conflicting or reversed queue sequence")
            duplicates += 1
            continue
        seen[seq] = row
        last = seq
        version = row.get("clock_version")
        branch = row.get("branch")
        if version is None:
            missing += 1
        elif not uint64(version):
            invalid += 1
        elif version != CLOCK_VERSION:
            other += 1
        elif branch is None or any(row.get(k) is None for k in fields):
            missing += 1
        else:
            if type(branch) is int:
                branch = BRANCHES.get(branch)
            if (branch not in BRANCHES.values() or not all(uint64(row[k]) for k in fields)
                    or not valid_result(branch, row["sample_ns"], row["target_ns"])):
                invalid += 1
                continue
            branches[branch] += 1
            zero += row["target_ns"] == 0
    return dict(clock_version=CLOCK_VERSION, through_queue_seq=last, missing_queue=last-len(seen),
                duplicate_queue=duplicates, missing_decision=missing, other_version=other,
                invalid_decision=invalid, covered=sum(branches.values()), zero_targets=zero,
                branch_counts=dict(branches))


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
    parser.add_argument("--decisions", action="store_true",
                        help="read linked clock decisions in v1 event files instead of run directories")
    parser.add_argument("runs", type=Path, nargs="+")
    args = parser.parse_args()
    if not args.decisions:
        try:
            cadence.same_package(args.runs)
        except (OSError, ValueError):
            parser.error("expected a single Fold8 package across histories")
    output = []
    for index, root in enumerate(args.runs, 1):
        try:
            output.append(decisions(json.loads(root.read_text())) if args.decisions else analyze(root))
        except (OSError, ValueError):
            if args.decisions:
                parser.error(f"invalid decision stream in input {index}")
            parser.error(f"invalid or incomplete Fold8 deadline history in input {index}")
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
