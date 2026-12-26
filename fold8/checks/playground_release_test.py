"""One-shot recorder and controller, using no game or USB data."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import playground as pg
import playground_inspect as inspect
import playground_overlay as overlay
import playground_perfetto as perfetto


HERE = Path(__file__).resolve().parent
HEADER = HERE.parents[1] / "runtime/d3d9_bridge/fold8_trace.h"
SPEC = HERE.parent / "playground/stop-release.json"


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        self.spec = pg.read(SPEC)

    def test_bounded_request(self):
        self.assertEqual(pg.encode(self.spec)[:4], b"PGW3")
        for bad in (None, True, 0, 4, "1", 1.5):
            spec = deepcopy(self.spec)
            spec["steps"][0]["capture_on_release"] = bad
            with self.assertRaises(ValueError):
                pg.plan(spec)
        for extra in (dict(op="walk", ms=1200), dict(op="capture", frames=1)):
            with self.assertRaisesRegex(ValueError, "single initial walk"):
                pg.plan(dict(self.spec, steps=self.spec["steps"]+[extra]))
        header = overlay.trace_overlay(HEADER.read_text())
        with self.assertRaises(ValueError):
            overlay.trace_overlay(header)

    def test_controller_only_waits(self):
        guard, trigger, walk = Mock(), Mock(), Mock()
        with self.assertRaisesRegex(ValueError, "observer missing"):
            pg.execute(self.spec, guard, lambda: 10, trigger, walk)
        walk.assert_not_called()
        for ids in ([18, 19, 20], [18, 19], [18, 20, 21], [10, 11, 12], [20, 21, 22]):
            observer = Mock(return_value=ids)
            frames = iter([10, 21, 22, 142, 143])
            args = (self.spec, guard, frames.__next__, trigger, walk, observer)
            if ids == [18, 19, 20]:
                steps = pg.execute(*args)
                self.assertEqual(steps[0]["captured"], ids)
            else:
                with self.assertRaises(ValueError):
                    pg.execute(*args)
            observer.assert_called_once_with(3)
            trigger.assert_not_called()

    @unittest.skipUnless(shutil.which("clang++"), "need clang++ for recorder")
    def test_release_and_audit(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root/"fold8_trace.h").write_text(overlay.trace_overlay(HEADER.read_text()))
            subprocess.run(["clang++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-O1",
                            "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-I", root,
                            HERE/"playground_release.cpp", "-o", "probe"], cwd=root, check=True)
            result = subprocess.run(["./probe"], cwd=root, capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            for n in (1, 2, 3):
                with self.subTest(count=n):
                    self.check_run(root, n)

    def check_run(self, root, n):
        run = root / str(n)
        run.mkdir()
        trace = run/"trace"
        (root/f"trace{n}").rename(trace)
        spec = deepcopy(self.spec)
        walk = spec["steps"][0]
        walk["capture_on_release"] = n
        manifest = pg.plan(spec)
        ids = list(range(1989, 1989+n))
        (run/"route").mkdir()
        (run/"route/result.json").write_text('{"ok":true,"outcome":"street","pid":12}')
        obs = [f"[FoldMotion] frame={f} delta={f-1478} known=3f playing={mask} samples={f-1477}"
               for f, mask in ((1478,"00"), (1989,"01"), (2040,"00"), (2078,"00"))]
        log = ("[FoldTrace] start test/fold-traces/42\n"
               f"[FoldPlayRelease] frames={n}\n"
               "[FoldPlay] weather=4 minutes=889 heading=87.0772705 result=ok\n"
               "[FoldRainMetrics] delta=4 prev=4 new=4 forced=4 rainZ=-25 workingZ=-25 stormZ=-40\n")
        (run/"run.log").write_text(log+"\n".join(obs))
        with patch.object(pg.capture, "guard"), patch.object(pg.capture, "trigger") as manual, \
                patch.object(pg.capture, "recent", return_value="42"), \
                patch.object(pg.capture, "listing", return_value=[f.name for f in trace.iterdir()]), \
                patch.object(pg.capture, "shell", side_effect=["1949", "", "1992", "1993", "2113", "2114"]):
            receipt = pg.replay(spec, "A", "test", 12, Mock(), run)
            manual.assert_not_called()
            self.assertEqual(receipt["steps"][0]["captured"], ids)
        result = pg.audit(spec, "A", run)
        summary = dict(sha256=manifest["sha256"], runs=[result])
        inspected = inspect.analyze(manifest, summary, required=inspect.CHECKS)
        self.assertEqual(inspected["status"], "ok")
        self.assertEqual(inspected["walks"][0]["runs"][0]["captured_frames"], ids)
        result.update(capture=[[f+1 for f in ids]], capture_relative=[511])
        with self.assertRaisesRegex(ValueError, "missed W release"):
            inspect.analyze(manifest, summary)
        receipt["steps"][0]["captured"] = [f+1 for f in ids]
        (run/"receipt.json").write_text(json.dumps(receipt))
        with self.assertRaisesRegex(ValueError, "missed W release"):
            pg.audit(spec, "A", run)
        path = trace/"actions.csv"
        text = path.read_text()
        path.write_text(text.replace("play.arm,", "play.arm,4"))
        with self.assertRaisesRegex(ValueError, "invalid W release"):
            perfetto.export(run)
        path.write_text(text.replace("\n1988,", "\n1987,", 1))
        with self.assertRaises(ValueError):
            perfetto.export(run)


if __name__ == "__main__":
    unittest.main()
