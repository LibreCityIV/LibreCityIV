import io
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import alpha_samples


class Coverage(unittest.TestCase):
    def test_join(self):
        def parse(text):
            return alpha_samples.read(io.StringIO("frame,ordinal,status,samples\n" + text))

        data = "8,4,ok,5\n8,3,ok,0\n8,6,timeout,0\n8,5,ok,20\n9,5,ok,777\n"
        rows = parse(data)
        check = alpha_samples.before_tree
        self.assertEqual(check(rows, 8, 3, 6, [3, 4]), (5, 25))
        self.assertEqual(check(rows, 8, 3, 6, [3]), (0, 25))
        for start, end, selected in ((2, 6, [4]), (3, 7, [4]), (3, 4, []),
                                     (3, 6, [5, 5]), (3, 6, [6])):
            with self.assertRaises(ValueError):
                check(rows, 8, start, end, selected)
        for row in ("8,4,ok,1", "8,7,ok,-1", "8,7,ok,4294967296", "8,7,ok", "0,7,ok,5"):
            with self.assertRaises(ValueError):
                parse(data + row)

    @unittest.skipUnless(shutil.which("clang++"), "requires clang++")
    def test_native(self):
        with tempfile.TemporaryDirectory() as work:
            exe = Path(work) / "samples"
            source = Path(__file__).with_name("alpha_samples.cpp")
            subprocess.run(["clang++", "-std=c++20", "-O1", "-fsanitize=address,undefined",
                            "-fno-sanitize-recover=all", source, "-o", exe], check=True)
            subprocess.run([exe], cwd=work, check=True)
