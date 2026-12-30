"""Exercise real CE handles, mappings, guest memory and save publication."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent


def run_probe(source, *, core="mem.c"):
    with tempfile.TemporaryDirectory() as work:
        exe = Path(work) / "probe"
        strip = "-Wl,-dead_strip" if sys.platform == "darwin" else "-Wl,--gc-sections"
        subprocess.run(["clang", "-O1", "-std=gnu11", "-DGTA4_FOLD8_CE=1", "-fvisibility=hidden",
                        "-ffunction-sections", "-fdata-sections", strip, "-pthread",
                        "-fsanitize=undefined", "-fno-sanitize-recover=all",
                        HERE / "audit" / source, HERE.parents[1] / "runtime/core" / core,
                        "-o", exe], check=True, timeout=60)
        result = subprocess.run([exe], cwd=work, env={"HOME": work, "TMPDIR": work},
                                capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise AssertionError(f"{source} exited {result.returncode}\n{result.stdout}{result.stderr}")
        return result.stdout


@unittest.skipUnless(sys.platform == "darwin" and shutil.which("clang"), "macOS CE host probe")
class SlotViewsTests(unittest.TestCase):
    def test_publication_waits_for_writable_references(self):
        self.assertIn("Premature publications: 0/2", run_probe("slot_views.c"))

    def test_tracking_limits(self):
        output = run_probe("tracking.c")
        self.assertIn("VirtualAlloc 4095/4096/4097", output)
        self.assertIn("MapViewOfFile 511/512/513", output)
        self.assertIn("one descriptor and shutdown passed", output)

    def test_guest_stack_recovery(self):
        self.assertIn("Guest stacks returned", run_probe("stacks.c", core="tls_seh.c"))

    def test_entity_link_eviction_excludes_other_threads(self):
        run_probe("entity_links.c")


if __name__ == "__main__":
    unittest.main()
