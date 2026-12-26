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
    def test_game_uid_and_pid(self):
        policy = "10 21 com.winlator.cmod\n10 42 C:\\path\\GTAIV.exe\n20 33 GTAIV.exe"
        self.assertEqual(sc.ids(policy, True), ("10", "42"))
        self.assertEqual(sc.ids("  30 55 com.gta4recomp.fold8", False), ("30", "55"))
        with self.assertRaises(ValueError):
            sc.ids(policy+"\n10 15 GTAIV.exe", True)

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
