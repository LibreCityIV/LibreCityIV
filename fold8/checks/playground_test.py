"""Synthetic scenarios, driver and independent traces. No USB, images or CE data."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import playground as pg


PRESETS = Path(__file__).resolve().parents[1] / "playground"


class PlaygroundTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.spec = pg.read(PRESETS / "rain.json")

    def test_examples(self):
        early = pg.read(PRESETS / "stop.json")
        self.assertEqual(early["steps"][0]["op"], "walk")
        self.assertEqual(pg.encode(early), pg.encode(self.spec))
        self.assertNotEqual(pg.plan(early)["sha256"], pg.plan(self.spec)["sha256"])
        for name in pg.VARIANTS:
            spec = pg.read(PRESETS / (name + ".json"))
            self.assertEqual(name, spec["variant"])
            self.assertEqual(pg.plan(spec), pg.plan(json.loads(json.dumps(spec, sort_keys=True))))
        report = pg.plan(self.spec)
        self.assertEqual(report["series"], dict(A="original", B="rain", A2="original"))
        self.assertEqual(report["captures"], 6)
        self.assertEqual(report["marker"], "5047303104000000790300009027ae42")
        self.assertEqual(report["seconds_at_30hz"], 5.95)

    def test_invalid(self):
        capture = dict(op="capture", frames=3)
        for obj in [dict(version=True), dict(title=""), dict(title=" \t"), dict(title="a"*73),
                    dict(title="\ud800"), dict(variant="breath"), dict(steps=[]), dict(path="a"),
                    dict(steps=[dict(op="shell", ms=300), capture]),
                    dict(steps=[dict(op="walk", ms=True), capture]),
                    dict(steps=[dict(op="walk", ms=1500)]*4 + [capture]),
                    dict(steps=[dict(op="wait", frames=801)]*3 + [capture]),
                    dict(steps=[dict(op="wait", frames=1)]*24 + [capture]),
                    dict(steps=[capture]*5), dict(steps=[dict(capture, frames=3.0)]),
                    dict(steps=[dict(capture, extra=0)]), dict(steps=[dict(op="wait", frames=1)])]:
            with self.subTest(obj=obj), self.assertRaises(ValueError):
                pg.plan(dict(self.spec, **obj))
        for change in (dict(time="24:00"), dict(time="2:00"), dict(time="12:60"), dict(weather=[]),
                       dict(weather="saved"), dict(location="../"), dict(heading=360),
                       dict(heading=359.99999999), dict(heading=float("nan")), dict(heading=True)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                pg.encode(dict(self.spec, scene=dict(self.spec["scene"], **change)))
        path = self.root / "bad.json"
        path.write_text(json.dumps(self.spec).replace('"time":', '"time":"saved","time":'))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            pg.read(path)
        path.write_bytes(b" "*16385)
        with self.assertRaisesRegex(ValueError, "too large"):
            pg.read(path)

    def test_stage(self):
        spec = pg.read(PRESETS / "original.json")
        dst = self.root / "new"
        manifest = pg.stage(spec, dst)
        self.assertEqual(manifest["series"], dict(A="original"))
        self.assertEqual((dst / "fold-play").read_bytes(), pg.encode(spec))
        self.assertFalse((dst / "B").exists())
        with self.assertRaises(ValueError):
            pg.stage(spec, dst)
        with self.assertRaises(ValueError):
            pg.stage(self.spec, self.root / "no-ce")
        before = pg.plan(spec)
        spec["scene"]["weather"] = "saved"
        spec["scene"]["time"] = "saved"
        self.assertEqual(pg.encode(spec)[4:12], b"\xff"*8)
        self.assertNotEqual(before["sha256"], pg.plan(spec)["sha256"])

    def test_confirmation(self):
        line = "[FoldPlay] weather=4 minutes=889 heading=87.0772705 result=ok"
        pg.confirm(self.spec, line)
        for bad in ["", line+"\n"+line, line.replace("889", "888"), line.replace("ok", "failed")]:
            with self.assertRaises(ValueError):
                pg.confirm(self.spec, bad)

    def test_device_limits(self):
        status = ("Thermal Status: 0\nmValue=37.9, mType=3, mName=SKIN,\n"
                  "Wifi is disabled\nActive default network: none")
        with mock.patch.object(pg.capture, "guard"), mock.patch.object(pg.capture, "adb", return_value=b"usb:1"), \
                mock.patch.object(pg.capture, "shell", return_value="SM-F971B") as shell:
            guard = pg.attached_guard("serial", 123, self.root / "play-A")
            shell.return_value = status
            guard()
            for bad in [status.replace("37.9", "45"), status.replace("Status: 0", "Status: 3"),
                        status.replace("none", "vpn"), status.replace("SKIN", "other")]:
                shell.return_value = bad
                with self.assertRaises(ValueError):
                    guard()
            shell.return_value = status
            (self.root / "STOP").touch()
            with self.assertRaisesRegex(ValueError, "stop requested"):
                guard()

    def test_replay_guards_and_time(self):
        ticks = iter(range(500, 3000, 100))
        guard, walk = mock.Mock(), mock.Mock()
        trigger = mock.Mock(side_effect=[[805, 806, 807], [1505, 1506, 1507]])
        steps = pg.execute(self.spec, guard, ticks.__next__, trigger, walk)
        walk.assert_called_once_with(1250)
        self.assertEqual(len(steps), 5)
        self.assertGreaterEqual(guard.call_count, 10)
        for bad in (lambda: (_ for _ in ()).throw(RuntimeError("lost focus")), lambda: None):
            with self.assertRaises((RuntimeError, ValueError)):
                pg.execute(self.spec, bad, iter([42, 41]).__next__, trigger, walk)
        with self.assertRaises(TimeoutError), mock.patch("playground.time.monotonic", side_effect=[0, 200]):
            pg.execute(self.spec, guard, lambda: 5, trigger, walk)
        with self.assertRaises(ValueError):
            pg.execute(dict(self.spec, steps=[{"op":"capture","frames":2}]),
                       guard, lambda: 17, lambda n: [21, 23], walk)
        walk.assert_called_once()

    def test_stop_outside_observation_is_unknown(self):
        rows = [dict(frame=100+i, delta=i, samples=i+1, known="3f", playing=mask)
                for i, mask in [(0, "00"), (10, "02"), (12, "00"), (60, "00")]]
        report = pg.motion_report(rows, [109, 125, 172])
        first, idle, late = report["releases"]
        self.assertEqual((first["clips"], first["frame_difference"]), (["WStop_R"], 1))
        self.assertEqual(idle["status"], "no-onset-in-window")
        self.assertEqual(late["status"], "unobserved")
        rows[1]["known"] = "00"
        with self.assertRaises(ValueError):
            pg.motion_report(rows, [109])

    def test_stop_reports_only_new_clips(self):
        rows = [dict(frame=100+i, delta=i, samples=i+1, known="3f", playing=mask)
                for i, mask in [(0, "00"), (2, "03"), (4, "01"), (6, "03"), (8, "00")]]
        report = pg.motion_report(rows, [101, 104, 106])
        both, ended, added = report["releases"]
        self.assertEqual(both["clips"], ["WStop_L", "WStop_R"])
        self.assertEqual(ended, dict(release=104, status="no-onset-in-window"))
        self.assertEqual(added, dict(release=106, status="observed", onset=106,
                                     clips=["WStop_R"], frame_difference=0))
        # Changes describe all playing clips, even when only one started.
        self.assertEqual(report["changes"][2]["clips"], both["clips"])

    def test_stop_needs_history_for_the_playing_clip(self):
        first = dict(frame=100, delta=0, samples=1, known="3f", playing="00")
        active = dict(frame=101, delta=1, samples=2, known="3f", playing="01")
        for rows in ([dict(first, playing="01")],
                     [dict(first, known="3e"), active],
                     [first, dict(active, frame=102, delta=2)]):
            with self.subTest(rows=rows):
                up = rows[-1]["frame"]
                self.assertEqual(pg.motion_report(rows, [up])["releases"],
                                 [dict(release=up, status="unobserved")])
        rows = [dict(first, known="3e"), dict(active, playing="03")]
        self.assertEqual(pg.motion_report(rows, [101])["releases"][0]["clips"], ["WStop_R"])

    def test_stop_incomplete_window_does_not_hide_another_release(self):
        rows = [dict(frame=100+i, delta=i, samples=n, known="3f", playing=mask)
                for i, n, mask in [(0, 1, "00"), (3, 3, "00"), (6, 6, "01"), (8, 8, "00")]]
        missed, observed = pg.motion_report(rows, [101, 104])["releases"]
        self.assertEqual(missed["status"], "unobserved")
        self.assertEqual(observed, dict(release=104, status="observed", onset=106,
                                        clips=["WStop_L"], frame_difference=2))
        rows[2]["samples"] = 7  # Four samples in three frames cannot repair the gap.
        with self.assertRaisesRegex(ValueError, "motion log"):
            pg.motion_report(rows, [101, 104])

    def test_independent_trace(self):
        spec = copy.deepcopy(self.spec)
        spec["steps"] = [dict(op="walk", ms=1250), dict(op="capture", frames=1)]
        trace = self.root / "trace"
        trace.mkdir()
        (self.root / "route").mkdir()
        (self.root / "route/result.json").write_text('{"ok":true,"outcome":"street"}')
        steps = [dict(spec["steps"][0], start=22, end=66),
                 dict(spec["steps"][1], start=66, captured=[70], end=73)]
        receipt = dict(sha256=pg.plan(spec)["sha256"], arm="B", variant="rain", steps=steps)
        (self.root / "receipt.json").write_text(json.dumps(receipt))
        log = ("[FoldPlay] weather=4 minutes=889 heading=87.0772705 result=ok\n"
               "[FoldRainMetrics] delta=4 prev=4 new=4 forced=4 rainZ=-20 workingZ=-20 stormZ=-40\n")
        (self.root / "run.log").write_text(log)
        (trace / "frames.csv").write_text("frame,capture,hr,dropped\n70,ok,0,0\n")
        actions = "frame,op,a,b\n10,teleport,2,1\n24,input.key,17,1\n64,input.key,17,0\n"
        (trace / "actions.csv").write_text(actions)
        for ext in ("bin", "ppm"):
            (trace / ("70."+ext)).write_bytes(b"sample")
        self.assertEqual(pg.audit(spec, "B", self.root)["walk_relative"], [[14, 54]])
        for bad in [log.replace("workingZ=-20", "workingZ=-25"), log.replace("delta=4", "delta=0")]:
            (self.root / "run.log").write_text(bad)
            with self.assertRaisesRegex(ValueError, "rain"):
                pg.audit(spec, "B", self.root)
        (self.root / "run.log").write_text(log)
        (trace / "actions.csv").write_text(actions.replace("64,input", "80,input"))
        with self.assertRaisesRegex(ValueError, "walk"):
            pg.audit(spec, "B", self.root)


if __name__ == "__main__":
    unittest.main()
