"""Synthetic, offline FoldDrive and CLEO records."""
import csv
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import drive_path as path


def recordings(root, limit=190_000):
    arm, win = root/"fold-drive.csv", root/"events.json"
    route = path.goals()
    start = (957.025, -634.25, 13.28125)
    history = []
    with arm.open("w") as stream:
        writer = csv.writer(stream)
        writer.writerow("phase elapsed_ms frame car goal x y z speed heading signal".split())

        def event(phase, t, data):
            history.append(dict(seq=len(history)+1, run="private-code", phase=phase,
                                epoch_ms=1_000_000_000+t, elapsed_ms=t, data=data))

        def both(phase, t, pos, goal=0, speed=0, red=False):
            writer.writerow([phase, t, t//10, 12345, goal, *pos, speed, 0, int(red)])
            event(phase, t, dict(pos=dict(zip("xyz", pos)), speed=speed, car=12345,
                                 signal=red, goal=goal))

        for phase in path.PHASES:
            both(phase, 0, start)
        event("destination", 0, dict(why="start", goal=0, pt=route[0]))
        for t in range(500, 11001, 500):
            corner = tuple(a+(b-a)*t/12000 for a, b in zip(start, route[0]))
            both("drive", t, corner, speed=14)
        event("destination", 11000, dict(why="next", goal=1, pt=route[1]))
        for t in range(11500, 21001, 500):
            both("drive", t, corner, 1, red=True)
        for t in range(21250, limit+251, 500):
            pos = (corner[0], corner[1]+(t-21000)/1000, corner[2])
            both("drive", t, pos, 1, 1)
        both("done", t, pos, 1, 1)
        event("released", t, True)
    win.write_text(json.dumps(history))
    return arm, win


class DrivePathTest(unittest.TestCase):
    def test_driver_formats_clipping_and_red(self):
        with tempfile.TemporaryDirectory() as temp:
            arm, win = recordings(Path(temp))
            cmd = [sys.executable, "-B", path.__file__, "--arm", arm, "--reference", win]
            output = subprocess.check_output(cmd, text=True)
            for value in ("private-code", "12345", "epoch_ms", "957.025", temp):
                self.assertNotIn(value, output)
            report = json.loads(output)
            self.assertTrue(report["common"]["complete"])
            self.assertEqual(report["arm"], report["reference"])
            row = report["arm"]
            self.assertEqual(row["goals_s"], [11])
            self.assertEqual(row["seconds"], 190)
            self.assertEqual(row["moving_s"], 180)
            self.assertEqual(row["signal_s"], 10)
            self.assertEqual(row["stops"], [dict(start_s=11, duration_s=10, signal_s=10)])
            length = math.dist((957.025, -634.25, 13.28125), path.goals()[0])*11/12 + 169
            self.assertAlmostEqual(row["distance_m"], length, places=2)
            self.assertAlmostEqual(row["mean_kmh"], length*3.6/190, places=2)

    def test_sustained_requires_a_complete_native_run(self):
        with tempfile.TemporaryDirectory() as temp:
            arm, _ = recordings(Path(temp))
            with self.assertRaisesRegex(path.Invalid, "short drive"):
                path.read(arm, False, sustained=True)
            arm, win = recordings(Path(temp), 1_260_000)
            points, goals = path.read(arm, False, sustained=True)
            self.assertEqual(points[-1].ms, 1_260_000)
            self.assertEqual(goals, [11_000])
            with self.assertRaises(path.Invalid):
                path.read(arm, False)
            with self.assertRaises(path.Invalid):
                path.read(win, True, sustained=True)

    def test_failure_order_and_jump(self):
        with tempfile.TemporaryDirectory() as temp:
            arm, win = recordings(Path(temp))
            original = json.loads(win.read_text())
            for index, key, value in ((-1, "data", False), (14, "seq", 7), (3, "phase", "fail"),
                                      (8, "run", "other"), (7, "elapsed_ms", 0)):
                altered = original.copy()
                altered[index] = dict(altered[index], **{key: value})
                win.write_text(json.dumps(altered))
                with self.assertRaises(path.Invalid):
                    path.read(win, True)
            original[5]["data"].update(goal=1, pt=path.goals()[1])
            win.write_text(json.dumps(original))
            with self.assertRaisesRegex(path.Invalid, "first goal"):
                path.read(win, True)
            data = arm.read_text()
            arm.write_text(data.replace("drive,500,50,12345,0,", "drive,500,50,12345,2,"))
            with self.assertRaisesRegex(path.Invalid, "goal"):
                path.read(arm, False)
            arm.write_text(data.replace("drive,500,50,12345,0,", "drive,500,50,12345,0,9"))
            with self.assertRaisesRegex(path.Invalid, "discontinuous"):
                path.read(arm, False)

    def test_common_prefix_with_wait_split_rejoin_and_no_goals(self):
        def line(*positions):
            return [path.Point(t*1000, (x, y, 0), 0, False)
                    for t, (x, y) in enumerate(positions)]
        a = line((0, 0), (10, 0), (20, 0), (30, 0), (40, 0))
        delayed = line((0, 2), (0, 2), (10, 2), (20, 2), (30, 2), (40, 2))
        self.assertEqual(path.shared_prefix(a, delayed), (4, 5, 2))
        split = line((0, 0), (10, 0), (10, 30), (40, 0))
        common = path.compare((a, []), (split, []))["common"]
        self.assertFalse(common["complete"])
        self.assertEqual(common["arm"]["distance_m"], 10)
        self.assertEqual(common["reference"]["goals_reached"], 0)
        one = path.compare((a, []), (line((0, 0), (0, 20)), []))["common"]
        self.assertIsNone(one["arm"]["mean_kmh"])
        self.assertIsNone(path.shared_prefix(a, line((0, 40))))


if __name__ == "__main__":
    unittest.main()
