"""Host fixture for both Present entry points, profiler lifecycle and analysis."""
import csv
import io
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import present

HERE = Path(__file__).resolve().parent
BRIDGE = HERE.parents[1] / "runtime/d3d9_bridge"


def probe(tmp, flags=(), receiver=False):
    code = (BRIDGE / "d3d9_shim.c").read_text()
    with (tmp / "present_paths.inc").open("w") as paths:
        for signature in ("uint32_t d3d9_present_frame(int swapchain)",
                          "void sc_Present(CPU *c)", "void dev_Present(CPU *c)"):
            start = code.index(f"static {signature} {{")
            print(code[start:code.index("\n}", start)+2], file=paths)
    if receiver:
        fake = tmp / "frame_receiver.c"
        fake.write_text("""#include "fold8_frame_event.h"
extern uint64_t receive_event(const EventV1 *);
uint64_t gta4_android_frame_v1(const EventV1 *event) { return receive_event(event); }
""")
        flags = (*flags, "-I", HERE.parents[1] / "tools/android", fake)
    subprocess.run(["clang", "-O2", "-std=c11", "-Wall", "-Wextra", "-Werror",
                    "-pthread", "-I", tmp, "-I", BRIDGE, *flags, HERE / "present_probe.c",
                    "-o", tmp / "probe"], check=True)
    return tmp / "probe"


def lifecycle(tmp, flags=()):
    code = (BRIDGE / "dxvk_backend.cpp").read_text()
    start = code.index("gta4_dxvk_surface_wait_t gta4_dxvk_wait_for_surface_event(void) {")
    legacy = code.index("void gta4_dxvk_wait_idle_for_surface_loss(void) {", start)
    wait = code[start:code.index("\n}", legacy)+2]
    # Count the actual loop iterations and requested durations without timing the host.
    (tmp / "wait_surface.inc").write_text(wait.replace("std::this_thread::sleep_for(", "count_sleep("))
    subprocess.run(["clang++", "-std=c++20", "-O1", "-pthread", "-I", tmp, "-I", BRIDGE, *flags,
                    HERE / "present_surface.cpp", "-o", tmp / "surface"], check=True)
    subprocess.run([tmp / "surface"], cwd=tmp, check=True, timeout=15)
    if sys.platform == "darwin":
        subprocess.run(["clang", "-std=c11", "-O1", "-fvisibility=hidden", "-Wl,-dead_strip",
                        "-DGTA4_FOLD8_CE=1", "-I", BRIDGE, *flags, HERE / "present_runtime.c",
                        "-o", tmp / "runtime"], check=True)
        subprocess.run([tmp / "runtime"], cwd=tmp, check=True, timeout=15)


@unittest.skipUnless(shutil.which("clang"), "requires clang")
class PresentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.tmp = Path(temp.name)
        subprocess.run([probe(cls.tmp)], cwd=cls.tmp, check=True)
        cls.source = (cls.tmp / "frames.csv").read_text()

    @unittest.skipUnless(shutil.which("clang++"), "requires clang++")
    def test_device_lifetime_and_restart(self):
        lifecycle(self.tmp)

    def test_optional_frame_receiver(self):
        work = self.tmp / "receiver"
        work.mkdir()
        binary = probe(work, receiver=True)
        subprocess.run([binary, "--race"], cwd=work, check=True, timeout=15)
        for mode in ("--on", "--off", "--invalid"):
            with self.subTest(mode=mode):
                out = work / mode
                out.mkdir()
                subprocess.run([binary, mode], cwd=out, check=True, timeout=15)
                for name in ("frames.csv", "loss.csv"):
                    self.assertEqual((out / name).read_bytes(), (self.tmp / name).read_bytes())

    def test_normal_and_slow(self):
        normal = present.summarize(io.StringIO(self.source), 1, 120)
        self.assertEqual(normal["stats"]["gap_ns"]["count"], 119)
        self.assertEqual(normal["stats"]["gap_ns"]["p95"], 33_333_000)
        self.assertFalse(normal["outliers"])
        slow = present.summarize(io.StringIO(self.source), 120, 240)
        self.assertEqual((slow["over_50ms"], slow["over_66666us"]), (120, 120))
        self.assertEqual(slow["outliers"][0]["end"], 121)
        self.assertEqual(slow["outliers"][0]["outside_ns"], 64_867_000)

    def test_phases_and_lifecycle(self):
        result = present.summarize(io.StringIO(self.source))
        self.assertTrue(result["complete"])
        self.assertEqual(result["metadata"]["config"], "a=b")
        self.assertEqual(result["paths"], {"dev": 122, "sc": 121})
        self.assertEqual(result["failed"], [dict(frame=242, hr="0x8876086c")])
        self.assertEqual(result["skipped"], [243])
        self.assertEqual(result["thread_changes"], [242, 243])
        self.assertEqual([p["paused"] for p in result["pauses"]], [True, False])
        self.assertEqual((result["over_50ms"], result["over_2s"]), (121, 1))
        self.assertTrue(result["outliers"][-1]["paused"])
        stats = result["stats"]
        self.assertEqual(stats["gap_ns"]["max_frame"], 241)
        self.assertEqual(stats["foreground_gap_ns"]["max"], 66_667_000)
        self.assertEqual(stats["gap_cpu_ns"]["count"], 240)
        for key, expected in dict(backend_ns=1500000, backend_cpu_ns=600000, diag_ns=300000,
                                  diag_cpu_ns=200000, gap_cpu_ns=800000, states=12, hits=7,
                                  constants=41, draws=10).items():
            self.assertEqual(stats[key]["max"], expected, key)

    def test_loss(self):
        with (self.tmp / "loss.csv").open() as src:
            report = present.summarize(src)
            self.assertFalse(report["complete"])
            self.assertEqual(report["metadata"]["dropped"], "10")
            self.assertEqual([r["end"] for r in report["breaks"]], [523])
            src.seek(0)
            rows = list(csv.DictReader(present.rows(src, {}, [])))
            self.assertEqual(len(rows), 513)
            self.assertEqual(rows[-1]["states"], "")

    def test_interrupted(self):
        self.assertFalse(present.summarize(io.StringIO(self.source.split("# end=")[0]))["complete"])
        self.assertFalse(present.summarize(io.StringIO(self.source), 240, 260)["complete"])
        with self.assertRaises(ValueError):
            present.summarize(io.StringIO(self.source + "244,1"))

    def test_isolated_outlier(self):
        source = csv.DictReader(present.rows(io.StringIO(self.source), {}, []))
        target = io.StringIO()
        writer = csv.DictWriter(target, fieldnames=present.FIELDS)
        writer.writeheader()
        for i, row in enumerate(source, 1):
            if i == 121:
                break
            if i >= 60:
                row["start_ns"] = int(row["start_ns"]) + 157657000
            writer.writerow(row)
        target.seek(0)
        report = present.summarize(target)
        self.assertEqual(report["stats"]["gap_ns"]["p95"], 33333000)
        self.assertEqual(report["stats"]["gap_ns"]["max"], 190990000)
        self.assertEqual([o["end"] for o in report["outliers"]], [60])


if __name__ == "__main__":
    modes = {"--bench": [], "--thread": ["-fsanitize=thread"],
             "--sanitize": ["-fsanitize=address,undefined", "-fno-sanitize-recover=all"]}
    if len(sys.argv) == 2 and sys.argv[1] in modes:
        with tempfile.TemporaryDirectory() as work:
            mode = sys.argv[1]
            binary = probe(Path(work), modes[mode], receiver=True)
            subprocess.run([binary, "--on" if mode == "--sanitize" else mode], cwd=work, check=True)
            if mode != "--bench":
                lifecycle(Path(work), modes[mode])
    else:
        unittest.main()
