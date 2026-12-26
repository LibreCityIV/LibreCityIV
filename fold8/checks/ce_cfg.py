"""Export and verify CE metadata in a new directory outside the clone and game."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys

import ce

# Deterministic outputs of the local CE export. The summary includes elapsed time.
DIGESTS = {
    "GTAIV_cfg.json": "e5e451d53a86b4cd5e0e2e7fd73d579c7111d7e8d61db324b8d5929113ac4254",
    "GTAIV_funcs.txt": "674df7cc802fa0c9bdeff4ea758b901d3b573ff4e77c6cc5210d0fb892820bf4",
    "GTAIV_jumptables.json": "80c51b8ef5f33e3ee7897af5ef48c674843c74b50702cef035e03acc182fd403",
    "rtti_seeds.json": "0495915d40e59f520cb5ff3ceae792781ccdd681ecfe4c33537dac3ecdc730bb",
}
ADDRESS = re.compile(r'"0x([0-9A-F]{8})"')


def read_export(directory, name):
    if (name not in DIGESTS or directory.is_symlink() or directory.resolve().is_relative_to(ce.ROOT)):
        raise ValueError("expected an external CE export directory")
    path = directory / name
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"missing or linked CE export: {name}")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != DIGESTS[name]:
        raise ValueError(f"CE export hash mismatch: {name}")
    return data


def shift_addresses(data, delta):
    """CE JSON represents addresses in keys and values as eight-digit hex strings."""
    def shift(match):
        return f'"0x{int(match[1], 16) + delta:08X}"'

    return ADDRESS.sub(shift, data.decode("utf-8"))


def metadata(name, *, runtime=False):
    """Load one verified local export, optionally in guest runtime coordinates."""
    folder = os.environ.get("GTA4_CE_CFG")
    if not folder:
        raise ValueError("set GTA4_CE_CFG to the output directory from ce_cfg.py")
    data = read_export(Path(folder), name)
    if runtime:
        spec = ce.specification()
        data = shift_addresses(data, int(spec["image_base"], 16) - int(spec["disk_base"], 16))
    return json.loads(data)


def runtime_tables():
    return metadata("rtti_seeds.json", runtime=True)["vtables"]


def export(path, out):
    report = ce.check_exe(path)
    if not report["ok"]:
        raise ValueError(report["error"])
    destination = out.resolve()
    if (out.exists() or out.is_symlink() or destination.is_relative_to(ce.ROOT)
            or destination.is_relative_to(path.resolve().parent)):
        raise ValueError("choose a new output directory outside the repository and game directory")
    from tools.lift.export_gta4_cfg import export_cfg
    out.mkdir(mode=0o700)
    base = int(report["image_base"], 16)
    entry = base + int(report["entry_rva"], 16)
    summary = export_cfg(str(path), out, entry)
    read_export(out, "GTAIV_funcs.txt")
    cfg = json.loads(read_export(out, "GTAIV_cfg.json"))
    vtables = json.loads(read_export(out, "rtti_seeds.json"))["vtables"]
    switches = json.loads(read_export(out, "GTAIV_jumptables.json"))
    # Recheck the file after the exporter has independently opened the path.
    checked = ce.check_exe(path, tables=(vtables, switches))
    if not checked["ok"]:
        raise ValueError(checked["error"])
    if (summary["cfg_unique_instructions"], summary["cfg_direct_calls"],
            summary["cfg_indirect_calls"]) != (2_830_649, 153_220, 33_713):
        raise ValueError("unexpected instruction or call counts")
    functions = cfg["functions"]
    return dict(crt_entry=hex(entry), instructions=summary["cfg_unique_instructions"],
                functions=len(functions), ranges=sum(len(f["blocks"]) for f in functions.values()),
                method_slots=checked["method_slots"], switch_slots=checked["switch_slots"],
                sha256=DIGESTS, elapsed_sec=summary["elapsed_sec"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("output", type=Path, help="new directory outside this repository")
    args = parser.parse_args()
    try:
        print(json.dumps(export(args.exe, args.output), indent=2))
    except (OSError, ValueError, ImportError, KeyError) as exc:
        sys.exit(f"CE analysis failed: {exc}")
