"""Synthetic v1 draw states and cross-checks of the portable scene summary."""
import csv
from itertools import groupby
from pathlib import Path
import tempfile
import unittest

import frame_diff as fd
from frame_diff_test import pack
import scene_passes as sp


class ScenePasses(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.frame = Path(tmp.name) / "7.bin"
        self.records = [pack(1, "frame.begin", (1,))]
        self.count = 0

    def emit(self, op, args, **kw):
        self.records.append(pack(len(self.records)+1, op, args, **kw))

    def draw(self, target=80, *, depth=False, clear=False, blend=0, right=1024, error=0):
        if clear:
            self.emit("dev_clear", (1, 0, 0, 2, 0, 0, 0))
        self.count += 1
        self.emit("dev_draw_primitive", (1, 5, 0, 2))
        states = {
            "state.rt01": (target, 1024, 1024, 114, 0, 0, 15),
            "state.depth": (90, 1024, 1024, sp.INTZ, 0, 0, 1, 1) if depth else (),
            "state.viewport": (0, 0, 1024, 1024, 0, 0, 1, 0, 0, right, 1024, blend),
        }
        for key in fd.GROUPS[:8]:
            args = states.get(key, ())
            self.emit(key, args + (0,) * (16-len(args)), hr=error if key == "state.depth" else 0)

    def rows(self, dropped=0):
        self.frame.write_bytes(b"".join(self.records + [
            pack(len(self.records)+1, "frame.end", (self.count, dropped))]))
        return sp.analyze(fd.read(self.frame))

    def test_reused_targets_and_state_counts(self):
        self.draw()
        self.draw(depth=True, clear=True)
        self.draw(depth=True)
        self.draw(81)
        for _ in range(3):
            self.draw(depth=True, clear=True)
        self.draw()
        self.draw(blend=1)
        self.draw(right=512)
        rows = self.rows()
        self.assertEqual([r["phase"] for r in rows],
                         ["before", "c1", "between", "c2", "c3", "c4", "after"])
        self.assertEqual(rows[1]["z_writes"], 2)
        self.assertEqual([rows[-1][k] for k in ("first", "draws", "triangles", "blend",
                                               "full_view_2tri", "color_2tri_no_z_blend")],
                         [8, 3, 6, 1, 2, 1])

    def test_uncertain_boundaries(self):
        self.draw(clear=True)  # R32F without INTZ
        self.assertEqual(self.rows()[0]["phase"], "no_cascades")
        for i in range(5):
            self.draw(100+i, depth=True, clear=i != 2)
            self.assertEqual({r["phase"] for r in self.rows()}, {"ambiguous"})

    def test_partial_or_foreign_clear(self):
        full, partial, foreign = (1, 0, 0, 2, 0, 0, 0), (1, 1, 64, 2, 0, 0, 0), (2, 0, 0, 2, 0, 0, 0)
        for third, phases in ((full, ["c1", "c2", "c3", "c4"]),
                              (partial, ["ambiguous"] * 4), (foreign, ["ambiguous"] * 4)):
            with self.subTest(third=third):
                self.records, self.count = self.records[:1], 0
                for i in range(4):
                    self.emit("dev_clear", third if i == 2 else full)
                    self.draw(100+i, depth=True)
                self.assertEqual([r["phase"] for r in self.rows()], phases)

    def test_invalid_frame(self):
        self.draw(error=0x80000000)
        with self.assertRaisesRegex(ValueError, "unreliable state"):
            self.rows()
        with self.assertRaisesRegex(ValueError, "partial frame"):
            self.rows(dropped=1)

    def test_reference(self):
        with (sp.EVIDENCE / "post-frames.csv").open() as stream:
            expected = list(csv.DictReader(stream))
        with (sp.EVIDENCE / "scene-passes.csv").open() as stream:
            reader = csv.DictReader(stream)
            self.assertEqual(reader.fieldnames, sp.FIELDS)
            frames = [(k, list(v)) for k, v in groupby(reader, key=lambda r: r["frame"])]
        self.assertEqual([k for k, _ in frames], [r["frame"] for r in expected])
        for source, (_, rows) in zip(expected, frames):
            n = 1
            for i, row in enumerate(rows, 1):
                self.assertEqual((row["run"], row["scene"]), (source["run"], source["scene"]))
                self.assertEqual((int(row["pass"]), int(row["first"])), (i, n))
                n += int(row["draws"])
            self.assertEqual(n-1, int(source["draws"]))
            tone, = (r for r in rows if r["first"] == source["tone_draw"])
            self.assertEqual((tone["draws"], tone["color_2tri_no_z_blend"]), ("1", "1"))
            if source["scene"] == "flat":
                self.assertEqual({r["phase"] for r in rows}, {"no_cascades"})
            else:
                self.assertEqual([r["phase"] for r in rows if r["phase"].startswith("c")],
                                 ["c1", "c2", "c3", "c4"])
                after = [r for r in rows if r["phase"] == "after"]
                largest = max(after, key=lambda r: int(r["draws"]))
                self.assertEqual(largest["rt_formats"], "35+35+35+111")
                self.assertEqual(largest["indexed"], largest["draws"])

    def test_admission_evidence(self):
        counts = {}
        with (sp.EVIDENCE / "scene-passes.csv").open() as stream:
            for r in csv.DictReader(stream):
                if r["phase"] in ("c1", "c2", "c3", "c4"):
                    key = (r["run"], r["frame"])
                    counts[key] = counts.get(key, 0) + int(r["indexed"])
        self.assertEqual(len(counts), 4)
        with (sp.EVIDENCE / "shadow-first.csv").open() as first, \
                (sp.EVIDENCE / "shadow-admission.csv").open() as second:
            original, final = list(csv.DictReader(first)), list(csv.DictReader(second))
        for rows in (original, final):
            self.assertEqual([(r["run"], r["frame"]) for r in rows], list(counts))
            for r in rows:
                self.assertEqual(int(r["indexed"]), counts[r["run"], r["frame"]])
                self.assertTrue(0 < int(r["admitted"]) < int(r["indexed"]))
                for tag in ("old", "new"):
                    self.assertEqual(int(r[f"extra_{tag}"]), 15 * int(r[f"freq_{tag}"]))
                self.assertEqual(int(r["state_old"]), 11 * int(r["freq_old"]))
                self.assertEqual(int(r["state_new"]), 11 * 4)
        for a, b in zip(original, final):
            self.assertEqual(a["admitted"], b["admitted"])
            for k in a:
                if k.endswith("_old"):
                    self.assertEqual(a[k], b[k])
                    self.assertGreater(int(b[k]), int(b[k.replace("_old", "_new")]))
            self.assertGreater(int(a["extra_new"]), int(a["extra_old"]))


if __name__ == "__main__":
    unittest.main()
