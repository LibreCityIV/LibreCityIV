"""Select four visual RTTI candidates and optionally check the known CE rain call sites."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import ce

CE_BASE = 0x00400000
RAIN_RVA = 0x008260F0
CLASSES = {
    ".?AVCRenderPhaseRainUpdate@@": "CRenderPhaseRainUpdate",
    ".?AVCSetLightingConstantsRain@@": "CSetLightingConstantsRain",
    ".?AVptxGpuUpdateShader@rage@@": "ptxGpuUpdateShader",
    ".?AVptxGpuRenderShader@rage@@": "ptxGpuRenderShader",
}
LABELS = {b"platform:/data/effects": "platform", b"gtaRainEmitter": "emitter",
          b"gtaRainRender": "render"}


def address(rva, base):
    if not 0 <= base <= base + rva <= 0xFFFFFFFF:
        raise ValueError("Invalid 32-bit address")
    return dict(rva=f"0x{rva:08X}", va=f"0x{base + rva:08X}")


def candidates(tables, cfg, base):
    owners = Counter(m for t in tables for m in set(t["methods"]))
    chosen = [t for t in tables if t["class_name"] in CLASSES]
    reference = int(cfg["image_base"], 16)
    hits = []
    for table in chosen:
        for i, va in enumerate(table["methods"]):
            if owners[va] == 1:
                if va not in cfg["functions"]:
                    raise ValueError("Virtual method missing from CFG")
                hits.append(dict(name=CLASSES[table["class_name"]], slot=i,
                                 **address(int(va, 16) - reference, base)))
    if (len(chosen) != 4 or len(hits) != 4
            or {h["name"] for h in hits} != set(CLASSES.values())):
        raise ValueError("Review visual RTTI candidates")
    return dict(base=f"0x{base:08X}", tables=len(tables),
                slots=sum(len(t["methods"]) for t in chosen), candidates=hits)


def rain_calls(events, base):
    """Require each named push to be followed immediately by a direct call, in order."""
    calls = []
    for i, (op, label, _) in enumerate(events):
        if op == "push" and label is not None:
            if i + 1 == len(events) or events[i + 1][0] != "call" or events[i + 1][1] is None:
                raise ValueError("Missing adjacent rain call")
            _, target, site = events[i + 1]
            calls.append(dict(label=label, site=address(site, base), target=address(target, base)))
    if [c["label"] for c in calls] != list(LABELS.values()):
        raise ValueError("Unexpected rain call sequence")
    return dict(**address(RAIN_RVA, base), calls=calls)


def check_rain(path, cfg, base):
    if not ce.check_exe(path)["ok"]:
        raise ValueError("Expected the verified Fold8 CE executable")
    with path.open("rb") as stream:
        data = stream.read(ce.CE_SIZE + 1)
    if hashlib.sha256(data).hexdigest() != ce.CE_SHA256:
        raise ValueError("CE input changed after verification")
    import capstone
    import pefile

    pe = pefile.PE(data=data, fast_load=True)
    image = pe.OPTIONAL_HEADER.ImageBase
    reference = int(cfg["image_base"], 16)
    functions = cfg["functions"]
    (first, last), = functions[f"0x{reference + RAIN_RVA:08X}"]["blocks"]
    start, end = int(first, 16) - reference, int(last, 16) - reference
    if start != RAIN_RVA or end <= start:
        raise ValueError("Unexpected rain function range")
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    md.detail = True
    events = []
    cursor = start
    for ins in md.disasm(pe.get_data(start, end - start), image + start):
        arg = None
        if ins.mnemonic in ("push", "call") and ins.operands[0].type == capstone.x86.X86_OP_IMM:
            rva = ins.operands[0].imm - image
            if ins.mnemonic == "push" and 0 <= rva < pe.OPTIONAL_HEADER.SizeOfImage:
                arg = LABELS.get(pe.get_string_at_rva(rva, 64))
            elif ins.mnemonic == "call" and f"0x{reference + rva:08X}" in functions:
                arg = rva
        events.append((ins.mnemonic, arg, ins.address - image))
        cursor = ins.address + ins.size - image
    if cursor != end:
        raise ValueError("Incomplete rain function")
    return rain_calls(events, base)


def targets(base=CE_BASE, exe=None):
    tables = json.loads((ce.ANALYSIS / "rtti_seeds.json").read_bytes())["vtables"]
    cfg = json.loads((ce.ANALYSIS / "GTAIV_cfg.json").read_bytes())
    report = candidates(tables, cfg, base)
    if exe is not None:
        report["rain"] = check_rain(exe, cfg, base)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=lambda s: int(s, 0), default=CE_BASE,
                        help="Imported x86 image base for VA display (default 0x00400000)")
    parser.add_argument("--exe", type=Path, help="Local CE copy, requires pefile and capstone")
    args = parser.parse_args()
    try:
        print(json.dumps(targets(args.base, args.exe), indent=2))
    except ImportError:
        parser.error("Use the lift environment with pefile and capstone")
    except (OSError, KeyError):
        parser.error("Check the analysis metadata and CE input")
    except ValueError as exc:
        parser.error(str(exc))
