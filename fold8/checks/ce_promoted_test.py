"""Guards for paired CE probes. No game files or NDK needed."""
import csv
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import ce_promoted as probe
import ce_promoted_sizes as audit
from tools.lift.registers import RegisterPlan, skip_reason


class RegisterSelection(unittest.TestCase):
    def test_control_flow_does_not_make_fp_safe(self):
        body = [SimpleNamespace(mnemonic="mov")] * 15
        self.assertEqual(skip_reason(body), "short")
        for opcode in ("addss", "mulsd", "addpd", "mulps"):
            linear = body + [SimpleNamespace(mnemonic=opcode)]
            branch = linear + [SimpleNamespace(mnemonic="jne")]
            self.assertEqual(skip_reason(linear, experimental_fp=True), "fp")
            self.assertEqual(skip_reason(branch), "fp")
            self.assertIsNone(skip_reason(branch, experimental_fp=True))

    def test_partial_writes_share_full_registers(self):
        plan = RegisterPlan()
        lines = ["SET8H(c->eax, R8L(c->ecx));", "c->xmm[2].f32[0] = c->xmm[0].f32[0];",
                 "flags_sub(c, c->ecx, c->eax, 4);"]
        self.assertEqual(plan.instruction(lines, boundary=False),
                         ["SET8H(_r_eax, R8L(_r_ecx));", "_r_xmm2.f32[0] = _r_xmm0.f32[0];",
                          "flags_sub(c, _r_ecx, _r_eax, 4);"])
        self.assertEqual(plan.used, {"eax", "ecx", "xmm[0]", "xmm[2]"})
        init, save, load = plan.transfers()
        self.assertEqual(len(init), 5)
        self.assertIn("    c->xmm[2] = _r_xmm2;", save)
        self.assertIn("    _r_eax = c->eax;", load)

    def test_implicit_access_keeps_whole_instruction_on_cpu(self):
        plan = RegisterPlan()
        for line in ("rep_movs(c, 4);", "fn(a, c);", "op_cpuid(c);", "fn(c->xmm[i]);",
                     "if (c->zf) { dispatch(c, 1); return; }"):
            self.assertIsNone(plan.instruction(["c->eax = c->ecx;", line], boundary=False))
        self.assertFalse(plan.used)
        self.assertEqual(plan.barriers, 5)
        plan.instruction(["c->eax++;"], boundary=False)
        self.assertFalse(plan.worthwhile(29))
        self.assertTrue(plan.worthwhile(30))
        for _ in range(28):
            self.assertIsNone(plan.instruction(["/* int3 */"], boundary=True))
        self.assertFalse(plan.worthwhile(20000))

    def test_old_archive_transform_rejected(self):
        with tempfile.TemporaryDirectory() as work:
            lift = Path(work) / "lift"
            (lift / "chunks").mkdir(parents=True)
            (lift / "complete").write_text(probe.archive.ce.CE_SHA256)
            for name in ("lifted_registers.h", "lifted_sse.h"):
                (lift / "chunks/gta4_chunk_000.c").write_text(f'#include "{name}"')
                with self.assertRaisesRegex(ValueError, "promote-registers"):
                    probe.archive.build(lift, Path(work) / "out", 1, "2", local_registers=True)

    def test_wrapper_sizes_and_counts(self):
        a = dict(a=8, b=16, c=12)
        b = dict(a=12, b=12, c=12)
        self.assertEqual(audit.summarize("sample", a.keys(), a, b),
                         dict(group="sample", count=3, before=36, after=36, change_pct=0.0,
                              smaller=1, same=1, larger=1))


class Promoted(unittest.TestCase):
    def test_published_comparisons(self):
        def table(suffix):
            name = Path(__file__).resolve().parents[1] / "evidence" / f"ce-promoted{suffix}.csv"
            with name.open() as stream:
                return list(csv.DictReader(stream))

        base = table("")
        self.assertEqual([r["case"] for r in base], [tc["name"] for tc in probe.ce_cases.cases()])
        for suffix, changed in (("", 0), ("-fp", 17), ("-strict", 2)):
            rows = table(suffix)
            self.assertEqual(len(rows), len(base))
            for ref, row in zip(base, rows):
                for key in ("case", "va", "x86", "calls", "opt"):
                    self.assertEqual(ref[key], row[key])
                if suffix != "-strict":
                    self.assertEqual(ref["total_before"], row["total_before"])
                a, b = int(row["total_before"]), int(row["total_after"])
                self.assertEqual(float(row["change_pct"]), round(100*(b-a)/a, 2))
            extra = table(suffix + "-stress")
            self.assertEqual(len(extra), 80)
            self.assertEqual(sum(bool(r["changed"]) for r in extra), changed)
            for r in extra:
                if r["kind"] != "special":
                    self.assertFalse(r["before_x86"] or r["after_x86"] or r["changed"])
            if suffix == "-strict":
                continue
            all_rows, promoted, unchanged = table(suffix + "-sizes")
            self.assertEqual(int(all_rows["count"]), 47333)
            for key in ("count", "before", "after", "smaller", "same", "larger"):
                self.assertEqual(int(all_rows[key]), int(promoted[key]) + int(unchanged[key]))

    def test_only_unique_static_frames(self):
        with tempfile.TemporaryDirectory() as work, patch.object(probe, "REFERENCE", {"ABC"}):
            obj = Path(work) / "chunk.o"
            usage = obj.with_suffix(".su")
            line = "chunk.c:20:L_ABC\t48\tstatic\n"
            usage.write_text("chunk.c:1:other\t64\tstatic\n" + line)
            self.assertEqual(probe.frames([obj]), {"L_ABC": 48})
            for bad in ("", line + line, line.replace("static", "dynamic")):
                usage.write_text(bad)
                with self.assertRaises(ValueError):
                    probe.frames([obj])

    def test_write_must_fit_entirely(self):
        cpu = probe.ce_aot.CPU
        arena = probe.ce_aot.MEM + probe.ce_cases.DATA
        for end in (cpu + 0x120, arena + 0x100000, probe.ce_aot.SP):
            probe.verify_writes("ok", [(4, 0, [("w", end - 4, 4), ("r", end, 4)])])
            with self.assertRaisesRegex(ValueError, "outside compared memory"):
                probe.verify_writes("bad", [(4, 0, [("w", end - 3, 4)])])

    @patch.object(probe.ce_compare, "x86_calls", return_value=[])
    @patch.object(probe.ce_cases, "reference", return_value=dict(path=[], count=1))
    @patch.object(probe, "measure")
    def test_arm_pair_detects_hidden_differences(self, measure, reference, calls):
        control = (bytes(0x120), bytes(4096))
        for field, index in (("CPU", 0), ("guest stack", 1)):
            changed = list(control)
            changed[index] = changed[index][:-1] + b"\x01"
            measure.side_effect = [(dict(total=10), control), (dict(total=9), changed)]
            with self.assertRaisesRegex(ValueError, field + " differs"):
                probe.compare(None, None, None, "2")


if __name__ == "__main__":
    unittest.main()
