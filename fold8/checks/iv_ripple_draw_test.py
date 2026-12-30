"""Synthetic ripple strip, game clock and capture interval checks."""
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import frame_diff
from frame_diff_test import pack
import iv_ripple_draw as check


def trace(n, *, vs=check.VS, ps=check.PS, reference=0, primitives=10, clip=None, size=(2040,1540)):
    states = {
        "state.rt01": [1, *size, 113],
        "state.shader": [1, *vs, 2, *ps],
        "state.vb0": [1, 0, 36],
        "state.tex": [5, 6],
        "state.depth": [3, *size, 75, 0, 0, 1, 0, 4, 0, 0, 1, 3, reference, 240],
        "state.viewport": [0]*11 + [1, 5, 6, 1],
    }
    parts = [pack(1, "frame.begin", [1], frame=n),
             pack(2, "dev_draw_primitive", [1, 5, 0, primitives], frame=n)]
    for key in frame_diff.GROUPS[:8]:
        fields = states.get(key, [])
        parts.append(pack(len(parts)+1, key, fields + [0]*(len(frame_diff.STATES[key])-len(fields)), frame=n))
        if key == "state.shader" and clip:
            parts.append(pack(len(parts)+1, "inputs.ps209", struct.unpack("<4I", struct.pack("<4f", *clip)), frame=n))
    parts.append(pack(len(parts)+1, "frame.end", [1, 0], frame=n))
    return b"".join(parts)


class RippleDrawTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "trace").mkdir()
        for n in (10, 11, 12):
            (self.root / "trace" / f"{n}.bin").write_bytes(trace(n))
        self.draw, = frame_diff.draws(frame_diff.read(self.root / "trace/10.bin"))
        self.submit = dict(ms=100, wheels=1, feet=0, total=2, vertices=12)

    def test_control_and_state(self):
        self.assertEqual(check.correlate(10, 100, [], [], False)["draws"], 0)
        with self.assertRaises(ValueError):
            check.correlate(10, 100, [self.draw], [], False)
        for key in ("state.shader", "state.rt01", "state.vb0", "state.depth", "state.viewport"):
            states = self.draw.states.copy()
            states[key] = states[key]._replace(args=(0,)*16)
            with self.subTest(key=key), self.assertRaises(ValueError):
                check.correlate(10, 100, [self.draw._replace(states=states)], [self.submit], True)

    def test_other_water_cannot_pass_as_control_or_hide_a_second_strip(self):
        def capture(ps, reference=0):
            path = self.root / "trace/10.bin"
            path.write_bytes(trace(10, ps=ps, reference=reference))
            draw, = frame_diff.draws(frame_diff.read(path))
            return draw

        alternate = (908, 2754349738, 3477326547)
        other = capture(alternate)
        with self.assertRaisesRegex(check.UnexpectedWaterProgram, "frame 10 draw 1"):
            check.correlate(10, 100, [other], [], False)
        with self.assertRaises(check.UnexpectedWaterProgram):
            check.correlate(10, 100, [self.draw, other], [self.submit], True)
        # Native water stencil or same length alone is not a match.
        unrelated = [capture(alternate, 16), capture((908, 1, 2))]
        self.assertEqual(check.correlate(10, 100, unrelated, [], False)["draws"], 0)

    def test_invalid_submissions(self):
        for changes in (dict(ms=101), dict(vertices=18), dict(wheels=3), dict(feet=-1),
                        dict(wheels=0), dict(total=3, vertices=18)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                check.correlate(10, 100, [self.draw], [dict(self.submit, **changes)], True)
        for draws, submits in ((0, 1), (2, 1), (1, 0), (1, 2), (2, 2)):
            with self.assertRaises(ValueError):
                check.correlate(10, 100, [self.draw]*draws, [self.submit]*submits, True)
        for changes in (dict(hr=1), dict(args=(1, 4, 0, 10)), dict(args=(1, 5, 0, 12))):
            bad = self.draw._replace(call=self.draw.call._replace(**changes))
            with self.assertRaises(ValueError):
                check.correlate(10, 100, [bad], [self.submit], True)

    def test_ff_foot_needs_its_own_depth_readback(self):
        vs, ps = (4848, 870222943, 2904463661), (588, 3588255875, 2476710363)
        path = self.root / "trace/10.bin"

        def capture(**kw):
            settings = dict(vs=vs, ps=ps, primitives=4, clip=(20, 1/14, 16384, .05))
            path.write_bytes(trace(10, **(settings | kw)))
            return frame_diff.read(path)

        events = capture()
        self.assertEqual(check.ff512_foot(events).number, 1)
        self.assertEqual(check.ff512_foot(capture(clip=(20, .0672373, 30000, .05))).number, 1)
        actual = capture(clip=(20, .0672373, 30000, .05))
        self.assertEqual(check.ff512_foot(actual, frustum=(.05,1500)).number, 1)
        with self.assertRaisesRegex(ValueError, "street camera"):
            check.ff512_foot(actual, frustum=(.05,4500))
        with self.assertRaises(check.UnexpectedWaterProgram):
            list(check.strips(frame_diff.draws(events)))

        # An adjacent native water draw has its own sample. It cannot
        # supply a missing register or obscure a second foot strip.
        def combined(first, second):
            rows = first[:-1] + second[1:-1] + [second[-1]._replace(args=(2, 0))]
            return [e._replace(seq=i) for i, e in enumerate(rows, 1)]

        native = capture(reference=16)
        self.assertEqual(check.ff512_foot(combined(native, events)).number, 2)
        for pair in ((events, events), (native, capture(clip=None)), (events, capture(vs=check.VS, ps=check.PS))):
            with self.assertRaises(ValueError):
                check.ff512_foot(combined(*pair))
        for change in (dict(vs=check.VS), dict(ps=check.PS), dict(reference=16), dict(primitives=10),
                       dict(clip=None), dict(clip=(20, 1/14, 16384, .1)), dict(clip=(20, 1, 16384, .05)),
                       dict(clip=(20, 1/14, float("nan"), .05))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                check.ff512_foot(capture(**change))
        depth = next(e for e in events if e.op == "state.depth")
        for key, fields in (("inputs.ps209", dict(tid=2)), ("inputs.ps209", dict(hr=1)),
                            ("state.tex", dict(args=(5, 5) + (0,)*14)),
                            ("state.depth", dict(args=depth.args[:7]+(1,)+depth.args[8:]))):
            with self.subTest(key=key, fields=fields), self.assertRaises(ValueError):
                check.ff512_foot([e._replace(**fields) if e.op == key else e for e in events])

    @patch.object(check.pilot, "inspect", return_value={"captured_frames": [10, 11, 12]})
    def test_cross_link(self, _inspect):
        (self.root/"fold-pass953.csv").write_text("frame,game_ms\n10,100\n11,110\n12,120\n")
        log = ("IvTrial : event=ripple_start enabled=1\nIvTrial : getup_start enabled=0\n"
               "IvTrial : weather reflections=0 gusts=0\n")
        for frame in (10, 11, 12):
            log += (f"IvTrial : event=ripple_submit ms={frame*10} wheels=1 feet=0 total=2 vertices=12\n"
                    f"[FoldTrace] frame={frame} events=11 dropped=0 capture=ok\n")
        path = self.root / "run.log"
        path.write_text(log)
        result = check.audit(self.root)
        self.assertEqual([r["vertices"] for r in result["frames"]], [12, 12, 12])
        self.assertFalse(result["pixel_visibility_checked"])
        swapped = log.replace("ms=100", "ms=tmp").replace("ms=110", "ms=100").replace("ms=tmp", "ms=110")
        for bad in (log.replace("ms=100", "ms=101"), log.replace("events=11", "events=10"), swapped):
            path.write_text(bad)
            with self.assertRaises(ValueError):
                check.audit(self.root)


if __name__ == "__main__":
    unittest.main()
