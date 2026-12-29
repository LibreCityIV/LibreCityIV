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
#include <cstdio>
#include <limits.h>
#include <string_view>
#include <sys/stat.h>
#include <unistd.h>
static constexpr bool fold8ForceOriginal = false;
extern "C" __attribute__((visibility("default"))) void fold8_post_init_v1(Fold8Match match) {
  const char* root = std::getenv("GTA4_FOLD_FILES");
  const char* turnip = std::getenv("GTA4_FOLD8_TURNIP");
  constexpr std::string_view lab = "/com.gta4recomp.fold8.lab3/files";
  const std::string_view dir = root ? root : "";
  bool use = false;
  if (match && turnip && !std::strcmp(turnip, "1") && dir.size() >= lab.size()
      && dir.substr(dir.size() - lab.size()) == lab) {
    char path[PATH_MAX];
    struct stat st{};
    const int n = std::snprintf(path, sizeof(path), "%s/fold-ps12", root);
    use = n > 0 && size_t(n) < sizeof(path) && !::lstat(path, &st)
       && S_ISREG(st.st_mode) && st.st_uid == ::getuid() && st.st_nlink == 1 && st.st_size == 0;
    __android_log_print(ANDROID_LOG_INFO, "Fold8Post", "PS12 requested=%d", int(use));
  }
  fold8Match.store(use ? match : nullptr);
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


def install(root, *, game=False):
    create = creation(*PS12)
    root = root.resolve()
    folder = (root / 'src/d3d9').resolve()
    if root.is_relative_to(HERE.parents[1]) or not folder.is_relative_to(root):
        raise ValueError('expected a private DXVK source tree outside the clone')
    src = {}
    for name, digest in VERSION.items():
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
    src['d3d9_device.cpp'] = device[:pos] + DRAW + device[pos:]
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
