"""Synthetic shadow readback counters, no game or GPU required."""
import hashlib
import unittest

import shadow_gate


def source(edit=None, index=5, omit=None):
    rows = [",".join(shadow_gate.FIELDS)]
    for i in range(12):
        if i == omit:
            continue
        row = dict.fromkeys(shadow_gate.FIELDS, 0)
        row.update(frame=(7, 68, 109)[i//4], **{"pass": i%4+1}, draws=40, groups=4, saved=19,
                   read_ok=1, r32_nonempty_a=12+i, r32_nonempty_b=12+i, z24_nonempty_a=23+i,
                   z24_nonempty_b=23+i, stencil_diff=shadow_gate.PIXELS, match=1)
        if edit and i == index:
            row.update(edit)
        rows.append(",".join(map(str, row.values())))
    return ("\n".join(rows)+"\n").encode()


class ShadowGate(unittest.TestCase):
    def test_sparse_frames_and_stencil(self):
        data = source()
        result = shadow_gate.report(data, 3)
        self.assertTrue(result["match"])
        self.assertEqual(result["frames"], [7, 68, 109])
        self.assertEqual(result["passes"], 12)
        self.assertEqual(result["pixels_per_format"], 12*1024*1024)
        self.assertEqual(result["totals"]["saved"], 19*12)
        self.assertEqual(result["min_r32_nonempty"], 12)
        self.assertEqual(result["min_z24_nonempty"], 23)
        self.assertEqual(result["stencil_diff"], 12*1024*1024)
        self.assertEqual(result["csv_sha256"], hashlib.sha256(data).hexdigest())

    def test_reject_false_matches(self):
        for edit in (dict(read_ok=0), dict(match=0), dict(match=2), dict(r32_diff=1),
                     dict(z24_diff=1), dict(r32_invalid_a=1), dict(r32_invalid_b=1),
                     dict(r32_nonempty_a=0, r32_nonempty_b=0), dict(z24_nonempty_a=0, z24_nonempty_b=0),
                     dict(r32_nonempty_a=5), dict(z24_nonempty_b=5),
                     dict(r32_nonempty_a=1024**2, r32_nonempty_b=1024**2),
                     dict(z24_nonempty_a=1024**2+1, z24_nonempty_b=1024**2+1),
                     dict(stencil_diff=1024**2+1), dict(groups=0, saved=0), dict(saved=3),
                     dict(draws=22), dict(draws=65, groups=1, saved=64)):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                shadow_gate.report(source(edit))

    def test_reject_wrong_passes_and_frames(self):
        for bad in (source({"pass": 1}), source({"pass": 5}), source(dict(frame=0), 0),
                    source(dict(frame=7), 4), source(dict(frame=8)), source(omit=7), source(omit=11)):
            with self.assertRaises(ValueError):
                shadow_gate.report(bad)
        for count in (0, 2, 4):
            with self.assertRaises(ValueError):
                shadow_gate.report(source(), count)

    def test_reject_foreign_and_malformed_rows(self):
        valid = source()
        for bad in (b"# note\n"+valid, valid+b"\n", valid+b"junk\n", valid.replace(b"z24", b"depth"),
                    source(dict(draws=-1)), source(dict(saved="")), source(dict(draws=1<<32)),
                    valid.replace(b"7,1,40", b"7,1,40,0")):
            with self.assertRaises(ValueError):
                shadow_gate.report(bad)


if __name__ == "__main__":
    unittest.main()
