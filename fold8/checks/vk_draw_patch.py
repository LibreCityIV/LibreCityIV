"""Instrument only the pinned, Android-patched DXVK 19ed75f diagnostic tree."""
from pathlib import Path
import argparse
import hashlib

HERE = Path(__file__).resolve().parent
PINS = {
    # The Android platform/texture budget and window API patches run first.
    "d3d9/d3d9_device.cpp": "85fd8c466edac19cd83ed179ad29df0468989d7e9daed84fe8e12245552ae87c",
    "d3d9/d3d9.sym": "bbda501097f1f56d9535e60fbbf364b325d37d82aee1044983a9aeade54039e0",
    "dxvk/dxvk_cmdlist.h": "1a2afa95bed5727834f74ae038462401e0de2afb184fb65f15635cb6360c93b4",
    "dxvk/dxvk_cmdlist.cpp": "447db16701d4f837e08a572d66b35258267f08fa845d5d69f755969d77ca2e81",
    "dxvk/dxvk_context.cpp": "6b2894669edb672372a6871b44e89366d1ea35a8f251529cfc9bcaa0100de7e3",
    "dxvk/dxvk_graphics.cpp": "472ff9f37903b75cb9cdcc255a82c5294da206f76ad68fd73e51e1e3ddb42429",
    "dxvk/dxvk_shader.cpp": "fd1b24e9ff0b8c73717e57c332983e28d4e3896c8c84987d421cbabed45857b4",
}


def insert(src, anchor, text, *, before=False, count=1):
    if src.count(anchor) != count:
        raise SystemExit(f"Unexpected match count for {anchor!r}")
    return src.replace(anchor, text+anchor if before else anchor+text)


def after_call(src, name, text, *, count=1):
    parts = src.split(name + "(")
    if len(parts) != count+1:
        raise SystemExit(f"Unexpected match count for {name}")
    for i, part in enumerate(parts[1:], 1):
        end = part.index(";")+1
        parts[i] = part[:end]+"\n"+text+part[end:]
    return (name + "(").join(parts)


def cmdlist(s):
    s = insert(s, "namespace dxvk {", '#include "vk_draw.h"\n\n', before=True)
    s = insert(s, "DxvkCommandSubmissionInfo m_cmd;", "\n    fold_vk::Recorder m_fold;")
    for name, body in {
        "BeginRendering": "if (cmdBuffer == DxvkCmdBuffer::ExecBuffer) m_fold.begin(*pRenderingInfo);",
        "EndRendering": "if (cmdBuffer == DxvkCmdBuffer::ExecBuffer) m_fold.pass = {};",
        "BindPipeline": """if (cmdBuffer == DxvkCmdBuffer::ExecBuffer && pipelineBindPoint == VK_PIPELINE_BIND_POINT_GRAPHICS) {
        m_fold.pipeline = pipeline;
        m_fold.bind = ++m_fold.seq;
      }""",
        "SetDepthTestEnable": "m_fold.dyn.test = int(depthTestEnable); m_fold.test = ++m_fold.seq;",
        "SetDepthWriteEnable": "m_fold.dyn.write = int(depthWriteEnable); m_fold.write = ++m_fold.seq;",
        "SetDepthCompareOp": "m_fold.dyn.compare = int(depthCompareOp); m_fold.compare = ++m_fold.seq;",
        "Draw": "if (fold_vk::armed) m_fold.draw(getCmdBuffer(), m_execBuffer, false, vertexCount, instanceCount, firstVertex, 0, firstInstance);",
        "DrawIndexed": "if (fold_vk::armed) m_fold.draw(getCmdBuffer(), m_execBuffer, true, indexCount, instanceCount, firstIndex, vertexOffset, firstInstance);",
    }.items():
        s = after_call(s, "m_vkd->vkCmd"+name, "      "+body)
    return s


def command_cpp(s):
    s = insert(s, "namespace dxvk {", '#include "vk_draw.inc"\n\n', before=True)
    s = insert(s, "= allocateCommandBuffer(DxvkCmdBuffer::ExecBuffer);", "\n    m_fold.reset();", count=2)
    s = insert(s, "m_execBuffer = std::exchange(", "m_fold.reset();\n    ", before=True)
    return after_call(s, "m_vkd->vkCmdExecuteCommands", "    m_fold.execute(primary, count, commandBuffers);")


def device(s):
    s = insert(s, "namespace dxvk {", '''#include "../dxvk/vk_draw.h"
extern "C" __attribute__((visibility("default")))
void fold8_dxvk_marker(uint32_t frame, uint32_t ordinal) {
  fold_vk::next = {frame, ordinal, 0};
}
''', before=True)
    s = insert(s, "namespace dxvk {", '''#include <cstdio>
#include <cstdlib>
static thread_local uint32_t foldFrame, foldDraw;
''', before=True)
    s = insert(s, "PrepareDraw(PrimitiveType, !dynamicSysmemVBOs, false);",
               "foldFrame = foldTag.frame; foldDraw = foldTag.ordinal;\n    ", before=True)
    s = insert(s, "PrepareDraw(PrimitiveType, !dynamicSysmemVBOs, false);", "\n    foldFrame = 0;")
    start = s.index("void D3D9DeviceEx::UpdateShaderConstants()")
    pos = s.index("layout->copyConstantData(copyArgs);", start) + len("layout->copyConstantData(copyArgs);")
    s = s[:pos] + '''
      if (foldFrame && ShaderType == D3D9ShaderType::PixelShader) {
        const auto& ranges = layout->getLayout(D3D9ConstantType::Float);
        for (uint32_t i = 0; i < ranges.getRangeCount(); ++i) {
          const auto& r = ranges.getRange(i);
          if (r.srcIndex <= 66 && r.srcIndex + r.count > 66 && !r.isShaderDefined) {
            uint32_t offset = (r.dstIndex + 66 - r.srcIndex) * 16;
            if (offset+16 <= copyArgs.floatBufferSize) {
              float f[4];
              std::memcpy(f, static_cast<char*>(copyArgs.floatBuffer)+offset, 16);
              std::fprintf(stderr, "[FoldCB] frame=%u draw=%u c66 offset=%u size=%u values=%.9g,%.9g,%.9g,%.9g\\n",
                  foldFrame, foldDraw, offset, unsigned(copyArgs.floatBufferSize), f[0], f[1], f[2], f[3]);
            }
          }
        }
      }''' + s[pos:]
    for k, name in enumerate(("DrawPrimitive", "DrawIndexedPrimitive", "DrawPrimitiveUP", "DrawIndexedPrimitiveUP"), 1):
        start = s.index("D3D9DeviceEx::"+name+"(")
        end = s.index("\n  }", start)
        method = s[start:end]
        method = insert(method, "LockDevice();", f"\n    auto foldTag = fold_vk::take({k});")
        if k <= 2:
            typ = "Draw" if k == 1 else "DrawIndexed"
            method = insert(method, "m_csDataType ==", "!foldTag.frame && ", before=True)
            method = insert(method, f"D3D9CmdType::{typ}, 1u,", "foldTag.frame ? D3D9CmdType::None : ", before=True)
            method = insert(method, "[this", ", foldTag")
        else:
            method = insert(method, "EmitCs([this,", " foldTag,")
        draw = "ctx->drawIndexed(" if k % 2 == 0 else "ctx->draw("
        method = insert(method, draw, "fold_vk::Scope foldScope(foldTag);\n      ", before=True)
        s = s[:start]+method+s[end:]
    return s


def graphics(s):
    s = insert(s, "namespace dxvk {", '#include "vk_draw.h"\n\n', before=True)
    s = insert(s, "namespace dxvk {", '#include <cstdio>\n#include <cstdlib>\n', before=True)
    call = "shader.getCode(m_layout.getBindingMap(DxvkPipelineLayoutType::Merged), &linkage);"
    if s.count("return " + call) != 1:
        raise SystemExit("Unexpected graphics shader linkage")
    s = s.replace("return " + call, "auto code = " + call + '''
    if (const char* dir = std::getenv("GTA4_FOLD_Z_DIR")) {
      for (const auto& inst : code) {
        if (inst.opCode() != spv::OpExecutionMode || inst.arg(2) != spv::ExecutionModeDepthReplacing)
          continue;
        char path[512];
        std::snprintf(path, sizeof(path), "%s/%u.spv", dir, unsigned(shader.getCookie()));
        if (auto* f = std::fopen(path, "wbx")) {
          std::fwrite(code.data(), 1, code.size(), f);
          std::fclose(f);
        }
        break;
      }
    }
    return code;''')
    for name, lib in (("::createBasePipeline(", ", libraries.size() > 2 ? libraries[2] : VK_NULL_HANDLE"),
                      ("::createOptimizedPipeline(", "")):
        start = s.index(name)
        end = s.index("\n  }", start)
        method = after_call(s[start:end], "vk->vkCreateGraphicsPipelines",
                            "    if (vr == VK_SUCCESS) fold_vk::created(pipeline, info, "
                            "DxvkShader::getCookie(m_shaders.vs), DxvkShader::getCookie(m_shaders.fs)"+lib+");")
        s = s[:start]+method+s[end:]
    return insert(s, "vk->vkDestroyPipeline(vk->device(), pipeline,", "fold_vk::destroyed(pipeline);\n    ", before=True)


def shader(s):
    s = insert(s, "namespace dxvk {", '#include "vk_draw.h"\n\n', before=True)
    start = s.index("::compileFragmentShaderPipeline(")
    part = after_call(s[start:], "vk->vkCreateGraphicsPipelines",
                      "    if (vr == VK_SUCCESS) fold_vk::created(pipeline, info, 0, 0);")
    return s[:start]+part


def context(s):
    start = s.index("DxvkContext::drawGeneric(")
    end = s.index("\n  }", start)
    body = insert(s[start:end], "if (count == 1u) {", "\n        fold_vk::Gate foldGate;")
    return s[:start]+body+s[end:]


def vector(src):
    # Compare legal SPIR-V forms of the same builtin access on the same driver.
    src = insert(src, "#include <algorithm>", "\n#include <cstdlib>")
    start = src.index("void SpirvBuilder::emitLoadVariable(")
    end = src.index("  /* Load regular variable */",start)
    function = insert(src[start:end], "switch (builtIn) {", '''
        case ir::BuiltIn::ePosition: {
          if (m_stage == ir::ShaderStage::ePixel && std::getenv("GTA4_FOLD_VECTOR")) {
            const auto& address = m_builder.getOpForOperand(op, 1u);
            if (address && address.isConstant() && address.getOperandCount() == 1u
                && uint32_t(address.getOperand(0u)) < 4u) {
              const auto id = allocId();
              pushOp(m_code, spv::OpLoad, getIdForType(inputDcl.getType()), id, getIdForDef(inputDcl.getDef()));
              pushOp(m_code, spv::OpCompositeExtract, typeId, getIdForDef(op.getDef()), id,
                     uint32_t(address.getOperand(0u)));
              return;
            }
          }
          break;
        }''')
    return src[:start]+function+src[end:]


def float_mode(src):
    src = insert(src, "namespace dxvk {", "#include <cstdlib>\n", before=True)
    # Keep RTE, floatControls2 and all non-FP32 modes identical to the control.
    src = insert(src, "if (m_info.options.spirv.test(DxvkShaderSpirvFlag::SupportsDenormFlush32)",
                 ' && !std::getenv("GTA4_FOLD_NO_FTZ32")')
    return insert(src, "options.floatControls2 = ", '!std::getenv("GTA4_FOLD_NO_FC2") && ')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path, help="fresh diagnostic DXVK source directory outside the clone")
    root = parser.parse_args().tree.resolve() / "src"
    if root.is_relative_to(HERE.parents[1]):
        parser.error("Choose a diagnostic tree outside the clone")
    output = {}
    for path, patch in zip(PINS, (device, lambda s: insert(s, "global:", "\n    fold8_dxvk_marker;"),
                                 cmdlist, command_cpp, context, graphics, shader)):
        src = root / path
        raw = src.read_bytes()
        if hashlib.sha256(raw).hexdigest() != PINS[path]:
            parser.error(f"Expected clean pinned DXVK input at {src}")
        output[src] = patch(raw.decode())
    ir = root / "dxvk/dxvk_shader_ir.cpp"
    raw = ir.read_bytes()
    if hashlib.sha256(raw).hexdigest() != "e9fadd8f7276c929077fc4bc168c68a85f905e8b41d8d5ae0eb1809fefdc5a4c":
        parser.error("Expected pinned shader converter")
    output[ir] = float_mode(raw.decode())
    builder = root.parent / "subprojects/dxbc-spirv/spirv/spirv_builder.cpp"
    raw = builder.read_bytes()
    if hashlib.sha256(raw).hexdigest() != "998d8c6231d39768563901145eaeee0de76e940a7a80dcfd103b48c0f3b6740f":
        parser.error("Expected pinned dxbc-spirv input")
    output[builder] = vector(raw.decode())
    for name in ("vk_draw.h", "vk_draw.inc"):
        output[root / "dxvk" / name] = (HERE / name).read_text()
    for path, contents in output.items():
        path.write_text(contents)


if __name__ == "__main__":
    main()
