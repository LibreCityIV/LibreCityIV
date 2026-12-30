"""Cross-host checks of Linux packaging without executing a target binary."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import bundle


class BundleTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.out = root / "LibreCity IV"
        self.out.mkdir()
        self.opts = SimpleNamespace(target="linux", archive_tools=root / "archive tools",
                                    java=root / "java", python=root / "python", ndk=root / "ndk",
                                    tools=root / "tools", kit=root / "kit", catalog=True, modpack=None)
        for folder in (self.opts.java, self.opts.python, self.opts.ndk, self.opts.tools,
                       self.opts.archive_tools, self.opts.kit):
            folder.mkdir()
        self.reader = self.opts.archive_tools / "bsdtar"
        self.reader.touch(mode=0o755)
        (self.opts.archive_tools / "Notices").mkdir()
        (self.opts.archive_tools / "Notices/LICENSE").write_text("archive")
        (self.opts.java / "NOTICE").write_text("java")
        (self.opts.kit / "kit.json").write_text('{"files": {}}')

    def test_linux_host_libraries(self):
        (self.opts.ndk / "source.properties").write_text("Pkg.Revision = 28.2.13676358")
        (self.opts.tools / "source.properties").write_text("Pkg.Revision = 35.0.0")
        root = self.opts.ndk / "toolchains/llvm/prebuilt/linux-x86_64"
        (root / "sysroot/usr/lib/aarch64-linux-android").mkdir(parents=True)
        with patch.object(bundle, "copy") as copy:
            bundle.ndk_files(self.opts, self.out)
        ndk, tools = copy.call_args_list
        self.assertEqual(ndk.args[:2], (root, self.out / "ndk"))
        self.assertIn("bin/clang", ndk.args[2])
        self.assertIn("lib/libxml2.so.2", ndk.args[2])
        self.assertIn("lib64/libc++.so", tools.args[2])

    def test_linux_launcher_and_runtime(self):
        with patch.object(bundle, "ndk_files"), patch.object(bundle.launcher, "linux") as launch:
            bundle.assemble(self.opts, self.out)
        launch.assert_called_once_with(self.out)
        self.assertTrue((self.out / "archive-tools/bsdtar").stat().st_mode & 0o111)
        self.assertEqual((self.out / "archive-tools/Notices/LICENSE").read_text(), "archive")
        self.assertEqual((self.out / "java/NOTICE").read_text(), "java")
        self.assertTrue((self.out / "mods/Credits.txt").is_file())

    def test_require_archive_reader(self):
        self.reader.unlink()
        with self.assertRaisesRegex(ValueError, "bsdtar"):
            bundle.assemble(self.opts, self.out)

    def test_reject_host_links(self):
        link = self.opts.archive_tools / "Notices/extra"
        try:
            link.symlink_to(self.opts.java / "NOTICE")
        except OSError as exc:
            self.skipTest(str(exc))
        with self.assertRaisesRegex(ValueError, "symlink"):
            bundle.assemble(self.opts, self.out)
        link.unlink()
        (self.opts.java / "extra").symlink_to(self.reader)
        with self.assertRaisesRegex(ValueError, "JRE symlink"):
            bundle.assemble(self.opts, self.out)
