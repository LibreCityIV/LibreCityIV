"""Reconcile public CE results without the PE, NDK, Capstone or Unicorn."""
import csv
from pathlib import Path
import tempfile
import unittest

import ce_geometry
import ce_precise
import ce_sse_reference


def rows(name):
    with (Path(__file__).resolve().parents[1] / "evidence" / (name + ".csv")).open() as stream:
        return list(csv.DictReader(stream))


class Precise(unittest.TestCase):
    def test_control_headers(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            (folder / "gta4_chunk_000.c").write_text('#include "lifted_sse.h"')
            for mode in ("baseline", "precise"):
                with self.assertRaisesRegex(ValueError, "unexpected headers"):
                    ce_precise.check_mode(folder, mode)
            for mode, other in (("precise", "precise_ordered"), ("precise_ordered", "precise"),
                                ("precise_ordered", "precise_chain"), ("precise_chain", "precise_ordered")):
                header = ce_precise.lift_inputs.chunk_header(mode.replace("_", "-"), True)
                (folder / "gta4_chunk_000.c").write_text(header + "\n")
                with self.assertRaisesRegex(ValueError, "unexpected headers"):
                    ce_precise.check_mode(folder, other)

    def test_sse_boundaries(self):
        for size in (32, 64):
            inf, quiet = ((0x7f800000, 1 << 22) if size == 32 else (0x7ff0000000000000, 1 << 51))
            sign = 1 << (size - 1)
            indefinite = sign | inf | quiet
            for op in ("add", "sub", "mul", "div"):
                self.assertEqual(ce_sse_reference.special(op, size, inf + 1, indefinite + 7),
                                 inf | quiet | 1)
                self.assertEqual(ce_sse_reference.special(op, size, indefinite + 7, inf + 1),
                                 indefinite + 7)
                self.assertIsNone(ce_sse_reference.special(op, size, 1, 1))
            for op, a, b in (("sub", inf, inf), ("add", sign | inf, inf),
                             ("mul", inf, sign), ("div", 0, sign), ("div", inf, sign | inf)):
                self.assertEqual(ce_sse_reference.special(op, size, a, b), indefinite)

    def test_sse_comparisons(self):
        checks = rows("ce-precise-stress")
        self.assertEqual(len(checks), 80)
        for old, new in zip(rows("ce-promoted-stress"), checks, strict=True):
            for key in ("case", "kind", "trial"):
                self.assertEqual(old[key], new[key])
            self.assertEqual(new["old_unicorn"], old["before_x86"])
            self.assertFalse(new["ordered_intel"] or new["precise_intel"] or new["ordered_precise"])
        self.assertEqual(sum(bool(r["old_intel"]) for r in checks), 21)
        self.assertEqual(sum(bool(r["unicorn_intel"]) for r in checks), 17)
        self.assertEqual(sum(int(r["corrected_ops"]) for r in checks), 106)

    def test_paths_and_sizes(self):
        for ref, row in zip(rows("ce-promoted"), rows("ce-precise"), strict=True):
            for key in ("case", "va", "x86", "calls", "opt", "total_before", "state_before"):
                self.assertEqual(ref[key], row[key])
            a, b = int(row["total_before"]), int(row["total_after"])
            self.assertGreater(int(row["total_ordered"]), 0)
            self.assertEqual(float(row["change_pct"]), round(100*(b-a)/a, 2))
        dispatch, promoted, unchanged, ordered, precise = rows("ce-precise-sizes")
        for key in ("before", "after", "count", "smaller", "same", "larger"):
            self.assertEqual(int(dispatch[key]), int(promoted[key]) + int(unchanged[key]))
        self.assertEqual(ordered["before"], precise["before"])
        self.assertEqual(ordered["after"], dispatch["before"])
        self.assertEqual(precise["after"], dispatch["after"])
        for row in (ordered, precise):
            self.assertEqual(sum(int(row[k]) for k in ("smaller", "same", "larger")), 47333)

    def test_geometry(self):
        cases = rows("ce-precise-geometry")
        for row in cases:
            self.assertFalse(row["changed"] or row["base_x86"] or row["candidate_x86"])
            for key in ("x86", "unpack", "index", "support"):
                if row[key]:
                    row[key] = int(row[key])
        ce_geometry.check_observations(cases)
        # Renaming the old cases without applying the masks must also fail.
        old = {r["case"]: r for r in cases}
        stale = [dict(old.get(c["name"].removeprefix("init_"), {}), case=c["name"])
                 for c in ce_geometry.initialized_cases({})]
        with self.assertRaisesRegex(ValueError, "initialized support"):
            ce_geometry.check_initialized(stale)
        next(r for r in cases if r["case"] == "tie")["index"] = 1
        with self.assertRaisesRegex(ValueError, "equal projection"):
            ce_geometry.check_observations(cases)

    def test_repeated_vertex_read(self):
        mismatches = []
        for (_, kind, trial), r in zip(ce_geometry.decode_inputs(), rows("ce-precise-decode"), strict=True):
            self.assertEqual((kind, str(trial)), (r["kind"], r["trial"]))
            self.assertFalse(r["ordered_intel"] or r["precise_intel"] or r["ordered_precise"])
            if r["old_intel"]:
                mismatches.append((kind, trial, r["old_intel"]))
        self.assertEqual(mismatches, [("object", -32, "xmm")])


if __name__ == "__main__":
    unittest.main()
