"""Run the lap21 driver and check synthetic traffic, descent and clock records."""
import csv
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import lab_laps

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def bend(rows, end):
    """Replace the synthetic straight goal 6 leg with an arc at 11.8 m/s."""
    first = end
    while rows[first-1][4] == "6":
        first -= 1
    a, b = [list(map(float, r[5:8])) for r in (rows[first-1], rows[end])]
    w = math.radians(3)
    angle = math.atan2(b[1]-a[1], b[0]-a[0])+w*9
    for i in range(end-72, end+1):
        t = (i-end)*.25
        h = angle+w*t
        rows[i][5:10] = [b[0]+11.8*(math.sin(h)-math.sin(angle))/w,
                         b[1]-11.8*(math.cos(h)-math.cos(angle))/w,
                         b[2]-.33*t, 11.8, math.degrees(h)-90]
    c = rows[end-72][5:8]
    for i in range(first, end-72):
        k = (i-first+1)/(end-72-first+1)
        rows[i][5:8] = [x+k*(y-x) for x, y in zip(a, c)]


def profile(folder, count):
    with (folder / "fold-profiler-test.csv").open("w") as f:
        f.write(",".join(lab_laps.present.FIELDS)+"\n")
        for i in range(1, count+1):
            f.write(f"{i},1,dev,1,0,{i*33000000},0,0,0,0,0,0,0,0,,,\n")
        f.write("# dropped=0\n# limited=0\n# end=1\n")


class Laps(unittest.TestCase):
    def test_motion_between_matching_midpoints(self):
        def windows(step, offset=0, **change):
            out = []
            for goal in (4, 5, 6):
                samples = [lab_laps.Sample(200000+t, (offset, t*.01, 1), 10, False, 359, goal, i)
                           for i, t in enumerate(range(0, 2001, step))]
                samples[1] = samples[1]._replace(**change)
                out += lab_laps.section(samples)*17
            return out

        # All 51 midpoints and endpoints pass. Only the second sampling
        # grid observes the peak at +300 ms. A turn across north is valid.
        a = windows(250)
        self.assertEqual(lab_laps.compare(a, windows(300, heading=1))["matched"], 51)
        for change in (dict(heading=11), dict(speed=13.1), dict(offset=9.9, pos=(10.1, 3, 1))):
            b = windows(300, **change)
            for left, right in ((a, b), (b, a)):
                with self.subTest(change=change), self.assertRaisesRegex(ValueError, "insufficient"):
                    lab_laps.compare(left, right)

        # Close headings at both ends can still hide opposite rotations.
        sample = a[0]["clip"][0]
        turns = [[sample, sample._replace(ms=300, heading=h)] for h in (178, 180)]
        self.assertGreater(lab_laps.motion_deltas(*turns)[2], 10)

    def test_idle_ignores_speed_and_lights(self):
        samples = [lab_laps.road.Point(t, ((t//250) % 12, 0, 0), 4, t % 25000 < 15000)
                   for t in range(0, 78500, 250)]
        lab_laps.progress(samples[:-1])
        with self.assertRaisesRegex(ValueError, "no travel"):
            lab_laps.progress(samples)
        with self.assertRaisesRegex(ValueError, "no travel"):
            lab_laps.progress(samples[:-1]+[samples[-1]._replace(pos=(23, 0, 0))])
        with self.assertRaisesRegex(ValueError, "gap"):
            lab_laps.progress(samples[::2])

    def test_intersections_and_stationary_training(self):
        def segment(a, b):
            return [lab_laps.road.Point(0, p, 0, False) for p in (a, b)]

        leg = segment((-100, 0), (100, 0))
        for a, b, distance in [((0, -50), (0, 50), 0), ((30, 50), (30, 20), 20),
                               ((30, 12), (30, 12), 12), ((110, 0), (120, 0), 10)]:
            self.assertEqual(lab_laps.separation(leg, segment(a, b)), distance)

    def test_origin_requires_one_offset_and_full_coverage(self):
        a = lab_laps.Sample(0, (0, 0, 0), 10, False, 359, 6, 1)
        b = a._replace(ms=264, frame=9, heading=1)
        self.assertAlmostEqual(lab_laps.interpolate([a, b], 132).heading % 360, 0)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            profile(folder, 10)
            self.assertEqual(lab_laps.origin(folder, [a, b]), [32000000, 67000000])
            with self.assertRaisesRegex(ValueError, "inconsistent drive clock"):
                lab_laps.origin(folder, [a, b._replace(ms=310)])
            with self.assertRaisesRegex(ValueError, "incomplete frame coverage"):
                lab_laps.origin(folder, [a, b._replace(frame=10)])

    @unittest.skipUnless(shutil.which("xcrun"), "Apple Clang and ASan required")
    def test_laps(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["xcrun", "clang", "-O1", "-std=gnu11", "-DGTA4_FOLD8_CE",
                            "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                            HERE / "lab_laps.c", ROOT / "runtime/core/mem.c", "-o", root / "laps"],
                           cwd=root, check=True)
            subprocess.run([root / "laps"], cwd=root, check=True, timeout=30)

            def read(*folders):
                return subprocess.run([sys.executable, "-B", HERE / "lab_laps.py", *folders],
                                      cwd=root, capture_output=True, text=True)

            run = read(root)
            self.assertEqual(run.returncode, 0, run.stderr)
            report = json.loads(run.stdout)["run"]
            self.assertEqual(len(report["sections_ms"]), 3)
            self.assertIsNone(report["holdout"])
            self.assertGreater(report["drive"]["signal_s"], 40)
            self.assertIn("independent", read(root, root).stderr)
            path = root / "fold-drive.csv"
            with path.open() as stream:
                header, *rows = csv.reader(stream)
            idx = next(i for i, row in enumerate(rows) if row[4] == "6" and rows[i+1][4] == "2")
            for i, key, value, why in ((idx+1, 4, 7, "skipped"), (idx, 5, float(rows[idx][5])-5, "distant"),
                                       (30, 2, rows[29][2], "repeated"), (60, 9, "nan", "heading"),
                                       (0, 0, "missing", "incomplete"), (-1, 1, 1260001, "mismatch"),
                                       (idx+1, 0, "done", "short drive")):
                changed = [r[:] for r in rows]
                changed[i][key] = value
                with path.open("w") as out:
                    csv.writer(out).writerows([header, *changed])
                self.assertIn(why, read(root).stderr)
            # A 20 m radius circle at 4 m/s resets the displacement guard
            # repeatedly. It never completes the last return to goal 2.
            stop = max(i for i, row in enumerate(rows) if row[4] == "6")
            t, x, y = map(float, (rows[stop][1], rows[stop][5], rows[stop][6]))
            spinning = [r[:] for r in rows]
            for row in spinning[stop+1:]:
                a = (int(row[1])-t)/5000
                row[4:8] = [2, x+20*math.sin(a), y+20*(1-math.cos(a)), rows[stop][7]]
            result = root / "fold-drive.result"
            original = result.read_text()
            result.write_text("OK 769 2\n")
            with path.open("w") as out:
                csv.writer(out).writerows([header, *spinning])
            self.assertIn("unfinished final approach", read(root).stderr)
            result.write_text(original)
            for fault in ("lights", "heading"):
                changed = [r[:] for r in rows]
                for row in changed:
                    if fault == "lights" and row[4] in ("4", "5", "6"):
                        row[10] = 1
                    if fault == "heading" and int(row[1]) > 800000:
                        row[9] = 45
                with path.open("w") as out:
                    csv.writer(out).writerows([header, *changed])
                self.assertIn("insufficient", read(root).stderr)

            train = root / "training"
            train.mkdir()
            prefix = [r for r in rows if int(r[1]) <= 190000]
            with (train / path.name).open("w") as out:
                csv.writer(out).writerows([header, *prefix, ["done", *prefix[-1][1:]]])
            (train / result.name).write_text(f"OK 769 {prefix[-1][4]}\n")
            for end in (i for i, row in enumerate(rows[:-1]) if row[4] == "6" and rows[i+1][4] == "2"):
                bend(rows, end)
            repeat = root / "second"
            repeat.mkdir()
            for offset, folder in enumerate((root, repeat)):
                for row in rows[3:]:
                    row[2] = 70+offset+int(row[1])//33
                with (folder / path.name).open("w") as out:
                    csv.writer(out).writerows([header, *rows])
                (folder / result.name).write_text(original)
                profile(folder, rows[-1][2]+1)
            pair = read(root, repeat, "--training", train)
            self.assertEqual(pair.returncode, 0, pair.stderr)
            report = json.loads(pair.stdout)
            self.assertEqual(report["descent"]["max_m"], 0)
            hold = report["run"]["holdout"]
            self.assertGreater(hold["training_distance_m"][0], 23)
            self.assertAlmostEqual(hold["drop_m"], 5.61)
            self.assertAlmostEqual(hold["elapsed_ms"][1]-hold["elapsed_ms"][0], 17000)
            self.assertNotEqual(hold["origin_ns"], report["repeat"]["holdout"]["origin_ns"])

            samples, reached, _ = lab_laps.recording(root, True)
            leg = [s for s in samples if reached[5] < s.ms <= reached[6]]
            _, clip = lab_laps.descent(leg)
            with self.assertRaisesRegex(ValueError, "overlap"):
                lab_laps.observe(root, [samples[:760], clip])
            with self.assertRaisesRegex(ValueError, "different first descents"):
                lab_laps.differences(clip, [s._replace(heading=s.heading+3) for s in clip])
            with self.assertRaisesRegex(ValueError, "wrong descent"):
                lab_laps.descent([s._replace(pos=(*s.pos[:2], 0)) for s in leg])
            # A later clean visit cannot replace the preselected first descent.
            rows[idx-20][10] = 1
            with path.open("w") as out:
                csv.writer(out).writerows([header, *rows])
            self.assertIn("traffic signal during descent", read(root, "--training", train).stderr)
            rows[idx-20][10] = 0
            rows[idx-20][5:8] = rows[idx-21][5:8]
            with path.open("w") as out:
                csv.writer(out).writerows([header, *rows])
            self.assertIn("motion inconsistent", read(root, "--training", train).stderr)
            result.write_text("FAIL road-blocked\n")
            self.assertIn("failed attempt", read(root, "--training", train).stderr)


if __name__ == "__main__":
    unittest.main()
