"""Private box36 trial. Apply once to a disposable post-game DXVK tree."""
import argparse
import hashlib
from pathlib import Path
from textwrap import indent

HERE = Path(__file__).resolve().parent
BRIDGE = HERE.parents[1] / "runtime/d3d9_bridge"
PINS = {
    "d3d9_device.cpp": "01082c621d320c27081d58566c47944934693b88aad7a3871286a9f7bbe2015e",
    "d3d9_device.h": "47afdabe6b36276282b210ed918ea68601a57839985077220c69ea66d58db4e1",
    "d3d9_common_buffer.h": "6fe8ec87f131346eca0ac61c2675f620c9440a1219cc41a91a51a4bc527878df",
    "d3d9_shader.h": "8ca2abcb911e550022931f478b43b60424f9ff7884a750707f51a3fffe5abc45",
    "d3d9.sym": "574647dce87e293de15742d366b26902a8809d83a8eb489a5d900832234cb527",
    "d3d9_query.cpp": "f610264993b6f8993b06323835cc2918b37b451ebdd7c853f04ff9d72f29a572",
    "fold8_post.h": "19f54081a251ac28c5e5cacc5f50c9f7cfb3806101e522ecfe8b1585d27ce413",
    "../dxvk/dxvk_context.cpp": "6b2894669edb672372a6871b44e89366d1ea35a8f251529cfc9bcaa0100de7e3",
}


def once(s, key, new):
    if s.count(key) != 1:
        raise ValueError(f"{key!r} matches {s.count(key)} times")
    return s.replace(key, new)


def device(s):
    # One shared body, including errors, preparation, chunk accounting and batching.
    begin = s.index("  HRESULT STDMETHODCALLTYPE D3D9DeviceEx::DrawIndexedPrimitive(")
    end = s.index("    D3D9DeviceLock lock", begin)
    s = s[:end] + """    return FoldBoxIndexed(PrimitiveType, BaseVertexIndex, MinVertexIndex, NumVertices,
        StartIndex, PrimitiveCount, nullptr, false, nullptr);
  }

  static std::atomic<uint64_t> boxRemoved{0};
  extern "C" DLLEXPORT uint64_t fold8_box_removed_v1() {
    return boxRemoved.load(std::memory_order_relaxed);
  }
  extern "C" DLLEXPORT HRESULT fold8_box_v1(IDirect3DDevice9* device, UINT v, UINT t,
        IDirect3DQuery9* clock, UINT apply, fold_batch::box::Counts* stats) {
    return static_cast<D3D9DeviceEx*>(device)->FoldBoxIndexed(
        D3DPT_TRIANGLELIST, 0, 0, v, 0, t, clock, apply == 1, stats);
  }

  HRESULT D3D9DeviceEx::FoldBoxIndexed(D3DPRIMITIVETYPE PrimitiveType, INT BaseVertexIndex,
        UINT MinVertexIndex, UINT NumVertices, UINT StartIndex, UINT PrimitiveCount,
        IDirect3DQuery9* boxClock, bool boxApply, fold_batch::box::Counts* boxCounts) {
""" + s[end:]
    key = "    draw.vertexOffset = BaseVertexIndex;"
    s = once(s, key, key + "\n" + indent((HERE / "shadow_box.inc").read_text(), "    "))
    key = "      ctx->drawIndexed(drawCount, drawArgs);"
    s = once(s, key, """      const uint32_t kept = fold_batch::box::compact(drawArgs, drawCount);
      ctx->drawIndexed(kept, drawArgs);
      if (kept != drawCount) boxRemoved.fetch_add(drawCount-kept, std::memory_order_relaxed);""")
    # Pin the sole allowed query to the actual ShadowTimer disjoint object.
    for event, op in (("Begin", " = pQuery;"), ("End", " = nullptr;")):
        start = s.index(f"void D3D9DeviceEx::{event}(D3D9Query* pQuery)")
        i = s.index("    EmitCs(", start)
        s = s[:i] + "    if (pQuery->GetType() == D3DQUERYTYPE_TIMESTAMPDISJOINT) m_boxClock" + op + "\n" + s[i:]
    # A failed Lock never leaves an earlier proof alive. UnlockBuffer here
    # returns D3D_OK in all branches, including the draw-time upload path.
    start = s.index("HRESULT D3D9DeviceEx::LockBuffer(")
    i = s.index("    if (unlikely(ppbData", start)
    s = s[:i] + """    const bool boxFirst = pResource->fold8Box.begin() && !Flags && !OffsetToLock &&
        (!SizeToLock || SizeToLock == pResource->Desc()->Size) &&
        !(pResource->Desc()->Usage & D3DUSAGE_DYNAMIC) && !pResource->NeedsReadback() &&
        pResource->GetMapMode() == D3D9_COMMON_BUFFER_MAP_MODE_BUFFER;

""" + s[i:]
    key = "    pResource->IncrementLockCount();"
    s = once(s, key, key + "\n    pResource->fold8Box.written(boxFirst);")
    key = "    if (pResource->DecrementLockCount() != 0)"
    s = once(s, key, """    const auto& boxRange = pResource->DirtyRange();
    pResource->fold8Box.unlock(pResource->GetLockCount(), boxRange.min,
        boxRange.max, pResource->Desc()->Size);
""" + key)
    for stage, anchor, size, digest in (
        ("Vertex", 204, 448, "b360eaa9382ea3dfc5707c7cd8ff8f8c82d0630e4c513b67b9bedfd8244126d2"),
        ("Pixel", 136, 156, "7bc59fa6d48c5644652d7c013320d9116615a48fb746eb527638903657f971b8"),
    ):
        key = f"    if (bytecodeLength == {anchor}) {{"
        octets = ",".join(map(str, bytes.fromhex(digest)))
        s = once(s, key, f"""    if (bytecodeLength == {size}) {{
      static constexpr uint8_t expected[] = {{{octets}}};
      if (auto match = fold8Match.load())
        static_cast<D3D9{stage}Shader*>(*ppShader)->fold8Box = match(pFunction,bytecodeLength,expected) == 1;
    }}
""" + key)
    return s


def generations(change):
    # Separate entry point. The game's direct DIPs and the clocked v1
    # export never receive an audit pointer.
    code = change["d3d9_device.cpp"]
    key = "  HRESULT D3D9DeviceEx::FoldBoxIndexed("
    code = once(code, key, """  extern "C" DLLEXPORT HRESULT fold8_box_gen_v1(IDirect3DDevice9* device, UINT v, UINT t,
        fold_batch::box::Counts* stats, fold_batch::box::Audit* audit) {
    return static_cast<D3D9DeviceEx*>(device)->FoldBoxIndexed(
        D3DPT_TRIANGLELIST, 0, 0, v, 0, t, nullptr, true, stats, audit);
  }

""" + key)
    code = once(code, "Counts* boxCounts) {", "Counts* boxCounts, fold_batch::box::Audit* boxAudit) {")
    key = "    const bool boxFirst = "
    code = once(code, key, """    pResource->fold8Gen.begin(pResource->GetLockCount(), Flags, OffsetToLock, SizeToLock,
        pResource->Desc()->Size, pResource->Desc()->Usage & D3DUSAGE_DYNAMIC,
        pResource->NeedsReadback(), pResource->GetMapMode() == D3D9_COMMON_BUFFER_MAP_MODE_BUFFER);
""" + key)
    key = "    pResource->fold8Box.written(boxFirst);"
    code = once(code, key, key + "\n    pResource->fold8Gen.written();")
    key = "    const auto& boxRange = pResource->DirtyRange();"
    code = once(code, key, key + """
    pResource->fold8Gen.unlock(pResource->GetLockCount(), boxRange.min,
        boxRange.max, pResource->Desc()->Size);""")
    key = "    pResource->DirtyRange().Clear();"
    code = once(code, key, """    pResource->fold8Gen.flush(pResource->GetLockCount(), range.min, range.max,
        pResource->Desc()->Size, pResource->NeedsReadback(),
        pResource->GetMapMode() == D3D9_COMMON_BUFFER_MAP_MODE_BUFFER);
""" + key)
    change["d3d9_device.cpp"] = "#define FOLD_BOX_GEN_DRIVER 1\n" + code
    change["d3d9_device.h"] = once(change["d3d9_device.h"], "fold_batch::box::Counts*);",
                                 "fold_batch::box::Counts*, fold_batch::box::Audit* = nullptr);")
    h = once(change["d3d9_common_buffer.h"], '#include "fold8_shadow_box.h"', '#include "fold8_shadow_gen.h"')
    h = once(h, "    fold_batch::box::Cache fold8Box;", """    fold_batch::box::Cache fold8Box;
    fold_batch::box::Generation fold8Gen;""")
    change["d3d9_common_buffer.h"] = once(h, "if (state) fold8Box.begin();",
        "if (state) { fold8Box.begin(); fold8Gen.stop(fold_batch::box::Why::Readback); }")
    change["d3d9.sym"] = once(change["d3d9.sym"], "    fold8_box_v1;", "    fold8_box_v1;\n    fold8_box_gen_v1;")


def patch(root, audit=False):
    folder = root / "src/d3d9"
    original = {}
    for name, digest in PINS.items():
        data = (folder / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"expected unmodified 19ed75f + Android + --game in {name}")
        original[name] = data.decode()
    change = {}
    headers = ["fold8_shadow_box.h", "fold8_shadow_span.h"]
    if audit:
        headers.append("fold8_shadow_gen.h")
    for name in headers:
        if (folder / name).exists():
            raise ValueError(f"already exists: {name}")
        change[name] = (BRIDGE / name).read_text()
    change["d3d9_device.cpp"] = device(original["d3d9_device.cpp"])
    key = "    HRESULT STDMETHODCALLTYPE DrawIndexedPrimitive("
    h = once(original["d3d9_device.h"], key, """    HRESULT FoldBoxIndexed(D3DPRIMITIVETYPE, INT, UINT, UINT, UINT, UINT,
        IDirect3DQuery9*, bool, fold_batch::box::Counts*);

""" + key)
    key = "    uint32_t m_fold8Queries = 0;"
    change["d3d9_device.h"] = once(h, key, key + "\n    IDirect3DQuery9* m_boxClock = nullptr;")
    key = "    uint32_t fold8Fill = 0;"
    change["d3d9_shader.h"] = once(original["d3d9_shader.h"], key, key + "\n    bool fold8Box = false;")
    key = "    fold8_post_init_v1;"
    change["d3d9.sym"] = once(original["d3d9.sym"], key, key + "\n    fold8_box_v1;\n    fold8_box_removed_v1;")
    key = "    D3D9CommonBuffer("
    h = once(original["d3d9_common_buffer.h"], key, "    fold_batch::box::Cache fold8Box;\n\n" + key)
    h = once(h, "m_needsReadback = state;", "m_needsReadback = state; if (state) fold8Box.begin();")
    change["d3d9_common_buffer.h"] = once(h, "#pragma once", '#pragma once\n#include "fold8_shadow_box.h"')
    if audit:
        generations(change)
    for name, source in change.items():
        (folder / name).write_text(source)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dxvk", required=True, type=Path)
    parser.add_argument("--generations", action="store_true", help="extra entry for isolated boxcheck replicas")
    args = parser.parse_args()
    patch(args.dxvk, args.generations)
