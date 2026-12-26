"""Small, synthetic Stage 1 tests. No game, SDK or device."""
import json
import os
from pathlib import Path
import re
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib

import assets


def dictionary(label=b"", pos=0, text=b"A\0\0\0"):
    return (struct.pack("<HH4sI8sI", 4, 16, b"TABL", 12, b"MAIN", 24) + label
            + struct.pack("<4sIII4sI", b"TKEY", 8, pos, 1234, b"TDAT", len(text)) + text)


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
        dirs = re.findall('"([^"]+)"', body.split("val dirs = mutableListOf(", 1)[1].split(")", 1)[0])
        episodes = re.findall(r'\d+ -> "([^"]+)"', body)
        extra = body.split("required += listOf(", 1)[1].split(")", 1)[0]
        for episode in episodes:
            files.extend(f"{episode}/{name}" for name in re.findall(r'"\$extra/([^"]+)"', extra))
            dirs.extend(f"{episode}/{name}" for name in re.findall(r'dirs \+= "\$extra/([^"]+)"', body))
        self.assertCountEqual(files, assets.LAUNCH_FILES)
        self.assertCountEqual(dirs, assets.LAUNCH_DIRS)

    def test_dictionary_offsets_and_bounds(self):
        for label in (b"", b"EXTRA\0\0\0"):
            result = assets.inspect_gxt(dictionary(label))
            self.assertEqual((result["tables"], result["entries"]), (1, 1))
        for bad in (dictionary()[:-1], dictionary(pos=1), dictionary(pos=4),
                    dictionary(text=b"A\0B\0"), dictionary().replace(b"TKEY", b"XXXX")):
            with self.subTest(data=bad), self.assertRaises(ValueError):
                assets.inspect_gxt(bad)

    def test_probes_use_only_trial_inventory(self):
        for name in assets.LAUNCH_DIRS:
            (self.source / name).mkdir(parents=True, exist_ok=True)
        for name in (*assets.LAUNCH_FILES, *(f"common/text/{i}.gxt" for i in range(16))):
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(dictionary() if name.endswith(".gxt") else b"file")
        # A corrupt file in the user's overlay must never be opened by the CE probes.
        (self.source / "update/plugin.img").write_bytes(b"corrupt")
        files = {
            "pc/a.RPF": struct.pack("<4sII", b"RPF3", 32, 1).ljust(2080, b"\0"),
            "pc/b.img": struct.pack("<5I", 0xA94E2A52, 3, 1, 16, 16).ljust(2048, b"\0"),
            "pc/c.wtd": struct.pack("<3I", 0x05435352, 8, 1) + zlib.compress(bytes(256)),
            "movies/d.bik": b"BIKi" + bytes(4),
        }
        for name, data in files.items():
            (self.source / name).write_bytes(data)
        rows = assets.scan(self.source)
        with patch("assets.episode_list", return_value={}):
            report = assets.inspect_game(self.source, rows)
            self.assertEqual(report["archives"], dict(rpf=1, img=1, wtd=1, bik=1))
            self.assertEqual(len(report["gxt"]), 19)
            for name, data in files.items():
                with self.subTest(path=name), self.assertRaisesRegex(ValueError, re.escape(name)):
                    (self.source / name).write_bytes(data[:-1])
                    assets.inspect_game(self.source, rows)
                (self.source / name).write_bytes(data)
            (self.source / "TLAD/pc").rmdir()
            with self.assertRaisesRegex(ValueError, "TLAD/pc/"):
                assets.inspect_game(self.source, rows)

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
