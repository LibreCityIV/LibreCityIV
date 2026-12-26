"""Use FOLD8_ANDROID_DXVK=/path/to/dxvk at 19ed75f. Only private copies are patched."""
from contextlib import redirect_stdout
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tools/android"))
import apply_dxvk_android_patch as android

HEADER = Path("src/dxvk/dxvk_graphics.h")
PIN = "0937da51f307a04c402fc5016a5d5a30fc3a1b6e6c9ea6ff717457dd82904cb0"
OLD, NEW = b"likely(fastHandle)", b"likely(result.handle)"


def snapshot(root):
    return {p.relative_to(root): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


@unittest.skipUnless(os.getenv("FOLD8_ANDROID_DXVK"), "requires DXVK 19ed75f sources")
class PipelineHandleTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="fold8-handle-")
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)
        self.source = Path(os.environ["FOLD8_ANDROID_DXVK"])
        # A previous Android build may already contain the one-line upstream fix.
        self.original = (self.source / HEADER).read_bytes().replace(NEW, OLD, 1)
        self.assertEqual(hashlib.sha256(self.original.replace(b"\r\n", b"\n")).hexdigest(), PIN)
        self.fixed = self.original.replace(OLD, NEW, 1)

    def tree(self, name):
        root = self.work / name
        shutil.copytree(self.source / "src", root / "src")
        (root / HEADER).write_bytes(self.original)
        return root

    def apply(self, root):
        with patch.object(sys, "argv", [android.__file__, str(root)]), redirect_stdout(None):
            self.assertEqual(android.main(), 0)

    def probe(self, root):
        code = (root / HEADER).read_text()
        start = code.index("enum class DxvkGraphicsPipelineType")
        instance = code.index("struct DxvkGraphicsPipelineInstance {", start)
        end = code.index("\n  };", instance) + len("\n  };")
        (self.work / "dxvk_instance_probe.h").write_text(code[start:end])
        exe = self.work / "handle"
        subprocess.run(["c++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror", "-pthread",
                        "-I", self.work, HERE / "dxvk_handle.cpp", "-o", exe], check=True, timeout=30)
        return subprocess.check_output([exe], text=True, timeout=5).strip()

    def test_concurrent_publication(self):
        root = self.tree("build")
        self.assertEqual(self.probe(root), "1/0/2")
        self.apply(root)
        self.assertEqual(self.probe(root), "1/1/2")
        self.assertEqual((root / HEADER).read_bytes(), self.fixed)
        first = snapshot(root)
        self.apply(root)
        self.assertEqual(snapshot(root), first)

    def test_patch_orders(self):
        first = self.tree("android-first")
        second = self.tree("fix-first")
        # Reproduce an existing Android tree without the 1970773e backport.
        with patch.object(android, "patch_pipeline_handle", create=True):
            self.apply(first)
        self.assertEqual((first / HEADER).read_bytes(), self.original)
        self.apply(first)
        # Independently apply the upstream fix before the Android edits.
        (second / HEADER).write_bytes(self.fixed)
        self.apply(second)
        self.assertEqual(self.probe(second), "1/1/2")
        self.assertEqual(self.probe(first), "1/1/2")
        self.assertEqual(snapshot(first), snapshot(second))

    def test_reject_drift_before_writes(self):
        root = self.tree("drift")
        for data in (self.original + self.original, self.original.replace(b"fastHandle.load()", b"0"),
                     self.fixed.replace(b"baseHandle.load()", b"0")):
            (root / HEADER).write_bytes(data)
            before = snapshot(root)
            with self.assertRaisesRegex(RuntimeError, "dxvk_graphics.h"):
                self.apply(root)
            self.assertEqual(snapshot(root), before)


if __name__ == "__main__":
    unittest.main()
