"""Run a real scratch stack and synthetic dispatch, entirely on the host."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import motion_overlay
import playground_overlay as play
import rain_overlay

ROOT = Path(__file__).resolve().parents[2]


SETUP = r'''
static const char *pg = "fold-play", *watch = "fold-watch";
static float expected_heading = 87.07727f;
static unsigned release_frames, armed;
static uint32_t absent, fail, time_calls, weather_calls, minutes, weather;
static void marker_file(const char *name, const void *buf, size_t size) {
    FILE *f = fopen(name, "wx");
    assert(f && (!size || fwrite(buf, 1, size, f) == size) && !fclose(f));
}
static void request(uint32_t w, uint32_t m, float h) {
    uint32_t payload[4];
    memcpy(payload, "PG01", 4);
    if (release_frames) {
        ((char *)payload)[2] = 'W';
        ((char *)payload)[3] = '0'+release_frames;
    }
    payload[1] = w; payload[2] = m;
    memcpy(payload+3, &h, 4);
    marker_file(pg, payload, 16);
}
'''


HANDLERS = r'''
    case 0x01567190:
        assert(moves && headings && cameras && !time_calls++ && !weather_calls);
        assert(rd32(ctx+4) == 2 && rd32(a) == minutes/60 && rd32(a+4) == minutes%60);
        if (fail == va) return;
        break;
    case 0x015242A0:
        assert(moves && headings && cameras && !weather_calls++);
        assert(time_calls == (minutes != UINT32_MAX) && rd32(ctx+4) == 1 && rd32(a) == weather);
        if (fail == va) return;
        break;
'''


CASES = r'''
    /* Missing or non-private enable markers never activate a request. */
    request(4, 540, 20);
    for (unsigned i=0; i<4; ++i) {
        if (i==1) marker_file(watch, "x", 1);
        if (i==2) assert(!symlink(pg, watch));
        if (i==3) assert(!link(pg, watch));
        start();
        fold_teleport_poll(&cpu, 1000);
        assert(moves && headings && !fold_trip.play && !access(pg, F_OK));
        if (i) assert(!unlink(watch));
    }
    marker_file(watch, NULL, 0);
    REJECT(wrf32(MATRIX + 0x30, 896.0), "not-at-home");
    assert(!access(pg,F_OK));
    REJECT(absent = 0x01567190, "play-handler");
    REJECT(absent = 0x015242A0, "play-handler");
    absent = 0;
    assert(!unlink(pg));
    REJECT(assert(!symlink(watch, pg)), "play-open");
    assert(!unlink(pg));
    request(1,10,90);
    REJECT(assert(!link(pg, "other")), "play-marker");
    assert(!unlink("other"));
    assert(!unlink(pg));
    REJECT(assert(!mkfifo(pg, 0600)), "play-marker");
    assert(!unlink(pg));
    for (int n=15; n<=17; ++n) {
        REJECT(marker_file(pg, "BAD1_____________", n), "play-marker");
        assert(!unlink(pg));
    }
    const float bad[] = {-1, 360, NAN, INFINITY, -INFINITY};
    for (unsigned i=0; i<5; ++i) {
        REJECT(request(4,0,bad[i]), "play-values");
        assert(!unlink(pg));
    }
    REJECT(request(0,0,45), "play-values");
    assert(!unlink(pg));
    REJECT(request(1,1440,45), "play-values");
    assert(!unlink(pg));
    release_frames = 4;
    REJECT(request(1,540,45), "play-marker");
    assert(!unlink(pg));
    release_frames = 0;

    const uint32_t saved = UINT32_MAX;
    const uint32_t options[][2] = {{1,0}, {4,889}, {7,1439}, {saved,60}, {1,saved},
                                    {saved,saved}, {4,120}, {4,120}, {4,120}};
    for (unsigned i=0; i<9; ++i) {
        start();
        weather = options[i][0]; minutes = options[i][1];
        expected_heading = i == 2 ? 359.75f : 20*i;
        absent = weather == saved ? 0x015242A0 : minutes == saved ? 0x01567190 : 0;
        fail = i == 7 ? 0x01567190 : i == 8 ? 0x015242A0 : 0;
        time_calls = weather_calls = 0;
        release_frames = i < 3 ? 0 : (i % 3) + 1;
        armed = 0;
        request(weather, minutes, expected_heading);
        fold_teleport_poll(&cpu, 1000);
        assert(moves && headings && cameras && access(pg,F_OK) && !access(watch,F_OK));
        frames += 3;
        fold_teleport_poll(&cpu, 1250);
        assert(!time_calls && !weather_calls);
        ++frames;
        wrf32(MATRIX+0x30, i == 6 ? home[0] : 912.25f);
        fold_teleport_poll(&cpu, 1500);
        check(i == 6 ? "FAIL off-target\n" : i == 7 ? "FAIL time-call\n" :
              i == 8 ? "FAIL weather-call\n" : "OK 912.25000 -554.57971 14.16399\n");
        ++frames;
        fold_teleport_poll(&cpu, 1750);
        assert(time_calls == (minutes != saved && i != 6));
        assert(weather_calls == (weather != saved && i != 6 && i != 7));
        assert(fold_trip.motion_samples == (i < 6 ? 2 : 0));
        assert(armed == (i < 6 ? release_frames : 0));
    }
    assert(!unlink(watch));
'''


class PlaygroundOverlayTest(unittest.TestCase):
    def setUp(self):
        self.src = (ROOT / rain_overlay.HEADER).read_text()

    def test_composition(self):
        header = play.overlay(self.src)
        for part in (rain_overlay.METRICS, motion_overlay.OBSERVER):
            self.assertIn(part, header)
        self.assertNotIn('"fold-rain"', header)
        for src in (header, rain_overlay.overlay(self.src), self.src.replace("87.07727f", "0")):
            with self.assertRaises(ValueError):
                play.overlay(src)

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("clang"), "macOS host probe")
    def test_marker_and_trip(self):
        src = Path(__file__).with_name("fold_teleport.c").read_text()
        changes = {
            "../../runtime/win32/fold8_teleport.h": "play.h",
            "static CPU cpu, original;": SETUP+"static CPU cpu, original;",
            '    assert(!strcmp(op, "teleport")': '''    if (!strcmp(op, "play.arm")) {
        assert(!armed && status == 1 && handle == release_frames && !code);
        armed = handle;
        return;
    }
    assert(!strcmp(op, "teleport")''',
            "rdf32(value) == 87.07727f": "rdf32(value) == expected_heading",
            "    return missing &&": "    if (va == absent) return NULL;\n    return missing &&",
            "    case 0x01541F30:": HANDLERS+"    case 0x01541F30:",
            "    assert(!unlink(result));": CASES+"    assert(!unlink(result));",
        }
        for old, new in changes.items():
            self.assertEqual(src.count(old), 1)
            src = src.replace(old, new)
        with tempfile.TemporaryDirectory() as work:
            tmp = Path(work)
            (tmp / "play.h").write_text(play.overlay(self.src))
            (tmp / "probe.c").write_text(src)
            subprocess.run(["clang", "-std=gnu11", "-O1", "-DGTA4_FOLD8_CE",
                            "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                            "-I", ROOT / "fold8/checks", "-I", ROOT / rain_overlay.HEADER.parent,
                            "probe.c", ROOT / "runtime/core/mem.c", "-o", "probe"], cwd=tmp, check=True)
            result = subprocess.run([tmp/"probe"], cwd=tmp, capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            rows = [r for r in result.stderr.splitlines() if "[FoldPlay]" in r]
            self.assertEqual([r for r in result.stderr.splitlines() if "[FoldPlayRelease]" in r],
                             [f"[FoldPlayRelease] frames={n}" for n in (1, 2, 3)])
            self.assertEqual(len(rows), 9)
            self.assertEqual(rows[1], "[FoldPlay] weather=4 minutes=889 heading=20 result=ok")
            self.assertIn("weather=4294967295 minutes=4294967295 heading=100 result=ok", rows[5])
            self.assertEqual([r.split("=")[-1] for r in rows[6:]], ["off-target", "time-call", "weather-call"])


if __name__ == "__main__":
    unittest.main()
