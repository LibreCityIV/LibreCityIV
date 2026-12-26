"""Small checks for the optional local-register archive path. No NDK or CE required."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import archive
import port_codegen as regs

LEAF = """void L_00123456(CPU * __restrict c)
{
    c->eax = c->ecx;
    c->xmm[1].f32[0] = c->xmm[0].f32[0];
    c->esp += 4; return;
}"""
PIN = hashlib.sha256(LEAF.encode()).hexdigest()


class RegisterLeaves(unittest.TestCase):
    def test_reweighted_chunks(self):
        with tempfile.TemporaryDirectory() as work, patch.object(regs, "LEAVES", {"00123456": PIN}):
            a, b = [Path(work) / f"gta4_chunk_{i:03}.c" for i in (10, 216)]
            a.write_text("")
            b.write_text(LEAF)
            self.assertEqual(regs.locate_leaves([a, b]), {"00123456": b})
            with self.assertRaisesRegex(ValueError, "missing"):
                regs.locate_leaves([a])
            a.write_text(LEAF)
            with self.assertRaisesRegex(ValueError, "duplicate"):
                regs.locate_leaves([a, b])

    def test_exact_definition(self):
        src = "/* prefix */\n" + LEAF + "\n/* suffix */"
        updated, base, local = regs.replace_leaf(src, "00123456", PIN)
        self.assertEqual(base, LEAF)
        self.assertEqual(updated, src.replace(LEAF, local))
        self.assertIn("reg_eax = reg_ecx;", local)
        self.assertIn("reg_xmm1.f32[0] = reg_xmm0.f32[0];", local)
        self.assertTrue(local.endswith("c->esp = reg_esp;\n    return;\n}"))

    def test_missing_duplicate_or_changed_definition(self):
        for src in ("", LEAF + "\n" + LEAF, LEAF.replace("ecx", "edx")):
            with self.subTest(src=src), self.assertRaises(ValueError):
                regs.replace_leaf(src, "00123456", PIN)

    def test_no_side_exit_or_observation(self):
        for code in ("return;", "other();", "L_00000000(c);", "c->zf = 0;", "goto label;",
                     "c->xmm[8] = c->xmm[0];", "atomic_xchg32(0, 0);",
                     "c->eax++;", "c->esp = 0;", "c->eax = c->ecx; c->esp += 4;"):
            with self.subTest(code=code), self.assertRaises(ValueError):
                regs.local_body(code + " c->esp += 4; return;")

    def test_exact_load_store_shapes(self):
        body = """c->eax = (uint32_t)(rd32((c->esp + 0x00000004u)));
            sse_load_ss(&c->xmm[1], rdss((c->eax)));
            wrss((c->edx + 0x0000000Cu), c->xmm[1].f32[0]);
            c->esp += 16; return;"""
        transformed = regs.local_body(body)
        self.assertIn("sse_load_ss(&reg_xmm1, rdss((reg_eax)));", transformed)
        self.assertIn("wrss((reg_edx + 0x0000000Cu), reg_xmm1.f32[0]);", transformed)
        for bad in (body.replace("16;", "12;"), body.replace("16;", "reg_eax;"),
                    body.replace("f32[0]", "f32[4]")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                regs.local_body(bad)

    def test_nan_sensitive_math_stays_on_original_path(self):
        self.assertNotIn("01627500", regs.LEAVES)
        with self.assertRaisesRegex(ValueError, "only moves"):
            regs.local_body("/* 1234ABCD: mulss xmm0, xmm0 */ c->esp += 4; return;")
        for operation in ("*", "+", "-", "/"):
            for arg in ("c->xmm[0].f32[0]", "(c->xmm[0].f32[0])", "rdss((c->ecx))"):
                expr = f"c->xmm[0].f32[0] = {arg} {operation} rdss((c->esp));"
                with self.subTest(expr=expr), self.assertRaisesRegex(ValueError, "arithmetic"):
                    regs.local_body(expr + " /* 1234ABCD: movss xmm0, xmm0 */ c->esp += 4; return;")

    def test_archive_modes(self):
        with self.assertRaisesRegex(ValueError, "requires --local-registers"):
            archive.build(None, None, 1, "1", reuse=Path("control"))
        with self.assertRaisesRegex(ValueError, "-O1"):
            archive.build(None, None, 1, "3", local_registers=True)

    def test_cache_key_and_object_validation(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            cc, header, src, obj = [folder / x for x in ("clang", "cpu.h", "sample.c", "part.o")]
            for file in (cc, header, src, obj):
                file.write_bytes(b"fixture")
            dep = f'unit: "{src}" \\\n "{header}"\n'
            with patch.object(archive.subprocess, "check_output", return_value=dep):
                initial = archive.build_key(cc, ["-O1"], [src], 1)
                self.assertNotEqual(initial, archive.build_key(cc, ["-O2"], [src], 1))
                for file in (cc, header, src):
                    file.write_bytes(b"changed")
                    self.assertNotEqual(initial, archive.build_key(cc, ["-O1"], [src], 1))
                    file.write_bytes(b"fixture")
            objects = {obj.name: archive.digest(obj)}
            archive.verify_object(obj, objects)
            obj.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "object changed"):
                archive.verify_object(obj, objects)
