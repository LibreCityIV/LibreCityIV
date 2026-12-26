"""Generate one isolated IV CE NV8 particle diagnostic or interpolation experiment.

Only the confirmed PS from the archived road draws is edited. Verify phase
and UV order before considering blend. Straight needs straight-alpha inputs
on all affected materials. The GPU probe does not establish those conditions.
"""
import argparse
import json
from pathlib import Path
import struct

from visual_assets import checked_path, digest, export, rollback_test
from visual_shaders import fnv64, fragments

ASSET = Path("common/shaders/win32_30_nv8/gta_rmptfx_litsprite.fxc")
FXC_SHA256 = "8b7d90ce0ec1d00808852ab8ac1dd6e86e1601ef3e01dc3871398e560ed00a62"
PS_OFFSET, PS_SIZE, PS_FNV = 35445, 948, 0x994dfbad3d1378b0
LENGTHS = struct.Struct("<HH")
MODES = ("gray", "blend", "straight")


def edit_ps(ps, mode):
    """Fixed DWORD offsets within one fingerprinted PS, including its CTAB."""
    words = list(struct.unpack(f"<{PS_SIZE // 4}I", ps))
    if (words[0] != 0xffff0300 or words[-1] != 0xffff or
            words[106:109] != [0x0200001f, 0x80020005, 0x90020003] or
            words[157:160] != [0x04000012, 0x800f0003, 0xa0000000]):
        raise ValueError("Unexpected PS declaration or blend")
    # PS dcl_texcoord2 v3.y -> v3.xy. The matching VS already writes .x.
    # The private fog technique keeps the original fixed weight and inputs.
    if mode != "fog":
        words[108] |= 1 << 16
    if mode == "gray":
        # Replace the final RGB lighting MAD with saturate(v3.x * 1 + 0).
        # Leave opacity, premultiplication selection and depth reads intact.
        if (words[94:96] != [0x3f800000, 0] or
                words[207:209] != [0x04000004, 0x80070000]):
            raise ValueError("Unexpected PS constants or RGB calculation")
        words[208:212] = [0x80170000, 0x90000003, 0xa0550001, 0xa0aa0001]
    elif mode in ("blend", "straight", "fog"):
        if mode != "fog":
            # mov_sat r4.x, v3.x just before lrp. Replace only its weight operand.
            words[159] = 0x80000004
        if mode in ("straight", "fog"):
            # Interpolate in premultiplied space and return straight RGB before
            # grading. For A = lerp(a0,a1,w), the RGB lerp factor is w*a1/A.
            # Choose denominator 1 if both contributions vanish. Preserve A.
            if words[94] != 0x3f800000 or words[160:162] != [0x80e40002, 0x80e40001]:
                raise ValueError("Unexpected alpha constant or texture order")
            words[158] = 0x80080003  # lrp r3.w, w, r2, r1
            words[162:162] = [
                0x04000058, 0x80020004, 0x81ff0003, 0xa0550001, 0x80ff0003,  # cmp y,-A,1,A
                0x02000006, 0x80020004, 0x80550004,                         # rcp y,y
                0x03000005, 0x80040004, words[159], 0x80ff0002,             # mul z,w,a1
                0x03000005, 0x80140004, 0x80aa0004, 0x80550004,             # mul_sat z,z,y
                0x04000012, 0x80070003, 0x80aa0004, 0x80e40002, 0x80e40001, # lrp r3.xyz,z,r2,r1
            ]
        if mode != "fog":
            words[157:157] = [0x02000001, 0x80110004, 0x90000003]
    else:
        raise ValueError("Unknown mode")
    return struct.pack(f"<{len(words)}I", *words)


def prepare(ce, mode, out=None):
    if mode not in MODES:
        raise ValueError("Unknown global mode")
    original = checked_path(ce, ASSET).read_bytes()
    if digest(original) != FXC_SHA256:
        raise ValueError("Expected unmodified CE NV8 litsprite FXC")
    start = PS_OFFSET - LENGTHS.size
    end = PS_OFFSET + PS_SIZE
    ps = original[PS_OFFSET:end]
    if (LENGTHS.unpack_from(original, start) != (PS_SIZE, PS_SIZE)
            or fnv64(ps) != PS_FNV):
        raise ValueError("Unexpected PS length or fingerprint")
    changed = edit_ps(ps, mode)
    result = original[:start] + LENGTHS.pack(len(changed), len(changed)) + changed + original[end:]
    expected = []
    for key, pos, slot in fragments(original):
        if pos == PS_OFFSET:
            key = ("ps", len(changed), fnv64(changed))
        elif pos > PS_OFFSET:
            pos += len(changed) - PS_SIZE
        expected.append((key, pos, slot))
    if not any(pos == PS_OFFSET for _, pos, _ in expected) or list(fragments(result)) != expected:
        raise ValueError("Unexpected change to the RGXA directory")
    rollback_test(ASSET, original, result)
    report = dict(campaign="IV", path=ASSET.as_posix(), mode=mode,
                  source_sha256=FXC_SHA256, sha256=digest(result), offset=PS_OFFSET,
                  source_ps_bytes=PS_SIZE, source_ps_fnv64=f"{PS_FNV:016x}",
                  ps_bytes=len(changed), ps_fnv64=f"{fnv64(changed):016x}",
                  rollback=["absent", "original"])
    if out is not None:
        export(out, {"ce": ce}, ASSET, result, report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ce", type=Path, required=True, help="Clean copy with common/shaders/")
    parser.add_argument("--mode", choices=MODES, required=True)
    parser.add_argument("--out", type=Path, help="New folder in temporary storage, otherwise dry run")
    args = parser.parse_args()
    try:
        print(json.dumps(prepare(args.ce, args.mode, args.out), indent=2))
    except (OSError, ValueError, struct.error) as error:
        parser.error(str(error))
