"""Optional FOLD8_MOTION_CHUNKS points at trusted integrated/lift/chunks on Mac."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

import motion_overlay as motion
import rain_overlay as rain

ROOT = Path(__file__).resolve().parents[2]


def helpers(folder):
    parts = ['#define CHECK_CE 1\n#include "../../runtime/core/cpu_fpu_ext.h"']
    for i, va in ((10,"00D9BA60_orig"), (246,"00E29D20"), (233,"01264E50"), (141,"01352710"),
                  (44,"013526A0"), (214,"00E4F5B0"), (231,"00DE1C20"), (46,"015FC9A0"),
                  (99,"014E5BE0"), (206,"014E5BC0"), (14,"01538F50")):
        src = (Path(folder) / f"gta4_chunk_{i:03}.c").read_text()
        parts.append(re.search(r"^void L_" + va + r"\(CPU.*?\n\}", src, re.M | re.S)[0])
    return "\n".join(parts).replace("gta4_native_atStringHash(", "L_00D9BA60_orig(") + "\n"


CASES = r'''
    assert(!fold_trip.motion_samples);
    start();
    fold_teleport_poll(&cpu, 1000);
    frames += 4;
    fold_teleport_poll(&cpu, 1100);
    assert(status == 1 && fold_trip.motion_samples == 1);
    uint32_t disps = calls;
    enum { CTRL=0x408000, NODE=0x40a000, PO=0x40b000, DICT=0x40b100,
           KEYS=0x40b200, VALS=0x40b300, CLIP=0x40c000 };
    wr32(PED+0x78, CTRL); wr32(CTRL+0x1a28, NODE);
    wr32(0x0206D5D0, PO); wr32(PO, PO+32); wr32(PO+4, PO+16);
    wr32(PO+8, 2); wr32(PO+12, 16); wr8(PO+16, 0x80);
    wr32(PO+48, DICT); wr32(PO+56, 0x319f9352);
    wr32(DICT+0x10, KEYS); wr16(DICT+0x14, 6); wr32(DICT+0x18, VALS);
    unsigned order[] = {3,1,4,0,2,5}, known, playing;
    for (unsigned j=0; j<6; ++j) {
        wr32(KEYS+j*4, fm_hashes[order[j]]);
        wr32(VALS+j*4, CLIP+order[j]*4);
    }
    for (unsigned j=0; j<6; ++j) {
        wr16(NODE+0x48, 1); wr32(NODE+0x44, CLIP+j*4);
        ++frames;
        fold_teleport_poll(&cpu, 1200+j);
        fold_teleport_poll(&cpu, 1200+j);
        assert(fold_trip.motion_samples == j+2 && fm_query(&known, &playing));
        assert(known == 63 && playing == (1u<<j));
#ifdef CHECK_CE
        const char *names[] = {"WStop_L","WStop_R","RStop_L","RStop_R","SStop_L","SStop_R"};
        CPU *c=&cpu;
        strcpy(GTA4_PTR(CLIP+64),"move_player");
        for (unsigned i=0; i<6; ++i) {
            strcpy(GTA4_PTR(CLIP+96),names[i]);
            push32(c, CLIP+96); push32(c, CLIP+64); push32(c, HANDLE);
            push32(c, 0x0EFFFFFE); L_01538F50(c);
            assert((c->eax & 255) == (i == j) && c->esp+12 == original.esp);
            cpu=original;
        }
#endif
    }
    wr16(NODE+0x48, 2);
    assert(fm_query(&known, &playing) && !playing);
    wr16(DICT+0x14, 5);
    assert(fm_query(&known, &playing) && known == 31);
    wr32(DICT+8, DICT);
    assert(!fm_query(&known, &playing));
    wr32(DICT+8, 0); wr32(NODE+0x8c, NODE);
    assert(!fm_query(&known, &playing));
    wr32(NODE+0x8c, 0xfffffff0);
    assert(!fm_query(&known, &playing));
    wr32(NODE+0x8c, 0); wr8(TAGS+1, 8);
    assert(!fm_query(&known, &playing));
    wr8(TAGS+1, 7); wr8(PED+0x26c, 4);
    assert(!fm_query(&known, &playing));
    frames += 601;
    fold_teleport_poll(&cpu, 9000);
    assert(fold_trip.motion_samples == 7 && calls == disps);
'''


class MotionTest(unittest.TestCase):
    def setUp(self):
        self.src = (ROOT / rain.HEADER).read_text()
        self.traced = rain.overlay(self.src, True)

    def test_patch(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / rain.HEADER
            path.parent.mkdir(parents=True)
            path.write_text(self.traced)
            patch = subprocess.check_output([sys.executable, "-B", motion.__file__,
                                             "--root", work, "--patch"])
            subprocess.run(["git", "apply", "-"], cwd=work, input=patch, check=True)
            self.assertEqual(path.read_text(), motion.overlay(self.traced))
            for token in ("wr32(", "wr16(", "wr8(", "dispatch(", "fold_trip_call("):
                self.assertNotIn(token.encode(), patch)
        for src in (self.src, rain.overlay(self.src), motion.overlay(self.traced)):
            with self.assertRaises(ValueError):
                motion.overlay(src)

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("clang"), "macOS host probe")
    def test_trip(self):
        test = Path(__file__).with_name("fold_teleport.c").read_text()
        test = test.replace('../../runtime/win32/fold8_teleport.h', 'motion.h')
        chunks = os.environ.get("FOLD8_MOTION_CHUNKS")
        if chunks:
            test = test.replace("int main(void)", helpers(chunks) + "int main(void)")
        test = test.replace("    assert(!unlink(result));", CASES+"    assert(!unlink(result));")
        with tempfile.TemporaryDirectory() as work:
            tmp = Path(work)
            (tmp / "motion.h").write_text(motion.overlay(self.traced))
            (tmp / "probe.c").write_text(test)
            subprocess.run(["clang", "-std=gnu11", "-O1", "-DGTA4_FOLD8_CE",
                            "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                            "-I", ROOT / "fold8/checks", "-I", ROOT / rain.HEADER.parent,
                            "probe.c", ROOT / "runtime/core/mem.c", "-o", "probe"], cwd=tmp, check=True)
            result = subprocess.run([tmp/"probe"], cwd=tmp, capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("known=00 playing=00", result.stderr)
            self.assertIn("known=3f playing=20 samples=7", result.stderr)
            if chunks:
                print("PASS 36 comparisons with CE L_01538F50")


if __name__ == "__main__":
    unittest.main()
