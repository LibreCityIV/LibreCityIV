"""Synthetic content only. Exercise the same marker and receipts as the Mac host."""
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import city_mods as mods


class Content(unittest.TestCase):
    def test_member_selection_is_separate_from_open_and_load(self):
        prefix = "[FoldSelection] "
        name = "house.wdr"
        def watch(*rows):
            return prefix+"watch="+name+"\n"+"\n".join(prefix+"name="+name+" state="+row for row in rows)
        accepted = "accepted id=7 slot=0 bytes=605 img=Old street.img stream=0"
        first = accepted.replace("accepted", "retained")
        last = first[:-1]+"1"
        result = mods.selection(watch(accepted, "rejected candidate=2", first, last), name)
        self.assertTrue(result["retained"])
        self.assertEqual((result["size"], result["stream"]), (605, [0, 1]))
        for rows in [(accepted,), (first, last), (accepted, first),
                     (accepted, first, last.replace("605", "606")), (accepted, first, "changed id=7"),
                     (accepted, "unknown id=7", first, last), ("unconfirmed matches=0",)*2]:
            self.assertFalse(mods.selection(watch(*rows), name)["retained"])
        for bad in ("name", "../x.wft", "name.wdr\n", "a"*20+".wtd", "a b.img", ""):
            with self.assertRaises(ValueError):
                mods.watch_name(bad)
        with self.assertRaises(ValueError):
            mods.selection(watch(first, last), "shop.wdr")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.image = "update/a/common.img"
        self.path = self.root/"modpack"/self.image
        self.path.parent.mkdir(parents=True)
        payload = b"private sample"
        self.path.write_bytes(payload)
        self.index = self.root/"modpack/index.tsv"
        self.marker = self.root/"fold-modpack"
        self.index.write_bytes(("fold8-mod-1\tdata\nimg\t%d\t%s\t%s\n" %
                                (len(payload), sha256(payload).hexdigest(), self.image)).encode())
        self.key = sha256(self.index.read_bytes()).hexdigest()
        self.marker.write_text(self.key)
        guard = patch.dict(mods.INDICES, {("data", "both"): self.key}, clear=True)
        guard.start()
        self.addCleanup(guard.stop)

    def test_axes(self):
        for layer in mods.LAYERS:
            for changed in (False, True):
                for root in (self.root, None):
                    with self.subTest(layer=layer, changed=changed, loaded=bool(root)):
                        if (changed == (layer in ("experimental", "remake")) and
                                bool(root) == (layer in ("enhanced", "remake"))):
                            result = mods.layer_inputs(layer, root, changed)
                            self.assertEqual(bool(result), bool(root))
                        else:
                            with self.assertRaises(ValueError):
                                mods.layer_inputs(layer, root, changed)
        with self.assertRaises(ValueError):
            mods.layer_inputs(None, self.root, False)

    def test_payload_same_size(self):
        self.path.write_bytes(b"private samplE")
        with self.assertRaisesRegex(ValueError, "changed mod"):
            mods.verify(self.root)

    def test_untrusted_marker_and_index(self):
        self.index.write_bytes(self.index.read_bytes()+b"\n")
        with self.assertRaisesRegex(ValueError, "changed index"):
            mods.verify(self.root)
        self.marker.write_text(sha256(self.index.read_bytes()).hexdigest())
        with self.assertRaisesRegex(ValueError, "unknown pack"):
            mods.verify(self.root)

    def test_redirect(self):
        target = self.root/"redirected"
        self.path.parent.rename(target)
        self.path.parent.symlink_to(target, target_is_directory=True)
        with self.assertRaises(ValueError):
            mods.verify(self.root)

    def test_order_and_openings(self):
        pack = mods.verify(self.root)
        header = "[FoldPack] episode=0 FF=0 index="+self.key+"\n"
        opened = "[FoldPack] open "+self.image+"\n"
        registered = "[FoldPack] register "+self.image+"\n"
        self.assertEqual(mods.receipt(header+opened+registered, pack), [self.image])
        for bad in (header, header+opened, header+registered, header+registered*2+opened, opened+registered):
            with self.assertRaises(ValueError):
                mods.receipt(bad, pack)
        with self.assertRaises(ValueError):
            mods.receipt(header+opened+registered, None)
        self.assertEqual(mods.receipt("standard\n", None), [])

    def test_shader_files_alone_do_not_prove_a_rendered_frame(self):
        root = "update/common/shaders/win32_30/"
        opened = [root+"gpuptfx_update.fxc", root+"deferred_lighting.fxc", root+"gta_rmptfx_gpurender.fxc"]
        log = ("[FF512] episode=0 shaders=1 dirt=1\n[FF512] pre-alpha R32F 960x540\n"
               "[FF512] CE post 960x540 depth=1\n"
               "[FF512] post=121 depth=121 failed=0 clip=0.05 ratio=30000 tone=1 "
               "softness=3 unclamp=1 filter=1 tree=1 night=1\n")
        mods.check_renderer(log, opened)
        with self.assertRaises(ValueError):
            mods.check_renderer(log, opened[:2])
        for bad in ("", log.split("[FF512] post=")[0], log.replace("tone=1", "tone=0"),
                    log.replace("failed=0", "failed=1"), log.replace("ratio=30000", "ratio=nan")):
            with self.assertRaises(ValueError):
                mods.check_renderer(bad, opened)


if __name__ == "__main__":
    unittest.main()
