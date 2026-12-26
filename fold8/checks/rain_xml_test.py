"""Synthetic emitter tests. No game files or persistent output."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xml.parsers.expat import ExpatError

import rain_xml as rain
from visual_assets import export, override


TAG = b"<vel x='0' z = '-25.0' y='1' />"
XML = (b"\xef\xbb\xbf<rage__ptxSimpleEmitter>\r\n<!-- " + TAG + b" -->\r\n"
       b"<pos z='-25.0'/>\r\n" + TAG + b"\r\n</rage__ptxSimpleEmitter>\r\n")
EDITED = XML.replace(b"\r\n" + TAG, b"\r\n<vel x='0' z = '-20' y='1' />")


class RainTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.target = self.work / rain.ASSET
        self.target.parent.mkdir(parents=True)

    def test_change_only_velocity_bytes(self):
        self.assertEqual(rain.variant(XML, "-20"), EDITED)
        for value in ("-25", "nan", "inf", "1' y='3", "1,23"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                rain.variant(XML, value)

    def test_unexpected_xml(self):
        for doc in (XML.replace(TAG, b""), XML.replace(TAG, TAG * 2),
                    XML.replace(TAG, b"<vel/>"), XML.replace(TAG, b"<vel z='2' z='3'/>"),
                    XML.replace(TAG, b"<other>" + TAG + b"</other>"),
                    XML.replace(b"rage__ptxSimpleEmitter", b"unrelated"),
                    b"<!DOCTYPE rage__ptxSimpleEmitter>" + XML[3:]):
            with self.subTest(doc=doc), self.assertRaises((ValueError, ExpatError)):
                rain.variant(doc, "-20")

    def test_rollback_on_failure_and_foreign_file(self):
        for initial in (None, XML):
            if initial:
                self.target.write_bytes(initial)
            with self.assertRaises(RuntimeError), override(self.work, rain.ASSET, XML, EDITED) as active:
                self.assertEqual(active.read_bytes(), EDITED)
                raise RuntimeError("Interrupted comparison")
            self.assertEqual(self.target.read_bytes() if self.target.exists() else None, initial)
        with self.assertRaisesRegex(ValueError, "before rollback"), override(self.work, rain.ASSET, XML, EDITED):
            self.target.write_bytes(b"foreign")
        with self.assertRaisesRegex(ValueError, "Foreign"), override(self.work, rain.ASSET, XML, EDITED):
            self.fail("Overwrote foreign file")
        self.assertEqual(self.target.read_bytes(), b"foreign")

    def test_links_and_unsafe_output(self):
        real = self.work / "other"
        real.write_bytes(XML)
        for link in (self.target.symlink_to, self.target.hardlink_to):
            link(real)
            with self.assertRaises(ValueError), override(self.work, rain.ASSET, XML, EDITED):
                self.fail("Followed a link")
            self.target.unlink()
        self.assertEqual(real.read_bytes(), XML)
        alias = self.work / "alias"
        alias.symlink_to(self.work, target_is_directory=True)
        for out in (alias / "new", self.work / "pc/../new", self.work, self.work / "pc/new"):
            with self.subTest(out=out), self.assertRaises((OSError, ValueError)):
                export(out, {"ce": self.work / "pc"}, rain.ASSET, EDITED, {})
        self.assertFalse((self.work / "new").exists())

    def test_checked_sources_export_and_repeat(self):
        ff = XML.replace(b"y='1'", b"y='0'")
        g5 = XML.replace(b"-25.0", b"-28.0")
        roots = {k: self.work / k for k in ("ce", "ff", "g5")}
        for name, data in (("ce", XML), ("ff", ff.replace(b"\r\n", b"\n")), ("g5", g5)):
            path = roots[name] / (rain.ASSET if name == "ce" else rain.UPDATE)
            path.parent.mkdir(parents=True)
            path.write_bytes(data)
        inventory = [dict(relative_path=rain.UPDATE.as_posix(), sha256_ff512=rain.digest(ff),
                          sha256_g5=rain.digest(g5))]
        out = self.work / "run"
        with patch.object(rain, "inventory", return_value=inventory), \
                patch.object(rain, "CE_SHA256", rain.digest(XML)):
            result = rain.rehearse(roots, "ce", "-20", out)
            self.assertEqual(result, rain.rehearse(roots, "ce", "-20"))
            self.assertEqual(result, json.loads((out / "manifest.json").read_bytes()))
            self.assertEqual(result["inputs"]["ff"]["match"], "CRLF")
            self.assertEqual(result["inputs"]["ff"]["different_from_base"], ["vel.y"])
            self.assertEqual(result["inputs"]["g5"]["z"], "-28.0")
            self.assertEqual(result["sha256"], rain.digest(EDITED))
            self.assertEqual((out / "writable" / rain.ASSET).read_bytes(), EDITED)
            self.assertEqual((roots["ce"] / rain.ASSET).read_bytes(), XML)
            (roots["g5"] / rain.UPDATE).write_bytes(XML)
            with self.assertRaisesRegex(ValueError, "g5 SHA-256"):
                rain.rehearse(roots, "ce", "-20", self.work / "bad")
            self.assertFalse((self.work / "bad").exists())


if __name__ == "__main__":
    unittest.main()
