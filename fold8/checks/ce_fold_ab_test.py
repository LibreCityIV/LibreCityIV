"""Synthetic captures for the offline native CE A/B report."""
import csv
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import ce_fold_ab as ab
from drive_path_test import recordings
from road_test import fixture


def stat(pid, name, ticks, start=1):
    return f"{pid} ({name}) S " + "0 "*10 + f"{ticks-3} 3 " + "0 "*6 + str(start)


def tasks(t, delta):
    return "\n".join(("100", f"{t} 100", stat(1, "game (arm)", 800+3*delta),
                      stat(1, "game (arm)", 5), stat(2, "GTA4_Main", 4),
                      stat(3, "GTA4_Main", 220+delta//2), stat(4, "GTA4_Render", 120+delta//4),
                      f"{t} 101"))


def walk(root):
    fixture(root, 42)
    sf = root/"sf.jsonl"
    meta = list(map(json.loads, sf.read_text().splitlines()))
    for r in meta[1:]:
        r["phase"] = "active" if r["i"] in (15, 29) else "quiet"
    sf.write_text("\n".join(map(json.dumps, meta)))
    for i in (1, 2):
        layer = root/f"layer{i:02}.txt"
        contents = layer.read_text().splitlines()
        layer.write_text("\n".join(["16666667", *contents[1:]]))
    (root/"tasks-before.txt").write_text(tasks(1, 0))
    (root/"tasks-after.txt").write_text(tasks(43.2, 4220))
    (root/"run.log").write_text("\n".join(f"101 72 I {tag}: {event}" for tag, event in ab.launch_stop.STEPS))
    (root/"heat.csv").write_text("t,status,skin\n1,2,42.5\n" +
                                "".join(f"{i},1,{39-.01*i:.2f}\n" for i in range(2, 46)))
    (root/"sample-span.txt").write_text("2\n44.3")
    (root/"game.cfg").write_bytes(bytes(1469))


class NativeAB(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)/"walk"
        walk(self.root)

    def test_scopes_and_cpu(self):
        row = ab.analyze(self.root)
        self.assertEqual(row["windows"], 42)
        self.assertEqual(row["max_ms"], 500)
        self.assertEqual(row["skin_source"], "skin")
        self.assertEqual(row["session_peak_c"], 42.5)
        self.assertEqual(row["window_peak_c"], 38.98)
        self.assertEqual(row["window_status_max"], 1)
        self.assertAlmostEqual(row["task_extra_s"], .2)
        self.assertAlmostEqual(row["app_cores"], 3)
        self.assertAlmostEqual(row["main_cores"], .5)
        self.assertAlmostEqual(row["render_cores"], .25)

    def test_current_endpoints_and_guard_peaks(self):
        (self.root/"sample-span.txt").write_text("2 4")
        (self.root/"heat.csv").write_text(
            "t,status,skin,live\n0,0,37.9,31.8\n2,0,37.9,35.6\n3,1,39,39.2\n4,0,38,37.8\n5,2,45,43\n")
        self.assertEqual(ab.thermal(self.root, 2), dict(
            skin_source="live", launch_skin_c=31.8, session_peak_c=45, session_status_max=2,
            window_first_c=35.6, window_last_c=37.8, window_peak_c=39.2, window_status_max=1))

    def test_incomplete_live_series_cannot_fall_back_to_cached(self):
        for sample in ("2,0,39", "2,0,39,", "2,0,39,nan", "2,0,inf,38", "2,0,39,0"):
            with self.subTest(sample=sample), self.assertRaises(ValueError):
                (self.root/"heat.csv").write_text("t,status,skin,live\n1,0,39,38\n"+sample+"\n")
                ab.thermal(self.root, None)

    def test_reject_reused_tid_or_misaligned_cpu(self):
        path = self.root/"tasks-after.txt"
        path.write_text(path.read_text().replace(stat(3, "GTA4_Main", 2330),
                                                 stat(3, "GTA4_Main", 2330, start=10)))
        with self.assertRaisesRegex(ValueError, "changed identity"):
            ab.analyze(self.root)
        path.write_text(tasks(41, 4100))
        with self.assertRaisesRegex(ValueError, "bracket"):
            ab.analyze(self.root)

    def test_stall_and_unverified_exit(self):
        (self.root/"run.log").write_text("")
        with self.assertRaisesRegex(ValueError, "F10"):
            ab.analyze(self.root)
        (self.root/"layer36.txt").write_bytes((self.root/"layer35.txt").read_bytes())
        with self.assertRaisesRegex(ValueError, "no new displays"):
            ab.analyze(self.root)
        row = ab.analyze(self.root, prefix=34)
        self.assertEqual(row["scope"], "prefix")
        self.assertFalse(row["clean_stop"])
        self.assertIsNone(row["main_cores"])
        self.assertIsNone(row["window_peak_c"])

    def test_different_settings(self):
        other = self.root.parent/"other"
        walk(other)
        (other/"game.cfg").write_bytes(b"X"+bytes(1468))
        proc = subprocess.run([sys.executable, "-B", ab.__file__, self.root, other],
                              capture_output=True, text=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("settings differ", proc.stderr)
        self.assertFalse(proc.stdout)

    def test_wrong_protocol(self):
        with self.assertRaisesRegex(ValueError, "expected 100"):
            ab.analyze(self.root, drive=True)
        span = self.root/"sample-span.txt"
        span.write_text("0\n20")
        with self.assertRaisesRegex(ValueError, "thermal trace"):
            ab.analyze(self.root)

    def test_drive_result(self):
        recordings(self.root)
        self.assertEqual(ab.route(self.root, winlator=True)["drive_moving_s"], 180)
        path = self.root / "fold-drive.result"
        path.write_text("OK 12345 1")
        self.assertEqual(ab.route(self.root)["drive_moving_s"], 180)
        path.write_text("OK 12345 0")
        with self.assertRaisesRegex(ValueError, "mismatched"):
            ab.route(self.root)

    def test_winlator_control_has_separate_layer_and_graphics_check(self):
        win = self.root.parent / "win"
        walk(win)
        (win/"layer").write_text("X++ window#2")
        (win/"run.log").unlink()
        (win/"raw").mkdir()
        cfg = win/"raw/road.cfg"
        cfg.write_bytes(b"X"+bytes(1468))
        cmd = [sys.executable, "-B", ab.__file__, self.root, "--winlator", win]
        result = subprocess.run(cmd, capture_output=True, check=True, text=True)
        a, b = csv.DictReader(io.StringIO(result.stdout))
        self.assertEqual([a["platform"], b["platform"]], ["ARM64", "Winlator"])
        self.assertEqual(a["n"], b["n"])
        self.assertEqual(a["window_peak_c"], b["window_peak_c"])
        self.assertEqual(b["app_cores"], "")
        self.assertEqual(b["clean_stop"], "")
        cfg.write_bytes(bytes(580)+b"X"+bytes(888))
        rejected = subprocess.run(cmd, capture_output=True, text=True)
        self.assertIn("settings differ", rejected.stderr)
        self.assertFalse(rejected.stdout)
        with self.assertRaisesRegex(ValueError, "complete recording"):
            ab.analyze(win, prefix=34, winlator=True)


if __name__ == "__main__":
    unittest.main()
