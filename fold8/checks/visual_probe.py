"""Check Fold8 CE visual asset lookup on macOS and cross-reference override names."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile

import ce_cfg
from profiles_host import HARNESS, ROOT
import rain_xml
import phase_isolate
import phase_rules
from visual_assets import digest, inventory
import visual_phase


def compare_ff(root, rows):
    """Optional check against the data/ directory in the FusionFix 5.1.2 source tree."""
    for row in rows:
        path = row["relative_path"]
        if not path.endswith((".dat", ".xml")):
            continue
        data = (root / "data" / path).read_bytes()
        crlf = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        for mode, payload in (("original", data), ("CRLF", crlf)):
            if hashlib.sha256(payload).hexdigest() == row["sha256_ff512"]:
                print(f"FF 5.1.2: {path} matches ({mode})")
                break
        else:
            raise SystemExit(f"Review FusionFix input: {path}")


def cross_reference():
    """Report metadata matches without treating function names as ground truth."""
    source = (ROOT / "runtime/native_overrides/crt_overrides.c").read_text(encoding="utf-8")
    vtables = ce_cfg.runtime_tables()
    pattern = r"gta4_dispatch_register_override\((0x[\da-fA-F]+)u,\s*(\w+)\);"
    for va, name in re.findall(pattern, source):
        for table in vtables:
            if va in table["methods"]:
                slot = table["methods"].index(va)
                print(f"{va} {name} -> {table['class_name']} [{slot}]")


def probe(work, rows):
    assets = [row["relative_path"].removeprefix("update/") for row in rows]
    shader = visual_phase.ASSET.as_posix()
    assets.append(shader)
    generic = shader.replace("win32_30_nv8", "win32_30")
    exe = work / "resolve"
    subprocess.run(["clang", "-std=c11", "-O1", "-Wl,-dead_strip", "-DGTA4_FOLD8_CE=1",
                    "-x", "c", "-", "runtime/win32/kernel32_shim.c", "-o", exe],
                   input=HARNESS, cwd=ROOT, text=True, check=True)

    def put(name):
        p = work / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(name, encoding="utf-8")

    def check(label, expected):
        guests = ["C:\\GTAIV\\" + path.replace("/", "\\") for path in assets]
        actual = subprocess.check_output([exe, *guests], cwd=work, text=True,
                                         env={"HOME": str(work)}).splitlines()
        for path, want, got in zip(assets, expected, actual, strict=True):
            target = f"{want}/{path}"
            if got != target or (work / got).read_text(encoding="utf-8") != target:
                raise SystemExit(f"{label}: {path}: expected {target}, got {got}")
        print(f"{label}: game={expected.count('game')} writable={expected.count('writable')}")

    for path in assets:
        put("game/" + path)
        put("game/update/" + path)
    put("game/update/" + generic)
    check("update", ["game"] * len(assets))
    for path in assets[:-1]:
        put("writable/" + path)
    put("writable/" + generic)
    check("generic shader", ["writable"] * (len(assets) - 1) + ["game"])
    put("writable/" + shader)
    check("exact paths", ["writable"] * len(assets))
    for path in [*assets, generic]:
        (work / "writable" / path).unlink()
    check("rollback", ["game"] * len(assets))
    return exe


def check_techniques(work):
    """Use the host override for CE's raw technique-name lookup, seed zero."""
    names = [name for name, *_ in phase_isolate.PASSES]
    names.extend(t[0] for t in phase_isolate.TRIALS.values())
    code = r"""
#include "runtime/native_overrides/native_overrides.h"
#include <cstdio>
int main(int argc, char **argv) {
    for (int i = 1; i < argc; ++i)
        printf("%08x\n", gta4_at_string_hash(argv[i], 0));
}
"""
    tool = work / "techniques"
    subprocess.run(["clang++", "-std=c++17", "-O1", "-Wl,-dead_strip", "-I.", "-x", "c++", "-",
                    "runtime/native_overrides/rage_hash_math.cpp", "-o", tool],
                   input=code, cwd=ROOT, text=True, check=True)
    keys = subprocess.check_output([tool, *names], text=True).splitlines()
    if len(keys) != len(names) or len(set(keys)) != len(names) or "00000000" in keys:
        raise SystemExit("Review technique IDs before exporting")
    print("techniques:", " ".join(f"{n}={h}" for n, h in zip(names, keys)))


def real_trials(work, exe, ce):
    """Run the same resolver on independent exports. Keep every CE path read-only."""
    for name in ("rain", "exhaust", *visual_phase.MODES, *phase_isolate.TRIALS):
        trial = work / name
        if name == "rain":
            report = rain_xml.rehearse({"ce": ce}, "ce", "-20.000000", trial)
            report["source_sha256"] = report["inputs"]["ce"]["sha256"]
        elif name == "exhaust":
            report = phase_rules.rehearse(ce, trial)
        elif name in phase_isolate.TRIALS:
            report = phase_isolate.prepare(ce, name, trial)
        else:
            report = visual_phase.prepare(ce, name, trial)
        files = report.get("files", [report])
        guests = []
        for f in files:
            asset = Path(f["path"])
            target = trial / "game" / asset
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((ce / asset).read_bytes())
            guest = str(asset).replace("/", "\\")
            guests.append(("C:\\GTAIV\\" if asset == visual_phase.ASSET else "") + guest)
        # Switch the full directory. A WPFL redirect always needs the matching FXC.
        hold, staged = trial / "held", trial / "writable"
        staged.rename(hold)
        for directory in ("game", "writable", "game"):
            if directory == "writable":
                hold.rename(staged)
            resolved = subprocess.check_output([exe, *guests], cwd=trial, text=True,
                                                env={"HOME": str(trial)}).splitlines()
            for f, actual in zip(files, resolved, strict=True):
                expected = f["sha256" if directory == "writable" else "source_sha256"]
                if (actual != str(Path(directory) / f["path"])
                        or digest((trial / actual).read_bytes()) != expected):
                    raise SystemExit(f"{name}: unexpected {directory} lookup")
            if directory == "writable":
                staged.rename(hold)
        print(f"{name}: game -> writable -> game, SHA-256 verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fusion", type=Path, help="Local FusionFix 5.1.2 source tree")
    parser.add_argument("--ce", type=Path, help="Also test temporary exports on CE copies")
    args = parser.parse_args()
    rows = inventory()
    with tempfile.TemporaryDirectory(prefix="fold8-visual-") as tmp:
        exe = probe(Path(tmp), rows)
        check_techniques(Path(tmp))
        if args.ce:
            real_trials(Path(tmp), exe, args.ce)
    if os.environ.get("GTA4_CE_CFG"):
        cross_reference()
    else:
        print("Skipping RTTI cross-reference. Set GTA4_CE_CFG to the ce_cfg.py export directory.")
    if args.fusion is not None:
        compare_ff(args.fusion, rows)
