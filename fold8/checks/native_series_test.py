"""Synthetic A/A, A/B and B/A plans and observations for the native-only CLI."""
from contextlib import redirect_stdout
import csv
from datetime import timezone
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import build_record as record
import drive_series_test as legacy
from native_identity_test import log_line, package, pin, profile
import native_series as native


def example(folder, change="stream_wait", order="AAABBA", *, lab=False):
    a = package(lab=lab)
    arms = dict(A=pin(folder/"records", a))
    if change != "none":
        b = package("USE", lab=lab) if change == "pgo" else a
        arms["B"] = pin(folder/"records", b, change == "pgo")
    plan = dict(schema=native.SCHEMA, order=order, change=change, arms=arms,
                sessions=[f"private-{i}" for i in range(len(order))],
                distance_m=[0, 250], capture_ms=[5000, 105000])
    path = folder/"plan.json"
    path.write_bytes(record.encode(plan))
    for i, (name, arm) in enumerate(zip(plan["sessions"], order)):
        root = folder/name
        legacy.capture(root, False, i*300)
        if lab:
            layer = root/"layer"
            layer.write_text(layer.read_text().replace("fold8/", "fold8.lab3/"))
        root.with_suffix(".log").write_text("target "+arms[arm]["apk_sha256"]+"\n")
        # FoldDrive reads the Present counter already used by FoldProfiler.
        # seat/start and the last drive/done each share a single poll.
        drive = root/"fold-drive.csv"
        with drive.open() as stream:
            rows = list(csv.DictReader(stream))
        for row in rows:
            frame = 300 + int(row["elapsed_ms"])*30//1000
            row["frame"] = {"loaded": 30, "door": 90, "parked": 150}.get(row["phase"], frame)
        with drive.open("w") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        profile(root, arms[arm]["stream_wait"], legacy.mock.START+i*300)
        obs = dict(session=name, arm=arm, outcome="complete", plan_sha256=record.identity(plan),
                   capture_sha256=native.capture_id(root), profile_sha256=record.identity("profile"),
                   panel="inner", charging=False, brightness=50,
                   scene=[dict(i=n, observed_ns=10**16+(i*300+n)*10**9-500_000_000,
                               camera=[n, 2, 3], angles=[0, 0, 0], fov=60, traffic=3,
                               weather="dry", minute=720, mission="free") for n in range(1, 101)])
        (root/"observations.json").write_bytes(record.encode(obs))
    return path


def audit(plan):
    return native.audit(plan, legacy.mock.OFFSETS, timezone.utc)


def edit(root, **updates):
    path = root/"observations.json"
    data = record.read(path)
    path.write_bytes(record.encode(dict(data, capture_sha256=native.capture_id(root)) | updates))


class NativeTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name)
        self.a, self.b = self.folder/"private-0", self.folder/"private-1"

    def test_orders_and_actual_flag(self):
        path = example(self.folder)
        result = audit(path)
        self.assertEqual(result["status"], "eligible", result)
        self.assertEqual([p["order"] for p in result["pairs"]], ["AA", "AB", "BA"])
        self.assertEqual(result["pairs"][-1]["sequence"], [6, 5])
        self.assertEqual(result["comparison_ranges"]["full_delta_per_1000"], [0, 0])
        self.assertEqual([r["capture"]["max_ns"] for r in result["attempts"]], [500_000_000]*6)
        root = self.folder/"private-3"
        log = root/"run.log"
        log.write_text(log.read_text().replace("enabled=0", "enabled=1"))
        edit(root)
        result = audit(path)
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(result["attempts"][3]["reason"], "applied_flags")

    def test_same_apk_with_undeclared_wait_change(self):
        path = example(self.folder, "none", "AA")
        for root in (self.a, self.b):
            log = root/"run.log"
            lines = log.read_text().splitlines()
            i = next(i for i, line in enumerate(lines) if "Enabling frame rate limiter" in line)
            lines.insert(i+1, lines[i].split("Presenter:")[0]+"Fold8 presenter absolute sleep active")
            log.write_text("\n".join(lines)+"\n")
            edit(root)
            result = audit(path)
            if root == self.a:
                self.assertEqual(result.get("reason"), "conditions", result)
            else:
                self.assertEqual(result["status"], "eligible", result)
        with log.open("a") as out:
            print("warn: Fold8 presenter sleep failed 22, reverting to DXVK", file=out)
        edit(self.b)
        self.assertEqual(audit(path)["status"], "rejected")

    def test_lab_comparison_checks_layer_against_build(self):
        path = example(self.folder, lab=True)
        self.assertEqual(audit(path)["status"], "eligible")
        layer = self.b/"layer"
        layer.write_text(layer.read_text().replace("fold8.lab3/", "fold8/"))
        edit(self.b)
        self.assertEqual(audit(path)["attempts"][1]["reason"], "layer_package")

    def test_distinct_apks_and_cli(self):
        path = example(self.folder, "pgo", "AABAAB")
        args = ["native_series.py", "--plan", str(path), "--trace", "private.trace", "--log-zone", "UTC"]
        with patch.object(sys, "argv", args), patch.object(native.series.motion, "clocks",
                return_value=legacy.mock.OFFSETS), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(native.main(), 0, out.getvalue())
        result = json.loads(out.getvalue())
        self.assertEqual([p["order"] for p in result["pairs"]], ["AA", "BA", "AB"])
        self.assertNotIn("private", out.getvalue())
        self.assertNotIn("sha256", out.getvalue())

    def test_equal_cached_temperatures_do_not_match_different_starts(self):
        plan = example(self.folder, "none", "AA")

        def capture(folder, live):
            (folder/"heat.csv").write_text("t,status,skin,live\n" +
                "".join(f"{i},1,39,{live}\n" for i in range(230)))
            edit(folder)

        capture(self.a, 34.8)
        self.assertEqual(audit(plan)["reason"], "temperature_source")
        capture(self.b, 31.0)
        self.assertEqual(audit(plan)["reason"], "initial_temperature")
        capture(self.b, 35.8)
        self.assertEqual(audit(plan)["status"], "eligible")
        capture(self.b, 45)
        self.assertEqual(audit(plan)["status"], "rejected")

    def test_thermal_and_scene_contract(self):
        path = example(self.folder, "none", "AA")
        self.assertEqual(audit(path)["status"], "eligible")
        heat = self.b/"heat.csv"
        old = heat.read_text()
        heat.write_text(old.replace(",39\n", ",44\n"))
        edit(self.b)
        self.assertEqual(audit(path)["reason"], "initial_temperature")
        heat.write_text(old)
        scene = record.read(self.b/"observations.json")["scene"]
        for key, value in (("camera", [30, 2, 3]), ("angles", [3, 0, 0]), ("fov", 62),
                           ("weather", "rain"), ("traffic", 4), ("mission", "changed"), ("minute", 760)):
            with self.subTest(key=key):
                edit(self.b, scene=[dict(scene[0], **{key: value}), *scene[1:]])
                self.assertIn(audit(path)["reason"], ("camera", "scene"))
        edit(self.b, scene=scene[:-1])
        self.assertEqual(audit(path)["status"], "insufficient")
        edit(self.b, scene=[dict(scene[0], observed_ns=scene[1]["observed_ns"]), *scene[1:]])
        self.assertEqual(audit(path)["attempts"][1]["reason"], "scene_time")

    def test_attempts_are_never_filtered(self):
        path = example(self.folder, "none", "AA")
        edit(self.a, outcome="failed")
        (self.b/"observations.json").unlink()
        result = audit(path)
        self.assertEqual(result["status"], "rejected")
        self.assertEqual([x["status"] for x in result["attempts"]], ["rejected", "insufficient"])
        self.assertNotIn("pairs", result)
        edit(self.a, outcome="skipped")
        self.assertEqual(audit(path)["attempts"][0]["reason"], "skipped")
        edit(self.a, outcome="complete")
        self.assertEqual(audit(path)["status"], "insufficient")

    def test_control_drift_across_two_independent_pairs(self):
        path = example(self.folder, "none", "AAAA")
        self.assertEqual([p["order"] for p in audit(path)["pairs"]], ["AA", "AA"])
        for i in (2, 3):
            root = self.folder/f"private-{i}"
            # Retain endpoints but display every second frame for two seconds.
            for n in (30, 31):
                sample = root/f"layer{n}.txt"
                lines = sample.read_text().splitlines()
                sample.write_text("\n".join([lines[0], *lines[1::2]]))
            edit(root)
        self.assertEqual(audit(path)["reason"], "unstable_control")

    def test_relabelled_copy_is_not_independent(self):
        path = example(self.folder, "none", "AA")
        next(self.b.glob("fold-profiler-*.csv")).unlink()
        shutil.copytree(self.a, self.b, dirs_exist_ok=True)
        edit(self.b, session=self.b.name)
        result = audit(path)
        self.assertEqual(result["status"], "rejected")
        self.assertIn("repeated", result["reason"])

    def test_match_uses_scene_before_distance_tiebreak(self):
        path = example(self.folder, "none", "AA")
        drive = self.b/"fold-drive.csv"
        with drive.open() as stream:
            rows = list(csv.DictReader(stream))
        for row in rows:
            t = int(row["elapsed_ms"])
            row["y"] = float(row["y"])+max(0, min(2, (t-22250)/1000, (104250-t)/1000))
            if 22250 < t <= 24250 or 102250 < t <= 104250:
                row["speed"] = 2 if t <= 24250 else 0
        with drive.open("w") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
        edit(self.b)
        result = audit(path)
        self.assertEqual(result["status"], "eligible", result.get("reason"))
        self.assertEqual(result["pairs"][0]["matched"][0]["windows"], 84)

    def test_conditions_and_missing_plan(self):
        path = example(self.folder, "none", "AA")
        edit(self.b, profile_sha256=record.identity("changed"))
        self.assertEqual(audit(path)["reason"], "conditions")
        plan = record.read(path)
        del plan["capture_ms"]
        path.write_bytes(record.encode(plan))
        self.assertEqual(audit(path)["status"], "insufficient")

    def test_log_evidence_in_one_launch(self):
        path = example(self.folder, "none", "AA")
        log = self.b/"run.log"
        lines = log.read_text().splitlines()
        for marker in ("[FOLD8_TELEM]", "GTA4Native"):
            with self.subTest(marker=marker):
                log.write_text("\n".join(s.replace(" 456 ", " 987 ", 1) if marker in s else s for s in lines))
                edit(self.b)
                self.assertEqual(audit(path)["attempts"][1]["reason"], "mixed_launch")
        later = list(lines)
        i = next(i for i, s in enumerate(lines) if "Verified GTAIV" in s)
        later[i] = "12-22"+lines[i][5:]
        log.write_text("\n".join(later))
        edit(self.b)
        self.assertEqual(audit(path)["attempts"][1]["reason"], "log_time")
        i = next(i for i, s in enumerate(lines) if "waits=" in s)
        lines[i], lines[i+1] = lines[i+1], lines[i]
        log.write_text("\n".join(lines))
        edit(self.b)
        self.assertEqual(audit(path)["attempts"][1]["reason"], "launch_order")

    def test_complete_present_history_required(self):
        path = example(self.folder, "none", "AA")
        profile_path, = self.b.glob("fold-profiler-*.csv")
        raw = profile_path.read_text()
        rows = raw.splitlines()
        first = next(i for i, r in enumerate(rows) if r.startswith("1,"))
        sparse = [*rows[:first+1], "2,"+rows[-4].split(",", 1)[1], *rows[-3:]]
        def late(row):
            fields = row.split(",")
            fields[5] = str(int(fields[5])+500_000_000)
            return ",".join(fields)

        for changed, reason in (
                ("\n".join(sparse), "drive_frame_coverage"),
                ("\n".join(rows[:first+6006]+rows[-3:]), "drive_frame_coverage"),
                ("\n".join(rows[:first+10]+rows[first+11:]), "profiler_sequence"),
                ("\n".join(late(r) if r[0].isdigit() else r for r in rows), "drive_frame_time"),
                (raw.replace(",0,0,1,1,1,1", ",1,1,1,1,1,1"), "pause_epoch"),
                (raw.replace(",0,0,1,1,1,1", ",0,1,1,1,1,1", 1), "pause_epoch"),
                (raw.replace(",dev,", ",sc,", 1), "interrupted_present")):
            with self.subTest(reason=reason):
                profile_path.write_text(changed)
                edit(self.b)
                self.assertEqual(audit(path)["attempts"][1]["reason"], reason)
        profile_path.write_text(raw.replace(",dev,", ",sc,"))
        edit(self.b)
        self.assertEqual(audit(path)["reason"], "conditions")

    def test_startup_refresh_and_cpu_timing(self):
        path = example(self.folder, "none", "AA")
        profile_path, = self.b.glob("fold-profiler-*.csv")
        profile_path.write_text(profile_path.read_text().replace("refresh_millihz=60000", "refresh_millihz=120000"))
        log = self.b/"run.log"
        lines = log.read_text().replace(" fps=", " timing=cpu_present intervals=30 pending_ns=0 "
                                        "max_ns=500000000 stalls=1 partial_stalls=0 fps=").splitlines()
        def display(t, rate):
            i = next(i for i, s in enumerate(lines) if f"frame={300+t*30} " in s)
            lines.insert(i, log_line(legacy.mock.START+300+t, "GTA4JNI", f"Fold8 display: {rate} mHz"))
            log.write_text("\n".join(lines))
            edit(self.b)
            return audit(path)

        result = display(1, 60000)
        self.assertEqual(result["status"], "eligible", result)
        self.assertEqual(result["attempts"][1]["initial_refresh_millihz"], 120000)
        self.assertEqual(result["pairs"][0]["full_delta_per_1000"], 0)
        self.assertEqual(display(15, 120000)["attempts"][1]["reason"], "display_refresh")

    def test_repeated_or_misidentified_sessions(self):
        path = example(self.folder, "none", "AA")
        edit(self.b, session=self.a.name)
        self.assertEqual(audit(path)["attempts"][1]["reason"], "attempt_identity")
        edit(self.b, session=self.b.name)
        self.b.with_suffix(".log").write_text("target "+"c"*64+"\n")
        self.assertEqual(audit(path)["attempts"][1]["reason"], "capture_changed")
        edit(self.b)
        self.assertEqual(audit(path)["attempts"][1]["reason"], "controller_target")
        plan = record.read(path)
        path.write_bytes(record.encode(dict(plan, sessions=[self.a.name]*2)))
        self.assertEqual(audit(path)["reason"], "session_list")
        path.write_bytes(record.encode(dict(plan, order="AB")))
        self.assertEqual(audit(path)["reason"], "contract_or_order")

    def test_full_capture_keeps_a_freeze_outside_moving_subset(self):
        path = example(self.folder, "none", "AA")
        # Replace a stopped window by one 1 s interval, retaining both endpoints.
        sample = self.b/"layer10.txt"
        rows = sample.read_text().splitlines()
        sample.write_text("\n".join([*rows[:2], rows[-1]]))
        edit(self.b)
        result = audit(path)
        self.assertEqual(result["status"], "eligible", result)
        full = result["attempts"][1]["capture"]
        self.assertEqual((full["max_ns"], full["gaps_ge_500_ms"]), (10**9, 2))
        self.assertEqual(result["pairs"][0]["matched"][1]["max_ns"], 500_000_000)
        self.assertGreater(result["pairs"][0]["full_delta_per_1000"], 0)
        self.assertEqual(result["pairs"][0]["matched_delta_per_1000"], 0)
        # A completed prefix cannot stand in for the missing tail.
        sf = self.b/"sf.jsonl"
        sf.write_text("\n".join(sf.read_text().splitlines()[:-1]))
        edit(self.b)
        self.assertEqual(audit(path)["status"], "insufficient")

    def test_pacing_does_not_bridge_unmatched_windows(self):
        windows = [dict(i=i, intervals=1) for i in range(1, 4)]
        times = [(i*50_000_000, 1, 1) for i in range(4)]
        run = SimpleNamespace(display=(windows, times, {times[1][0]: 1, times[2][0]: 2}))
        full = native.pacing(run)
        moving = native.pacing(run, windows[::2])
        self.assertEqual((full["longest_over_49_9_ms_streak"], full["replaced"]), (3, 3))
        self.assertEqual((moving["longest_over_49_9_ms_streak"], moving["replaced"]), (1, 1))


if __name__ == "__main__":
    unittest.main()
