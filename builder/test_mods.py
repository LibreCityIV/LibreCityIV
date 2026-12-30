"""Small, offline checks for the private catalog, APK data and profile switching."""
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import mods


class CatalogTests(unittest.TestCase):
    def test_default_and_full(self):
        self.assertEqual(len(mods.IDS), len(set(mods.IDS)))
        self.assertEqual(set(mods.DEFAULTS), {"fusionfix", "various", "clothing", "ray", "statue", "trees"})
        for key, name, _, ru, en in mods.LABELS:
            self.assertTrue(name and ru and en and mods.select([key]))
        self.assertEqual(set.union(*(set(a.owners) for a in mods.assets())), set(mods.IDS))
        self.assertEqual(len(mods.select(["various"])), 29)
        ff, = mods.select(["fusionfix"])
        self.assertTrue(ff.path.endswith("/GTAIV.EFLC.FusionFix.img"))
        for ids in (mods.DEFAULTS, mods.IDS):
            rows = mods.select(ids)
            self.assertEqual(rows, mods.select(reversed(ids)))
            self.assertEqual(len(set(a.path.lower() for a in rows)), len(rows))
            self.assertEqual([a.kind for a in rows], sorted((a.kind for a in rows), reverse=True))
            self.assertTrue(all("/TLAD/" not in a.path and "/TBoGT/" not in a.path for a in rows))
            self.assertEqual(len(mods.expected(rows)), len(rows) + 1)
        with self.assertRaises(ValueError):
            mods.select(["missing"])
        self.assertEqual(mods.expected(mods.select([])), {})

    def test_keep_iv_pedestrian_reactions(self):
        for ids in (["various"], mods.DEFAULTS, mods.IDS):
            paths = {a.path.casefold() for a in mods.select(ids)}
            self.assertNotIn("update/common/data/shockingevents.dat", paths)
            self.assertIn("update/various fixes/iv/ivwpl.img", paths)

    def test_shared_ides_have_four_states(self):
        combined = {a.path for a in mods.assets() if len(a.owners) == 2}
        self.assertEqual(len(combined), 3)
        for path in combined:
            digests = set()
            for ids in ([], ["various"], ["interiors"], ["various", "interiors"]):
                rows = [a for a in mods.select(ids) if a.path == path]
                self.assertEqual(len(rows), int(bool(ids)))
                if rows:
                    self.assertEqual(rows[0].owners, set(ids))
                    digests.add(rows[0].sha)
            self.assertEqual(len(digests), 3)

    def test_catalog_absent_and_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(mods.catalog(root), [])
            (root / "mods").mkdir()
            rows = mods.catalog(root)
            self.assertEqual([r["id"] for r in rows], list(mods.IDS))
            self.assertTrue(all(r["size"] > 0 for r in rows))

    def test_reject_unsafe_metadata(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(mods, "TABLE", Path(tmp) / "table"):
            for name in ("update/../x.img", "update/x.asi", "update/x.img/../../file.img", "/update/x.img"):
                mods.TABLE.write_text("ray\timg\t1\t" + "0" * 64 + "\t" + name + "\n")
                with self.assertRaises(ValueError):
                    mods.assets()


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.apk = self.root / "sample.apk"
        self.data = b"example IMG"
        self.sha = sha256(self.data).hexdigest()
        self.file = self.root / self.sha
        self.item = mods.Asset(frozenset({"ray"}), "img", len(self.data), self.sha, "update/IV/ray.img")
        self.before = zipfile.ZIP64_LIMIT

    def tearDown(self):
        self.assertEqual(zipfile.ZIP64_LIMIT, self.before)

    def write(self, stop=lambda: None):
        with mods.apk_writer(self.apk) as archive:
            archive.writestr("base", b"stub")
            mods.append(archive, self.root, [self.item], lambda *args: None, stop)

    def test_pack_and_alignment(self):
        self.file.write_bytes(self.data)
        self.write()
        with zipfile.ZipFile(self.apk) as archive:
            self.assertEqual(set(archive.namelist()), {"base", mods.INDEX, mods.PREFIX + self.sha})
            self.assertEqual(archive.read(mods.INDEX), b"fold8-mod-1\tdata\n" + self.item.line().encode())
            for name, digest in mods.expected([self.item]).items():
                entry = archive.getinfo(name)
                self.assertEqual(entry.compress_type, zipfile.ZIP_STORED)
                self.assertEqual((entry.header_offset + 30 + len(name) + len(entry.extra)) % 4, 0)
                self.assertEqual(sha256(archive.read(name)).hexdigest(), digest)

    def test_tamper_missing_and_cancel(self):
        with self.assertRaisesRegex(ValueError, "Missing"):
            self.write()
        self.apk.unlink()
        self.file.write_bytes(self.data[::-1])
        with self.assertRaisesRegex(ValueError, "Damaged"):
            self.write()
        self.apk.unlink()

        def cancel():
            raise InterruptedError()
        with self.assertRaises(InterruptedError):
            self.write(cancel)


if __name__ == "__main__":
    unittest.main()
