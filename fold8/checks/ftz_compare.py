"""Check the exact FTZ delta and depth-copy result of two Fold8 captures."""
import argparse
import json
from pathlib import Path
import struct

import depth


def module(path):
    raw = path.read_bytes()
    if len(raw) < 20 or len(raw) % 4:
        raise ValueError(f"Bad SPIR-V size in {path.name}")
    words = struct.unpack(f"<{len(raw)//4}I", raw)
    if words[0] != 0x07230203:
        raise ValueError(f"Bad SPIR-V magic in {path.name}")
    ops = []
    i = 5
    while i < len(words):
        n = words[i] >> 16
        if not n or i + n > len(words):
            raise ValueError(f"Invalid SPIR-V instruction at {i}")
        ops.append((words[i] & 65535, *words[i + 1:i + n]))
        i += n
    return words[:5], ops


def compare(control, variant):
    rows = []
    shaders = []
    for path in (control, variant):
        result = depth.verify(path)
        copy = result["copy"]
        if not (copy["c66_pixel_step"] and copy["unit_quad"] and
                result["before_sky"]["same_surface"] and result["before_sky"]["same_vk_ds"]):
            raise ValueError("Unexpected draw inputs or depth surface")
        commands = [json.loads(line) for line in path.with_suffix(".vk").read_text().splitlines()]
        cmd, = [c for c in commands if c["ordinal"] == copy["draw"] and c["frame"] == result["frame"]]
        shaders.append(module(path.with_name(str(cmd["fs"]) + ".spv")))
        src, dst, sky = result["stages"]
        rows.append(dict(frame=result["frame"], draw=copy["draw"], ps=copy["ps"],
                         size=[result["width"], result["height"]], source=src["unique"],
                         copied=dst["unique"], before_sky=sky["unique"],
                         mismatches=dst["changed_to_src"], over_one=dst["changed_over_one"],
                         at_sky_over_one=sky["changed_over_one"]))
    (header, a), (other, b) = shaders
    entry, = [op[2] for op in a if op[:2] == (15, 4)]  # OpEntryPoint Fragment
    removed = [(17, 4465), (16, entry, 4460, 32)]  # Capability and ExecutionMode
    if (header != other or [op for op in a if op in removed] != removed
            or [op for op in a if op not in removed] != b):
        raise ValueError("Expected identical shaders apart from DenormFlushToZero 32")
    x, y = rows
    if x["size"] != y["size"] or x["ps"] != y["ps"]:
        raise ValueError("Different size or D3D9 program")
    return dict(control=x, noftz=y, only_ftz32=True,
                reproduced=(x["source"] > 1 and x["copied"] == 1
                            and y["source"] > 1 and y["copied"] > 1 and y["over_one"] == 0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("control", type=Path, help="depth mode .bin")
    parser.add_argument("noftz", type=Path, help="noftz mode .bin for the same view")
    args = parser.parse_args()
    try:
        record = compare(args.control, args.noftz)
    except (OSError, EOFError, ValueError, TypeError, KeyError, IndexError) as error:
        parser.error(str(error))
    print(json.dumps(record))
    raise SystemExit(0 if record["reproduced"] else 1)
