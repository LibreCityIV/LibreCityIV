"""Build the isolated four-attachment test. Requires NDK r28c on macOS.

python3 -B fold8/checks/gpu_local.py "$WORK/gpu-local"
Use a fresh private directory on Android containing gpu-local and the
verified libvulkan_freedreno.so from the APK. From that directory run
./gpu-local --smoke, then ./gpu-local and ./gpu-local --keep.
--system builds for Android's loader instead of the bundled Turnip HAL.
--host-headers PATH builds a Mac probe for an explicit Vulkan ICD library,
using the include/ directory of the pinned Vulkan-Headers checkout.
Run the host binary with its Vulkan loader or ICD path as first argument.
Use --report with one stdout log to validate both images and summarize
GPU timestamp intervals. These do not include readback or CPU work.
--series DIR writes CSV from a complete set of device-{base,keep,bw,
bwkeep,tile,tilekeep}.log. Algorithm labels record the requested environment
setting, not a measured per-pass GMEM/SYSMEM choice.
"""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import re
from statistics import median
import struct
import subprocess
import sys
import tempfile

import fragcoord


# Each component selected by the reader is a different function of x,y,seed.
# Code points 0..255 round trip through UNORM10 or half with room to spare.
WRITE = b"""#version 450
layout(push_constant) uniform Params { uint seed; };
layout(location=0) out vec4 a;
layout(location=1) out vec4 b;
layout(location=2) out vec4 c;
layout(location=3) out float d;
void main() {
    uvec2 p = uvec2(gl_FragCoord.xy);
    uvec4 v = p.x * uvec4(3,13,31,43) + p.y * uvec4(5,11,23,41)
            + seed * uvec4(1,7,17,29);
    vec4 f = vec4(v & 255u) / 255.0;
    a = f.xwyz;
    b = f.wyxx;
    c = f.yzzw;
    d = f.w;
}
"""


def read_shader(sampled=False, dynamic=False):
    binding = "binding={i}" if sampled else "binding={i}, input_attachment_index={i}"
    shader = "#version 450\n"
    reads = []
    for i, channel in enumerate("rgbr"):
        desc = "sampler2D" if sampled else "subpassInput"
        shader += f"layout(set=0,{binding.format(i=i)}) uniform {desc} t{i};\n"
        load = f"texelFetch(t{i}, ivec2(gl_FragCoord.xy), 0)" if sampled else f"subpassLoad(t{i})"
        reads.append(load + "." + channel)
    shader += f"layout(location={4 if dynamic else 0}) out vec4 result;\n"
    shader += "void main() { result = vec4(" + ", ".join(reads) + "); }\n"
    return shader.encode()


def build(out, system=False, host_headers=None):
    if out.resolve().is_relative_to(Path(__file__).resolve().parents[2]) or out.exists():
        raise ValueError("use a new output file outside the repository")
    ndk = Path(os.environ["ANDROID_NDK_HOME"])
    tools = ndk / "shader-tools/darwin-x86_64"
    cc = ndk / "toolchains/llvm/prebuilt/darwin-x86_64/bin/aarch64-linux-android29-clang++"
    source = Path(__file__).with_suffix(".cpp")
    with tempfile.TemporaryDirectory() as tmp:
        with (Path(tmp)/"gpu_shaders.h").open("w") as header:
            for name, src in (("vs", fragcoord.VS), ("write4", WRITE), ("sample4", read_shader(True)),
                              ("input4", read_shader()), ("local4", read_shader(dynamic=True))):
                stage = "vert" if name == "vs" else "frag"
                data = subprocess.run([tools/"glslc", "--target-env=vulkan1.1", "-O",
                                       "-fshader-stage="+stage, "-", "-o", "-"],
                                      input=src, check=True, stdout=subprocess.PIPE).stdout
                subprocess.run([tools/"spirv-val", "--target-env", "vulkan1.1", "-"],
                               input=data, check=True)
                words = ",".join(str(w[0]) for w in struct.iter_unpack("<I", data))
                print(f"static const uint32_t {name}[] = {{{words}}};", file=header)
        if system:
            flags = ["-lvulkan"]
        else:
            fragcoord.hal_dispatch(source, tmp)
            flags = ["-DVK_NO_PROTOTYPES", "-ldl"]
        if host_headers:
            cc = "clang++"
            flags += ["-DHOST_ICD", "-I", host_headers]
        subprocess.run([cc, "-std=c++17", "-Wall", "-Wextra", "-Werror", "-O2",
                        "-Wno-missing-field-initializers", "-nostdlib++", "-I", tmp,
                        source, *flags, "-o", out], check=True)


def summarize(log):
    head = re.search(r"^gpu=.+ extent=(127x73|2040x1540) keep=([01])$", log, re.M)
    caps = re.search(r"^KHR_local_read=[01] dynamic=([01]) ", log, re.M)
    if not head or not caps or "Validation Error" in log:
        raise ValueError("missing device information or Vulkan validation error")
    if [line for line in log.splitlines() if line.startswith("RC=")] not in ([], ["RC=0"]):
        raise ValueError("nonzero or ambiguous return code")
    modes = ["sampled", "subpass", "local"][:2+int(caps[1])]
    w, h = map(int, head[1].split("x"))
    rounds = 1 if w == 127 else 4
    expected = []
    for seed in (13, 97):
        if seed == 97:
            for r in range(1, rounds+1):
                order = modes[r % len(modes):] + modes[:r % len(modes)]
                expected += [f"timing {r} {i} {mode}" for i, mode in enumerate(order+order[::-1])]
        expected += [f"check {mode} seed={seed} pixels={w*h} differing_bytes=0" for mode in modes]
    samples = {mode: [] for mode in modes}
    found = []
    for line in log.splitlines():
        if line.startswith("timing "):
            key, ms = line.rsplit(" ", 1)
            mode = key.split()[-1]
            value = float(ms)
            if not math.isfinite(value) or value <= 0 or mode not in samples:
                raise ValueError("invalid timestamp or rendering mode")
            samples[mode].append(value)
            found.append(key)
        elif line.startswith("check ") or line == "PASS":
            found.append(line)
    if found != expected + ["PASS"]:
        raise ValueError("incomplete measurement, duplicate runs, or image mismatch")
    return dict(extent=head[1], keep=bool(int(head[2])), samples_per_mode=2*rounds,
                median_ms={mode: median(times) for mode, times in samples.items()})


def series(root):
    rows = []
    device = None
    for algo, tags in (("prefer_sysmem", ("base", "keep")),
                       ("bandwidth", ("bw", "bwkeep")),
                       ("prefer_gmem", ("tile", "tilekeep"))):
        for keep, tag in enumerate(tags):
            log = (root/f"device-{tag}.log").read_text()
            report = summarize(log)
            label = next(line for line in log.splitlines() if line.startswith("gpu=")).split(" extent=")[0]
            if not label.startswith("gpu=Turnip ") or device not in (None, label):
                raise ValueError(f"{tag}: expected a single Turnip device and driver")
            device = label
            if (report["extent"] != "2040x1540" or report["keep"] != bool(keep)
                    or "local" not in report["median_ms"]):
                raise ValueError(f"{tag}: expected 2040x1540, keep={keep} and all three paths")
            rows.append(dict(requested_algo=algo, keep=keep, extent=report["extent"],
                             samples_per_mode=report["samples_per_mode"], differing_bytes=0,
                             **{mode+"_median_ms": f"{ms:.7f}"
                                for mode, ms in report["median_ms"].items()}))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--system", action="store_true")
    modes.add_argument("--host-headers", type=Path)
    modes.add_argument("--report", action="store_true")
    modes.add_argument("--series", action="store_true")
    parser.add_argument("path", type=Path, help="new binary, one --report log, or --series directory")
    args = parser.parse_args()
    if args.report:
        print(json.dumps(summarize(args.path.read_text())))
    elif args.series:
        rows = series(args.path)
        writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    else:
        build(args.path, args.system, args.host_headers)
