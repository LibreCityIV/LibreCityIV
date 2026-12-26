"""Audit IV CE registration candidates and reproduce a synthetic handoff discontinuity.

No calls into the game. With --ce use pefile and Capstone on a private copy.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

import ce
import motion_lock
from depth import need
from visual_assets import checked_path


# Public IV identifiers: https://www.citizeniv.net/natives/NAME/
NATIVES = {
    "GET_PED_BONE_POSITION": 0x43475BB3,
    "IS_PED_RAGDOLL": 0x3E251ADE,
    "GET_CHAR_ANIM_CURRENT_TIME": 0x555D3B8C,
    "IS_CHAR_PLAYING_ANIM": 0x673E4CD2,
    "CREATE_NM_MESSAGE": 0x22AA010C,
    "SEND_NM_MESSAGE": 0x75AC2519,
    "GET_CHAR_VELOCITY": 0x3B977FD4,
    "GET_CHAR_HEIGHT_ABOVE_GROUND": 0x79973C5A,
}
EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"


def registration(code, text_rva, base, native):
    """Same CE registrations as fold_teleport.py, checked at the original call sites."""
    key = struct.pack("<I", native)
    pos = code.find(key)
    need(pos >= 6 and code.count(key) == 1 and code[pos-6] == code[pos-1] == 0x68
         and code[pos+4] == 0xe8, "missing or ambiguous CE registration")
    routine = struct.unpack_from("<I", code, pos-5)[0] - base
    target = text_rva + pos + 9 + struct.unpack_from("<i", code, pos+5)[0]
    need(target == 0x46e820 and text_rva <= routine < text_rva+len(code), "review CE dispatch")
    return routine


def inspect_ce(root):
    import capstone as cs
    import pefile
    with checked_path(root, Path("GTAIV.exe")).open("rb") as src:
        data = src.read(ce.CE_SIZE+1)
    need(hashlib.sha256(data).hexdigest() == ce.CE_SHA256, "expected original CE")
    pe = pefile.PE(data=data, fast_load=True)
    base = pe.OPTIONAL_HEADER.ImageBase
    section, = [s for s in pe.sections if s.Name.rstrip(b"\0") == b".text"]
    code = section.get_data()
    dis = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_32)
    dis.detail = True
    result = {}
    for name, native in NATIVES.items():
        handler = registration(code, section.VirtualAddress, base, native)
        entry = dict(native=f"{native:08X}", handler_rva=f"{handler:08X}")
        for i in dis.disasm(pe.get_data(handler, 128), base+handler):
            if name == "GET_PED_BONE_POSITION" and i.mnemonic == "push" and i.operands[0].type == cs.x86.X86_OP_IMM:
                entry["vector_callback_rva"] = f"{i.operands[0].imm-base:08X}"
            if i.mnemonic == "call" and i.operands[0].type == cs.x86.X86_OP_IMM:
                entry["first_call_rva"] = f"{i.operands[0].imm-base:08X}"
                break
            if i.mnemonic.startswith(("j", "ret")):
                break
        need("first_call_rva" in entry, "missing direct call in handler")
        result[name] = entry
    need(result["GET_PED_BONE_POSITION"].get("vector_callback_rva") == "007A75B0",
         "review vector wrapper")
    # These are just string occurrences, not evidence that a behaviour ran.
    markers = ["bodyBalance", "braceForImpact", "catchFall", "rollDownStairs",
               "stayUpright", "highFall", "fallOverWall"]
    return dict(sha256=ce.CE_SHA256, wrappers=result,
                literals=[s for s in markers if b"\0"+s.encode("ascii")+b"\0" in data])


def coverage(run):
    m = run["motion"]
    first, last = m["first"], m["last"]
    need(first is not None and last-first+1 == m["logged_samples"], "unknown sensor coverage")
    release, = m["releases"]
    up = release["release"]
    sample = set(range(up-12, up+61))
    captured = {frame for group in run["capture"] for frame in group}
    return dict(arm=run["arm"], release=up, window=[up-12, up+60],
                sensor=sum(first <= f <= last for f in sample), captures=len(captured & sample))


def jump(hz, eligible):
    """Stationary ground. Toe drift stops before the IK target is released."""
    lock = motion_lock.ToeLock()
    for i in range(14):
        x = .02 * min(i, 12)/12
        mode = "toe" if i <= 12 else "air"
        row = [i, i/hz, mode, "ground", 0, 0, 0, 0, 0, 0, 1, x, 0, 0, x-.2, 0, 0]
        toe = lock.target(row, eligible=i < 13 or eligible)[0]
        if i == 12:
            prev = toe
    return round((toe-prev)*hz, 8)


def report(root=None):
    results = {}
    for scene in ("playground", "stop"):
        trace = json.loads((EVIDENCE / f"visual-{scene}.json").read_text())
        results[scene] = [coverage(run) for run in trace["runs"]]
    results["synthetic_m_s"] = [dict(hz=hz, raw=0, release=jump(hz, True), reset=jump(hz, False))
                                for hz in (30, 60, 120)]
    if root is not None:
        results["ce"] = inspect_ce(root)
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ce", type=Path)
    try:
        print(json.dumps(report(p.parse_args().ce), indent=2))
    except (OSError, ValueError, ImportError, struct.error) as error:
        p.error(str(error))
