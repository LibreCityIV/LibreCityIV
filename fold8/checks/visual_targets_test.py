"""Synthetic metadata and events only. No PE libraries or game required."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import visual_targets as visual


class VisualTargetsTests(unittest.TestCase):
    def test_candidates_from_local_metadata(self):
        tables = [dict(class_name=name, methods=["0x00001000", f"0x{0x1100+i:08X}"])
                  for i, name in enumerate(visual.CLASSES)]
        cfg = dict(image_base="0x00001000", functions={t["methods"][1]: {} for t in tables})
        inputs = {"GTAIV_cfg.json": cfg, "rtti_seeds.json": dict(vtables=tables)}
        with patch.object(visual.ce_cfg, "metadata", side_effect=inputs.__getitem__):
            report = visual.targets()
        self.assertNotIn("rain", report)
        self.assertEqual((report["tables"], report["slots"]), (4, 8))
        rows = {(r["name"], r["slot"], r["rva"]) for r in report["candidates"]}
        self.assertEqual(rows, {(name, 1, f"0x{0x100+i:08X}") for i, name in enumerate(visual.CLASSES.values())})
        for row in report["candidates"]:
            self.assertEqual(int(row["va"], 16), 0x00400000 + int(row["rva"], 16))

    def test_shared_method_is_not_a_candidate(self):
        cfg = {"image_base": "0x1000", "functions": {"0x1100": {}}}
        tables = [dict(class_name=k, methods=["0x1100"]) for k in visual.CLASSES]
        with self.assertRaisesRegex(ValueError, "RTTI"):
            visual.candidates(tables, cfg, visual.CE_BASE)

    def test_named_direct_calls_and_rebase(self):
        events = [("push", "platform", 1), ("call", 100, 2),
                  ("push", None, 3), ("push", "emitter", 4), ("call", 200, 5),
                  ("push", "render", 6), ("call", 300, 7)]
        result = visual.rain_calls(events, 0xD90000)
        self.assertEqual(result["va"], "0x015B60F0")
        self.assertEqual(result["calls"][1]["site"]["va"], "0x00D90005")
        self.assertEqual(result["calls"][2]["target"]["rva"], "0x0000012C")
        for bad in (events[:-1], events + events, events[2:] + events[:2],
                    events[:1] + [("other", None, 2)] + events[1:],
                    events[:-1] + [("call", None, 7)]):
            with self.subTest(events=bad), self.assertRaises(ValueError):
                visual.rain_calls(bad, visual.CE_BASE)
        with self.assertRaises(ValueError):
            visual.rain_calls(events, 0xFFFFFFFF)

    def test_reject_wrong_or_changed_exe_before_optional_imports(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "sample"
            path.write_bytes(b"synthetic")
            with self.assertRaisesRegex(ValueError, "verified"):
                visual.check_rain(path, {}, visual.CE_BASE)
            with patch.object(visual.ce, "check_exe", return_value={"ok": True}):
                with self.assertRaisesRegex(ValueError, "changed"):
                    visual.check_rain(path, {}, visual.CE_BASE)


if __name__ == "__main__":
    unittest.main()
