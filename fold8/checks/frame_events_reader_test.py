"""Black-box v1 report and small mutations of the independent A3 example."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

import frame_events as reader


HERE = Path(__file__).parent


class ReaderTest(unittest.TestCase):
    def setUp(self):
        self.path = HERE/"frame_events_v1.json"
        self.data = json.loads(self.path.read_text())
        self.rows = self.data["events"]

    def row(self, kind, seq):
        return next(r for r in self.rows if r["kind"] == kind and r["seq"] == seq)

    def test_cli_matches_independent_example(self):
        result = subprocess.check_output([sys.executable, "-B", reader.__file__, self.path])
        self.assertEqual(json.loads(result), json.loads((HERE/"frame_events_v1.expected.json").read_text()))

    def test_absent_display_links_do_not_create_stalls(self):
        for r in self.rows:
            if r["kind"] == "shown":
                r["present"] = None
        result = reader.analyze(self.data)
        self.assertTrue(all(d["frame"] is d["queue_seq"] is None for d in result["displays"]))
        self.assertEqual(result["gaps"][0]["case"], "ready_only")
        self.rows[:] = [r for r in self.rows if r["kind"] != "shown"]
        self.rows.remove(self.row("begin", 6))
        result = reader.analyze(self.data)
        self.assertEqual((result["displays"], result["gaps"], result["unfinished"]), ([], [], None))

    def test_no_bridge_across_lost_display_or_generation(self):
        self.rows[:] = [r for r in self.rows if (r["kind"], r["seq"]) != ("shown", 2)]
        result = reader.analyze(self.data)
        self.assertEqual(result["gaps"], [])
        self.assertIn({"kind": "shown", "seq": 2}, result["missing"])
        self.assertEqual(result["displays"][-1]["queue_seq"], 5)

    def test_ambiguous_present_does_not_pick_a_queue(self):
        self.row("queue", 2)["present"] = 23
        result = reader.analyze(self.data)
        self.assertEqual(result["rejected_feedback"], [{"seq": 1, "reason": "ambiguous_queue"}])
        self.assertEqual(result["displays"][1], dict(window=7, token=202, frame=None, queue_seq=None))
        self.assertEqual(result["replaced"], [dict(window=7, token=202, buffer=42)])

    def test_broken_begin_does_not_destroy_a_verified_queue_link(self):
        self.rows.remove(self.row("begin", 3))
        display = reader.analyze(self.data)["displays"][1]
        self.assertEqual((display["frame"], display["queue_seq"]), (None, 3))
        self.row("queue", 3)["clock"] = "local:9"
        self.assertIsNone(reader.analyze(self.data)["displays"][1]["queue_seq"])

    def test_tail_needs_foreground_stop_and_an_open_begin(self):
        window, stop = self.row("window", 2), self.row("stop", 1)
        for event, key, value in ((window, "foreground", False), (stop, "clock", "local:9"),
                                  (stop, "ts_ns", 1), (self.row("begin", 6), "frame", 1)):
            original = event[key]
            event[key] = value
            self.assertIsNone(reader.analyze(self.data)["unfinished"])
            event[key] = original
        self.rows.remove(stop)
        self.assertIsNone(reader.analyze(self.data)["unfinished"])

    def test_integer_thresholds_and_missing_readiness(self):
        t = 2**60+1
        a = dict(window=1, seq=1, clock="mono", token=1, ts_ns=t)
        slot = t+33_333_333
        b = dict(a, seq=2, token=2, ts_ns=t+49_900_000, requested_ns=slot, ready_ns=slot)
        self.assertIsNone(reader.long_gap(a, b, slot-t))
        b["ts_ns"] += 1
        for request, ready, case in ((0, 0, "neither_late"), (0, 1, "ready_only"),
                                     (1, 0, "request_only"), (1, 1, "both_late")):
            row = dict(b, requested_ns=slot+request, ready_ns=slot+ready)
            self.assertEqual(reader.long_gap(a, row, slot-t)["case"], case)
        self.assertEqual(reader.long_gap(a, dict(b, ready_ns=None), slot-t)["reason"], "missing_ready")

    def test_conflicts_and_invalid_order(self):
        for event, key, value in ((self.data, "version", 2), (self.row("shown", 2), "token", 201),
                                  (self.row("shown", 1), "latched", 42), (self.row("begin", 2), "seq", True),
                                  (self.row("queue", 5), "window", 7), (self.row("begin", 1), "ts_ns", 1.0)):
            original = event[key]
            event[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                reader.analyze(self.data)
            event[key] = original
        self.rows.append(dict(self.rows[-2], seq=7))
        with self.assertRaises(ValueError):
            reader.analyze(self.data)


if __name__ == "__main__":
    unittest.main()
