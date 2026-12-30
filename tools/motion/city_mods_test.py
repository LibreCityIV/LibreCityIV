"""Synthetic content only. Exercise the same marker and receipts as the Mac host."""
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import city_mods as mods


class Content(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
