"""Synthetic compact captures. No CE files, graphics libraries or device."""
from pathlib import Path
import tempfile
import unittest

import phase_cadence as pc


REGS = tuple(range(13))
LOOKUP = {REGS: ["ped_breath"]}
PROGRAMS = {(2 << 32) + 1: "original"}


def sprite(x, weight=.5, cell=0, step=1):
    uv = [(u+offset/4, v) for u, v in ((0, 0), (.25, 0), (0, .25)) for offset in (cell, cell+step)]
    return pc.SPRITE.pack(x, 0, 0, weight, *(z for point in uv for z in point))


def draw(n, *samples, code=1, hybrid=0):
    return pc.HEADER.pack(n, len(samples), code, 2, *REGS, hybrid) + b"".join(samples)


def series(weights=(.5, .875, .125), xs=(0, .01, .02), step=1):
    return b"".join(draw(n, sprite(x, w, int(n == 3), step))
                    for n, (w, x) in enumerate(zip(weights, xs), 1))


class CadenceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.history()

    def history(self, times=(30, 60, 90), capture="off"):
        (self.root / "frames.csv").write_text("frame,ns,draws,hr,events,dropped,capture\n" + "".join(
            f"{n},{ms*1_000_000},3,0,0,0,{capture if n == 2 else 'off'}\n"
            for n, ms in enumerate(times, 1)))

    def run_log(self, data, lookup=LOOKUP):
        (self.root / "sprites.dat").write_bytes(data)
        return pc.analyze(self.root, lookup, PROGRAMS)

    def row(self, data):
        return self.run_log(data)["candidates"]["ped_breath"]

    def test_motion_and_direction(self):
        row = self.row(series())
        self.assertEqual((row["samples"], row["moving"], row["consistent"], row["zw->xy"]), (3, 1, 1, 1))
        self.assertEqual(self.row(series((.5, .125, .875)))["opposite"], 1)
        high = self.row(series((.5, 8.5, .125)))
        self.assertEqual((high["max"], high["gt1"], high["moving_gt1_center"]), (8.5, 1, 1))
        self.assertEqual(high["consistent"], 0)
        fixed = self.row(series((0, 0, 0), xs=(1, 1, 1), step=0))
        self.assertEqual((fixed["still"], fixed["zero"], fixed["same_uv"], fixed["consistent"]), (1, 3, 3, 0))

    def test_exclude_full_capture_and_slow_or_skipped_frames(self):
        self.history((30, 80, 120))
        self.assertEqual(self.row(series())["consistent"], 1)
        self.history((30, 81, 120))
        self.assertEqual(self.row(series())["samples"], 2)
        self.history(capture="skipped")
        self.assertEqual(self.row(series())["samples"], 2)
        self.history()
        (self.root / "2.bin").touch()
        row = self.row(series())
        self.assertEqual((row["samples"], row["consistent"]), (2, 0))
        report = pc.analyze(self.root, LOOKUP, PROGRAMS, cooldown=1)
        self.assertEqual(report["totals"]["after_capture"], 1)
        self.assertEqual(report["candidates"]["ped_breath"]["samples"], 1)
        with self.assertRaises(ValueError):
            pc.history(self.root, -1)

    def test_two_sided_margin_and_motion(self):
        middle = draw(2, sprite(.01, .875))
        first, last = draw(1, sprite(0)), draw(3, sprite(.02, .125, 1))
        for data in (draw(1, sprite(0), sprite(.021))+middle+last,
                     first+draw(2, sprite(.01), sprite(.01))+last,
                     first+middle+draw(3, sprite(.02), sprite(.04)),
                     series(xs=(0, .02, .005)), series(xs=(0, .01, .04)),
                     series(xs=(0, .4, .8)), first+last):
            self.assertFalse(self.row(data)["moving"])

    def test_rule_ambiguity_and_unknown_ps(self):
        rows = self.run_log(series(), {REGS: ["ped_breath", "fog"]})
        self.assertEqual(rows["totals"]["unresolved"], 3)
        self.assertFalse(rows["candidates"])
        self.assertEqual(self.run_log(draw(1, sprite(1), code=2)+draw(2, sprite(0), hybrid=1))
                         ["totals"]["unresolved"], 2)

    def test_invalid_stream_and_history(self):
        for data in (b"", series()[:-1], series()+b"x", draw(1), draw(4, sprite(0)),
                     draw(1, *(sprite(0) for _ in range(86))), draw(1, sprite(float("nan"))),
                     draw(1, sprite(0), hybrid=float("inf")), draw(1, sprite(1))*4,
                     draw(2, sprite(0))+draw(1, sprite(0))):
            with self.assertRaises(ValueError):
                self.run_log(data)
        self.history((30, 70, 60))
        with self.assertRaisesRegex(ValueError, "history"):
            self.run_log(series())


if __name__ == "__main__":
    unittest.main()
