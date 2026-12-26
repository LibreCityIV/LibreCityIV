"""Portable checks of the IV diagnostic report. No ADB or CE data."""
from importlib.util import find_spec
import json
from pathlib import Path
import unittest

import iv_trial as trial


def report(arm, *lines, expected_wet=0):
    log = [f"weather reflections={int(arm=='drying')} gusts={int(arm=='gusts')}",
           f"event=ripple_start enabled={int(arm=='ripples')}",
           f"getup_start enabled={int(arm=='getup')}", *lines]
    events = trial.parse("I IvTrial  : " + msg for msg in log)
    return trial.summarize(events, arm, 100, 5000, expected_wet)


class Trial(unittest.TestCase):
    def test_device_evidence(self):
        evidence = Path(__file__).resolve().parents[1] / "evidence" / "iv-features-fold.json"
        runs = json.loads(evidence.read_text())["runs"]
        for control, feature in [("stock1", "gust1"), ("stock1", "wet1"),
                                 ("stock2", "ripple1"), ("stock2", "getup1"), ("stock3", "getup2")]:
            a, b = runs[control], runs[feature]
            self.assertEqual(a["apk_sha256"], b["apk_sha256"])
            self.assertEqual(a["arm"], "stock")
            for r in (a, b):
                self.assertTrue(r["restored"])
                self.assertEqual(len(set(r["frames"])), 3)
                self.assertGreater(r["rain_samples"], 0)
                self.assertEqual(r["rain_z"], [-25])
                self.assertEqual(r["rain_xy_changed"], r["rain_samples"] if r["arm"] == "gusts" else 0)
        self.assertEqual(runs["stock1"]["drying"]["held"], 0)
        self.assertGreater(runs["wet1"]["drying"]["held"], 0)
        for name, count in (("stock2", 0), ("ripple1", 1)):
            r = runs[name]
            self.assertEqual(r["water"]["wheels"], 4)
            self.assertGreater(sum(r["walk_materials"].values()), 0)
            self.assertEqual(r["player_water_steps"], 0)
            self.assertEqual([x["frame"] for x in r["d3d9"]["frames"]], r["frames"])
            self.assertEqual([x["draws"] for x in r["d3d9"]["frames"]], [count]*3)
        self.assertEqual(runs["getup1"]["motion"]["tests"][0]["guard"], "task")
        motion = runs["getup2"]["motion"]
        self.assertTrue(motion["control_at_last_sample"])
        self.assertEqual(motion["tests"][-1]["sweep"], "1")
        self.assertEqual(motion["stock"], ["5e"])
        self.assertEqual(motion["final"], motion["stock"])

    @unittest.skipUnless(find_spec("cv2"), "optional OpenCV")
    def test_streak_angles(self):
        import cv2
        import numpy as np
        import iv_rain_lines
        frames = np.zeros((3, 300, 1000), dtype=np.uint8)
        frames[:, :20, :] = 52
        self.assertEqual(iv_rain_lines.estimate(frames), [dict(streaks=0)] * 3)
        for i, frame in enumerate(frames):
            for x in range(10, 980, 25):
                y = 30 + 70*i
                cv2.line(frame, (x, y), (x+10, y+30), 10, 2)
        for row in iv_rain_lines.estimate(frames):
            self.assertEqual(row["streaks"], 39)
            self.assertAlmostEqual(row["degrees_q25_q50_q75"][1], 18.435, delta=.5)

    def test_gusts(self):
        row = "rain ms=4000 mission=0 x=0 y=1 z=-25 out_x=3 out_y=1 out_z=-25"
        self.assertEqual(report("gusts", row)["rain_peak_delta"], 3)
        self.assertIsNone(report("stock")["rain_peak_delta"])
        for arm, bad in [("stock", row), ("gusts", row.replace("out_z=-25", "out_z=-22")),
                         ("gusts", row.replace("out_x=3", "out_x=nan"))]:
            with self.assertRaises(ValueError):
                report(arm, bad)

    def test_startup(self):
        events = trial.parse(["I IvTrial: weather reflections=0 gusts=0",
                              "I IvTrial: event=ripple_start enabled=0",
                              "I IvTrial: getup_start enabled=0"])
        trial.startup(events, "stock")
        with self.assertRaises(ValueError):
            trial.startup(events, "ripples")
        with self.assertRaises(ValueError):
            report("getup", "getup_start enabled=1")

    def test_step_only(self):
        def read(contact="", draw=""):
            lines = ["weather reflections=0 gusts=0", "event=ripple_start enabled=1 steps_only=1",
                     "getup_start enabled=0", "event=ripple_contact ms=130 wheel=1 source=2 fx=e82a4583 "
                     "material=0 active=0 result=off"]
            if contact:
                lines.append("event=ripple_contact ms=5010 wheel=0 " + contact)
            if draw:
                lines.append("event=ripple_submit ms=5020 " + draw)
            events = trial.parse("IvTrial: " + r for r in lines)
            return trial.summarize(events, "ripples", 100, 5000, 1)
        self.assertEqual(read()["water"]["wheel_events"], {"off": 1})
        read("fx=00000000 material=97 active=1 result=created", "wheels=0 feet=1 total=1")
        for contact in ("fx=563982d5 material=97", "fx=00000000 material=98"):
            with self.assertRaises(ValueError):
                read(contact+" active=1 result=created")
        with self.assertRaises(ValueError):
            read(draw="wheels=1 feet=0 total=1")

    def test_wheel(self):
        wheel = "event=ripple_contact ms=4700 wheel=1 source=1 result=created active=1"
        draw = "event=ripple_submit ms=4810 wheels=1 feet=0 total=2 vertices=12"
        ok = report("ripples", wheel, wheel.replace("created", "duplicate"), draw, expected_wet=2)
        self.assertEqual(ok["water"]["wheel_submits"], 1)
        self.assertEqual((ok["water"]["wheel_vertices"], ok["water"]["submitted_vertices"]), (6, 12))
        self.assertEqual(ok["water"]["wheel_events"], {"created": 1, "duplicate": 1})
        for row, n in [(draw, 2), (draw.replace("12", "6"), 1)]:
            with self.assertRaises(ValueError):
                report("ripples", wheel, row, expected_wet=n)
        with self.assertRaises(ValueError):
            report("stock", wheel, expected_wet=1)

    def test_dry(self):
        rows = ["after ms=5000 actors=0 dry=1", "dry_start ms=5500 wet=1",
                "reflection ms=6500 mission=0 wet=0 original=0 result=.2",
                "wetpass ms=6600 mission=0 wet=0 original=0 result=1 resources=1",
                "dry_end ms=22500 wet=0 crossed=6500"]
        ok = report("drying", *rows)["drying"]
        self.assertEqual((ok["held"], ok["changed"], ok["first_poll_below_ms"]), (1, 1, 1000))
        self.assertEqual(ok["levels"][0]["result"], .2)
        with self.assertRaises(ValueError):
            report("stock", *rows)
        with self.assertRaises(ValueError):
            report("drying", *rows[:-1])

    def test_getup(self):
        rows = ["after ms=5000 actors=1 dry=0", "walk ms=5500", "fall ms=15500 accepted=1",
                "actor ms=15800 ragdoll=1 rising=0 control=0",
                "getup ms=17000 stock=5c", "getup ms=17000 final=5d",
                "actor ms=20000 ragdoll=0 rising=0 control=1", "recovered ms=23000"]
        motion = report("getup", *rows)["motion"]
        self.assertEqual(motion["down_samples"], 1)
        self.assertEqual(motion["final"], ["5d"])
        self.assertTrue(motion["control_at_last_sample"])
        with self.assertRaises(ValueError):
            report("getup", *rows[:-1])
        with self.assertRaises(ValueError):
            report("stock", *rows)
        with self.assertRaises(ValueError):
            report("getup", *rows, "getup ms=17000 enabled=0 skip=guard")

    def test_pedestrians_do_not_count_as_player(self):
        events = ["after ms=5000 actors=1 dry=0", "walk ms=5100", "fall ms=15000 accepted=1",
                  "event=step_raw ms=5200 player=1 material=3 water=0",
                  "event=step_raw ms=16000 player=1 material=8 water=0",
                  "event=ripple_contact ms=5300 wheel=0 material=96 active=1 result=created",
                  "recovered ms=23000"]
        result = report("ripples", *events)
        self.assertEqual(result["water"]["puddle_steps"], 1)
        self.assertEqual(result["player_water_steps"], 0)
        self.assertEqual(result["walk_materials"], {"3": 1})
        self.assertEqual(result["step_materials"], {"3": 1, "8": 1})


if __name__ == "__main__":
    unittest.main()
