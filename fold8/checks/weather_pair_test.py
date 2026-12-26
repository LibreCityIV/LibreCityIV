"""Verify the six-phase ordering, measurements and offline viewer without game data."""
from importlib.util import find_spec
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import weather_pair as wp


class WeatherPair(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        trace = self.root / "trace"
        trace.mkdir()
        for i in range(6):
            for j in range(3):
                (trace / f"shot-{i}-{j}.p6").write_bytes(b"x")

    def test_exact_inputs(self):
        groups = wp.sources(self.root)
        self.assertEqual(groups[5][2].name, "shot-5-2.p6")
        excess = self.root / "trace/shot-6-0.p6"
        excess.write_bytes(b"x")
        with self.assertRaises(ValueError):
            wp.sources(self.root)
        excess.unlink()
        groups[2][1].unlink()
        with self.assertRaises(ValueError):
            wp.sources(self.root)
        groups[2][1].symlink_to(groups[0][0])
        with self.assertRaises(ValueError):
            wp.sources(self.root)

    def test_template(self):
        page = self.root / "output.html"
        with patch.object(wp, "png", side_effect=lambda p: p.name):
            wp.gallery(self.root, {"mode": "gusts"}, page)
            with self.assertRaises(FileExistsError):
                wp.gallery(self.root, {}, page)
            with self.assertRaises(ValueError):
                wp.gallery(self.root, {}, Path(__file__).with_suffix(".html"))
        html = page.read_text()
        self.assertEqual(html.count(".p6"), 18)
        self.assertNotIn(str(self.root), html)
        self.assertNotIn("/*REPORT*/", html)
        self.assertNotIn("/*IMAGES*/", html)

    @unittest.skipUnless(find_spec("numpy") and find_spec("cv2"), "optional OpenCV")
    def test_measurements(self):
        import numpy as np

        with self.assertRaises(ValueError):
            wp.analyze(self.root, "drying")
        base = np.full((wp.framing.HEIGHT, wp.framing.WIDTH), 12, dtype=np.uint8)
        changed = base.copy()
        wp.region(changed, wp.ROAD)[:] = 15
        wp.region(changed, wp.FACADE)[:] = 10
        with patch.object(wp.framing, "read", side_effect=[base]*3 + [changed]*3
                          + [base]*3 + [changed]*3 + [base]*6):
            result = wp.analyze(self.root, "drying")
        self.assertEqual(result["delta_b_minus_a"], [3, 3, 0])
        self.assertEqual(result["facade_delta"], [-2, -2, 0])
        self.assertEqual(result["control_range"], 0)
        moving = changed.copy()
        wp.region(moving, wp.ROAD)[:, :80] = 50
        with patch.object(wp.framing, "read", side_effect=[base]*3 + [changed, moving, changed]
                          + [base]*3 + [changed]*3 + [base]*6):
            occluded = wp.analyze(self.root, "drying")
        self.assertEqual(occluded["delta_b_minus_a"], [None, 3, 0])
        self.assertTrue(occluded["phases"][1]["unstable"])
        with patch.object(wp.framing, "read", return_value=base):
            missing = wp.analyze(self.root, "gusts")
        self.assertEqual(missing["delta_b_minus_a"], [None]*3)
        self.assertIsNone(missing["control_range"])


if __name__ == "__main__":
    unittest.main()
