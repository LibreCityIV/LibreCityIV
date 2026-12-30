"""Supervisor tests with a synthetic child and no game, video or private config."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import rage_run as rage
import rage_report as reader

# sys.executable stands in for MacVisual and "game" is this temporary Python script.
CHILD = """
import os, sys, time
from pathlib import Path
path = Path(sys.argv[1])
assert sys.argv[3:] == ['640', '480']
assert not any(k.startswith(('GTA4_', 'DW8_', 'DXVK_', 'VK_', 'MVK_', 'DYLD_', 'SDL_'))
               and k != 'GTA4_RAGE_STRIDE' for k in os.environ)
import csv
stride = int(os.environ['GTA4_RAGE_STRIDE'])
with (path/'visibility.csv').open('w', newline='') as stream:
    writer = csv.writer(stream)
    writer.writerow(['frame','stride',*FIELDS])
    for frame in range(123):
        writer.writerow([frame, stride, *(int(stride and k in ('outer','sampled','zero','a_zero','entry_zero'))
                                        for k in FIELDS)])
(path/'fold-pass953.csv').write_text('fixture')
(path/'fold-pass953.result').write_text('OK 953 42\\n')
while not (path/'stop').exists():
    time.sleep(.01)
print('[host] Reached --max-frames 123 cleanly; exiting with code 0.')
"""


class RageTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        disk = patch.object(rage.shutil, "disk_usage")
        disk.start().return_value.free = 3*1024**3
        self.addCleanup(disk.stop)
        self.paths = dict(host=Path(sys.executable), runs=self.root/"runs", game=self.root/"fake.py",
                          slot=self.root/"slot", social=self.root/"test.dll", vk=self.root)
        for key in ("slot", "social"):
            self.paths[key].write_bytes(b"fixture")
        (self.root/"libMoltenVK.dylib").touch()
        self.paths["game"].write_text(f"FIELDS = {reader.FIELDS!r}\n" + CHILD)
        self.output = io.StringIO()
        out = redirect_stdout(self.output)
        out.__enter__()
        self.addCleanup(out.__exit__, None, None, None)

    def test_control_and_sample(self):
        for case, stride in (("transition", 0), ("wheel", 16)):
            audit = dict(case=case, order="A", triggered=True, cuts=[dict(observed=True, first=2, last=9)])
            with patch.dict(os.environ, GTA4_MAC_WATCH="1", GTA4_MAC_FD="1", DXVK_CONFIG="x",
                            DW8_FRAME_STATS_CSV="x", GTA4_GAME_DIR="x", VK_ICD_FILENAMES="x"), \
                    patch.object(reader.scenes, "audit", return_value=audit):
                rage.run(self.paths, case, stride, 5)
            path = Path(self.output.getvalue().splitlines()[-1])
            meta = json.loads((path/"take.json").read_text())
            self.assertEqual((meta["scope"], meta["status"], meta["stride"]), ("mac_rage", "ok", stride))
            self.assertEqual(meta["inputs"]["size"], [640, 480])
            self.assertEqual(meta["hashes"], {f: reader.checksum(path/f) for f in reader.FILES})
            self.assertEqual(json.loads((path/"audit.json").read_text()), audit)
            self.assertEqual((path/"visibility.csv").read_text().splitlines()[1].split(",")[1], str(stride))

    def test_short_collection_is_not_success(self):
        script = self.paths["game"]
        script.write_text(script.read_text().replace("range(123)", "range(122)"))
        audit = dict(case="wheel", order="A", triggered=True, cuts=[dict(observed=True, first=2, last=9)])
        with patch.object(reader.scenes, "audit", return_value=audit), self.assertRaisesRegex(ValueError, "incomplete"):
            rage.run(self.paths, "wheel", 1, 5)
        self.assert_failed()

    def test_require_session_receipt(self):
        stub = self.paths["game"]
        text = stub.read_text().replace("sys.argv[3:]", "sys.argv[3:5]")
        audit = dict(case="wheel", order="A", triggered=True, cuts=[dict(observed=True, first=2, last=9)])
        with patch.object(reader.scenes, "audit", return_value=audit):
            for line in ("", "MacVisual admitted limit=2 slot=2 pad=off",
                         "MacVisual admitted limit=1 slot=0 pad=off", "MacVisual admitted limit=2 slot=0 pad=on"):
                stub.write_text(f"print({line!r})\n"+text)
                with self.assertRaisesRegex(ValueError, "session admission"):
                    rage.run(self.paths, "wheel", 1, 5, sessions=2)
            stub.write_text(text+"\nprint('MacVisual admitted limit='+sys.argv[5]+' slot=1 pad=off')\n")
            rage.run(self.paths, "wheel", 1, 5, sessions=2)
            path = Path(self.output.getvalue().splitlines()[-1])
            self.assertEqual(json.loads((path/"take.json").read_text())["inputs"]["sessions"], 2)
            self.assertEqual(reader.finish(path, "wheel", 1, replay=True, sessions=2)[-1], 1)
            with self.assertRaisesRegex(ValueError, "session admission"):
                reader.finish(path, "wheel", 1, replay=True)

    def test_queue_timeout(self):
        with patch.object(rage.subprocess, "Popen") as start, patch.object(rage.time, "monotonic", side_effect=[0, 3]):
            child = start.return_value.__enter__.return_value
            child.poll.return_value = None
            with self.assertRaisesRegex(ValueError, "queue timeout"):
                rage.run(self.paths, "wheel", 1, 30, sessions=2, wait=2)
            child.wait.assert_called_once()
        self.assert_failed()

    def test_timeout_reaps_child(self):
        with patch.object(rage.subprocess, "Popen") as start, patch.object(rage.time, "monotonic", side_effect=[0, 6]):
            child = start.return_value.__enter__.return_value
            child.poll.return_value = None
            child.wait.side_effect = [subprocess.TimeoutExpired("fake", 10), 0]
            with self.assertRaisesRegex(ValueError, "guest timeout"):
                rage.run(self.paths, "wheel", 1, 5)
            child.kill.assert_called_once()
            self.assertEqual(child.wait.call_count, 2)
        self.assert_failed()

    def test_device_loss_stops_live_and_rejects_replay(self):
        self.paths["game"].write_text("""import time, sys
from pathlib import Path
print("VK_ERROR_", end="", flush=True)
time.sleep(.35)
print("DEVICE_LOST", flush=True)
while not (Path(sys.argv[1])/"stop").exists():
    time.sleep(.01)
""")
        with self.assertRaisesRegex(ValueError, "Vulkan device lost"):
            rage.run(self.paths, "transition", 1, 5)
        self.assert_failed()
        take = Path(self.output.getvalue().splitlines()[0])
        with self.assertRaisesRegex(ValueError, "Vulkan device lost"):
            reader.finish(take, "transition", 1, replay=True)

    def test_failed_stop_reaps_child(self):
        with patch.object(rage.subprocess, "Popen") as start, patch.object(rage.bench, "stop", side_effect=OSError):
            child = start.return_value.__enter__.return_value
            child.poll.side_effect = [0, None]
            with self.assertRaises(OSError):
                rage.run(self.paths, "wheel", 1, 5)
            child.kill.assert_called_once()
            child.wait.assert_called_once()
        self.assert_failed()

    def assert_failed(self):
        path = Path(self.output.getvalue().splitlines()[0])
        self.assertEqual(json.loads((path/"take.json").read_text())["status"], "failed")
        with self.assertRaisesRegex(ValueError, "no active"):
            rage.bench.cancel(self.paths["runs"])

    def test_cancellation_and_queue(self):
        def cancel(*args):
            with self.assertRaisesRegex(ValueError, "already running"):
                rage.run(self.paths, "wheel", 1, 5)
            rage.bench.cancel(self.paths["runs"])
        with patch.object(rage.bench, "signature", side_effect=cancel), patch.object(rage.subprocess, "Popen") as start:
            with self.assertRaisesRegex(ValueError, "cancelled"):
                rage.run(self.paths, "wheel", 1, 5)
            start.assert_not_called()
        self.assert_failed()

    def test_guest_exit(self):
        self.paths["game"].write_text(f"FIELDS = {reader.FIELDS!r}\n" + CHILD + "sys.exit(4)\n")
        with self.assertRaisesRegex(ValueError, "guest exit 4"):
            rage.run(self.paths, "wheel", 1, 5)
        self.assert_failed()

    def test_reject_incomplete_evidence(self):
        for name in reader.FILES:
            (self.root/name).touch()
        audit = dict(case="wheel", order="A", triggered=True, cuts=[])
        with patch.object(reader.scenes, "audit", return_value=audit):
            for file, value, reason in (
                ("main.log", "MacVisual done=1 exit=01 failure=-", "unclean"),
                ("main.log", "[host] Reached --max-frames 123 cleanly; exiting with code 0.", "scene failed"),
                ("fold-pass953.result", "OK 953 42\n", "not observed"),
            ):
                (self.root/file).write_text(value)
                with self.assertRaisesRegex(ValueError, reason):
                    reader.finish(self.root, "wheel", 1)
            for observed, reason in ((False, "not observed"), (True, "missing visibility")):
                audit["cuts"] = [dict(observed=observed)]
                with self.assertRaisesRegex(ValueError, reason):
                    reader.finish(self.root, "wheel", 1)


if __name__ == "__main__":
    unittest.main()
