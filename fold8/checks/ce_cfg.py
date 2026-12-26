"""Export CE metadata to a new external directory and verify the known CFG difference."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

import ce

# The upstream exporter writes absolute addresses as quoted eight-digit hex strings.
ADDRESS = re.compile(r'"0x([0-9A-F]{8})"')
FUNCS_SHA256 = "674df7cc802fa0c9bdeff4ea758b901d3b573ff4e77c6cc5210d0fb892820bf4"


def relative_json(path, base):
    def relative(match):
        return f'"0x{int(match[1], 16) - base:08X}"'

    return json.loads(ADDRESS.sub(relative, path.read_text(encoding="utf-8")))


def compare(directory, reference_base, base):
    def load_pair(filename):
        return (relative_json(ce.ANALYSIS / filename, reference_base),
                relative_json(directory / filename, base))

    # The published graph predates the fix for the capped character switch.
    # Require the exact new arms in both exports without changing the reference.
    owner, jump = "0x0050A490", "0x0050A4A6"
    targets = [f"0x{v:08X}" for v in range(0x0050A4AD, 0x0050DB9D, 6)]

    def extend(table):
        if table["table"] != "0x0050DBA4" or table["targets"] != targets[:512]:
            raise ValueError("unexpected published character switch")
        table["targets"] = targets

    for name in ("rtti_seeds.json", "GTAIV_jumptables.json"):
        ref, local = load_pair(name)
        if name == "GTAIV_jumptables.json":
            extend(ref[jump])
        if ref != local:
            raise ValueError(f"{name} differs after VA normalization")
    ref, local = load_pair("GTAIV_cfg.json")
    published, current = ref.pop("functions"), local.pop("functions")
    if ref != local or local["crt_entry"] not in current or current.keys() != published.keys():
        raise ValueError("CFG boundaries, CRT or function entries differ")
    extend(published[owner]["jumptables"][jump])
    if published[owner]["blocks"] != [[owner, "0x0050B0AD"], ["0x0050DB9D", "0x0050DBA1"]]:
        raise ValueError("unexpected published character switch ranges")
    published[owner]["blocks"] = [[owner, "0x0050DBA1"]]
    changed = [key for key, value in current.items() if value != published[key]]
    if changed != ["0x002C19F0"]:
        raise ValueError(f"unexpected CFG differences ({len(changed)} functions)")
    key = changed[0]
    if (published[key]["jumptables"] != current[key]["jumptables"]
            or published[key]["blocks"] != [["0x002C19F0", "0x002C1A9C"],
                                            ["0x002C1AB8", "0x002C1AC5"],
                                            ["0x002C1AE1", "0x002C2341"]]
            or current[key]["blocks"] != [["0x002C19F0", "0x002C2341"]]):
        raise ValueError(f"unexpected differences in {key}")
    digest = hashlib.sha256((directory / "GTAIV_funcs.txt").read_bytes()).hexdigest()
    if digest != FUNCS_SHA256:
        raise ValueError("function list hash mismatch")
    return dict(functions=len(current), ranges=sum(len(f["blocks"]) for f in current.values()),
                expanded_switch_rva=jump, switch_targets=len(targets), changed_rva=key,
                published_ranges=published[key]["blocks"],
                ce_ranges=current[key]["blocks"], funcs_sha256=digest)


def export(path, out):
    report = ce.check_exe(path)
    if not report["ok"]:
        raise ValueError(report["error"])
    destination = out.resolve()
    if (out.exists() or destination.is_relative_to(ce.ROOT)
            or destination.is_relative_to(path.resolve().parent)):
        raise ValueError("choose a new output directory outside the repository and game directory")
    from tools.lift.export_gta4_cfg import export_cfg
    out.mkdir(mode=0o700)
    base = int(report["image_base"], 16)
    entry = base + int(report["entry_rva"], 16)
    summary = export_cfg(str(path), out, entry)
    result = compare(out, int(report["reference_base"], 16), base)
    if (summary["cfg_unique_instructions"], summary["cfg_direct_calls"],
            summary["cfg_indirect_calls"]) != (2_830_649, 153_220, 33_713):
        raise ValueError("unexpected instruction or call counts")
    result.update(crt_entry=hex(entry), instructions=summary["cfg_unique_instructions"],
                  elapsed_sec=summary["elapsed_sec"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("output", type=Path, help="new directory outside this repository")
    args = parser.parse_args()
    try:
        print(json.dumps(export(args.exe, args.output), indent=2))
    except (OSError, ValueError, ImportError, KeyError) as exc:
        sys.exit(f"CE analysis failed: {exc}")
