"""Read one A3 v1 session. See frame_events_test.py for the event contract.

Use explicit window-local IDs only. Report internal sequence holes, never
infer a lost suffix or bridge an unobserved display. A queued frame without
a display link is ordinary. Only stop bounds an open foreground begin.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path

from deadline_audit import uint64


KINDS = ("window", "begin", "queue", "feedback", "shown", "stop")
NUMBERS = ("frame", "input", "tick", "submit", "present", "stage", "clock_version", "clock_frame",
           "clock_domain", "sample_ns", "target_ns", "requested_ns", "ready_ns", "token", "latched")


def capture(rows, missing, duplicates):
    seen, last, windows = {}, {}, set()
    current = None
    stopped = False
    for row in rows:
        kind, seq, window = row["kind"], row["seq"], row["window"]
        if (kind not in KINDS or not uint64(seq) or not seq or not uint64(window)
                or not uint64(row["ts_ns"]) or not isinstance(row["clock"], str) or not row["clock"]
                or any(row.get(k) is not None and not uint64(row[k]) for k in NUMBERS)):
            raise ValueError("invalid event fields")
        key = kind, seq
        if key in seen:
            if json.dumps(row, sort_keys=True) != json.dumps(seen[key], sort_keys=True):
                raise ValueError("conflicting duplicate")
            duplicates.append(dict(kind=kind, seq=seq))
            continue
        first = last.get(kind, 0)+1
        if stopped or seq < first:
            raise ValueError("reversed sequence or event after stop")
        if len(missing)+seq-first > 1_000_000:
            raise ValueError("sequence gap too large to enumerate")
        missing.extend(dict(kind=kind, seq=i) for i in range(first, seq))
        last[kind] = seq
        seen[key] = row
        if kind == "window":
            if window in windows or type(row["foreground"]) is not bool:
                raise ValueError("invalid window generation")
            windows.add(window)
            current = window
        if window != current:
            raise ValueError("event outside current window")
        stopped = kind == "stop"
        yield row


def long_gap(a, b, period):
    if (not a or a["window"] != b["window"] or a["clock"] != b["clock"]
            or b["seq"] != a["seq"]+1):
        return None
    ns = b["ts_ns"]-a["ts_ns"]
    if ns <= 0:
        raise ValueError("non-increasing displays")
    if ns <= 49_900_000:
        return None
    gap = {"window": b["window"], "from": a["token"], "to": b["token"], "ns": ns}
    slot = a["ts_ns"]+period
    if b.get("requested_ns") is None or b.get("ready_ns") is None:
        reason = "missing_request" if b.get("requested_ns") is None else "missing_ready"
        return dict(gap, case="unknown", reason=reason)
    cases = (("neither_late", "ready_only"), ("request_only", "both_late"))
    return dict(gap, case=cases[b["requested_ns"] > slot][b["ready_ns"] > slot])


def analyze(data):
    if (not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1
            or not uint64(data.get("session")) or not uint64(data.get("period_ns"))
            or not data["period_ns"] or not isinstance(data.get("events"), list)):
        raise ValueError("expected one v1 session")
    missing, duplicates, rejected, replaced, displays, gaps = [], [], [], [], [], []
    rows = list(capture(data["events"], missing, duplicates))
    starts, queues, shown = defaultdict(list), defaultdict(list), defaultdict(list)
    queued = set()
    active = tail = stop = None
    for row in rows:
        kind, window = row["kind"], row["window"]
        if kind == "window":
            active, tail = row, None
        elif kind == "begin":
            tail = row
            starts[window, row["frame"]].append(row)
        elif kind == "queue":
            queued.add((window, row["frame"]))
            if row["present"] is not None:
                queues[window, row["present"]].append(row)
            if tail and row["frame"] in (None, tail["frame"]):
                tail = None
        elif kind == "shown" and row["present"] is not None:
            shown[window, row["present"]].append(row)
        elif kind == "stop":
            stop = row

    tokens, used = set(), set()
    previous = None
    for row in rows:
        if row["kind"] not in ("shown", "feedback"):
            continue
        window, present = row["window"], row["present"]
        matches = queues[window, present]
        q = matches[0] if len(matches) == 1 else None
        if row["kind"] == "feedback":
            if not q:
                rejected.append(dict(seq=row["seq"], reason="ambiguous_queue" if matches else "missing_queue"))
            elif q["clock"] != row["clock"] or q["ts_ns"] > row["ts_ns"]:
                reason = "clock_mismatch" if q["clock"] != row["clock"] else "time_order"
                rejected.append(dict(seq=row["seq"], reason=reason))
            continue
        token, buffers = row["token"], row["set_buffers"]
        if (not uint64(token) or (window, token) in tokens or not isinstance(buffers, list) or not buffers
                or (row.get("ready_ns") is not None and row["ready_ns"] > row["ts_ns"])
                or buffers[-1] != row["latched"] or not all(uint64(b) for b in buffers)
                or any(b != a+1 for a, b in zip(buffers, buffers[1:]))
                or any((window, b) in used for b in buffers)):
            raise ValueError("ambiguous token or buffer history")
        tokens.add((window, token))
        used.update((window, b) for b in buffers)
        replaced.extend(dict(window=window, token=token, buffer=b) for b in buffers[:-1])
        frame = queue_seq = None
        if (q and len(shown[window, present]) == 1 and q["clock"] == row["clock"]
                and q["ts_ns"] <= row["ts_ns"] and (q.get("target_ns") in (None, 0)
                    or row.get("requested_ns") in (None, q["target_ns"]))):
            queue_seq = q["seq"]
            begin = starts[window, q["frame"]]
            if (len(begin) == 1 and begin[0]["clock"] == q["clock"] and begin[0]["ts_ns"] <= q["ts_ns"]):
                frame = q["frame"]
        displays.append(dict(window=window, token=token, frame=frame, queue_seq=queue_seq))
        if gap := long_gap(previous, row, data["period_ns"]):
            gaps.append(gap)
        previous = row

    unfinished = None
    if (stop and tail and active["foreground"] and tail["frame"] is not None
            and (tail["window"], tail["frame"]) not in queued
            and len(starts[tail["window"], tail["frame"]]) == 1
            and active["clock"] == tail["clock"] == stop["clock"]
            and active["ts_ns"] <= tail["ts_ns"] <= stop["ts_ns"]):
        unfinished = dict(window=tail["window"], frame=tail["frame"], last="begin",
                          observed_ns=stop["ts_ns"]-tail["ts_ns"])
    return dict(version=1, session=data["session"], missing=missing, duplicates=duplicates,
                rejected_feedback=rejected, replaced=replaced, displays=displays, gaps=gaps, unfinished=unfinished)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session", type=Path)
    args = parser.parse_args()
    try:
        report = analyze(json.loads(args.session.read_text()))
    except (OSError, KeyError, TypeError, ValueError):
        parser.error("invalid or inconsistent v1 frame events")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
