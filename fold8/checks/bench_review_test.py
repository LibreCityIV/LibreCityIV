"""Portable checks of the offline design, including negative examples from the Fold8 archive."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import bench_review as review
import engine_bench


class BenchReview(unittest.TestCase):
    def setUp(self):
        self.catalog = engine_bench.plan()
        self.report = review.review(self.catalog)
        self.scenes = {s["case"]: s for s in self.report["scenes"]}
        self.step = self.scenes["step"]

    def test_archive(self):
        self.assertFalse(self.report["device_execution"])
        self.assertEqual((self.report["runs"], self.report["frames"]), (8, 24))
        self.assertEqual(len(self.report["prior_aborts"]), 1)
        self.assertEqual(set(self.scenes), set(self.catalog["cases"]))
        for name, result in dict(step="missed_puddle", wheel="no_final_rgb", drying="before_drying",
                                 gusts="wind_mismatch", getup="clear_path").items():
            rows = self.scenes[name]["archive"]
            self.assertIn(result, rows[-1]["reasons"])
            self.assertTrue(all("no_event_window" in row["reasons"] for row in rows))
        self.assertIn("selector_skipped", self.scenes["getup"]["archive"][0]["reasons"])
        self.assertIn("phase_mismatch", self.scenes["gusts"]["archive"][0]["reasons"])

    def test_plan_identity(self):
        self.assertEqual(review.review(self.catalog, "step")["scenes"], [self.step])
        self.assertEqual(self.step["marker"], self.scenes["wheel"]["marker"])
        self.assertNotEqual(self.step["recipe_sha256"], self.scenes["wheel"]["recipe_sha256"])
        shot = deepcopy(self.step["shot"])
        shot["marks_ms"][-1] += 1
        self.assertNotEqual(review.compile_shot("step", shot, self.catalog)["recipe_sha256"],
                            self.step["recipe_sha256"])
        for scene in self.scenes.values():
            self.assertEqual([x["enabled"] for x in scene["series"]], [[], [], [scene["marker"]], []])
        self.catalog["order"].reverse()
        with self.assertRaises(ValueError):
            review.review(self.catalog)

    def test_invalid_recipe(self):
        for field, value in [("window_ms", [0, 1000]), ("marks_ms", [-5, -5, 0, 10]),
                             ("marks_ms", [-5, 0, True]), ("marks_ms", [-5, 0, 99999]),
                             ("marks_ms", [-1, 1, 20]), ("views", ["one"]),
                             ("needs", ["../test"]), ("search", []), ("cue", " ")]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                review.validate(dict(self.step["shot"], **{field: value}))

    def test_search_budget(self):
        policy = lambda *events: review.route(self.step, events)
        self.assertEqual(policy("miss"), dict(action="scout", candidate=0, attempt=2))
        self.assertEqual(policy("miss", "miss"), dict(action="scout", candidate=1, attempt=1))
        self.assertEqual(policy(*["miss"]*4)["action"], "no_site")
        self.assertEqual(policy("miss", "found")["arm"], "A0")
        self.assertEqual(policy("found", "A0", "A1")["arm"], "B")
        self.assertEqual(policy("found", "A0", "A1", "B")["arm"], "A2")
        self.assertEqual(policy("found", *review.SERIES)["action"], "analyse")
        with self.assertRaises(ValueError):
            policy("found", "A0", "B")

    def test_never_select_a_new_B_by_result(self):
        start = ["found", "A0", "A1"]
        for reason in ("obstructed", "incomplete", "input_drift", "miss"):
            self.assertEqual(review.route(self.step, start+[reason])["action"], "reject_block")
        failed = review.route(self.step, start+["no_effect"])
        self.assertEqual(failed["action"], "record_failure")
        self.assertTrue(failed["verify_return"])
        for reason in ("budget", "thermal", "unavailable"):
            self.assertEqual(review.route(self.step, start+[reason])["action"], "defer")
        for reason in ("restore_unknown", "owner_changed"):
            self.assertEqual(review.route(self.step, start+["no_effect", reason])["action"], "recover")

    def test_unknown_profile_and_wrong_arm(self):
        with tempfile.TemporaryDirectory() as work:
            for field, value in [("restored", False), ("arm", "stock"), ("apk_sha256", "new")]:
                data = json.loads(review.EVIDENCE.read_bytes())
                data["runs"]["wet1"][field] = value
                path = Path(work) / "data.json"
                path.write_text(json.dumps(data))
                with patch.object(review, "EVIDENCE", path), self.assertRaises(ValueError):
                    review.review(self.catalog)

    def test_offline_gallery(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "review.html"
            self.step["shot"]["title"] = "</script><script>unexpected"
            review.gallery(self.report, path)
            html = path.read_text(encoding="utf-8")
            self.assertNotIn("/*REPORT*/", html)
            self.assertNotIn("<script>unexpected", html)
            self.assertNotIn(str(review.HERE), html)
            with self.assertRaises(FileExistsError):
                review.gallery(self.report, path)
            with self.assertRaises(ValueError):
                review.gallery(self.report, review.HERE / "unused.html")


if __name__ == "__main__":
    unittest.main()
