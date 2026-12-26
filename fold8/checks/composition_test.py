"""Use FOLD8_RATE1 and TRACE_PROCESSOR for the private trace regression."""
import json
import os
from pathlib import Path
import tempfile
import unittest

import composition


HERE = Path(__file__).resolve().parent
SURFACE = "a22 SurfaceView[com.gta4recomp.fold8/com.gta4recomp.MainActivity]@0(BLAST)#92"
WINDOW = "X++ window#134"
BOOT = 1 << 56
MS = 1_000_000
CLOCK = [dict(ticks=2, off=-BOOT, drift=19, lost=0)]


def frame(n, gpu="1", surface=False):
    return dict(token=n, shown=BOOT+n*33*MS+7, display=int(not surface), gpu=gpu, jank="None")


def event(n, name, dt, parent="", duration=0):
    return dict(ts=BOOT+(n*33+dt)*MS, dur=duration*MS, name=name, parent=parent)


def composition_events(n, layer):
    return [event(n, f"commit {n}", -8, duration=2),
            event(n, f"latchBuffer {layer} - {100+n}", -7),
            event(n, f"composite {n}", -5, duration=4),
            event(n, "DrawLayer: " + layer, -4, "drawLayersInternal for  (4567)"),
            event(n, "DrawLayer: " + layer, -3, "drawLayersInternal for RegionSampling,  (4567)"),
            event(n, "DrawLayer: " + layer, -2, "drawLayersInternal for ScreenCapture,  (4567)")]


def counter(n, value, display=4567):
    return dict(ts=BOOT+(n*33-4)*MS, name=f"hasClientComposition  ({display})", value=value)


class CompositionTest(unittest.TestCase):
    def test_only_the_inner_game_display(self):
        events = composition_events(1, SURFACE) + composition_events(2, SURFACE)
        result = composition.summarize(SURFACE, [66*MS], CLOCK, [frame(1), frame(2)],
                                       events, [counter(1, 1), counter(2, 1)])
        self.assertEqual(result["target_latch_matches"], 1)
        self.assertEqual(result["target_token_matches"], 1)
        self.assertEqual(result["display_gpu_yes"], 1)
        self.assertEqual(result["max_display_skew_ns"], 7)
        self.assertEqual(result["game_draws_with_client_active"], 1)
        self.assertEqual(result["trace"]["target_display_draws"], 2)
        self.assertEqual(result["trace"]["target_draws_excluded"], {"ScreenCapture": 2, "RegionSampling": 2})
        self.assertNotIn(SURFACE, json.dumps(result))

    def test_sampling_without_any_display_draw(self):
        events = composition_events(1, WINDOW)
        del events[3]
        result = composition.summarize(WINDOW, None, CLOCK, [frame(1, "0")], events, [counter(1, 0)])
        self.assertIsNone(result["game_draws"])
        self.assertIn("game_display_DrawLayer", result["missing"])
        self.assertEqual(result["display_gpu_no"], 1)
        self.assertEqual(result["display_client_active"], 0)
        self.assertEqual(result["trace"]["target_draws_excluded"]["RegionSampling"], 1)

    def test_xplus_tokens_without_gfx(self):
        result = composition.summarize(WINDOW, None, CLOCK,
            [frame(1), frame(2, "0"), frame(2, surface=True)], [], [])
        self.assertEqual(result["matched"], 1)
        self.assertEqual(result["target_surface_matches"], 1)
        self.assertEqual(result["display_gpu_no"], 1)
        self.assertIsNone(result["display_client_active"])
        self.assertIsNone(result["game_draws"])
        self.assertIn("latchBuffer", result["missing"])

    def test_unavailable_evidence_is_explicit(self):
        result = composition.summarize(SURFACE, [33*MS, 66*MS], CLOCK, [frame(1, "[NULL]")], [], [])
        self.assertEqual(result["matched"], 1)
        self.assertEqual(result["display_gpu_unknown"], 1)
        self.assertIn("incomplete_latency_match", result["missing"])
        self.assertIn("incomplete_game_token_match", result["missing"])
        self.assertIsNone(result["display_gpu_no"])
        empty = composition.summarize(WINDOW, None, CLOCK, [], [], [])
        self.assertIn("matched_game_displays", empty["missing"])
        self.assertIsNone(empty["stuffing"])

    def test_wrong_layer_and_ambiguity(self):
        slices = composition_events(1, SURFACE+"1")
        result = composition.summarize(SURFACE, None, CLOCK, [frame(1)], slices, [])
        self.assertEqual(result["matched"], 0)
        with self.assertRaises(ValueError):
            composition.query("unused", "X++ window#1' OR true", "unused")
        with self.assertRaises(ValueError):
            composition.summarize(WINDOW, None, [dict(CLOCK[0], lost=2)], [], [], [])
        with self.assertRaises(ValueError):
            composition.summarize(WINDOW, None, CLOCK, [frame(1), frame(1)], [], [])
        with self.assertRaises(ValueError):
            composition.summarize(WINDOW, [33*MS], CLOCK, [frame(1), dict(frame(1), token=2)], [], [])
        with self.assertRaises(ValueError):
            composition.summarize(WINDOW, None, CLOCK, [], [], [counter(1, 1), counter(2, 1, 99)])

    def test_hwc_only_for_the_exact_layer(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "hwc.txt"
            path.write_text(f" - Output Layer 0xabcdef({WINDOW})\n"
                            "    forceClientComposition=false clearClientTarget=false\n"
                            "    hwc: layer=0x9 composition=DEVICE (2)\n")
            self.assertIsNone(composition.hwc_snapshot(path, WINDOW+"1"))
            self.assertEqual(composition.hwc_snapshot(path, WINDOW),
                             dict(composition="DEVICE", force_client=False))

    def test_public_summary(self):
        data = json.loads((HERE.parent / "evidence/composition-rate1.json").read_text())
        self.assertGreater(data["matched"], 0)
        for field in ("latency_samples", "target_latch_matches", "display_gpu_yes",
                      "game_draws_with_client_active"):
            self.assertEqual(data[field], data["matched"])
        self.assertNotIn("SurfaceView[", json.dumps(data))

    @unittest.skipUnless(os.getenv("FOLD8_RATE1"), "private rate1 trace not configured")
    def test_saved_rate1(self):
        result = composition.analyze(Path(os.environ["FOLD8_RATE1"]),
                                     os.getenv("TRACE_PROCESSOR", "trace_processor_shell"))
        self.assertEqual(result, json.loads((HERE.parent / "evidence/composition-rate1.json").read_text()))


if __name__ == "__main__":
    unittest.main()
