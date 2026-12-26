"""Re-index CE variants and validate the captured pair with pinned dxbc-spirv and spirv-val."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import tempfile

from depth import need
from visual_assets import checked_path, digest
import visual_phase as phase
from visual_shaders import index

VS = ("vs", 6728, 0x8f93c18544f2aa5b)
PS = ("ps", phase.PS_SIZE, phase.PS_FNV)


def fragments(path):
    files, candidates = index(path)
    stats = files[path.name]
    need((stats["vs"], stats["ps"]) == (7, 4), "unexpected NV8 index")
    return candidates


def translate(src, tools, validator, kind, expected_x):
    asm = subprocess.check_output([tools / "dxbc_disasm", src], text=True)
    spv = src.with_suffix(".spv")
    ir = subprocess.check_output([tools / "dxbc_compiler", "--spv", spv,
                                  "--ir-asm", "--no-colors", src], text=True)
    subprocess.run([validator, "--target-env", "vulkan1.3", "--scalar-block-layout",
                    "--uniform-buffer-standard-layout", spv], check=True)
    stats = dict(sm3_bytes=src.stat().st_size, spirv_bytes=spv.stat().st_size)
    if kind == "vs":
        need("mul o4.xzw, c3.xyzz, v5.z" in asm, "review TEXCOORD2 source")
    else:
        samples = re.findall(r"FunctionCall %sampleTexture_(\d+)_", ir)
        inputs = sorted(set(re.findall(r"InputLoad %v3_texcoord2 %\[u32\((\d)\)\]", ir)))
        need(samples == ["12", "0", "0"], "unexpected texture reads")
        need(inputs == (["0", "1"] if expected_x else ["1"]), "unexpected TEXCOORD2 read")
        stats.update(samples=samples, texcoord2=inputs)
    return stats


def validate(ce, tools, validator, work):
    src = checked_path(ce, phase.ASSET)
    need(digest(src.read_bytes()) == phase.FXC_SHA256, "unexpected source")
    baseline = fragments(src)
    counts = Counter({k: len(v) for k, v in baseline.items()})
    results = {}

    def check(label, path, candidates, key):
        match, = candidates[key]
        start = match["offset"]
        raw = work / label
        raw.write_bytes(path.read_bytes()[start:start+key[1]])
        results[label] = translate(raw, tools, validator, key[0], label in phase.MODES)

    check("vs", src, baseline, VS)
    check("ps", src, baseline, PS)
    for mode in phase.MODES:
        out = work / (mode + "-trial")
        info = phase.prepare(ce, mode, out)
        path = out / "writable" / phase.ASSET
        changed = fragments(path)
        key = ("ps", info["ps_bytes"], int(info["ps_fnv64"], 16))
        received = Counter({k: len(v) for k, v in changed.items()})
        need(received - counts == Counter([key]) and counts - received == Counter([PS]),
             "expected exactly one replaced PS")
        check(mode, path, changed, key)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ce", type=Path, required=True)
    parser.add_argument("--tools", type=Path, required=True, help="directory made by visual_sm3.sh")
    parser.add_argument("--validator", type=Path, required=True, help="spirv-val executable")
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory(prefix="fold8-sm3-") as work:
            print(json.dumps(validate(args.ce, args.tools, args.validator, Path(work)), indent=2))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
