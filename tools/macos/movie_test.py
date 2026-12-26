"""Private temporary test patterns, clocks and scene metadata. No game content."""
from collections import defaultdict
import csv
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import subprocess

import movie


class MovieTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_crop_bounds(self):
        window = movie.crop_overrides([("drying", ".5", ".5", ".25", ".25")])
        self.assertEqual(movie.crop_rect((960, 720), window["drying"]), (480, 360, 240, 180))
        for bad in (("gusts",".6","0",".5","1"), ("step","0","0",".5",".5"),
                    ("wheel","0","0","-1","1"), ("getup","0","0","nan","1")):
            with self.assertRaises(ValueError):
                movie.crop_overrides([bad])

    def test_bad_timeline(self):
        for rows in ([], [(1, 1, 8, 8, 3), (1, 2, 8, 8, 5)],
                     [(1, 1, 8, 8, 3), (2, 2, 9, 8, 5)]):
            with self.assertRaises(ValueError):
                movie.timeline(rows, {})

    def test_four_columns(self):
        events = dict(trajectory=[dict(host_frame=str(i), ms=100+i*25) for i in [3, 5, 7]])
        values, clock = movie.timeline([(i, i*10, 64, 64) for i in range(1, 9)], events)
        self.assertEqual(values, [-1, -1, 175, 200, 225, 250, 275, -1])
        self.assertEqual(clock, "trajectory")

    def test_no_match(self):
        with self.assertRaisesRegex(ValueError, "no confirmed"):
            movie.select([])
        report = movie.render(self.root/"out", [self.root/"absent"])
        self.assertTrue(report["rejected"] and not report["clips"])
        self.assertFalse((self.root/"out/overview.mp4").exists())

    def stage(self, count=72, events=()):
        t = self.root/"pattern"
        t.mkdir()
        (t/"scene.json").write_text(json.dumps(dict(recipe="pattern", wall=None)))
        for name in ("fold-pass953.csv", "fold-pass953.result"):
            (t/name).write_text("test pattern")
        with (t/"frames.csv").open("w") as f, (t/"main.log").open("w") as log:
            for event in events:
                print("IvTrial:", event, file=log)
            for i in range(count):
                # Variable frame intervals with sparse logs. Actual frames are picked by game time.
                ms = 100+i*40+(i%2)*5
                print(f"{300+i},{4000+i*70},320,240,{ms}", file=f)
                if i%2 == 0:
                    print(f"IvTrial: trajectory host_frame={300+i} ms={ms} role=player x=1 y=1 z=1 "
                          "eye_x=22 eye_y=21 eye_z=10 target_x=23 target_y=17 target_z=11 fov=50", file=log)
        subprocess.run(["ffmpeg","-v","error","-nostdin","-f","lavfi","-i","testsrc2=s=320x240:r=30",
                        "-frames:v",str(count),"-c:v","libx264","-threads","1","-pix_fmt","yuv420p",
                        "-an",t/"source.mkv"], check=True)
        inputs = dict(recipe="pattern", wall=None, size=[320, 240])
        fingerprint = movie.hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
        hashes = {p.name: movie.checksum(p) for p in t.iterdir()}
        (t/"take.json").write_text(json.dumps(dict(status="ok", scope="mac_visual", fingerprint=fingerprint,
                                                 inputs=inputs, hashes=hashes, trigger=True, frames=count)))
        return t

    def test_stock_transition(self):
        events = ["transition_start ms=300 wet=1"]
        events.extend(f"transition_sample ms={300+i*1000} wet={1-max(0,i-2)/120}" for i in range(1,119))
        path = self.stage(2960, events)
        for duration, speed in [(42,5), (118,10)]:
            end = 300+duration*1000
            audit = dict(case="transition", triggered=True, order="A",
                         cuts=[dict(start_ms=300, end_ms=end, first=305, observed=True)])
            out = self.root/f"transition-{duration}"
            with patch.object(movie.scenes, "audit", return_value=audit):
                result = movie.render(out, [path])
            self.assertFalse(result["rejected"])
            self.assertEqual(result["stock_only"], ["transition"])
            self.assertFalse(result["confirmed_events"])
            clip, = result["clips"]
            self.assertEqual(len(clip["cue_ids"]), 1)
            self.assertEqual(clip["speed"], speed)
            self.assertIsNone(clip["crop_mae_ab"])
            with (out/"transition.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertNotIn("b_frame", rows[0])
            self.assertEqual(len(rows), duration*movie.FPS//speed)
            self.assertEqual(int(rows[-1]["sample_ms"]), end)
            self.assertAlmostEqual(float(rows[-1]["wet"]), 1-(duration-2)/120)
            self.assertIn(f"Переход {speed}×", (out/"index.html").read_text())
            self.assertNotIn("A/B", (out/"index.html").read_text())

    def test_stock_getup(self):
        path = self.stage(120, ["getup ms=1300 host_frame=330 stock=5c"])
        audit = dict(case="getup", triggered=True, order="A", cuts=[
            dict(observed=True, stock=["5c"], start_ms=200, end_ms=4300, take=0)])
        out = self.root/"stock"
        with patch.object(movie.scenes, "audit", return_value=audit):
            report = movie.render(out, [path])
        self.assertEqual(report["stock_only"], ["getup"])
        clip, = report["clips"]
        self.assertEqual([r["view"] for r in clip["ranges"]], ["normal", "slow"])
        self.assertIsNone(clip["match"])
        self.assertIn("Повтор замедленно", (out/"index.html").read_text())

    def test_shader_caption(self):
        class Take:
            case = "gusts"
            events = defaultdict(list, fixed_rain=[
                dict(ms=410, tech="1", power="0", out_x="4", out_y="8"),
                dict(ms=1810, tech="1", power="2.71", out_x="4", out_y="8")])
        a = movie.Cue(Take(), "gusts", "A", 300, 305)
        b = movie.Cue(Take(), "gusts", "B", 1700, 340)
        label = movie.weather_caption(a, b, 413, 1813)
        self.assertIn("Амплитуда порыва", label)
        self.assertIn("2,71", label)
        for row in a.take.events["fixed_rain"]:
            del row["tech"]
        self.assertIn("скорости", movie.weather_caption(a, b, 413, 1813))

    def test_identical_clock(self):
        path = self.stage()
        audit = dict(case="gusts", triggered=True, cuts=[dict(start_ms=t, end_ms=t+900, first=i, observed=True, variant=v)
                    for t, i, v in [(300, 305, "A"), (1700, 340, "B")]], order="AB")
        spec = (*movie.SPECS["gusts"][:2], (0, 850), (220, 775), .5, (.5, .5, .3, .3))
        with patch.object(movie.scenes,"audit",return_value=audit), patch.dict(movie.SPECS, gusts=spec):
            take = movie.Take(path)
            a, b = movie.cues(take)
            self.assertEqual(movie.indices(a, [0, 40, 80]), [5, 6, 7])
            take.host[10] += 1
            take.host[25] += 3
            with self.assertRaises(ValueError):
                movie.indices(a,[0,800])
            out = self.root/"result"
            report = movie.render(out, [path])
            self.assertFalse(report["rejected"])
            clip, = report["clips"]
            self.assertEqual(clip["name"],"gusts")
            with (out/"gusts.csv").open() as f:
                frames = list(csv.DictReader(f))
            self.assertEqual(len(frames), clip["frames"])
            self.assertEqual(frames[0]["a_frame"],"305")
            self.assertEqual(frames[0]["b_frame"],"340")
            self.assertEqual(movie.probe(out/"overview.mp4")[1][0]["tags"]["title"],movie.title("gusts"))
            self.assertIn("Кадры и время",(out/"index.html").read_text())
            self.assertNotEqual(*clip["cue_ids"])
            with (path/"main.log").open("a") as log:
                print("unexpected",file=log)
            with self.assertRaisesRegex(ValueError, "changed"):
                movie.Take(path)

    def test_running_clip_requires_actual_moving_foot(self):
        class Take:
            case = "step"
            audit = dict(cuts=[dict(observed=True, start_ms=1000, end_ms=20500, site="21",
                                    running_contact=True)], order="B")
            events = defaultdict(list,
                 docks_leg=[dict(ms=7500, mode="3"), dict(ms=14000, mode="2")],
                 step_raw=[dict(ms=9500, step="8", mode="3", foot="1", player="1", material="97")],
                 ripple_contact=[dict(ms=9500, step="8", eligible="1", result="created", player="1",
                                      material="97", host_frame="288", x=1, y=2, z=3)],
                 ripple_submit=[dict(ms=9533, player=1)])
        cue, = movie.cues(Take())
        self.assertEqual((cue.tag, cue.detail), ("stepRun", (1, "3", "1", "97")))
        Take.events["step_raw"][0]["mode"] = "2"
        self.assertEqual(list(movie.cues(Take())), [])
        Take.events["step_raw"][0]["mode"] = "3"
        Take.events["ripple_submit"].clear()
        self.assertEqual(list(movie.cues(Take())), [])

    def test_wheel_detail(self):
        class Take:
            case = "wheel"
            audit = dict(cuts=[dict(observed=True, start_ms=1000, end_ms=6110)], order="B")
            events = defaultdict(list,
                track_frame=[dict(ms=4761, play=3761, host_frame=116), dict(ms=5322, play=4322, host_frame=133)],
                ripple_contact=[dict(ms=5025, wheel="1", result="created")],
                ripple_submit=[dict(ms=5091, wheels="23")])

        cue, = movie.cues(Take())
        self.assertEqual(cue.t, 5090)
        _, _, _, detail, _, crop = movie.SPECS["wheel"]
        self.assertEqual(tuple(cue.t+t for t in detail), (4850, 5350))
        self.assertEqual(movie.crop_rect((960, 720), crop), (336, 312, 400, 300))
        Take.events["ripple_submit"][0]["ms"] = 5450
        with self.assertRaisesRegex(ValueError, "no tyre draw"):
            list(movie.cues(Take()))
        Take.events["ripple_contact"][0]["ms"] = 4650
        with self.assertRaisesRegex(ValueError, "no wet tyre"):
            list(movie.cues(Take()))

    def test_nonmatching_wall_excluded(self):
        class Take:
            case = "getup"
            audit = dict(cuts=[dict(observed=True, changed=False, blocked=True, stock=["5c"], final=["5c"],
                                    start_ms=100, end_ms=800, take=0)], order="B")
            events = defaultdict(list, getup=[dict(ms=150, host_frame="17", stock="5c")])
        self.assertFalse(list(movie.cues(Take())))
        fallback, = movie.cues(Take(), include_diagnostic=True)
        self.assertTrue(fallback.diagnostic)
        self.assertIn("Анимация не изменилась",movie.label(fallback)[0])
        Take.audit["cuts"][0].update(changed=True, final=["5d"])
        success, = movie.cues(Take(), include_diagnostic=True)
        self.assertFalse(success.diagnostic)
        Take.audit["cuts"][0].update(changed=False, blocked=False, final=["5c"])
        self.assertFalse(list(movie.cues(Take(), include_diagnostic=True)))


if __name__ == "__main__":
    movie.cv2.setNumThreads(1)
    unittest.main()
