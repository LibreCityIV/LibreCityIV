"""Run the added PS5 programs offscreen from two independent private exports.

The synthetic vertices use the same pairs of input colours as the CPU oracle.
No actual timing, lighting, texture filtering, or rule selection is inferred.
"""
import argparse
from itertools import permutations
import json
from pathlib import Path
import struct
import subprocess
import tempfile

from depth import need
import phase_gpu as gpu
import phase_isolate as iso
import phase_rules
import phase_texels as tex
from visual_assets import digest
import visual_phase as fx
from visual_shaders import fragments
import visual_spirv


def cells(body, name, grid):
    sheet = tex.SHEETS[name]
    n, m = sheet.side, sheet.cells
    rgba = tex.decode(tex.level(body, name, sheet), n)
    need(digest(rgba) == sheet.rgba_sha, "review sheet decode")
    # Same relative locations per cell, away from the border. No mip filtering.
    axis = [(2*i+1)*n // (2*m*grid) for i in range(m*grid)]
    result = []
    for frame in range(m*m):
        y, x = divmod(frame, m)
        offsets = [4*(n*j+i) for j in axis[y*grid:(y+1)*grid] for i in axis[x*grid:(x+1)*grid]]
        result.append([tuple(v/255 for v in rgba[o:o+4]) for o in offsets])
    return result


def compare(first, second, n, row):
    start = n * (len(gpu.ROWS)*16 + gpu.ROWS.index(row)*4)
    colors, alpha = [], []
    for i in range(start, start+4*n, 4):
        colors.append(max(abs(first[i+j]-second[i+j]) for j in range(3)))
        alpha.append(abs(first[i+3]-second[i+3]))
    return dict(pairs=n, max_rgb8=max(colors), rgb_gt1=sum(x > 1 for x in colors),
                max_alpha8=max(alpha), alpha_gt1=sum(x > 1 for x in alpha))


def fog(body, draw):
    atlas = cells(body, "smoke_new_plumes", 12)
    cases = [(pair, 0, 5, (1, 1)) for a,b in permutations(atlas, 2) for pair in zip(a,b)]
    original, fixed = draw("ps", cases), draw("fog", cases)
    gpu.verify("ps", original, cases)
    gpu.verify("straight", fixed, [(pair, .5, gap, color) for pair,_,gap,color in cases])
    result = compare(original, fixed, len(cases), (0.04, 0))
    need(result["max_alpha8"] == 0 and result["max_rgb8"] > 1, "review fog test")
    return result


def breath(body, draw):
    atlas = cells(body, "steam_anim", 6)
    # Include the possible equal-pair spawn. No 0->1 or last->first assumption.
    steps = [(i,i+1,i+2) for i in range(1,47)] + [(8,8,9)]
    triples = [abc for i,j,k in steps for abc in zip(atlas[i], atlas[j], atlas[k])]

    def measure(mode, end, begin):
        inputs = ([(abc[pos:pos+2], w, 1, (1, 1)) for abc in triples]
                  for pos, w in enumerate((end, begin)))
        outputs = []
        for batch in inputs:
            data = draw(mode, batch)
            gpu.verify("ps" if mode == "ps" else "blend", data, batch)
            outputs.append(data)
        return compare(*outputs, len(triples), (30, 0))

    result = dict(original=measure("ps", 1, 0), limit=measure("ped_breath", 1, 0),
                  eighth=measure("ped_breath", .875, .125))
    need(result["original"]["max_rgb8"] > 1 and result["limit"]["max_rgb8"] <= 1
         and result["limit"]["max_alpha8"] <= 1, "review breath seam")
    return result


def run(ce, tools, validator, tmp):
    result = dict(samples_per_shader=len(gpu.CASES)*len(gpu.ROWS))
    src = (ce / fx.ASSET).read_bytes()
    need(digest(src) == fx.FXC_SHA256, "review source FXC")
    (tmp / "ps").write_bytes(src[fx.PS_OFFSET:fx.PS_OFFSET+fx.PS_SIZE])
    visual_spirv.translate(tmp / "ps", tools, validator, "ps", False)
    for rule in iso.TRIALS:
        folder = tmp / (rule+"-bundle")
        info = iso.prepare(ce, rule, folder)
        fxc = (folder / "writable" / fx.ASSET).read_bytes()
        (kind, size, key), start, slot = list(fragments(fxc))[-1]
        need(kind == "ps" and slot == 5 and f"{key:016x}" == info["ps_fnv64"], "unexpected PS5")
        raw = tmp / rule
        raw.write_bytes(fxc[start:start+size])
        info["translation"] = visual_spirv.translate(raw, tools, validator, kind, rule == "ped_breath")
        result[rule] = info
    draw = gpu.metal_probe(tools, tmp, ("ps", *iso.TRIALS))
    before = draw("ps")
    gpu.verify("ps", before)
    # Supply the full range of phase values. Only the fog oracle is held fixed.
    midpoint = [(pair, .5, gap, color) for pair,_,gap,color in gpu.CASES]
    fixed = draw("fog")
    result["fog"]["metal"] = gpu.verify("straight", fixed, midpoint)
    result["ped_breath"]["metal"] = gpu.verify("blend", draw("ped_breath"))
    need(all(before[i:i+4] == fixed[i:i+4] for i in range(12, 16*result["samples_per_shader"], 16)),
         "fog changed float alpha")
    body = phase_rules.load(ce)[1]
    result["fog"]["change"] = fog(body, draw)
    result["ped_breath"]["seams"] = breath(body, draw)
    need(draw("ps") == before, "baseline did not repeat")
    result["baseline_repeat"] = True
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("ce", "tools", "validator"):
        p.add_argument("--"+key, type=Path, required=True)
    args = p.parse_args()
    try:
        with tempfile.TemporaryDirectory(prefix="isolated-metal-") as work:
            print(json.dumps(run(args.ce, args.tools, args.validator, Path(work)), indent=2, allow_nan=False))
    except (OSError, ValueError, struct.error, subprocess.SubprocessError) as error:
        p.error(str(error))
