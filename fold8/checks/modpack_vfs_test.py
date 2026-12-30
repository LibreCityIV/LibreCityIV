"""Synthetic SDK6 data packs through the Mac and Builder Win32 and IMG hooks."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

PROBE = Path(__file__).with_name("modpack_vfs.c").resolve()
MEM = PROBE.parents[2] / "runtime/core/mem.c"
HEADER = b"fold8-mod-1\tdata\n"
DATA = "update/common/data/hud.dat"


def row(name=DATA, data=b"overlay", kind="file"):
    return f"{kind}\t{len(data)}\t{sha256(data).hexdigest()}\t{name}\n".encode()


@unittest.skipUnless(sys.platform == "darwin" and shutil.which("clang"),
                     "requires macOS with clang and CommonCrypto")
class ModpackVFSTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.executables = {}
        for profile in ("GTA4_BUILDER_MODS", "GTA4_MAC_MODS"):
            exe = Path(tmp.name) / profile
            subprocess.run(["clang", "-std=gnu11", "-O1", "-DGTA4_FOLD8_CE=1", f"-D{profile}=1",
                            "-fvisibility=hidden", "-ffunction-sections", "-fdata-sections", "-Wl,-dead_strip",
                            "-pthread", "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                            PROBE, MEM, "-o", exe], check=True, timeout=60)
            cls.executables[profile] = exe

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.pack = self.root / "files/modpack"
        self.pack.mkdir(parents=True)
        self.index = self.pack / "index.tsv"
        self.marker = self.pack.parent / "fold-modpack"
        self.put()

    def put(self, name=DATA, data=b"overlay", kind="file"):
        path = self.pack / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return row(name, data, kind)

    def pin(self, index):
        self.index.write_bytes(index)
        self.marker.write_bytes(sha256(index).hexdigest().encode())

    def check(self, mode="reject"):
        for profile, exe in self.executables.items():
            with self.subTest(profile=profile):
                proc = subprocess.run([exe, mode], cwd=self.root, env={"HOME": str(self.root)},
                                      capture_output=True, timeout=15)
                log = proc.stderr.decode(errors="replace")
                self.assertEqual(proc.returncode, 0, log)
                if mode == "mount" and profile == "GTA4_MAC_MODS":
                    self.assertIn("index=" + self.marker.read_text(), log)
                    self.assertIn("[FoldPack] register update/Extras/IV/foo.img", log)
                    self.assertEqual(log.count("[FoldPack] open update/Extras/IV/foo.img"), 1)
                else:
                    self.assertNotIn("[FoldPack] register ", log)
                    self.assertNotIn("[FoldPack] open ", log)

    def test_reads_immutable_data_registers_images_and_unmounts(self):
        stock = self.root / "game/common/data/hud.dat"
        stock.parent.mkdir(parents=True)
        stock.write_bytes(b"stock")
        self.put("update/common/data/extra.dat")  # intentionally outside the index
        images = [self.put("update/Extras/" + name, b"archive", "img")
                  for name in ("base.img", "IV/foo.img", "TLAD/bar.img")]
        self.pin(HEADER + b"".join(images) + row() + self.put("update/pc/audio/config/sounds.dat15"))
        self.check("mount")
        self.assertEqual(stock.read_bytes(), b"stock")
        self.assertEqual((self.pack / DATA).read_bytes(), b"overlay")

    def test_optional_absent_marker_and_invalid_marker(self):
        self.check("absent")
        self.pin(HEADER + row())
        digest = self.marker.read_bytes()
        for bad in (digest + b"\n", digest.upper(), b"0"*64, b"", digest[:-1]):
            with self.subTest(marker=bad):
                self.marker.write_bytes(bad)
                self.check()

    def test_tampering_is_rejected_even_for_large_images(self):
        data = bytes(4 * 1024 * 1024 + 1)
        image = "update/Extras/base.img"
        self.pin(HEADER + self.put(image, data, "img"))
        with (self.pack / image).open("r+b") as f:
            f.seek(-1, 2)
            f.write(b"x")
        self.check()
        self.pin(HEADER + row())
        (self.pack / DATA).write_bytes(b"changed")
        self.check()
        (self.pack / DATA).unlink()
        self.check()

    def test_rejects_malformed_and_duplicate_rows(self):
        image = self.put("update/Extras/base.img", b"archive", "img")
        for bad in (HEADER, b"fold8-mod-1\tff512\n" + row(), HEADER + row()[:-1],
                    HEADER + row() + b"\n", HEADER + row() + b"\0\n", HEADER + b"file\n",
                    HEADER + row()*2, HEADER + row() + self.put("update/common/data/HUD.dat"),
                    HEADER + row() + image, HEADER + row(kind="img"), HEADER + row(kind="asi"),
                    HEADER + row().replace(b"7\t", b"-7\t"), HEADER + b"\n"*4097):
            with self.subTest(index=bad[:130]):
                self.pin(bad)
                self.check()

    def test_rejects_traversal_and_unsupported_types(self):
        for name in ("update/common/data/../data/hud.dat", "update/common/./data/hud.dat",
                     "update/common//data/hud.dat", "/update/common/data/hud.dat",
                     "update/common/data\\hud.dat", "update/common/data/hud.dat\textra",
                     "update/common/data:hud.dat"):
            with self.subTest(name=name):
                self.pin(HEADER + row(name))
                self.check()
        for name in ("update/common/data/mod.asi", "update/common/data/frontend_menus.xml",
                     "update/common/data/images.txt", "update/common/test.fxc",
                     "update/pc/data/timecyclemodifiers.dat", "update/pc/data/TimeCycleModifiers4.dat",
                     "update/common/shaders/x.dat", "update/plugins/test.dat"):
            with self.subTest(name=name):
                self.pin(HEADER + self.put(name))
                self.check()

    def test_rejects_links_even_to_matching_data(self):
        self.pin(HEADER + row())
        source = self.pack / DATA
        target = self.root / "elsewhere"
        source.rename(target)
        source.hardlink_to(target)
        self.check()
        source.unlink()
        source.symlink_to(target)
        self.check()
        source.unlink()
        target.rename(source)
        source.parent.rename(target)
        source.parent.symlink_to(target, target_is_directory=True)
        self.check()

    def test_rejects_exhausting_image_slots(self):
        self.pin(HEADER + b"".join(self.put(f"update/IV/{i}.img", b"A", "img") for i in range(130)))
        self.check()


if __name__ == "__main__":
    unittest.main()
