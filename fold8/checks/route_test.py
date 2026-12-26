"""Offline route checks. Optional --refs DIR points to external Fold8 run directories."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import route

STATUS = f"7654\nmCurrentFocus=Window{{1cdf u0 {route.ACTIVITY}}}\n"
GOOD = "OK 912.08 -554.58 14.16 final"
LOAD = ("unknown", "menu", "unknown", "loading_art", "loading_text", "apartment")


class RouteTest(unittest.TestCase):
    def run_route(self, labels, answer=GOOD, observe=False, interrupt=False, lost=False):
        self.commands = []
        self.labels = iter(labels)
        self.touched = False

        def adb(command, capture_output, timeout):
            self.assertEqual(command[:3], ["adb", "-s", "TEST"])
            self.assertTrue(capture_output and 0 < timeout <= 10)
            cmd = " ".join(command[3:])
            self.commands.append(cmd)
            reply = ""
            if "pidof" in cmd:
                reply = STATUS.replace("7654", "7655") if self.touched and lost else STATUS
            elif "screencap" in cmd:
                reply = "banner\x89PNG\r\n\x1a\n" + next(self.labels)
            elif "touch" in cmd:
                self.assertFalse(self.touched)
                self.touched = True
                if interrupt:
                    raise KeyboardInterrupt("touch may have completed")
            elif "cat " in cmd:
                self.assertTrue(self.touched)
                reply = answer
            return subprocess.CompletedProcess(command, 0, stdout=reply.encode("latin-1"), stderr=b"")

        with tempfile.TemporaryDirectory() as work, contextlib.redirect_stdout(io.StringIO()), \
                patch("route.subprocess.run", side_effect=adb), patch("route.time.sleep"), \
                patch("route.classify", side_effect=lambda frame: (frame[8:].decode(), {})):
            path = Path(work)
            args = SimpleNamespace(pid=7654, serial="TEST", out=path, observe=observe, timeout=130)
            code = route.Route(args).run()
            self.result = json.loads((path / "result.json").read_text())
            self.events = [json.loads(row) for row in (path / "events.jsonl").read_text().splitlines()]
            self.assertEqual(len(list(path.glob("*.png"))), self.result["frames"])
        self.assertEqual(self.result["code"], code)
        self.assertEqual(self.events[-1]["event"], "result")
        self.assertIn(f"rm -f {route.MARKER} {route.RESULT}", self.commands[1])
        self.assertEqual(self.commands[-1], f"shell {route.PRIVATE}rm -f {route.MARKER}")
        self.assertTrue(all("KEYCODE_ENTER" in cmd for cmd in self.commands if "input" in cmd))
        return code

    def test_complete(self):
        code = self.run_route(LOAD + ("unknown", "street", "broken", "street", "street"))
        self.assertEqual(code, 0)
        self.assertEqual(self.result["frames"], 11)
        self.assertEqual(self.result["outcome"], "street")
        self.assertEqual(self.result["xyz"], list(route.TARGET))
        self.assertEqual(sum("touch " in cmd for cmd in self.commands), 1)
        self.assertEqual(sum("input " in cmd for cmd in self.commands), 1)

    def test_observe_and_second_enter(self):
        self.assertEqual(self.run_route(("menu", "menu", "loading_text", "apartment"),
                                        observe=True), 0)
        self.assertFalse(self.touched)
        self.assertEqual(self.result["outcome"], "observed")
        self.assertEqual(sum("input " in cmd for cmd in self.commands), 2)

    def test_iv_play_between_splash_and_loading(self):
        labels = ("loading_art", "unknown", "menu", "iv_play", "unknown",
                  "loading_art", "loading_art", "loading_text", "apartment", "broken", "broken")
        self.assertEqual(self.run_route(labels), 3)
        enters = [event["screen"] for event in self.events if event["event"] == "enter"]
        self.assertEqual(enters, ["menu", "iv_play"])
        self.assertEqual(self.result["outcome"], "broken")
        self.assertEqual(self.run_route(("iv_play",)), 1)
        self.assertFalse(any("input " in cmd for cmd in self.commands))

    def test_no_blind_input_or_teleport(self):
        for labels in [("apartment",), ("menu", "apartment"), ("menu",)*3]:
            self.assertEqual(self.run_route(labels), 1)
            self.assertFalse(self.touched)
            self.assertLessEqual(sum("input " in cmd for cmd in self.commands), 2)

    def test_broken_scene_and_unknown(self):
        self.assertEqual(self.run_route(LOAD + ("broken", "broken")), 3)
        self.assertEqual(self.result["outcome"], "broken")
        self.assertFalse(self.result["ok"])
        self.assertEqual(self.result["xyz"], list(route.TARGET))
        self.assertEqual(self.run_route(LOAD + ("unknown",)*8), 1)
        self.assertIn("no stable", self.result["error"])

    def test_failures_clear_marker(self):
        for kwargs, error in [({"interrupt": True}, "KeyboardInterrupt"),
                              ({"lost": True}, "PID changed"),
                              ({"answer": "FAIL not ready"}, "FAIL not ready"),
                              ({"answer": "OK 912 -554 19"}, "outside checkpoint")]:
            self.assertEqual(self.run_route(LOAD, **kwargs), 1)
            self.assertIn(error, self.result["error"])

    def test_focus_and_pid(self):
        self.assertEqual(route.focused_pid(STATUS, None), 7654)
        unfolded = STATUS.replace("7654\n", "7654\n  mCurrentFocus=null\n")
        self.assertEqual(route.focused_pid(unfolded, 7654), 7654)
        for status in ("", STATUS.replace("7654", "7654 888"), STATUS.replace("7654", "7"),
                       STATUS.replace(".fold8", ".fake"), STATUS.replace("Activity", "Activity2"),
                       "7654\nmCurrentFocus=null\n", STATUS + "mCurrentFocus=Window{other}\n"):
            with self.assertRaises(RuntimeError):
                route.focused_pid(status, 7654)

    def test_bounds_and_deadline(self):
        self.assertEqual(route.coordinates("OK 915.08 -554.58 17.16 more"), (915.08, -554.58, 17.16))
        for line in ("", "OK", "OK nan -554 14", "OK 912 -554 inf", "OK 915 -553 14"):
            with self.assertRaises(ValueError):
                route.coordinates(line)
        with self.assertRaises(TimeoutError):
            route.Route.remaining(SimpleNamespace(deadline=0))


def check_external(root):
    samples = {
        "menu": ["08/frame032", "09/frame031", "10/frame031", "12/shot-005000"],
        "loading_art": ["08/frame045", "10/frame044", "11/shot-004510"],
        "loading_text": ["10/frame055", "11/shot-004525", "12/frame065"],
        "apartment": ["08/shot-003622", "09/frame065", "09/frame090", "10/shot-004303",
                      "12/shot-005030", "12/frame076"],
        "street": ["10/frame090", "11/shot-004541", "12/shot-005206"],
        "broken": ["08/frame240", "11/frame075", "11/shot-004548"],
        "unknown": ["08/shot-003635", "10/frame002", "10/frame006", "10/frame021",
                    "10/shot-004312", "12/shot-005050", "12/frame090"],
    }
    if (root / "run14/route/frame-007.png").is_file():
        samples["iv_play"] = ["14/route/frame-007", "14/route/frame-009"]
        samples["loading_art"] += ["14/route/frame-011", "14/route/frame-014"]
        samples["apartment"].append("14/route/frame-019")
        samples["broken"] += ["14/route/frame-020", "14/route/frame-021", "14/route/frame-024"]
    for label, paths in samples.items():
        for path in paths:
            observed, metrics = route.classify((root / f"run{path}.png").read_bytes())
            if observed != label:
                raise ValueError(f"{path}: expected {label}, got {observed}: {metrics}")
    print(f"PASS: {sum(map(len, samples.values()))} offline Fold8 frames")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--refs":
        check_external(Path(sys.argv[2]))
        del sys.argv[1:]
    unittest.main()
