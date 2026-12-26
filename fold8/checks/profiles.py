"""Freeze the four archived 150 profiles, verify a snapshot or copy its slots for a trial."""
import argparse
import configparser
import csv
import hashlib
import json
from pathlib import Path
import re
import shutil
import tarfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
MODS = ROOT / "fold8/mods"
FF = "plugins/GTAIV.EFLC.FusionFix."
ZIP_HASH = "138f4067a2d2f09df2df80c4378407ad7c742be0e3b99f090633d50820bb2450"
SLOT = re.compile(r"SGTA4[0-9]{2}", re.I)
SETTINGS = ("SETTINGS.CFG", "ProfileSettings", "ControlMap.dat", "Limits.dat", "XString.dat")
LAUNCH = ("Grid60.json", "actual.json", "actual.desktop")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def stream_sha(src):
    digest = hashlib.sha256()
    while chunk := src.read(1 << 20):
        digest.update(chunk)
    return digest.hexdigest()


def read(path):
    require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= 16 << 20,
            f"Missing, linked, empty or oversized profile file: {path.name}")
    return path.read_bytes()


def table(name):
    with (MODS / name).open(encoding="utf-8", newline="") as src:
        return list(csv.DictReader(src, delimiter="\t"))


def encode(data):
    return (json.dumps(data, sort_keys=True, indent=2) + "\n").encode()


def hashes(path):
    result = {}
    for line in read(path).decode().splitlines():
        digest, _, name = line.partition("  ")
        require(re.fullmatch("[0-9a-f]{64}", digest) and name and name not in result,
                f"Bad SHA-256 entry in {path.name}")
        result[name] = digest
    return result


def settings(data):
    cfg = configparser.ConfigParser(interpolation=None, inline_comment_prefixes=("//",))
    cfg.optionxform = str
    cfg.read_string(data.decode("utf-8-sig"))
    return {(section, key): value for section in cfg.sections() for key, value in cfg[section].items()}


def compare_cfg(ff2, ff1, owner):
    require(ff1 == owner, "FusionFix CFG of #1 differs from 150")
    a, b = settings(ff2), settings(ff1)
    require(a.keys() == b.keys() and len(a) == 27, "Wrong FusionFix CFG key set")
    expected = set()
    for row in table("profiles.tsv"):
        key = row["section"], row["key"]
        require((a.get(key), b.get(key), b.get(key)) == (row["ff2"], row["ff1"], row["personal150"]),
                f"Unexpected FusionFix setting: {key}")
        if row["ff2"] != row["ff1"]:
            expected.add(key)
    require({k for k in a if a[k] != b[k]} == expected, "Extra differences between #2 and #1")


def verify_ff(two, one, owner, ini):
    ref = hashes(two / "verified.sha256")
    require(len(ref) == 154 and ref == hashes(one / "before.sha256"), "Wrong #2 -> #1 inventory")
    cfg = FF + "cfg"
    require(ref[cfg] == sha(read(two / "ingame.cfg")) and ref[FF + "ini"] == sha(ini),
            "Wrong #2 settings")
    other = {**ref, cfg: sha(read(one / "ingame.cfg"))}
    require(other == json.loads(read(one / "manifest.json")), "Unexpected #1 package")
    # Hash in place. Never extract any member or execute the archived preparation scripts.
    with tarfile.open(two / "resources.tar") as archive:
        seen = set()
        for item in archive:
            require(item.isfile() and item.name in ref and item.name not in seen,
                    "Unexpected or duplicate entry in #2 package")
            seen.add(item.name)
            with archive.extractfile(item) as src:
                require(stream_sha(src) == ref[item.name], f"Wrong #2 content: {item.name}")
        require(seen == ref.keys(), "Incomplete #2 package")
    original = two / "FusionFix-5.1.2.zip"
    with original.open("rb") as src:
        require(stream_sha(src) == ZIP_HASH, "Wrong FusionFix 5.1.2 release ZIP")
    with zipfile.ZipFile(original) as archive:
        stock = {p: sha(archive.read(p)) for p in archive.namelist()
                 if (p.startswith("update/") and not p.endswith("/")) or p == FF + "asi"}
        require(stock == {k: v for k, v in ref.items() if k not in (cfg, FF + "ini")}
                and len(stock) == 152 and sha(archive.read("dinput8.dll")) == owner["dinput8.dll"],
                "Unexpected changes against stock 5.1.2")
        a, b = settings(archive.read(FF + "ini")), settings(ini)
        require(len(a) == 78 and a.keys() == b.keys(), "Wrong INI key set")
        delta = {f"{s}.{k}": [a[s, k], b[s, k]] for s, k in a if a[s, k] != b[s, k]}
    return ref, other, delta


def update_inventory(original, clean, ref):
    old = {k: v for k, v in original.items() if k.startswith("update/")}
    sizes = {}
    for line in read(clean / "inventory.txt").decode().splitlines():
        size, _, name = line.partition(" ./")
        if name.startswith("update/"):
            require(name not in sizes, "Duplicate update entry")
            sizes[name] = int(size)
    require(len(old) == 330 and sizes.keys() == old.keys(), "Full update inventory changed")
    for row in table("archives.tsv"):
        path = row["relative_path"]
        require(old[path] == row["sha256_20261219"] and sizes[path] == int(row["bytes_20261221"]),
                f"Full IMG mismatch: {path}")
    for row in table("g5.tsv"):
        path = row["relative_path"]
        require(old[path] == row["sha256_g5"] and ref[path] == row["sha256_ff512"],
                f"G5 mismatch: {path}")
    stock = {k for k in ref if k.startswith("update/")}
    require(len(stock) == 151 and stock <= old.keys(), "Missing FusionFix update path")
    changed = sorted(k for k in stock if ref[k] != old[k])
    return {"size_20261221": sizes, "sha256_20261219": old, "different_from_ff_20261219": changed}


def check_usb(out, usb_sha):
    """Compare a separately captured hash list. Does not connect to a phone."""
    data = json.loads(read(usb_sha))
    require(isinstance(data, dict) and all(isinstance(v, str) and re.fullmatch("[0-9a-f]{64}", v)
                                           for v in data.values()), "Invalid USB inventory")
    expected = json.loads(read(out / "full/update.json"))["sha256_20261219"]
    actual = {k: v for k, v in data.items() if k.startswith("update/")}
    require(expected == actual, "USB update hashes differ from 19 Dec")
    main = json.loads(read(out / "full/main.json"))
    require(main.items() <= data.items(), "USB controls differ from 21 Dec")
    previous = json.loads(read(out / "full/plugins-20261219.json"))
    before = {k: v for k, v in previous.items() if not k.lower().endswith(".log")}
    after = {k: v for k, v in data.items() if k.startswith("plugins/") and not k.lower().endswith(".log")}
    common = before.keys() & after.keys()
    changed = sorted(k for k in common if before[k] != after[k])
    disabled = [k for k in after if k.endswith(".disabled") and before.get(k.removesuffix(".disabled")) == after[k]]
    print(f"USB: {len(actual)} update, {len(main)} controls match. Plugins vs 19 Dec (excluding logs):"
          f" {len(common) - len(changed)} same, {len(changed)} changed,"
          f" {len(before) - len(common)} removed, {len(after) - len(common)} added,"
          f" {len(disabled)} .disabled match former ASI")
    if changed:
        print("Changed plugin files:", ", ".join(changed))


def profile(folder):
    slots = [p.name for p in folder.iterdir() if SLOT.fullmatch(p.name)]
    require(slots and len({s.upper() for s in slots}) == len(slots), "Missing or ambiguous save slot")
    return {name: read(folder / name) for name in (*SETTINGS, *LAUNCH, *slots)}


def collect(reports):
    clean, two, one, last, late = (reports / (s + "-20261221") for s in
                                   ("no-mods", "fusion-only", "fusion-effects", "v4-live", "rz4-pacing"))
    full = hashes(last / "main-after.sha256")
    first = hashes(clean / "start.sha256")
    require(len(full) == 18 and full == hashes(last / "main-before.sha256") == hashes(late / "main-before.sha256")
            and full.items() <= first.items(), "150 control hashes disagree")
    owner = profile(last / "after")
    require(owner == profile(last / "before") == profile(late / "before"),
            "Owner profile changed between evening snapshots")
    for name in ("Grid60.so", "actual.so"):
        require(read(last / "before" / name) == read(last / "after" / name) == read(late / "before" / name),
                f"Changed {name}")
    ini = read(two / "before/owner.ini")
    cfg = read(last / "owner.cfg")
    require(cfg == read(clean / "owner.cfg") == read(clean / "ingame.cfg") == read(late / "owner.cfg")
            and ini == read(one / "before/owner.ini"), "Inconsistent FusionFix backups")
    compare_cfg(read(two / "ingame.cfg"), read(one / "ingame.cfg"), cfg)
    ref, other, delta = verify_ff(two, one, full, ini)
    original = hashes(reports / "ludashi-20261219/clone.sha256")
    updates = update_inventory(original, clean, ref)
    plugins = {k: v for k, v in original.items() if k.startswith("plugins/")}
    files = {"full/update.json": encode(updates), "full/main.json": encode(full),
             "full/plugins-20261219.json": encode(plugins),
             "ff2/files.json": encode(ref), "ff1/files.json": encode(other),
             "ini-changes.json": encode(delta)}
    for path, digest in full.items():
        if not re.fullmatch(r"plugins/[A-Za-z0-9_.-]+\.(ini|cfg)", path):
            continue
        data = cfg if path == FF + "cfg" else read(reports / "grass-batch-20261220/owner" / path)
        require(sha(data) == digest, f"150 plugin settings mismatch: {path}")
        files["full/" + path] = data
    command = read(clean / "before/commandline.txt")
    require(sha(command) == full["commandline.txt"], "Wrong launch arguments")
    for label, src in (("clean", clean), ("ff2", two), ("ff1", one), ("full", last)):
        row = owner.copy() if label == "full" else profile(src / "before")
        if label == "clean":
            changed = {"SETTINGS.CFG": [40, 572], "ProfileSettings": [36]}
            for name, offsets in changed.items():
                a, b = row[name], owner[name]
                require(len(a) == len(b) and [i for i in range(len(a)) if a[i] != b[i]] == offsets,
                        f"Unexpected clean profile delta: {name}")
            require(row.keys() == owner.keys() and
                    all(row[k] == owner[k] for k in row if k not in changed and k != "actual.desktop"),
                    "Unexpected clean save or settings")
        else:
            require(row == owner, f"{label} differs from evening profile")
        row.pop("actual.desktop")
        row["commandline.txt"] = command
        row["shortcut.txt"] = owner["actual.desktop"] if label == "full" else read(src / "cs6.desktop")
        if label != "full":
            env = read(src / "removed/result").decode().splitlines()
            override = "b" if label == "clean" else "n,b"
            cap = ";d3d9.maxFrameRate=30" if label == "clean" else ""
            require(f"DXVK_CONFIG=d3d9.maxFrameLatency=2{cap}" in env
                    and f"WINEDLLOVERRIDES=dinput8={override};foldnative.asi,foldnative=" in env,
                    f"Unexpected launcher environment: {label}")
        if label in ("ff2", "ff1"):
            row[FF + "cfg"], row[FF + "ini"] = read(src / "ingame.cfg"), ini
        files.update({f"{label}/{k}": v for k, v in row.items()})
    return files


def write_new(out, files):
    require(not out.resolve().is_relative_to(ROOT), "Keep personal data outside the repository")
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    try:
        for name, data in files.items():
            require(not Path(name).is_absolute() and ".." not in Path(name).parts, "Invalid destination")
            path = out / name
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with path.open("xb") as dst:
                dst.write(data)
            path.chmod(0o600)
            require(read(path) == data, f"Read-back failed: {name}")
    except BaseException:
        shutil.rmtree(out)
        raise


def verify(out):
    require(out.is_dir() and not out.is_symlink(), "Invalid snapshot directory")
    manifest = json.loads(read(out / "manifest.json"))
    actual = {}
    for path in out.rglob("*"):
        require(not path.is_symlink(), "Unexpected symlink")
        if not path.is_dir() and path != out / "manifest.json":
            require(path.stat().st_nlink == 1, "Unexpected hard link")
            actual[path.relative_to(out).as_posix()] = sha(read(path))
    require(actual == manifest, "Snapshot inventory or SHA-256 mismatch")
    slots = {p.name: read(p) for p in (out / "full").iterdir() if SLOT.fullmatch(p.name)}
    for label in ("full", "clean", "ff2", "ff1"):
        require(slots and all(f"{label}/{k}" in actual for k in SETTINGS)
                and all(actual.get(f"{label}/{k}") == sha(v) for k, v in slots.items()),
                f"Missing settings or mismatched slot: {label}")
    return slots


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--reports", type=Path, help="Parent of the dated 150 reports")
    source.add_argument("--check", type=Path, help="Existing profile snapshot")
    parser.add_argument("--out", type=Path, help="New snapshot directory for --reports")
    parser.add_argument("--usb-sha", type=Path, help="Optional offline phone inventory (JSON path -> SHA-256)")
    parser.add_argument("--copy-slots", type=Path, help="New independent trial directory")
    args = parser.parse_args()
    if bool(args.out) != bool(args.reports):
        parser.error("--reports and --out must be used together")
    try:
        out = args.check or args.out
        if args.reports:
            require(not out.resolve().is_relative_to(args.reports.resolve()), "Output inside reports")
            files = collect(args.reports)
            manifest = encode({k: sha(v) for k, v in files.items()})
            write_new(out, {**files, "manifest.json": manifest})
            print(f"Captured {len(files)} files, 4 profiles and both FusionFix inventories")
        slots = verify(out)
        if args.usb_sha:
            check_usb(out, args.usb_sha)
        if args.copy_slots:
            require(not args.copy_slots.resolve().is_relative_to(out.resolve()), "Trial inside snapshot")
            if args.reports:
                require(not args.copy_slots.resolve().is_relative_to(args.reports.resolve()), "Trial inside reports")
            write_new(args.copy_slots, slots)
        print(f"PASS: profile snapshot, {len(slots)} slot(s), trial copy: {bool(args.copy_slots)}")
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, tarfile.TarError, configparser.Error) as exc:
        parser.exit(1, f"Profile error: {exc}\n")


if __name__ == "__main__":
    main()
