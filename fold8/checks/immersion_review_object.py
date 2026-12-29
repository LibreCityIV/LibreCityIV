"""Check an existing CE object handle before repeating a collision query.

Only for a handle already verified on the live object. Never use a WPL row
number or a cached address. End the comparison on any missing observation or
changed model. An equal handle cannot prove continuity across streaming.
The test supplies each tag explicitly. No allocator, streaming, or damage.
"""
import argparse
from pathlib import Path
import struct

import ce_jit
from fragment_survey import model_id
from motion_ce import A, B, BASE, C, D, E, F, G, H, reference, sample, words
from motion_handoff import registration


def check(game):
    import pefile
    exe = game / "GTAIV.exe"
    image = ce_jit.read_image(exe)
    with pefile.PE(str(exe), fast_load=True) as pe:
        section, = [s for s in pe.sections if s.Name.rstrip(b"\0") == b".text"]
        text = section.get_data(), section.VirtualAddress, pe.OPTIONAL_HEADER.ImageBase
        # Public IV SDK NativeHashes.h, DOES_OBJECT_EXIST and GET_OBJECT_MODEL.
        exists, model = (registration(*text, h) for h in (0x6DAB78CD, 0x5CC55619))

    def pool(tag):
        return {A: words(B, C, 2, 512), C: bytes((4, tag))}

    def observe(handle, tag, name):
        mem = {**pool(tag), 0x1FC2C60: words(A), 0x1C25CD8: words(H),
               B + 512 + 0x2E: struct.pack("<H", 0), H + 0x3C: words(model_id(name)),
               D: words(E, 1, F), F: words(handle), E: words(2)}

        def native(rva, output):
            case = sample(rva, "object", 0, [D], mem, [(output, 4)])
            result = reference(case, image)
            if 0xE29D20 not in result["path"]:
                raise ValueError("unexpected pool lookup")
            return int.from_bytes(result["out"][0], "little")

        live = native(exists, E)
        if live == 0:
            return None
        if live != 1:
            raise ValueError("invalid existence result")
        mem.update({D: words(E, 2, F), F: words(handle, G)})
        return native(model, G)

    pane, door = "nj01_glasspane", "cj_shop_door_1"
    for tag in (7, 8, 127, 0):
        case = sample(0xE47020 - BASE, "reference", A, [B + 512], pool(tag))
        handle = reference(case, image)["eax"]
        if handle != 256 + tag:
            raise ValueError("unexpected object handle")
        for actual, name, expected in ((tag, pane, model_id(pane)), ((tag + 1) % 128, pane, None),
                                       (tag | 128, pane, None), (tag, door, model_id(door))):
            if observe(handle, actual, name) != expected:
                raise ValueError(f"unexpected identity for {tag}/{actual}, {name}")
    print("4 references, 16 observations: a changed tag invalidates the handle, a changed model need not")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True)
    check(parser.parse_args().game)
