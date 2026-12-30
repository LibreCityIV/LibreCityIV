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

    def test_complete_profile_is_optional(self):
        extra = self.root / "supplement"
        self.assertTrue(various.FILES.keys().isdisjoint(various.INTERIORS))
        self.assertEqual(len(various.INTERIORS), 3)
        with patch.dict(various.FILES), patch.dict(various.INTERIORS):
            for root, table in ((self.root, various.FILES), (extra, various.INTERIORS)):
                for name in table:
                    path = root / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    data = name.encode()
                    path.write_bytes(data)
                    table[name] = len(data), sha256(data).hexdigest()
            name, *_ = various.INTERIORS
            mixed = self.root / name
            mixed.parent.mkdir(parents=True, exist_ok=True)
            mixed.write_bytes(b"x" * len(name))
            sources = various.select_full(self.root, extra)
            self.assertEqual(len(sources), 30)
            self.assertEqual(sources[name], extra / name)
            self.assertEqual(sources[self.name], self.target)
            self.assertEqual(tuple(sources)[-2:], various.IMAGES)
            (extra / name).write_bytes(mixed.read_bytes())
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                various.select_full(self.root, extra)
            (extra / name).unlink()
            with self.assertRaises(ValueError):
                various.select_full(self.root, extra)
            self.assertEqual(len(various.select(self.root, "verified")), 27)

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
