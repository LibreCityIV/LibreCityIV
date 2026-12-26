"""Synthetic archive checks and a cross-check of the published survey without game data."""
import csv
from pathlib import Path
import stat
import tempfile
import unittest
import warnings
import zipfile

from visual_archive import inputs, REFERENCE


class HistoricalSurveyTest(unittest.TestCase):
    def test_survey_against_original_manifest(self):
        with REFERENCE.open(newline="") as src:
            original = list(csv.DictReader(src))
        with REFERENCE.with_name("visual-survey.csv").open(newline="") as src:
            survey = list(csv.DictReader(src))
        self.assertEqual(len(original), 8)
        self.assertEqual(len(survey), 36)
        self.assertEqual(len({r["bin_sha256"] for r in survey}), len(survey))
        for i, row in enumerate(survey):
            if i < len(original):
                for key in ("run", "scene", "frame", "bin_sha256", "regs_sha256", "draws"):
                    self.assertEqual(row[key], original[i][key])
                self.assertEqual((row["color"], row["cascade"]), ("17", "51")
                                 if row["scene"] == "road" else ("0", "0"))
            else:
                self.assertFalse(any(row[k] for k in ("regs_sha256", "color", "cascade")))
            calls = int(row["phase_draws"])
            self.assertEqual(int(row["eligible"]), calls)
            self.assertEqual(row["phase_status"], f"no_samples={calls}" if calls else "")
        self.assertEqual([sum(int(r[k]) for r in survey)
                          for k in ("draws", "eligible", "phase_vertices")], [102526, 78, 5496])


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.root, self.zip = base / "Frames", base / "Frames.zip"
        self.row = dict(run="A", scene="flat", frame="7", draws="1")
        self.folder = self.root / "A/flat"
        self.folder.mkdir(parents=True)
        self.names = ["7.bin", "7.regs", "7.post", "7-tone_out.raw", "7-bloom.raw", "7-control.raw"]
        for name in self.names + ["7.ppm", "7-bright.raw", "8.bin"]:
            (self.folder / name).write_bytes(name.encode())
        with zipfile.ZipFile(self.zip, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in self.folder.iterdir():
                archive.write(path, path.relative_to(base).as_posix())
            archive.writestr("Frames/A/flat/../../../unexpected", b"ignored")

    def test_only_requested_members_from_zip_or_directory(self):
        for source in (self.root, self.zip):
            for full in (False, True):
                with inputs(source, self.row, full=full) as src:
                    self.assertEqual(src.name, "7")
                    self.assertFalse(src.parent.is_relative_to(self.root.parent))
                    self.assertCountEqual([p.name for p in src.parent.iterdir()],
                                          self.names if full else self.names[:2])
                    self.assertEqual(src.with_suffix(".bin").read_bytes(), b"7.bin")
                    src.with_suffix(".bin").write_bytes(b"local copy")
                self.assertFalse(src.parent.exists())
                self.assertEqual((self.folder / "7.bin").read_bytes(), b"7.bin")

    def test_cleanup_when_consumer_raises(self):
        with self.assertRaisesRegex(ValueError, "consumer"):
            with inputs(self.zip, self.row) as src:
                raise ValueError("consumer")
        self.assertFalse(src.parent.exists())

    def reject(self, source, row, reason):
        with self.assertRaisesRegex(ValueError, reason):
            with inputs(source, row):
                self.fail("yielded an invalid frame")

    def test_duplicate_missing_or_oversized_member(self):
        self.reject(self.zip, dict(self.row, frame="8"), "missing")
        with warnings.catch_warnings(), zipfile.ZipFile(self.zip, "a") as archive:
            warnings.simplefilter("ignore", UserWarning)
            archive.writestr("Frames/A/flat/7.regs", b"duplicate")
            archive.writestr("Frames/A/flat/8.regs", bytes(8000), zipfile.ZIP_DEFLATED)
        self.reject(self.zip, self.row, "duplicate")
        self.reject(self.zip, dict(self.row, frame="8"), "invalid input size")

    def test_invalid_key_or_external_link(self):
        for key in ("run", "scene", "frame"):
            self.reject(self.zip, dict(self.row, **{key: "../7"}), "invalid archive key")
        (self.folder / "8.regs").symlink_to(self.zip)
        self.reject(self.root, dict(self.row, frame="8"), "external")
        with zipfile.ZipFile(self.zip, "a") as archive:
            link = zipfile.ZipInfo("Frames/A/flat/8.regs")
            link.external_attr = (stat.S_IFLNK | 0o777) << 16
            archive.writestr(link, b"7.regs")
        self.reject(self.zip, dict(self.row, frame="8"), "invalid archive member")


if __name__ == "__main__":
    unittest.main()
