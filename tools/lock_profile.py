"""Rebuild file hashes from verified author archives. Run on macOS with bsdtar."""
import argparse
import tempfile
import hashlib
import json
from pathlib import Path
import re
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PACKS = ["fusion", "legacy", "menu", "vol", "console-fences", "console-vegetation",
         "console-anims", "console-peds", "rain"]


def files(key, archive):
    if key == "vol":
        names = subprocess.check_output(["tar", "-tf", str(archive)], text=True).splitlines()
        for name in names:
            if not name.endswith("/"):
                yield name, subprocess.check_output(["tar", "-xOf", str(archive), name])
    else:
        with zipfile.ZipFile(archive) as source:
            for info in source.infolist():
                if not info.is_dir():
                    yield info.filename, source.read(info)


def split_release(folder, pins, seen):
    result = {}
    prefix = "Installation through Fusion Overloader/"
    with tempfile.TemporaryFile() as joined:
        for i in range(1, 4):
            pin = pins[f"various-{i}"]
            h = hashlib.sha256()
            with (folder / f"various-{i}.zip").open("rb") as part:
                for block in iter(lambda: part.read(1024 * 1024), b""):
                    h.update(block)
                    joined.write(block)
                if part.tell() != pin["bytes"] or h.hexdigest() != pin["sha256"] or not pin["local_verified"]:
                    raise ValueError(f"Various Fixes part {i}")
        with zipfile.ZipFile(joined) as z:
            for file in z.infolist():
                if file.is_dir():
                    continue
                path = file.filename.removeprefix(prefix)
                if not path.startswith("update/") or path.casefold() in seen or ".." in path:
                    raise ValueError(path)
                seen.add(path.casefold())
                h = hashlib.sha256()
                with z.open(file) as src:
                    for block in iter(lambda: src.read(1024 * 1024), b""):
                        h.update(block)
                result[path] = h.hexdigest()
    if len(result) != 54:
        raise ValueError("Various Fixes files")
    return dict(sorted(result.items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    pins = json.loads((ROOT / "catalog/archives.json").read_text())
    cfg = json.loads((ROOT / "profiles/graphics.json").read_text())
    out = {}
    seen = set()
    for key in PACKS:
        pin = pins[key]
        archive = folder / (key + (".7z" if key == "vol" else ".zip"))
        if (archive.stat().st_size != pin["bytes"] or
                hashlib.sha256(archive.read_bytes()).hexdigest() != pin["sha256"] or not pin["local_verified"]):
            raise ValueError(f"{key} SHA-256")
        items = {}
        for name, data in files(key, archive):
            if key == "fusion" and name in ("d3d9.dll", "vulkan.dll"):
                continue
            if name in pin.get("skip", []):
                continue
            target = pin["renamed"].get(name, name)
            if target.casefold() in seen:
                raise ValueError(target)
            seen.add(target.casefold())
            if name == "plugins/GTAIV.EFLC.FusionFix.ini":
                for option, value in cfg["ini"].items():
                    data, count = re.subn(rb"(?m)^([ \t]*"+option.encode()+rb"[ \t]*=[ \t]*)-?\d+",
                                          lambda m: m[1]+str(value).encode(), data)
                    if count != 1:
                        raise ValueError(option)
                alt = re.sub(rb"(?m)^(SunShaftsDecay\s*=\s*)[0-9.]+", rb"\g<1>0.86", data)
                if alt == data:
                    raise ValueError("Check Solitude sun shafts")
                out["solitude-config"] = {name: hashlib.sha256(alt).hexdigest()}
            items[target] = hashlib.sha256(data).hexdigest()
        if len(items) != pin["entries"] - len(pin.get("skip", [])) - (2 if key == "fusion" else 0):
            raise ValueError(key)
        out[key] = dict(sorted(items.items()))
    out["various"] = split_release(folder, pins, seen)
    (ROOT / "profiles/required.json").write_text(json.dumps(out, indent=2, ensure_ascii=False)+"\n")
    print(sum(map(len, out.values())), "required files + generated settings")


if __name__ == "__main__":
    main()
