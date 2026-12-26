"""Small tests of the source loader without a checkout of the dependency."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import base


class ImportTests(unittest.TestCase):
    def test_insert_replace_and_delete(self):
        src = b"first\nold\nlast\n"
        edits = b"a0 1\nstart\nd2 1\na2 2\nnew\nmore\nd3 1\na3 1\nend"
        self.assertEqual(base.apply(src, edits), b"start\nfirst\nnew\nmore\nend")
        self.assertEqual(base.apply(src, b""), src)

    def test_corruption(self):
        for delta in [b"d0 1\n", b"a3 1\nx\n", b"a0 1\n", b"d1 1\nd1 1\n",
                      b"d1 2\n", b"x1 1\n", b"a1 0\n", b"a0 999999999\n"]:
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                base.apply(b"x\n", delta)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        updates = patch.multiple(base, ROOT=self.root, EDITS=self.root/"upstream/edits",
                                 LOCK=self.root/"upstream/sources.txt")
        updates.start()
        self.addCleanup(updates.stop)
        self.entries = {"a": (base.digest(b"a"), "a"), "b": (base.digest(b"b"), "b")}
        self.files = {"a": b"a", "b": b"b"}

    def test_validate_all_before_writing(self):
        with self.assertRaises(ValueError):
            base.prepare(self.entries, {**self.files, "b": b"wrong"})
        self.assertFalse((self.root/"a").exists())
        (self.root/"b").write_bytes(b"edited")
        with self.assertRaises(ValueError):
            base.prepare(self.entries, self.files)
        self.assertFalse((self.root/"a").exists())
        self.assertEqual((self.root/"b").read_bytes(), b"edited")

    def test_refuse_symlink_and_bad_manifest(self):
        (self.root/"b").symlink_to(self.root/"missing")
        with self.assertRaises(ValueError):
            base.prepare(self.entries, self.files)
        base.LOCK.parent.mkdir()
        for bad in ["../path", ".git/config", "/tmp/file", "a\na", "analysis/../../game"]:
            base.LOCK.write_text(base.digest(b"") + " " + bad + "\n")
            with self.assertRaises(ValueError):
                base.manifest()

    def test_export_and_reapply(self):
        files = {"sample.c": b"line1\nline2\n"}
        entries = {"sample.c": (base.digest(files["sample.c"]), "sample.c")}
        local = self.root/"sample.c"
        local.write_bytes(b"line1\nnew\n")
        base.export(entries, files, "sample.c")
        self.assertNotIn(b"line2", (base.EDITS/"sample.c.diff").read_bytes())
        local.unlink()
        base.prepare(base.manifest(), files)
        self.assertEqual(local.read_bytes(), b"line1\nnew\n")
        base.prepare(entries, files)


if __name__ == "__main__":
    unittest.main()
