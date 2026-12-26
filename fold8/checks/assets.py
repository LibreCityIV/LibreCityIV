"""Verify the Fold8 CE inputs and prepare an independent, mod-free trial outside Git."""
import argparse
import ctypes
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import xml.etree.ElementTree as ET

import ce
from tools.asset_check import verify_gta4_assets as upstream

REFERENCE = ce.ROOT / "fold8/evidence/assets.json"
GAME = ("GTAIV.exe", "common", "pc", "movies", "TLAD", "TBoGT")
G5 = "pc/data/timecycext.dat"
OWNER = (G5, "plugins", "update", "commandline.txt", "dinput8.dll", "metadata.dat", "title.rgl")
LAUNCH_FILES = ("GTAIV.exe", "common/data/hud.dat", "common/data/fonts.dat",
       "common/text/american.gxt", "TLAD/common/text/american.gxt", "TBoGT/common/text/american.gxt")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def group(name):
    return G5 if name == G5 else name.split("/", 1)[0]


def scan(root, owner=False, trial=False):
    """Never traverse other projects, user folders or a symlink in the source."""
    selected = GAME + (OWNER if owner else ())
    rows = {}

    def visit(path):
        name = path.relative_to(root).as_posix()
        if not trial and (path.name == ".DS_Store" or name == G5 and not owner
                          or name.startswith("plugins/") and name.lower().endswith(".log")):
            return
        require(not path.is_symlink(), f"Symlink: {name}")
        require(group(name) in selected, f"Unexpected trial entry: {name}")
        if path.is_dir():
            for child in path.iterdir():
                visit(child)
        else:
            require(path.is_file(), f"Not a regular file: {name}")
            info = path.stat()
            require(not trial or info.st_nlink == 1, f"Hard link in trial: {name}")
            rows[name] = [info.st_size, digest(path)]

    require(root.is_dir() and not root.is_symlink(), "Invalid input directory")
    for path in root.iterdir():
        if trial or path.name in selected:
            visit(path)
    return rows


def summary(rows):
    # The committed fingerprint contains no absolute paths or per-user manifest.
    result = {}
    for key in sorted({group(p) for p in rows}):
        part = {p: v for p, v in rows.items() if group(p) == key}
        payload = json.dumps(part, sort_keys=True, separators=(",", ":")).encode()
        result[key] = dict(files=len(part), bytes=sum(v[0] for v in part.values()),
                           sha256=hashlib.sha256(payload).hexdigest())
    return result


def compare(rows, expected, groups):
    actual = summary(rows)
    changed = [key for key in groups if key not in actual or actual[key] != expected[key]]
    require(not changed, "Missing or changed CE groups: " + ", ".join(changed))


def compare_files(actual, expected):
    changed = sorted(p for p in actual.keys() | expected.keys() if actual.get(p) != expected.get(p))
    require(not changed, f"Inventory differs in {len(changed)} files: {', '.join(changed[:12])}")


def episode_list(root, episode, filename, rows):
    # Secondary evidence only. These lists also name files for other platforms.
    names = {line.strip().lstrip("\\").replace("\\", "/").casefold()
             for line in (root / episode / filename).read_text(encoding="utf-8-sig").splitlines()
             if line.strip()}
    actual = {p.split("/", 1)[1].casefold(): p.split("/", 1)[1]
              for p in rows if p.startswith(episode + "/")}
    # Keep content.dat candidates separate from proven on-device file opens.
    xml = ET.parse(root / episode / "setup2.xml")
    audio = [v.text for v in xml.findall(".//audiometadata")]
    content = (root / episode / "content.dat").read_text(encoding="latin-1")
    paths = re.findall(r"^\s*\w+\s+((?:common|pc)/\S+)", content, re.I | re.M)
    require(len(audio) == 2 and all(path in actual for path in audio), "Missing episode audio XML")
    require("common/data/credits_pc.dat" in paths and "common/data/credits_pc.dat" in actual,
            "Missing PC credits")
    missing, wpl, casing = [], 0, 0
    for path in paths:
        key = path.casefold()
        if key in actual:
            casing += path != actual[key]
        elif key.endswith(".ipl") and key[:-3] + "wpl" in actual:
            wpl += 1
        elif not any(p.startswith(key + "/") for p in actual):
            missing.append(path)
    return dict(listed=len(names), missing=sorted(names - actual.keys()),
                extra=len(actual.keys() - names), audio=audio, content_paths=len(paths),
                different_case=casing, wpl_candidates=wpl, missing_in_episode=missing,
                present_in_iv=[p for p in missing if p in rows])


def inspect_game(root, rows):
    """Keep the original Tier 0 verdict independent of the CE and launcher checks."""
    launch_missing = [name for name in LAUNCH_FILES if name not in rows]
    if not (root / "pc").is_dir():
        launch_missing.append("pc/")
    stock = upstream.verify_game_dir(root)
    stock.pop("game_dir")
    gxt = {name: upstream.verify_gxt_file(root / name) for name in sorted(rows)
           if name.lower().endswith(".gxt")}
    lists = {k: episode_list(root, k, f"E{i}_List.txt", rows)
             for i, k in enumerate(("TLAD", "TBoGT"), 1)}
    require(not launch_missing, f"Missing launcher inputs: {launch_missing}")
    bad = [k for k in ("rpf", "img", "wtd", "bik") if stock[k]["bad"]]
    require(not bad, f"Archive format errors: {bad}")
    require(len(gxt) == 19 and all(r["ok"] and r["entries"] > 0 for r in gxt.values()),
            "Invalid or incomplete base GXT set")
    return dict(jni_missing=launch_missing, gxt=gxt, episode_lists=lists, tier0=stock)


def copy_independent(src, dest):
    # Separate inodes. APFS copy-on-write avoids allocating another 24 GB upfront.
    if sys.platform == "darwin":
        lib = ctypes.CDLL(None, use_errno=True)
        if lib.clonefile(os.fsencode(src), os.fsencode(dest), 0) == 0:
            return
        code = ctypes.get_errno()
        if code not in (errno.EXDEV, errno.ENOTSUP):
            raise OSError(code, os.strerror(code), dest)
    with src.open("rb") as inp, dest.open("xb") as out:
        shutil.copyfileobj(inp, out, length=1024 * 1024)


def check_trial(out, expected):
    game = out / "game"
    manifest = out / "inventory.json"
    require(not out.is_symlink() and not manifest.is_symlink(), "Linked trial or inventory")
    saved = json.loads(manifest.read_text(encoding="utf-8"))
    require(isinstance(saved, dict), "Invalid inventory")
    rows = scan(game, trial=True)
    compare_files(rows, saved)
    compare(rows, expected, GAME)
    report = ce.check_exe(game / "GTAIV.exe")
    require(report["ok"], report.get("error"))
    return dict(ce=report, **inspect_game(game, rows))


def write_json(path, value):
    with path.open("x", encoding="utf-8") as dst:
        json.dump(value, dst, sort_keys=True, indent=2)
        dst.write("\n")


def stage(source, out, rows, expected):
    target = out.resolve()
    require(not target.is_relative_to(ce.ROOT) and not target.is_relative_to(source.resolve()),
            "Choose a new trial outside the repository and input tree")
    clean = {p: v for p, v in rows.items() if group(p) in GAME}
    compare(clean, expected, GAME)
    out.mkdir(mode=0o700, exist_ok=False)
    try:
        for name in sorted(clean):
            src, dst = source / name, out / "game" / name
            require(src.resolve() == source.resolve() / name, f"Source redirected: {name}")
            dst.parent.mkdir(parents=True, exist_ok=True)
            copy_independent(src, dst)
            require(not src.samefile(dst), f"Shared inode: {name}")
        write_json(out / "inventory.json", clean)
        report = check_trial(out, expected)
        write_json(out / "checks.json", report)
        return report
    except BaseException:
        shutil.rmtree(out)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--game-dir", type=Path, help="Local CE installation, read only")
    source.add_argument("--check", type=Path, help="Verify an existing trial and its manifest")
    parser.add_argument("--owner", action="store_true", help="Also compare the 150 profile and mods")
    parser.add_argument("--usb-sha", type=Path, help="Local 150 inventory, JSON relative path -> SHA-256")
    parser.add_argument("--stage", type=Path, help="New external directory for a verified trial")
    args = parser.parse_args()
    if args.check and (args.owner or args.stage or args.usb_sha):
        parser.error("--owner, --usb-sha and --stage require --game-dir")
    try:
        expected = json.loads(REFERENCE.read_text(encoding="utf-8"))
        if args.check:
            report = check_trial(args.check, expected)
            saved = args.check / "checks.json"
            require(not saved.is_symlink() and json.loads(saved.read_text(encoding="utf-8")) == report,
                    "Probe result differs from the original trial")
        else:
            rows = scan(args.game_dir, owner=args.owner)
            groups = GAME + (OWNER if args.owner else ())
            if args.usb_sha:
                usb = json.loads(args.usb_sha.read_text(encoding="utf-8"))
                require(isinstance(usb, dict), "Invalid USB inventory")
                compare_files({name: row[1] for name, row in rows.items()},
                              {name: v for name, v in usb.items() if group(name) in groups})
            compare(rows, expected, groups)
            exe = ce.check_exe(args.game_dir / "GTAIV.exe")
            require(exe["ok"], exe.get("error"))
            print(f"PASS: CE {exe['file_version']}, {len(rows)} files, "
                  f"{sum(v[0] for v in rows.values())} bytes, {len(groups)} groups", flush=True)
            if not args.stage:
                return
            report = stage(args.game_dir, args.stage, rows, expected)
        stock = report["tier0"]
        print("PASS: independent CE trial, launcher file list, 19 GXT, archive probes")
        print("Original Tier 0:", "PASS" if stock["passed"] else "FAIL",
              "(separate upstream requirements)")
        for kind in ("rpf", "img", "wtd", "bik"):
            print(f"{kind}: {stock[kind]['count']}/{stock[kind]['expected_min']} minimum, "
                  f"{len(stock[kind]['bad'])} invalid")
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Asset check failed: {exc}\n")


if __name__ == "__main__":
    main()
