"""Synthetic camera, car, and recorder histories. No game files or device access."""
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

import frame_diff
from frame_diff_test import trace
import pass953_inspect as pilot


class Pass953Test(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.trace = self.root / "trace"
        self.trace.mkdir()
        self.result = self.root / "fold-pass953.result"
        self.result.write_bytes(b"OK 953 42\n")
        self.samples = self.root / "fold-pass953.csv"
        self.samples.write_text(
            "phase,frame,game_ms,car,play_ms,x,y,z,speed,cam_x,cam_y,cam_z,fov,weather,wet\n"
            "start,3,2000,42,0,858.914,-573.987,13.416,0,917,-561,15.2,50,4,0\n"
            "run,4,6000,42,4000,908,-553,14,10,917,-561,15.2,50,4,0\n"
            "capture,6,6200,42,4200,911.105,-554.148,13.708,10.48,917,-561,15.2,50,4,0\n"
            "run,9,6600,42,4600,914,-556,14,10,917,-561,15.2,50,4,0\n"
            "done,13,6750,42,4750,915,-558,14,10,917,-561,15.2,50,4,0\n")
        self.actions = self.trace / "actions.csv"
        self.actions.write_text("frame,ns,op,a,b\n1,500,input.key,28,1\n2,1500,input.key,28,0\n"
                                "7,6900,pass953.capture,953,6200\n")
        self.frames = self.trace / "frames.csv"
        lines = [pilot.trace.FRAMES.replace(" ", ",")]
        for n in range(1, 14):
            events, status = 0, "skipped" if n == 1 else "off"
            if 8 <= n <= 10:
                status = "ok"
                data = bytearray(trace(frame=n))
                size = frame_diff.RECORD.size
                events = len(data) // size
                for i in range(events):
                    struct.pack_into("<Q", data, size*i, (n-1)*1000+i+1)
                (self.trace / f"{n}.bin").write_bytes(data)
                (self.trace / f"{n}.ppm").write_bytes(b"P6\n2 1\n255\n123456")
            inputs = int(n in (1, 2, 7))
            lines.append(f"{n},{n*1000},2,0,0,0,0,0,0,0,0,0,{inputs},0,{events},0,{status}")
        self.frames.write_text("\n".join(lines) + "\n")

    def test_cli_and_dry_take(self):
        report = json.loads(subprocess.check_output([sys.executable, "-B", pilot.__file__, self.root]))
        self.assertEqual(report["status"], "cinematic")
        self.assertEqual(report["trigger_frame"], 7)
        self.assertEqual(report["captured_frames"], [8, 9, 10])
        self.assertEqual(report["image_size"], [2, 1])
        self.assertEqual(report["capture"]["distance_m"], 0)
        self.assertEqual(report["wet_status"], "not_observed")
        self.assertFalse(report["ripple_validated"])

    def test_wet_events_are_not_wave_evidence(self):
        text = self.samples.read_text()
        self.samples.write_text(text[:-2] + "2\n")
        report = pilot.inspect(self.root)
        self.assertEqual(report["wet_events"], 2)
        self.assertEqual(report["wet_status"], "observed")
        self.assertFalse(report["ripple_validated"])

    def test_gate_and_camera_boundaries(self):
        data = self.samples.read_text()
        self.samples.write_text(data.replace("911.105", "913.1049").replace("917", "917.35")
                                .replace("50,4", "51,4").replace("13.416,0", "13.416,0.4")
                                .replace("858.914", "860.514"))
        self.assertEqual(pilot.inspect(self.root)["capture"]["distance_m"], 1.9999)
        for ms in (4100, 4500):
            self.samples.write_text(data.replace("4200", str(ms)))
            self.assertEqual(pilot.inspect(self.root)["capture"]["play_ms"], ms)

    def reject(self, path, *changes):
        old = path.read_text()
        for before, after in changes:
            with self.subTest(path=path.name, change=(before, after)):
                self.assertIn(before, old)
                path.write_text(old.replace(before, after, 1))
                with self.assertRaises(ValueError):
                    pilot.inspect(self.root)
        path.write_text(old)

    def test_result_and_order(self):
        self.reject(self.result, ("OK 953 42", "FAIL timeout"), ("953", "954"),
                    ("42", "43"), ("42", "0"), ("\n", ""), ("\n", "\nOK 953 42\n"))
        self.reject(self.samples, ("game_ms", "frame"), ("start,", "run,"), ("run,4", "capture,4"),
                    ("run,9", "run run,9"), ("capture,", "run,"), ("done,", "run,"),
                    ("run,9", "run,6"), ("6600", "6150"), ("6200,42", "6200,43"),
                    ("42,0,858", "42,1,858"), ("4600", "4199"), ("4750", "4749"),
                    ("4750", "5501"), ("50,4,0", "50,4,1"), ("6750", "4294967296"),
                    ("6750", "4294967295"), ("done,13", "done,10"), ("done,13", "done,15"))

    def test_start_and_game_clock(self):
        self.reject(self.samples, ("858.914", "860.515"), ("13.416,0", "13.416,0.401"))
        data = self.samples.read_text()
        self.samples.write_text(data.replace("50,4,0", "50,4,1"))
        with self.assertRaisesRegex(ValueError, "playback start"):
            pilot.inspect(self.root)
        for a, b in (("2000", "6000"), ("6600", "6750")):
            self.samples.write_text(data.replace(a, "6200").replace(b, "6200"))
            with self.assertRaisesRegex(ValueError, "stalled game clock"):
                pilot.inspect(self.root)

    def test_camera_weather_and_gate(self):
        self.reject(self.samples, ("917,-561", "917.3,-561.3"), ("15.2", "15.56"), ("50,4", "52,4"),
                    ("50,4", "50,1"), ("4200", "4099"), ("4200", "4501"), ("911.105", "913.105"),
                    ("13.708", "16.22"), ("10.48", "NaN"), ("10.48", "-1"), ("10.48", "0"),
                    ("911.105", "1_00"))

    def test_trigger_and_trace(self):
        self.reject(self.actions, ("953,6200", "953,6100"), ("953,6200", "952,6200"),
                    ("7,6900", "6,5800"), ("6900", "7001"), ("pass953.capture", "input.key"),
                    ("6200\n", "6200\n7,6901,pass953.capture,953,6200\n"))
        self.reject(self.frames, ("7,7000", "6,7000"), ("7,7000", "7,6000"), ("0,ok", "1,ok"),
                    ("0,ok", "0,partial"), ("0,ok", "0,off"), ("0,off", "0,ok"),
                    ("0,off\n4,", "0,skipped\n4,"), ("1,0,0,0,off", "0,0,0,0,off"),
                    ("8,8000,2", "8,8000,1"), ("8,8000", "8,7001"))
        self.reject(self.samples, ("capture,6", "capture,5"), ("capture,6", "capture,8"))
        data = self.samples.read_text()
        self.samples.write_text(data.replace("capture,6", "capture,7").replace("done,13", "done,14"))
        self.assertEqual(pilot.inspect(self.root)["trigger_frame"], 7)

    def test_corrupt_or_unexpected_files(self):
        for name, bad in (("9.ppm", b""), ("10.ppm", b"P6\n2 1\n255\n1234"),
                          ("10.ppm", b"P6\n1 2\n255\n123456"), ("9.ppm", b"P5\n2 1\n255\n123456"),
                          ("8.bin", b"bad"), ("9.bin", (self.trace / "8.bin").read_bytes()),
                          ("10.bin", trace(frame=10, dropped=1)), ("8.bin.part", b"x"),
                          ("11.ppm", b"x"), ("11.bin", b"x")):
            with self.subTest(name=name, length=len(bad)):
                path = self.trace / name
                old = path.read_bytes() if path.exists() else None
                path.write_bytes(bad)
                with self.assertRaises(ValueError):
                    pilot.inspect(self.root)
                if old is None:
                    path.unlink()
                else:
                    path.write_bytes(old)
        path = self.trace / "9.ppm"
        path.unlink()
        with self.assertRaises(ValueError):
            pilot.inspect(self.root)
        path.symlink_to("8.ppm")
        with self.assertRaises(ValueError):
            pilot.inspect(self.root)


if __name__ == "__main__":
    unittest.main()
