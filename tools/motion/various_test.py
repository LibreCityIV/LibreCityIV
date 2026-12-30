"""Selector checks with synthetic files only."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import various


class SelectionTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.name, = various.PARTS["tree"]
        self.target = self.root / self.name
        self.target.parent.mkdir(parents=True)
        self.target.write_bytes(b"tree")
        files = patch.dict(various.FILES, {self.name: (4, sha256(b"tree").hexdigest())})
        files.start()
        self.addCleanup(files.stop)

    def test_inventory(self):
        self.assertEqual(len(various.LOOSE), 25)
        self.assertEqual(various.IMAGES, ("Various Fixes/VariousFixes.img",
                                          "Various Fixes/IV/IVWPL.img"))
        self.assertEqual(set(various.PARTS["verified"]), set(various.FILES))
        for name in various.FILES:
            self.assertNotIn(Path(name).name, {"bars_1.ide", "indust_1.ide", "level_1.ide"})
            self.assertFalse({"tlad", "tbogt"} & set(name.lower().split("/")))
        for key in ("tree", "stops", "ad"):
            name, = various.PARTS[key]
            self.assertIn(name, various.LOOSE)

    def test_isolation(self):
        self.target.with_name("another.wpl").write_bytes(b"tree")
        self.assertEqual(various.select(self.root, "tree"), (self.name,))
        self.assertEqual(various.select(self.root / "missing", "off"), ())
        with self.assertRaises(ValueError):
            various.select(self.root, "full")

    def test_swapped(self):
        self.target.write_bytes(b"bush")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            various.select(self.root, "tree")
        self.target.write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "size"):
            various.select(self.root, "tree")

    def test_link(self):
        other = self.root / "elsewhere"
        self.target.rename(other)
        self.target.symlink_to(other)
        with self.assertRaisesRegex(ValueError, "links"):
            various.select(self.root, "tree")

    def test_no_partial_output(self):
        paths = (self.name, *various.PARTS["ad"])
        stdout = StringIO()
        with patch.dict(various.PARTS, {"pair": paths}), redirect_stdout(stdout), \
                redirect_stderr(StringIO()), patch("sys.argv", ["vf", str(self.root), "pair"]):
            with self.assertRaises(SystemExit) as result:
                various.main()
        self.assertNotEqual(result.exception.code, 0)
        self.assertEqual(stdout.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
