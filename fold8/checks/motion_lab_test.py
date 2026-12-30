"""Portable controls for the isolated motion lab. No game, renderer or device."""
import hashlib
import importlib.util
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import counter_fall

LAB = Path(__file__).resolve().parents[2] / "tools/motion"
spec = importlib.util.spec_from_file_location("pose_measure", LAB / "measure.py")
measure = importlib.util.module_from_spec(spec)
spec.loader.exec_module(measure)
spec = importlib.util.spec_from_file_location("roster", LAB / "roster.py")
roster = importlib.util.module_from_spec(spec)
spec.loader.exec_module(roster)
spec = importlib.util.spec_from_file_location("motion_guard", LAB / "guard.py")
guard = importlib.util.module_from_spec(spec)
with mock.patch.dict(sys.modules, roster=roster):
    spec.loader.exec_module(guard)


@unittest.skipUnless(shutil.which("cc"), "requires a C11 compiler")
class CounterFallTest(unittest.TestCase):
    def test_require_the_reviewed_constructor_and_external_calls(self):
        ctor = counter_fall.CONSTRUCTOR
        leaf = f"void L_{ctor}(CPU * __restrict c)\n{{\n    return;\n}}"
        gate = f"void L_{counter_fall.TASK}(CPU * __restrict c)\n{{\n    return;\n}}"
        review = {ctor: hashlib.sha256(leaf.encode()).hexdigest()}
        with tempfile.TemporaryDirectory() as work, mock.patch.object(counter_fall, "PROVENANCE", review):
            root = Path(work)
            unit = root / "gta4_chunk_000.c"
            for body, error in ((gate, "missing reviewed"), (leaf.replace("return;", "return ;") + "\n" + gate,
                                                          "function changed"),
                                (leaf + f"\nvoid f(CPU *c) {{ L_{ctor}(c); }}\n" + gate, "local death")):
                unit.write_bytes(body.encode())
                manifest = {"outputs":{"chunks/"+unit.name: hashlib.sha256(unit.read_bytes()).hexdigest()}}
                with self.assertRaisesRegex(ValueError, error):
                    counter_fall.stage(root, manifest)

    def test_only_a_fresh_copy_of_a_player_ko_is_eligible_once(self):
        with tempfile.TemporaryDirectory() as work:
            exe = Path(work) / "fall"
            subprocess.run(["cc", "-std=c11", "-O2", "-DGTA4_FOLD8_CE=1", "-Iruntime/core",
                            "fold8/checks/ce_fall.c", "runtime/motion/ce_fall.c", "-o", exe],
                           cwd=LAB.parents[1], check=True, timeout=60)
            subprocess.run([exe], check=True, timeout=10)

    def test_change_only_the_pinned_gate_on_a_staged_unit(self):
        body = (f"void L_{counter_fall.TASK}(CPU * __restrict c)\n{{\n"
                f"    if (!c->zf) goto L_0165BED2; /* {counter_fall.SITE}: sample */\n"
                "    if (spent) goto end;\n    eligible();\nend: return;\n}")
        source = ("/* prefix */\n"+body+"\n/* next */\n").encode()
        with tempfile.TemporaryDirectory() as work, mock.patch.dict(counter_fall.PROVENANCE, clear=True):
            chunks = Path(work)
            unit = chunks / "gta4_chunk_017.c"
            unit.write_bytes(source)
            manifest = {"outputs":{"chunks/"+unit.name:hashlib.sha256(source).hexdigest()}}
            with self.assertRaisesRegex(ValueError, "function changed"):
                counter_fall.stage(chunks, manifest)
            with mock.patch.object(counter_fall, "REVIEWED", hashlib.sha256(body.encode()).hexdigest()):
                path, updated = counter_fall.stage(chunks, manifest)
                self.assertEqual((path, path.read_bytes()), (unit,source))
                self.assertEqual([i for i,(a,b) in enumerate(zip(source.splitlines(),updated.splitlines()))
                                  if a != b],[3])
                self.assertIn(b"if (spent)",updated)
                self.assertIn(b"if (!c->zf && !gta4_paired_fall(c)) goto L_0165BED2;", updated)
                with self.assertRaises(ValueError):
                    counter_fall.with_fall(updated.decode())
                unit.write_bytes(source+b" ")
                with self.assertRaisesRegex(ValueError, "input changed"):
                    counter_fall.stage(chunks, manifest)
                (chunks/"gta4_chunk_002.c").write_bytes(source)
                with self.assertRaisesRegex(ValueError, "duplicate"):
                    counter_fall.stage(chunks, manifest)


class DodgeTest(unittest.TestCase):
    def test_expired_edge_and_mod_scope(self):
        root = LAB.parents[1]
        with tempfile.TemporaryDirectory() as work:
            exe = Path(work) / "dodge"
            subprocess.run(["cc", "-std=c11", "-O2", "-DGTA4_FOLD8_CE=1", "-Iruntime/core",
                            "fold8/checks/ce_dodge.c", "runtime/motion/ce_dodge.c", "-o", exe],
                           cwd=root, check=True, timeout=60)
            subprocess.run([exe], check=True, timeout=10)


class GuardTest(unittest.TestCase):
    @staticmethod
    def inputs():
        # Synthetic rows with distinctive values in every untouched column.
        def rule(name, tag):
            return b",".join([name.encode(), *(f"{tag}{i}".encode() for i in range(1, 42))]) + b"\r\n"

        rules = [rule("Test_is_opponent_ai_Act", "check"), rule("Tough_Block_High_Intro_Act", "guard"),
                 rule("Tough_Block_Kick_Act", "kick"), rule("Tough_Jab_Act", "jab")]
        rules += [rule(f"Dodge_{move}_Act", tag) for tag, move, _ in guard.MOVES]
        rules[1] = rules[1].replace(b",guard39,", b",Block_High_Res,")
        results = b"".join(guard.encode([name] + [tag+str(i) for i in range(1,43)])
                           for name, tag in [("Block_High_Res", "ai"), ("Block_High_Loop_Res", "hold")])
        raw = b"// RESULTS:\r\n\xfe\r\n// ACTIONS:\r\n" + b"".join(rules) + b"// RESULTS:\r\n\xff\r\n" + results
        defaults = b"".join(f"{tag} common:/data/{name}\n".encode() for tag, name in roster.BOUND.items())
        return {guard.TABLE: raw, "meleeanims.dat": b"demo", "default.dat": defaults}

    def test_only_new_defensive_choices(self):
        raw = self.inputs()[guard.TABLE]
        old, new = (data.splitlines(True) for data in (raw, guard.insert(raw)))
        self.assertEqual(new[:3] + new[4:-9] + new[-5:-1], old)
        cover = old[-2].decode().strip().split(",")
        cover[0], cover[5] = "MotionCover_Res", "hold5"
        self.assertEqual(new[-1], guard.encode(cover))
        check = new[3].decode().strip().split(",")
        rules = [line.decode().strip().split(",") for line in new[-9:-5]]
        self.assertEqual([check[i] for i in (0, 3, 4)], ["MotionCheckPlayer", "MotionFilter", "player"])
        self.assertEqual([x[0] for x in rules], ["MotionGuardHookL", "MotionGuardHookR",
                                                "MotionGuardJab", "MotionGuardCross"])
        for i, row in enumerate(rules):
            expected = old[4].decode().strip().split(",")
            tag = row[0].removeprefix("MotionGuard")
            expected[0], expected[5], expected[9] = row[0], "1", "1.0 : 500.0"
            expected[28:32] = [tag + "28", tag + "29", tag + "30", "kick31"]
            expected[2] = "jab2"
            expected[34:37] = ["1.0 : 1.4" if i < 2 else "1.1 : 1.6", tag + "35", check[0]]
            expected[38] = "Tough_Jab_Act"
            expected[39] = cover[0]
            self.assertEqual(row, expected)
        for bad in (old[4] + raw, raw.replace(b"guard41", b",x"), raw.replace(b"Dodge_Jab", b"Missing")):
            with self.assertRaises(ValueError):
                guard.insert(bad)

    def test_pin_inputs_and_keep_outputs_private(self):
        files = self.inputs()
        trial = guard.insert(files[guard.TABLE])

        def digest(name):
            return guard.sha256(files[name]).hexdigest()

        with tempfile.TemporaryDirectory() as work, mock.patch.multiple(
                guard, BASE=digest(guard.TABLE), GROUPS=digest("meleeanims.dat"),
                TABLES={"guard": guard.sha256(trial).hexdigest()}):
            root = Path(work)
            game, mod = root / "game", root / "mod"
            data = Path("common/data")
            for folder in (game, mod):
                (folder / data).mkdir(parents=True)
            for name, raw in files.items():
                (game / data / name).write_bytes(raw)
            (mod / data / "other").write_bytes(b"untouched")
            out = root / "trial"
            self.assertEqual(guard.build(game, out, [mod]).read_bytes(), trial)
            self.assertEqual(out.stat().st_mode & 0o077, 0)
            for name in files:
                conflict = mod / data / name
                conflict.write_bytes(b"conflict")
                with self.assertRaises(ValueError):
                    guard.build(game, root / "bad", [mod])
                self.assertFalse((root / "bad").exists())
                conflict.unlink()
            (root / "repo/.git").mkdir(parents=True)
            link = root / "alias"
            link.symlink_to(game, target_is_directory=True)
            for bad in (out, game / "new", mod / "new", link / "new", root / "repo/new"):
                with self.assertRaises(ValueError):
                    guard.build(game, bad, [mod])
            self.assertEqual(roster.loose(game), files)
            with mock.patch.dict(guard.TABLES, guard="wrong"):
                with self.assertRaises(ValueError):
                    guard.generate(files)

    def test_feint_only_during_straights_and_no_second_opponent_check(self):
        names = ("LockOn_Jab_Act", "Block_High_Intro_p_Act", "Block_High_Outro_p_Act",
                 "hook_R_Act", "hook_L_Act")
        actions = {name: [name] + [f"a{i}_{j}" for j in range(1, 42)] for i,name in enumerate(names)}
        results = {}
        for name in ("Jab_Res", "cross_R_Res", "DAM_Block_Left_Res", "DAM_Block_Right_Res"):
            result = [name] + [f"r{i}" for i in range(1, 43)]
            result[36] = result[38] = "None"
            results[name] = result
        records = b"".join(guard.encode(row) for row in [*actions.values(), *results.values()])
        raw = self.inputs()[guard.TABLE].replace(b"\xff", records+b"\xff")
        rule = actions[names[1]].copy()
        rule[0],rule[5],rule[9],rule[19] = "MotionFeint","0","1.0 : 500.0","0.067"
        rule[25:27] = ["a0_25", "a0_26"]
        rule[31],rule[32],rule[35],rule[36] = "kick31","1","-0.30 : 0.30","MotionBareOpponent"
        for mode in ("full","feint"):
            rows = guard.insert(raw, mode)
            self.assertEqual(rows.count(b"\r\nMotionBareOpponent,"), 1)
            self.assertEqual(rows.count(guard.encode(rule)), 1)
            self.assertEqual(rows.count(b"\r\nMotionCover_Res,"), int(mode=="full"))
            for name, window in (("Jab_Res","0.134 : 0.155"), ("cross_R_Res","0.134 : 0.220")):
                orig = results[name].copy()
                orig[36:38] = [rule[0], window]
                self.assertIn(guard.encode(orig), rows)
            for name in ("DAM_Block_Left_Res", "DAM_Block_Right_Res"):
                self.assertEqual(guard.encode(results[name]) in rows, mode=="feint")
        with self.assertRaisesRegex(ValueError, "occupied straight"):
            guard.insert(raw.replace(b",None,r37", b",other,r37",1), "feint")

    def test_manual_replies_use_two_spare_slots_and_keep_the_hold(self):
        actions = ["Block_High_Outro_p_Act", "LockOn_Jab_Act", "hook_R_Act", "hook_L_Act"]
        rows = {name: [name] + [f"a{i}_{j}" for j in range(1,42)] for i,name in enumerate(actions)}
        for side in ("Left", "Right"):
            name = f"DAM_Block_{side}_Res"
            row = [name] + [f"r{i}" for i in range(1,43)]
            row[36] = row[38] = "None"
            rows[name] = row
        extra = b"".join(guard.encode(row) for row in rows.values())
        raw = self.inputs()[guard.TABLE].replace(b"\xff", extra + b"\xff")

        def table(mode):
            records = guard.insert(raw, mode).decode("latin1").splitlines()
            return {r.split(",")[0]: r.split(",") for r in records if "," in r}

        expected = table("guard")
        for mode in ("reply", "both"):
            with self.subTest(mode=mode):
                result = table(mode)
                self.assertEqual(len(result), len(expected) + (3 if mode=="both" else -3))
                self.assertEqual("MotionGuardJab" in result, mode=="both")
                self.assertEqual("MotionCover_Res" in result, mode=="both")
                check = result["MotionBareOpponent"]
                self.assertEqual([check[i] for i in (3,9,13)], ["MotionFilter", "1.0 : 500.0", "unarmed"])
                for side in ("L", "R"):
                    move = rows[f"hook_{side}_Act"].copy()
                    move[0], move[4], move[7], move[9] = "MotionReply" + side, "player", "1", "1.0 : 500.0"
                    move[20:25] = rows[actions[0]][15:20]
                    move[25:27] = rows[actions[1]][25:27]
                    move[31], move[35], move[36] = "kick31", "-0.30 : 0.30", "MotionBareOpponent"
                    self.assertEqual(result[move[0]], move)
                for name,row in result.items():
                    if name.startswith("Motion"):
                        continue
                    old = expected[name].copy()
                    if name.startswith("DAM_Block_"):
                        old[36:40] = ["MotionReplyR", "0.297 : 0.396", "MotionReplyL", "0.297 : 0.396"]
                    self.assertEqual(row, old)
        with self.assertRaisesRegex(ValueError, "occupied"):
            guard.insert(raw.replace(b",None,r37", b",reserved,r37"), "reply")
        with self.assertRaisesRegex(ValueError, "43-column"):
            guard.insert(raw.replace(b"r42\r", b"x,x\r"), "both")
        with self.assertRaisesRegex(ValueError, "profile"):
            guard.insert(raw, "unsafe")

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("clang"), "Apple linker required")
    def test_ce_override_and_clean_rollback(self):
        from profiles_host import HARNESS, ROOT
        with tempfile.TemporaryDirectory() as work:
            tmp = Path(work)
            exe = tmp / "resolve"
            subprocess.run(["clang", "-DGTA4_FOLD8_CE=1", "-std=c11", "-O1", "-Wl,-dead_strip",
                            "-x", "c", "-", "runtime/win32/kernel32_shim.c", "-o", exe],
                           input=HARNESS, cwd=ROOT, check=True, text=True, timeout=60)
            rel = Path("common/data") / guard.TABLE
            guest = "C:\\GTAIV\\" + str(rel).replace("/", "\\")

            def selects(folder):
                result = subprocess.check_output([exe, guest, guest.upper(), str(rel)], cwd=tmp,
                                                 env={"HOME": work}, text=True, timeout=10)
                self.assertEqual(result.splitlines(), [str(folder / rel)] * 3)

            game, writable = Path("game"), Path("writable")
            for folder in [game, game / "update", writable]:
                path = tmp / folder / rel
                path.parent.mkdir(parents=True)
                path.write_bytes(b"demo")
                selects(writable if folder == writable else game)
            (tmp / writable / rel).unlink()
            selects(game)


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
