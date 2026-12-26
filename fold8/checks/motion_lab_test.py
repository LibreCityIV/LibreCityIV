"""Portable controls for the isolated motion lab. No game, renderer or device."""
import importlib.util
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

LAB = Path(__file__).resolve().parents[2] / "tools/motion"
spec = importlib.util.spec_from_file_location("pose_measure", LAB / "measure.py")
measure = importlib.util.module_from_spec(spec)
spec.loader.exec_module(measure)
spec = importlib.util.spec_from_file_location("roster", LAB / "roster.py")
roster = importlib.util.module_from_spec(spec)
spec.loader.exec_module(roster)


@unittest.skipUnless(shutil.which("cc"), "requires a C11 compiler")
class DodgeTest(unittest.TestCase):
    def test_expired_edge_and_mod_scope(self):
        root = LAB.parents[1]
        with tempfile.TemporaryDirectory() as work:
            exe = Path(work) / "dodge"
            subprocess.run(["cc", "-std=c11", "-O2", "-DGTA4_FOLD8_CE=1", "-Iruntime/core",
                            "fold8/checks/ce_dodge.c", "runtime/motion/ce_dodge.c", "-o", exe],
                           cwd=root, check=True, timeout=60)
            subprocess.run([exe], check=True, timeout=10)


class RegistrationTest(unittest.TestCase):
    def test_gait_columns_and_partial_updates(self):
        def model(name, group, file):
            return f"{name}, p, male, {group}\tgest, phone, face, vis, 0, {file} null 1,2 a b c\n".encode()

        def peds(*rows):
            return b"peds\n" + b"".join(rows) + b"end\nagrps\nignored, voice, 0\nend\n"

        base = {"default.dat": b"IDE common:/data/other.ide\nIDE common:/data/Peds.ide\n"
                               b"ANIMGRP common:/data/animgrp.dat\n",
                "animgrp.dat": b"MovementGroup(Streaming, Walk)\nMovementGroup(Streaming, walk\n",
                "peds.ide": peds(model("a", "Walk", "walk"), model("b", "base", "base"))}
        new = {**base, "peds.ide": peds(model("B", "slow", "base"),
                                        model("a", "walk", "slow"), model("c", "walk", "walk"))}
        result = roster.compare_gaits(base, new)
        self.assertEqual((result["animfile_changes"], result["animgroup_changes"]), (1, 1))
        self.assertEqual(result["only_animfile"], ["a"])
        self.assertEqual(result["only_animgroup"], ["b"])
        self.assertEqual(result["added_models"], ["c"])
        self.assertEqual(result["check_registration"], {"a": "slow"})
        self.assertIsNone(result["without_moveblend_rule"])
        self.assertEqual(result["disagreements"]["b"], {"animgroup": "slow", "animfile": "base"})
        new["animgrp.dat"] += b"MovementGroup(Resident, slow)\n"
        self.assertFalse(roster.compare_gaits(base, new)["check_registration"])
        new["animgrp.dat"] = b"MovementGroup(Streaming, slow)\n"
        result = roster.compare_gaits(base, new)
        self.assertEqual(result["check_registration"], {"c": "walk"})
        self.assertEqual(result["removed_groups"], ["walk"])
        self.assertEqual(result["added_groups"], ["slow"])
        resident = {**base, "animgrp.dat": b"MovementGroup(Resident, walk)\n"}
        self.assertEqual(roster.compare_gaits(base, resident)["residency_changes"], ["walk"])
        for bad in ({"peds.ide": peds(model("A", "g", "f"), model("a", "g", "f"))},
                    {"peds.ide": b"peds\n" + model("a", "g", "f")},
                    {"peds.ide": peds(b"incomplete row\n")}, {"peds.ide": peds()},
                    {"peds.ide": b"end\n"},
                    {"default.dat": base["default.dat"].replace(b"Peds", b"alternate")},
                    {"animgrp.dat": base["animgrp.dat"] + resident["animgrp.dat"]},
                    {"animgrp.dat": b"MovementGroup(unknown, slow)"}):
            with self.assertRaises(ValueError):
                roster.compare_gaits(base, {**base, **bad})

    def test_loose_gait_fallback_is_optional_and_one_level(self):
        names = b"p, t, m, base, g, p, f, v, 0, base, n, 1, 2, a, b, c"
        rule = b"MOVEMENT_GROUP slow FALLBACK_GROUP normal\n"
        base = {"default.dat": b"IDE common:/data/peds.ide\nANIMGRP common:/data/animgrp.dat\n",
                "animgrp.dat": b"MovementGroup(Resident, slow)\n",
                "peds.ide": b"peds\n" + names + b"\nend",
                "moveblend.dat": rule + b"SIMILAR_ANIMS\n{\nnormal\nslow\n}\n"}
        new = {**base, "peds.ide": base["peds.ide"].replace(b"base", b"Slow")}
        self.assertEqual(roster.compare_gaits(base, new)["without_moveblend_rule"], [])
        new["moveblend.dat"] = b"MOVEMENT_GROUP normal FALLBACK_GROUP base\n"
        result = roster.compare_gaits(base, new)
        self.assertEqual(result["without_moveblend_rule"], ["p"])
        self.assertEqual(result["moveblend_rule_changes"], ["normal", "slow"])
        for bad in (rule + rule.replace(b"normal", b"other"), rule.replace(b"FALLBACK_GROUP", b"")):
            with self.assertRaises(ValueError):
                roster.compare_gaits(base, {**new, "moveblend.dat": bad})
        with self.assertRaisesRegex(ValueError, "missing gait files"):
            roster.gaits({"default.dat": b""})

    def test_stances_keep_duplicates_and_compare_model_names(self):
        def actor(model, stance):
            return (model + ",-" * 17 + "," + stance + ",\n").encode()

        one = actor("A", "steady")
        base = {"default.dat": b"PEDPERSONALITY common:/data/PedPersonality.dat\n",
                "pedpersonality.dat": one + one + actor("b", "fast") + actor("orphan", "fast")}
        models = {"a": None, "b": None}
        result = roster.compare_stances(base, base, models)
        self.assertEqual(result["linked_names"], 2)
        self.assertEqual(result["unique_assignments"], {"steady": 1, "fast": 1})
        self.assertEqual(result["unmatched_names"], ["orphan"])
        self.assertEqual(result["repeated_names"], ["a"])
        swapped = {**base, "pedpersonality.dat": one + actor("a", "fast") + actor("B", "steady")
                   + actor("orphan", "fast")}
        result = roster.compare_stances(base, swapped, models)
        self.assertEqual(result["changed_names"], ["a", "b"])
        self.assertEqual(result["conflicting_names"], ["a"])
        self.assertEqual(result["unique_assignments"], {"steady": 1})
        with self.assertRaisesRegex(ValueError, "binding"):
            roster.stances({**base, "default.dat": b""})

    def test_require_the_bound_action_table(self):
        prefix = (b"MELEEANIMS common:/data/MeleeAnims.dat\r\n"
                  b"WEAPONINFO common:/data/WeaponInfo.xml\r\n")
        line = b"ACTIONTABLE common:/data/action_table.csv\r\n"
        roster.check_bindings(prefix + line)
        for bad in (b"", line * 2, b"#" + line, line.replace(b"table", b"backup")):
            with self.assertRaisesRegex(ValueError, "actiontable"):
                roster.check_bindings(prefix + bad)
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            data = root / "common/data"
            data.mkdir(parents=True)
            (data / "Action_Table.CSV").write_bytes(b"fixture")
            (data / "action_table_backup.csv").write_bytes(b"unused")
            self.assertEqual(roster.loose(root), {"action_table.csv": b"fixture"})

    def test_only_complete_pairs(self):
        def group(name, rows):
            return f"MELEE_ANIM_GROUP:\n{name} test solo net\n{rows}\nEND_ANIM_GROUP\n"
        data = (group("Unarmed_Player", "Left\nRight\nRight_Recoil -RotatesRoot")
                + group("Counters_Player", "Counter_A\nHit_Counter_A\nDodge_B")
                + group("Hits_Pool", "DAM_Block_A # comment")).encode()
        info = roster.summary(roster.registrations(data))
        self.assertEqual((info["moves"], info["with_recoil"], info["root_flags"]), (2, 1, 1))
        self.assertEqual((info["with_response"], info["dodges"], info["blocks"]), (1, 1, 1))
        for bad in (data*2, data[:-6], data.replace(b"Left", b"right")):
            with self.assertRaises(ValueError):
                roster.registrations(bad)

    def test_same_name_rows_and_partial_overlay(self):
        row = b"demo," + b"-," * 18
        xml = b'<test><weapon type="UNARMED"><d a="1" b="2"/></weapon></test>'
        peds = row + b"+watchfight\n" + row + b"+watchfighter\n"
        files = {"weaponinfo.xml": xml, "meleeanims.dat": b"", "pedpersonality.dat": peds,
                 "action_table.csv": b"one"}
        changes = dict(files)
        changes["weaponinfo.xml"] = xml.replace(b'a="1" b="2"', b'b="2" a="1"')
        changes["pedpersonality.dat"] = peds.replace(b"+watchfighter", b"+taxidriver+watchfighter")
        result = roster.compare(files, changes)
        self.assertFalse(result["unarmed_changed"])
        self.assertFalse(result["action_table_bytes_changed"])
        self.assertEqual(result["watch_changes"], 0)
        self.assertEqual(result["taxi_only"], 1)
        changes["weaponinfo.xml"] = xml.replace(b'a="1"', b'a="3"')
        changes["pedpersonality.dat"] = peds.replace(b"+watchfight", b"+off")
        changes["action_table.csv"] = b"two"
        result = roster.compare(files, changes)
        self.assertTrue(result["unarmed_changed"])
        self.assertTrue(result["action_table_bytes_changed"])
        self.assertFalse(result["registration_bytes_changed"])
        self.assertEqual(result["watch_changes"], 1)


def run_cpp(work, name):
    exe = work / name
    subprocess.run(["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-O2",
                    LAB / (name + ".cpp"), "-o", exe], check=True, timeout=60)
    return subprocess.check_output([exe], text=True, timeout=30)


@unittest.skipUnless(shutil.which("c++"), "requires a C++17 compiler")
class FootPlant(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.work = Path(tmp.name)
        cls.exe = measure.compile_filter(cls.work)

    def test_skeleton_and_boundaries(self):
        self.assertIn("40000 pose controls", run_cpp(self.work, "pose_check"))

    def test_sparring_and_stop(self):
        self.assertIn("10000 sweeps and six exchanges", run_cpp(self.work, "action_check"))

    def test_detachment_and_collision(self):
        self.assertIn("10201 inputs", run_cpp(self.work, "board_check"))

    @unittest.skipUnless(shutil.which("node"), "optional viewer needs Node")
    def test_playback(self):
        track = run_cpp(self.work, "record")
        result = subprocess.check_output(["node", LAB / "view/timeline_test.mjs"],
                                         input=track, text=True, timeout=30)
        self.assertIn("no lost or duplicate cues", result)

    def test_moving_support(self):
        results = measure.controls(self.exe)
        self.assertEqual(len(results), 24)
        for row in results:
            with self.subTest(case=row):
                self.assertTrue(row["complete"])
                self.assertFalse(row["singular"] or row["resets"] or row["excluded"])
                self.assertLess(row["length_error_m"], 1e-10)
                slip = row["slip_mm"]
                self.assertAlmostEqual(row["peak_ankle_m"], min(slip, 30) / 1000)
                self.assertEqual(row["limited"] > 0, slip > 30)
                self.assertAlmostEqual(row["after_mm"], 18.75 if slip == 50 else 0)
                if slip:
                    self.assertLess(row["after_mm"], row["before_mm"])

    def test_missing_and_ineligible(self):
        source = list(measure.fixture((2,), "toe", .02))
        source[10][-1] = 0
        source[12][3] = "other-generation"
        del source[15]
        result = measure.evaluate(self.exe, source)
        self.assertFalse(result["complete"])
        self.assertEqual(result["excluded"], 1)
        self.assertEqual(result["before"]["gaps"], result["after"]["gaps"])
        self.assertGreaterEqual(result["resets"], 4)

    def test_untrusted_pose(self):
        for k, bad in [(0, -1), (2, "unknown"), (3, ""), (17, "NaN"), (26, 2)]:
            source = list(measure.fixture((4,), "heel", 0))
            source[4][k] = bad
            with self.assertRaises(ValueError):
                measure.evaluate(self.exe, source)


@unittest.skipUnless(shutil.which("clang"), "requires Clang")
class ShoulderClearance(unittest.TestCase):
    def test_probe_matches_each_original_segment(self):
        with tempfile.TemporaryDirectory() as work:
            exe = Path(work) / "clearance"
            subprocess.run(["clang", "-std=c11", "-O2", "-DGTA4_FOLD8_CE=1",
                            LAB / "clearance.c", LAB.parents[1] / "runtime/motion/ce_sweep.c",
                            "-o", exe], check=True, timeout=30)
            rows = subprocess.check_output([exe], text=True, timeout=30).splitlines()
        self.assertIn("withdrawal and re-entry", rows[0])
        self.assertEqual(len(rows), 5)
        results = {}
        for line in rows[1:]:
            obstacle, *fields = line.split()
            counts = dict(field.split("=") for field in fields)
            self.assertEqual(counts["cases"], "10080")
            results[obstacle, counts["initial"]] = int(counts["hits"])
        self.assertGreater(results["wall", "hit"], results["wall", "skip"])
        self.assertEqual(results["sphere", "hit"], results["sphere", "skip"])


if __name__ == "__main__":
    unittest.main()
