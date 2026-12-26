"""Synthetic numbered BufferQueue and SF events, including an unused commit."""
import json
import os
from pathlib import Path
import unittest

import deadline_trace as trace


MS = 1_000_000
T = 10**15
OFF = -10**12


def fixture():
    times, groups, displays, events = [], [], [], []

    def event(ms, dur, name, track=1):
        events.append(dict(ts=T+int(ms*MS)-OFF, dur=int(dur*MS), name=name, track=track))

    def queue(n, ms):
        event(ms, .5, "QueuePresentKHR", 3)
        event(ms+.1, .2, f"acquireNextBufferLocked - test frame={n}", 3)

    def commit(token, ms):
        event(ms, 1, f"commit {token}")
        event(ms+.1, .2, "TransactionHandler:flushTransactions")

    def display(n, shown, requested, ready, token, replaced=False):
        start = shown-8
        commit(token, start)
        if replaced:
            event(start+.4, 0, f"setBuffer test - {n-1}")
        event(start+.5, 0, f"setBuffer test - {n}")
        event(start+.6, 0, f"latchBuffer test - {n}")
        event(start+.7, 0, f"[test] desiredPresentTime= {T+requested*MS} old")
        times.append((T+shown*MS, T+requested*MS, T+ready*MS))
        groups.append([T+q*MS for q in ([requested-9, requested] if replaced else [requested])])
        displays.append(dict(ts=T+start*MS-OFF, shown=T+shown*MS-OFF+100, token=token))

    queue(7, -39)
    display(7, 0, -18, -22, 10)
    queue(8, 15)
    commit(11, 25)  # No DisplayFrame for this check.
    event(25.2, .01, f"not current desiredPresentTime: {T+36*MS} expectedPresentTime: {T+33*MS}")
    display(8, 50, 36, 30, 12)
    queue(9, 48)
    queue(10, 57)
    display(10, 83, 78, 70, 13, replaced=True)
    return times, groups, [dict(ticks=2, off=OFF, drift=52, lost=0)], displays, sorted(
        events, key=lambda e: e["ts"])


def run(data):
    return trace.summarize(*trace.match(*data))


class DeadlineTraceTest(unittest.TestCase):
    def test_exact_request_and_single_latch_for_two_buffers(self):
        result = run(fixture())
        self.assertEqual((result["matched_displays"], result["matched_submissions"]), (3, 4))
        self.assertEqual(result["max_display_skew_ns"], 100)
        self.assertEqual(result["raw_steps"]["large"], dict(n=1, near_seed=1, threshold_at_queue=1))
        self.assertEqual(result["raw_steps"]["short"], dict(n=1, near_seed=1, threshold_at_queue=1))
        block = result["long_intervals"]["request_only"]
        self.assertEqual(block["gaps"]["queue"]["over_49_9_ms"], 1)
        self.assertEqual(block["not_current_exact_request"], 1)
        self.assertEqual(block["ready_by_check"], 0)
        self.assertEqual(block["ready_by_expected"], 1)
        self.assertEqual(block["request_minus_expected_ms"], [3, 3, 3])
        self.assertEqual(block["ready_over_4ms_after_prior_flush"], 1)
        self.assertEqual(result["regular_1ms"]["without_intermediate_flush"], 1)
        self.assertNotIn(str(T), json.dumps(result))

    def test_nearby_marker_belongs_to_another_transaction(self):
        data = fixture()
        marker = next(e for e in data[-1] if e["name"].startswith("not current"))
        marker["name"] = marker["name"].replace(str(T+36*MS), str(T+36*MS+1))
        block = run(data)["long_intervals"]["request_only"]
        self.assertEqual(block["intermediate_flush"], 1)
        self.assertEqual(block["not_current_exact_request"], 0)
        self.assertIsNone(block["request_minus_expected_ms"])

    def test_incomplete_or_inconsistent_matches_fail(self):
        for fault in ("skew", "loss", "missing_flush", "queue_track", "buffer", "request", "duplicate"):
            with self.subTest(fault=fault):
                times, groups, clock, displays, events = fixture()
                if fault == "skew":
                    displays[1]["shown"] += 100_001
                elif fault == "loss":
                    clock[0]["lost"] = 1
                elif fault == "missing_flush":
                    events.remove(next(e for e in events if e["name"].startswith("Transaction")
                                       and e["ts"] == T+25_100_000-OFF))
                elif fault == "queue_track":
                    next(e for e in events if e["name"].endswith("frame=9"))["track"] = 4
                elif fault == "buffer":
                    groups[-1].pop(0)
                elif fault == "request":
                    groups[1][-1] += 1
                else:
                    displays.append(displays[-1])
                with self.assertRaises((ValueError, KeyError)):
                    run((times, groups, clock, displays, events))

    @unittest.skipUnless(os.getenv("FOLD8_A5") and os.getenv("TRACE_PROCESSOR"), "private a5 trace")
    def test_recorded_aggregate(self):
        control = Path(__file__).resolve().parents[1]/"evidence/deep-latch.json"
        self.assertEqual(trace.analyze(Path(os.environ["FOLD8_A5"]), os.environ["TRACE_PROCESSOR"]),
                         json.loads(control.read_text()))


if __name__ == "__main__":
    unittest.main()
