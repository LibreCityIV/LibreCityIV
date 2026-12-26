"""Synthetic RGXA tables, Fold8 draws and register records only."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import struct
import tempfile
import unittest

import frame_diff
from frame_diff_test import pack, trace
import visual_shaders as shaders


VS = struct.pack("<III", 0xfffe0300, 0, 0xffff)
PS = struct.pack("<III", 0xffff0300, 0, 0xffff)
VS_WORDS = (78, 12, 0x9b2742d9, 0x5e1d530b)
PS_WORDS = (79, 12, 0x52ad0290, 0xe357f812)


def rgxa(vs, ps):
    data = b"rgxa"
    for shaders in (vs, ps):
        data += bytes([len(shaders)])
        for code in shaders:
            data += struct.pack("<BHH", 0, len(code), len(code)) + code
    return data


def frame(vs=VS_WORDS, ps=PS_WORDS, failure=None):
    rows = []
    for _, tid, number, seq, hr, size, name, *args in frame_diff.RECORD.iter_unpack(trace()):
        op = name.rstrip(b"\0").decode()
        if op == "state.shader":
            args[:8] = vs + ps
            args[12:] = [55, 0, 0, 0]
        if op == "state.tex":
            args[2], args[12] = 60, 90
        if op == "state.viewport":
            args[11:15] = [1, 5, 6, 1]
        if op == failure:
            hr = 0x80004005
        rows.append(pack(seq, op, args[:size], number, tid, hr))
    return b"".join(rows)


def registers(draw, vs_hr=0, ps_hr=0):
    data = bytearray(12 + 16 * (256 + 224))
    struct.pack_into("<III", data, 0, draw, vs_hr, ps_hr)
    struct.pack_into("<4f", data, 12 + 16 * 227, draw, 2, 3, 4)
    struct.pack_into("<4f", data, 12 + 16 * (256 + 209), -1, 2, 3, 0.25)
    return data


class VisualShadersTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.fxc = self.folder / "gta_rmptfx_litsprite.fxc"
        self.fxc.write_bytes(rgxa([VS], [PS]))
        self.frame = self.folder / "7.bin"
        self.frame.write_bytes(frame())
        self.regs = self.frame.with_suffix(".regs")

    def cli(self, *args):
        out = StringIO()
        with redirect_stdout(out):
            shaders.main(["--fxc", str(self.folder), *map(str, args)])
        self.assertNotIn(str(self.folder), out.getvalue())
        return json.loads(out.getvalue())

    def test_index_only_and_bounds(self):
        self.assertEqual(shaders.fnv64(b"hello"), 0xa430d84680aabd0b)
        nested = VS[:4] + PS + VS[-4:]
        self.fxc.write_bytes(rgxa([nested], [b""]) + VS)
        report = self.cli()
        self.assertEqual([(s["stage"], s["bytes"]) for s in report["shaders"]], [("vs", 20)])
        valid = rgxa([VS], [PS])
        for bad in (valid[1:], valid[:-1], valid[:6] + b"\0" + valid[7:],
                    rgxa([PS], []), valid[:-4] + bytes(4), rgxa([VS[:-1]], []),
                    b"rgxa\1\1" + struct.pack("<HHB", 2, 1, 1) + b"x"):
            self.fxc.write_bytes(bad)
            with self.assertRaises(ValueError):
                shaders.index(self.folder)

    def test_match_states_and_registers(self):
        self.regs.write_bytes(registers(1) + registers(2))
        report = self.cli("--frame", self.frame, "--regs", self.regs)
        self.assertEqual(report["frame"], 7)
        self.assertEqual(report["family_draws"][self.fxc.stem], {"vs+ps": 2})
        a, b = report["draws"]
        self.assertEqual([a["draw"], b["draw"]], [1, 2])
        self.assertEqual(a["vs"]["fnv64"], "5e1d530b9b2742d9")
        self.assertEqual(a["ps"]["fnv64"], "e357f81252ad0290")
        self.assertEqual(a["ps"]["candidates"], [dict(file=self.fxc.name, offset=28, slot=0)])
        self.assertEqual((a["vs"]["textures"][0], a["ps"]["textures"][2],
                          a["ps"]["textures"][12]), (55, 60, 90))
        self.assertEqual(a["depth"]["zFunc"], 4)
        self.assertEqual(a["blend"], dict(blendEnable=1, srcBlend=5, dstBlend=6, blendOp=1))
        self.assertEqual(b["vs_c227"], [2, 2, 3, 4])
        self.assertEqual(a["ps_c209"], [-1, 2, 3, 0.25])

    def test_duplicates_in_one_or_more_files(self):
        self.fxc.write_bytes(rgxa([VS], [PS, PS]))
        other = self.folder / "gpuptfx_update.FXC"
        other.write_bytes(rgxa([], [PS]))
        report = self.cli("--frame", self.frame)
        self.assertEqual(report["counts"]["ps"], {"ambiguous": 2})
        self.assertEqual(report["family_draws"][other.stem], {"ps": 2})
        self.assertEqual(report["draws"][0]["ps"]["candidates"],
                         [dict(file=other.name, offset=11, slot=0),
                          dict(file=self.fxc.name, offset=28, slot=0),
                          dict(file=self.fxc.name, offset=45, slot=1)])

    def test_stage_length_and_full_hash_are_required(self):
        for ps in (VS_WORDS, (79, 16, *PS_WORDS[2:]), (*PS_WORDS[:3], 0)):
            self.frame.write_bytes(frame(vs=(0, 0, 0, 0), ps=ps))
            row = shaders.report(self.fxc, self.frame)["draws"][0]
            self.assertEqual(row["vs"]["status"], "unbound")
            self.assertEqual(row["ps"]["status"], "unmatched")
            self.assertEqual(row["ps"]["candidates"], [])

    def test_failed_or_partial_frame_never_prints_rows(self):
        for blob in (frame()[:-1], trace(dropped=1), frame(failure="state.shader"),
                     frame(failure="dev_draw_primitive_up"), frame(failure="frame.end")):
            self.frame.write_bytes(blob)
            out = StringIO()
            with redirect_stdout(out), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                shaders.main(["--fxc", str(self.fxc), "--frame", str(self.frame)])
            self.assertEqual(out.getvalue(), "")

    def test_wrong_register_count_order_or_hresult(self):
        for tail in (registers(2)[:-1], registers(1), registers(2, 1), registers(2, 0, 1)):
            self.regs.write_bytes(registers(1) + tail)
            with self.assertRaisesRegex(ValueError, "register"):
                shaders.report(self.folder, self.frame, self.regs)
        with self.assertRaisesRegex(ValueError, "matching"):
            shaders.report(self.folder, self.frame, self.folder / "8.regs")


if __name__ == "__main__":
    unittest.main()
