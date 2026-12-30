"""Synthetic FP16 probe tests. No game installation, device or graphics library."""
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from iv_ripple_draw_test import trace
import ripple_pixels as px
import pass953_inspect_test


def bits(*points):
    data = bytearray(px.MASK_BYTES)
    for x, y in points:
        bit = y * px.WIDTH + x
        data[bit >> 3] |= 1 << (bit & 7)
    return data


class CaptureTest(unittest.TestCase):
    def setUp(self):
        case = pass953_inspect_test.Pass953Test("test_cli_and_dry_take")
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.case = case

    def test_strictly_after_drive(self):
        case = self.case
        log = case.root / "run.log"
        lines = ("IvTrial : after ms=6750 actors=0\nIvTrial : docks_load ms=6751 site=11\n"
                 "STOP_COMPLETE Stopped cleanly\n")
        log.write_text(lines)
        with self.assertRaises(ValueError):
            px.pilot.inspect(case.root, gate_only=True)
        case.result.write_text("FAIL docks-no-floor\n")
        with self.assertRaises(ValueError):
            px.pilot.inspect(case.root)
        report = px.pilot.inspect(case.root, gate_only=True)
        self.assertEqual(report["status"], "gate_only_docks_failed")
        self.assertEqual(report["captured_frames"], [8, 9, 10])
        case.result.write_text("FAIL world-changed\n")
        self.assertEqual(px.pilot.inspect(case.root, gate_only=True)["captured_frames"], [8, 9, 10])
        log.write_text("".join(reversed(lines.splitlines(keepends=True))))
        with self.assertRaises(ValueError):
            px.pilot.inspect(case.root, gate_only=True)
        for token in ("6750", "6751", "STOP_COMPLETE"):
            log.write_text(lines.replace(token, "1"))
            with self.assertRaises(ValueError):
                px.pilot.inspect(case.root, gate_only=True)
        log.write_text(lines)
        case.result.write_text("FAIL timeout\n")
        with self.assertRaises(ValueError):
            px.pilot.inspect(case.root, gate_only=True)
        case.result.write_text("FAIL docks-no-floor\n")
        case.samples.write_text(case.samples.read_text().replace(",42,", ",43,", 1))
        with self.assertRaises(ValueError):
            px.pilot.inspect(case.root, gate_only=True)

    def test_player_sequence_checks_d3d_frames_and_action(self):
        case = self.case
        log = case.root / "run.log"
        log.write_text("IvTrial : foot_capture first=15 ms=7000 material=97 step=5\n")
        with case.actions.open("a") as out:
            out.write("14,13900,pass953.foot,953,7000\n")
        with case.frames.open("a") as out:
            out.write("14,14000,2,0,0,0,0,0,0,0,0,0,1,0,0,0,off\n")
            for n in (15, 16, 17):
                data = bytearray(pass953_inspect_test.trace(frame=n))
                size = px.frame_diff.RECORD.size
                count = len(data) // size
                for j in range(count):
                    struct.pack_into("<Q", data, j*size, (n-1)*1000+j+1)
                (case.trace / f"{n}.bin").write_bytes(data)
                (case.trace / f"{n}.ppm").write_bytes(b"P6\n2 1\n255\n123456")
                out.write(f"{n},{n*1000},2,0,0,0,0,0,0,0,0,0,0,0,{count},0,ok\n")
        report = px.pilot.inspect(case.root)
        self.assertEqual(report["captured_frames"], [8, 9, 10])
        self.assertEqual(report["foot_frames"], [15, 16, 17])
        log.write_text(log.read_text().replace("ms=7000", "ms=7001"))
        with self.assertRaisesRegex(ValueError, "wrong player capture"):
            px.pilot.inspect(case.root)


class RipplePixelsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.trace = self.root / "trace"
        self.trace.mkdir()
        (self.root / "fold-pass953.csv").write_text("frame,game_ms\n10,100\n11,110\n12,120\n")
        self.log = ("IvTrial : event=ripple_start enabled=1\nIvTrial : getup_start enabled=0\n"
                    "IvTrial : weather reflections=0 gusts=0\n")
        for n in (10, 11, 12):
            (self.trace / f"{n}.bin").write_bytes(trace(n))
            (self.trace / f"{n}-1.mask").write_bytes(bits((0, 0), (600, 800), (2039, 1539)))
            self.log += (
                f"IvTrial : event=ripple_pixels frame={n} draw=1 primitives=10 status=ok rgb=3 alpha=4 "
                "x0=0 y0=0 x1=2039 y1=1539 max_rgb=0.02 max_alpha=1e-4 nonfinite=0 mask=1\n"
                f"IvTrial : event=ripple_submit ms={n*10} wheels=1 feet=0 total=2 vertices=12\n"
                f"[FoldTrace] frame={n} events=11 dropped=0 capture=ok\n")
        inspector = patch.object(px.pilot, "inspect", return_value={"captured_frames": [10, 11, 12]})
        inspector.start()
        self.addCleanup(inspector.stop)

    def run_log(self, text):
        (self.root / "run.log").write_text(text)
        return px.audit(self.root)

    def test_mask_bit_and_road_boundaries(self):
        mask = bits((7, 0), (0, 1), (2039, 1539))
        self.assertEqual((len(mask), mask[0], mask[255], mask[-1]), (392700, 128, 1, 128))
        x, y, w, h = px.ROAD
        values = px.describe(bits((x-1, y), (x, y), (x+w-1, y+h-1), (x+w, y), (x, y+h)))
        self.assertEqual((values["rgb"], values["road_rgb"]), (5, 2))
        self.assertEqual(values["bounds"], [x-1, y, x+w, y+h])
        with self.assertRaises(ValueError):
            px.describe(mask[:-1])

    def test_real_strip_decoder(self):
        report = self.run_log(self.log)
        self.assertFalse(report["final_visibility_checked"])
        self.assertEqual([r["road_rgb"] for r in report["frames"]], [1]*3)
        self.assertEqual([r["rgb"] for r in report["frames"]], [3]*3)
        self.assertEqual(report["frames"][0]["max_alpha"], 1e-4)
        with self.assertRaises(ValueError):
            px.audit(self.root, self.root)

    def test_alpha_only(self):
        for path in self.trace.glob("*.mask"):
            path.write_bytes(bits())
        text = self.log.replace("rgb=3", "rgb=0").replace("max_rgb=0.02", "max_rgb=0")
        text = text.replace("x0=0 y0=0 x1=2039 y1=1539", "x0=-1 y0=-1 x1=-1 y1=-1")
        self.assertEqual(self.run_log(text)["frames"][0]["bounds"], [-1]*4)
        hdr = text.replace("mask=1", "mask=1 pair=1 curve=hdr1 raw=0 low=0 high=0")
        blank = bytes(px.WIDTH * px.HEIGHT * 3)
        with patch.object(px, "raw_ppm", return_value=blank):
            report = self.run_log(hdr)
            self.assertIsNone(report["frames"][0]["strongest"])
            with self.assertRaises(ValueError):
                self.run_log(hdr.replace("curve=hdr1", ""))
            (self.trace / "10-1.f16").write_bytes(b"stale")
            with self.assertRaises(ValueError):
                self.run_log(hdr)
            (self.trace / "10-1.f16").unlink()
        with self.assertRaises(ValueError):
            self.run_log(text.replace("alpha=4", "alpha=0"))

    def test_paired_linear_previews(self):
        blank = bytearray(px.WIDTH * px.HEIGHT * 3)
        mask = bits((0, 0), (600, 800), (2039, 1539))
        after = blank.copy()
        after[1], after[-1] = 4, 3
        self.assertEqual(px.verify_preview(blank, after, mask), {"rgb8": 2, "max_rgb8": 4})
        after[8] = 1
        with self.assertRaises(ValueError):
            px.verify_preview(blank, after, mask)
        after[8] = 0
        with patch.object(px, "raw_ppm", side_effect=[blank, after] * 3):
            report = self.run_log(self.log.replace("mask=1", "mask=1 pair=1"))
        self.assertEqual(report["frames"][0]["rgb8"], 2)
        with self.assertRaises(ValueError):
            self.run_log(self.log.replace("mask=1", "mask=1 pair=0"))

    def test_paired_hdr_raw(self):
        blank = bytearray(px.WIDTH * px.HEIGHT * 3)
        after = blank.copy()
        offsets = (0, (800*px.WIDTH+600)*3, len(blank)-3)
        for offset in offsets:
            blank[offset] = 170
            after[offset] = 204
        samples = struct.pack("<6e", 2, 0, 0, 4, 0, 0) * 3
        for n in (10, 11, 12):
            (self.trace / f"{n}-1.f16").write_bytes(samples)
        log = self.log.replace("mask=1", "mask=1 pair=1 curve=hdr1 raw=1 low=2 high=4")
        log = log.replace("max_rgb=0.02", "max_rgb=2")
        with patch.object(px, "raw_ppm", side_effect=[blank, after] * 3):
            report = self.run_log(log)
        f = report["frames"][0]
        self.assertEqual((f["low"], f["high"], f["rgb8"], f["max_rgb8"]), (2, 4, 3, 34))
        self.assertEqual((f["brighter"], f["darker"], f["mixed"]), (3, 0, 0))
        self.assertEqual((f["strongest"]["x"], f["strongest"]["y"]), (0, 0))
        for key in ("high=4", "low=2", "max_rgb=2", "raw=1", "curve=hdr1"):
            with self.subTest(key=key), patch.object(px, "raw_ppm", side_effect=[blank, after]), self.assertRaises(ValueError):
                self.run_log(log.replace(key, key[:-1]+"3"))
        with patch.object(px, "raw_ppm", side_effect=[after, blank]), self.assertRaises(ValueError):
            self.run_log(log)
        for buf in (samples[:-1], bytes(36), samples + samples):
            (self.trace / "10-1.f16").write_bytes(buf)
            with patch.object(px, "raw_ppm", side_effect=[blank, after]), self.assertRaises(ValueError):
                self.run_log(log)

    def test_mac_ff_foot_pairs_real_draw_numbers_with_the_last_pixel(self):
        directory = self.root / "fold-traces" / "sample"
        directory.mkdir(parents=True)
        vs, ps = px.iv_ripple_draw.FF512
        log = ("IvTrial: city_start ms=40\nIvTrial: puddle_start ms=40 site=21\n"
               "IvTrial: step_raw ms=80 step=3 player=1 water=1 material=97 foot=1 mode=2\n"
               "IvTrial: event=ripple_contact ms=80 step=3 player=1 material=97 active=1 "
               "result=created eligible=1 wheel=0\n"
               "IvTrial: foot_capture ms=80 first=10 material=97 step=3 trigger=contact\n"
               "[FF512] post=121 clip=0.05 ratio=30000\n")
        for n in (10,11,12):
            stream = trace(n,vs=vs,ps=ps,primitives=4,clip=(20,.0672374,30000,.05),size=(960,540))
            (directory/f"{n}.bin").write_bytes(stream)
            count = len(stream)//px.frame_diff.RECORD.size
            log += (f"IvTrial: event=ripple_submit ms={n*10} host_frame={n-1} feet=1 wheels=0 total=1 "
                    "vertices=6 player=1 subject=3\n"
                    f"IvTrial: event=ripple_pixels frame={n} host_frame={n-1} draw=1 primitives=4 status=ok "
                    "rgb=1 alpha=0 x0=959 y0=539 x1=959 y1=539 max_rgb=2 max_alpha=0 "
                    "nonfinite=0 mask=1 pair=1 curve=hdr1 raw=1 low=2 high=4\n"
                    f"[FoldTrace] frame={n} events={count} dropped=0 capture=ok\n")
            (directory/f"{n}-1.mask").write_bytes(bytes(960*540//8-1)+b"\x80")
            (directory/f"{n}-1.f16").write_bytes(struct.pack("<6e",2,0,0,4,0,0))
            for name, value in (("pre",170),("A",204)):
                (directory/f"{n}-1-{name}.ppm").write_bytes(
                    b"P6\n960 540\n255\n"+bytes(960*540*3-3)+bytes([value,0,0]))
        log += "IvTrial: puddle_end ms=140 site=21 crossed=1\nIvTrial: city_end ms=140\n"
        def verify(text):
            return px.mac_step(self.root,px.iv_trial.parse(text.splitlines()),text)
        samples = verify(log)["samples"]
        self.assertEqual([(r["strongest"]["x"],r["strongest"]["y"]) for r in samples],[(959,539)]*3)
        for key, value in (("ratio=30000","ratio=16000"), ("draw=1","draw=2"),
                           ("host_frame=9","host_frame=6"), ("wheels=0","wheels=1"),
                           ("raw=1","raw=0"), ("capture=ok","capture=partial"), ("step=3","step=4")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify(log.replace(key,value,1))

    def test_one_visible_wave_can_belong_to_another_step(self):
        px.pilot.inspect.return_value.update(foot_frames=[20, 21, 22])
        for n in (20, 21, 22):
            (self.trace / f"{n}.bin").write_bytes(trace(n, primitives=4))
            (self.trace / f"{n}-1.mask").write_bytes(bits((7, 9)))

        def step(ms, serial, result="created"):
            return (f"IvTrial : event=step_raw ms={ms} player=1 material=97 step={serial} water=1 "
                    f"foot={serial%2} mode=2\n"
                    f"IvTrial : event=ripple_contact ms={ms} player=1 material=97 step={serial} "
                    f"wheel=0 active=1 result={result}\n")

        def ages(times, *, prior="", later="", after_first=""):
            log = (self.log + prior + "IvTrial : docks_walk ms=1180 site=21\n" + step(1200, 5) +
                   "IvTrial : foot_capture first=20 ms=1200 material=97 step=5 trigger=contact\n" + later)
            for n, ms in enumerate(times, 20):
                log += (f"IvTrial : event=ripple_pixels frame={n} draw=1 primitives=4 status=ok rgb=1 "
                        "alpha=0 x0=7 y0=9 x1=7 y1=9 max_rgb=0.02 max_alpha=0 nonfinite=0 mask=1\n"
                        f"IvTrial : event=ripple_submit ms={ms} wheels=0 feet=1 total=1 vertices=6 "
                        "player=1 subject=3\n")
                if n == 20:
                    log += after_first
                log += f"[FoldTrace] frame={n} events=11 dropped=0 capture=ok\n"
            (self.root / "run.log").write_text(log + "IvTrial : docks_end ms=2500 site=21 crossed=1 along=2.7\n")
            report = px.audit(self.root, foot=True)
            self.assertEqual(report["step"]["step"], 5)
            self.assertEqual([r["rgb"] for r in report["frames"]], [1, 1, 1])
            return [r["step_age_ms"] for r in report["frames"]]

        early = (1200, 1207, 1215)
        self.assertEqual(ages(early, prior=step(1050, 4)), [None]*3)
        self.assertEqual(ages((1850, 1860, 1870), later=step(1530, 6)), [None]*3)
        self.assertEqual(ages(early, prior=step(520, 4)), [0, 7, 15])
        self.assertEqual(ages(early, prior=step(521, 4)), [None]*3)
        self.assertEqual(ages((1530, 1540, 1550), later=step(1530, 6)), [None]*3)
        self.assertEqual(ages((1530, 1540, 1550), after_first=step(1530, 6)), [330, None, None])
        self.assertEqual(ages((1530, 1540, 1550), later=step(1530, 6, "edge")), [330, 340, 350])

    def test_independent_player_block(self):
        (self.root / "run.log").write_text(self.log)
        log = self.log + ("IvTrial : docks_walk ms=180 site=21\n"
                          "IvTrial : event=step_raw ms=190 player=1 material=97 step=5 water=1 foot=1 mode=3\n"
                          "IvTrial : event=ripple_contact ms=190 player=1 material=97 step=5 wheel=0 "
                          "active=1 result=created\n"
                          "IvTrial : foot_capture first=20 ms=190 material=97 step=5 trigger=contact\n")
        for n in (20, 21, 22):
            (self.trace / f"{n}.bin").write_bytes(trace(n))
            (self.trace / f"{n}-1.mask").write_bytes(bits())
            log += (f"IvTrial : event=ripple_pixels frame={n} draw=1 primitives=10 status=ok rgb=0 "
                    "alpha=0 x0=-1 y0=-1 x1=-1 y1=-1 max_rgb=0 max_alpha=0 nonfinite=0 mask=1\n"
                    f"IvTrial : event=ripple_submit ms={n*10} wheels=0 feet=2 total=2 vertices=12 "
                    f"player=2 subject=3\n[FoldTrace] frame={n} events=11 dropped=0 capture=ok\n")
        log += "IvTrial : docks_end ms=320 site=21 crossed=1 along=2.7\n"
        px.pilot.inspect.return_value.update(foot_frames=[20, 21, 22])
        self.assertEqual(self.run_log(log)["frames"][0]["frame"], 10)
        result = px.audit(self.root, foot=True)
        self.assertEqual(result["step"]["material"], 97)
        self.assertNotIn("center_xyz", result["step"])
        projected = log.replace("result=created", "result=created x=2 y=1 z=4.070 center_z=4.000")
        (self.root / "run.log").write_text(projected)
        self.assertEqual(px.audit(self.root, foot=True)["step"]["center_xyz"], [2, 1, 4])
        (self.root / "run.log").write_text(projected.replace("center_z=4.000", "center_z=3.500"))
        with self.assertRaisesRegex(ValueError, "support plane"):
            px.audit(self.root, foot=True)
        self.assertEqual([r["player"] for r in result["frames"]], [2, 2, 2])
        self.assertEqual([r["step_age_ms"] for r in result["frames"]], [None]*3)
        # A previous wave may have been drawn earlier in the same game tick.
        same = log.replace("ms=190", "ms=200")
        (self.root / "run.log").write_text(same)
        self.assertEqual(px.audit(self.root, foot=True)["step"]["ms"], 200)
        first = same.index("IvTrial : event=step_raw")
        probe = same.index("IvTrial : event=ripple_pixels frame=20")
        marker = same.index("[FoldTrace] frame=20")
        late = same[:first] + same[probe:marker] + same[first:probe] + same[marker:]
        (self.root / "run.log").write_text(late)
        with self.assertRaisesRegex(ValueError, "contact before first pixel probe"):
            px.audit(self.root, foot=True)
        second = ("IvTrial : docks_walk ms=400 site=22\n"
                  "IvTrial : docks_end ms=500 site=22 crossed=1 along=2.7\n")
        (self.root / "run.log").write_text(log+second)
        self.assertEqual(px.audit(self.root, foot=True)["step"]["site"], 21)
        (self.root / "run.log").write_text(log+second.replace("ms=400","ms=189"))
        with self.assertRaises(ValueError):
            px.audit(self.root, foot=True)
        for mode in (2, 3, 4):
            trial = log.replace("mode=3", f"mode={mode}").replace(
                "result=created", "result=created eligible=1")
            (self.root / "run.log").write_text(trial)
            with self.subTest(mode=mode):
                self.assertEqual(px.audit(self.root, foot=True)["step"]["mode"], mode)
        for good, bad in [("subject=3", "subject=0"), ("player=2", "player=1"),
                          ("mode=3", "mode=1"), ("mode=3", "mode=5"),
                          ("result=created", "result=created eligible=0"),
                          ("site=21", "site=22"), ("crossed=1", "crossed=0"),
                          ("result=created", "result=edge"),
                          ("trigger=contact", "trigger=step"),
                          ("water=1", "water=0"), ("first=20", "first=21"),
                          ("material=97", "material=98"), ("ms=200", "ms=900")]:
            (self.root / "run.log").write_text(log.replace(good, bad, 1))
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                px.audit(self.root, foot=True)

        # A different waterFx program produces neither a probe event nor a mask.
        missing = "".join(line for line in log.splitlines(True) if "ripple_pixels frame=20 " not in line)
        (self.root / "run.log").write_text(missing)
        (self.trace / "20-1.mask").unlink()
        with self.assertRaisesRegex(ValueError, "frame 20: missing pixel probe, 1 matching"):
            px.audit(self.root, foot=True)
        (self.trace / "20.bin").write_bytes(trace(
            20, vs=(4848, 870222943, 2904463661), ps=(588, 3588255875, 2476710363)))
        with self.assertRaisesRegex(px.iv_ripple_draw.UnexpectedWaterProgram, "frame 20 draw 1.*waterFx"):
            px.audit(self.root, foot=True)

    @patch.object(px.pass953_pair, "compare")
    @patch.object(px.iv_ripple_draw, "audit", return_value={"ripples": False})
    def test_control_uses_car_position_for_each_frame(self, _audit, compare):
        stock = self.root / "stock"
        (stock / "trace").mkdir(parents=True)
        (stock / "run.log").write_text("IvTrial : event=ripple_start enabled=0\n")
        for root, record in ((stock, "1,4100,0,0,1"), (self.root, "10,4170,3,4,1")):
            (root / "fold-pass953.csv").write_text("frame,play_ms,x,y,z\n" + record + "\n")
        compare.return_value = {"upper_half": [{"frames": [1, 10], "status": "drift"}],
                                "p90_limit_px": 2}
        sample, = px.compare(stock, self.root)["upper_half"]
        self.assertEqual((sample["status"], sample["play_delta_ms"], sample["car_delta_m"]),
                         ("drift", 70, 5))
        (stock / "trace/1-1.mask").write_bytes(bits())
        with self.assertRaises(ValueError):
            px.compare(stock, self.root)

    def test_reject_invalid_log(self):
        for good, bad in [("status=ok", "status=after"), ("draw=1", "draw=2"),
                          ("frame=10 draw", "frame=11 draw"), ("primitives=10", "primitives=11"),
                          ("mask=1", "mask=0"), ("x1=2039", "x1=2038"), ("rgb=3", "rgb=2"),
                          ("max_rgb=0.02", "max_rgb=nan"), ("nonfinite=0", "nonfinite=1"),
                          ("wheels=1", "wheels=0"), ("alpha=4", "alpha=-1")]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.run_log(self.log.replace(good, bad, 1))
        rows = self.log.splitlines()
        for index in (0, 8, len(rows)):
            shifted = rows.copy()
            shifted.insert(index, shifted.pop(6))
            with self.assertRaises(ValueError):
                self.run_log("\n".join(shifted))
        with self.assertRaises(ValueError):
            self.run_log(self.log + rows[3])

    def test_missing_stale_short_and_symlink_masks(self):
        stale = self.trace / "13-1.mask"
        stale.write_bytes(bits())
        with self.assertRaises(ValueError):
            self.run_log(self.log)
        stale.unlink()
        first = self.trace / "10-1.mask"
        first.unlink()
        with self.assertRaises(ValueError):
            self.run_log(self.log)
        first.symlink_to(self.trace / "11-1.mask")
        with self.assertRaises(ValueError):
            self.run_log(self.log)
        first.unlink()
        first.write_bytes(b"short")
        with self.assertRaises(ValueError):
            self.run_log(self.log)

    @patch.object(px, "encode_ppm", return_value="data:image/png;base64,IA==")
    def test_private_viewer(self, _encode):
        report = self.run_log(self.log)
        viewer = self.root / "viewer.html"
        px.gallery(self.root, None, report, viewer)
        text = viewer.read_text()
        self.assertIn("RT0", text)
        self.assertNotIn(str(self.root), text)
        self.assertNotIn("/*DATA*/", text)
        self.assertEqual(viewer.stat().st_mode & 0o077, 0)
        with self.assertRaises(FileExistsError):
            px.gallery(self.root, None, report, viewer)
        with self.assertRaises(ValueError):
            px.gallery(self.root, None, report, Path(__file__).with_suffix(".html"))
        (self.trace / "10-1.mask").write_bytes(bits())
        with self.assertRaises(ValueError):
            px.gallery(self.root, None, report, self.root / "other.html")


if __name__ == "__main__":
    unittest.main()
