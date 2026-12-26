"""No device. Exercise journal interlocks, scene wire format and recovery."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import bench_run as runner
import scene_script

SCENE = dict(site=[915.051, -579.569, 13.13, 0, 1], camera=[1.25, 3.2, 1.55],
             poses=[[.42, 180], [.36, 90]])
LOG = ("01 reserved\nActive default network: none\nowner 18/18\nprofile 11/11\n"
       "attempt test1 diagnostic APK " + "1"*64 +
       "\nclean stop: True\noriginal APK restored\nprofile 11/11\n01 verified 8\n"
       "Active default network: none\nowner 18/18\n01 released\n")


class SceneTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.adapter = self.root/"adapter.py"
        self.adapter.write_text("raise SystemExit(4)")
        self.jobs = [("test1", "wall-off")]

    def test_wire(self):
        fmt = scene_script.compile_scene(SCENE)
        self.assertRegex(fmt, r"^SC01[0-9]{95}$")
        self.assertEqual([int(fmt[n:n+5])-50000 for n in range(4, 99, 5)],
                         [-3949, -16569, 30, 0, 1000, 1250, 3200, 1550, 2, 420, 180, 360, 90, 0, 0, 0, 0, 0, 0])
        for bad in [dict(camera=[0, 2.39, 2]), dict(site=[950, -579, 13, 0, 1]),
                    dict(site=[915, -579, 13, 1, 1]), dict(poses=[[float("nan"), 10]]),
                    dict(poses=[[.42, 360]]), dict(poses=[[.42, 180]]*6), dict(path="/tmp")]:
            with self.assertRaises(ValueError):
                scene_script.compile_scene({**SCENE, **bad})

    def test_native_wire(self):
        repo = Path(__file__).resolve().parents[2]
        code = """
#include <stdlib.h>
#include <fcntl.h>
#include <string.h>
#include <unistd.h>
#include <sys/stat.h>
#include <errno.h>
#include <assert.h>
#include "runtime/win32/fold8_scene.h"
int main(void) {
    struct fold_scene s={0};
    assert(fold_scene_read(AT_FDCWD,1,&s) && s.count==2);
    assert(s.pose[0].heading==180 && s.pose[1].heading==90 && s.ny==1);
    assert(!fold_scene_read(AT_FDCWD,0,&s));
    assert(!link("fold-pass953-scene","copy"));
    assert(!fold_scene_read(AT_FDCWD,1,&s));
    assert(!unlink("fold-pass953-scene"));
    assert(!symlink("copy","fold-pass953-scene"));
    assert(!fold_scene_read(AT_FDCWD,1,&s));
    return 0;
}
"""
        subprocess.run(["cc", "-I", str(repo), "-x", "c", "-", "-o", "scene"],
                       input=code, text=True, cwd=self.root, check=True)
        (self.root/"fold-pass953-scene").write_text(scene_script.compile_scene(SCENE))
        subprocess.run(["./scene"], check=True, cwd=self.root)

    def test_receipt(self):
        self.assertEqual(runner.receipt(LOG, "test1"), "1"*64)
        for word in ("reserved", "clean stop: True", "original APK restored", "owner 18/18", "released"):
            with self.assertRaises(ValueError):
                runner.receipt(LOG.replace(word, ""), "test1")

    def test_retired_job_never_invokes_adapter(self):
        with patch.object(runner.subprocess, "run") as call:
            for job in runner.ARCHIVED:
                with self.assertRaisesRegex(ValueError, "retired job"):
                    runner.run(self.root, [("old1", job)], self.adapter, SCENE)
            call.assert_not_called()

    def test_interrupted(self):
        with patch.object(runner.shutil, "disk_usage") as disk:
            disk.return_value.free = 4*1024**3
            with self.assertRaises(subprocess.CalledProcessError):
                runner.run(self.root, self.jobs, self.adapter, SCENE)
            journal = self.root/"receipts/test1.json"
            self.assertEqual(json.loads(journal.read_text())["state"], "pending")
            with self.assertRaisesRegex(ValueError, "unresolved"):
                runner.run(self.root, [("next1", "wheel-off")], self.adapter)
            with self.assertRaises(ValueError):
                runner.close_failed(self.root, "test1")
            (self.root/"test1.log").write_text(LOG)
            (self.root/"test1").mkdir()
            (self.root/"test1/fold-pass953.result").write_text("FAIL docks-no-floor")
            runner.close_failed(self.root, "test1")
            self.assertEqual(json.loads(journal.read_text())["state"], "failed")
            with self.assertRaises(ValueError):
                runner.run(self.root, self.jobs, self.adapter, SCENE)

    def test_refused_before_reservation(self):
        refused = ("Traceback (most recent call last):\n"
                   "    fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)\n"
                   "BlockingIOError: [Errno 35] Resource temporarily unavailable\n")
        with patch.object(runner.shutil, "disk_usage") as disk:
            disk.return_value.free = 4*1024**3
            with self.assertRaises(subprocess.CalledProcessError):
                runner.run(self.root, self.jobs, self.adapter, SCENE)
        path = self.root/"test1.log"
        for prefix in ("01 reserved\n", "attempt test1 diagnostic APK 123\n"):
            path.write_text(prefix+refused)
            with self.assertRaises(ValueError):
                runner.close_failed(self.root, "test1")
        path.write_text(refused)
        (self.root/"test1").mkdir()
        with self.assertRaises(ValueError):
            runner.close_failed(self.root, "test1")
        (self.root/"test1").rmdir()
        runner.close_failed(self.root, "test1")
        self.assertEqual(json.loads((self.root/"receipts/test1.json").read_text())["outcome"], "local-lock-busy")

    def test_stop_and_resume(self):
        with patch.object(runner, "inspect") as audit, patch.object(runner.subprocess, "run") as call:
            (self.root/"STOP").touch()
            with self.assertRaisesRegex(ValueError, "STOP"):
                runner.run(self.root, self.jobs, self.adapter, SCENE)
            call.assert_not_called()
            (self.root/"STOP").unlink()
            audit.return_value = {"files": {"adapter.py": runner.checksum(self.adapter)}}
            runner.run(self.root, self.jobs, scene=SCENE, adopt=True)
            runner.run(self.root, self.jobs, self.adapter, SCENE)
            call.assert_not_called()
            self.adapter.write_text("changed")
            with self.assertRaisesRegex(ValueError, "changed"):
                runner.run(self.root, self.jobs, self.adapter, SCENE)
            with self.assertRaisesRegex(ValueError, "recipe"):
                runner.run(self.root, self.jobs, self.adapter, {**SCENE, "poses": [[.31, 90]]})

if __name__ == "__main__":
    unittest.main()
