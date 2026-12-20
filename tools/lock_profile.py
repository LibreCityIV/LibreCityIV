"""Rebuild file hashes from verified author archives. Run on macOS with bsdtar."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PACKS = ["fusion", "legacy", "menu", "vol", "console-fences", "console-vegetation"]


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
            items[target] = hashlib.sha256(data).hexdigest()
        if len(items) != pin["entries"] - (2 if key == "fusion" else 0):
            raise ValueError(key)
        out[key] = dict(sorted(items.items()))
    (ROOT / "profiles/required.json").write_text(json.dumps(out, indent=2, ensure_ascii=False)+"\n")
    print(sum(map(len, out.values())), "required files + generated settings")


if __name__ == "__main__":
    main()
