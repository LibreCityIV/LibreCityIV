"""Synthetic road histories with motion, a freeze and display mode changes."""
import csv
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import road
import versus


def fixture(root, count, winlator=False, *, shift_s=0, drive=False):
    root.mkdir()
    (root / "layer").write_text("X++ window#5" if winlator else
        "SurfaceView[com.gta4recomp.fold8/com.gta4recomp.MainActivity]@7(BLAST)#1")
    meta = []
    stamp = 10**16 + shift_s*10**9
    boundary = f"{stamp-9_000_000} {stamp} {stamp-5_000_000}"
    for i in range(count+1):
        phase = "init" if i == 0 else "active" if i == 2 and not drive else "quiet"
        meta.append(json.dumps(dict(i=i, phase=phase)))
        period = 16_666_667 if drive else {1: 33_333_333, 2: 8_333_333}.get(i, 16_666_667)
        history = [str(period), boundary]
        if i:
            # The first gap after the boundary belongs to the new window.
            gaps = ([500_000_000] + [33_333_333]*14 + [33_333_338] if i == 2
                    else [33_333_333]*29 + [33_333_343])
            for j, gap in enumerate(gaps):
                stamp += gap
                delay = 1_000_000_001 if i == 2 and not j else 9_000_000
                boundary = f"{stamp-delay} {stamp} {stamp-i*1_000_000}"
                history.append(boundary)
        (root / f"layer{i:02}.txt").write_text("\n".join(history))
        gpu = [0]*len(versus.MHZ)
        for mhz, us in ((222, 125_000), (282, 250_000), (342, 125_000)):
            gpu[versus.MHZ.index(mhz)] = i*us
        t = i+1
        # One short interval has excess CPU ticks, then catches up.
        busy = 200*t + (60 if i == 2 else 0)
        (root / f"meters{i:02}.txt").write_text(
            f"{t} {6*t}\n282\n1 2\n{' '.join(map(str, gpu))}\n"
            f"cpu {busy} 0 0 {600*t} 0 0 0 0\n")
    (root / "sf.jsonl").write_text("\n".join(meta))


class ProcessTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/"run"
        fixture(self.root, 3)
        (self.root/"pid").write_text("123\n")
        (self.root/"clock-tick").write_text("250\n")
        for i in range(4):
            self.write(i)

    def write(self, i, *, pid=123, start=80, user=None, lag=.03, width=.01):
        user = user if user is not None else 300+90*i
        # The command name ends in a right parenthesis. Ignore child CPU fields.
        values = ["S"] + ["0"]*10 + [str(user), str(30+10*i), str(i*600)] + ["0"]*5 + [str(start)]
        line = f"{pid} (game (scene)) " + " ".join(values)
        lo = i+1+lag
        (self.root/f"ticks{i:02}.txt").write_text(
            f"{lo:.2f} 0\n{line}\n{lo+width:.2f} 0\n")

    def test_accumulation_and_unchanged_default(self):
        old = next(road.analyze(self.root, False))
        full, first, last = road.analyze(self.root, False, process=True)
        self.assertEqual(full, {**old, **{k: v for k, v in full.items() if k.startswith("process_")}})
        self.assertNotIn("process_hz", old)
        self.assertEqual(full["process_ticks"], 300)
        self.assertEqual(full["process_hz"], 250)
        self.assertEqual(full["process_cpu_ms"], 1200)
        self.assertEqual(full["process_cpu_ms"], first["process_cpu_ms"] + last["process_cpu_ms"])
        self.assertAlmostEqual(full["process_cpu_ms_per_display"], 1200/full["n"])
        self.assertAlmostEqual(first["process_start_width_ms"], 10)
        self.assertAlmostEqual(last["process_end_lag_ms"], 40)

    def test_cli_and_delayed_boundary(self):
        self.write(2, lag=.25)
        data = subprocess.check_output([sys.executable, "-B", road.__file__, "--arm", self.root,
                                        "--process", "--windows"], text=True)
        windows = list(csv.DictReader(io.StringIO(data)))
        self.assertEqual(len(windows), 3)
        self.assertEqual([x["process_ticks"] for x in windows], ["100"]*3)
        self.assertEqual([bool(x["process_cpu_ms_per_display"]) for x in windows], [True, False, False])
        self.assertAlmostEqual(float(windows[1]["process_end_lag_ms"]), 260)
        self.assertNotIn("game (scene)", data)

    def test_identity_reset_and_brackets(self):
        for changed in (dict(pid=124), dict(start=81), dict(user=200), dict(lag=-.02),
                        dict(width=-.02), dict(width=1.1)):
            with self.subTest(**changed):
                self.write(1, **changed)
                with self.assertRaises(ValueError):
                    list(road.analyze(self.root, False, process=True))

    def test_missing_counter_and_invalid_rate(self):
        (self.root/"clock-tick").write_text("0")
        with self.assertRaises(ValueError):
            next(road.analyze(self.root, False, process=True))
        (self.root/"clock-tick").write_text("100")
        (self.root/"ticks02.txt").unlink()
        with self.assertRaises(OSError):
            next(road.analyze(self.root, False, process=True))
        self.assertEqual(len(list(road.analyze(self.root, False))), 3)

    def test_bad_stat_or_uptime_has_anonymous_error(self):
        path = self.root/"ticks01.txt"
        data = path.read_text()
        for bad in (data.replace(" 390 ", " private "), data.replace("2.03 0", ""),
                    data.replace("2.03", "nan"), data.replace("2.04", "inf")):
            with self.subTest():
                path.write_text(bad)
                with self.assertRaises(ValueError) as error:
                    list(road.analyze(self.root, False, process=True))
                self.assertNotIn("private", str(error.exception))

    def test_lap_blocks_preserve_unsampled_tail(self):
        self.root = self.root.parent / "lap"
        fixture(self.root, 13, drive=True)
        (self.root/"lap-request").write_bytes(b"lap21")
        (self.root/"pid").write_text("123")
        (self.root/"clock-tick").write_text("250")
        for i in (0, 6, 12):
            self.write(i)
        full, first, second, tail = road.analyze(self.root, False, lap21=True, process=True)
        self.assertEqual(full["windows"], 13)
        self.assertEqual(full["n"], first["n"] + second["n"] + tail["n"])
        self.assertEqual([x["process_ticks"] for x in (full, first, second, tail)],
                         [None, 600, 600, None])
        self.assertIsNone(full["process_cpu_ms_per_display"])
        self.assertIsNone(tail["process_cpu_ms"])
        self.assertEqual(tail["first"], 13)
        self.assertEqual(tail["n"], 30)
        self.assertGreater(tail["gpu_mcycles_per_display"], 0)
        self.assertEqual(len(list(road.analyze(self.root, False, lap21=True, per_window=True))), 13)
        self.write(12, start=81)
        with self.assertRaisesRegex(ValueError, "restarted"):
            list(road.analyze(self.root, False, lap21=True, process=True))
        (self.root/"ticks06.txt").unlink()
        with self.assertRaises(OSError):
            list(road.analyze(self.root, False, lap21=True, process=True))

    def test_lap_grid_includes_last_four_windows(self):
        sections = list(road.ranges(730, False, lap21=True))
        self.assertEqual(sections[0], ("recorded", 1, 730))
        self.assertEqual(sections[-1], ("block", 727, 730))
        self.assertEqual([i for _, a, b in sections[1:] for i in range(a, b+1)], list(range(1, 731)))
        for i in range(6, 730, 6):
            self.write(i)
        meters = [(i+1,) for i in range(731)]
        with self.assertRaises(OSError):
            road.process_samples(self.root, meters, lap21=True)
        self.write(730)
        samples = road.process_samples(self.root, meters, lap21=True)
        self.assertEqual(len(samples[1]), 123)
        self.assertEqual(road.process_cost(samples, meters, 727, 730, 120, 4)["process_ticks"], 400)
        with self.assertRaisesRegex(ValueError, "730"):
            list(road.ranges(731, False, lap21=True))

    def test_lap_identity_and_resolution(self):
        marker = self.root/"lap-request"
        marker.write_bytes(b"lap21\n")
        with self.assertRaisesRegex(ValueError, "native lap21"):
            next(road.analyze(self.root, False, lap21=True))
        marker.write_bytes(b"lap21")
        with self.assertRaisesRegex(ValueError, "native lap21"):
            next(road.analyze(self.root, True, lap21=True))
        with self.assertRaisesRegex(ValueError, "blocks"):
            next(road.analyze(self.root, False, lap21=True, process=True, per_window=True))


class RoadTest(unittest.TestCase):
    def test_long_interval_split_at_nominal_30fps(self):
        events = [(10**16, 0, 0)]
        for delay, request, ready in [(49_900_000, 34, 34), (49_900_001, 34, 34),
                                      (50_000_000, 30, 34), (66_666_667, 0, -2),
                                      (50_000_000, 35, 29)]:
            prev = events[-1][0]
            events.append((prev+delay, prev+request*10**6, prev+ready*10**6))
        prev = events[-1][0]
        events.append((prev+50_000_000, prev+33_333_334, prev+33_333_333))
        self.assertEqual(road.long_intervals(events), dict(
            long_ready_late_request_late=1, long_ready_late_request_by_slot=1,
            long_ready_by_slot_request_late=2, long_ready_by_slot_request_by_slot=1))

    def test_preexisting_replacement_is_outside_the_measurement(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)/"a"
            fixture(root, 3)
            expected = list(road.analyze(root, False))
            for name in ("layer00.txt", "layer01.txt"):
                path = root/name
                head, body = path.read_text().split("\n", 1)
                path.write_text(f"{head}\n1 100 0\n2 100 94\n{body}")
            self.assertEqual(list(road.analyze(root, False)), expected)
            path = root/"layer01.txt"
            path.write_text(path.read_text().replace("9999999995000000", "0"))
            with self.assertRaisesRegex(ValueError, "without readiness"):
                list(road.analyze(root, False))

    def test_replacement_at_overlapping_boundary_counted_once(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)/"a"
            fixture(root, 3)
            previous = next(road.analyze(root, False))
            for name in ("layer01.txt", "layer02.txt"):
                path = root/name
                rows = path.read_text().splitlines()
                loc = len(rows)-1 if name == "layer01.txt" else 1
                rows.insert(loc, "1 " + rows[loc].split()[1] + " 0")
                path.write_text("\n".join(rows))
            self.assertEqual(next(road.analyze(root, False)), dict(previous, replaced=1))
            self.assertEqual([w["replaced"] for w in road.analyze(root, False, per_window=True)],
                             [1, 0, 0])

    def test_halves_and_freeze_at_input(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)/"a"
            fixture(root, 5)
            full, first, second = road.analyze(root, False)
            self.assertEqual((full["n"], first["n"], second["n"]), (136, 46, 90))
            self.assertEqual((first["last"], second["first"]), (2, 3))
            self.assertEqual(full["active_windows"], 1)
            self.assertEqual(full["max_ms"], 500)
            self.assertEqual(full["p99_ms"], 33.333343)
            self.assertEqual(full["over_49_9_ms"], 1)
            self.assertEqual(full["long_ready_late_request_by_slot"], 1)
            self.assertEqual(first["over_66_5_ms"], 1)
            self.assertEqual(full["stale_targets"], 1)
            self.assertEqual(second["stale_targets"], 0)
            self.assertAlmostEqual(full["fps"], 136/5)
            self.assertAlmostEqual(full["target_pct"], 100*135/136)
            self.assertEqual(full["within_5ms_pct"], full["target_pct"])
            self.assertAlmostEqual(full["min_hz"], 30, places=4)
            self.assertAlmostEqual(full["max_hz"], 120, places=4)
            self.assertEqual(full["ready_to_show_ms"], 3)
            self.assertEqual(full["ready_to_show_p95_ms"], 5)
            self.assertEqual(second["ready_to_show_ms"], 4)
            self.assertEqual(full["cpu_pct"], 25)
            self.assertEqual(full["gpu_pct"], 50)
            self.assertEqual(full["gpu_mhz"], 282)
            self.assertAlmostEqual(full["gpu_mcycles_per_display"], 705/136)
            self.assertEqual([full[f"active_{f}_pct"] for f in (222, 282, 342)], [25, 50, 25])
            windows = list(road.analyze(root, False, per_window=True))
            self.assertEqual(sum(r["n"] for r in windows), full["n"])
            self.assertEqual(windows[1]["phase"], "active")
            self.assertEqual(windows[1]["p95_ms"], 500)
            self.assertEqual(windows[1]["ready_to_show_ms"], 2)
            self.assertIsNone(windows[1]["cpu_pct"])
            self.assertEqual(windows[1]["gpu_pct"], 50)
            self.assertEqual(windows[1]["begin_period_ns"], 33_333_333)
            self.assertEqual(windows[1]["end_period_ns"], 8_333_333)

    def test_misaligned_boundary_does_not_hide_delays(self):
        # One delay straddles the endpoint of the independent meter sample.
        times = [(10**10, 10**10-5, 10**10-4),
                 (10**10+700_000_000, 10**10, 10**10+600_000_000)]
        gpu = [0]*len(versus.MHZ)
        meters = [(1, gpu, [1]*8, 0), (2, [10_000]*len(gpu), [101]*8, 3)]
        row = road.summarize(times, meters)
        self.assertIsNone(row["gpu_mcycles_per_display"])
        self.assertEqual(row["max_ms"], 700)
        self.assertEqual(row["ready_to_show_ms"], 100)
        self.assertEqual(row["over_66_5_ms"], 1)

    def test_multiple_lengths_and_layer_guard(self):
        with tempfile.TemporaryDirectory() as temp:
            arm, win = Path(temp)/"a1", Path(temp)/"w1"
            fixture(arm, 1)
            fixture(win, 120, True)
            cmd = [sys.executable, "-B", road.__file__, "--arm", arm, "--winlator", win]
            text = subprocess.check_output(cmd, text=True)
            self.assertNotIn(temp, text)
            rows = list(csv.DictReader(io.StringIO(text)))
            self.assertEqual([r["windows"] for r in rows], ["1", "120", "60", "60"])
            self.assertEqual(rows[-1]["platform"], "Winlator")
            rows = list(csv.DictReader(io.StringIO(subprocess.check_output(cmd+["--windows"], text=True))))
            self.assertEqual(len(rows), 121)
            self.assertEqual(rows[-1]["i"], "120")
            self.assertEqual(rows[2]["cpu_pct"], "")
            with self.assertRaisesRegex(ValueError, "SurfaceView"):
                list(road.analyze(win, False))
            with self.assertRaisesRegex(ValueError, "120"):
                list(road.ranges(121, False))


if __name__ == "__main__":
    unittest.main()
