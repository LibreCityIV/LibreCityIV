"""Synthetic display histories, with nanosecond differences above float precision."""
import csv
import io
from itertools import accumulate
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import cadence


ORIGIN = (1 << 58) + 123
LAYER = "c0ffee SurfaceView[com.gta4recomp.fold8/com.gta4recomp.MainActivity]@0(BLAST)#42"


class CadenceTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name) / "probe"
        self.root.mkdir()
        (self.root / "layer").write_text(LAYER)
        self.sample(0, "init", [-100_000_000, -10, 0])

    def sample(self, i, phase, offsets):
        with (self.root / "sf.jsonl").open("a") as out:
            print(json.dumps({"i": i, "phase": phase}), file=out)
        path = self.root / f"layer{i:02}.txt"
        with path.open("w") as out:
            print("33333328\n0 0 0", file=out)
            for n, offset in enumerate(offsets):
                actual = ORIGIN + offset
                print(n, actual, 0 if n and offset == offsets[n-1] else actual - 1, file=out)
            print("0 9223372036854775807 0", file=out)

    def test_strict_thresholds_and_shared_boundary(self):
        first = list(accumulate([49_900_000, 49_900_001, 66_500_000, 66_500_001]))
        self.sample(1, "quiet", [-10, 0, *first, first[-1]])
        self.sample(2, "active", [*first[-2:], first[-1]+70_000_000])
        a, b = cadence.analyze(self.root)
        self.assertEqual((a["overlap"], a["duplicates"], a["intervals"]), (2, 1, 4))
        self.assertEqual((a["over_49_9_ms"], a["over_66_5_ms"]), (3, 1))
        self.assertEqual(a["peaks_window_s"], "0.099800001|0.166300001|0.232800002")
        self.assertEqual(a["max_ms"], "66.500001")
        self.assertEqual((b["intervals"], b["duration_s"]), (1, "0.070000000"))
        self.assertEqual(b["peaks_run_s"], "0.302800002")

    def test_guard_and_nearest_rank(self):
        last = 0
        for i, (left, right, phase) in enumerate([(0, 1, "quiet"), (1, 0, "quiet"),
                                                   (1, 1, "quiet"), (1, 1, "active")], 1):
            gaps = [30_000_000] * 20 + [70_000_000] + [30_000_000] * 20
            gaps[0] += left
            gaps[-1] += right
            offsets = list(accumulate(gaps, initial=last))
            self.sample(i, phase, offsets)
            last = offsets[-1]
        rows = cadence.analyze(self.root)
        self.assertEqual([r["quiet_inner"] for r in rows], [0, 0, 1, 0])
        # Rank 39 of 41. The last window has only 38 gaps of exactly 30 ms.
        self.assertEqual(rows[0]["p95_ms"], "30.000000")
        self.assertEqual(rows[-1]["p95_ms"], "30.000001")

    def test_overlap_required(self):
        for offsets, message in [([1, 2], "overlap"), ([-10, 1], "overlap"),
                                 ([-10, -5, 0, 1], "overlap"), ([0, 0], "no new"),
                                 ([0, 2, 1], "reversed")]:
            with self.subTest(offsets=offsets):
                (self.root / "sf.jsonl").unlink()
                self.sample(0, "init", [-100, -10, 0])
                self.sample(1, "quiet", offsets)
                with self.assertRaisesRegex(ValueError, message):
                    cadence.analyze(self.root)

    def test_period_snapshots_are_distinct_from_display_intervals(self):
        self.sample(1, "quiet", [0, 40_000_000])
        self.sample(2, "active", [40_000_000, 70_000_000])
        middle = self.root / "layer01.txt"
        middle.write_text(middle.read_text().replace("33333328", "16666664", 1))
        cmd = [sys.executable, "-B", cadence.__file__, "--periods", self.root]
        a, b = csv.DictReader(io.StringIO(subprocess.check_output(cmd, text=True)))
        self.assertEqual((a["begin_period_ns"], a["end_period_ns"]), ("33333328", "16666664"))
        self.assertEqual((b["begin_period_ns"], b["end_period_ns"]), ("16666664", "33333328"))
        self.assertEqual((a["max_ms"], b["max_ms"]), ("40.000000", "30.000000"))
        self.assertNotIn("begin_period_ns", cadence.analyze(self.root)[0])

    def test_input_identity(self):
        self.sample(2, "quiet", [0, 1])
        with self.assertRaisesRegex(ValueError, "index"):
            cadence.analyze(self.root)
        (self.root / "layer").write_text(LAYER.replace("fold8/", "different/"))
        with self.assertRaisesRegex(ValueError, "SurfaceView"):
            cadence.analyze(self.root)

    def test_winlator_requires_explicit_layer_and_keeps_gap_order(self):
        self.sample(1, "quiet", [0, 40_000_000, 70_000_000])
        for layer in (LAYER, "X++ window", "RequestedLayerState{X++ window#1}"):
            (self.root / "layer").write_text(layer)
            with self.assertRaisesRegex(ValueError, "Winlator"):
                cadence.analyze(self.root, winlator=True)
        (self.root / "layer").write_text("X++ window#23")
        with self.assertRaisesRegex(ValueError, "SurfaceView"):
            cadence.analyze(self.root)
        intervals = []
        cadence.analyze(self.root, winlator=True, intervals=intervals)
        self.assertEqual(intervals, [[40_000_000, 30_000_000]])

    def test_multiple_runs_and_redaction(self):
        self.sample(1, "quiet", [0, 90_000_000])
        other = self.root.parent / "other"
        other.mkdir()
        for f in self.root.iterdir():
            (other / f.name).write_bytes(f.read_bytes())
        cmd = [sys.executable, "-B", cadence.__file__, self.root, other]
        text = subprocess.check_output(cmd, text=True)
        self.assertNotIn(str(ORIGIN), text)
        self.assertNotIn(str(self.root.parent), text)
        self.assertNotIn("SurfaceView", text)
        self.assertEqual([r["run"] for r in csv.DictReader(io.StringIO(text))], ["probe", "other"])
        (other / "layer01.txt").unlink()
        bad = subprocess.run(cmd, capture_output=True, text=True)
        self.assertNotEqual(bad.returncode, 0)
        self.assertFalse(bad.stdout)
        self.assertNotIn(str(other), bad.stderr)


if __name__ == "__main__":
    unittest.main()
