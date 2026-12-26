"""Optional real sources: FOLD8_ROTATION_DXVK and FOLD8_ROTATION_GLSLC."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/android"))
import fold8_rotation as rotation


class RotationTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.dx = self.root / "src/dxvk"
        (self.dx / "shaders").mkdir(parents=True)
        for name, edits in rotation._EDITS.items():
            lines = "\n\n".join(old for old, _ in edits) + "\n"
            (self.dx / name).write_bytes(lines.replace("\n", "\r\n").encode())

    def snapshot(self):
        return {name: (self.dx / name).read_bytes() for name in rotation._EDITS}

    def test_patch_once(self):
        rotation.apply(self.root)
        first = self.snapshot()
        rotation.apply(self.root)
        self.assertEqual(self.snapshot(), first)
        for data in first.values():
            self.assertNotIn(b"\n", data.replace(b"\r\n", b""))
        self.assertNotIn(b"FoldCalibr", first["dxvk_presenter.cpp"])
        self.assertNotIn(b"2040", b"".join(first.values()))

    def test_preflight_rejects_drift_without_writes(self):
        last = self.dx / list(rotation._EDITS)[-1]
        original = last.read_bytes()
        for data in (b"", original * 2, original + b" FoldRotate transform="):
            last.write_bytes(data)
            before = self.snapshot()
            with self.assertRaises(RuntimeError):
                rotation.apply(self.root)
            self.assertEqual(self.snapshot(), before)
        last.write_bytes(original)
        rotation.apply(self.root)
        last.write_bytes(original)
        with self.assertRaises(RuntimeError):
            rotation.apply(self.root)

    @unittest.skipUnless(shutil.which("c++") and os.name == "posix", "requires host C++")
    def test_surface_recreation_crops_and_inverse_lookup(self):
        # Execute the generated C++ and both inverse mappings, using scalar
        # stand-ins for GLSL vectors. Check every pixel of a non-square crop.
        glsl = rotation._GLSL[rotation._GLSL.index("ivec2 fold8_pixel"):]
        source = self.root / "probe.cpp"
        source.write_text(PREAMBLE + rotation._RECT + glsl + """
Swap create(unsigned current, unsigned supported = 15, unsigned maxH = 4096) {
    Caps caps = {{current, supported, {1,1}, {4096,maxH}}};
    VkExtent2D imageExtent = {2040,1540};
    Swap swapInfo = {1,imageExtent};
""" + rotation._SELECT + """
    assert(imageExtent.width == 2040 && imageExtent.height == 1540);
    return swapInfo;
}
""" + CHECK)
        exe = self.root / "probe"
        subprocess.run(["c++", "-std=c++17", "-D__ANDROID__", source, "-o", exe], check=True)
        subprocess.run([exe], check=True)

    @unittest.skipUnless(os.getenv("FOLD8_ROTATION_DXVK") and os.getenv("FOLD8_ROTATION_GLSLC"),
                         "requires DXVK checkout and NDK glslc")
    def test_real_present_variants(self):
        src = Path(os.environ["FOLD8_ROTATION_DXVK"]) / "src/dxvk"
        for name in (*rotation._EDITS, "shaders/dxvk_color_space.glsl"):
            shutil.copyfile(src / name, self.dx / name)
        rotation.apply(self.root)
        rotation.apply(self.root)
        if shutil.which("c++"):
            header = (self.dx / "dxvk_swapchain_blitter.h").read_text()
            push = re.search(r"struct PushConstants \{[^}]*\};", header).group()
            subprocess.run(["c++", "-std=c++17", "-x", "c++", "-fsyntax-only", "-"],
                check=True, input=PREAMBLE + push + """
#include <cstddef>
static_assert(sizeof(PushConstants) == 60);
static_assert(offsetof(PushConstants, fold8Buffer) == 48);
static_assert(offsetof(PushConstants, fold8Rotation) == 56);
""", text=True)
        shaders = list((self.dx / "shaders").glob("*.frag"))
        self.assertEqual(len(shaders), 4)
        for shader in shaders:
            assembly = subprocess.check_output([os.environ["FOLD8_ROTATION_GLSLC"],
                "--target-env=vulkan1.3", "-S", shader, "-o", "-"], text=True)
            offsets = re.findall(r"OpMemberDecorate %present_info_t \d+ Offset (\d+)", assembly)
            self.assertEqual(list(map(int, offsets)), [0, 8, 16, 24, 32, 40, 44, 48, 56])


PREAMBLE = """
#include <algorithm>
#include <cassert>
#include <cstdint>
#include <cstdlib>
using VkSurfaceTransformFlagBitsKHR = unsigned;
enum { VK_SURFACE_TRANSFORM_ROTATE_90_BIT_KHR = 2, VK_SURFACE_TRANSFORM_ROTATE_180_BIT_KHR = 4,
       VK_SURFACE_TRANSFORM_ROTATE_270_BIT_KHR = 8 };
struct VkExtent2D { unsigned width, height; };
struct VkExtent3D { unsigned width, height, depth; };
struct VkOffset2D { int32_t x,y; };
struct VkRect2D { VkOffset2D offset; VkExtent2D extent; };
struct Swap { unsigned preTransform; VkExtent2D imageExtent; };
struct Caps { struct { unsigned currentTransform, supportedTransforms;
                       VkExtent2D minImageExtent, maxImageExtent; } surfaceCapabilities; };
namespace str { template<typename... T> int format(T...) { return 0; } }
namespace Logger { void info(int) {} }
unsigned fold8_rotation;
template<class T> struct Vec {
  T x,y;
  Vec(T a, T b): x(a), y(b) {}
  Vec(T a): x(a), y(a) {}
  friend Vec operator-(Vec a, Vec b) { return {a.x-b.x,a.y-b.y}; }
};
using ivec2 = Vec<int>;
using vec2 = Vec<double>;
"""

CHECK = """
int main() {
  unsetenv("GTA4_FOLD8_TURNIP");
  assert(create(2).preTransform == 1);
  setenv("GTA4_FOLD8_TURNIP", "1", 1);
  assert(create(2, 1).preTransform == 1);
  assert(create(2, 15, 1600).preTransform == 1);
  assert(create(16, 31).preTransform == 1);
  for (auto r : {2, 1, 8, 4, 2}) {
    auto info = create(r);
    assert(info.preTransform == r);
    fold8_rotation = info.preTransform;
    bool quarter = r == 2 || r == 8;
    assert(info.imageExtent.width == (quarter ? 1540 : 2040));
    assert(info.imageExtent.height == (quarter ? 2040 : 1540));
    VkExtent3D target{info.imageExtent.width, info.imageExtent.height, 1};
    auto crop = fold8RotateRect({{13,27},{8,4}},target,r);
    assert(crop.extent.width == (quarter ? 4 : 8));
    assert(crop.extent.height == (quarter ? 8 : 4));
    for (int j=0; j<4; j++) for (int i=0; i<8; i++) {
      int x = i+13, y = j+27;
      int width = 2040, height = 1540;
      for (int turn=1; turn<r; turn*=2) {
        std::swap(x,y);
        x = height-1-x;
        std::swap(width,height);
      }
      auto hud = fold8_pixel({x,y},{int(target.width),int(target.height)});
      assert(hud.x == i+13 && hud.y == j+27);
      x -= crop.offset.x;
      y -= crop.offset.y;
      int w = crop.extent.width, h = crop.extent.height;
      assert(x >= 0 && x < w && y >= 0 && y < h);
      auto game = fold8_pixel({x,y},{w,h});
      assert(game.x == i && game.y == j);
      auto uv = fold8_uv({(x+0.5)/w,(y+0.5)/h});
      assert(uv.x*8 == i+0.5 && uv.y*4 == j+0.5);
    }
  }
}
"""


if __name__ == "__main__":
    unittest.main()
