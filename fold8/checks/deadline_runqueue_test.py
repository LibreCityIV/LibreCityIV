"""Scheduler partitions deliberately use different entry and display clocks."""
import json
import os
from pathlib import Path
import unittest

import deadline_runqueue as rq


MS = 1_000_000
EDGES = [0, 5*MS, 9*MS, 20*MS]
OWNER = ("process", "dxvk-submit-id")


def fixture():
    # One wait crosses a QueuePresentKHR boundary. A change from R to R+
    # with no intervening execution is still a continuous runnable segment.
    return [(OWNER[0], name+"-id", name, start*MS, length*MS, state)
            for name in rq.THREADS
            for start, length, state in [(-2, 4, "Running"), (2, 2, "R"), (4, 2, "R+"),
                                         (6, 2, "Running"), (8, 4, "S"), (12, 1, "D"),
                                         (13, 1, "R"), (14, 1, "Running"), (15, 1, "R"),
                                         (16, 9, "S")]]


class RunqueueTest(unittest.TestCase):
    def test_exact_coverage_and_boundary_clipping(self):
        windows = rq.partition(EDGES, OWNER, fixture())
        for rows in windows.values():
            for start, end, row in zip(EDGES, EDGES[1:], rows):
                self.assertEqual(sum(row[k] for k in set(rq.STATES.values())), end-start)
            self.assertEqual([r["longest"] for r in rows], [3*MS, MS, MS])
            self.assertEqual([r["preempted"] for r in rows], [MS, MS, 0])
            self.assertEqual([r["sleeping"] for r in rows], [0, MS, 7*MS])
            self.assertEqual(rows[2]["blocked"], MS)

    def test_display_labels_do_not_define_cpu_boundaries(self):
        frames = [dict(queue=q, shown=s*MS, requested=d*MS, ready=r*MS, buffers=n)
                  for q, s, d, r, n in zip(EDGES, [0, 33, 83, 133], [-12, 25, 72, 128],
                                          [-11, 20, 65, 122], [1, 2, 1, 1])]
        report = rq.summarize(frames, rq.partition(EDGES, OWNER, fixture()))
        self.assertEqual(report["coverage_ns_per_thread"], 20*MS)
        self.assertEqual(report["other_intervals"], 0)
        regular = report["regular_1ms"]
        self.assertEqual(regular["replaced_rows"], 1)
        self.assertEqual(regular["any_main_render_submit_single_ge_2ms"], 1)
        self.assertEqual(regular["threads"]["GTA4_Main"]["runnable_pct"], 60)
        self.assertEqual(report["request_only"]["queue_gap"]["mean_ms"], 4)
        late = report["both_late"]["threads"]["dxvk-submit"]
        self.assertEqual(late["runnable_total_ge_2ms"], 1)
        self.assertEqual(late["runnable_single_ge_2ms"], 0)
        self.assertNotIn(OWNER[1], json.dumps(report))

    def test_deadlines_split_one_wait_at_queue_entry(self):
        windows = rq.partition(EDGES, OWNER, fixture())
        t = 10**15
        slot = t+rq.P
        frames = [dict(queue=EDGES[0], shown=t),
                  dict(queue=EDGES[1], shown=t+50*MS, requested=slot, ready=slot+1, buffers=2),
                  dict(queue=EDGES[2], shown=t+100*MS, requested=slot+50*MS, ready=slot+50*MS, buffers=1),
                  # Exactly 49.9 ms, even if both times are late.
                  dict(queue=EDGES[3], shown=t+149_900_000, requested=slot+100*MS+1,
                       ready=slot+100*MS+1, buffers=1)]
        old = rq.summarize(frames, windows)
        self.assertEqual(old, dict(intervals=3, coverage_ns_per_thread=20*MS, other_intervals=3,
                                   regular_1ms=dict(n=0), request_only=dict(n=0), both_late=dict(n=0)))
        report = rq.summarize(frames, windows, deadlines=True)
        ready, neither = report["ready_only"], report["neither_late"]
        self.assertEqual((ready["n"], neither["n"], report["other_intervals"]), (1, 1, 1))
        self.assertEqual((ready["queue_gap"]["mean_ms"], neither["queue_gap"]["mean_ms"]), (5, 4))
        self.assertEqual(ready["replaced_rows"], 1)
        # All three watched threads wait from 2 to 6 ms. Count one stall, not three.
        self.assertEqual(ready["any_main_render_submit_single_ge_2ms"], 1)
        self.assertEqual(neither["any_main_render_submit_single_ge_2ms"], 0)
        for name in rq.THREADS:
            self.assertEqual(ready["threads"][name]["runnable"]["mean_ms"], 3)
            self.assertEqual(neither["threads"][name]["runnable"]["mean_ms"], 1)

    def test_deadline_categories_are_exclusive(self):
        windows = rq.partition(EDGES[:2], OWNER, fixture())
        first = dict(queue=0, shown=10**15)
        slot = first["shown"]+rq.P
        for request, ready, key in [(0, 0, "neither_late"), (0, 1, "ready_only"),
                                    (1, 0, "request_only"), (1, 1, "both_late")]:
            with self.subTest(key=key):
                last = dict(queue=EDGES[1], shown=first["shown"]+49_900_001, buffers=1,
                            requested=slot+request, ready=slot+ready)
                report = rq.summarize([first, last], windows, deadlines=True)
                self.assertEqual((report[key]["n"], report["other_intervals"]), (1, 0))

    def test_unknown_deadline_is_not_on_time(self):
        windows = rq.partition(EDGES[:2], OWNER, fixture())
        first = dict(queue=0, shown=10**15)
        for key in ("requested", "ready"):
            for value in (None, 0, "unknown", 2**63-1):
                with self.subTest(key=key, value=value):
                    last = dict(queue=EDGES[1], shown=first["shown"]+50*MS, buffers=1,
                                requested=first["shown"]+rq.P+1, ready=first["shown"]+rq.P+1)
                    last[key] = value
                    report = rq.summarize([first, last], windows, deadlines=True)
                    self.assertEqual(report["other_intervals"], 1)

    def test_gaps_duplicates_owner_and_unknown_states_are_rejected(self):
        data = fixture()
        for broken in (data[:-1], data[1:], data[:2]+data[3:], data[:2]+data[1:],
                       [(*data[0][:-1], "unknown")]+data[1:],
                       [(OWNER[0], "other", *data[0][2:])]+data[1:]):
            with self.assertRaises(ValueError):
                rq.partition(EDGES, OWNER, broken)
        with self.assertRaises(ValueError):
            rq.partition(EDGES, (OWNER[0], "wrong-thread"), data)
        with self.assertRaises(ValueError):
            rq.partition(EDGES[:-1]+[EDGES[-2]], OWNER, data)

    @unittest.skipUnless(os.getenv("FOLD8_A5") and os.getenv("TRACE_PROCESSOR"), "private a5 trace")
    def test_recorded_aggregate(self):
        control = Path(__file__).resolve().parents[1]/"evidence/deep-runqueue.json"
        self.assertEqual(rq.analyze(Path(os.environ["FOLD8_A5"]), os.environ["TRACE_PROCESSOR"]),
                         json.loads(control.read_text()))


if __name__ == "__main__":
    unittest.main()
