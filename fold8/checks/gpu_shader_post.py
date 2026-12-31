"""Build the opt-in DXVK transform without game files. Audit it separately on private PS12."""
import argparse
from hashlib import sha256
from pathlib import Path
import re
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
VERSION = {
    'd3d9_device.cpp': '85fd8c466edac19cd83ed179ad29df0468989d7e9daed84fe8e12245552ae87c',
    'd3d9_shader.h': 'b239c2e4ee087db5389bda5282c0f7b4f2e89a176df457a8b2e36d0747dde9cb',
    'd3d9.sym': 'bbda501097f1f56d9535e60fbbf364b325d37d82aee1044983a9aeade54039e0',
}
# PS12 is enabled for installation. The others are offline checks only.
SLOTS = {
    12: '2780e157105840b1226fff8ca72b5729652e75bc29fe3aa5f053ce9b9b8b96b9',
    14: 'a8a1a81b87d9adbb4692816ff621c3b78bb289de66378bbec7f45b3088f000b6',
    16: '5e095bf0bc535d9ce948b3de186acd561deb233e64040d8ba01f844a039bd3f0',
    18: 'e95345923e563f9339046596a7d8c2b79876b3a05a892f05df7e39f58e86b0de',
    24: '5d141bd6cdde6e38c1f395ae15ffa2beac3bf4f9ffc83470333a9e6d27a8f70b',
    26: '574dadb3786caa76d245c1e05884563d3a9d0d6b81e16774b7900f9a4b94a322',
    28: '15510138a936f2209a8ca7fcbec413573ea147207341e3c91933f20ebb52f96a',
}


# Word ranges, constant indices and result digest from the independent private audit.
PS12 = ([313, 344, 352, 538, 838], [44, 72, 73, 74, 75, 76, 77, 78, 79, 80, 85],
        'beb1ca5e3627deb0853475d988b9f2a06d256046612b9961b4cd66567876f12d')


def instructions(words):
    """SM3 instruction spans after the version and optional leading comments."""
    pos = 1
    while pos < len(words) and words[pos] & 0xffff == 0xfffe:
        pos += 1 + ((words[pos] >> 16) & 0x7fff)
    preamble = words[:pos]
    body = []
    while pos < len(words):
        end = pos + 1 + ((words[pos] >> 24) & 15)
        body.append(words[pos:end])
        pos = end
    if not body or pos != len(words) or body[-1] != (0xffff,):
        raise ValueError('bad SM3 instruction spans')
    return preamble, body


def disassemble(tools, path):
    lines = subprocess.check_output([tools/'dxbc_disasm', path], text=True).splitlines()
    if lines[0] != 'ps_3_0:':
        raise ValueError('expected ps_3_0')
    return [s.split(':', 1)[1].strip() for s in lines[1:]]


def constants(ops):
    return {int(i) for i in re.findall(r'\bc(\d{2,})\b', '\n'.join(ops))}


def unchanged(ops, start, stop, register, components):
    for op in ops[start+1:stop]:
        write = re.match(fr'\w+ {register}(?:\.([xyzw]+))?,', op)
        if write and set(write[1] or 'xyzw').intersection(components):
            raise ValueError(f'overwritten {register}.{components} in {op}')


def samples(ops):
    """Count texture operations per invocation for these fixed-count SM3 loops."""
    weight = 1
    total = 0
    for op in ops:
        if op == 'rep i0':
            definition, = [line for line in ops if line.startswith('defi i0,')]
            weight = int(definition.split('(')[1].split(',')[0])
        elif op == 'endrep':
            weight = 1
        elif op.startswith('texld '):
            total += weight
    return total


def specialize(code, slot, ops):
    if sha256(code).hexdigest() != SLOTS[slot]:
        raise ValueError(f'unsupported rage_postfx.fxc PS{slot}')
    original = struct.unpack(f'<{len(code)//4}I', code)
    preamble, tokens = instructions(original)
    if len(ops) != len(tokens):
        raise ValueError('disassembly length mismatch')
    # The last CMP selects the unmodified RGB of the first HDR sample when
    # -abs(dofBlur.w) < 0. Keep the exact exposure path, including its 1.0.
    short = slot == 28
    start = ops.index('texld r0, v0, s1')
    hdr = ops.index('texld r1, v0, s2')
    one = ops.index('mov r7.yz, c2' if short else 'mov r8.yz, c2')
    gate = ops.index('cmp r0.xyz, -r0.y, r0.xzww, r1' if short else 'cmp r0.xyz, -r0.w, r0, r1')
    control = ops.index('abs r0.y, c78.w' if short else 'abs r0.w, c79.w')
    if not start < hdr < control < one < gate:
        raise ValueError('unexpected instruction order')
    unchanged(ops, control, gate, 'r0', 'y' if short else 'w')
    unchanged(ops, hdr, gate, 'r1', 'xyz')
    if not short:
        unchanged(ops, hdr+1, gate, 'r2', 'xyz')
    unchanged(ops, one, gate, 'r7' if short else 'r8', 'z' if short else 'y')
    retained = [hdr] + ([] if short else [hdr+1]) + [one]
    kept = [ops[i] for i in retained] + ['mov r0.xyz, r1'] + ops[gate+1:]
    # Dead reads keep DXVK's packed constant buffer layout unchanged. They
    # disappear in IR. Keep the original declarations and immediate constants.
    unused = sorted(constants(ops) - constants(kept))
    reads = [(0x02000001, 0x800f0000, 0xa0e40000 + i) for i in unused]
    copy = (0x02000001, tokens[gate][1], tokens[gate][4])
    result = tokens[:start] + reads + [tokens[i] for i in retained] + [copy] + tokens[gate+1:]
    expected = ops[:start] + [f'mov r0, c{i}' for i in unused] + kept
    center = preamble + tuple(w for op in result for w in op)
    # Word offsets suffice to reproduce PS12 from the program passed to D3D9.
    # The offline verifier keeps the binary and the disassembly private.
    offsets = [len(preamble) + sum(map(len, tokens[:i]))
               for i in (start, hdr, hdr+2, one, gate)]
    return (original, center), expected, (offsets, unused)


def prove_select(asm, register):
    """Trace the translated CMP back to dofBlur.w and the unshifted s2 RGB."""
    defs = {k: v.split() for k, v in re.findall(r'(%\w+) = (.*)', asm)}

    def find(*expr):
        key, = [k for k, v in defs.items() if v == list(expr)]
        return key

    member = re.search(fr'OpMemberName %c_buf (\d+) "c{register}_dofBlur"', asm)
    if member:  # After DXVK packs the actual constant buffer.
        ptr = find('OpInBoundsAccessChain', '%_ptr_Uniform_v4float', '%c', '%uint_'+member[1])
    else:  # Standalone dxbc-spirv.
        ptr = find('OpAccessChain', '%_ptr_Uniform_v4float', '%cF', '%uint_0', f'%uint_{register}')
    vec = find('OpLoad', '%v4float', ptr)
    control = find('OpCompositeExtract', '%float', vec, '3')
    gate = find('OpFOrdEqual', '%bool', control, '%float_0')
    rgb = [v[4] for v in defs.values() if v[:3] == ['OpSelect', '%float', gate]]
    hdr = next(k for k, v in defs.items() if v[:3] == ['OpFunctionCall', '%v4float', '%sampleTexture_2_HDRSampler'])
    if rgb != [find('OpCompositeExtract', '%float', hdr, str(i)) for i in range(3)]:
        raise ValueError('false arm of CMP is not center HDR RGB')


def verify(args, data, slot, temp):
    from gpu_shader_index import directory
    from gpu_shader import validate
    rec, = [r for r in directory(data) if (r.stage, r.slot) == ('ps', slot)]
    code = data[rec.offset:rec.offset+rec.size]
    if sha256(code).hexdigest() != SLOTS[slot]:
        raise ValueError(f'unsupported rage_postfx.fxc PS{slot}')
    sm3, spv = temp/'test.bin', temp/'test.spv'
    sm3.write_bytes(code)
    ops = disassemble(args.tools, sm3)
    variants, expected, recipe = specialize(code, slot, ops)
    sizes = []
    for i, words in enumerate(variants):
        sm3.write_bytes(struct.pack(f'<{len(words)}I', *words))
        subprocess.run([args.tools/'dxbc_compiler', '--spv', spv, sm3], check=True)
        validate(args.bin, spv)
        asm = subprocess.check_output([args.bin/'spirv-dis', spv], text=True)
        if i == 0:
            prove_select(asm, 78 if slot == 28 else 79)
        elif disassemble(args.tools, sm3) != expected or 'OpLoopMerge' in asm:
            raise ValueError('unexpected post-processing instructions')
        sizes.append(spv.stat().st_size)
    before = samples(ops)
    samplers = [int(op.split(', s')[-1]) for op in expected if op.startswith('texld ')]
    if samplers != ([2, 3] if slot == 28 else [2, 4, 3, 5] if slot in (24, 26) else [2, 3, 4]):
        raise ValueError('unexpected retained samples')
    print(f'PS{slot} TEX {before} -> {len(samplers)} {samplers}, SPIR-V bytes {sizes[0]} -> {sizes[1]}')
    if slot == 12:
        measured = (*recipe, sha256(sm3.read_bytes()).hexdigest())
        if measured != PS12 or len(variants[0]) != 950 or len(variants[1]) != output_size(*recipe):
            raise ValueError('PS12 transform differs from verified bytecode')


def output_size(offsets, unused):
    if (not all(type(i) is int for i in offsets + unused) or
            unused != sorted(set(unused)) or any(not 10 <= i < 224 for i in unused)):
        raise ValueError('invalid PS12 constants')
    start, hdr, end, one, gate = offsets
    size = start + 3*len(unused) + (end-hdr) + 3 + 3 + (950-gate-5)
    if not (0 < start < hdr < end <= one and one+3 <= gate < 945 and size < 950):
        raise ValueError('invalid PS12 ranges')
    return size


COMMON_HEADER = r"""
#include <android/log.h>
#include <atomic>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <algorithm>
#include <initializer_list>
using Fold8Match = int (*)(const void*, size_t, const uint8_t*);
static std::atomic<Fold8Match> fold8Match{nullptr};
"""

# No readback control, per-draw TLS or pass instrumentation in the game build.
# The bridge supplies a matcher only for IV. Read the Lab marker at game start.
GAME_HEADER = COMMON_HEADER + r"""
#define FOLD8_POST_GAME
#include <cerrno>
#include <cstdio>
#include <limits.h>
#include <string_view>
#include <sys/stat.h>
#include <unistd.h>
static constexpr bool fold8ForceOriginal = false;
static std::atomic<Fold8Match> fold8R32{nullptr};
static std::atomic<bool> fold8Z24{false};
extern "C" __attribute__((visibility("default"))) void fold8_post_init_v1(Fold8Match match) {
  const char* root = std::getenv("GTA4_FOLD_FILES");
  const char* turnip = std::getenv("GTA4_FOLD8_TURNIP");
  constexpr std::string_view lab = "/com.gta4recomp.fold8.play/files";
  const std::string_view dir = root ? root : "";
  bool use = false, fill = false, paired = false;
  if (match && turnip && !std::strcmp(turnip, "1") && dir.size() >= lab.size()
      && dir.substr(dir.size() - lab.size()) == lab) {
    char path[PATH_MAX];
    struct stat st{};
    auto marker = [&](const char* name) {
      const int n = std::snprintf(path, sizeof(path), "%s%s", root, name);
      return n > 0 && size_t(n) < sizeof(path) && !::lstat(path, &st)
          && S_ISREG(st.st_mode) && st.st_uid == ::getuid() && st.st_nlink == 1 && st.st_size == 0;
    };
    use = marker("/fold-ps12");
    fill = marker("/fold-r32");
    if (fill) {
      for (auto name : {"fold-watch", "fold-batch", "fold-gpu"}) {
        int n = std::snprintf(path, sizeof(path), "%s/%s", root, name);
        if (n <= 0 || size_t(n) >= sizeof(path) || !::lstat(path, &st) || errno != ENOENT)
          fill = false;
      }
    }
    paired = fill && use && marker("/fold-z24");
    __android_log_print(ANDROID_LOG_INFO, "Fold8Post", "PS12 requested=%d", int(use));
  }
  fold8Match.store(use ? match : nullptr);
  fold8R32.store(fill ? match : nullptr);
  fold8Z24.store(paired);
}
"""

HEADER = COMMON_HEADER + r"""
extern "C" __attribute__((visibility("default"))) void fold8_post_init_v1(Fold8Match match) {
  const auto* use = std::getenv("FOLD8_SHADER_USE");
  fold8Match.store(use && !std::strcmp(use, "1") ? match : nullptr);
}
static thread_local bool fold8ForceOriginal = false;
static thread_local bool fold8LastCenter = false;

extern "C" __attribute__((visibility("default"))) int fold8_post_control(int command) {
  if (command == 2) return int(fold8LastCenter);
  if (command != 0 && command != 1) return -1;
  fold8ForceOriginal = command == 1;
  return 0;
}
"""


def creation(offsets, unused, digest):
    size = output_size(offsets, unused)
    start, hdr, end, one, gate = offsets
    if not re.fullmatch('[0-9a-f]{64}', digest):
        raise ValueError('invalid PS12 digest')

    def octets(h):
        return ','.join(map(str, bytes.fromhex(h)))

    return f"""
    if (bytecodeLength == 3800) {{
      // Keep the two temporary programs off the ordinary CreatePixelShader stack.
      auto specialize = [&](Fold8Match match) __attribute__((noinline)) {{
        static constexpr uint8_t before[] = {{{octets(SLOTS[12])}}};
        static constexpr uint8_t after[] = {{{octets(digest)}}};
        DWORD src[950], dst[{size}];
        UINT bytes = sizeof(src);
        if (FAILED((*ppShader)->GetFunction(src, &bytes)) || bytes != sizeof(src) ||
            !match(src, bytes, before)) return;
        // Keep DXVK's constant layout, center HDR, exposure and the original suffix.
        auto out = std::copy(src, src + {start}, dst);
        for (DWORD i : std::initializer_list<DWORD>{{{','.join(map(str, unused))}}}) {{
          *out++ = 0x02000001; *out++ = 0x800f0000; *out++ = 0xa0e40000 + i;
        }}
        out = std::copy(src + {hdr}, src + {end}, out);
        out = std::copy_n(src + {one}, 3, out);
        *out++ = 0x02000001; *out++ = src[{gate+1}]; *out++ = src[{gate+4}];
        std::copy(src + {gate+5}, src + 950, out);
        if (!match(dst, sizeof(dst), after)) {{
          __android_log_print(ANDROID_LOG_ERROR, "Fold8Post", "PS12 output hash mismatch");
          return;
        }}
""" + r"""
        auto center = std::make_unique<D3D9CommonShader>();
        size_t length = 0;
        bool ok = SUCCEEDED(CreateShaderModule(center.get(), &length,
          D3D9ShaderType::PixelShader, dst))
          && length == sizeof(dst)
          && center->GetConstantLayout() == module.GetConstantLayout()
          && center->GetShaderMask().rtMask == module.GetShaderMask().rtMask
          && !(center->GetShaderMask().samplerMask & ~module.GetShaderMask().samplerMask);
        if (ok)
          static_cast<D3D9PixelShader*>(*ppShader)->fold8Center = std::move(center);
        __android_log_print(ANDROID_LOG_INFO, "Fold8Post", "PS12 c79.w=1 ready=%d", int(ok));
      };
      if (auto match = fold8Match.load()) try {
        specialize(match);
      } catch (...) {
        __android_log_print(ANDROID_LOG_ERROR, "Fold8Post", "PS12 creation failed");
      }
    }
"""

DRAW = r"""
#ifndef FOLD8_POST_GAME
    fold8LastCenter = false;
#endif
    auto* post = m_state.pixelShader.ptr();
    if (unlikely(post && post->fold8Center && UseProgrammablePS())) {
      uint32_t bits;
      std::memcpy(&bits, &m_state.psConsts->fConsts[79].data[3], sizeof(bits));
      bool active = !fold8ForceOriginal && fold8Match.load(std::memory_order_relaxed) && bits == 0x3f800000u &&
        !m_textureSlotTracking.unresolvableHazardRT && !m_textureSlotTracking.unresolvableHazardDS;
      for (uint32_t slot : {2u, 3u, 4u})
        active = active && m_state.textures[slot] && m_state.textures[slot]->GetType() == D3DRTYPE_TEXTURE;
      // The public PS object is unchanged. Always bind, including on fallback
      // when the application only changed constants between two draws.
      BindShader<D3D9ShaderType::PixelShader>(active ? post->fold8Center.get() : post->GetCommonShader());
#ifndef FOLD8_POST_GAME
      fold8LastCenter = active;
#endif
      static std::atomic<uint32_t> count[2]{};
      uint32_t n = count[active].fetch_add(1, std::memory_order_relaxed) + 1;
      if (n == 1 || !(n & 63))
        __android_log_print(ANDROID_LOG_INFO, "Fold8Post", "PS12 center=%d n=%u c79.w=%08x force=%d",
          int(active), n, bits, int(fold8ForceOriginal));
    }
"""


# Exact SM3 POSITION0 passthrough (w=1) and constant negative red. Only
# remember the match on these immutable shader objects, never on a pointer.
def fill_create(stage):
    vertex = stage == 'Vertex'
    digest = ('231a55e35a421788f7102dd86443584e0f52469204496fef06f2e95c14fa1944' if vertex else
              '585b63726d6889c94f3d64367aebb481a52c30f52f9cdf63e27d8ac52db16d69')
    return f"""
    if (bytecodeLength == {204 if vertex else 136}) {{
      static constexpr uint8_t expected[] = {{{','.join(map(str, bytes.fromhex(digest)))}}};
      if (auto match = fold8R32.load())
        if (match(pFunction, bytecodeLength, expected))
          static_cast<D3D9{stage}Shader*>(*ppShader)->fold8Fill = {'1u' if vertex else 'pFunction[26]'};
    }}
"""


QUAD = r"""
  // DXVK 19ed75f adds 0.5 to both viewport origins. Accept exact clip
  // corners or the D3D9 half-pixel correction, consistent on all six vertices.
  static bool fold8Quad(const uint8_t* src) {
    uint32_t mask[2] = {};
    for (unsigned i = 0; i < 6; i++) {
      uint32_t xyz[3];
      std::memcpy(xyz, src + 36 * i, sizeof(xyz));
      if (xyz[2] > 0x3f800000u && xyz[2] != 0x80000000u)
        return false;
      const unsigned x = xyz[0] >> 31, y = xyz[1] >> 31;
      const uint32_t ux = (x ? 0xbf800000u : 0x3f800000u);
      const uint32_t uy = (y ? 0xbf800000u : 0x3f800000u);
      const bool exact = xyz[0] == ux && xyz[1] == uy;
      const bool adjusted = xyz[0] == (x ? 0xbf801000u : 0x3f7fe000u)
                         && xyz[1] == (y ? 0xbf7fe000u : 0x3f801000u);
      if (!exact && !adjusted)
        return false;
      if (i == 0) mask[0] = adjusted ? 16u : 0u;
      if (adjusted != bool(mask[0] & 16u)) return false;
      mask[i / 3] |= 1u << (x + 2 * y);
    }
    // Both triangles must share a diagonal, not an outer edge.
    unsigned common = mask[0] & mask[1];
    return ((mask[0] | mask[1]) & 15u) == 15u && (common == 6u || common == 9u);
  }
"""


FILL = r"""
    if (unlikely(PrimitiveType == D3DPT_TRIANGLELIST && !StartVertex && PrimitiveCount == 2
          && m_state.pixelShader && m_state.pixelShader->fold8Fill && fold8R32.load())) {
      auto replace = [&] () -> const char* {
        const auto& rs = m_state.renderStates;
        const auto& vp = m_state.viewport;
        if (m_fold8Queries || ShouldRecord() || IsDeviceLost() || m_atocEnabled || m_nvdbEnabled ||
            m_textureSlotTracking.unresolvableHazardRT || m_textureSlotTracking.unresolvableHazardDS ||
            !UseProgrammableVS() || !m_state.vertexShader->fold8Fill ||
            vp.X || vp.Y || vp.Width != 2048 || vp.Height != 2048 || vp.MinZ != 0 || vp.MaxZ != 1 ||
            rs[D3DRS_ZENABLE] || rs[D3DRS_ZWRITEENABLE] || rs[D3DRS_STENCILENABLE] ||
            rs[D3DRS_ALPHABLENDENABLE] || rs[D3DRS_ALPHATESTENABLE] || rs[D3DRS_SCISSORTESTENABLE] ||
            rs[D3DRS_CLIPPLANEENABLE] || rs[D3DRS_SRGBWRITEENABLE] || !rs[D3DRS_CLIPPING] ||
            rs[D3DRS_MULTISAMPLEMASK] != ~0u || rs[D3DRS_COLORWRITEENABLE] != 15 ||
            rs[D3DRS_FILLMODE] != D3DFILL_SOLID || rs[D3DRS_CULLMODE] != D3DCULL_NONE)
          return "state";
        const auto& rt = m_state.renderTargets[0];
        const auto& ds = m_state.depthStencil;
        D3DSURFACE_DESC a{}, b{};
        if (!rt || !ds || FAILED(rt->GetDesc(&a)) || FAILED(ds->GetDesc(&b)) ||
            a.Format != D3DFMT_R32F || DWORD(b.Format) != MAKEFOURCC('I','N','T','Z') ||
            a.Width != 2048 || a.Height != 2048 || b.Width != 2048 || b.Height != 2048 ||
            a.MultiSampleType || b.MultiSampleType || rt->GetCommonTexture()->IsAutomaticMip())
          return "surface";
        for (size_t i = 1; i < m_state.renderTargets.size(); i++)
          if (m_state.renderTargets[i]) return "mrt";
        const auto& stream = m_state.vertexBuffers[0];
        auto* vb = GetCommonBuffer(stream.vertexBuffer);
        if (dynamicSysmemVBOs || !vb || stream.stride != 36 || m_state.streamFreq[0] != 1 ||
            m_state.vertexDecl->GetStreamMask() != 1 || vb->Desc()->Pool != D3DPOOL_DEFAULT ||
            !(vb->Desc()->Usage & D3DUSAGE_DYNAMIC) || vb->NeedsReadback() || vb->GetLockCount() ||
            stream.offset > stream.length || stream.length - stream.offset < 216u)
          return "stream";
        bool position = false;
        for (const auto& e : m_state.vertexDecl->GetElements()) {
          if (e.Usage != D3DDECLUSAGE_POSITION || e.UsageIndex) continue;
          if (position || e.Stream || e.Offset || e.Method != D3DDECLMETHOD_DEFAULT ||
              (e.Type != D3DDECLTYPE_FLOAT3 && e.Type != D3DDECLTYPE_FLOAT4)) return "layout";
          position = true;
        }
        // Same live CPU allocation as LockBuffer. No map, wait or readback.
        auto slice = vb->GetMappedSlice();
        if (!position || !slice || !slice->mapPtr() ||
            !fold8Quad(static_cast<const uint8_t*>(slice->mapPtr()) + stream.offset))
          return "coverage";
        auto view = rt->GetRenderTargetView(false);
        uint32_t red = m_state.pixelShader->fold8Fill;
        if (!view || view->info().format != VK_FORMAT_R32_SFLOAT ||
            red < 0x80800000u || red >= 0xff800000u) return "format";
        VkClearValue value = {};
        std::memcpy(value.color.float32, &red, sizeof(red));
        EmitCs([view, value] (DxvkContext* ctx) {
          DxvkAttachment target = {};
          target.view = view;
          ctx->clearRenderTarget(target, VK_IMAGE_ASPECT_COLOR_BIT, value, 0u);
        });
        return nullptr;
      };
      auto reason = replace();
      static std::atomic<uint32_t> count[2]{};
      uint32_t n = count[!reason].fetch_add(1, std::memory_order_relaxed) + 1;
      if (n == 1 || n == 4 || !(n & 4095))
        __android_log_print(ANDROID_LOG_INFO, "FoldR32", "%s n=%u", reason ? reason : "clear", n);
      if (!reason) return D3D_OK;
    }
"""


# Lab timing. A texture starts unknown and may acquire the device-local
# initializer's zero exactly once, before the resource escapes CreateTexture.
# Unmodelled access retires the fact for the lifetime of that texture.
ZERO = r"""
    // A one-way fact for an initialized, private INTZ plane. Clearing
    // depth never changes this fact. Possible stencil writes retire it
    // even if the optimization has been turned off in the meantime.
    class Fold8Zero {
    public:
      void initialized() { zero.store(true); }
      bool known() const { return zero.load(); }
      void unknown() const {
        if (zero.load(std::memory_order_relaxed)) zero.store(false);
      }
    private:
      mutable std::atomic<bool> zero{false};
    } fold8Zero;

    const Rc<DxvkImage>& Fold8ReadOnlyImage() const { return m_image; }
"""

ZERO_INIT = r"""
      if (fold8Z24.load() && !pSharedHandle && !importedPointer &&
          desc.Format == D3D9Format::INTZ && desc.Usage == D3DUSAGE_DEPTHSTENCIL &&
          desc.Width == 2048 && desc.Height == 2048 && desc.MipLevels == 1 &&
          desc.Pool == D3DPOOL_DEFAULT && desc.MultiSample == D3DMULTISAMPLE_NONE) {
        auto tex = texture->GetCommonTexture();
        const auto& img = tex->GetImage();
        if (img && tex->GetMapMode() == D3D9_COMMON_TEXTURE_MAP_MODE_BACKED &&
            img->info().sharing.mode == DxvkSharedHandleMode::None &&
            img->info().format == VK_FORMAT_D24_UNORM_S8_UINT) {
          tex->fold8Zero.initialized();
          __android_log_print(ANDROID_LOG_INFO, "FoldZ24", "initialized");
        }
      }
"""

ZERO_CLEAR = r"""
      auto& z = m_state.depthStencil->GetCommonTexture()->fold8Zero;
      if (Flags & D3DCLEAR_STENCIL)
        z.unknown();
      else if (fold8Z24.load() && Flags == D3DCLEAR_ZBUFFER &&
               !Count && !pRects && !offset.x && !offset.y &&
               extent.width == 2048 && extent.height == 2048 &&
               Z == 1.f && !m_fold8Queries && !ShouldRecord() && !IsDeviceLost() &&
               !m_textureSlotTracking.hazardDS && !m_textureSlotTracking.unresolvableHazardDS &&
               m_state.renderTargets[0] &&
               m_state.renderTargets[0]->GetCommonTexture()->Desc()->Format == D3D9Format::R32F &&
               z.known()) {
        clearValueDepth.depthStencil.stencil = 0;
        depthAspectMask |= VK_IMAGE_ASPECT_STENCIL_BIT;
        static std::atomic<uint32_t> n{};
        uint32_t i = ++n;
        if (i == 1 || i == 4 || !(i & 4095))
          __android_log_print(ANDROID_LOG_INFO, "FoldZ24", "clear n=%u", i);
      }
"""


def zero_clear(src, device):
    def once(text, key, replacement):
        if text.count(key) != 1:
            raise ValueError(f'expected unique DXVK 19ed75f site {key!r}')
        return text.replace(key, replacement)

    # No cached image pointer. Raw access includes copies, writable locks,
    # ResolveZ and external interop. Whitelist metadata and creating
    # the attachment view only. Even a read lock retires the fact.
    key = '    const Rc<DxvkImage>& GetImage() const {'
    h = src['d3d9_common_texture.h']
    src['d3d9_common_texture.h'] = '#include <atomic>\n' + once(h, key,
        ZERO + key + '\n      fold8Zero.unknown();')
    src['d3d9_common_texture.cpp'] = once(src['d3d9_common_texture.cpp'],
        'return GetImage()->createView(viewInfo);',
        'return (UsageFlags == VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT\n'
        '      ? Fold8ReadOnlyImage() : GetImage())->createView(viewInfo);')
    device = once(device, 'dsInfo = ds->GetImage()->info();',
                  'dsInfo = ds->Fold8ReadOnlyImage()->info();')
    key = '      m_initializer->InitTexture(texture->GetCommonTexture(), importedPointer);'
    device = once(device, key, key + ZERO_INIT)
    key = '      depthAspectMask &= lookupFormatInfo('
    device = once(device, key, ZERO_CLEAR + key)
    pos = device.index('{', device.index('void D3D9DeviceEx::PrepareDraw(')) + 1
    device = device[:pos] + """
    if (m_state.depthStencil && m_state.renderStates[D3DRS_STENCILENABLE])
      m_state.depthStencil->GetCommonTexture()->fold8Zero.unknown();
""" + device[pos:]
    return device


def install(root, *, game=False):
    create = creation(*PS12)
    root = root.resolve()
    folder = (root / 'src/d3d9').resolve()
    if root.is_relative_to(HERE.parents[1]) or not folder.is_relative_to(root):
        raise ValueError('expected a private DXVK source tree outside the clone')
    src = {}
    version = VERSION.copy()
    if game:
        version['d3d9_common_texture.h'] = 'f74b130fef1b587c81387310796360383e8b68c46b55265382f4ea9085aad2b1'
        version['d3d9_common_texture.cpp'] = 'c592cb58dba98212990e0e41cdd2874fd8ecb97e306808d054492811adb6bb2c'
        version['d3d9_device.h'] = 'c567ba9d5fe927903f60231e5b5fb7d63e8dc042e1532ad8b15284bd9b9a8b22'
    for name, digest in version.items():
        path = folder / name
        if path.is_symlink() or path.stat().st_nlink != 1 or sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f'expected unmodified DXVK 19ed75f {name}')
        src[name] = path.read_text()
    with (folder / 'fold8_post.h').open('x') as out:
        out.write(GAME_HEADER if game else HEADER)
    control = '' if game else '    fold8_post_control;\n'
    src['d3d9.sym'] = src['d3d9.sym'].replace('  global:', '  global:\n' + control + '    fold8_post_init_v1;')
    shader = src['d3d9_shader.h'].replace('#include <array>', '#include <array>\n#include <memory>')
    pos = shader.index('  public:', shader.index('class D3D9PixelShader final')) + len('  public:')
    src['d3d9_shader.h'] = shader[:pos] + '\n    std::unique_ptr<D3D9CommonShader> fold8Center;' + shader[pos:]
    device = src['d3d9_device.cpp'].replace('#include "d3d9_device.h"', '#include "d3d9_device.h"\n#include "fold8_post.h"')
    pos = device.index('    return D3D_OK;', device.index('*ppShader = ref(new D3D9PixelShader'))
    device = device[:pos] + create + device[pos:]
    pos = device.index('{', device.index('void D3D9DeviceEx::PrepareDraw(')) + 1
    device = device[:pos] + DRAW + device[pos:]
    if game:
        src['d3d9_shader.h'] = src['d3d9_shader.h'].replace(
            '    D3D9Shader(\n', '    uint32_t fold8Fill = 0;\n\n    D3D9Shader(\n', 1)
        src['d3d9_device.h'] = src['d3d9_device.h'].replace(
            '  private:\n', '  private:\n    uint32_t m_fold8Queries = 0;\n', 1)
        for stage in ('Vertex', 'Pixel'):
            pos = device.index('    return D3D_OK;', device.index('*ppShader = ref(new D3D9'+stage+'Shader'))
            device = device[:pos] + fill_create(stage) + device[pos:]
        # Count actual Begin/End under LockDevice, including synthesized query pairs.
        for op, delta in [('Begin', '1u'), ('End', '-1u')]:
            pos = device.index('    EmitCs(', device.index('void D3D9DeviceEx::'+op+'(D3D9Query*'))
            device = (device[:pos] + '    if (D3D9Query::QueryBeginnable(pQuery->GetType()) && m_fold8Queries != ~0u)\n'
                      + '      m_fold8Queries += ' + delta + ';\n' + device[pos:])
        pos = device.index('  HRESULT STDMETHODCALLTYPE D3D9DeviceEx::DrawPrimitive(')
        device = device[:pos] + QUAD + device[pos:]
        pos = device.index('    // Tests on Windows show that D3D9 does not do non-indexed', pos)
        device = device[:pos] + FILL + device[pos:]
        device = zero_clear(src, device)
    src['d3d9_device.cpp'] = device
    for name, data in src.items():
        (folder / name).write_text(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('fxc', 'tools', 'bin'):
        parser.add_argument('--' + key, type=Path)
    parser.add_argument('--dxvk', type=Path, help='private DXVK source tree')
    parser.add_argument('--game', action='store_true', help='Lab marker only, without readback controls')
    parser.add_argument('--audit-family', action='store_true', help='also validate the six offline variants')
    parser.add_argument('--linked', type=Path, help='check the DXVK-linked original PS12 SPIR-V')
    args = parser.parse_args()
    if args.dxvk:
        if any((args.fxc, args.tools, args.bin, args.linked, args.audit_family)):
            parser.error('install with --dxvk only')
        return install(args.dxvk, game=args.game)
    if args.game:
        parser.error('--game requires --dxvk')
    if not (args.fxc and args.tools and args.bin):
        parser.error('verify with --fxc, --tools and --bin')
    data = (args.fxc/'rage_postfx.fxc').read_bytes()
    if args.linked:
        from gpu_shader import validate
        if sha256(args.linked.read_bytes()).hexdigest() != '27540003fbf2caf7f1a2fc02f25cd1f4bfb26965ba17f4caecd58b8b4a1ddcfd':
            raise ValueError('expected captured DXVK 19ed75f PS12')
        validate(args.bin, args.linked)
        prove_select(subprocess.check_output([args.bin/'spirv-dis', args.linked], text=True), 79)
    with tempfile.TemporaryDirectory() as td:
        for slot in SLOTS if args.audit_family else [12]:
            verify(args, data, slot, Path(td))


if __name__ == '__main__':
    main()
