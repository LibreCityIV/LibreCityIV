"""Synthetic controls. Optional FOLD8_RAIN_CHUNKS points at trusted integrated/lift/chunks."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

import rain_overlay as rain

ROOT = Path(__file__).resolve().parents[2]


def emitter_functions(folder):
    """Keep translated CE code in a disposable host test only."""
    parts = []
    for i, va in ((24, "015B5D20"), (211, "015B65C0"), (222, "015B5F70")):
        src = (folder / f"gta4_chunk_{i:03}.c").read_text()
        match = re.search(r"^void L_" + va + r"\(CPU.*?\n\}", src, re.M | re.S)
        if not match:
            raise ValueError(f"missing emitter function {va}")
        parts.append(match[0])
    body = "\n".join(parts)
    if hashlib.sha256(body.encode()).hexdigest() != "9b447fc1d6db98aa52282bb2b17e27bf417d1969e2daed026894639740957775":
        raise ValueError("review emitter function changes")
    return '#include "../../runtime/core/cpu_fpu_ext.h"\n' + body + "\n"


# The game normally adds offsets to X and Y between these two calls.
# This host probe checks Z only, using controlled weather and emitter inputs.
SELECTION = r'''
    CPU *c = &cpu;
    const uint32_t temp = 0x409000, sp = c->esp;
    wrf32(0x01978628, 0.f);
    wrf32(0x019788E8, 1.f);
    const uint32_t prev[] = {4, 7, 4, 7}, next[] = {4, 7, 7, 4};
    for (int z = -25; z <= -20; z += 5) {
        wrf32(0x02058728, z);
        wrf32(0x020587F8, -40.f);
        const double expected[] = {z, -40, .75*z-10, .25*z-30};
        for (unsigned i = 0; i < 4; ++i) {
            wr32(0x01C6DE80, prev[i]);
            wr32(0x01C6DE84, next[i]);
            wrf32(0x01C6DE94, .25f);
            wrf32(temp+0x48, 42.f);
            wrf32(0x02058ED8, 42.f);
            push32(c, temp); push32(c, 0x0EFFFFFE); L_015B5F70(c); c->esp += 4;
            c->ecx = 0x02058E90;
            push32(c, temp); push32(c, 0x0EFFFFFE); L_015B5D20(c);
            assert(c->esp == sp && rdf32(0x02058ED8) == expected[i]);
        }
    }
    puts("PASS 8 CE emitter cases");
'''


# Run these after the stock synthetic trip tests. The baseline works even
# with the weather native missing. Reject links and payloads without removal.
CASES = r'''
    const char *rain = "fold-rain";
    wrf32(0x02058710u, .3f);
    wrf32(0x02058738u, 2.f);
    wrf32(0x02058728u, -20.f);
    wrf32(0x020587F8u, -40.f);
    wr32(0x01C6DE84u, 4);
    wr32(0x01C6DE88u, 4);
    FILE *empty = fopen("empty", "wx");
    assert(empty && !fclose(empty));
    for (int test = 0; test < 6; ++test) {
        start();
        wrf32(0x02058ED8u, -25.f);
        weather_available = test != 4;
        if (test == 0) {
            assert(!symlink("empty", rain));
        } else if (test == 1) {
            assert(!link("empty", rain));
        } else {
            FILE *file = fopen(rain, "wx");
            assert(file);
            if (test == 2) assert(fputs("4", file) >= 0);
            assert(!fclose(file));
        }
        fold_teleport_poll(&cpu, 1000);
        frames += 3;
        fold_teleport_poll(&cpu, 1500);
        assert(!rain_calls && !rain_events);
        ++frames;
        wrf32(MATRIX + 0x30, test == 3 ? home[0] : 912.25f);
        fold_teleport_poll(&cpu, 2000);
        if (test < 4) {
            check(test == 3 ? "FAIL off-target\n" : "FAIL rain-marker\n");
            assert(!rain_events && !rain_calls && !unlink(rain));
        } else {
            check(test == 4 ? "FAIL rain-call\n" : "OK 912.25000 -554.57971 14.16399\n");
            assert(access(rain, F_OK) && rain_events == 1 && rain_calls == (test == 5));
            fold_teleport_poll(&cpu, 3000);
            assert(rain_events == 1 && rain_calls == (test == 5));
            wrf32(0x02058ED8u, -20.f);
            for (int i=0; i<310; ++i) {
                ++frames;
                fold_teleport_poll(&cpu, 3100+i);
            }
            assert(rdf32(0x02058728u) == -20 && rdf32(0x02058ED8u) == -20);
            assert(rain_events == 1 && rain_calls == (test == 5));
            check(test == 4 ? "FAIL rain-call\n" : "OK 912.25000 -554.57971 14.16399\n");
            rain_events = 0;
        }
    }
'''


class RainOverlayTest(unittest.TestCase):
    def setUp(self):
        self.src = (ROOT / rain.HEADER).read_text()

    def test_patch_applies_to_original(self):
        patch = subprocess.check_output([sys.executable, "-B", rain.__file__,
                                         "--root", ROOT, "--patch"])
        self.assertEqual(patch.count(b"+++ b/"), 1)
        subprocess.run(["git", "apply", "--check", "-"], cwd=ROOT, input=patch, check=True)
        self.assertEqual((ROOT / rain.HEADER).read_text(), self.src)

    def test_ordinary_lookup_range_and_order(self):
        new = rain.overlay(self.src)
        self.assertIn("FT_CAMERA, FT_COUNT, FT_RAIN = FT_COUNT", new)
        self.assertIn("i < FT_COUNT", new)
        self.assertEqual(new.count("0x015242A0u"), 1)
        self.assertEqual(new.count("fold_trip_call(c, ctx, FT_RAIN, 1)"), 1)
        sites = [new.index(s) for s in ('return "off-target"', '"fold-rain"', 'AT_SYMLINK_NOFOLLOW',
                                        'errno == ENOENT ? NULL', 'S_ISREG(st.st_mode)',
                                        'st.st_uid != getuid()', 'st.st_nlink != 1', 'st.st_size',
                                        'unlinkat(fold_trip.dir, name', 'wr32(args, 4)',
                                        'fold_trip_call(c, ctx, FT_RAIN, 1)', 'gta4_fold_action("rain"')]
        self.assertEqual(sites, sorted(sites))

    def test_unknown_duplicate_and_already_patched(self):
        for src in (self.src.replace(rain.VERIFY, ""), self.src + rain.VERIFY, rain.overlay(self.src)):
            with self.assertRaises(ValueError):
                rain.overlay(src)

    def test_only_optional_observer(self):
        self.assertNotIn("fold_rain_metrics", rain.overlay(self.src))
        traced = rain.overlay(self.src, metrics=True)
        self.assertIn(rain.METRICS, traced)
        for token in ("wr32(", "wrf32(", "dispatch(", "fold_trip_call("):
            self.assertNotIn(token, rain.METRICS)
            self.assertEqual(traced.count(token), rain.overlay(self.src).count(token))

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("clang"), "macOS host probe")
    def test_synthetic_trip(self):
        for metrics in (False, True):
            with self.subTest(metrics=metrics):
                self.probe(metrics)

    def probe(self, metrics):
        test = Path(__file__).with_name("fold_teleport.c").read_text()
        edits = {
            '#include "../../runtime/win32/fold8_teleport.h"': '#include "rain.h"',
            "static int missing, bad_stack;": "static int missing, bad_stack, weather_available, rain_calls, rain_events;",
            '    assert(!strcmp(op, "teleport")': '''    if (!strcmp(op, "rain")) {
        assert(handle == 4 && code == (weather_available ? 1 : 2) && !rain_events++);
        return;
    }
    assert(!strcmp(op, "teleport")''',
            "    return missing &&": '''    if (va == 0x015242A0 && !weather_available) return NULL;
    return missing &&''',
            "    case 0x01541F30:": '''    case 0x015242A0:
        assert(rd32(ctx + 4) == 1 && rd32(a) == 4 && !rain_calls++);
        break;
    case 0x01541F30:''',
            "    assert(!unlink(result));": CASES + "    assert(!unlink(result));",
        }
        for old, new in edits.items():
            self.assertEqual(test.count(old), 1)
            test = test.replace(old, new)
        chunks = os.environ.get("FOLD8_RAIN_CHUNKS") if metrics else None
        if chunks:
            test = test.replace("int main(void)", emitter_functions(Path(chunks)) + "int main(void)")
            test = test.replace("    gta4_mem_shutdown();", SELECTION + "    gta4_mem_shutdown();")
        with tempfile.TemporaryDirectory() as work:
            tmp = Path(work)
            (tmp / "rain.h").write_text(rain.overlay(self.src, metrics))
            (tmp / "probe.c").write_text(test)
            subprocess.run(["clang", "-std=gnu11", "-O1", "-DGTA4_FOLD8_CE",
                            "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                            "-I", ROOT / "fold8/checks", "-I", ROOT / rain.HEADER.parent,
                            "probe.c", ROOT / "runtime/core/mem.c", "-o", "probe"], cwd=tmp, check=True)
            result = subprocess.run([tmp / "probe"], cwd=tmp, capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            if chunks:
                self.assertIn("PASS 8 CE emitter cases", result.stdout)
                print("PASS 8 CE emitter cases")
            self.assertEqual(result.stderr.count("[FoldRain] FORCE_WEATHER_NOW(4) dispatch=ok"), 1)
            self.assertEqual(result.stderr.count("[FoldRain] FORCE_WEATHER_NOW(4) dispatch=failed"), 1)
            rows = [line for line in result.stderr.splitlines() if "[FoldRainMetrics]" in line]
            if not metrics:
                self.assertEqual(rows, [])
                return
            self.assertEqual(len(rows), 7)  # One stock teleport and six weather observations.
            self.assertIn("new=4 forced=4", rows[1])
            self.assertIn("lifeX=0.3 rangeZ=2 rainZ=-20 stormZ=-40 workingZ=-25", rows[1])
            for line, delta in zip(rows[2:], (4, 30, 90, 180, 300)):
                self.assertIn(f"delta={delta} ", line)
                self.assertIn("rainZ=-20 stormZ=-40 workingZ=-20", line)


if __name__ == "__main__":
    unittest.main()
