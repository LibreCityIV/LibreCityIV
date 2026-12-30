"""Offline equality, staging and simulated CLEO tests for the two drive controllers."""
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import unittest
from unittest.mock import Mock

import drive_path
import drive_script

RUN = "IVRef0123456789ab"
EPOCH = 1_700_000_000_000
MOCK = Path(__file__).with_name("drive_mock.cjs")


class DriveScript(unittest.TestCase):
    def test_all_30_destinations_match_arm64_in_order(self):
        source = drive_script.render(RUN, EPOCH)
        table = re.search(r"const goals\s*=\s*(\[.*?\])\s*;", source, re.S)
        self.assertIsNotNone(table)
        goals = [tuple(xyz) for xyz in json.loads(table[1])]
        self.assertEqual(len(goals), 30)
        self.assertEqual(len(set(goals)), 30)
        self.assertEqual(goals, drive_path.goals())
        self.assertEqual(int(re.search(r"const duration=(\d+);", source)[1]), drive_path.LIMIT_MS)

    def test_one_run_and_fixed_lifetime(self):
        source = drive_script.render(RUN, EPOCH)
        self.assertIn(f'run="{RUN}", expires={EPOCH+600_000};', source)
        self.assertNotIn("__EXPIRES__", source)
        self.assertNotIn("__RUN__", source)
        for token in ("", "IVRef", RUN + '"', RUN + "\n", RUN + "0"):
            with self.assertRaises(ValueError):
                drive_script.render(token, EPOCH)
        for epoch in (EPOCH // 1000, -1, EPOCH * 1000, EPOCH + .5):
            with self.assertRaises(ValueError):
                drive_script.render(RUN, epoch)

    def test_both_log_encodings_ignore_other_runs(self):
        rows = [dict(run=RUN, phase="fail", seq=1, data='message "x"'),
                dict(run=RUN, phase="released", seq=2, data=True)]
        lines = ["other\n", 'IVTEST {"run":"other"}\n',
                 "CLEO: " + json.dumps("IVTEST " + json.dumps(rows[0])) + "\n",
                 "IVTEST " + json.dumps(rows[1]) + "\n"]
        self.assertEqual(drive_script.records(lines, RUN), rows)
        for invalid in ([], lines[:-1], lines[3:], lines + lines):
            with self.assertRaises(ValueError):
                drive_script.records(invalid, RUN)


@unittest.skipUnless(shutil.which("node"), "Node.js required for the synthetic CLEO host")
class CleoSimulation(unittest.TestCase):
    def run_script(self, scenario):
        script = drive_script.render(RUN, EPOCH)
        process = subprocess.run(["node", MOCK, scenario], input=script, text=True,
                                 capture_output=True, timeout=8)
        self.assertEqual(process.returncode, 0, process.stderr)
        events = json.loads(process.stdout)
        self.assertEqual({e["run"] for e in events}, {RUN})
        self.assertEqual([e["seq"] for e in events], list(range(1, len(events)+1)))
        self.assertEqual(events[-1]["phase"], "released")
        return events

    def test_drive_and_long_red_light(self):
        for scenario in ("normal", "red"):
            with self.subTest(scenario=scenario):
                events = self.run_script(scenario)
                self.assertEqual([e["phase"] for e in events[-2:]], ["done", "released"])
                self.assertTrue(events[-1]["data"])
                assignments = [e["data"]["why"] for e in events if e["phase"] == "destination"]
                self.assertNotIn("retry", assignments)
                log = Mock()
                log.open.return_value = io.StringIO(json.dumps(events))
                points, reached = drive_path.read(log, reference=True)
                self.assertEqual(points[-1].ms, 190_000)
                self.assertGreaterEqual(len(reached), 4)
                self.assertEqual(any(p.signal for p in points), scenario == "red")

    def test_refusals(self):
        for scenario, why in [("expired", "inactive"), ("mission", "campaign"),
                              ("occupied", "lane occupied"), ("wheels", "unsettled vehicle"),
                              ("door", "driver did not settle")]:
            with self.subTest(scenario=scenario):
                events = self.run_script(scenario)
                self.assertEqual(events[-2]["phase"], "fail")
                self.assertIn(why, events[-2]["data"])
                self.assertTrue(events[-1]["data"])
                self.assertNotIn("start", [e["phase"] for e in events])

    def test_retry_budget_and_cleanup_failure(self):
        events = self.run_script("blocked")
        attempts = [e["data"]["why"] for e in events if e["phase"] == "destination"]
        self.assertEqual(attempts, ["start", "retry", "retry"])
        self.assertIn("road blocked", events[-2]["data"])
        self.assertTrue(events[-1]["data"])
        events = self.run_script("cycling")
        self.assertEqual([e["data"]["why"] for e in events if e["phase"] == "destination"], ["start"])
        self.assertIn("road blocked", events[-2]["data"])
        self.assertTrue(events[-1]["data"])
        events = self.run_script("cleanup")
        self.assertEqual(events[-2]["phase"], "release_error")
        self.assertFalse(events[-1]["data"])


if __name__ == "__main__":
    unittest.main()
