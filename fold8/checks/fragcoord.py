#!/usr/bin/env python3
"""Build a standalone Android arm64 Vulkan test on macOS, with NDK tools only.

ANDROID_NDK_HOME=/... python3 -B fold8/checks/fragcoord.py /tmp/fragcoord
adb push /tmp/fragcoord /data/local/tmp/fold8-fragcoord
adb shell 'chmod 700 /data/local/tmp/fold8-fragcoord && /data/local/tmp/fold8-fragcoord'

Pass --hal to build the optional direct Android HAL variant. Run only
in a private directory with the verified A8xx libvulkan_freedreno.so alongside.

The six original controls run first. The additional matrix compares raw XY
and derived UV, with and without a D32 attachment. Use --no-depth to skip
the second half. A mismatch returns 1, an API failure returns 2.
"""
import argparse
import os
import re
from pathlib import Path
import struct
import subprocess
import tempfile

VS = b"""#version 450
void main() {
    gl_Position = vec4(gl_VertexIndex == 1 ? 3.0 : -1.0,
                       gl_VertexIndex == 2 ? 3.0 : -1.0, 0.0, 1.0);
}
"""
FS = """OpCapability Shader
{memory}
OpEntryPoint Fragment %main "main" %coord %color{extra}
OpExecutionMode %main OriginUpperLeft
{modes}
OpDecorate %coord BuiltIn FragCoord
OpDecorate %color Location 0
{decor}
%void = OpTypeVoid
%func = OpTypeFunction %void
%f = OpTypeFloat 32
%v = OpTypeVector %f 4
%u = OpTypeInt 32 0
%i0 = OpConstant %u 0
%i1 = OpConstant %u 1
%zero = OpConstant %f 0
%one = OpConstant %f 1
%p = OpTypePointer Input %f
%q = OpTypePointer Input %v
%r = OpTypePointer Output %v
%coord = OpVariable %q Input
%color = OpVariable %r Output
{declare}
%main = OpFunction %void None %func
%label = OpLabel
{load}
{compute}
OpStore %color %value
{depth}
OpReturn
OpFunctionEnd
"""
MODELS = [
    "OpMemoryModel Logical GLSL450",
    "OpCapability VulkanMemoryModel\nOpMemoryModel Logical Vulkan",
    "OpCapability PhysicalStorageBufferAddresses\nOpCapability VulkanMemoryModel\n"
    "OpMemoryModel PhysicalStorageBuffer64 Vulkan",
]
LOADS = [
    """%a = OpAccessChain %p %coord %i0
%x = OpLoad %f %a
%b = OpAccessChain %p %coord %i1
%y = OpLoad %f %b""",
    """%a = OpLoad %v %coord
%x = OpCompositeExtract %f %a 0
%b = OpLoad %v %coord
%y = OpCompositeExtract %f %b 1""",
]
CONSTANTS = """%half = OpConstant %f 0.5
%offset = OpConstant %f 0.51
%dx = OpConstant %f 0.0004901961074210703
%dy = OpConstant %f 0.0006493506371043622"""
COMPUTE = """%vx = OpFSub %f %x %half
%vy = OpFSub %f %y %half
%ax = OpFAdd %f %vx %offset
%ay = OpFAdd %f %vy %offset
%uu = OpFMul %f %ax %dx
%vv = OpFMul %f %ay %dy
%value = OpCompositeConstruct %v %x %y %uu %vv"""


def controls2(data, mask):
    """NDK r28's assembler predates SPV_KHR_float_controls2.

    The validated shader already contains the mask as a uint constant.
    Add the three instructions from the extension, retaining all IDs.
    """
    words = struct.unpack(f"<{len(data) // 4}I", data)
    ops = []
    i = 5
    while i < len(words):
        size = words[i] >> 16
        if not size or i + size > len(words):
            raise ValueError("Invalid instruction")
        ops.append((i, words[i] & 65535, words[i+1:i+size]))
        i += size
    entry, = [a[1] for _, op, a in ops if op == 15]
    float_id, = [a[0] for _, op, a in ops if op == 22 and a[1] == 32]
    mask_id, = [a[1] for _, op, a in ops if op == 43 and a[2] == mask]
    cap_end = next(i for i, op, _ in ops if op != 17)
    modes_end = max(i + 1 + len(a) for i, op, a in ops if op == 16)
    ext = b"SPV_KHR_float_controls2\0"
    cap = struct.pack("<3I", 2 << 16 | 17, 6029, (1 + len(ext) // 4) << 16 | 10) + ext
    mode = struct.pack("<5I", 5 << 16 | 331, entry, 6028, float_id, mask_id)
    return data[:cap_end*4] + cap + data[cap_end*4:modes_end*4] + mode + data[modes_end*4:]


def hal_dispatch(source, tmp, printer="fprintf"):
    """Resolve the same Vulkan calls through the supplied HAL, without libvulkan."""
    names = set(re.findall(r"\b(vk[A-Z][A-Za-z0-9_]+)\(", source.read_text()))
    names.remove("vkCreateInstance")
    instance = {n for n in names if n.startswith("vkGetPhysicalDevice")} | {
        "vkDestroyInstance", "vkEnumeratePhysicalDevices", "vkCreateDevice", "vkGetDeviceProcAddr"}
    for header, functions, reader, obj in (
        ("instance.h", instance, "hal->get", "inst"),
        ("device.h", names - instance, "vkGetDeviceProcAddr", "dev"),
    ):
        with (Path(tmp) / header).open("w") as stream:
            for name in sorted(functions):
                print(f'auto {name} = reinterpret_cast<PFN_{name}>({reader}({obj}, "{name}"));',
                      file=stream)
                print(f'if (!{name}) {{ {printer}(stderr,"Missing {name}\\n"); return 2; }}', file=stream)


def build(out, hal=False):
    ndk = Path(os.environ["ANDROID_NDK_HOME"])
    tools = ndk / "shader-tools/darwin-x86_64"
    cc = ndk / "toolchains/llvm/prebuilt/darwin-x86_64/bin/aarch64-linux-android29-clang++"

    def run(name, data, *args):
        return subprocess.run([tools / name, *args], input=data, check=True,
                              stdout=subprocess.PIPE).stdout

    with tempfile.TemporaryDirectory() as tmp:
        with (Path(tmp) / "shaders.h").open("w") as header:
            def emit(name, data, mask=None):
                run("spirv-val", data, "--target-env", "vulkan1.3", "-")
                if mask is not None:
                    data = controls2(data, mask)
                words = ",".join(str(x[0]) for x in struct.iter_unpack("<I", data))
                print(f"static const uint32_t {name}[] = {{{words}}};", file=header)
            emit("vs", run("glslc", VS, "--target-env=vulkan1.3", "-fshader-stage=vert", "-", "-o", "-"))
            def pair(name, memory, *, uv=False, depth=False, rte=False, ftz=False, mask=None):
                modes = ""
                declare = CONSTANTS if uv else ""
                if rte:
                    memory = "OpCapability RoundingModeRTE\n" + memory
                    modes += "OpExecutionMode %main RoundingModeRTE 32\n"
                if ftz:
                    memory = "OpCapability DenormFlushToZero\n" + memory
                    modes += "OpExecutionMode %main DenormFlushToZero 32\n"
                if mask is not None:
                    declare += f"\n%flags = OpConstant %u {mask}"
                if depth:
                    modes += "OpExecutionMode %main DepthReplacing\n"
                    declare += "\n%op = OpTypePointer Output %f\n%depth = OpVariable %op Output"
                for j, load in enumerate(LOADS):
                    src = FS.format(memory=memory, load=load, modes=modes, declare=declare,
                                    extra=" %depth" if depth else "",
                                    decor="OpDecorate %depth BuiltIn FragDepth" if depth else "",
                                    depth="OpStore %depth %uu" if depth else "",
                                    compute=COMPUTE if uv else
                                    "%value = OpCompositeConstruct %v %x %y %zero %one").encode()
                    emit(f"{name}{j}", run("spirv-as", src, "--target-env", "vulkan1.3", "-", "-o", "-"), mask)

            for i, memory in enumerate(MODELS):
                pair(f"fs{i}", memory)
            for suffix in ("color", "depth"):
                for name, rte, ftz, mask in (
                    ("none", False, False, None),
                    ("rte", True, False, None),
                    ("ftz", False, True, None),
                    ("both", True, True, None),
                    ("fc2", False, False, 0x7000c),
                    ("all", True, True, 0x7000c),
                ):
                    pair(f"{suffix}_{name}", MODELS[2], uv=True,
                         depth=suffix == "depth", rte=rte, ftz=ftz, mask=mask)
        source = Path(__file__).with_suffix(".cpp")
        if hal:
            hal_dispatch(source, tmp)
        flags = ["-DVK_NO_PROTOTYPES", "-ldl"] if hal else ["-lvulkan"]
        subprocess.run([cc, "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror",
                        "-Wno-missing-field-initializers", "-nostdlib++", "-I", tmp,
                        source, *flags, "-o", out], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hal", action="store_true", help="use the local Android Vulkan HAL")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    build(args.out, args.hal)
