"""Exercise the Win32 save and episode paths on macOS with synthetic files."""
from pathlib import Path
import subprocess
import tempfile

from launch import verify_save_path

ROOT = Path(__file__).resolve().parents[2]
HARNESS = r'''
#include "runtime/win32/win32_common.h"
#include <stdio.h>
int main(int argc, char **argv) {
    char dir[1300], id[16], guest[256], host[1500];
    if (argc > 1) {
        gta4_win32_set_game_dir("game");
        gta4_win32_set_writable_base_dir("writable");
        for (int i = 1; i < argc; ++i) {
            if (gta4_win32_resolve_path(argv[i], host, sizeof(host), 0)) return 3;
            puts(host);
        }
        return 0;
    }
    gta4_win32_set_docs_dir("gta4_docs");
    if (!gta4_win32_get_profile_save_dir(dir, sizeof(dir), id, sizeof(id), 1)) return 1;
    snprintf(guest, sizeof(guest), "C:\\Users\\Player\\Documents\\Rockstar Games\\GTA IV\\Profiles\\%s\\SGTA400", id);
    if (gta4_win32_resolve_path(guest, host, sizeof(host), 0)) return 2;
    puts(host);
    return 0;
}
'''


def episodes(tmp, exe):
    root = tmp / "game"
    fonts = "common/data/fonts_r.dat"
    lights = "common/data/PlayerSettingsLights.dat"
    weapon = "TLAD/common/data/WeaponInfo.xml"
    present = [fonts, lights, "TLAD/" + lights, weapon, "TBoGT/" + weapon.split("/", 1)[1]]
    for path in present:
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(path)
    missing = ["TLAD/" + fonts, "TBoGT/" + fonts, "TBoGT/" + lights]
    wanted = missing + [p.replace("WeaponInfo", "weaponinfo") for p in present]
    paths = ["C:\\GTAIV\\" + p.replace("/", "\\") for p in wanted]
    observed = subprocess.check_output([exe, *paths], cwd=tmp, env={"HOME": str(tmp)}, text=True)
    for expected, result in zip(missing + present, observed.splitlines(), strict=True):
        target = tmp / result
        if target != root / expected or target.is_file() != (expected in present):
            raise SystemExit(f"Review episode resolution: {expected} -> {result}")
        if expected in present and target.read_text() != expected:
            raise SystemExit(f"Wrong episode content: {expected}")
    print("VFS: 3 episode misses despite root files, 2 root hits, TLAD lights hit,"
          " both weaponinfo.xml requests mapped to WeaponInfo.xml")


def probe(tmp):
    android = tmp / "android"
    android.mkdir()
    verify_save_path(android)
    exe = tmp / "lookup"
    subprocess.run(["clang", "-std=c11", "-O1", "-Wl,-dead_strip", "-x", "c", "-",
                    "runtime/win32/kernel32_shim.c", "-o", exe], cwd=ROOT, input=HARNESS,
                   text=True, check=True)
    episodes(tmp, exe)

    def lookup(work):
        path = subprocess.check_output([exe], cwd=work, env={"HOME": str(work)}, text=True)
        return work / path.strip()

    control = tmp / "control"
    source = control / "gta4_docs/savegames/SGTA400"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"first")
    copied = lookup(control)
    if copied.read_bytes() != b"first" or copied.samefile(source):
        raise SystemExit("Expected an independent copy in the active profile")
    source.write_bytes(b"second")
    if lookup(control).read_bytes() != b"first":
        raise SystemExit("Runtime overwrote an existing slot")
    print("PASS: top-level savegames import, existing slot preserved on next lookup")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="fold8-saves-") as workdir:
        probe(Path(workdir))
