from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import sched_compare as sc


def data():
    def row(core, ms, role="idle", name="", thread="private", khz=1_000_000):
        return dict(cpu=str(core), ns=str(ms * 1_000_000), khz=str(khz), role=role,
                    game="1" if name == "GTAIV.exe" else "0", th="123456", thread_name=thread)

    return [row(i, 1000) for i in range(1, 7)] + [
        row(0, 250, "app", "GTAIV.exe"), row(0, 300, "app", "private"),
        row(0, 150, "sf"), row(0, 300), row(7, 250, "app", "GTAIV.exe", khz=2_000_000),
        row(7, 750)]


class Scheduling(unittest.TestCase):
    host = "org.example.reference"

    def test_game_uid_and_pid(self):
        policy = "  10   21 org.example.reference\n  10   42 C:\\Game Files\\GTAIV.exe\n20 33 GTAIV.exe"
        self.assertEqual(sc.ids(policy, True, reference_package=self.host), ("10", "42"))
        self.assertEqual(sc.ids("  30 55 com.gta4recomp.fold8", False), ("30", "55"))

    def test_selects_the_named_host_among_two_recordings(self):
        policy = ("10 21 org.example.other\n10 42 GTAIV.exe\n"
                  "20 22 org.example.reference\n20 55 /games/gtaiv.exe")
        self.assertEqual(sc.ids(policy, True, reference_package=self.host), ("20", "55"))
        self.assertEqual(sc.ids(policy, True, reference_package="org.example.other"), ("10", "42"))

    def test_reference_requires_exact_package_uid_and_game(self):
        host = "10 21 org.example.reference"
        game = "10 42 GTAIV.exe"
        valid = host+"\n"+game
        for policy in (game, host, "20 21 org.example.reference\n"+game,
                       "10 21 org.example.other\n"+game, host+".other\n"+game,
                       valid+"\n20 22 org.example.reference", valid+"\n10 15 GTAIV.exe",
                       valid+"\n10 22 org.example.other", valid+"\n10 22 com.gta4recomp.fold8.lab"):
            with self.subTest(policy=policy), self.assertRaises(ValueError):
                sc.ids(policy, True, reference_package=self.host)

    def test_rejects_missing_invalid_or_native_reference_package(self):
        for package in (None, "", "private", "GTAIV.exe", "org.*", "org.0app", "org.host:child",
                        "org.host\n", "com.gta4recomp.fold8", "com.gta4recomp.fold8.lab"):
            policy = f"10 21 {package}\n10 42 GTAIV.exe"
            with self.subTest(package=package), self.assertRaises(ValueError):
                sc.ids(policy, True, reference_package=package)

    def test_cli_requires_package_and_keeps_it_private(self):
        argv = ["sched_compare.py", "--arm", "a", "--reference", "b"]
        err = StringIO()
        with patch("sys.argv", argv), redirect_stderr(err), self.assertRaises(SystemExit):
            sc.main()
        self.assertIn("--reference-package", err.getvalue())
        out = StringIO()
        with patch("sys.argv", argv+["--reference-package", self.host]), redirect_stdout(out), \
                patch("sched_compare.analyze", side_effect=[({}, [], {}), ({}, [], {})]) as analyze:
            sc.main()
        self.assertEqual(analyze.call_args.kwargs, {"reference_package": self.host})
        self.assertEqual(json.loads(out.getvalue()), {"ARM64": {}, "Reference 150": {}})

    def test_weighting_and_redaction(self):
        summary = sc.summarize(data(), 10**9, 20)
        groups = summary["groups"]
        self.assertEqual(groups["app"]["core_equivalents"], 0.8)
        self.assertEqual(groups["device_busy"]["core_equivalents"], 0.95)
        self.assertEqual(groups["app_other_processes"]["cpu_s"], 0.3)
        self.assertEqual(groups["game_busiest_thread"]["ms_per_display"], 25)
        self.assertEqual(groups["game"]["mean_mhz"], 1500)
        self.assertEqual(groups["game"]["estimated_mcycles_per_display"], 37.5)
        for token in ("private", "123456", "GTAIV.exe"):
            self.assertNotIn(token, json.dumps(summary))

    def test_reject_incomplete(self):
        samples = data()
        for rows in (samples[1:], samples + samples[:1], samples[:-1],
                     [dict(r, khz="0") for r in samples],
                     [dict(r, role="other") for r in samples]):
            with self.assertRaises(ValueError):
                sc.summarize(rows, 10**9, 20)

    def test_matched_frequency_requires_all_six(self):
        windows = {1: [33_333_333]*29 + [33_333_343], 2: [50_000_000]*20}
        rows = [dict(r, seq=i, khz=998400 if int(r["cpu"]) < 6 else 883200)
                for i in windows for r in data()]
        self.assertEqual(sc.common_clock(rows, windows), {1, 2})
        rows[0]["khz"] = 1113600
        indices = sc.common_clock(rows, windows)
        self.assertEqual(indices, {2})
        result = sc.subset(rows, windows, indices)
        self.assertEqual((result["over_49_9_ms"], result["target_pct"]), (20, 0))
        self.assertEqual(result["groups"]["app_cpu_0_5"]["mean_mhz"], 998.4)

    @patch("sched_compare.query")
    def test_clock(self, query):
        row = dict(off="-2354", drift="0", ticks="6", lost="0")
        query.return_value = [row]
        self.assertEqual(sc.clocks(None, None), -2354)
        for bad in (dict(drift="2000000"), dict(lost="1"), dict(ticks="1")):
            query.return_value = [dict(row, **bad)]
            with self.assertRaises(ValueError):
                sc.clocks(None, None)

    def test_limits_not_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for i in range(2):
                (root / f"policy{i:02}.txt").write_text(f"1000 {2000+i} 800 750")
            lo, hi = sc.limits(root, 1)
            self.assertEqual(lo["max_khz_at_boundaries"], {1000: 2})
            self.assertEqual(hi["max_khz_at_boundaries"], {2000: 1, 2001: 1})
