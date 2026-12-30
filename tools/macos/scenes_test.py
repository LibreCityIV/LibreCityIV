"""Local tests for scene packaging, CE event gates and the Mac menu."""
from collections import defaultdict
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import scenes


class ScenesTest(unittest.TestCase):
    def test_all_recipes(self):
        with tempfile.TemporaryDirectory() as work:
            for case in scenes.JOBS:
                for variant in "AB":
                    if case in scenes.STOCK and variant == "B":
                        with self.assertRaisesRegex(ValueError, "only stock"):
                            scenes.stage(case, Path(work)/(case+variant), variant)
                        continue
                    root = Path(work)/(case+variant)
                    recipe = scenes.stage(case, root, variant)
                    self.assertEqual(recipe, json.loads((root/"scene.json").read_text()))
                    self.assertEqual(set(recipe["markers"]), {p.name for p in root.iterdir() if not p.stat().st_size})
                    self.assertIn("fold-watch", recipe["markers"])
                    self.assertIn("fold-pass953", recipe["markers"])
                    self.assertEqual(sum(m.startswith("iv-") for m in recipe["markers"]),
                                     int(variant == "B" or case in scenes.WEATHER))
                    if case == "getup":
                        self.assertEqual((root/"fold-pass953-scene").stat().st_size, 99)
                    with self.assertRaises(FileExistsError):
                        scenes.stage(case, root, variant)

    def test_optional_routes(self):
        full = scenes.plan("transition", full=True)
        self.assertIn("fold-pass953-transition-long", full["markers"])
        self.assertNotEqual(full["recipe"], scenes.plan("transition")["recipe"])
        self.assertIn("fold-pass953-stride", scenes.plan("step", stride=True)["markers"])
        self.assertNotEqual(scenes.plan("step", stride=True)["recipe"], scenes.plan("step")["recipe"])
        for extra in (dict(full=True), dict(stride=True)):
            with self.assertRaises(ValueError):
                scenes.plan("gusts", **extra)

    def test_clearing_does_not_extend_the_wet_pass(self):
        events = defaultdict(list)
        events["clearing_request"].append(dict(ms=20000, t="20000"))
        for ms in range(0,148001,125):
            hour,minute = divmod(49+ms//2000,60)
            rain = min(1.,max(0.,(142000-ms)/120000))
            if not ms%1000:
                events["clearing"].append(dict(ms=ms, hour=21+hour, minute=minute, wet=str(rain),
                    blend=str(1-rain),old="4" if hour<2 else "1",next="1" if hour else "4"))
            for name,value in (("reflection",rain*.5),("wetpass",int(rain>.1))):
                events[name].append(dict(ms=ms,wet=str(rain),mission="0",strength=".5",
                                         original=str(value),result=str(value)))
        def verify(fade=True):
            return scenes.clearing(events,0,148000,fade)
        self.assertEqual(verify(False)["off_ms"],130000)
        with self.assertRaisesRegex(ValueError,"missing fade"):
            verify()
        events["reflection"][820]["result"]="0.2"
        self.assertEqual(verify()["peak_ms"],102500)
        with self.assertRaisesRegex(ValueError,"reflection"):
            verify(False)
        for stream,i,field,v in (("clearing_request",0,"t","0"),("clearing",1,"wet",".175"),
                                 ("clearing",1,"next","1"),("clearing",22,"next","4"),
                                 ("clearing",44,"hour",21),("wetpass",1050,"result","1"),
                                 ("reflection",1050,"result",".2"),("reflection",17,"mission","1")):
            row=events[stream][i]
            old,row[field]=row[field],v
            with self.assertRaises(ValueError):
                verify()
            row[field]=old

    def test_stock_transition(self):
        for full in (False, True):
            n = 118 if full else 42
            events = defaultdict(list)
            events["transition_start"].append(dict(ms=100, wet="1", host_frame=1))
            for i in range(1, n+1):
                wet = 1-i/120
                events["transition_sample"].append(dict(ms=100+i*1000, elapsed=i*1000, next="1", old="4",
                            wet=str(wet), blend=str(1-wet), hour=23 if full else 22, minute=i//2))
                for j in range(8):
                    for key, v in (("reflection", wet*.5), ("wetpass", int(wet>.1))):
                        events[key].append(dict(ms=100+i*1000-j*125, wet=str(wet), original=str(v),
                                                result=str(v), mission="0"))
            events["transition_end"].append(dict(ms=100+n*1000, wet=str(wet), host_frame=n*30))
            for key in ("reflection", "wetpass"):
                events[key].sort(key=lambda row: row["ms"])
            done = dict(game_ms=90)
            self.assertTrue(scenes.transition(events, done, full)["observed"])
            events["reflection"][5]["result"] = "0.5"
            with self.assertRaisesRegex(ValueError, "stock lighting"):
                scenes.transition(events, done, full)

    def test_bad_scene(self):
        with tempfile.TemporaryDirectory() as work:
            f = Path(work)/"wall.json"
            f.write_text('{"poses": []}')
            with self.assertRaises(ValueError):
                scenes.stage("getup", Path(work)/"invalid", wall=f)
            self.assertFalse((Path(work)/"invalid").exists())

    def test_water_requires_draw(self):
        left = dict(ms=100, host_frame="2", site="21", material="97")
        right = dict(ms=300, host_frame="8", site="21", material="97", crossed="1")
        events = defaultdict(list)
        events["ripple_contact"].append(dict(ms=140, host_frame="4", wheel="0", active="1", player="1",
                                             material="97", result="created"))
        self.assertFalse(scenes.water(events, left, right, "ripples", True)["observed"])
        events["ripple_submit"].append(dict(ms=167, host_frame="5", subject="3", player="1", total="1", vertices="6"))
        self.assertTrue(scenes.water(events, left, right, "ripples", True)["observed"])
        with self.assertRaises(ValueError):
            scenes.water(events, left, right, "stock", True)

    def test_wall_same_clip_is_not_change(self):
        events = defaultdict(list)
        events["pose"] = [dict(take="0", ms=10)]
        events["fall"] = [dict(ms=20, host_frame="3", accepted="1")]
        events["recovered"] = [dict(ms=80, host_frame="16")]
        events["getup"] = [dict(ms=45, stock="5e"), dict(ms=45, clip="5e", sweep="0"), dict(ms=45, final="5e")]
        scene = dict(poses=[[.42, 0]])
        same, = scenes.wall_cuts(events, scene)
        self.assertFalse(same["changed"])
        self.assertTrue(same["blocked"])
        events["getup"][-1]["final"] = "5f"
        different, = scenes.wall_cuts(events, scene)
        self.assertTrue(different["changed"])

    @unittest.skipUnless(shutil.which("clang"), "clang unavailable")
    def test_menu(self):
        with tempfile.TemporaryDirectory() as work:
            source = Path(__file__).with_suffix(".c").resolve()
            subprocess.run(["clang", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                            "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                            source, "-lm", "-o", "menu"], check=True, cwd=work)
            subprocess.run(["./menu"], check=True, timeout=10, cwd=work)


if __name__ == "__main__":
    unittest.main()
