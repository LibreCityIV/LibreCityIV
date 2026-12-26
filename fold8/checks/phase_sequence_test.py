"""Synthetic, explicitly labelled tracks. No game inputs or device."""
import argparse
from pathlib import Path
import struct
import tempfile
import unittest

from frame_diff_test import pack
from phase_inputs_test import floats, make_frame
import phase_sequence as seq


TRACK = [(7, 1, 0), (8, 1, 1), (9, 1, 1)]


def fixture(frame, triangle, pair, weight, *, atlas=123, instant=None, retire=False, samples=True):
    data = bytearray()
    events = make_frame(samples=samples)
    if retire:
        events.insert(-1, ("retire", (1, atlas, 2)))
    for i, (op, args) in enumerate(events, 1):
        if op == "phase.v" and args[1]//3 == triangle:
            x, y = ((0, 0), (.25, 0), (0, .25))[(args[1]+frame) % 3]
            uv = floats(x+pair[0]/4, y, x+pair[1]/4, y)
            args = args[:2] + uv + floats(0, 0, weight, 0) + args[10:]
        if op == "state.tex":
            args = (atlas,) + args[1:]
        entry = bytearray(pack(i, op, args, frame))
        struct.pack_into("<Q", entry, 0, (instant or frame)*100 + i)
        data.extend(entry)
    return data


class SequenceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run_dir = Path(tmp.name)
        for (frame, _, index), pair, w in zip(TRACK, [(0, 1), (0, 1), (1, 2)], [.5, .875, .125]):
            self.write(frame, index, pair, w)

    def write(self, frame, *args, **kw):
        (self.run_dir / f"{frame}.bin").write_bytes(fixture(frame, *args, **kw))

    def test_selected_triangle_changes_index_and_corner_order(self):
        result = seq.check(self.run_dir, TRACK)
        self.assertEqual(result["status"], "consistent")
        self.assertEqual(result["shared_weights"], [.875, .875])
        self.assertEqual(result["within_step"], .375)
        self.assertEqual(result["switch_after_sample"], 2)
        self.assertEqual(result["shared"], "zw->xy")
        with self.assertRaises(ValueError):
            seq.check(self.run_dir, [(7, 1, 0), (8, 1, 0), (9, 1, 0)])

    def test_descending_weight_can_be_correct(self):
        result = seq.direction([(1, 0, .125), (2, 1, .875), (2, 1, .5)])
        self.assertEqual(result["status"], "consistent")
        self.assertEqual(result["shared"], "xy->zw")
        self.assertEqual(result["switch_after_sample"], 1)
        self.assertEqual(result["within_step"], .375)
        opposite = seq.direction([(0, 1, .125), (1, 2, .875), (1, 2, .5)])
        self.assertEqual(opposite["status"], "opposite")

    def test_inconclusive(self):
        for cells in ([(0, 1)]*3, [(0, 1), (1, 2), (2, 3)], [(0, 1), (1, 0), (1, 0)],
                      [(0, 1), (2, 3), (2, 3)], [(0, 1), (0, 2), (0, 2)]):
            result = seq.direction([(*p, w) for p, w in zip(cells, [.875, .125, .5])])
            self.assertEqual(result["status"], "inconclusive")
        for a, b, c in ((.5, .5, .5), (.75, .125, .125), (.875, .625, .75), (.75, .125, 0)):
            result = seq.direction([(0, 1, a), (1, 2, b), (1, 2, c)])
            self.assertEqual(result["status"], "inconclusive")

    def test_reject_ambiguous_uv_and_weight(self):
        def vertex(x, y, w=.5, delta=.25):
            return dict(uv=(x, y, x+delta, y), weight=w)

        for last in (vertex(0, 0), vertex(.25, 0), vertex(0, .25, w=.25),
                     vertex(0, .25, delta=.5), vertex(0, -1)):
            with self.assertRaises(ValueError):
                seq.triangle([vertex(0, 0), vertex(.125, 0), last])

    def test_fractional_cells_are_rounded_on_upload(self):
        for fmt, half in (("<4f", False), ("<4e", True)):
            samples = []
            for x, y in ((4, 0), (5, 0), (4, 1)):
                raw = struct.pack(fmt, x/7, y/7, (x+1)/7, y/7)
                samples.append(dict(uv=struct.unpack(fmt, raw), weight=.5))
            self.assertEqual(seq.triangle(samples, half=half)[2], .5)
            samples[2]["uv"] = (*samples[2]["uv"][:3], .16)
            with self.assertRaises(ValueError):
                seq.triangle(samples, half=half)

    def test_reject_wrong_run_or_missing_data(self):
        for kw in (dict(atlas=0), dict(atlas=124), dict(instant=7), dict(retire=True),
                   dict(samples=False)):
            self.write(8, 1, (0, 1), .875, **kw)
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                seq.check(self.run_dir, TRACK)

    def test_manual_selectors(self):
        self.assertEqual(seq.selector("7:1:0"), TRACK[0])
        for text in ("7", "7:1", "7:1:-1"):
            with self.assertRaises(argparse.ArgumentTypeError):
                seq.selector(text)
        for last in ((8, 1, 0), (10, 1, 0), (9, 0, 0), (9, 1, 2), (9, 2, 0)):
            with self.assertRaises(ValueError):
                seq.check(self.run_dir, TRACK[:2] + [last])


if __name__ == "__main__":
    unittest.main()
