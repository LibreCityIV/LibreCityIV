"""Run the IV Lab pair contact and its controls in the synthetic CE world."""
import argparse
import csv
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

import lab_impact

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WIN = ROOT / "runtime/win32"


def thunks(chunks, work):
    # Check CE registrations and run vehicle contact and last damage
    # queries against synthetic guest objects. Physics remains simulated.
    source = (WIN / "fold8_impact.h").read_text()
    expected = dict(re.findall(r"FD_IMPACT_\w+ = 0x(\w{8}), /\* (\w{8}) \*/", source))
    order = ["00E29D20", "014B4EF0", "0155CA10", "01556B10", "0155C0A0", "01556540"]
    bodies = {}
    for path in chunks.glob("gta4_chunk_*.c"):
        text = path.read_text()
        for va in order:
            start = text.find(f"void L_{va}(")
            if start >= 0:
                bodies[va] = text[start:text.index("\n}", start)+2]
        if "L_011FE820(c);" in text:
            for match in re.finditer(r"push32\(c, GVA\(0x(\w+)\)\);.*\n"
                                     r"\s*push32\(c, 0x(\w+)u\);.*\n"
                                     r"[^\n]*L_011FE820\(c\);", text):
                if expected.get(match[1]) == match[2].zfill(8):
                    del expected[match[1]]
    if expected or set(bodies) != set(order):
        raise ValueError(f"unverified CE impact registrations or thunks {expected}")
    (work / "impact_generated.h").write_text("\n".join(bodies[v] for v in order))


def simulate(work, chunks=None):
    flags = []
    if chunks:
        thunks(chunks, work)
        flags.append("-DPROBE_IMPACT")
    subprocess.run(["xcrun", "clang", "-std=gnu11", "-O1", "-DGTA4_FOLD8_CE",
                    "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                    *flags, "-I", work, HERE / "lab_impact.c", ROOT / "runtime/core/mem.c",
                    "-o", work / "impact"], cwd=work, check=True)
    subprocess.run([work / "impact"], cwd=work, check=True, timeout=20)


@unittest.skipUnless(shutil.which("xcrun"), "Apple Clang and ASan required")
class LabImpact(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory(prefix="lab-event-")
        cls.addClassCleanup(folder.cleanup)
        simulate(Path(folder.name))
        cls.work = Path(folder.name) / "com.gta4recomp.fold8.lab3/files"

    def test_control_and_deliberate_miss(self):
        control = lab_impact.observe(self.work / "still", "still")
        self.assertEqual(control["touch_samples"], 0)
        self.assertNotIn("contact_ns", control)
        with self.assertRaisesRegex(ValueError, "wrong event"):
            lab_impact.observe(self.work / "still", "crash")
        miss = self.work / "no-touch"
        with self.assertRaisesRegex(ValueError, "impact-missing"):
            lab_impact.observe(miss, "crash")
        with (miss / "fold-park.csv").open() as f:
            absent = list(csv.DictReader(f))
        with (self.work / "crash/fold-park.csv").open() as f:
            present = list(csv.DictReader(f))
        # Equal measured motion, including the stop. Only the second world
        # records a contact and subsequent damage.
        self.assertGreater(len(absent), 105)
        for a, b in zip(absent, present):
            for key in ("issued", "game_ms", "a_cms", "b_cms", "gap_cm"):
                self.assertEqual(a[key], b[key])
            self.assertEqual(a["touch"], "0")

    def test_pair(self):
        a = lab_impact.observe(self.work / "crash", "crash")
        self.assertLess(a["start_ns"][1], a["contact_ns"][0])
        self.assertLess(a["response_ns"][1], a["first_peak_ns"][0])
        self.assertLessEqual(a["first_peak_ns"][0], a["recovery_ns"][0])
        self.assertEqual((a["touch_samples"], a["speed_loss_cms"]), (1, 1800))
        self.assertEqual((a["peak_loss_cms"], a["to_rest_ms"]), (2200, 150))
        with self.assertRaisesRegex(ValueError, "independent"):
            lab_impact.compare(a, a)
        b = {k: [n+30_000_000_000 for n in v] if k.endswith("_ns") else v for k, v in a.items()}
        lab_impact.compare(a, b)
        for change in (dict(approach_cms=1900), dict(contact_cm=540), dict(to_contact_ms=360),
                       dict(hp_loss=[58, 0]), dict(speed_loss_cms=1000), dict(camera=[*a["camera"][:6], 46]),
                       dict(peak_loss_cms=1500), dict(to_rest_ms=800), dict(traffic_range=[2, 20])):
            with self.assertRaises(ValueError):
                lab_impact.compare(a, dict(b, **change))

    def test_false_contact(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = shutil.copytree(self.work / "crash", Path(tmp) / "copy")
            path = copy / "fold-park.csv"
            with path.open() as source:
                header, *rows = csv.reader(source)
            # Keep the positive result. Damage cannot stand in for direct contact.
            for start, end, key, value in [(105, 106, "touch", 0), (101, 105, "a_cms", 0),
                                            (105, 106, "gap_cm", 850), (113, 114, "touch", 1),
                                            (280, 300, "b_cms", 300), (50, 51, "source", 1),
                                            (104, 105, "a_cms", 200), (104, 105, "source", 1),
                                            (103, 105, "hp_a", 910), (104, 105, "gap_cm", 750),
                                            (101, 105, "other_vehicle_slots", 1), (105, 106, "game_ms", rows[104][19]),
                                            (60, 61, "cam_y", "nan"), (70, 71, "mission", 1),
                                            (1, 2, "frame", 0), (90, 91, "game_ms", 0), (230, 231, "observed_ns", 1)]:
                with self.subTest(key=key):
                    changed = [r[:] for r in rows]
                    for row in changed[start:end]:
                        row[header.index(key)] = value
                    with path.open("w") as out:
                        csv.writer(out).writerows([header, *changed])
                    with self.assertRaises(ValueError):
                        lab_impact.observe(copy, "crash")
            shutil.copyfile(self.work / "crash" / path.name, path)
            marker = copy / "fold-park"
            marker.touch()
            with self.assertRaisesRegex(ValueError, "unconsumed"):
                lab_impact.observe(copy, "crash")
            marker.unlink()
            result = copy / "fold-park.result"
            result.write_text("OK 769 299\n")
            with self.assertRaisesRegex(ValueError, "incomplete"):
                lab_impact.observe(copy, "crash")
            result.unlink()
            with self.assertRaises(FileNotFoundError):
                lab_impact.observe(copy, "crash")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--chunks", type=Path)
    args = cli.parse_args()
    if args.chunks:
        with tempfile.TemporaryDirectory(prefix="lab-impact-ce-") as tmp:
            simulate(Path(tmp), args.chunks)
    else:
        unittest.main()
