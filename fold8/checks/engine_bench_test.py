"""Portable checks of scene planning, receipt selection and screen-motion limits."""
from importlib.util import find_spec
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import apk
import engine_bench as bench
import playground as pg
import playground_framing as framing


class EngineBenchTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.spec = pg.read(bench.PILOT)

    def test_android_release_leaves_splashes_untouched(self):
        names = ["__wrap_L_"+s for s in ("0144F670", "015B5D20", "015DDBC0")]
        apk.check_iv_hooks(names, False)
        diagnostic = ["__wrap_L_"+s for s in ("012EE720", "012F0310", "0147FBF0", "01456AB0",
                                                "01206EB0", "01206D30", "016013E0")]
        for name in diagnostic:
            with self.assertRaisesRegex(SystemExit, "inventory"):
                apk.check_iv_hooks(names+[name], False)
        apk.check_iv_hooks(names+diagnostic, True)
        dodge = ["__wrap_L_0172D6A0"]
        fall = ["__wrap_L_01659FB0"]
        for scene in (False, True):
            control = names + (diagnostic if scene else [])
            apk.check_iv_hooks(control+dodge, scene, True)
            for enabled, linked in ((True, control), (False, control+dodge)):
                with self.assertRaisesRegex(SystemExit, "inventory"):
                    apk.check_iv_hooks(linked, scene, enabled)
            for enabled in (False, True):
                variant = control + (dodge if enabled else [])
                apk.check_iv_hooks(variant + fall, scene, enabled, paired_fall=True)
                for linked, requested in ((variant, True), (variant + fall, False)):
                    with self.assertRaisesRegex(SystemExit, "inventory"):
                        apk.check_iv_hooks(linked, scene, enabled, paired_fall=requested)
        links = ["__wrap_L_01484710", "__wrap_L_01484820"]
        for subset in ([], links[:1], links[1:]):
            with self.assertRaisesRegex(SystemExit, "inventory"):
                apk.check_iv_hooks(names+subset, False, entity_links=True)
        apk.check_iv_hooks(names+links, False, entity_links=True)
        apk.check_iv_hooks(names+diagnostic+links, True, entity_links=True)
        with self.assertRaisesRegex(SystemExit, "inventory"):
            apk.check_iv_hooks(names+links, False)

    def test_navigation_only_in_current_lab(self):
        for lab in (False, True):
            for fixture in (False, True):
                for legacy in (False, True):
                    args = SimpleNamespace(lab=lab, fixture=fixture, legacy_archive=legacy)
                    self.assertEqual(apk.navigation_lab(args), (lab, fixture, legacy) == (True, False, False))

    def test_entity_links_require_a_current_lab_and_separate_calls(self):
        args = SimpleNamespace(pgo=("USE",), fixture=False, diagnostic=False,
                               lab=True, legacy_archive=False, entity_links=True)
        self.assertEqual(apk.package_tag(args), "ce-use-links-lab")
        for key in ("lab", "legacy_archive", "fixture"):
            bad = SimpleNamespace(**{**vars(args), key: not getattr(args, key)})
            with self.assertRaisesRegex(SystemExit, "Entity links"):
                apk.package_tag(bad)

        rows = ["a[table.o]: g_gta4_lifted_funcs D 0 0"]
        for target, direct in (("01484710", ("013C0930", "014EA760", "014EA660")),
                               ("01484820", ("013C0AF0", "014EA0A0", "014EA0F0"))):
            rows.append(f"a[{target}.o]: L_{target} T 0 0")
            rows.append(f"a[table.o]: L_{target} U 0 0")
            for name in direct:
                rows.extend((f"a[{name}.o]: L_{name} T 0 0", f"a[{name}.o]: L_{target} U 0 0"))
        nm = "\n".join(rows)
        apk.check_link_callers(nm)
        for bad in (nm.replace("013C0930.o", "01484710.o"), nm.replace("a[table.o]: L_01484820 U 0 0", ""),
                    nm + "\na[other.o]: L_01484820 U 0 0", nm.replace(rows[-1], "")):
            with self.assertRaisesRegex(SystemExit, "callers"):
                apk.check_link_callers(bad)

    def test_portable_mac_jdk(self):
        jdk = self.root / "private jdk"
        (jdk/"bin").mkdir(parents=True)
        with patch.dict(apk.os.environ, JAVA_HOME=str(jdk)), \
                patch.object(apk.subprocess, "check_output", return_value="/system/jdk17\n") as lookup:
            (jdk/"release").write_text('JAVA_VERSION="17.0.15"\n')
            (jdk/"bin/java").touch()
            self.assertEqual(apk.mac_java_home(), "/system/jdk17")
            (jdk/"bin/javac").touch()
            self.assertEqual(apk.mac_java_home(), str(jdk.resolve()))
            (jdk/"release").write_text('JAVA_VERSION="21.0.4"\n')
            self.assertEqual(apk.mac_java_home(), "/system/jdk17")
            self.assertEqual(lookup.call_count, 2)

    def test_dodge_has_separate_lab_build(self):
        opts = ["--deps", "deps", "--out", "work"]
        for mode, package, tag in [
                ([], apk.APP_ID, "ce"),
                (["--diagnostic", "--lab"], apk.LAB_ID, "ce-diagnostic-game-lab"),
                (["--motion-lab"], apk.MOTION_ID, "ce-diagnostic-game-motion-lab"),
                (["--melee-dodge"], apk.MOTION_ID, "ce-diagnostic-game-melee-dodge-motion-lab"),
                (["--counter-fall", "lift"], apk.MOTION_ID, "ce-diagnostic-game-counter-fall-motion-lab"),
                (["--counter-fall", "lift", "--melee-dodge"], apk.MOTION_ID,
                 "ce-diagnostic-game-melee-dodge-counter-fall-motion-lab")]:
            args = apk.parse_args(opts + ["--archive", "example.a"] + mode)
            args.pgo = ("OFF", "", "")
            self.assertEqual(args.app_id, package)
            self.assertEqual(apk.package_tag(args), tag)
        args.app_id = apk.LAB_ID
        with self.assertRaisesRegex(SystemExit, "Lab"):
            apk.package_tag(args)
        for tag, app in [("ce-lab", apk.MOTION_ID), ("ce-motion-lab", apk.LAB_ID)]:
            with self.assertRaisesRegex(SystemExit, "destination"):
                apk.publish(None, self.root/(tag+".apk"), {}, {}, app_id=app)
        for trial in (["--motion-lab"], ["--melee-dodge"], ["--counter-fall", "lift"]):
            args = apk.parse_args(opts + ["--archive","test.a","--lab","--entity-links"] + trial)
            args.pgo = ("OFF", "", "")
            with self.assertRaisesRegex(SystemExit, "Entity links"):
                apk.package_tag(args)
        args = apk.parse_args(opts + ["--fixture", "--melee-dodge"])
        args.pgo = ("OFF", "", "")
        with self.assertRaisesRegex(SystemExit, "Fixture"):
            apk.package_tag(args)
        args = apk.parse_args(opts + ["--archive","test.a","--counter-fall","lift"])
        for mode, legacy in [("USE", False), ("OFF", True)]:
            args.pgo, args.legacy_archive = (mode, "", ""), legacy
            with self.assertRaisesRegex(SystemExit, "Counter fall"):
                apk.package_tag(args)

    def test_feature_coverage(self):
        catalog = bench.plan()
        self.assertEqual(catalog["markers"], ["iv-contact-ripples", "iv-rain-gusts"])
        self.assertEqual(catalog["archived"], ["drying", "getup", "wheel"])
        self.assertEqual(set(catalog["cases"]), {"gusts", "drying", "step", "wheel", "getup"})
        self.assertEqual(bench.CASES["step"]["marker"], bench.CASES["wheel"]["marker"])
        with patch.dict(bench.CASES, {"other": {"marker": "iv-unknown"}}):
            with self.assertRaisesRegex(ValueError, "coverage"):
                bench.plan()

    def test_pilot_isolated_and_stock(self):
        out = self.root / "stage"
        result = bench.stage(out)
        self.assertEqual(result, json.loads((out / "bench.json").read_text()))
        self.assertEqual(result["scope"], "setup_only")
        self.assertEqual(result["scenario_sha256"], pg.plan(self.spec)["sha256"])
        self.assertEqual((out / "fold-play").read_bytes(), pg.encode(self.spec))
        self.assertEqual([r["label"] for r in result["series"]], ["A0", "A1", "B", "A2"])
        for run in result["series"]:
            self.assertEqual(run["playground_arm"], "A")
            self.assertEqual(sorted(run["present"]+run["absent"]), bench.plan()["markers"])
            expected = ["iv-rain-gusts"] if run["label"] == "B" else []
            self.assertEqual(run["present"], expected)
            self.assertEqual([p.name for p in (out / run["label"]).iterdir()], expected)
        self.assertEqual((out / "B/iv-rain-gusts").stat().st_size, 0)
        with self.assertRaises(ValueError):
            bench.stage(out)

    def test_pilot_on_the_existing_driver(self):
        ticks = iter([1, 91, 91, 92, 95, 96, 186, 186, 187, 190])
        bursts = iter([[93, 94, 95], [188, 189, 190]])
        steps = pg.execute(self.spec, lambda: None, ticks.__next__,
                           lambda count: next(bursts), lambda _: self.fail("unexpected movement"))
        self.assertEqual([s["captured"] for s in steps if "captured" in s],
                         [[93, 94, 95], [188, 189, 190]])

    def test_archived_pairs(self):
        evidence = bench.PILOT.parents[1] / "evidence"
        report = json.loads((evidence / "engine-framing.json").read_bytes())
        audit = json.loads((evidence / "visual-playground.json").read_bytes())
        self.assertEqual(report["scenario_sha256"], audit["sha256"])
        runs = {run["arm"]: run["capture"] for run in audit["runs"]}
        rows = report["comparisons"]
        self.assertEqual(len(rows), 30)
        self.assertEqual(len({tuple(r["frames"]) for r in rows}), 30)
        for row in rows:
            a, b = row["pair"]
            g, i = row["group"]-1, row["index"]-1
            self.assertEqual(row["frames"], [runs[a][g][i], runs[b][g][i + (a == b)]])
            self.assertEqual(row["status"], "within_budget" if a == b else "drift")
            self.assertEqual(row["p90_px"] <= report["p90_limit_px"], a == b)

    def test_xml_trial_and_walk_rejected(self):
        for bad in ("rain.json", "stop-release.json"):
            with patch.object(bench, "PILOT", bench.PILOT.with_name(bad)):
                with self.assertRaisesRegex(ValueError, "review pilot"):
                    bench.stage(self.root / "bad")
        self.assertFalse((self.root / "bad").exists())

    def test_wrong_ce(self):
        (self.root / "GTAIV.exe").write_bytes(b"fixture")
        with self.assertRaisesRegex(ValueError, "expected original"):
            bench.registrations(self.root)

    def test_duplicate_timeline(self):
        folder = self.root / "play-A/trace"
        folder.mkdir(parents=True)
        (folder / "frames.csv").write_bytes(b"copy")
        series = {"runs": [{"arm": "A", "capture": [[15]]}]}
        with patch.object(pg, "series", return_value=series), patch.object(framing.playground_perfetto, "export"):
            with self.assertRaisesRegex(ValueError, "duplicate"):
                framing.runs(self.spec, [self.root, self.root])
        with self.assertRaisesRegex(ValueError, "independent"):
            framing.runs(self.spec, [self.root])

    def test_missing_data_and_group_order(self):
        entries = [("run1", self.root, [[2, 3], [9]]), ("run2", self.root, [[17, 18], [24]])]
        with patch.object(framing, "runs", return_value=entries), patch.object(framing, "read"), \
                patch.object(framing, "measure") as measure:
            measure.side_effect = [dict(status=x) for x in
                                   ("within_budget", "within_budget", "drift", "within_budget", "insufficient")]
            report = framing.compare(self.spec, [], 2)
            self.assertEqual(report["status"], "insufficient")
            self.assertEqual([row["frames"] for row in report["comparisons"]],
                             [[2, 3], [17, 18], [2, 17], [3, 18], [9, 24]])
        for limit in [0, -1, float("inf"), float("nan")]:
            with self.assertRaises(ValueError):
                framing.compare(self.spec, [], limit)

    @unittest.skipUnless(find_spec("cv2") and find_spec("numpy"), "needs the route OpenCV environment")
    def test_translation_and_coverage(self):
        import numpy as np
        blank = np.zeros((framing.HEIGHT, framing.WIDTH), dtype=np.uint8)
        pattern = blank.copy()
        rng = np.random.default_rng(42)
        for _ in range(600):
            y, x = rng.integers([65, 65], [720, 1940])
            pattern[y:y+13, x:x+13] = rng.integers(60, 255)
        self.assertEqual(framing.measure(blank, blank, 2)["status"], "insufficient")
        self.assertEqual(framing.measure(pattern, pattern, 2)["status"], "within_budget")
        shifted = np.roll(pattern, (3, 4), axis=(0, 1))
        report = framing.measure(pattern, shifted, 2)
        self.assertEqual(report["status"], "drift")
        self.assertAlmostEqual(report["median_px"], 5, delta=.1)
        pattern[:, 470:] = 0
        self.assertEqual(framing.measure(pattern, pattern, 2)["status"], "insufficient")
        image = self.root / "partial.ppm"
        image.write_bytes(framing.HEADER + b"\0")
        with self.assertRaisesRegex(ValueError, "incomplete"):
            framing.read(image)


if __name__ == "__main__":
    unittest.main()
