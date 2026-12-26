"""CE baseline tests without proprietary files or external dependencies."""
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import ce
import ce_cfg


class CETest(unittest.TestCase):
    def test_pins_agree_with_evidence(self):
        evidence = ce.HERE.parent / "evidence"
        layout = (evidence / "layout.txt").read_text(encoding="utf-8").splitlines()
        self.assertIn(f"GTAIV.exe SHA256 {ce.CE_SHA256}", layout)
        self.assertTrue(any(row.startswith(f"file bytes {ce.CE_SIZE} ") for row in layout))
        self.assertTrue(any(row.startswith(f".text {ce.CE_TEXT_SIZE} ") for row in layout))
        aggregate = (evidence / "aggregate.txt").read_text(encoding="utf-8")
        self.assertIn(f"version (VS_FIXEDFILEINFO) {ce.CE_VERSION} and {ce.CE_VERSION}", aggregate)

    def test_unknown_input_is_never_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "missing"
            self.assertFalse(ce.check_exe(path)["ok"])
            path.write_bytes(b"MZ")
            self.assertIn("DOS", ce.check_exe(path)["error"])
            data = bytearray(256)
            data[:2] = b"MZ"
            struct.pack_into("<I", data, 60, 64)
            struct.pack_into("<4sH14xH2xH", data, 64, b"PE\0\0", 0x14C, 224, 0x10B)
            path.write_bytes(data)
            result = ce.check_exe(path)
            self.assertFalse(result["ok"])
            self.assertIn("fingerprint", result["error"])
            self.assertEqual(result["sha256"], hashlib.sha256(data).hexdigest())
            self.assertEqual(data, path.read_bytes())

    def test_pe32_layout(self):
        data = bytearray(1024)
        data[:2] = b"MZ"
        struct.pack_into("<I", data, 60, 64)
        struct.pack_into("<4sHH12xHHH", data, 64, b"PE\0\0", 0x14C, 2, 224, 0x20, 0x10B)
        opt = 64 + 24
        struct.pack_into("<I8xI", data, opt + 16, 0x009F922B, 0x00400000)
        struct.pack_into("<I", data, opt + 56, 0x01BE6400)
        struct.pack_into("<8s4I", data, opt + 224, b".text", 16, 0x1000, 32, 512)
        struct.pack_into("<8s4I", data, opt + 264, b".rsrc", 92, 0x2000, 128, 640)
        struct.pack_into("<3H32s", data, 640, 92, 52, 0, "VS_VERSION_INFO\0".encode("utf-16le"))
        struct.pack_into("<6I", data, 680, 0xFEEF04BD, 0x10000, 0x10002, 59, 0x10002, 59)
        with patch.object(ce, "CE_TEXT_SIZE", 16):
            result = ce.compare_layout(data)
            self.assertEqual((result["image_base"], result["reference_base"]), ("0x00400000", "0xd90000"))
            self.assertEqual(result["text_size"], 16)
            for offset in (64, 68, 86, opt, opt + 16, opt + 28, opt + 56):
                bad = data.copy()
                bad[offset] ^= 0x20
                with self.subTest(offset=offset), self.assertRaises(ValueError):
                    ce.compare_layout(bad)

    def test_versions(self):
        buf = bytearray(92)
        struct.pack_into("<3H32s", buf, 0, 92, 52, 0, "VS_VERSION_INFO\0".encode("utf-16le"))
        struct.pack_into("<6I", buf, 40, 0xFEEF04BD, 0x10000, 0x10002, 59, 0x30004, 0x50006)
        self.assertEqual(ce.versions(buf), ("1.2.0.59", "3.4.5.6"))
        for bad in (buf[:-1], buf * 2, bytes(100)):
            with self.assertRaises(ValueError):
                ce.versions(bad)
        buf[40] = 0
        with self.assertRaisesRegex(ValueError, "signature"):
            ce.versions(buf)

    def test_relative_target_and_bounds(self):
        section = (0x100, struct.pack("<3I", 0, 0x40, 0x50))
        targets = ["0x100", "0x110"]
        self.assertEqual(ce.match_slots(section, 0x104, targets, -0xC0), 2)
        with self.assertRaisesRegex(ValueError, "0x108"):
            ce.match_slots(section, 0x104, ["0x100", "0x111"], -0xC0)
        for offset in (0xFC, 0x108):
            with self.assertRaisesRegex(ValueError, "outside"):
                ce.match_slots(section, offset, targets, -0xC0)

    def test_cfg_normalization(self):
        data = b'{"0x00001010":["0x0000102A", 4096, "name"]}'
        self.assertEqual(json.loads(ce_cfg.shift_addresses(data, -4096)),
                         {"0x00000010": ["0x0000002A", 4096, "name"]})

    def test_metadata_requires_explicit_verified_local_export(self):
        name = "rtti_seeds.json"
        data = b'{"vtables":[{"methods":["0x00400100"]}]}'
        with patch.dict(os.environ, GTA4_CE_CFG=""):
            with self.assertRaisesRegex(ValueError, "GTA4_CE_CFG"):
                ce_cfg.metadata(name)
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, GTA4_CE_CFG=tmp), \
                patch.dict(ce_cfg.DIGESTS, {name: hashlib.sha256(data).hexdigest()}):
            folder = Path(tmp)
            path = folder / name
            with self.assertRaisesRegex(ValueError, "missing"):
                ce_cfg.runtime_tables()
            path.write_bytes(data)
            self.assertEqual(ce_cfg.metadata(name), json.loads(data))
            self.assertEqual(ce_cfg.runtime_tables(), [{"methods": ["0x00D90100"]}])
            path.write_bytes(data + b" ")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                ce_cfg.runtime_tables()
            path.unlink()
            target = folder / "target"
            target.write_bytes(data)
            path.symlink_to(target)
            with self.assertRaisesRegex(ValueError, "linked"):
                ce_cfg.runtime_tables()
            with self.assertRaisesRegex(ValueError, "external"):
                ce_cfg.read_export(ce.ROOT, name)

    def test_local_export_checks_pe_slots_and_completeness(self):
        sections = {b".rdata": (0x100, struct.pack("<2I", 0x200, 0x300)),
                    b".text": (0x200, struct.pack("<I", 0x400))}
        vtables = [dict(vtable_va="0x1104", col_va="0x200", methods=["0x300"])]
        switches = {"0x1100": dict(table="0x1200", targets=["0x400"])}
        with self.assertRaisesRegex(ValueError, "incomplete"):
            ce.check_tables(sections, 0x1000, vtables, switches)
        switches["0x1100"]["targets"] = ["0x401"]
        with self.assertRaisesRegex(ValueError, "mismatch at RVA 0x200"):
            ce.check_tables(sections, 0x1000, vtables, switches)

    def test_output_must_be_new_and_external(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(ce, "check_exe", return_value={"ok": True}):
            source = Path(tmp) / "game"
            for path in (ce.ROOT / "fresh", Path(tmp), source / "cfg"):
                with self.assertRaisesRegex(ValueError, "output directory"):
                    ce_cfg.export(source / "GTAIV.exe", path)


if __name__ == "__main__":
    unittest.main()
