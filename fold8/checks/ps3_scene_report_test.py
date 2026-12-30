"""Exercise the ordered device and host ps3_scene report formats."""
import struct
import unittest

from ps3_scene import candidate
from ps3_scene_report import summarize


ZERO = "0,0,0,0,0,0"
CHANGED = "1,2,3,4,5,6"


def report(w=127, h=73, depth=24, stats=1, host=0, fs=(200, 150, 150, 200), mesh=False):
    n = w*h
    lines = [f"scene width={w} height={h} depth={depth} stats={stats} host={host}"]
    if not host:
        lines += ["code mask=0 nir=1 ir3=1 tag=1", "code mask=1 nir=0 ir3=0 tag=0"]
    scenes = (("visible", 3*n), ("tie", 3*n), ("blocked", n), ("split", n), ("fade", 0))
    if mesh:
        scenes = (("bare", n), ("remote", n), ("nearby", n), ("paired", n),
                  ("reverse", n+n//2), ("fade", 0))
    for scene, count in scenes:
        for mask, value in ((0, count), (0, count), (1, count or n)):
            diffs = CHANGED if not count and mask else ZERO
            lines.append(f"trial scene={scene} query=samples mask={mask} value={value} diffs={diffs}")
        if stats and count and scene != "reverse":
            for mask, value in zip((0, 1, 1, 0), fs):
                lines.append(f"trial scene={scene} query=fs mask={mask} value={value} diffs={ZERO}")
    return "\n".join(lines + ["PASS", ""])


class SceneReport(unittest.TestCase):
    def test_mesh_witness_and_geometry(self):
        raw = report(2040, 1540, mesh=True)
        result = summarize(raw, mesh=True)
        self.assertEqual(list(result["fs"]), ["bare", "remote", "nearby", "paired"])
        self.assertEqual(result["samples"]["reverse"], [4712400]*3)
        with self.assertRaises(ValueError):
            summarize(raw)
        for bad in (report(2040, 1540), report(mesh=True), raw.replace("4712400", "3141600"),
                    raw.replace("3141600", "4712400"), raw.replace("remote", "paired"),
                    raw.replace("nearby", "remote"), raw.replace("reverse", "fade"),
                    raw.replace("diffs="+ZERO, "diffs=0,0,0,0,1,0", 1)):
            with self.assertRaises(ValueError):
                summarize(bad, mesh=True)

    def test_isolated_material_instruction(self):
        words = [0x07230203, 0, 0, 0, 0]
        for cond in ([0x50000 | 190, 1, 2, 5, 6], [0x40000 | 168, 1, 2, 8]):
            words.extend(cond + [0x300f7, 4, 0, 0x400fa, 2, 3, 4, 0x200f8, 3, 0x10000 | 5380])

        def pack(seq):
            return struct.pack(f"<{len(seq)}I", *seq)

        expected = words.copy()
        expected[expected.index(0x10000 | 5380)] = 0x10000
        self.assertEqual(candidate(pack(words)), pack(expected))
        for pos in (0, 5, 10, 13, 14, 15, 16, 17, 18, 19, 20, -1):
            invalid = words.copy()
            invalid[pos] ^= 1
            with self.assertRaises(ValueError):
                candidate(pack(invalid))
        for bad in (pack(expected), pack(words)[:-1], pack(words[:-1]), pack(words+words[5:])):
            with self.assertRaises(ValueError):
                candidate(bad)

    def test_device(self):
        raw = "Turnip A8xx HAL: synthetic [test]\n" + report(2040, 1540, 32) + "RC=0\n"
        result = summarize(raw.replace("\n", "\r\n"))
        self.assertEqual(result["extent"], "2040x1540")
        self.assertEqual(result["depth"], 32)
        self.assertFalse(result["host"])
        self.assertEqual(result["samples"]["tie"], [9424800]*3)
        self.assertEqual(result["samples"]["fade"], [0, 0, 3141600])
        self.assertEqual(list(result["fs"]), ["visible", "tie", "blocked", "split"])
        for item in result["fs"].values():
            self.assertTrue(item["identical_repeats"])
            self.assertEqual(item["observation"], "fewer")
            self.assertEqual(item["sum_mask1_over_sum_mask0"], 0.75)

    def test_pairs_keep_mask_orientation(self):
        item = summarize(report(fs=(80, 40, 180, 120)))["fs"]["blocked"]
        self.assertEqual(item["pairs"], [
            dict(order="01", mask0=80, mask1=40, mask1_over_mask0=0.5),
            dict(order="10", mask0=120, mask1=180, mask1_over_mask0=1.5)])
        self.assertEqual(item["sum_mask1_over_sum_mask0"], 1.1)
        self.assertFalse(item["identical_repeats"])
        self.assertEqual(item["observation"], "unstable")
        for fs, status in [((2, 2, 2, 2), "equal"), ((1, 2, 2, 1), "more"),
                           ((5, 2, 2, 4), "unstable"), ((5, 2, 3, 5), "unstable")]:
            self.assertEqual(summarize(report(fs=fs))["fs"]["split"]["observation"], status)

    def test_host_gate(self):
        for stats in (0, 1):
            raw = report(host=1, stats=stats)
            with self.assertRaisesRegex(ValueError, "--host"):
                summarize(raw)
            result = summarize(raw, host=True)
            self.assertTrue(result["host"])
            self.assertEqual(bool(result["fs"]), bool(stats))
        with self.assertRaises(ValueError):
            summarize(report(stats=0), host=True)

    def test_structure(self):
        raw = report()
        lines = raw.splitlines()
        banner = "Turnip A8xx HAL: x\n"
        for text in ("", raw*2, raw[:-5], raw+"RC=1\n", raw+"RC=0\nRC=0\n", raw+"\n",
                     "extra\n"+raw, banner*2+raw, raw+banner, raw.replace("PASS", "RC=0\nPASS"),
                     raw.replace("nir=1", "nir=0"), raw.replace("ir3=0", "ir3=1"),
                     raw.replace("tag=1", "tag=0"),
                     raw.replace("width=127", "width=2040"), raw.replace("depth=24", "depth=16"),
                     raw.replace("host=0", "host=2"), raw.replace("stats=1", "stats=0"),
                     raw.replace("trial ", "trial  ", 1), raw.replace("scene=tie", "scene=split"),
                     raw.replace("query=fs mask=1", "query=fs mask=0", 1),
                     raw.replace("PASS", lines[4]+"\nPASS")):
            with self.assertRaises(ValueError):
                summarize(text)
        for i in range(len(lines)):
            for copies in (0, 2):
                with self.subTest(line=i, copies=copies), self.assertRaises(ValueError):
                    summarize("\n".join(lines[:i] + [lines[i]]*copies + lines[i+1:]))

    def test_values(self):
        raw = report()
        for old, bad in [
                ("value=27813", "value=9271"), ("value=9271", "value=27813"),
                ("value=0 ", "value=1 "), ("mask=1 value=9271 diffs="+CHANGED, "mask=1 value=0 diffs="+CHANGED),
                ("value=200", "value=0"), ("value=150", "value=-1"), ("value=200", "value=2.0"),
                ("value=200", f"value={1 << 64}"), ("value=200", "value=٢"),
                ("200 diffs="+ZERO, "200 diffs=1,0,0,0,0,0"), (ZERO, "0,0,0,0,0"),
                (ZERO, ZERO+",0"), (ZERO, "0,0,0,0,0,1"), (CHANGED, "1,2,9272,4,5,6")]:
            self.assertIn(old, raw)
            with self.subTest(old=old, bad=bad), self.assertRaises(ValueError):
                summarize(raw.replace(old, bad, 1))
        for i in range(6):
            counts = CHANGED.split(",")
            counts[i] = "0"
            with self.subTest(plane=i), self.assertRaises(ValueError):
                summarize(raw.replace(CHANGED, ",".join(counts)))


if __name__ == "__main__":
    unittest.main()
