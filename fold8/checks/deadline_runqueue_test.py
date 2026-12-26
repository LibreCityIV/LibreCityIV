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
