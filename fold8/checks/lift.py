"""Generate ARM64 build inputs from the owner's pinned CE without writing an EXE."""
import argparse
import hashlib
from pathlib import Path
import re
import sys

import build_record as record
import ce
import ce_cfg
from tools.lift import lift_inputs
from tools.lift.lift_inputs import PCRECOMP_SHA256

BASE = 0x00D90000
SCHEMA = "fold8.lift.v1"
CONFIG = ("GTAIV_cfg.json", "GTAIV_funcs.txt", "rtti_seeds.json")
EXPORT = (*CONFIG, "GTAIV_jumptables.json")
CHUNKS = tuple(f"gta4_chunk_{i:03}.c" for i in range(lift_inputs.CHUNK_COUNT))
TABLE = "gta4_lifted_table.c"
DECLS = "gta4_lifted_decls.h"
SOURCES = ("fold8/ce.json", "fold8/checks/ce.py", "fold8/checks/ce_cfg.py", "fold8/checks/lift.py",
           "fold8/checks/build_record.py", "tools/lift/lift_inputs.py", "tools/lift/gta4_lift.py",
           "tools/lift/guest_address.py", "tools/lift/jump_tables.py", "tools/lift/registers.py",
           "tools/lift/ordered_sse.py", "tools/lift/export_gta4_cfg.py",
           "analysis/GTAIV_cfg.json", "analysis/rtti_seeds.json", "analysis/GTAIV_jumptables.json")
LIBRARIES = ("pefile", "capstone", "capstone.x86", "capstone.x86_const", "libcapstone")


def relocate(data):
    import pefile
    if hashlib.sha256(data).hexdigest() != ce.CE_SHA256:
        raise ValueError("unexpected CE fingerprint")
    source = pefile.PE(data=data, fast_load=True)
    pe = pefile.PE(data=data, fast_load=True)
    delta = BASE - source.OPTIONAL_HEADER.ImageBase
    pe.relocate_image(BASE)
    slots = {e.rva for b in pe.DIRECTORY_ENTRY_BASERELOC for e in b.entries if e.type == 3}
    if len(slots) != 291922 or pe.OPTIONAL_HEADER.ImageBase != BASE:
        raise ValueError("unexpected CE relocation layout")
    for rva in slots:
        expected = (source.get_dword_at_rva(rva) + delta) & 0xFFFFFFFF
        if pe.get_dword_at_rva(rva) != expected:
            raise ValueError(f"relocation mismatch at RVA {rva:#x}")
    print(f"Verified {len(slots)} HIGHLOW relocations, delta {delta:+#x}", flush=True)
    return pe, delta


def translate_cfg(src, out, delta):
    ce_cfg.compare(src, BASE, BASE - delta)
    out.mkdir(mode=0o700)
    def shift(match):
        return f'"0x{int(match[1], 16) + delta:08X}"'

    for name in ("GTAIV_cfg.json", "rtti_seeds.json"):
        content = ce_cfg.ADDRESS.sub(shift, (src / name).read_text(encoding="utf-8"))
        (out / name).write_text(content, encoding="utf-8")
    name = "GTAIV_funcs.txt"
    with (out / name).open("w", encoding="utf-8") as dst:
        for line in (src / name).read_text(encoding="utf-8").splitlines():
            addr, size, _ = line.split()
            va = int(addr, 16) + delta
            print(f"0x{va:08X}  {size}  FUN_{va:08X}", file=dst)


def project():
    spec = ce.check_contract()
    if int(spec["image_base"], 16) != BASE:
        raise ValueError("unexpected CE relocation base")
    return dict(ce=spec, sources=record.hashes(ce.ROOT, SOURCES),
                pcrecomp={lift_inputs.PCRECOMP: PCRECOMP_SHA256},
                text_start=lift_inputs.TEXT_START, text_end=lift_inputs.TEXT_END,
                num_chunks=len(CHUNKS), low_memory=True)


def dependencies():
    import capstone
    import pefile
    modules = {name: Path(sys.modules[name].__file__) for name in LIBRARIES[:-1]}
    modules["libcapstone"] = Path(capstone._cs._name)
    return dict(python=sys.version.split()[0], capstone=capstone.__version__, pefile=pefile.__version__,
                sha256={name: record.digest(path) for name, path in modules.items()})


def output_names():
    return {"cfg": CONFIG, "chunks": (*CHUNKS, DECLS, TABLE)}


def outputs(root, mode):
    result = {}
    header = lift_inputs.chunk_header(**mode).encode() + b"\n"
    for folder, names in output_names().items():
        directory = root / folder
        if (directory.is_symlink() or not directory.is_dir()
                or {p.name for p in directory.iterdir()} != set(names)):
            raise ValueError(f"incomplete or unexpected lift outputs in {folder}")
        for name in names:
            path = directory / name
            if path.is_symlink() or not path.is_file() or not path.stat().st_size:
                raise ValueError(f"missing, indirect or empty lift output: {name}")
            data = path.read_bytes()
            if folder == "chunks" and b"RECOMP_TODO(" in data:
                raise ValueError(f"unfinished code in {name}")
            if name.startswith("gta4_chunk_"):
                if (not data.startswith(header)
                        or (b"experimental-fp:" in data) != (mode["promote_registers"] == "experimental-fp")):
                    raise ValueError(f"inconsistent lowering in {name}")
            result[f"{folder}/{name}"] = hashlib.sha256(data).hexdigest()
    return result


def dispatch(root, spec):
    table = (root / "chunks" / TABLE).read_text()
    addresses = re.findall(r"^    \{ 0x([0-9A-F]{8})u, L_\1 \},$", table, re.M)
    declarations = (root / "chunks" / DECLS).read_text()
    declared = re.findall(r"^extern void L_([0-9A-F]{8})\(CPU \*c\);$", declarations, re.M)
    functions = (root / "cfg/GTAIV_funcs.txt").read_text()
    expected = re.findall(r"^0x([0-9A-F]{8})  \d+  FUN_\1$", functions, re.M)
    # The lifter adds three continuations after imports (evidence/loader.md).
    if (len(functions.splitlines()) != len(expected) or len(expected) + 3 != spec["dispatch_count"]
            or len(set(expected)) != len(expected) or not set(expected).issubset(addresses)
            or addresses != declared or addresses != sorted(set(addresses)) or "0178922B" not in addresses
            or len(addresses) != spec["dispatch_count"]
            or hashlib.sha256("\n".join(addresses).encode()).hexdigest() != spec["dispatch_sha256"]):
        raise ValueError("invalid CE dispatch table")
    return addresses


def validate(info):
    """Validate the portable record also carried inside a finished archive."""
    record.validate(info, SCHEMA, {"project", "cfg", "dependencies", "lowering", "overrides", "outputs"})
    if record.encode(info["project"]) != record.encode(project()):
        raise ValueError("changed CE, pcrecomp, CFG reference or generator; regenerate the lift")
    mode, deps = info["lowering"], info["dependencies"]
    allowed = [lift_inputs.lowering(option, False) for option in lift_inputs.PROMOTIONS]
    allowed.append(lift_inputs.lowering(None, True))
    if mode not in allowed or type(mode["ordered_sse"]) is not bool:
        raise ValueError("invalid lift lowering")
    if (not isinstance(deps, dict) or set(deps) != {"python", "capstone", "pefile", "sha256"}
            or not all(isinstance(deps[k], str) and deps[k] for k in ("python", "capstone", "pefile"))):
        raise ValueError("missing lifter dependencies")
    expected = {f"{d}/{name}" for d, names in output_names().items() for name in names}
    for group, keys in ((deps["sha256"], LIBRARIES), (info["cfg"], EXPORT), (info["outputs"], expected)):
        if not isinstance(group, dict) or group.keys() != set(keys) or not all(map(record.is_digest, group.values())):
            raise ValueError("incomplete lift inputs or outputs")
    if info["cfg"]["GTAIV_funcs.txt"] != ce_cfg.FUNCS_SHA256:
        raise ValueError("unexpected CE function list")
    overrides = info["overrides"]
    if (not isinstance(overrides, dict) or set(overrides) != {"crt", "native"}
            or not all(isinstance(group, dict) and group and all(
                re.fullmatch("[0-9A-F]{8}", va) and isinstance(fn, str) and re.fullmatch(r"gta4_\w+", fn)
                for va, fn in group.items()) for group in overrides.values())):
        raise ValueError("invalid lift overrides")


def checked(root, *, published=True):
    if not (root / "lift.json").is_file():
        raise ValueError("missing lift.json; cannot verify --promote-registers or --ordered-sse")
    marker = root / "complete"
    if published and (marker.is_symlink() or not marker.is_file()
                      or marker.read_bytes() != (ce.CE_SHA256 + "\n").encode()):
        raise ValueError("incomplete or unrelated lift")
    info = record.read(root / "lift.json")
    validate(info)
    if outputs(root, info["lowering"]) != info["outputs"]:
        raise ValueError("lift outputs changed")
    return info, dispatch(root, info["project"]["ce"])


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for key in ("pe", "cfg", "pcrecomp", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--ordered-sse", action="store_true", help="Preserve Intel NaN selection on SIMD arithmetic")
    modes.add_argument("--promote-registers", nargs="?", const="on", choices=("on", "experimental-fp", "precise"),
                       help="Local registers. precise includes ordered SSE and local flags. experimental-fp may change NaNs")
    args = parser.parse_args()
    out = args.out.resolve()
    if out.exists() or any(out.is_relative_to(p.resolve()) for p in (ce.ROOT, args.pe.parent, args.cfg, args.pcrecomp)):
        parser.error("choose a fresh external output directory")
    inputs = project()
    try:
        gta4_lift = lift_inputs.driver(args.pcrecomp, PCRECOMP_SHA256)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    module = Path(gta4_lift.lift32_cpu.__file__)
    mode = lift_inputs.lowering(args.promote_registers, args.ordered_sse)
    deps = dependencies()
    exported = record.hashes(args.cfg, EXPORT)
    pe, delta = relocate(args.pe.read_bytes())
    if BASE - delta != int(inputs["ce"]["disk_base"], 16):
        raise ValueError("unexpected CE disk base")
    out.mkdir(mode=0o700)
    cfg = out / "cfg"
    translate_cfg(args.cfg, cfg, delta)
    translated = record.hashes(cfg, CONFIG)
    gta4_lift.lift(argparse.Namespace(
        pe=str(args.pe), funcs=cfg / "GTAIV_funcs.txt", cfg=cfg / "GTAIV_cfg.json",
        rtti_seeds=cfg / "rtti_seeds.json", out_dir=str(out / "chunks"), low_memory=inputs["low_memory"],
        text_start=inputs["text_start"], text_end=inputs["text_end"],
        num_chunks=inputs["num_chunks"], promote_registers=args.promote_registers,
        ordered_sse=args.ordered_sse,
    ), pe)
    overrides = {kind: {f"{va:08X}": fn for va, fn in group.items()} for kind, group in
                 (("crt", gta4_lift.CRT_DIRECT_OVERRIDES), ("native", gta4_lift.NATIVE_DIRECT_OVERRIDES))}
    info = record.seal(schema=SCHEMA, project=inputs, cfg=exported, dependencies=deps,
                       lowering=mode, overrides=overrides, outputs=outputs(out, mode))
    record.publish(out / "lift.json", record.encode(info))
    if (checked(out, published=False)[0] != info or record.hashes(cfg, CONFIG) != translated
            or record.hashes(args.cfg, EXPORT) != exported or dependencies() != deps
            or record.digest(args.pe) != ce.CE_SHA256 or record.digest(module) != PCRECOMP_SHA256):
        raise ValueError("lift inputs changed during generation")
    # Preserve the marker format used by existing local probes. Publish it last.
    record.publish(out / "complete", (ce.CE_SHA256 + "\n").encode())


if __name__ == "__main__":
    main()
