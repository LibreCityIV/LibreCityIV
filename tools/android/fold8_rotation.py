"""Fold8 Android pre-rotation in DXVK's existing final present pass."""

from pathlib import Path


# Re-evaluate on every swapchain creation. Keep the requested game extent and
# the shared Android window untouched. Only swap the physical buffer axes.
_SELECT = """#if defined(__ANDROID__)
    const auto& surfaceCaps = caps.surfaceCapabilities;
    const auto rotation = surfaceCaps.currentTransform;
    if (std::getenv("GTA4_FOLD8_TURNIP") && (surfaceCaps.supportedTransforms & rotation)) {
      VkExtent2D buffer = imageExtent;
      const bool quarter = rotation == VK_SURFACE_TRANSFORM_ROTATE_90_BIT_KHR
                        || rotation == VK_SURFACE_TRANSFORM_ROTATE_270_BIT_KHR;
      if (quarter)
        std::swap(buffer.width, buffer.height);
      if ((quarter || rotation == VK_SURFACE_TRANSFORM_ROTATE_180_BIT_KHR)
       && buffer.width >= surfaceCaps.minImageExtent.width
       && buffer.height >= surfaceCaps.minImageExtent.height
       && buffer.width <= surfaceCaps.maxImageExtent.width
       && buffer.height <= surfaceCaps.maxImageExtent.height) {
        swapInfo.preTransform = rotation;
        swapInfo.imageExtent = buffer;
      }
    }
    Logger::info(str::format("FoldRotate current=", uint32_t(rotation),
      " applied=", uint32_t(swapInfo.preTransform),
      " logical=", imageExtent.width, "x", imageExtent.height,
      " buffer=", swapInfo.imageExtent.width, "x", swapInfo.imageExtent.height));
#endif"""

# D3D9 passes a logical destination rectangle (possibly cropped). An empty
# rectangle means the entire physical target and must not be rotated twice.
_RECT = """  static bool fold8QuarterTurn(VkSurfaceTransformFlagBitsKHR rotation) {
    return rotation == VK_SURFACE_TRANSFORM_ROTATE_90_BIT_KHR
        || rotation == VK_SURFACE_TRANSFORM_ROTATE_270_BIT_KHR;
  }

  static VkRect2D fold8RotateRect(VkRect2D rect, VkExtent3D target,
      VkSurfaceTransformFlagBitsKHR rotation) {
    const auto origin = rect.offset;
    if (fold8QuarterTurn(rotation))
      std::swap(rect.extent.width, rect.extent.height);
    if (rotation == VK_SURFACE_TRANSFORM_ROTATE_90_BIT_KHR)
      rect.offset = { int32_t(target.width - rect.extent.width) - origin.y, origin.x };
    if (rotation == VK_SURFACE_TRANSFORM_ROTATE_180_BIT_KHR)
      rect.offset = { int32_t(target.width - rect.extent.width) - origin.x,
                      int32_t(target.height - rect.extent.height) - origin.y };
    if (rotation == VK_SURFACE_TRANSFORM_ROTATE_270_BIT_KHR)
      rect.offset = { origin.y, int32_t(target.height - rect.extent.height) - origin.x };
    return rect;
  }
"""

# Vulkan rotation bits are 2, 4 and 8. Inverse mapping is relative to the
# rotated viewport for game pixels, to the full display for cursor and HUD.
_GLSL = """  ivec2 fold8_buffer;
  uint fold8_rotation;
};

ivec2 fold8_pixel(ivec2 p, ivec2 buffer_size) {
  if (fold8_rotation == 2u) return ivec2(p.y, buffer_size.x - 1 - p.x);
  if (fold8_rotation == 4u) return buffer_size - 1 - p;
  if (fold8_rotation == 8u) return ivec2(buffer_size.y - 1 - p.y, p.x);
  return p;
}

vec2 fold8_uv(vec2 uv) {
  if (fold8_rotation == 2u) return vec2(uv.y, 1.0 - uv.x);
  if (fold8_rotation == 4u) return 1.0 - uv;
  if (fold8_rotation == 8u) return vec2(1.0 - uv.y, uv.x);
  return uv;
}"""

_PRE = "    swapInfo.preTransform           = VK_SURFACE_TRANSFORM_IDENTITY_BIT_KHR;"
_IMPORT = "      imageInfo.colorSpace  = swapInfo.imageColorSpace;"
_FIELD = "    const char* debugName = nullptr;"
_BLIT = "  void DxvkSwapchainBlitter::present("
_DEFAULT = "        dstView->image()->info().extent.height };\n    }"
_PUSH = "      uint32_t   samplerCursor;"
_ARGS = "    args.samplerCursor = cursorSampler;"
_FETCH = "ivec2(gl_FragCoord.xy) + src_offset - dst_offset"
_SCALE = "vec2(src_extent) * i_coord"
_FRAG = "shaders/dxvk_present_frag"

_EDITS = {
    "dxvk_presenter.cpp": [
        (_PRE, _PRE + "\n" + _SELECT),
        (_IMPORT, _IMPORT + "\n      imageInfo.fold8Rotation = swapInfo.preTransform;"),
    ],
    # Carry the transform with each imported image. The CS thread may still
    # have a reference to a previous surface after the next one is created.
    "dxvk_image.h": [
        (_FIELD, _FIELD + """
    VkSurfaceTransformFlagBitsKHR fold8Rotation = VK_SURFACE_TRANSFORM_IDENTITY_BIT_KHR;"""),
    ],
    "dxvk_swapchain_blitter.h": [
        (_PUSH, _PUSH + """
      VkExtent2D fold8Buffer;
      uint32_t   fold8Rotation;"""),
    ],
    "dxvk_swapchain_blitter.cpp": [
        (_BLIT, _RECT + "\n" + _BLIT),
        (_DEFAULT, _DEFAULT + """ else {
      dstRect = fold8RotateRect(dstRect, dstView->mipLevelExtent(0),
        dstView->image()->info().fold8Rotation);
    }"""),
        ("""    bool composite = needsComposition(dstView);

    if (hud && composite)
      renderHudImage(ctx, hud, dstView->mipLevelExtent(0));""",
         """    const auto rotation = dstView->image()->info().fold8Rotation;
    bool composite = rotation != VK_SURFACE_TRANSFORM_IDENTITY_BIT_KHR || needsComposition(dstView);
    VkExtent3D logical = dstView->mipLevelExtent(0);
    if (fold8QuarterTurn(rotation))
      std::swap(logical.width, logical.height);

    if (hud && composite && !hud->empty())
      renderHudImage(ctx, hud, logical);"""),
        ("    // m_hudSrv = m_hudImage->createView(viewInfo);",
         "    m_hudSrv = m_hudImage->createView(viewInfo);"),
        ("    key.needsBlit = dstRect.extent != srcRect.extent;",
         """    VkExtent2D logical = dstRect.extent;
    if (fold8QuarterTurn(dstView->image()->info().fold8Rotation))
      std::swap(logical.width, logical.height);
    key.needsBlit = logical != srcRect.extent;"""),
        (_ARGS, _ARGS + """
    args.fold8Buffer = { dstExtent.width, dstExtent.height };
    args.fold8Rotation = uint32_t(dstView->image()->info().fold8Rotation);"""),
    ],
    "shaders/dxvk_present_common.glsl": [
        ("  uint sampler_cursor;\n};", "  uint sampler_cursor;\n" + _GLSL),
        ("ivec2 coord = ivec2(gl_FragCoord.xy);",
         "ivec2 coord = fold8_pixel(ivec2(gl_FragCoord.xy), fold8_buffer);"),
    ],
}
for _suffix in ("", "_ms"):
    _EDITS[_FRAG + _suffix + ".frag"] = [
        (_FETCH, """src_offset + fold8_pixel(ivec2(gl_FragCoord.xy) - dst_offset,
    (fold8_rotation == 2u || fold8_rotation == 8u) ? src_extent.yx : src_extent)"""),
    ]
    _EDITS[_FRAG + _suffix + "_blit.frag"] = [
        (_SCALE, "vec2(src_extent) * fold8_uv(i_coord)"),
    ]
# dFdx(x) and dFdy(y) both vanish for a quarter turn. fwidth measures
# along the corresponding screen axis for each of the four orientations.
_EDITS[_FRAG + "_blit.frag"].append(("vec2(dFdx(coord.x), dFdy(coord.y))", "fwidth(coord)"))


def apply(root: Path) -> None:
    """Preflight the whole patch. Refuse mixed, duplicate and prototype edits."""
    updates = {}
    states = set()
    for name, edits in _EDITS.items():
        path = root / "src/dxvk" / name
        data = path.read_bytes()
        eol = "\r\n" if b"\r\n" in data else "\n"
        source = data.decode("utf-8").replace("\r\n", "\n")
        if "FoldRotate transform=" in source or "1539 - coord.x" in source:
            raise RuntimeError(f"Remove experimental pre-rotation first: {path}")
        for before, after in edits:
            count = source.count(after)
            if count + source.replace(after, "").count(before) != 1:
                raise RuntimeError(f"Unexpected DXVK source: {path}: {before!r}")
            states.add(bool(count))
            if not count:
                source = source.replace(before, after)
        updates[path] = source.replace("\n", eol).encode("utf-8")
    if len(states) != 1:
        raise RuntimeError("Incomplete Fold8 rotation patch")
    if False in states:
        for path, data in updates.items():
            path.write_bytes(data)
