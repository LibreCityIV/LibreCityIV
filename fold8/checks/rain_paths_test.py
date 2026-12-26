"""Small invented FoldInputs frames. Never use texture identity outside one lifetime."""
import unittest

import frame_diff as fd
import rain_paths as rp


def trace(*, ambiguous=False, recycled=False, parent=41, bound=18, wet=True, write=True,
          water=18, render=12, another_thread=False):
    events = []

    def op(name, *args, tid=1):
        events.append(fd.Event(0, tid, 1, len(events)+1, name, 0, args))

    def shader(token, key):
        return token, key[0], key[1] & 0xffffffff, key[1] >> 32

    def draw(pair, *, z=0, value=0, vt=(0, 0)):
        op("dev_draw_primitive", 7, 4, 0, 2)
        op("state.rt01", *(20, 128, 128, 116, 0, 0, 15, 1, 21, 128, 128, 116, 0, 0, 15, 1))
        op("state.rt23", *([0]*16))
        op("state.depth", z, 128, 128, rp.INTZ, 0, 0, 1, int(write), *([0]*8))
        op("state.test", *([0]*16))
        op("state.viewport", *([0]*16))
        op("state.shader", *shader(1, pair[0]), *shader(2, pair[1]), 3, 0, 0, 0, *vt, 0, 0)
        op("state.tex", 11, 12, value, *([0]*13))
        op("state.vb0", *([0]*16))

    op("frame.begin", 1)
    op("register", 31, 8, 3, 128, 128, 0, rp.INTZ, 2, 0, 41)
    op("tex_get_surface_level", parent, 0, 31)
    op("dev_set_depth_stencil_surface", 7, 31, 8)
    # A wrapper can be released while its original depth attachment stays bound.
    op("retire", 31, 8, 3)
    draw(((1, 2), (3, 4)), z=8)
    if recycled:
        op("retire", 41, 18, 2)
    op("dev_set_texture", 7, 2, 41, bound, tid=2 if another_thread else 1)
    if wet:
        draw(rp.UPDATE, value=18)
        if ambiguous:
            draw(rp.UPDATE, value=18)
    op("dev_set_texture", 7, 257, 41, water)
    draw((rp.WATER, (5, 6)), vt=(18, 0))
    if wet:
        draw(rp.RENDER, vt=(11, render))
    op("frame.end", sum(e.op in fd.DRAW for e in events), 0)
    return events


class RainPathsTest(unittest.TestCase):
    def test_chain(self):
        row = rp.inspect(trace())
        self.assertEqual(row["status"], "linked")
        self.assertEqual(row["water_same_map"], 1)
        self.assertEqual(row["map_depth_writes_enabled"], 1)
        self.assertEqual(rp.inspect(trace(wet=False))["status"], "no-pair")

    def test_missing_evidence(self):
        for kwargs in (dict(ambiguous=True), dict(parent=27), dict(bound=19), dict(water=19),
                       dict(render=13), dict(recycled=True), dict(write=False)):
            with self.subTest(kwargs=kwargs):
                self.assertEqual(rp.inspect(trace(**kwargs))["status"], "unresolved")

    def test_unreliable_frame(self):
        with self.assertRaisesRegex(ValueError, "ambiguous binding"):
            rp.inspect(trace(another_thread=True))
        events = trace()
        events[-1] = events[-1]._replace(hr=1)
        with self.assertRaisesRegex(ValueError, "failed Present"):
            rp.inspect(events)


if __name__ == "__main__":
    unittest.main()
