"""Private shader preparation and opt-in substitution on synthetic inputs."""
import csv
import os
from pathlib import Path
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory
import unittest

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
            source = post.HEADER + r"""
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
    assert(fold8_post_control(2) == (expected == 1));
  }
};
int main() {
  Device d;
  constexpr auto one = 0x3f800000u;
  assert(fold8_post_control(2) == 0);
  for (auto v : {0u, 0x80000000u, 1u, one-1, one+1, 0xbf800000u, 0x7f800000u, 0x7fc00000u}) {
    d.draw(one, 1);
    d.draw(v, 0);
  }
  for (float v : {0.f, -0.f, 1.f, -2.f}) {
    d.c.fConsts[80].data[0] = v;
    d.draw(one, 1);
  }
  assert(fold8_post_control(1) == 0);
  d.draw(one, 0);
  std::thread([]{Device{}.draw(0x3f800000u, 1);}).join();
  d.draw(one, 0);
  assert(fold8_post_control(0) == 0);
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
  d.m_state.pixelShader.fold8Center.reset();
  d.draw(one, -1);
}
"""
            (root/"post.cpp").write_text(source)
            subprocess.run(["c++", "-std=c++17", "-pthread", "-I", root, root/"post.cpp",
                            "-o", root/"post"], check=True)
            subprocess.run([root/"post"], check=True)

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
