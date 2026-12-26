"""Generate an optional diagnostic diff or compile it privately. Never edit the game tree."""
import argparse
import difflib
from pathlib import Path
import subprocess
import tempfile

import frame_diff
import phase_inputs

HERE = Path(__file__).resolve().parent
BRIDGE = Path("runtime/d3d9_bridge")


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"review diagnostic anchor: {old.strip()}")
    return text.replace(old, new)


def sources(root, stream=False):
    cpp = (root / BRIDGE / "dxvk_backend.cpp").read_text()
    draw = (root / BRIDGE / "fold8_draw.h").read_text()
    if "phase_trace.h" in cpp or "phase::finish" in draw:
        raise ValueError("use an uninstrumented tree")
    cpp = replace(cpp, '#include "fold8_draw.h"', '#include "phase_trace.h"\n#include "fold8_draw.h"')
    anchor = "                    std::memcpy(dst + (sp.offset - lock_off), GTA4_PTR(sp.staging_va), sp.size);"
    cpp = replace(cpp, anchor, anchor + """
#ifdef GTA4_FOLD8_CE
                    if (fold_trace::active()) {
                        const bool single = n == 1 && s.kind == GTA4_D3D9_KIND_VBUFFER &&
                                            lock_flags == D3DLOCK_NOOVERWRITE;
                        fold_trace::phase::stage(fold_trace::id(u), lock_off, lock_sz,
                                                 single ? GTA4_PTR(sp.staging_va) : nullptr);
                    }
#endif""")
    anchor = "        const uint32_t layout = check(dev->GetVertexDeclaration(&decl)) ? consume(decl) : 0;"
    draw = replace(draw, anchor, """        phase::constants(dev, v);
        const bool gotDecl = check(dev->GetVertexDeclaration(&decl));
        phase::finish(gotDecl ? decl : nullptr, v, p);
        const uint32_t layout = gotDecl ? consume(decl) : 0;""")
    header = (HERE / "phase_trace.h").read_text()
    files = {}
    if stream:
        files["phase_stream.h"] = (HERE / "phase_stream.h").read_text()
        cpp = replace(cpp, '#include "fold8_draw.h"', '#include "fold8_draw.h"\n#include "phase_stream.h"')
        cpp = replace(cpp, "    fold_trace::writer.start(files);",
                      "    fold_trace::writer.start(files);\n    fold_trace::phase::open_stream();")
        cpp = replace(cpp, "    fold_trace::writer.close();",
                      "    fold_trace::phase::close_stream();\n    fold_trace::writer.close();")
        cpp = replace(cpp, "                    if (fold_trace::active()) {\n                        const bool single",
                      "                    if (fold_trace::active() || fold_trace::phase::immediate) {\n                        const bool single")
        header = replace(header, "inline thread_local Pending pending;",
                         "inline thread_local Pending pending;\ninline thread_local bool immediate = false;")
        header = replace(header, "if (!active() || !src", "if ((!active() && !immediate) || !src")
        fn = "uint32_t gta4_dxvk_dev_draw_primitive(uint32_t dev_va, uint32_t prim_type, uint32_t start_vertex, uint32_t prim_count) {"
        line = "    if (HRESULT hr = flush_pending_dynamic_buffers(); FAILED(hr)) return hr_u32(hr);"
        cpp = replace(cpp, fn+"\n"+line, fn+"""
#ifdef GTA4_FOLD8_CE
    const bool sample = fold_trace::phase::streaming.load() && !fold_trace::active() &&
        prim_type == 4 && start_vertex == 0 && prim_count > 0 && prim_count <= 170 && !(prim_count % 2);
    if (sample) fold_trace::phase::pending.count = 0;
    fold_trace::phase::immediate = sample;
    const HRESULT flush = flush_pending_dynamic_buffers();
    fold_trace::phase::immediate = false;
    if (FAILED(flush)) return hr_u32(flush);
#else
""" + line + """
#endif""")
        anchor = "    const HRESULT hr = dev->DrawPrimitive(type, start_vertex, prim_count);"
        cpp = replace(cpp, anchor, anchor + """
#ifdef GTA4_FOLD8_CE
    if (sample && SUCCEEDED(hr)) fold_trace::phase::observe(dev, prim_count*3);
#endif""")
    return {**files, "dxvk_backend.cpp": cpp, "fold8_draw.h": draw, "phase_trace.h": header}


def patch(root, files):
    for name, text in files.items():
        path = BRIDGE / name
        old = [] if name in ("phase_trace.h", "phase_stream.h") else (root / path).read_text().splitlines(True)
        print(f"diff --git a/{path} b/{path}")
        if not old:
            print("new file mode 100644")
        print("".join(difflib.unified_diff(old, text.splitlines(True),
                    fromfile=f"a/{path}" if old else "/dev/null", tofile=f"b/{path}")), end="")


def check(root, files, deps, ndk, tmp):
    for name, text in files.items():
        (tmp / name).write_text(text)
    bridge = root / BRIDGE
    flags = ["-std=c++20", "-O1", "-fvisibility=hidden", "-DGTA4_ENABLE_DXVK_NATIVE=1",
             "-DGTA4_FOLD8_CE=1", *(f"-I{p}" for p in (tmp, bridge, bridge / "sal_compat",
             bridge.parent / "core", deps / "sdl2/include", deps / "dxvk/include/dxvk"))]
    if ndk:
        cc = ndk / "toolchains/llvm/prebuilt/darwin-x86_64/bin/aarch64-linux-android28-clang++"
        subprocess.run([cc, *flags, "-c", tmp / "dxvk_backend.cpp", "-o", tmp / "backend.o"], check=True)
        print("PASS: NDK ARM64 backend object", flush=True)

    # Reuse the dynamic buffer/COM test in a disposable translation unit.
    test = (HERE / "dxvk_lifetime.cpp").read_text()
    test = replace(test, "uint8_t bytes[64]{};", "uint8_t bytes[648]{};")
    test = replace(test, "int main() {", (HERE / "phase_probe.inc").read_text() + "\nint main() {")
    test = replace(test, "    check_dynamic_buffers();", "    check_dynamic_buffers();\n    phase_probe();")
    (tmp / "probe.cpp").write_text(test)
    binary = tmp / "probe"
    subprocess.run(["xcrun", "clang++", *flags, "-fsanitize=address,undefined",
                    "-fno-sanitize-recover=all", "-Wl,-dead_strip", tmp / "probe.cpp", "-o", binary],
                   check=True)
    subprocess.run([binary], check=True, cwd=tmp, timeout=30)
    events = frame_diff.read(tmp / "7.bin")
    rows = phase_inputs.audit(events)
    record, = (e for e in events if e.op == "sprite.regs")
    import struct
    if record.hr or record.args[0] != 1 or struct.unpack("<14f", struct.pack("<14I", *record.args[1:])) != (
            *range(64, 76), 4, 0):
        raise ValueError("unexpected sprite scalar values")
    if (len(rows) != 1 or rows[0]["status"] != "sampled" or rows[0]["different_uv"] != 6
            or [s["weight"] for s in rows[0]["samples"]] != [0.25] * 6):
        raise ValueError("unexpected phase readback")
    print("PASS: guest upload -> FoldInputs -> six synthetic samples, weight 0.25")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=HERE.parents[1], help="source tree to read")
    p.add_argument("--stream", action="store_true", help="optional fold-phase marker for uncaptured frames")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--patch", action="store_true", help="print a diff for a dedicated diagnostic clone")
    group.add_argument("--deps", type=Path, help="android_deps.sh output/deps for local tests")
    p.add_argument("--ndk", type=Path, help="also cross-compile the instrumented backend for ARM64")
    args = p.parse_args()
    try:
        root = args.root.resolve()
        files = sources(root, args.stream)
        if args.patch:
            patch(root, files)
        else:
            with tempfile.TemporaryDirectory(prefix="fold8-phase-") as tmp:
                check(root, files, args.deps, args.ndk, Path(tmp))
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        p.error(str(error))
