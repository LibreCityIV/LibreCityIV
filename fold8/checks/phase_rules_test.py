"""Synthetic slices for identifying rules and scoping a private field change."""
import struct
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

import phase_rules as rules


class RuleTest(unittest.TestCase):
    def test_no_guessing_from_softness(self):
        values = (0,)*12 + (4,)
        a = dict(name="A", values=values)
        b = dict(name="B", values=(1,)+values[1:])
        c = dict(name="C", values=values)
        self.assertEqual(rules.match(values, [a,b,c]), [a,c])
        self.assertEqual(rules.match(values, [b]), [])
        for bad in (values[:-1], (float("nan"),)+values[1:]):
            with self.assertRaises(ValueError):
                rules.match(bad, [a])

    def test_one_field_with_unique_owner(self):
        src = bytearray(80)
        struct.pack_into("<I", src, 0, 0x50000020)
        struct.pack_into("<f", src, 64, 4)
        result = rules.change(bytes(src), 64)
        self.assertEqual(result[:64]+result[68:], src[:64]+src[68:])
        self.assertEqual(struct.unpack_from("<f", result, 64), (1,))
        with self.assertRaises(ValueError):
            rules.change(result, 64)
        src[4:8] = src[:4]
        with self.assertRaisesRegex(ValueError, "shared"):
            rules.change(bytes(src), 64)

    def test_bad_source_cannot_reach_zlib(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            src = root / rules.ASSET
            src.parent.mkdir(parents=True)
            src.write_bytes(b"synthetic")
            with patch.object(rules.zlib, "decompress") as inflate, self.assertRaises(ValueError):
                rules.rehearse(root)
            inflate.assert_not_called()

    def test_short_resource_and_null_dictionary(self):
        for body in (b"", bytes(256), b"\xff"*256):
            with self.assertRaises(ValueError):
                rules.rules(body)


if __name__ == "__main__":
    unittest.main()
