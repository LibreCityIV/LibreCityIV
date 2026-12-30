"""Synthetic executable discovery. These tests never require a game installation."""
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import inputs
else:
    import inputs


class InputTests(unittest.TestCase):
    data = b"MZ synthetic PC executable"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "Моя игра & test"
        self.root.mkdir()

    def find(self):
        with patch.multiple(inputs, SHA256=sha256(self.data).hexdigest(), SIZE=len(self.data)):
            return inputs.locate(self.root)

    def test_pins_match_project(self):
        spec = json.loads((Path(__file__).resolve().parents[1] / "fold8/ce.json").read_bytes())
        self.assertEqual((inputs.SIZE, inputs.SHA256), (spec["size"], spec["sha256"]))
        self.assertNotIn(inputs.SHA256, inputs.OTHER)

    def test_layouts(self):
        for name in ("GTAIV.exe", "GTA IV/GTAIV.EXE", "GTAIV/Backup/GTAIV.exe.bak",
                     "Backups/1.2.0.59/clean copy.exe", "original.bin",
                     "Rockstar Games/Grand Theft Auto IV/GTAIV/GTAIV.exe",
                     "SteamApps/common/Grand Theft Auto IV - The Complete Edition/GTAIV/GTAIV.exe"):
            with self.subTest(path=name):
                exe = self.root / name
                exe.parent.mkdir(parents=True, exist_ok=True)
                exe.write_bytes(self.data)
                self.assertEqual(self.find(), exe)
                exe.unlink()

    def test_prefer_active_then_backup_without_writing(self):
        actual = self.root / "GTAIV.exe"
        other = self.root / "A copy.exe"
        for path in (actual, other):
            path.write_bytes(self.data)
        self.assertEqual(self.find(), actual)
        actual.write_bytes(self.data[:-1] + b"!")
        self.assertEqual(self.find(), other)
        self.assertEqual(actual.read_bytes(), self.data[:-1] + b"!")
        self.assertEqual(other.read_bytes(), self.data)

    def test_unsupported_profiles_only_diagnose(self):
        (self.root / "GTAIV.exe").write_bytes(self.data)
        for digest, profile in inputs.OTHER.items():
            with self.subTest(profile=profile), patch.object(inputs, "_fingerprint", return_value=(digest, b"MZ..")):
                with self.assertRaises(ValueError) as error:
                    inputs.locate(self.root)
                self.assertEqual(str(error.exception), f"Unsupported GTAIV.exe. {profile} · {digest[:12]}. "
                                 "Select PC Complete Edition 1.2.0.59 (9432ec0c4cf0).")

    def test_unsupported_same_size(self):
        (self.root / "GTAIV.exe").write_bytes(b"x" * len(self.data))
        with self.assertRaisesRegex(ValueError, "Unsupported GTAIV.exe. PC · "):
            self.find()

    def test_xbox(self):
        (self.root / "default.xex").write_bytes(b"XEX2 synthetic")
        with self.assertRaisesRegex(ValueError, "Xbox XEX"):
            self.find()

    def test_missing_and_unrelated(self):
        for name in ("Other/GTAIV.exe", "mods/GTAIV.exe", "GTAIV/pc/GTAIV.exe",
                     "steamapps/common/Other/GTAIV.exe", "backup/backup/backup/GTAIV.exe"):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(self.data)
        (self.root / "GTAIVLauncher.exe").write_bytes(b"unrelated")
        with patch.object(inputs, "_fingerprint", side_effect=AssertionError):
            for folder in (self.root, self.root / "missing", self.root / "GTAIVLauncher.exe"):
                with self.assertRaisesRegex(ValueError, "No compatible GTAIV.exe was found"):
                    inputs.locate(folder)

    def test_ignore_links(self):
        target = self.root.parent / "GTAIV.exe"
        target.write_bytes(self.data)
        try:
            (self.root / "GTAIV.exe").symlink_to(target)
            (self.root / "backup").symlink_to(self.root.parent, target_is_directory=True)
        except OSError as exc:
            self.skipTest(str(exc))
        with patch.object(inputs, "_fingerprint", side_effect=AssertionError):
            for folder in (self.root, self.root / "backup"):
                with self.assertRaisesRegex(ValueError, "No compatible"):
                    inputs.locate(folder)


if __name__ == "__main__":
    unittest.main()
