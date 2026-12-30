"""Exercise Linux packaging without downloading or running an interpreter."""
import io
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import python_dist


def runtime():
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as archive:
        for path in ("bin/python3.14", "lib/tcl9.0/init.tcl", "lib/tk9.0/tk.tcl",
                     "lib/libtcl9.0.so", "lib/libtcl9tk9.0.so",
                     "lib/python3.14/lib-dynload/_tkinter.cpython-314-x86_64-linux-gnu.so",
                     "lib/python3.14/site-packages/pip/__init__.py"):
            member = tarfile.TarInfo("python/" + path)
            member.mode = 0o755 if path.startswith("bin/") else 0o644
            archive.addfile(member)
    buf.seek(0)
    return buf


def wheel(path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr(path, b"")
    buf.seek(0)
    return buf


class LinuxRuntimeTests(unittest.TestCase):
    def test_prepare(self):
        downloads = [runtime(), wheel("pefile.py"), wheel("capstone/lib/libcapstone.so")]
        with tempfile.TemporaryDirectory() as temp, \
                patch.object(python_dist, "download", side_effect=downloads) as fetch, \
                patch.object(python_dist.platform, "system", return_value="Darwin"):
            root = Path(temp).resolve() / "Portable Python"
            python_dist.prepare(root, "linux")
            self.assertIn("x86_64-unknown-linux-gnu", fetch.call_args_list[0].args[0])
            self.assertEqual(fetch.call_args_list[-1].args, python_dist.CAPSTONE["linux"])
            self.assertTrue((root / "bin/python3").is_file())
            packages = root / "lib/python3.14/site-packages"
            self.assertTrue((packages / "capstone/lib/libcapstone.so").is_file())
            self.assertFalse((packages / "pip").exists())
            (root / "lib/libtcl9tk9.0.so").unlink()
            with self.assertRaisesRegex(ValueError, "libtcl9tk9"):
                python_dist.check(root, "linux", packages)
