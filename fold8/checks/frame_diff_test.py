"""Synthetic Fold8 v1 traces only. No APK, device or game inputs."""
import contextlib
import io
import json
from pathlib import Path
import re
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

import frame_diff as fd


def pack(i, op, args=(), frame=7, tid=1, hr=0, argc=None):
    return struct.pack("<QQIIII48s16I", 3 * frame + i, tid, frame, i, hr,
                       len(args) if argc is None else argc, op.encode(),
                       *args, *([0] * (16 - len(args))))


def trace(frame=7, offset=0, z=4, fnv=55, alias=True, texture=200, extra=False, dropped=0, hr=0):
    records = []

    def emit(op, *args, thread=1, result=0):
        records.append(pack(len(records) + 1, op, args, frame, thread + offset, result))

    emit("frame.begin", 1)
    emit("dev_set_texture", 10 + offset, 0, 100 + offset, 200 + offset)
    if extra:
        emit("dev_set_render_state", 10 + offset, 7, 1)
    for n in range(2):
        emit("dev_draw_primitive_up", 10 + offset, 4, 12, 340 + offset, 32)
        emit("state.rt01", 20 + offset + n, 128, 128, 21, 0, 0, 15, 1, *([0] * 8))
        emit("input.axis", 1, 90, thread=2)
        emit("state.rt23", *([0] * 16))
        emit("state.depth", 40 + offset, 128, 128, 75, 0, 0, 1, 1, z if n else 4, *([0] * 7))
        emit("state.test", *([0] * 16))
        emit("state.viewport", *([0] * 16))
        emit("state.shader", 78 + offset, 12, 44, 99, 79 + offset, 16, fnv, 88, *([0] * 8))
        emit("state.tex", texture + offset, texture + offset + int(not alias), *([0] * 14))
        emit("state.vb0", *([0] * 16))
        if n:
            emit("state.vb8", 42 + offset, 0, 8, 1, *([0] * 12))
    emit("dev_present", 10 + offset, 0, 0, 0, 0, frame, result=hr)
    emit("frame.end", 2, dropped, result=hr)
    return b"".join(records)


class FrameTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.a, self.b = (Path(tmp.name, f"{x}.bin") for x in (7, 8))
        self.a.write_bytes(trace())

    def run_cli(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), patch.object(sys, "argv", ["frame_diff.py", *map(str, args)]):
            code = fd.main()
        return code, buf.getvalue()

    def test_api_names(self):
        text = (fd.BRIDGE / "dxvk_backend.cpp").read_text()
        ops = re.findall(r"FOLD8_OP\((\w+), (\w+)\)", text)
        self.assertTrue(ops)
        self.assertFalse({op for _, op in ops} - fd.FIELDS.keys())
        self.assertEqual(fd.BIND, {op for mode, op in ops if mode.startswith("Bind")})
        self.assertEqual(fd.DRAW, {op for mode, op in ops if mode == "Draw"})
        self.assertTrue(all(len(fields) == 16 for fields in fd.STATES.values()))

    def test_id_renaming_and_input_interleaving(self):
        self.b.write_bytes(trace(frame=111, offset=893))
        code, result = self.run_cli(self.a, self.b)
        self.assertEqual(code, 0)
        self.assertIn("draws=2 passes=2", result)
        self.assertIn("draws equal", result)
        self.assertIn("input equal", result)
        self.assertIn("command equal", result)

    def test_first_command_and_first_changed_draw_are_independent(self):
        self.b.write_bytes(trace(extra=True, z=8))
        code, result = self.run_cli(self.a, self.b)
        self.assertEqual(code, 1)
        self.assertIn("command=2", result)
        self.assertIn("draw=2 pass=2/2", result)
        self.assertIn("state.depth zFunc=4→8", result)
        self.b.write_bytes(trace(extra=True))
        self.assertIn("draws equal", self.run_cli(self.a, self.b)[1])

    def test_draw_arguments_do_not_hide_a_later_state_change(self):
        buf = trace(z=8)
        self.b.write_bytes(buf[:288] + pack(3, "dev_draw_primitive_up", (10, 4, 15, 340, 32)) + buf[432:])
        _, result = self.run_cli(self.a, self.b)
        self.assertIn("draw=1 pass=1/1", result)
        self.assertIn("prim_count=12→15", result)
        self.assertIn("draw=2 pass=2/2", result)
        self.assertIn("state.depth zFunc=4→8", result)

    def test_signature_aliases_and_present(self):
        for params, field in ((dict(fnv=56), "state.shader ps.fnvLo=55→56"),
                              (dict(alias=False), "state.tex psTex1.id="),
                              (dict(texture=210), "state.tex psTex0.id="),
                              (dict(hr=0x8876086c), "present hr=0x00000000→0x8876086c")):
            with self.subTest(params=params):
                self.b.write_bytes(trace(**params))
                code, result = self.run_cli(self.a, self.b)
                self.assertEqual(code, 1)
                self.assertIn(field, result)

    def test_new_lifetime_can_reuse_ids(self):
        labels = fd.Normalizer()
        def bind(va, native):
            return labels.fields(fd.Event(0, 0, 1, 1, "register", 0, (va, native, *([0] * 8))))
        self.assertEqual(bind(4, 5)["native.id"], "N1")
        self.assertEqual(bind(4, 5)["native.id"], "N2")

    def test_jsonl(self):
        code, result = self.run_cli(self.a, "--jsonl")
        self.assertEqual(code, 0)
        rows = [json.loads(line) for line in result.splitlines()]
        self.assertEqual(len(rows) * 144, self.a.stat().st_size)
        self.assertEqual(rows[1]["args"]["native.id"], "N1")
        self.assertEqual(rows[2]["args"]["data_va"], 1)
        self.assertEqual(rows[-1]["args"]["draws"], 2)

    def test_missing_device_and_failed_draw(self):
        hr = 0x8876086c
        self.b.write_bytes(pack(1, "frame.begin", (1,)) +
                           pack(2, "dev_draw_primitive", (1, 4, 0, 10), hr=hr) +
                           pack(3, "state.missing", hr=hr) + pack(4, "frame.end", (1, 0)))
        self.assertIn("failed=2", self.run_cli(self.b)[1])

    def test_corrupt_and_partial(self):
        valid = self.a.read_bytes()
        for bad in (b"", valid[:-1], valid[:-144], valid[144:], trace(dropped=3),
                    pack(1, "frame.begin", (1,), argc=17) + valid[144:],
                    pack(1, "frame.begin", (2,)) + valid[144:],
                    pack(1, "frame.begin", (1,), frame=9) + valid[144:],
                    valid[:144] + pack(2, "x" * 48) + valid[288:],
                    valid[:432] + pack(4, "state.rt01", [0] * 16, tid=2) + valid[576:],
                    valid[:-144] + pack(len(valid) // 144, "frame.end", (1, 0))):
            self.b.write_bytes(bad)
            with self.assertRaises(ValueError):
                list(fd.draws(fd.read(self.b)))
        with self.assertRaisesRegex(ValueError, "unfinished"):
            fd.read(self.b.with_suffix(".bin.part"))


if __name__ == "__main__":
    unittest.main()
