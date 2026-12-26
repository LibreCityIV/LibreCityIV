"""Offline regression tests for the 150 archive and copy safeguards."""
from pathlib import Path
import tempfile
import unittest

import profiles as p


class ProfileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "profiles"
        labels = ("clean", "ff2", "ff1", "full")
        self.files = {f"{label}/{k}": k.encode() for label in labels
                      for k in (*p.SETTINGS, "SGTA400", "SGTA411")}

    def snapshot(self):
        manifest = p.encode({k: p.sha(data) for k, data in self.files.items()})
        p.write_new(self.out, {**self.files, "manifest.json": manifest})

    def test_trial_slots_are_independent(self):
        self.snapshot()
        slots = p.verify(self.out)
        self.assertEqual(set(slots), {"SGTA400", "SGTA411"})
        trial = self.root / "trial"
        p.write_new(trial, slots)
        with self.assertRaises(FileExistsError):
            p.write_new(trial, slots)
        (trial / "SGTA400").write_bytes(b"synthetic new progress")
        self.assertEqual(p.verify(self.out), slots)

    def test_reject_modified_slot(self):
        self.snapshot()
        (self.out / "ff2/SGTA411").write_bytes(b"modified")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            p.verify(self.out)

    def test_reject_links(self):
        self.snapshot()
        path = self.out / "ff1/SGTA411"
        path.unlink()
        path.symlink_to(self.out / "full/SGTA411")
        with self.assertRaisesRegex(ValueError, "symlink"):
            p.verify(self.out)
        path.unlink()
        path.hardlink_to(self.out / "full/SGTA411")
        with self.assertRaisesRegex(ValueError, "hard link"):
            p.verify(self.out)

    def test_reject_mismatch_across_snapshots(self):
        self.files["clean/SGTA411"] = b"another generation"
        self.snapshot()
        with self.assertRaisesRegex(ValueError, "mismatched slot"):
            p.verify(self.out)

    def test_exclude_sidecars_and_empty_slots(self):
        for name in (*p.SETTINGS, *p.LAUNCH, "SGTA411.bak", "SGTA400.import.tmp"):
            (self.root / name).write_bytes(b"fixture")
        with self.assertRaisesRegex(ValueError, "Missing"):
            p.profile(self.root)
        (self.root / "SGTA400").touch()
        with self.assertRaisesRegex(ValueError, "empty"):
            p.profile(self.root)
        (self.root / "SGTA400").write_bytes(b"valid")
        self.assertEqual(set(p.profile(self.root)) - set(p.SETTINGS + p.LAUNCH), {"SGTA400"})

    def test_cleanup_and_confinement(self):
        with self.assertRaisesRegex(ValueError, "destination"):
            p.write_new(self.out, {"valid": b"data", "../escape": b"escape"})
        self.assertFalse((self.root / "escape").exists())
        self.assertFalse(self.out.exists())
        with self.assertRaisesRegex(ValueError, "outside"):
            p.write_new(p.ROOT / "trial", self.files)

    def test_unknown_cfg_difference(self):
        def config(column):
            cfg = {}
            for row in p.table("profiles.tsv"):
                cfg.setdefault(row["section"], {})[row["key"]] = row[column]
            cfg["TEST"] = {f"S{i}": "0" for i in range(7)}
            return "".join(f"[{s}]\n" + "".join(f"{k}={v}\n" for k, v in items.items())
                           for s, items in cfg.items()).encode()

        two, one = config("ff2"), config("ff1")
        p.compare_cfg(two, one, one)
        with self.assertRaisesRegex(ValueError, "Extra differences"):
            p.compare_cfg(two.replace(b"S6=0", b"S6=1"), one, one)
        with self.assertRaisesRegex(ValueError, "differs from 150"):
            p.compare_cfg(two, one, two)


if __name__ == "__main__":
    unittest.main()
