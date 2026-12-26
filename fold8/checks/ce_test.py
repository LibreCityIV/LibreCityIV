"""CE baseline tests without proprietary files or external dependencies."""
import hashlib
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
        self.assertEqual(int(layout[2].split()[2]), ce.CE_SIZE)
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
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "meta.json"
            path.write_text('{"0x00001010":["0x0000102A", 4096, "name"]}', encoding="utf-8")
            self.assertEqual(ce_cfg.relative_json(path, 4096),
                             {"0x00000010": ["0x0000002A", 4096, "name"]})

    def test_output_must_be_new_and_external(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(ce, "check_exe", return_value={"ok": True}):
            source = Path(tmp) / "game"
            for path in (ce.ANALYSIS / "fresh", Path(tmp), source / "cfg"):
                with self.assertRaisesRegex(ValueError, "output directory"):
                    ce_cfg.export(source / "GTAIV.exe", path)


if __name__ == "__main__":
    unittest.main()
