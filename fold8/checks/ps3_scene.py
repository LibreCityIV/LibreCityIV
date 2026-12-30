"""Build the isolated PS1232 comparison outside Git, including private shader data.

python3 -B fold8/checks/ps3_scene.py OUT --dxvk DXVK --nv8 NV8
ANDROID_NDK_HOME points at NDK r28c. --host builds for a local Vulkan ICD.
--jni builds libfoldscene.so for one guarded Lab3 call after runDriverInit().
--mesh replaces the four High controls with the indexed locality experiment.
Smoke retains the original geometry. Use ps3_scene_report.py --mesh for High.
Only the standalone Android executable uses the private HAL launcher.
Never publish the binary.
"""
import argparse
import hashlib
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile

import fragcoord
from gpu_shader_index import directory


HERE = Path(__file__).resolve().parent
FX = "0e6f65e7c78d022d669d38df75d84559818649712bee558de6b0773b05befd6b"
VS = b"""#version 450
layout(push_constant) uniform Layer { float depth; float phase; };
layout(location=1) out vec4 uv;
layout(location=2) out vec4 normal;
layout(location=5) out vec4 tangent;
layout(location=6) out vec4 binormal;
layout(location=9) centroid out vec4 color;
void main() {
    vec2 p = vec2(gl_VertexIndex==1 ? 2 : 0, gl_VertexIndex==2 ? 2 : 0);
#ifdef MESH
    float z=depth, t=phase;
    // Indices 0..2 are reserved for the smoke and fade controls.
    if (gl_VertexIndex>=3) {
        int i=gl_VertexIndex-3, cell=i/4;
        bool behind=cell>=102*70;
        ivec2 tile=ivec2(cell%102, (cell/102)%70);
        p=vec2(tile+ivec2(i&1,(i>>1)&1))/vec2(102,70);
        z=behind ? 0.75 : ((tile.x+tile.y)&1)==0 ? 0.25 : 0.5;
        t=behind ? 0.25 : z*0.25;
    }
    gl_Position=vec4(2.0*p-1.0,z,1.0);
    uv=vec4(p*vec2(4,3)+t,0,1);
#else
    gl_Position=vec4(2.0*p-1.0,depth,1.0);
    uv=vec4(p*vec2(4,3)+phase,0,1);
#endif
    normal=vec4(0,0,1,0);
    tangent=vec4(1,0,0,0);
    binormal=vec4(0,1,0,0);
#ifdef MESH
    color=vec4(0.25+t,0.5,0.75,1.0);
#else
    color=vec4(0.25+phase,0.5,0.75,1.0);
#endif
}
"""


def pinned(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"source mismatch in {path.name}")
    return data.decode()


def converter(dxvk, tmp):
    """Reuse the pinned conversion and legacy input passes in a private host tool."""
    src = dxvk / "subprojects/dxbc-spirv"
    d3d9 = dxvk / "src/d3d9"
    pinned(src/"sm3/sm3_converter.cpp", "992a65fc2b3fec2505c469ece4ec43e0945ae57cc6d531d77a6a2c8917ffcacf")
    content = pinned(d3d9/"d3d9_shader.cpp", "2a09d5fa7e8cca8e2ca45dac03afc370b983113edf994f70260cdab74011ba03")
    content = content[:content.index("  class D3D9ShaderConverter :")]
    # The scene fixes ALPHAREF=0. Remove its sole byte load from DXVK's
    # virtual push-data block, which the standalone resource mapper cannot use.
    start = content.index("            auto alphaRef = m_builder.addBefore")
    end = content.index("resultOp.addOperand(alphaRef);", start) + len("resultOp.addOperand(alphaRef);")
    content = content[:start] + "            resultOp.addOperand(m_builder.makeConstant(0u));" + content[end:]
    (tmp/"legacy.h").write_text(content + "\n}\n")
    tool = pinned(src/"tools/dxbc_compiler.cpp", "6d83d53f3f278c44d8438ba3f6b0f765ae2060f88f5dd3395704861f9ca9b6dd")
    tool = '#include "legacy.h"\n' + tool
    tool = tool.replace("sm3Options.includeDebugNames = !options.noDebug;", """
      sm3Options.includeDebugNames=true;
      sm3Options.name="fs.ps1232";
      sm3Options.fastFloatEmulation=true;
    """)
    convert = "status = converter.convertShader(builder);"
    tool = tool.replace(convert, convert + """
      dxvk::D3D9ShaderOptions opts{};
      dxvk::D3D9ShaderAnalysis analysis(reader,false);
      dxvk::D3D9ShaderLowerLegacyInputPass pass(builder,opts,analysis);
      pass.run();
    """, 1)
    tool = tool[:tool.index("    pass.lowerSampleCount")] + """
    pass.resolveUnwrittenPsOutputs();
  }
  """ + tool[tool.index("spirv::BasicResourceMapping"):]
    # Use portable FP modes on both ICDs. Neither changes between A and B.
    tool = tool[:tool.index("  spirvOptions.supportedRoundModesF16")] + tool[tool.index("  /* Generate actual SPIR-V binary */"):]
    tool = tool.replace("ir::legalizeIr(builder, compileOptions);", """
    compileOptions.arithmeticOptions.lowerDot=true;
    compileOptions.arithmeticOptions.lowerMsad=true;
    compileOptions.arithmeticOptions.lowerUdiv=true;
    compileOptions.resourceOptions.structuredCbv=true;
    compileOptions.resourceOptions.structuredSrvUav=true;
    compileOptions.derivativeOptions.hoistNontrivialDerivativeOps=true;
    compileOptions.derivativeOptions.hoistDescriptorLoads=true;
    compileOptions.scalarizeOptions.subDwordVectors=true;
    ir::legalizeIr(builder, compileOptions);""")
    (tmp/"convert.cpp").write_text(tool + "\nvoid dxvk::Logger::err(const std::string&){ std::abort(); }\n")
    inc = dxvk/"include"
    include = [d3d9, inc/"native/windows", inc/"native/directx", inc, inc/"vulkan/include",
               src, inc/"spirv/include", src/"tools"]
    files = [src/f for f in re.findall(r"'([a-z0-9_/]+\.cpp)'", (src/"meson.build").read_text())]
    files += [tmp/"convert.cpp", d3d9/"d3d9_shader_analysis.cpp", d3d9/"d3d9_constant_copy.cpp"]
    exe = tmp/"converter"
    subprocess.run(["clang++", "-std=c++20", "-O0", "-Wno-deprecated-declarations", "-Wl,-dead_strip",
                    "-DDXBC_SPV_ENABLE_SM3", "-DDXBC_SPV_ENABLE_SM5", "-DDXBC_SPV_ENABLE_SPIRV",
                    *["-I"+str(p) for p in include], *files, "-o", exe], cwd=tmp, check=True)
    return exe


def candidate(data):
    """Match both branch shapes and change exactly the material demote."""
    if len(data) % 4:
        raise ValueError("truncated SPIR-V")
    words = struct.unpack(f"<{len(data)//4}I", data)
    if len(words) < 5 or words[0] != 0x07230203:
        raise ValueError("invalid SPIR-V")
    offsets, guards, recent = [], [], []
    i = 5
    while i < len(words):
        length, op = words[i] >> 16, words[i] & 65535
        if not length or i+length > len(words):
            raise ValueError("bad instruction")
        if op == 5380:
            if len(recent) < 4:
                raise ValueError("missing demote guard")
            c, merge, br, label = recent[-4:]
            if not (length == 1 and merge-c >= 4 and br-merge == 3 and label-br >= 4 and i-label == 2
                    and [words[j] & 65535 for j in (merge, br, label)] == [247, 250, 248]
                    and words[br+1:br+4] == (words[c+2], words[label+1], words[merge+1])):
                raise ValueError("unknown demote guard")
            guards.append(words[c] & 65535)
            offsets.append(i)
        recent.append(i)
        i += length
    if guards != [190, 168]:
        raise ValueError("expected material then API demote")
    result = bytearray(data)
    struct.pack_into("<I", result, offsets[0]*4, 0x10000)
    return bytes(result)


def build(out, dxvk, nv8, host=False, jni=False, mesh=False):
    if jni and (host or out.name != "libfoldscene.so"):
        raise ValueError("JNI requires an Android libfoldscene.so output")
    if out.resolve().is_relative_to(HERE.parents[1]) or out.exists() or out.is_symlink():
        raise ValueError("use a new private output path outside Git")
    ndk = Path(os.environ["ANDROID_NDK_HOME"])
    tools = ndk/"shader-tools/darwin-x86_64"
    data = (nv8/"gta_normal_spec.fxc").read_bytes()
    ps, = [rec for rec in directory(data) if rec.stage == "ps" and rec.slot == 3]
    code = data[ps.offset:ps.offset+ps.size]
    if len(code) != 1232 or hashlib.sha256(code).hexdigest() != FX:
        raise ValueError("unknown PS1232")
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        exe = converter(dxvk.resolve(), tmp)
        (tmp/"shader").write_bytes(code)
        subprocess.run([exe, "--spv", tmp/"fs.spv", tmp/"shader"], check=True, stdout=subprocess.DEVNULL)
        fs = (tmp/"fs.spv").read_bytes()
        vs = subprocess.check_output([tools/"glslc", "--target-env=vulkan1.3", "-O",
                                      *(["-DMESH"] if mesh else []),
                                      "-fshader-stage=vert", "-", "-o", "-"], input=VS)
        text = subprocess.check_output([tools/"spirv-dis", tmp/"fs.spv"], text=True)
        if (re.findall(r" Binding (\d+)", text) != list("0123456") or "PushConstant" in text
                or text.count("OpImageSample") != 6 or "OpDecorate %commonState SpecId 0" not in text
                or re.findall(r'OpMemberName %c_buf \d+ "c(\d+)_', text) != ["39","52","66","72","73","74"]):
            raise ValueError("unexpected PS1232 interface")
        with (tmp/"scene_shaders.h").open("w") as header:
            for name, blob in (("vs", vs), ("original", fs), ("opaque", candidate(fs))):
                subprocess.run([tools/"spirv-val", "--target-env", "vulkan1.3", "-"], input=blob, check=True)
                words = ",".join(str(w[0]) for w in struct.iter_unpack("<I", blob))
                print(f"static const uint32_t {name}[] = {{{words}}};", file=header)
                print(name, len(blob), hashlib.sha256(blob).hexdigest())
        source = HERE/"ps3_scene.cpp"
        fragcoord.hal_dispatch(source, tmp, printer="sceneLog")
        cc = ndk/"toolchains/llvm/prebuilt/darwin-x86_64/bin/aarch64-linux-android29-clang++"
        flags = ["-DHOST_ICD", "-I", dxvk/"include/vulkan/include"] if host else []
        if mesh:
            flags.append("-DFOLD_SCENE_MESH")
        if jni:
            exports = tmp/"exports.map"
            exports.write_text("{ global: Java_com_gta4recomp_FoldScene_run; local: *; };\n")
            flags += ["-DFOLD_SCENE_JNI", "-shared", "-fPIC", "-fvisibility=hidden",
                      "-static-libstdc++", "-llog", "-Wl,-soname,libfoldscene.so",
                      "-Wl,-z,max-page-size=16384,-z,relro,-z,now,-z,defs,--exclude-libs,ALL,-s",
                      f"-Wl,--version-script={exports}"]
        else:
            flags.append("-nostdlib++")
        subprocess.run(["clang++" if host else cc, "-std=c++17", "-Wall", "-Wextra", "-Werror",
                        "-Wno-missing-field-initializers", "-O2", "-I", tmp,
                        *flags, "-DVK_NO_PROTOTYPES", source, "-ldl", "-o", out], check=True)
        out.chmod(0o700)
        print("binary", hashlib.sha256(out.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--dxvk", type=Path, required=True)
    parser.add_argument("--nv8", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--host", action="store_true")
    mode.add_argument("--jni", action="store_true")
    parser.add_argument("--mesh", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    build(args.out, args.dxvk, args.nv8, args.host, args.jni, args.mesh)
