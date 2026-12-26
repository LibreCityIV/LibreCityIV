"""Small synthetic CE snapshots. No external files or hardware required."""
import csv
import struct
import unittest

import port_draws as p


class DrawTest(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.regs = bytearray()
        self.emit(b"frame.begin")

    def emit(self, op, *args, hr=0):
        self.events.append(p.RECORD.pack(0, 3, 7, len(self.events)+1, hr, len(args), op,
                                         *args, *([0] * (16-len(args)))))

    def draw(self, vb=10, ib=20, start=0, size=3, value=0, depth=1):
        self.emit(p.DIP, 1, 4, 0, 0, size, start, 1)
        fields = {
            b"state.vb0": (vb, 0, 36, 1) + (0, 0, 0, 1) * 3,
            b"state.shader": (1, 448, 0xd7d68030, 0xc9880dc0,
                              2, 156, 0x7d770fca, 0x3b27af98, 3, ib, 1024, 101),
            b"state.rt01": (42, 1024, 1024, 114),
            b"state.depth": (depth,),
        }
        for op in sorted(p.REQUIRED):
            args = fields.get(op, ())
            self.emit(op, *args, *([0] * (16-len(args))))
        self.regs += struct.pack("<4I", len(self.regs)//p.BANK+1, 0, 0, value) + bytes(p.BANK-16)

    def bind(self, vb=11, ib=21, **kwargs):
        self.emit(b"dev_set_indices", 1, ib, ib)
        self.emit(b"dev_set_stream_source", 1, 0, vb, 0, 36, vb)
        self.draw(vb, ib, **kwargs)

    def result(self, lost=0):
        self.emit(b"frame.end", len(self.regs)//p.BANK, lost)
        return p.study(b"".join(self.events), self.regs, 7)

    def test_contiguous(self):
        self.draw()
        self.draw(start=3)
        self.draw(start=6, value=1)
        self.draw(start=9, value=1, depth=2)
        self.draw(start=0)
        c = self.result()
        self.assertEqual([c[k] for k in ("same_ib", "contiguous", "same_state",
                                         "same_regs", "uninterrupted")], [4, 3, 2, 1, 1])

    def test_query_and_overlap(self):
        self.draw()
        self.emit(b"query_get_data", 1, 0, 0, 0, hr=1)
        self.draw(start=3)
        for start in [0, 1, 3]:
            self.emit(b"set_shader_const_f", 0, start, 1, 2)
        self.bind()
        c = self.result()
        self.assertEqual((c["not_ready"], c["uninterrupted"], c["focus_pairs"]), (1, 0, 0))
        self.assertEqual((c["float_calls"], c["small_unambiguous"], c["same_small"]), (3, 1, 1))

    def test_ordered_reuse(self):
        for _ in range(2):
            self.draw()
            self.bind()
        self.emit(b"stage_lock", 1, 10, 0, 10, 0, 2, 0, hr=0x80000000)
        c = self.result()
        self.assertEqual((c["batches"], c["unique_batches"], c["repeat_savings"]), (2, 1, 1))
        self.assertEqual((c["vb_bytes"], c["ib_bytes"], c["unique_batch_bytes"]), (432, 24, 228))
        self.assertEqual((c["staged_tokens"], c["stage_failed"], c["stage_multi"]), (1, 1, 1))

    def test_capacity(self):
        self.draw(size=65533)
        self.bind()
        self.bind(12, 22)
        self.assertEqual(self.result()["packed_draws"], 2)

    def test_draw_limit(self):
        self.draw()
        for i in range(1, 66):
            self.bind(10+i, 200+i)
        c = self.result()
        self.assertEqual((c["packed_draws"], c["batches"]), (66, 2))

    def test_register_break(self):
        self.draw()
        self.bind(value=1)
        self.assertFalse(self.result()["focus_pairs"])

    def test_drop(self):
        self.draw()
        with self.assertRaisesRegex(ValueError, "incomplete capture"):
            self.result(lost=1)

    def test_aggregate_consistency(self):
        root = p.HERE.parent / "evidence"
        with (root / "post-frames.csv").open() as f:
            frames = [(r["run"], r["scene"], r["frame"], r["draws"]) for r in csv.DictReader(f)]
        with (root / "port-draws.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([(r["run"], r["scene"], r["frame"], r["draws"]) for r in rows], frames)
        for row in rows:
            c = {key: int(row[key]) for key in p.FIELDS}
            self.assertTrue(all(v >= 0 for v in c.values()))
            self.assertLessEqual(c["unique_batches"], c["batches"])
            self.assertLessEqual(c["unique_batch_bytes"], c["vb_bytes"] + c["ib_bytes"])
            self.assertLessEqual(c["repeat_savings"], c["packed_draws"] - c["batches"])
            self.assertLessEqual(c["packed_draws"] - c["batches"], c["focus_pairs"])
            self.assertLessEqual(c["focus_pairs"], c["geom_regs"])
            self.assertLessEqual(c["geom_regs"], c["changed_both"])
            self.assertLessEqual(c["changed_both"] + c["same_ib"], c["adjacent"])


if __name__ == "__main__":
    unittest.main()
