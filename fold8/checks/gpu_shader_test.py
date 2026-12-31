"""Private shader preparation and opt-in substitution on synthetic inputs."""
import csv
from hashlib import sha256
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch as mock_patch

import gpu_shader as shader
import gpu_shader_index as index
import gpu_shader_patch as patch
import gpu_shader_post as post
import gpu_shader_table as table


def words(*items):
    return struct.pack(f"<{len(items)}I", *items)


def op(code, *args):
    return words((len(args)+1) << 16 | code, *args)


def module(keep=True, binding=0, mode=9):
    # Synthetic instruction stream for parser and byte matching only.
    entry = op(15, 4, 1, 0x6E69616D, 0)
    return (words(0x07230203, 0x10600, 0, 64, 0) + entry + op(16, 1, mode)
            + op(71, 3, 33, binding) + op(61, 2, 4, 3)
            + (op(61, 2, 5, 3) if keep else b""))


class ShaderTest(unittest.TestCase):
    def test_rgxa_boundaries_and_comments(self):
        # A version token inside a program is not an extra program.
        vs = words(0xfffe0300, 0xffff0300, 0xffff)
        raw = b"rgxa\x01\x00" + struct.pack("<HH", len(vs), len(vs)) + vs + b"\x00"
        self.assertEqual(list(index.fragments(raw)), [(("vs", 12, index.fnv64(vs)), 10, 0)])
        for broken in (raw[:-1], raw[:6]+b"\x04"+raw[7:], raw[:10]+words(5)+raw[14:]):
            with self.assertRaises(ValueError):
                list(index.fragments(broken))

    def test_named_sampler_register(self):
        payload = words(28, 0, 0, 1, 28, 0, 0) + struct.pack("<IHHIII", 48, 3, 12, 1, 0, 0)
        data = words(0xffff0300, 15 << 16 | 0xfffe) + b"CTAB" + payload + b"Example\x00"
        self.assertEqual(shader.sampler_slots(data), {("Example", 12)})
        with self.assertRaises(ValueError):
            shader.sampler_slots(data[:-1])

    def test_exact_contract(self):
        self.assertTrue(shader.eligible(module(), module(False)))
        for bad in (module(False, binding=1), module(False, mode=8), module()):
            self.assertFalse(shader.eligible(module(), bad))
            with self.assertRaises(ValueError):
                table.render([(module(), bad)])
        for raw in (b"", module()[:-4], module()+words(0), module()[:20]):
            with self.assertRaises(ValueError):
                shader.inspect(raw)

    def test_no_sm3_deployment_or_wrong_capture(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = module()
            path = root/shader.capture_name(data)
            path.write_bytes(data)
            inputs = shader.captures(root)
            key = shader.digest(data)
            rows = [dict(source=key, original=key, ops=2, choice="cse",
                         cse=dict(size=len(module(False)), ops=1, eligible=True))]
            with self.assertRaisesRegex(ValueError, "linked shaders"):
                list(table.select(dict(mode="sm3", rows=rows), inputs, "best", 512))
            manifest = dict(mode="capture", rows=rows)
            self.assertFalse(list(table.select(manifest, inputs, "best", 1)))
            self.assertEqual(len(list(table.select(manifest, inputs, "best", 512))), 1)
            path.write_bytes(module(False))
            with self.assertRaisesRegex(ValueError, "mismatched"):
                shader.captures(root)

    def test_different_dxvk_rejected(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root/"src/dxvk"
            folder.mkdir(parents=True)
            file = folder/"dxvk_shader_ir.cpp"
            file.write_text(patch.RETURN)
            with self.assertRaisesRegex(ValueError, "19ed75f"):
                patch.install(root)
            self.assertEqual(file.read_text(), patch.RETURN)
            self.assertEqual(list(folder.iterdir()), [file])

    def test_post_program_boundaries(self):
        lead = (0xffff0300, 0x0001fffe, 0xffff)
        body = [(0x02000001, 0x800f0000, 0xa0e40001), (0xffff,)]
        raw = lead + body[0] + body[1]
        self.assertEqual(post.instructions(raw), (lead, body))
        for invalid in [raw[:-1], lead[:2], ()]:
            with self.assertRaises(ValueError):
                post.instructions(invalid)
        with self.assertRaisesRegex(ValueError, "unsupported"):
            post.specialize(words(*raw), 12, [])

    def test_post_lanes_and_counts(self):
        ops = ['defi i0, (3, 0, 0, 0)', 'texld r1, v0, s2', 'rep i0',
               'texld r2, v0, s4', 'add r1.w, r2.x, r1.w', 'endrep']
        self.assertEqual(post.samples(ops), 4)
        post.unchanged(ops, 1, len(ops), 'r1', 'xyz')
        for dst in ['r1', 'r1.xw', 'r1.z']:
            with self.assertRaisesRegex(ValueError, 'overwritten'):
                post.unchanged(ops + [f'mov {dst}, r2'], 1, len(ops)+1, 'r1', 'xyz')

    def test_post_select_inputs(self):
        asm = """
%1 = OpAccessChain %_ptr_Uniform_v4float %cF %uint_0 %uint_79
%2 = OpLoad %v4float %1
%3 = OpCompositeExtract %float %2 3
%4 = OpFOrdEqual %bool %3 %float_0
%5 = OpFunctionCall %v4float %sampleTexture_2_HDRSampler %uv
"""
        for i in range(3):
            asm += f"%c{i} = OpCompositeExtract %float %5 {i}\n"
            asm += f"%x{i} = OpSelect %float %4 %blur{i} %c{i}\n"
        post.prove_select(asm, 79)
        for bad in (asm.replace("%blur1 %c1", "%c1 %blur1"),
                    asm.replace("%uint_79", "%uint_78"),
                    asm.replace("%2 3", "%2 2")):
            with self.assertRaises(ValueError):
                post.prove_select(bad, 79)

    def test_post_recipe_bounds(self):
        digest = '0'*64
        for bad in ([2, 4, 8, 20, 945], [2, 1, 8, 20, 45], [1, 2, 3, 5, 6], [1]*4):
            with self.assertRaises(ValueError):
                post.creation(bad, [79], digest)
        for bad in ([-1], [224], [79, 79], ['80'], [True]):
            with self.assertRaises(ValueError):
                post.creation([2, 4, 8, 20, 45], bad, digest)

    @unittest.skipUnless(shutil.which('cc') and shutil.which('c++') and os.name == 'posix', 'needs C/C++')
    def test_post_creation(self):
        # A synthetic stream of numbered words. Compile the actual DXVK insertion
        # with the application's SHA-256 function and a stub module compiler.
        original = words(*range(950))
        short = words(*range(313))
        for i in [44, *range(72, 81), 85]:
            short += words(0x02000001, 0x800f0000, 0xa0e40000 + i)
        short += words(*range(344, 352), 538, 539, 540, 0x02000001, 839, 842, *range(843, 950))
        with mock_patch.dict(post.SLOTS, {12: sha256(original).hexdigest()}):
            create = post.creation(*post.PS12[:2], sha256(short).hexdigest())
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'android').mkdir()
            (root/'android/log.h').write_text('#define __android_log_print(...) ((void)0)\n')
            source = r"""
#include <cassert>
#include <memory>
#include <numeric>
using DWORD = uint32_t;
using UINT = uint32_t;
enum class D3D9ShaderType { PixelShader };
enum { D3D_OK };
#define FAILED(x) ((x)<0)
#define SUCCEEDED(x) ((x)>=0)
extern "C" int gta4_sha256_matches(const void*, size_t, const uint8_t*);
int fail, calls, reads;
struct D3D9CommonShader {
  int layout = 1, rtMask = 1, samplerMask = 7;
  int GetConstantLayout() const { return layout; }
  auto GetShaderMask() const { return *this; }
};
struct D3D9PixelShader {
  std::unique_ptr<D3D9CommonShader> fold8Center;
  int GetFunction(DWORD* dst, UINT*) {
    ++reads;
    std::iota(dst, dst+950, 0u);
    if (fail == 2) dst[400]++;
    return fail == 1 ? -1 : 0;
  }
};
int CreateShaderModule(D3D9CommonShader* ps, size_t* n, D3D9ShaderType, DWORD*) {
  ++calls;
  if (fail == 8) throw 8;
  *n = (fail == 4 ? 1 : 467) * sizeof(DWORD);
  if (fail == 5) ps->layout++;
  if (fail == 6) ps->rtMask++;
  if (fail == 7) ps->samplerMask |= 8;
  return fail == 3 ? -1 : 0;
}
int create(D3D9PixelShader** ppShader, size_t bytecodeLength) {
  D3D9CommonShader module;
""" + create + r"""
  return D3D_OK;
}
int main() {
  D3D9PixelShader original, *ps=&original;
  auto attempt = [&](int expected, int n=3800) {
    calls=reads=0;
    assert(create(&ps, n)==D3D_OK && ps==&original);
    if (n != 3800 || !fold8Match.load()) assert(!reads);
    assert(calls==(expected>0) && !!ps->fold8Center==(expected==2));
    ps->fold8Center.reset();
  };
  unsetenv("FOLD8_SHADER_USE");
  fold8_post_init_v1(gta4_sha256_matches);
  attempt(0);
#ifdef FOLD8_POST_GAME
  setenv("GTA4_FOLD_FILES","./com.gta4recomp.fold8.play/files",1);
  setenv("GTA4_FOLD8_TURNIP","1",1);
#else
  setenv("FOLD8_SHADER_USE","1",1);
#endif
  fold8_post_init_v1(nullptr);
  attempt(0);
  fold8_post_init_v1(gta4_sha256_matches);
  attempt(0,3796);
  attempt(2);
  for (fail=1;fail<=8;fail++) attempt(fail<3 ? 0 : 1);
  fail=0;
  fold8_post_init_v1([](const void* p,size_t n,const uint8_t* expected) {
    return n==3800 ? gta4_sha256_matches(p,n,expected) : 0;
  });
  attempt(0);
}
"""
            lab = root/'com.gta4recomp.fold8.play/files'
            lab.mkdir(parents=True)
            (lab/'fold-ps12').touch()
            shim = post.HERE.parents[1]/'runtime/win32/crypt_wintrust_ws2_shim.c'
            subprocess.run(['cc', '-ffunction-sections', '-fdata-sections', '-DGTA4_FOLD8_CE',
                            '-D__ANDROID__', '-c', shim, '-o', 'hash.o'], cwd=root, check=True)
            dead = '-Wl,-dead_strip' if sys.platform == 'darwin' else '-Wl,--gc-sections'
            for header in (post.HEADER, post.GAME_HEADER):
                (root/'create.cpp').write_text(header + source)
                subprocess.run(['c++', '-std=c++17', '-I.', 'create.cpp', 'hash.o', dead, '-o', 'check'],
                               cwd=root, check=True)
                subprocess.run([root/'check'], cwd=root, env={}, check=True)

    @unittest.skipUnless(shutil.which("c++") and os.name == "posix", "requires POSIX and C++17")
    def test_post_binding_transitions(self):
        # Compile and execute the *same* PrepareDraw insertion with mock D3D9 state.
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"android").mkdir()
            (root/"android/log.h").write_text("""
#define ANDROID_LOG_INFO 4
inline void __android_log_print(int, const char*, const char*, ...) {}
""")
            source = r"""
#include <cassert>
#include <cstdint>
#include <memory>
#include <thread>
#define unlikely(x) (x)
enum class D3D9ShaderType { PixelShader };
enum { D3DRTYPE_TEXTURE = 3 };
struct Texture { int type = D3DRTYPE_TEXTURE; int GetType() {return type;} };
struct Shader {
  std::unique_ptr<int> fold8Center = std::make_unique<int>(1);
  int original = 0;
  Shader* ptr() {return this;}
  int* GetCommonShader() {return &original;}
};
struct Constants { struct { float data[4]; } fConsts[86]; };
struct Device {
  Constants c{};
  Texture tex;
  struct { uint32_t unresolvableHazardRT, unresolvableHazardDS; } m_textureSlotTracking{};
  struct {
    Shader pixelShader;
    Constants* psConsts;
    Texture* textures[5];
  } m_state{{}, &c, {nullptr, nullptr, &tex, &tex, &tex}};
  int bound = -1;
  bool UseProgrammablePS() {return true;}
  template<D3D9ShaderType> void BindShader(int* s) {bound = *s;}
  void draw(uint32_t bits, int expected) {
    std::memcpy(&c.fConsts[79].data[3], &bits, sizeof(bits));
    bound = -1;
""" + post.DRAW + r"""
    assert(bound == expected);
#ifndef FOLD8_POST_GAME
    assert(fold8_post_control(2) == (expected == 1));
#endif
  }
};
int main() {
  Device d;
  constexpr auto one = 0x3f800000u;
#ifndef FOLD8_POST_GAME
  assert(fold8_post_control(2) == 0);
#endif
  d.draw(one, 0);
  if (!std::getenv("EXPECT_CENTER")) setenv("FOLD8_SHADER_USE","1",1);
  fold8_post_init_v1([](const void*, size_t, const uint8_t*) { return 1; });
#ifdef FOLD8_POST_GAME
  assert(bool(fold8R32.load()) == bool(std::getenv("EXPECT_R32")));
  assert(fold8Z24.load() == bool(std::getenv("EXPECT_Z24")));
  if (!std::getenv("EXPECT_CENTER")) {
    d.draw(one, 0);
    return 0;
  }
#endif
  for (auto v : {0u, 0x80000000u, 1u, one-1, one+1, 0xbf800000u, 0x7f800000u, 0x7fc00000u}) {
    d.draw(one, 1);
    d.draw(v, 0);
  }
  for (float v : {0.f, -0.f, 1.f, -2.f}) {
    d.c.fConsts[80].data[0] = v;
    d.draw(one, 1);
  }
#ifndef FOLD8_POST_GAME
  assert(fold8_post_control(1) == 0);
  d.draw(one, 0);
  std::thread([]{Device{}.draw(0x3f800000u, 1);}).join();
  d.draw(one, 0);
  assert(fold8_post_control(0) == 0);
#endif
  d.draw(one, 1);
  d.m_textureSlotTracking.unresolvableHazardRT = 1;
  d.draw(one, 0);
  d.m_textureSlotTracking.unresolvableHazardRT = 0;
  d.m_textureSlotTracking.unresolvableHazardDS = 1;
  d.draw(one, 0);
  d.m_textureSlotTracking.unresolvableHazardDS = 0;
  d.tex.type = 0;
  d.draw(one, 0);
  d.tex.type = D3DRTYPE_TEXTURE;
  for (int i=2; i<=4; i++) {
    d.m_state.textures[i] = nullptr;
    d.draw(one, 0);
    d.m_state.textures[i] = &d.tex;
    d.draw(one, 1);
  }
  fold8_post_init_v1(nullptr);
  d.draw(one, 0);
  d.m_state.pixelShader.fold8Center.reset();
  d.draw(one, -1);
}
"""
            for name, header in (("post", post.HEADER), ("game", post.GAME_HEADER)):
                (root/"post.cpp").write_text(header + source)
                subprocess.run(["c++", "-std=c++17", "-pthread", "-I", root, root/"post.cpp",
                                "-o", root/name], check=True)
                subprocess.run([root/name], env={}, check=True)
            lab = root/"com.gta4recomp.fold8.play/files"
            lab.mkdir(parents=True)
            marker = lab/"fold-ps12"

            def run(files=lab, turnip="1", active=False, fill=False, stencil=False):
                env = dict(GTA4_FOLD_FILES=files, GTA4_FOLD8_TURNIP=turnip)
                if active:
                    env["EXPECT_CENTER"] = "1"
                if fill:
                    env["EXPECT_R32"] = "1"
                if stencil:
                    env["EXPECT_Z24"] = "1"
                subprocess.run([root/"game"], env=env, check=True)

            run()
            other = root/marker.name
            other.touch()
            marker.symlink_to(other)
            run()
            marker.unlink()
            os.link(other, marker)
            run()
            marker.unlink()
            marker.write_bytes(b"1")
            run()
            marker.write_bytes(b"")
            run(root)
            run(turnip="0")
            run(active=True)
            old = root/"com.gta4recomp.fold8.lab3/files"
            old.mkdir(parents=True)
            for name in ("fold-ps12", "fold-r32", "fold-z24"):
                (old/name).touch()
            run(old)
            fill = lab/"fold-r32"
            fill.write_bytes(b"1")
            run(active=True)
            stencil = lab/"fold-z24"
            stencil.touch()
            run(active=True)
            fill.write_bytes(b"")
            run(active=True, fill=True, stencil=True)
            stencil.write_bytes(b"1")
            run(active=True, fill=True)
            stencil.unlink()
            stencil.symlink_to(other)
            run(active=True, fill=True)
            stencil.unlink()
            os.link(other, stencil)
            run(active=True, fill=True)
            stencil.unlink()
            stencil.touch()
            for name in ("fold-watch", "fold-batch", "fold-gpu"):
                (lab/name).touch()
                run(active=True)
                (lab/name).unlink()
            marker.unlink()
            run(fill=True)
            run(root)
            run(turnip="0")
            for name in ("fold-watch", "fold-batch", "fold-gpu"):
                (lab/name).touch()
                run()
                (lab/name).unlink()

    @unittest.skipUnless(shutil.which("c++"), "requires C++17")
    def test_depth_known_zero(self):
        # Exercise the actual state machine and the injected Clear eligibility
        # on physical D24S8. Unknown is permanent on the same texture.
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"probe.cpp").write_text(r"""
#include <atomic>
#include <cassert>
#include <cstdint>
#include <algorithm>
struct DxvkImage {};
template<class T> struct Rc {};
struct Texture {
  Rc<DxvkImage> m_image;
""" + post.ZERO + r"""
};
enum class D3D9Format { R32F, Other };
struct Surface : Texture {
  D3D9Format Format = D3D9Format::R32F;
  Surface* GetCommonTexture() { return this; }
  Surface* Desc() { return this; }
};
int main(){
  Surface ds, rt;
  auto& v = ds.fold8Zero;
  assert(!v.known());
  v.initialized();
  assert(v.known());
  std::atomic<bool> fold8Z24(true);
  bool m_fold8Queries=false;
  auto ShouldRecord=[](){return false;}, IsDeviceLost=ShouldRecord;
  struct { bool hazardDS, unresolvableHazardDS; } m_textureSlotTracking{};
  struct { Surface* depthStencil; Surface* renderTargets[1]; } m_state{&ds,{&rt}};
  struct { unsigned x,y; } offset{};
  struct { unsigned width,height; } extent{2048,2048};
  int D3DCLEAR_ZBUFFER=2, D3DCLEAR_STENCIL=4, VK_IMAGE_ASPECT_STENCIL_BIT=4;
  float Z=1;
  int ANDROID_LOG_INFO=4;
  auto __android_log_print=[](int,auto...){};
  auto check=[&](int Flags, int Count=0, bool pRects=false){
    int depthAspectMask=Flags;
    struct { struct { unsigned stencil; } depthStencil; } clearValueDepth{{97}};
""" + post.ZERO_CLEAR + r"""
    return depthAspectMask==6 && !clearValueDepth.depthStencil.stencil;
  };
  assert(check(2));
  assert(check(2) && !check(3) && v.known());
  assert(!check(2,1) && !check(2,0,true));
  fold8Z24=false; assert(!check(2)); fold8Z24=true;
  for (bool active: {false, true, true, false}) {
    fold8Z24 = active;
    for (int j=0; j<255*4; ++j) {
      assert(check(2) == active);
      assert(v.known());
    }
  }
  fold8Z24 = true;
  offset.x=1; assert(!check(2)); offset.x=0;
  extent.width=2047; assert(!check(2)); extent.width=2048;
  rt.Format=D3D9Format::Other; assert(!check(2)); rt.Format=D3D9Format::R32F;
  m_fold8Queries=true; assert(!check(2)); m_fold8Queries=false;
  m_textureSlotTracking.hazardDS=true; assert(!check(2)); m_textureSlotTracking.hazardDS=false;
  assert(check(2) && v.known());
  Surface second;
  second.fold8Zero.initialized();
  m_state.depthStencil = &second;
  fold8Z24 = false;
  assert(!check(6));
  fold8Z24 = true;
  assert(!second.fold8Zero.known() && !check(2));
  m_state.depthStencil = &ds;
  assert(v.known() && check(2));
  assert(!check(6) && !v.known() && !check(2));
}
""")
            subprocess.run(['c++', '-std=c++17', 'probe.cpp', '-o', 'probe'], cwd=root, check=True)
            subprocess.run([root/'probe'], cwd=root, check=True)


    def test_fill_coverage(self):
        source = r"""
#include <cassert>
#include <cstdint>
#include <cstring>
#include <initializer_list>
""" + post.QUAD + r"""
int main() {
  float v[6][9]{};
  auto valid = [&] { return fold8Quad(reinterpret_cast<uint8_t*>(v)); };
  for (int shifted = 0; shifted < 2; ++shifted) {
    int accepted = 0;
    for (unsigned order = 0; order < 4096; ++order) {
      for (int i = 0; i < 6; ++i) {
        unsigned corner = order >> (2*i);
        v[i][0] = (corner & 1 ? -1.f : 1.f) - shifted / 2048.f;
        v[i][1] = (corner & 2 ? -1.f : 1.f) + shifted / 2048.f;
      }
      if (!valid()) continue;
      ++accepted;
      // The centroids of the two triangles must be on opposite sides
      // of the square centre. Degenerate triangles cover no area.
      for (int j = 0; j < 2; ++j) {
        float s = 0;
        for (auto& vertex : v) s += vertex[j];
        assert(s == (j ? 6.f : -6.f) * shifted / 2048.f);
      }
      for (int i : {0, 3}) {
        auto* p = v + i;
        float area = (p[1][0]-p[0][0])*(p[2][1]-p[0][1])
                   - (p[1][1]-p[0][1])*(p[2][0]-p[0][0]);
        assert(area == 4.f || area == -4.f);
      }
      for (auto bits : {0x7fc00000u, 0x7f800000u, 0xbf800000u, 0x3f800001u}) {
        std::memcpy(&v[5][2], &bits, 4);
        assert(!valid());
      }
      v[5][2] = 0.f;
      v[5][0] *= 0.99f;
      assert(!valid());
    }
    assert(accepted == 2 * 2 * 6 * 6);
  }
}
"""
        with TemporaryDirectory() as tmp:
            exe = Path(tmp)/"coverage"
            subprocess.run(["c++", "-std=c++17", "-x", "c++",
                            "-", "-o", exe], input=source, text=True, check=True)
            subprocess.run([exe], check=True)

    def test_linked_capture_summary(self):
        evidence = Path(__file__).resolve().parents[1]/"evidence"
        for name, count, chosen in (("live", 815, 161), ("sm3", 654, 531)):
            with (evidence/f"gpu-shaders-{name}.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual([r["stage"] for r in rows], ["vs", "ps"])
            self.assertEqual(sum(int(r["modules"]) for r in rows), count)
            self.assertEqual(sum(int(r["cse"])+int(r["clean"]) for r in rows), chosen)
            for r in rows:
                self.assertEqual(int(r["modules"]), sum(int(r[k]) for k in ("original", "cse", "clean")))
                self.assertLess(int(r["trial_bytes"]), int(r["original_bytes"]))
                self.assertLess(int(r["trial_ops"]), int(r["original_ops"]))

    @unittest.skipUnless(shutil.which("c++") and os.name == "posix", "requires POSIX and C++17")
    def test_host_gate_collision_and_capture(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"fold8_shader_table.h").write_text(table.render([(module(), module(False))]))
            shutil.copyfile(Path(__file__).with_name("gpu_shader.h"), root/"fold8_shader.h")
            (root/"probe.cpp").write_text(r"""
#include "fold8_shader.h"
#include <cassert>
int main(int argc, char**) {
  using namespace fold8_shader;
  const auto& item = table[0];
  std::vector<uint32_t> input(item.original, item.original+item.words);
  auto other = input;
  other.back() ^= 1;
  assert(!replace(other, item.key));
  process(input);
  if (argc == 2) {
    assert(input.size() == item.replacementWords);
    assert(!std::memcmp(input.data(), item.replacement, input.size()*4));
  } else {
    assert(input.size() == item.words);
    assert(!std::memcmp(input.data(), item.original, input.size()*4));
  }
}
""")
            exe = root/"probe"
            subprocess.run(["c++", "-std=c++17", root/"probe.cpp", "-o", exe], check=True)
            env = dict(os.environ, FOLD8_SHADER_CAPTURE="", FOLD8_SHADER_USE="")
            subprocess.run([exe], env=env, check=True)
            env["FOLD8_SHADER_USE"] = "1"
            subprocess.run([exe, "enabled"], env=env, check=True)
            env["FOLD8_SHADER_CAPTURE"] = tmp
            subprocess.run([exe], env=env, check=True)
            path = root/shader.capture_name(module())
            self.assertEqual(path.read_bytes(), module())
            path.write_bytes(b"untouched")
            subprocess.run([exe], env=env, check=True)
            self.assertEqual(path.read_bytes(), b"untouched")


if __name__ == "__main__":
    unittest.main()
