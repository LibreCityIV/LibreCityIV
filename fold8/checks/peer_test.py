"""Public synthetic fixtures for the pass analysis, without game files or NumPy."""
import csv
import unittest

import peer_inputs as p


class InputsTest(unittest.TestCase):
    def records(self, extra=None, mask=5):
        records = []

        def emit(op, *args):
            records.append(p.RECORD.pack(0, 3, 10, len(records)+1, 0, len(args), op,
                                         *args, *([0] * (16-len(args)))))

        def state(name, *args):
            emit(b"state." + name, *args, *([0] * (16-len(args))))

        for i in range(3):
            if not i:
                emit(b"frame.begin")
            if i == 1 and extra:
                emit(extra)
            emit(b"dev_draw_primitive", 1, 4, 0, 2)
            state(b"rt01", 11 if i == 1 else 42, 2040, 1540, 35, 0, 0, mask)
            state(b"rt23", 11 if i == 0 else 0, *([0]*7), 12 if i == 0 else 0)
            state(b"depth", *([0]*6), 1, 0, 5)
            state(b"viewport", *([0]*11), 1, 5, 6, 1)
            key = 0x05080a0dc2bf80b3 if i == 2 else 0xfc0a086eb7aa5ee6
            state(b"shader", *([0]*5), 1356, key & 0xffffffff, key >> 32)
        emit(b"frame.end", 3, 0)
        return b"".join(records)

    def test_write_then_rebind(self):
        r = p.inspect(self.records(), 10, 3, 1, 3, (11, 12))
        self.assertEqual((r["first"], r["last"], r["intervening"], r["rt0_runs"]), (2, 2, 1, 3))

    def test_mask_zero(self):
        r = p.inspect(self.records(mask=0), 10, 3, 1, 3, (11, 12))
        self.assertEqual(r["intervening"], 0)

    def test_reject_ambiguous_evidence(self):
        for data in (self.records(extra=b"dev_clear"), self.records(mask=15), self.records()[:-p.RECORD.size]):
            with self.assertRaises(ValueError):
                p.inspect(data, 10, 3, 1, 3, (11, 12))

    def test_aggregate(self):
        folder = p.HERE.parent / "evidence"
        with (folder / "post-frames.csv").open() as f:
            frames = [(r["run"], r["scene"], r["frame"], r["tone_draw"]) for r in csv.DictReader(f)]
        with (folder / "peer-inputs.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([(r["run"], r["scene"], r["frame"], r["tone"]) for r in rows], frames)
        for row in rows:
            a = {k: int(row[k]) for k in p.FIELDS if k != "evidence_sha256"}
            self.assertRegex(row["evidence_sha256"], r"^[0-9a-f]{64}$")
            self.assertEqual(a["intervening"], a["ps1356"] + a["ps1612"])
            self.assertEqual(a["changed"], a["overlap"] + a["only_native"])
            self.assertEqual(a["win_changed"], a["overlap"] + a["only_win"])
            self.assertEqual(a["union"], a["changed"] + a["only_win"])
            if a["intervening"]:
                self.assertTrue(a["mrt"] < a["first"] <= a["last"] < a["tone"])


if __name__ == "__main__":
    unittest.main()
