"""Small, synthetic Stage 1 tests. No game, SDK or device."""
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

import assets


class InputTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.source = self.root / "source"
        self.trial = self.root / "trial"
        for name in ("GTAIV.exe", "common/data/fonts.dat", "pc/sample", "movies/clip",
                     "TLAD/first", "TBoGT/second", "update/test", "plugins/owner.cfg",
                     "plugins/sample.log", assets.G5, "commandline.txt", "dinput8.dll",
                     "metadata.dat", "title.rgl", "SGTA411", ".DS_Store", "common/.DS_Store"):
            target = self.source / name
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(name.encode())
        self.rows = assets.scan(self.source, owner=True)
        self.ref = assets.summary(self.rows)

    def test_isolation_and_recheck(self):
        with patch("assets.ce.check_exe", return_value={"ok": True}), \
                patch("assets.inspect_game", return_value={}):
            assets.stage(self.source, self.trial, self.rows, self.ref)
            assets.check_trial(self.trial, self.ref)
            game = self.trial / "game"
            trial = assets.scan(game, trial=True)
            self.assertEqual(trial, assets.scan(self.source))
            self.assertEqual(len(trial), 6)
            self.assertTrue(all(not (self.source / n).samefile(game / n) for n in trial))
            with self.assertRaises(FileExistsError):
                assets.stage(self.source, self.trial, self.rows, self.ref)
            (game / "pc/sample").write_bytes(b"pc/SAMPLE")
            self.assertEqual((self.source / "pc/sample").read_bytes(), b"pc/sample")
            with self.assertRaisesRegex(ValueError, "pc/sample"):
                assets.check_trial(self.trial, self.ref)
            # Changing both the copy and its sidecar must still fail the pinned check.
            (self.trial / "inventory.json").write_text(json.dumps(assets.scan(game)))
            with self.assertRaisesRegex(ValueError, "groups: pc"):
                assets.check_trial(self.trial, self.ref)

    def test_missing_episode_or_renamed_asset(self):
        (self.source / "TBoGT/second").unlink()
        (self.source / "pc/sample").rename(self.source / "pc/other")
        with self.assertRaisesRegex(ValueError, "pc, TBoGT"):
            assets.compare(assets.scan(self.source), self.ref, assets.GAME)

    def test_link_and_overlay_rejection(self):
        link = self.source / "common/link"
        link.symlink_to(self.source / "plugins", target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "Symlink"):
            assets.scan(self.source)
        link.unlink()
        for name in ("plugins", "update", "SGTA411", assets.G5):
            out = self.trial / name
            out.parent.mkdir(exist_ok=True, parents=True)
            out.write_bytes(b"")
            with self.assertRaisesRegex(ValueError, "Unexpected"):
                assets.scan(self.trial, trial=True)
            out.unlink()
        os.link(self.source / "pc/sample", self.trial / "pc/linked")
        with self.assertRaisesRegex(ValueError, "Hard link"):
            assets.scan(self.trial, trial=True)

    def test_unsafe_destination_and_interrupted_copy(self):
        for out in (self.source / "trial", assets.ce.ROOT / "trial"):
            with self.assertRaisesRegex(ValueError, "outside"):
                assets.stage(self.source, out, self.rows, self.ref)
        with patch("assets.copy_independent", side_effect=OSError("interrupted")):
            with self.assertRaisesRegex(OSError, "interrupted"):
                assets.stage(self.source, self.trial, self.rows, self.ref)
        self.assertFalse(self.trial.exists())
        self.assertEqual(self.rows, assets.scan(self.source, owner=True))

    def test_launcher_expectations(self):
        kotlin = assets.ce.ROOT / "android/app/src/main/java/com/gta4recomp/Fold8Ce.kt"
        body = kotlin.read_text(encoding="utf-8").split("fun checkAssets(", 1)[1]
        required = body.split("val required = mutableListOf(", 1)[1].split(")", 1)[0]
        files = re.findall('"([^"]+)"', required)
        episodes = re.findall(r'\d+ -> "([^"]+)"', body)
        self.assertIn('"$extra/common/text/american.gxt"', body)
        files.extend(f"{episode}/common/text/american.gxt" for episode in episodes)
        self.assertCountEqual(files, assets.LAUNCH_FILES)
        self.assertIn('mutableListOf("pc", "movies")', body)

    def test_reference(self):
        ref = json.loads(assets.REFERENCE.read_text(encoding="utf-8"))
        self.assertEqual(set(ref), set(assets.GAME + assets.OWNER))
        for keys, count, size in [(assets.GAME, 5683, 23642568899),
                                  (assets.GAME + assets.OWNER, 6042, 31770195888)]:
            self.assertEqual(sum(ref[k]["files"] for k in keys), count)
            self.assertEqual(sum(ref[k]["bytes"] for k in keys), size)
        exe = {"GTAIV.exe": [assets.ce.CE_SIZE, assets.ce.CE_SHA256]}
        self.assertEqual(ref["GTAIV.exe"], assets.summary(exe)["GTAIV.exe"])
        for value in ref.values():
            self.assertRegex(value["sha256"], "^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
