"""Exercise the actual patched draw wrappers with a fake driver on macOS."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def method(source, name):
    start = source.index(name + "(")
    end = source.index("{", start)
    braces = 0
    for pos in range(end, len(source)):
        braces += int(source[pos] == "{") - int(source[pos] == "}")
        if not braces:
            return source[start:pos+1]
    raise ValueError(f"Unclosed {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path, help="Patched diagnostic DXVK source")
    tree = parser.parse_args().tree.resolve()
    d = (tree / "src/d3d9/d3d9_device.cpp").read_text()
    h = (tree / "src/dxvk/dxvk_cmdlist.h").read_text()
    ctx = (tree / "src/dxvk/dxvk_context.cpp").read_text()
    for file in ("vk_draw.h", "vk_draw.inc"):
        assert (tree / "src/dxvk" / file).read_bytes() == (HERE / file).read_bytes()
    with tempfile.TemporaryDirectory(prefix="fold8-vk-") as work:
        tmp = Path(work)
        locals_ = [line for line in d.splitlines() if line.startswith("static thread_local uint32_t foldFrame")]
        (tmp / "marker.inc").write_text("\n".join([*locals_, method(d, "void fold8_dxvk_marker")]))
        (tmp / "device.inc").write_text("\n".join(
            method(d, "HRESULT STDMETHODCALLTYPE D3D9DeviceEx::" + name)
            for name in ("DrawPrimitive", "DrawIndexedPrimitive")))
        (tmp / "commands.inc").write_text("\n".join(
            method(h, "void cmd" + name)
            for name in ("Draw", "DrawIndexed", "BeginRendering", "EndRendering",
                         "BindPipeline", "SetDepthTest", "SetDepthWrite", "SetDepthCompareOp")))
        generic = method(ctx, "DxvkContext::drawGeneric")
        (tmp / "draw.inc").write_text(generic[generic.index("if (count == 1u)"):
                                             generic.index("m_cmd->addStatCtr")] + "}")
        subprocess.run(["xcrun", "clang++", "-std=c++20", "-O1", "-fsanitize=address,undefined",
                        "-fno-sanitize-recover=all", "-I", tree / "include/vulkan/include", "-I", tmp,
                        HERE / "vk_draw_probe.cpp", "-o", tmp / "probe"], check=True, cwd=tmp)
        subprocess.run([tmp / "probe"], check=True, cwd=tmp, timeout=10,
                       env={**os.environ, "GTA4_FOLD_VK_DIR": work})
        assert list(tmp.glob("*.vk")) == [tmp / "21.vk"]
        rows = [json.loads(line) for line in (tmp / "21.vk").read_text().splitlines()]
        assert [r["ordinal"] for r in rows] == [17, 17, 17, 18]
        assert [r["depthCompare"] for r in rows] == [3, 0, 3, 4]
        assert all(r["frame"] == 21 and r["vkCmdBindPipeline"] and r["vkCmdBeginRendering"] and
                   r["extent"] == [1200, 800] and r["rt0"] and r["ds"] and r["depthTest"] for r in rows)
        assert all(r["op"] == "vkCmdDraw" and r["count"] == 6 and r["first"] == 4 and
                   r["cb"] != r["primary"] and r["vkCmdExecuteCommands"] and r["fs"] == 12 and
                   r["dynamicMask"] == 7 and not r["depthWrite"] and r["fragmentLibrary"] and
                   0 < r["seq"]["vkCmdSetDepthCompareOp"] < r["seq"]["draw"] for r in rows[:3])
        r = rows[-1]
        assert r["op"] == "vkCmdDrawIndexed" and r["cb"] == r["primary"] and r["count"] == 9
        assert r["vertexOffset"] == -3 and r["first"] == 7 and r["instances"] == 2
        assert not r["dynamicMask"] and r["depthWrite"] and r["vs"] == 13
        print("PASS deferred draw A/B/A, secondary pass, indexed static depth and helper exclusion")


if __name__ == "__main__":
    main()
