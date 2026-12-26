"""Synthetic packed BGRA8 replays and scalar flipbooks. No device input."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

import visual_compare as vc


class CompareTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.post = root / "7.post"
        self.a, self.b, self.control = (root / f"7-{tag}.raw"
                                       for tag in ("tone_out", "bloom", "control"))
        self.post.write_text("".join(
            f"6,{tag},1234abcd,2,2,21,1,8,4,00000000\n"
            for tag in ("tone_out", "bloom", "control")))
        self.mask = root / "mask.raw"
        self.mask.write_bytes(bytes([0, 1, 0, 255]))
        self.a.write_bytes(bytes(16))
        self.control.write_bytes(bytes(16))
        self.b.write_bytes(bytes(4) + bytes([20, 1, 0, 42]) + bytes(4) + bytes([0, 0, 8, 0]))

    def raw(self, frame=7, camera="cam"):
        return ["raw", "--size", 2, 2, "--a", self.a, 7, "cam",
                "--b", self.b, frame, camera, "--restore", self.control, 7, "cam",
                "--mask", self.mask]

    def replay(self):
        return ["post", self.post, "bloom", "--rect", 1, 0, 1, 2]

    def run_cli(self, args, expected=0):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = vc.main(list(map(str, args)))
        self.assertEqual(code, expected)
        return json.loads(output.getvalue())

    def invalid(self, args, reason):
        error = io.StringIO()
        with contextlib.redirect_stderr(error), self.assertRaises(SystemExit) as exc:
            vc.main(list(map(str, args)))
        self.assertEqual(exc.exception.code, 2)
        self.assertIn(reason, error.getvalue())

    def test_packed_rect_and_mask_agree(self):
        result = self.run_cli(self.raw())
        self.assertEqual(result, dict(frame=7, target_pixels=2, changed_rgb=2, max_rgb=20,
                                      max_alpha=42, outside_max=0, restored=True, ok=True))
        self.assertEqual(self.run_cli(self.replay()), dict(result, draw=6, variant="bloom"))

    def test_no_visible_change_and_alpha_only(self):
        for alpha in (0, 12):
            self.b.write_bytes(bytes(7) + bytes([alpha]) + bytes(8))
            result = self.run_cli(self.raw(), 1)
            self.assertEqual((result["changed_rgb"], result["max_alpha"]), (0, alpha))

    def test_change_in_background(self):
        for index in range(4):
            image = bytearray(self.b.read_bytes())
            image[index] = index + 1
            self.b.write_bytes(image)
            result = self.run_cli(self.replay(), 1)
            self.assertEqual(result["outside_max"], index + 1)
            self.assertTrue(result["restored"])

    def test_failed_or_missing_return(self):
        args = self.raw()
        args[args.index(self.control)] = self.a
        self.invalid(args, "separate return")
        self.control.write_bytes(bytes(15) + b"\1")
        self.assertFalse(self.run_cli(self.raw(), 1)["restored"])
        self.control.write_bytes(bytes(15))
        self.invalid(self.raw(), "invalid length")
        self.control.unlink()
        self.invalid(self.replay(), self.control.name)

    def test_mismatch_and_bad_mask(self):
        self.invalid(self.raw(frame=9), "different source frames")
        self.invalid(self.raw(camera="other"), "camera mismatch")
        self.invalid(self.replay()[:-4] + [1, 1, 2, 1], "invalid rectangle")
        for data in ([0], [0, 1, 2, 0]):
            self.mask.write_bytes(bytes(data))
            self.invalid(self.raw(), "invalid mask")
        for value in (0, 255):
            self.mask.write_bytes(bytes([value] * 4))
            self.invalid(self.raw(), "need both")

    def test_post_rejects_mixed_draws_and_incomplete_readback(self):
        original = self.post.read_text()
        for text, reason in (
                (original.replace("6,bloom", "8,bloom"), "different draws"),
                (original.replace(",21,", ",35,"), "unsupported format"),
                (original.replace(",8,4,", ",16,4,"), "unsupported format"),
                (original.replace("00000000", "80004005"), "invalid readback"),
                (original + original, "duplicate"),
                (original.split("6,control")[0], "missing")):
            self.post.write_text(text)
            self.invalid(self.replay(), reason)

    def test_linear_seam_and_steps(self):
        result = self.run_cli(["phase", 0, 64, 128, "--steps", 4])
        self.assertEqual(result["fixed"], dict(max_seam=64, max_step=64))
        self.assertEqual(result["linear"], dict(max_seam=0, max_step=16))
        # A pulse hidden by the fixed average is not a reduction in peak step.
        pulse = vc.phase([0, 60, 0], 3)
        self.assertEqual(pulse["fixed"]["max_step"], 0)
        self.assertEqual(pulse["linear"]["max_step"], 20)
        self.invalid(["phase", 0, 1], "need two")
        self.invalid(["phase", 0, 1, 2, "--steps", 0], "positive steps")
        self.invalid(["phase", 0, "nan", 2], "expected scalar")


if __name__ == "__main__":
    unittest.main()
