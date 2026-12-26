"""Chronological controls and portable checks of old road reports."""
from contextlib import redirect_stderr, redirect_stdout
import csv
from dataclasses import replace
from datetime import timezone
import io
import itertools
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import drive_motion_test as mock
import drive_series as series
import launch_test

EVIDENCE = Path(__file__).resolve().parents[1]/"evidence"


def capture(root, win, shift):
    mock.fixture(root, 100, win, shift_s=shift)
    (root/"game.cfg").write_bytes(bytes(1469))
    (root/"heat.csv").write_text("t,status,skin\n"+"".join(f"{i},1,39\n" for i in range(230)))
    (root/"sample-span.txt").write_text("20 120")
    log = ("Enabling frame rate limiter (30.0 FPS)\nPresent mode: VK_PRESENT_MODE_FIFO_KHR\n"
           "Buffer size: 2040x1540\n")
    if win:
        (root/"raw").mkdir()
        (root/"raw/GTAIV_d3d9.log").write_text(log+"Build: x86 clang\n")
        (root/"raw/setup").write_text(series.launch_stop.VERIFIED.split("=")[1]+"  GTAIV.exe\n"+
                                      "b"*64+"  drive_c/windows/syswow64/d3d9.dll\n")
    else:
        with (root/"run.log").open("a") as out:
            print(log+"Build: aarch64 clang", series.launch_stop.VERIFIED, file=out)
            for tag, message in series.launch_stop.STEPS:
                print(launch_test.line(tag, message), file=out)
        (root.parent/(root.name+".log")).write_text("installed "+"c"*64+"\ntarget "+"a"*64+"\n")


class SeriesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.roots = [Path(temp.name)/f"private-{i}" for i in range(6)]
        cls.runs = []
        for i, root in enumerate(cls.roots):
            capture(root, i in (3, 4), i*300)
            cls.runs.append(series.load(root, mock.OFFSETS, timezone.utc, (0, 250), 100))

    def test_control_and_reversed_order(self):
        rows = list(series.analyze(self.runs, (0, 250), 100))
        base = [r for r in rows if r["selection"] == "speed3"]
        self.assertEqual([r["order"] for r in base], ["AA", "AA", "AB", "AB", "BA", "BA"])
        self.assertEqual([r["platform"] for r in base], ["ARM64"]*3+["Reference 150"]*2+["ARM64"])
        for r in rows:
            self.assertEqual(r["build_sha256"], ("b" if r["platform"] == "Reference 150" else "a")*64)
            self.assertEqual(r["over_49_9_ms"], 1)
            self.assertEqual(r["both_long_windows"], 1)
            self.assertEqual(r["p99_ms"], 33.333343)
            self.assertEqual(r["long_ready_late_request_by_slot"], 1)
            self.assertAlmostEqual(r["long_per_1000"], 1000/r["n"])
        self.assertNotIn("private", str(rows))

    def test_duplicate_order_build_and_settings(self):
        a, b, _, w, _, _ = self.runs
        cfg = bytearray(b.cfg)
        cfg[600] = 39
        for other, cause in [(replace(b, build="d"*64), "build changed"),
                             (replace(b, cfg=bytes(cfg)), "graphics"),
                             (replace(b, meters=b.meters[:-1]), "100 complete"),
                             (replace(b, display=a.display), "overlapping"),
                             (replace(b, meters=a.meters), "overlapping"), (w, "native")]:
            with self.subTest(cause=cause), self.assertRaisesRegex(ValueError, cause):
                series.validate([a, other], False)
        with self.assertRaisesRegex(ValueError, "order"):
            series.validate([b, a], True)
        with self.assertRaisesRegex(ValueError, "thermal coverage"):
            series.validate([a, replace(b, heat=dict(b.heat, window_first_c=None))], False)
        with self.assertRaisesRegex(ValueError, "no moving pairs"):
            list(series.analyze([a, replace(b, windows=[])], (0, 250), 100))

    def test_switched_route_between_pairs(self):
        later = [replace(run, path=[p._replace(pos=(p.pos[0]+30, *p.pos[1:]))
                                    for p in run.path]) for run in self.runs[2:]]
        with self.assertRaisesRegex(ValueError, "shared route"):
            list(series.analyze(self.runs[:2]+later, (0, 250), 100))

    def test_noncontiguous_gaps_and_replacements(self):
        gaps = [33_333_333]*8
        gaps[4] = 49_900_001
        times = [(t, t-1, t-1) for t in itertools.accumulate(gaps, initial=100)]
        rows = [dict(i=i, intervals=1) for i in range(1, 9)]
        repl = {times[3][0]: 2, times[8][0]: 1}
        # A long neighbour outside the selection is relevant only for context.
        cost = series.display_cost.summarize(rows, times, repl, {3, 8}, pacing=True)
        self.assertEqual((cost["long"], cost["p99_ms"], cost["replaced"]), (0, 33.333333, 3))
        self.assertEqual(cost["steady_with_replacement"], 2)
        self.assertEqual(cost["replaced_with_context"], 1)
        self.assertEqual(cost["replacement_near_long"], 1)

    def test_scan_guards_and_cli_privacy(self):
        r = self.roots[0]
        argv = ["drive_series.py", "--trace", "private.trace", "--log-zone", "UTC",
                "--distance-m", "150", "190", "--scan", str(r)]
        with patch("drive_series.motion.clocks", return_value=mock.OFFSETS), \
                patch.object(sys, "argv", argv), redirect_stdout(io.StringIO()) as out:
            series.main()
        rows = list(csv.DictReader(io.StringIO(out.getvalue())))
        self.assertEqual([r["from_m"] for r in rows], ["150", "170"])
        self.assertTrue(all(int(r["n"]) > 0 for r in rows))
        self.assertNotIn("private", out.getvalue())
        argv[-2:] = ["--aa", str(r), str(r)]
        with patch("drive_series.motion.clocks", return_value=mock.OFFSETS), \
                patch.object(sys, "argv", argv), redirect_stderr(io.StringIO()) as err, \
                redirect_stdout(io.StringIO()) as out, self.assertRaises(SystemExit):
            series.main()
        self.assertNotIn("private", err.getvalue())
        self.assertFalse(out.getvalue())

    def test_bad_launch_and_thermal_stop(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)/"test"
            capture(root, False, 0)
            (root/"sample-span.txt").unlink()
            (root/"heat.csv").write_text("t,status,skin\n1,0,38\n")
            with self.assertRaisesRegex(ValueError, "incomplete thermal"):
                series.load(root, mock.OFFSETS, timezone.utc, (0, 250), 100)
            for level, skin in [(3, 42), (1, 45)]:
                (root/"heat.csv").write_text(f"t,status,skin\n1,{level},{skin}\n200,0,39\n")
                with self.assertRaisesRegex(ValueError, "thermal"):
                    series.load(root, mock.OFFSETS, timezone.utc, (0, 250), 100)
            (root.parent/"test.log").write_text("installed "+"a"*64+"\n")
            with self.assertRaisesRegex(ValueError, "target"):
                series.identity(root, False)
            early = root/"layer01.txt"
            early.write_text("8333333\n"+early.read_text().split("\n", 1)[1])
            with self.assertRaisesRegex(ValueError, "60 Hz"):
                series.load(root, mock.OFFSETS, timezone.utc, (0, 250), 100)


def read(name):
    with (EVIDENCE/name).open() as stream:
        return list(csv.DictReader(stream))


class ArchiveTest(unittest.TestCase):
    def test_pairs_against_independent_summaries(self):
        for campaign, previous in [("joined", "deep-pairs.csv"), ("precise", "ce-fold-pairs.csv")]:
            rows = read(f"engine-drive-{campaign}.csv")
            self.assertEqual(len(rows), 4)
            # Both runs were recorded in the reverse of the old reporting order.
            ref = [r for r in read(previous) if r["selection"] == "speed_delta_le_3_mps"]
            for row, original in zip(rows[:2], reversed(ref), strict=True):
                for key in ("pairs", "n", "seconds", "fps", "gpu_mhz", "over_49_9_ms", "replaced"):
                    self.assertEqual(row[key], original[key])
            for r in rows:
                self.assertEqual(sum(int(r[k]) for k in series.road.long_intervals([])),
                                 int(r["over_49_9_ms"]))
                self.assertLessEqual(float(r["p95_ms"]), float(r["p99_ms"]))
                self.assertEqual(r["order"], "pair")
        joined = read("engine-drive-joined.csv")
        for old in read("display-cost.csv"):
            if old["selection"] == "speed3":
                row, = [r for r in joined[:2] if r["platform"] == old["platform"]]
                self.assertEqual(row["wait_p95_ms"], old["wait_p95_ms"])
                self.assertEqual(row["wait_p99_ms"], old["wait_p99_ms"])
        self.assertEqual([joined[1][k] for k in ("replaced", "steady_with_replacement",
                                                "replaced_with_context", "replacement_near_long")],
                         ["10", "10", "10", "0"])

    def test_complete_scan_and_margin_sensitivity(self):
        rows = read("engine-scan-joined.csv")+read("engine-scan-precise.csv")
        self.assertEqual(len(rows), 250)
        for pad in ("100", "250"):
            common = []
            for start in range(100, 600, 20):
                part = [r for r in rows if r["pad_ms"] == pad and int(r["from_m"]) == start]
                self.assertEqual(len(part), 5)
                self.assertEqual(len({r["build_sha256"] for r in part}), 5)
                for r in part:
                    self.assertEqual(int(r["to_m"]), start+20)
                    self.assertLessEqual(int(r["over_49_9_ms"]), int(r["n"]))
                    self.assertEqual(bool(int(r["n"])), bool(r["max_ms"]))
                    self.assertEqual(sum(int(r[k]) for k in series.road.long_intervals([])),
                                     int(r["over_49_9_ms"]))
                if all(int(r["over_49_9_ms"]) for r in part):
                    common.append(start)
                    xyz = [tuple(float(r["mid_"+k]) for k in "xyz") for r in part]
                    self.assertLess(max(math.dist(p, q) for p, q in itertools.combinations(xyz, 2)), 1.64)
            self.assertEqual(common, [540])


if __name__ == "__main__":
    unittest.main()
