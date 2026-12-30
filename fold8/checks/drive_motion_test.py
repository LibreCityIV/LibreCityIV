"""Synthetic same-boot clocks, overlapping displays, stops and telemetry."""
from contextlib import redirect_stdout
import csv
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import drive_motion as motion
import drive_path_test
import road
import road_test


START = 1_700_000_000
FIRST_BOOT = 10_000_100
OFFSETS = ((START+5-FIRST_BOOT)*10**9, 100*10**9)


def fixture(root, count, winlator, *, shift_s=0):
    road_test.fixture(root, count, winlator, shift_s=shift_s, drive=True)
    _, events = drive_path_test.recordings(root)
    # First display at t=5 s. Stops span [11,21] in driver time.
    for i in range(count+1):
        meter = root/f"meters{i:02}.txt"
        meter.write_text(str(FIRST_BOOT+shift_s+i)+" "+meter.read_text().split(" ", 1)[1])
    if winlator:
        rows = json.loads(events.read_text())
        for r in rows:
            r["epoch_ms"] = (START+shift_s)*1000 + r["elapsed_ms"]
        events.write_text(json.dumps(rows))
    else:
        (root/"fold-drive.result").write_text("OK 12345 1\n")
        with (root/"run.log").open("w") as log:
            for i in range(1, 191):
                stamp = datetime.fromtimestamp(START+shift_s+i, timezone.utc).strftime("%m-%d %H:%M:%S")
                print(f"{stamp}.000 10 20 I tag : [FOLD8_TELEM] frame={i*100}", file=log)


def boundaries(start=START, drift_ms=0):
    def line(ms, phase, frame):
        stamp = datetime.fromtimestamp(start+ms/1000, timezone.utc).strftime("%m-%d %H:%M:%S.%f")[:-3]
        return (f"{stamp} 10 31 I FoldDrive: {phase} frame={frame} stream_bytes=0 "
                "peak_bytes=0 dontneed_calls=0 dontneed_bytes=0\n")
    return line(0, "start", 0), line(190250+drift_ms, "done", 19025)


class DriveMotionTest(unittest.TestCase):
    def test_direct_drive_clock(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)/"a"
            fixture(root, 2, False)
            log = root/"run.log"
            # A stalled Present can leave the counter at an earlier sample.
            stalled = log.read_text().replace("frame=100\n", "frame=75\n", 1)
            log.write_text(stalled)
            with self.assertRaisesRegex(ValueError, "anchors"):
                motion.arm_start(root, START+5, timezone.utc)
            start, end = boundaries(drift_ms=-1)
            log.write_text(start+stalled+end)
            full = next(motion.analyze(root, False, OFFSETS, timezone.utc))
            self.assertEqual((full["start_s"], full["telem_anchors"], full["telem_spread_ms"]), (5, 2, 1))
            # The direct pair alone suffices, even if the first meter is in January.
            new_year = int(datetime(2027, 1, 1, tzinfo=timezone.utc).timestamp())
            log.write_text("".join(boundaries(new_year-2)))
            self.assertEqual(motion.arm_start(root, new_year+3, timezone.utc), (new_year-2, 2, 0))

    def test_assignment_before_first_log_line(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)/"a"
            fixture(root, 2, False)
            log = root/"run.log"
            telemetry = log.read_text()
            # The AI assignment delayed just the first log by five ms.
            a, b = boundaries(START+.005, drift_ms=-5)
            log.write_text(a+telemetry+b)
            with self.assertRaisesRegex(ValueError, "clocks"):
                next(motion.analyze(root, False, OFFSETS, timezone.utc))
            first = (START*10**9-sum(OFFSETS))//10**6
            start = a.replace(" stream_", f" mono_ms={first} stream_")
            done = b.replace(" stream_", f" mono_ms={first+190250} stream_")
            log.write_text(start+telemetry+done)
            row = next(motion.analyze(root, False, OFFSETS, timezone.utc))
            self.assertEqual((row["start_s"], row["telem_spread_ms"]), (5, 0))
            with self.assertRaisesRegex(ValueError, "anchors"):
                motion.arm_start(root, START+5, timezone.utc)
            for bad in (a+done, start+b, start+done.replace(str(first+190250), str(first+190251)),
                        start+done.replace("mono_ms=", "mono_ms=1 mono_ms="),
                        start+done.replace("mono_ms=", "mono_ms=x"),
                        start+done.replace("mono_ms=", "mono_ms=-")):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    log.write_text(bad+telemetry)
                    next(motion.analyze(root, False, OFFSETS, timezone.utc))
            log.write_text(start+telemetry+done)
            for shift in (-200, 8):
                with self.assertRaisesRegex(ValueError, "clocks"):
                    motion.arm_start(root, START+5, timezone.utc, sum(OFFSETS)+shift*10**6)

    def test_bad_boundaries_never_fall_back_to_good_telemetry(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)/"a"
            fixture(root, 2, False)
            log = root/"run.log"
            old = log.read_text()
            start, end = boundaries()
            pair = start+end
            for bad in (start, end, end+start, start+pair, pair+end, pair+pair,
                        pair.replace("start frame=0", "start frame=1"),
                        pair.replace("19025", "19026"), pair.replace("done", "fail"),
                        pair.replace("10 31", "11 31", 1), pair.replace("10 31", "11 31"),
                        pair.replace("10 31", "10 32", 1), pair.replace("frame=0", "frame=0x"),
                        "".join(boundaries(drift_ms=10)), "".join(boundaries(START+.5))):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    log.write_text(bad+old)
                    motion.arm_start(root, START+5, timezone.utc)
            log.write_text(pair)
            (root/"pid").write_text("11\n")
            with self.assertRaises(ValueError):
                motion.arm_start(root, START+5, timezone.utc)
            (root/"pid").write_text("10\n")
            profile = root/"fold-profiler-11-123.csv"
            profile.touch()
            with self.assertRaises(ValueError):
                motion.arm_start(root, START+5, timezone.utc)
            profile.unlink()
            csv_path = root/"fold-drive.csv"
            csv_path.write_text(csv_path.read_text().replace("done,190250,", "done,190251,"))
            with self.assertRaises(ValueError):
                motion.arm_start(root, START+5, timezone.utc)

    def test_distance_interval_requires_complete_windows(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)/"a"
            fixture(root, 20, False)
            def segment(a, b):
                return next(motion.analyze(root, False, OFFSETS, timezone.utc,
                                           distance_m=(a, b)))
            row = segment(85, 145)
            self.assertEqual((row["first"], row["last"]), (3, 4))
            self.assertEqual((row["start_s"], row["end_s"]), (7, 9))
            self.assertEqual((row["n"], row["moving_s"], row["windows"]), (60, 2, 2))
            for limits in [(0, 1000), (-1, 200), (10, 10), (130, 100), (90, 99)]:
                with self.subTest(limits=limits), self.assertRaises(ValueError):
                    segment(*limits)

    def test_partition_and_disjoint_counters(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)/"a1"
            fixture(root, 20, False)
            full, moving, stopped, mixed = motion.analyze(root, False, OFFSETS, timezone.utc)
            self.assertEqual(full["start_s"], 5)
            self.assertEqual(full["end_s"], 25)
            self.assertEqual(full["telem_anchors"], 190)
            self.assertEqual(full["telem_spread_ms"], 0)
            self.assertEqual([r["windows"] for r in (moving, stopped, mixed)], [8, 8, 4])
            self.assertEqual([r["moving_s"] for r in (moving, stopped, mixed)], [8, 0, 2])
            self.assertEqual([r["stopped_s"] for r in (moving, stopped, mixed)], [0, 8, 2])
            for key in ("windows", "n", "seconds", "moving_s", "stopped_s",
                        "over_49_9_ms", "over_66_5_ms"):
                self.assertEqual(full[key], sum(r[key] for r in (moving, stopped, mixed)))
            self.assertEqual(moving["over_66_5_ms"], 1)
            self.assertEqual(moving["max_ms"], 500)
            self.assertEqual(moving["cpu_pct"], 25)
            self.assertEqual(moving["gpu_pct"], 50)
            self.assertAlmostEqual(moving["gpu_mcycles_per_display"], 8*141/(8*30-14))
            baseline = next(road.analyze(root, False))
            for key in ("target_pct", "fps", "gpu_mcycles_per_display", "cpu_pct", "gpu_pct"):
                self.assertAlmostEqual(full[key], baseline[key])
            widened = list(motion.analyze(root, False, OFFSETS, timezone.utc, 750))
            self.assertEqual(widened[-1]["windows"], 8)

    def test_clock_guards(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)/"a"
            fixture(root, 2, False)
            rb, bm = OFFSETS
            for bad in ((rb, bm+110_000_000), (rb-6_000_000_000, bm)):
                with self.assertRaisesRegex(ValueError, "clock mismatch"):
                    list(motion.analyze(root, False, bad, timezone.utc))
            log = root/"run.log"
            log.write_text(log.read_text().replace(".000 ", ".170 ", 1))
            with self.assertRaisesRegex(ValueError, "anchors"):
                list(motion.analyze(root, False, OFFSETS, timezone.utc))
            (root/"fold-drive.result").write_text("OK 12345 2")
            with self.assertRaisesRegex(ValueError, "result"):
                list(motion.analyze(root, False, OFFSETS, timezone.utc))
        with patch("drive_motion.subprocess.run") as query:
            for data in ("rb,bm\n1,2\n", "rb,bm\n1,2\n1,2000000\n"):
                query.return_value.stdout = data
                with self.assertRaisesRegex(ValueError, "clocks"):
                    motion.clocks("tool", "trace")

    def test_cli_no_raw_data_or_invalid_empty_rates(self):
        with tempfile.TemporaryDirectory() as temp:
            arm, win = Path(temp)/"a", Path(temp)/"w"
            fixture(arm, 1, False)
            fixture(win, 1, True)
            cmd = ["drive_motion.py", "--trace", "private.pftrace", "--tool", "tool",
                   "--arm", str(arm), "--winlator", str(win)]
            output = io.StringIO()
            rb, bm = OFFSETS
            with patch.object(sys, "argv", cmd), patch("drive_motion.subprocess.run") as query:
                query.return_value.stdout = "rb,bm\n"+f"{rb},{bm}\n"*2
                with redirect_stdout(output):
                    motion.main()
                self.assertEqual(query.call_args.args[0][0], "tool")
                self.assertIn(Path("private.pftrace"), query.call_args.args[0])
            for value in (temp, "private", "12345", str(START), str(rb)):
                self.assertNotIn(value, output.getvalue())
            rows = list(csv.DictReader(io.StringIO(output.getvalue())))
            self.assertEqual(len(rows), 8)
            self.assertEqual([r["motion"] for r in rows[4:]], ["all", "moving", "stopped", "mixed"])
            self.assertEqual(rows[4]["telem_anchors"], "")
            self.assertEqual(rows[5]["n"], rows[1]["n"])
            self.assertEqual(rows[6]["windows"], "0")
            self.assertEqual(rows[6]["gpu_pct"], "")
            self.assertEqual(rows[7]["fps"], "")


if __name__ == "__main__":
    unittest.main()
