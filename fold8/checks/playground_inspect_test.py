"""Offline CLI contract using the archived rain and stop reports."""
import json
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
STOP = ROOT / "evidence/visual-stop.json"
RAIN = ROOT / "evidence/visual-playground.json"


class InspectTest(unittest.TestCase):
    def inspect(self, scenario, *options, stdin=None, code=0):
        source = RAIN if scenario == "rain" else STOP
        cmd = [sys.executable, "-B", ROOT / "checks/playground.py", "inspect",
               ROOT / "playground" / (scenario + ".json"),
               "--report", source if stdin is None else "-", *options]
        result = subprocess.run(cmd, input=stdin, text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], ("ok", "insufficient", "invalid")[code])
        return report

    def test_rain_unobserved(self):
        report = self.inspect("rain")
        self.assertEqual(report["checks"], dict(sensor=False, clip=False, capture=False))
        walk, = report["walks"]
        self.assertEqual(walk["arrival_spread"], [51, 62])
        self.assertEqual(walk["release_spread"], [2, 17])
        self.assertEqual([(r["arm"], r["release"]) for r in walk["runs"]],
                         [("A", 2081), ("B", 2382), ("A2", 2623)])
        for run in walk["runs"]:
            self.assertEqual((run["sensor_samples"], run["clip_status"]), (0, "unobserved"))
        self.inspect("rain", "--require", "sensor", code=1)

    def test_stop_capture_is_later(self):
        report = self.inspect("stop", "--require", "sensor", "clip", stdin=STOP.read_text())
        self.assertEqual(report["checks"], dict(sensor=True, clip=True, capture=False))
        run, = report["walks"][0]["runs"]
        self.assertEqual((run["release"], run["sensor_samples"]), (1988, 73))
        self.assertEqual((run["clip_status"], run["captured_frames"]), ("observed", []))
        self.inspect("stop", "--require", "sensor", "clip", "capture", code=1)
        wide = self.inspect("stop", "--before", "12", "--after", "125", "--require", "capture")
        self.assertEqual(wide["walks"][0]["runs"][0]["captured_frames"], [2109, 2110, 2111])

    def test_observed_interval_without_onset(self):
        data = json.loads(STOP.read_text())
        data["runs"][0]["motion"].update(changes=[], releases=[
            dict(release=1988, status="no-onset-in-window")])
        report = self.inspect("stop", "--require", "clip", stdin=json.dumps(data), code=1)
        self.assertEqual(report["walks"][0]["runs"][0]["clip_status"], "no-onset-in-window")
        self.assertIs(report["checks"]["sensor"], True)

    def test_invalid_reports(self):
        data = json.loads(STOP.read_text())
        run, = data["runs"]
        motion = dict(run["motion"], releases=[dict(run["motion"]["releases"][0], release=1987)])
        for label, bad in [
            ("sha256", dict(data, sha256="0" * 64)),
            ("capture", dict(data, runs=[dict(run, capture_relative=[629])])),
            ("series", dict(data, runs=[dict(run, arm="B")])),
            ("release", dict(data, runs=[dict(run, motion=motion)])),
        ]:
            with self.subTest(field=label):
                self.inspect("stop", stdin=json.dumps(bad), code=2)
        self.inspect("stop", stdin='{"runs":[', code=2)


if __name__ == "__main__":
    unittest.main()
