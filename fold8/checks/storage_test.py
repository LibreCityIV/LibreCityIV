import fcntl
import os
from pathlib import Path
import tempfile
import unittest

from storage import clean


class StorageTest(unittest.TestCase):
    def test_retention(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp).resolve()
            lock = out / ".build.lock"
            lock.touch()
            (out / "fold8-ce.apk").write_bytes(b"0")
            for i in range(7):
                d = out / "symbols" / f"{i:040x}"
                d.mkdir(parents=True)
                for name in ("fold8-ce.apk", "libgta4recomp.so"):
                    p = d / name
                    p.write_text(str(i))
                    if i < 6:
                        os.utime(p, (i, i))
                if i == 1:
                    (d / ".keep").touch()
                if i == 2:
                    p.unlink()
                    p.symlink_to(out / "fold8-ce.apk")
            with lock.open() as handle:
                fcntl.flock(handle, fcntl.LOCK_EX)
                with self.assertRaises(BlockingIOError):
                    clean(out, True)
            self.assertEqual(clean(out), 4)
            self.assertEqual(clean(out, True), 4)
            self.assertEqual(clean(out), 0)
            for i in range(7):
                d = out / "symbols" / f"{i:040x}"
                self.assertEqual((d / "fold8-ce.apk").exists(), i not in (3, 4))
            self.assertEqual((out / "fold8-ce.apk").read_bytes(), b"0")
