"""Synthetic distribution checks. No user folders, browser or network calls."""
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import acquire
import bundle
import mods
import sources


def asset(key, data, name="item.img"):
    return mods.Asset(frozenset(key.split("+")), "file" if name.endswith(".ide") else "img",
                      len(data), sha256(data).hexdigest(), "update/" + name)


def noop(*args):
    pass


class LibraryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.base = self.root / "app"
        self.base.mkdir()
        self.downloads = self.root / "Downloads"
        self.downloads.mkdir()
        self.game = self.root / "Game"
        self.game.mkdir()
        mock = patch.object(acquire, "download_folder", return_value=self.downloads)
        mock.start()
        self.addCleanup(mock.stop)
        self.data = b"synthetic"
        self.item = asset("clothing", self.data)
        self.lib = acquire.Library(self.base, self.root, noop, noop)

    def test_policy_is_exhaustive_and_disjoint(self):
        classified = ["trees", *sources.BROWSER, *sources.DIRECT]
        self.assertCountEqual(classified, mods.IDS)
        self.assertEqual(set(sources.DIRECT), {"fusionfix", "various", "peds", "anims", "console-trees", "fences"})
        for key in mods.IDS:
            self.assertTrue(sources.request(key, key)["url"].startswith("https://"))
        self.assertTrue({"clothing", "statue", "interiors", "glass", "graffiti"} <= set(sources.BROWSER))
        for key in sources.DIRECT:
            for url, size, digest in sources.DIRECT[key]:
                self.assertTrue(url.startswith("https://github.com/") and size > 0)
                self.assertRegex(digest, r"^[0-9a-f]{64}$")
        for a in mods.assets():
            self.assertTrue(a.owners <= sources.BUNDLED or a.owners.isdisjoint(sources.BUNDLED))

    def test_public_catalog_includes_only_credits(self):
        bundle.mod_library(self.base)
        self.assertEqual([p.name for p in (self.base / "mods").iterdir()], ["Credits.txt"])
        catalog = mods.catalog(self.base)
        self.assertEqual(len(catalog), 19)
        self.assertEqual(sum(m["default"] for m in catalog), 6)

    def test_public_sources_match_only_selected_downloads(self):
        for key, name in [("trees", "Better.Tree.LODs.img"), ("trees", "Better Tree LODs.7z"),
                          ("roads", "Roads-846-1.zip"), ("ray", "Ray-959-1.zip"),
                          ("console-trees", "Console.Vegetation.zip")]:
            with self.subTest(key=key):
                self.assertTrue(acquire.candidate(Path(name), {key}))
                self.assertFalse(acquire.candidate(Path(name), {"various"}))
        self.assertFalse(acquire.candidate(Path("unknown.img"), {"trees"}))

    def test_only_bundled_entries_are_copied(self):
        allowed = asset("trees", b"allowed", "tree.img")
        pack = self.root / "source"
        (pack / "update").mkdir(parents=True)
        (pack / allowed.path).write_bytes(b"allowed")
        (pack / self.item.path).write_bytes(self.data)
        with patch.object(mods, "assets", return_value=[allowed, self.item]):
            bundle.mod_library(self.base, pack)
        self.assertEqual({p.name for p in (self.base / "mods").iterdir()}, {allowed.sha, "Credits.txt"})

    def test_manual_prompt_detects_browser_result_and_reuses_cache(self):
        with patch.object(mods, "assets", return_value=[self.item]):
            def answer(requests):
                self.assertEqual(len(requests), 1)
                self.assertTrue(requests[0]["url"].endswith("/1354?tab=files"))
                with zipfile.ZipFile(self.downloads / "Clothing-1354-1.zip", "w") as archive:
                    archive.writestr("plugins/plugin.asi", b"x" * len(self.data))
                    archive.writestr("nested/IV/copy.img", self.data)
                return []
            self.assertEqual(self.lib.resolve(self.game, ("clothing",), answer), ("clothing",))
            self.assertEqual([p.name for p in self.lib.cache.iterdir()], [self.item.sha])
            for path in self.downloads.iterdir():
                path.unlink()
            other = acquire.Library(self.base, self.root, noop, noop)
            self.assertEqual(other.resolve(self.game, ("clothing",), self.fail), ("clothing",))

    def test_browser_skip_and_corrupt_file(self):
        with patch.object(mods, "assets", return_value=[self.item]):
            path = self.downloads / "copy.zip"
            path.write_bytes(b"not an archive")
            self.assertEqual(self.lib.resolve(self.game, ("clothing",), lambda _: None, [path]), ())
            self.assertEqual(list(self.lib.cache.iterdir()), [])
            with self.assertRaisesRegex(ValueError, "import-mods"):
                self.lib.resolve(self.game, ("clothing",), None, offline=True)

    def test_bad_release_digest_falls_back_to_page(self):
        row = asset("fusionfix", self.data)
        url = sources.FF + "download/v5.1.2/example.zip"
        def transfer(url, target, *args):
            target.write_bytes(self.data[::-1])
        def answer(requests):
            self.assertIn("/tag/v5.1.2", requests[0]["url"])
            return None
        with (patch.object(mods, "assets", return_value=[row]),
              patch.dict(sources.DIRECT, {"fusionfix": [(url, row.size, row.sha)]}),
              patch.object(sources, "transfer", side_effect=transfer)):
            self.assertEqual(self.lib.resolve(self.game, ("fusionfix",), answer), ())
            self.assertEqual(list(self.lib.cache.iterdir()), [])

    def test_cancellation_does_not_prompt(self):
        with (patch.object(mods, "assets", return_value=[asset("fusionfix", self.data)]),
              patch.object(sources, "fetch", side_effect=InterruptedError)):
            with self.assertRaises(InterruptedError):
                self.lib.resolve(self.game, ("fusionfix",), self.fail)

    def test_local_merging_from_two_archives(self):
        data = {"various": b"1\nb\n", "interiors": b"a\n2\n", "various+interiors": b"1\n2\n"}
        rows = [asset(k, v, "file.ide") for k, v in data.items()]
        (self.game / "file.ide").write_bytes(b"a\nb\n")
        packs = []
        for key in ("various", "interiors"):
            path = self.root / (key + ".zip")
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("file.ide", data[key])
            packs.append(path)
        keys = ("various", "interiors")
        with patch.object(mods, "assets", return_value=rows):
            self.assertEqual(self.lib.resolve(self.game, keys, self.fail, packs, offline=True), keys)
        self.assertEqual((self.lib.cache / rows[-1].sha).read_bytes(), data["various+interiors"])
        self.assertEqual((self.game / "file.ide").read_bytes(), b"a\nb\n")


if __name__ == "__main__":
    unittest.main()
