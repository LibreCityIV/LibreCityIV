"""Portable CSV fixtures. No game, USB, Perfetto binary or image files."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import playground_perfetto as pg


class PlaygroundPerfettoTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run_dir = Path(tmp.name)
        self.trace = self.run_dir / "trace"
        self.trace.mkdir()
        self.frames = self.trace / "frames.csv"
        self.actions = self.trace / "actions.csv"
        self.frames.write_text(pg.FRAMES.replace(" ", ",") + "\n" + "".join(
            f"{n},{n*10000000},7,0,0,0,0,0,0,0,0,0,1,0," +
            ("41,0,ok\n" if n == 5 else "0,0,off\n") for n in range(1, 6)))
        self.actions.write_text("frame,ns,op,a,b\n1,8000000,input.key,17,1\n"
                                "2,18500000,teleport,6812345,1\n"
                                "3,22000003,input.key,17,1\n"
                                "4,34567005,input.key,17,0\n"
                                "5,47400000,input.button,992233,1\n")

    def test_timing_and_whitelist(self):
        data = subprocess.check_output([sys.executable, "-B", pg.__file__, self.run_dir])
        events = json.loads(data)["traceEvents"]
        for token in (b"6812345", b"992233", b"input.button", b"18500000"):
            self.assertNotIn(token, data)
        self.assertEqual({e["tid"] for e in events if e["ph"] != "M"}, {1, 2, 3})
        offsets = {e["name"]: e for e in events}
        self.assertEqual(offsets["arrival"]["ts"], 0)
        self.assertEqual(offsets["W held"]["ts"], 3500.003)
        self.assertEqual(offsets["W held"]["dur"], 12567.002)
        self.assertEqual(offsets["W released"]["args"]["frame"], 4)
        self.assertEqual(offsets["Capture recorded"]["ts"], 31500)
        intervals = [e for e in events if e["name"] == "Present interval"]
        self.assertEqual([e["args"]["frame"] for e in intervals], [3, 4, 5])
        self.assertEqual(intervals[0]["ts"], 1500)

    def test_reject_incomplete_or_misaligned(self):
        for file, before, after in (
            (self.frames, "frame,ns", "ns,ns"),
            (self.frames, "3,30000000", "4,30000000"),
            (self.frames, "30000000", "20000000"),
            (self.frames, "41,0,ok", "41,1,partial"),
            (self.frames, "41,0,ok", "0,0,off"),
            (self.frames, "41,0,ok", "0,0,ok"),
            (self.frames, "41,0,ok", "196610,0,ok"),
            (self.frames, "41,0,ok", "41,0"),
            (self.actions, "34567005", "40000001"),
            (self.actions, "6812345,1", "6812345,2"),
            (self.actions, "input.button", "teleport"),
            (self.actions, "input.button", ""),
            (self.actions, "992233", "4294967296"),
            (self.actions, "17,0", "17,1"),
            (self.actions, "34567005", "NaN"),
            (self.actions, "5,47400000,input.button,992233,1\n", ""),
        ):
            with self.subTest(before=before, after=after):
                original = file.read_text()
                file.write_text(original.replace(before, after))
                with self.assertRaises(ValueError):
                    pg.export(self.run_dir)
                file.write_text(original)

    def test_missing_walk_allowed_but_unfinished_capture_rejected(self):
        self.actions.write_text(self.actions.read_text().replace("input.key", "input.button"))
        self.assertNotIn("W held", json.dumps(pg.export(self.run_dir)))
        (self.trace / "5.bin.part").touch()
        with self.assertRaises(ValueError):
            pg.export(self.run_dir)


if __name__ == "__main__":
    unittest.main()
