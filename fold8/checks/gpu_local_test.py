"""Check the direct Vulkan probe and reject incomplete or mixed captures."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import gpu_local


CLASSIC = """gpu=Synthetic driver=0 extent=127x73 keep=0
KHR_local_read=0 dynamic=0 independentBlend=1 maxColorAttachments=8 period_ns=1
check sampled seed=13 pixels=9271 differing_bytes=0
check subpass seed=13 pixels=9271 differing_bytes=0
timing 1 0 subpass 0.25
timing 1 1 sampled 0.50
timing 1 2 sampled 0.70
timing 1 3 subpass 0.35
check sampled seed=97 pixels=9271 differing_bytes=0
check subpass seed=97 pixels=9271 differing_bytes=0
PASS
"""


class LocalRead(unittest.TestCase):
    def test_two_modes(self):
        stats = gpu_local.summarize(CLASSIC)
        self.assertEqual(stats["samples_per_mode"], 2)
        self.assertEqual(stats["median_ms"], {"sampled": 0.6, "subpass": 0.3})

    def test_reject_incomplete_or_unreliable(self):
        for log in (CLASSIC*2, CLASSIC[:-5], CLASSIC+"RC=1\n", CLASSIC.replace("dynamic=0", "dynamic=1"),
                    CLASSIC.replace("differing_bytes=0", "differing_bytes=1"),
                    CLASSIC.replace("0.25", "nan"), CLASSIC.replace("0.70", "0"),
                    CLASSIC.replace("timing 1 2", "timing 1 1"), "Validation Error\n"+CLASSIC):
            with self.assertRaises(ValueError):
                gpu_local.summarize(log)

    def test_device_series(self):
        lines = ["gpu=Turnip private_device driver=1 extent=2040x1540 keep=0",
                 "KHR_local_read=1 dynamic=1 independentBlend=1"]
        modes = ["sampled", "subpass", "local"]
        for seed in (13, 97):
            lines += [f"check {m} seed={seed} pixels=3141600 differing_bytes=0" for m in modes]
            if seed == 13:
                for r, order in enumerate(("120021", "201102", "012210", "120021"), 1):
                    lines += [f"timing {r} {i} {modes[int(m)]} {r}" for i, m in enumerate(order)]
        raw = "\n".join(lines+["PASS"])
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            for label in ("base", "keep", "bw", "bwkeep", "tile", "tilekeep"):
                text = raw.replace("keep=0", "keep=1") if label.endswith("keep") else raw
                (root/f"device-{label}.log").write_text(text)
            rows = gpu_local.series(root)
            self.assertEqual(len(rows), 6)
            self.assertNotIn("private_device", str(rows))
            self.assertEqual(rows[1]["local_median_ms"], "2.5000000")
            (root/"device-keep.log").write_text(raw)
            with self.assertRaisesRegex(ValueError, "keep=1"):
                gpu_local.series(root)

    @unittest.skipUnless(os.getenv("FOLD8_ANDROID_DXVK") and os.getenv("FOLD8_LOCAL_VULKAN")
                         and os.getenv("ANDROID_NDK_HOME"), "requires host Vulkan and NDK")
    def test_host_vulkan(self):
        headers = Path(os.environ["FOLD8_ANDROID_DXVK"])/"include/vulkan/include"
        with tempfile.TemporaryDirectory() as work:
            exe = Path(work)/"gpu-local-host"
            gpu_local.build(exe, host_headers=headers)
            for args in ([], ["--keep"], ["--classic"]):
                out = subprocess.check_output([exe, os.environ["FOLD8_LOCAL_VULKAN"], "--smoke", *args],
                                              stderr=subprocess.STDOUT, text=True, timeout=30)
                stats = gpu_local.summarize(out)
                self.assertEqual(stats["keep"], "--keep" in args)
                if "--classic" in args:
                    self.assertNotIn("local", stats["median_ms"])


if __name__ == "__main__":
    unittest.main()
