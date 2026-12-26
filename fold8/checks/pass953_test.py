"""Host-only checks of the overpass pilot and its acquisition path."""
import base64
from importlib.util import find_spec
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import apk
import pass953
import pass953_inspect
import pass953_pair

HERE = Path(__file__).resolve().parent


class Pass953Test(unittest.TestCase):
    def test_candidate_requires_room_and_low_tilt(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            paths = root / "common/data/paths"
            paths.mkdir(parents=True)
            for index, (at, tilt) in enumerate([(0, 0), (1000, -117), (1000, 8), (2000, 1)]):
                (paths / f"carrec{index}.rrr").write_bytes(b"".join(
                    struct.pack("<i8xb7x3f", ms, tilt, 912 + (ms-at)/100, -554, 14)
                    for ms in (0, 1000, 2000)))
            items = pass953.nearby(root)
            self.assertEqual(items["scanned"], 4)
            self.assertEqual([x["file"] for x in items["nearby"] if x["wheel_candidate"]],
                             ["carrec2.rrr"])

    @patch("pass953.time.sleep")
    @patch("pass953.trigger", return_value="79")
    @patch("route.Route")
    @patch("playground.attached_guard")
    def test_attached_route(self, guard, route, trigger, sleep):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work).resolve()/"take"
            self.assertEqual(pass953.shoot("usb", 15, path), "79")
            guard.assert_called_once_with("usb", 15, path, phase=False)
            route.return_value.load.assert_called_once()
            route.return_value.log.close.assert_called_once()
            trigger.assert_called_once_with("usb", 15, guard.return_value, actors=False, dry=False,
                                            compare=False, survey=False, scene=None, docks=False, film=False)
            self.assertEqual((path/"trace-id").read_text(), "79\n")
            with self.assertRaises(FileExistsError):
                pass953.shoot("usb", 15, path)
            with self.assertRaises(ValueError):
                pass953.shoot("usb", 15, HERE)

    @patch("pass953_pair.framing.measure", return_value={"status": "insufficient"})
    @patch("pass953_pair.framing.read")
    @patch("pass953_pair.take")
    def test_frames_in_order(self, take, read, measure):
        a = dict(history_sha256="a", image_size=[2040, 1540], captured_frames=[8, 9, 10],
                 capture=dict(play_ms=4100, xyz=[1, 2, 3], speed=11))
        b = dict(a, history_sha256="b", captured_frames=[3, 4, 5],
                 capture=dict(play_ms=4110, xyz=[1, 2.1, 3], speed=10.95))
        take.side_effect = [a, a, a, b]
        with self.assertRaisesRegex(ValueError, "repeated"):
            pass953_pair.compare(Path("a"), Path("a"))
        report = pass953_pair.compare(Path("a"), Path("b"))
        self.assertEqual(report["position_delta_m"], .1)
        self.assertEqual(report["speed_delta_mps"], .05)
        self.assertEqual(report["trigger_delta_ms"], 10)
        self.assertEqual([x["frames"] for x in report["upper_half"]], [[8, 3], [9, 4], [10, 5]])
        self.assertEqual(measure.call_count, 6)

    @unittest.skipUnless(find_spec("cv2"), "OpenCV for offline gallery")
    def test_gallery(self):
        import cv2
        import numpy as np

        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root/"trace").mkdir()
            frame = pass953_pair.framing
            groups = [[5, 6, 7], [8, 9, 10]]
            report = {"takes": [dict(captured_frames=group) for group in groups]}
            with patch.multiple(frame, HEADER=b"P6\n1 1\n255\n", WIDTH=1, HEIGHT=1):
                for n in range(5, 11):
                    (root/"trace"/f"{n}.ppm").write_bytes(frame.HEADER + bytes([n, 64, 128]))
                page = root/"pair.html"
                pass953_pair.gallery(root, root, report, page)
                html = page.read_text(encoding="utf-8")
                self.assertNotIn(str(root), html)
                self.assertNotIn("/*DATA*/", html)
                images = html.split("data:image/png;base64,")[1:]
                self.assertEqual(len(images), 6)
                for n, item in enumerate(images, 5):
                    raw = base64.b64decode(item.split('"', 1)[0], validate=True)
                    pixel = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
                    self.assertEqual(pixel[0, 0].tolist(), [128, 64, n])
                with self.assertRaises(FileExistsError):
                    pass953_pair.gallery(root, root, report, page)
                with self.assertRaises(ValueError):
                    pass953_pair.gallery(root, root, report, HERE/"test.html")

    def test_build_opt_in(self):
        args = SimpleNamespace(legacy_archive=False, fixture=False, pgo=("USE", "", ""),
                               diagnostic=False, dxvk_variant="game", pass953=False)
        self.assertEqual(apk.package_tag(args), "ce-use")
        args.pass953 = True
        with self.assertRaises(SystemExit):
            apk.package_tag(args)
        args.diagnostic = True
        self.assertEqual(apk.package_tag(args), "ce-use-diagnostic-game-pass953")
        args.fixture = True
        with self.assertRaises(SystemExit):
            apk.package_tag(args)

    @patch.object(pass953, "capture")
    def test_controller(self, usb):
        usb.PREFIX = "run-as app "
        usb.recent.return_value = "79"
        usb.listing.return_value = ["actions.csv", "frames.csv"]
        guard = Mock()
        usb.shell.side_effect = ["", "OK 953 769"]
        self.assertEqual(pass953.trigger("test", 15, guard), "79")
        self.assertIn("touch fold-pass953", usb.shell.call_args_list[0].args[1])
        self.assertEqual(guard.call_count, 3)
        usb.shell.side_effect = ["", "FAIL wrong-recording"]
        with self.assertRaisesRegex(ValueError, "wrong-recording"):
            pass953.trigger("test", 15, guard)
        usb.listing.return_value.append("4.bin")
        with self.assertRaisesRegex(ValueError, "used"):
            pass953.trigger("test", 15, guard)
        self.assertEqual(usb.shell.call_count, 4)
        usb.listing.return_value = ["actions.csv", "frames.csv"]
        usb.shell.side_effect = ["", "OK 953 769"]
        self.assertEqual(pass953.trigger("test", 15, guard, actors=True, dry=True), "79")
        self.assertTrue(usb.shell.call_args_list[4].args[1].endswith(
            "touch fold-pass953-actors && touch fold-pass953-dry && touch fold-pass953'"))
        usb.shell.side_effect = ["", "OK 953 769"]
        self.assertEqual(pass953.trigger("test", 15, guard, docks=True), "79")
        self.assertTrue(usb.shell.call_args_list[6].args[1].endswith(
            "touch fold-pass953-docks && touch fold-pass953'"))
        for flag in ("actors", "dry", "compare", "survey"):
            with self.assertRaisesRegex(ValueError, "independently"):
                pass953.trigger("test", 15, guard, docks=True, **{flag: True})
        self.assertEqual(usb.shell.call_count, 8)
        for kwargs in ({"dry":True}, {"survey":True,"compare":True}, {"actors":True}):
            with self.assertRaisesRegex(ValueError, "film needs"):
                pass953.trigger("test", 15, guard, film=True, **kwargs)
        usb.shell.side_effect = ["", "OK 953 769"]
        self.assertEqual(pass953.trigger("test", 15, guard, compare=True, film=True), "79")
        self.assertTrue(usb.shell.call_args_list[8].args[1].endswith(
            "touch fold-pass953-compare && touch fold-pass953-film && touch fold-pass953'"))

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("xcrun"), "Apple clang probe")
    def test_poll_to_capture(self):
        with tempfile.TemporaryDirectory(prefix="pass953-") as work:
            folder = Path(work)
            flags = ["-O1", "-DGTA4_PASS953=1", "-fsanitize=address,undefined",
                     "-fno-sanitize-recover=all"]

            def run(*cmd):
                return subprocess.run(cmd, check=True, cwd=folder, timeout=60, stdout=subprocess.PIPE)

            run("xcrun", "clang", "-std=gnu11", "-DGTA4_FOLD8_CE", *flags, HERE/"pass953.c",
                HERE.parents[1]/"runtime/core/mem.c", "-o", "scene")
            run("xcrun", "clang++", "-std=c++17", "-pthread", *flags,
                HERE/"pass953_trace.cpp", "-o", "record")
            run("./scene", "--save")
            _, gate, done, *_ = pass953_inspect.scene(folder)
            run("./record", str(gate["frame"]), str(gate["game_ms"]), str(done["frame"]))
            report = pass953_inspect.inspect(folder)
            self.assertEqual(report["captured_frames"], [gate["frame"] + n for n in (1, 2, 3)])
            self.assertEqual(report["wet_events"], 1)
            self.assertFalse(report["ripple_validated"])


if __name__ == "__main__":
    unittest.main()
