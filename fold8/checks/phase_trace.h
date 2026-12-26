#pragma once
// Diagnostic copy only. Include after fold8_trace.h and before fold8_draw.h.
// Snapshot guest staging data while it is already valid for the backend's
// upload. No extra buffer mapping, target, replay, or read from a GPU resource.
#include <d3d9.h>
#include <cstring>
#include <memory>
#include <new>

namespace fold_trace::phase {
constexpr Word stride = 108, limit = 512;

struct Pending {
    Word serial = 0, ordinal = 0, token = 0, offset = 0, count = 0;
    std::unique_ptr<unsigned char[]> bytes;
};
inline thread_local Pending pending;

inline void stage(Word token, Word offset, Word size, const void *src) {
    auto &s = pending;
    s.count = 0;
    if (!active() || !src || !token || !size || size % (3 * stride) || size > limit * stride)
        return;
    if (!s.bytes) s.bytes.reset(new (std::nothrow) unsigned char[limit * stride]);
    if (!s.bytes) return;
    s.serial = frame();
    s.ordinal = writer.draws.load();
    s.token = token;
    s.offset = offset;
    s.count = size / stride;
    std::memcpy(s.bytes.get(), src, size);
}

struct Field {
    Word offset = 0, type = 255, width = 0;
    bool add(const D3DVERTEXELEMENT9 &e, unsigned channels) {
        if (width || e.Stream || e.Method != D3DDECLMETHOD_DEFAULT) return false;
        offset = e.Offset;
        type = e.Type;
        switch (type) {
            case D3DDECLTYPE_FLOAT4: width = 16; break;
            case D3DDECLTYPE_FLOAT3: if (channels > 3) return false; width = 12; break;
            case D3DDECLTYPE_FLOAT16_4: width = 8; break;
            default: return false;
        }
        return offset + width <= stride;
    }
    void copy(Word *dst, const unsigned char *v) const {
        std::memcpy(dst, v + offset, width);
    }
};

inline bool samples(Word n, const D3DVERTEXELEMENT9 *elements, UINT size) {
    Field uv, weight, pos;
    for (UINT i = 0; i < size; ++i) {
        const auto &e = elements[i];
        if (e.Stream == 0xff) break;
        if (e.Usage == D3DDECLUSAGE_TEXCOORD && e.UsageIndex == 0 && !uv.add(e, 4)) return false;
        if (e.Usage == D3DDECLUSAGE_TEXCOORD && e.UsageIndex == 2 && !weight.add(e, 3)) return false;
        if (e.Usage == D3DDECLUSAGE_POSITION && e.UsageIndex == 0 && !pos.add(e, 3)) return false;
    }
    const auto &s = pending;
    if (!uv.width || !weight.width || !pos.width) return false;
    event("phase.layout", 0, {n, s.token, s.offset, s.count, uv.offset, uv.type,
                              weight.offset, weight.type, pos.offset, pos.type});
    for (Word i = 0; i < s.count; ++i) {
        const auto *v = s.bytes.get() + i * stride;
        Word a[4]{}, b[4]{}, c[4]{};
        uv.copy(a, v);
        weight.copy(b, v);
        pos.copy(c, v);
        event("phase.v", 0, {n, i, a[0], a[1], a[2], a[3], b[0], b[1], b[2], b[3],
                             c[0], c[1], c[2], c[3]});
    }
    return true;
}

// Only the CTAB scalars that identify this family. One 144-byte record
// per target draw, instead of dumping two register banks for every draw.
template<class Device, class Signature>
inline void constants(Device *dev, const Signature &vs) {
    if (vs.bytes != 6728 || vs.lo != 0x44f2aa5bu || vs.hi != 0x8f93c185u) return;
    float v[12][4]{}, p[7][4]{};
    HRESULT hr = dev->GetVertexShaderConstantF(64, v[0], 12);
    if (SUCCEEDED(hr)) hr = dev->GetPixelShaderConstantF(66, p[0], 7);
    const auto bits = [](float f) {
        Word w;
        std::memcpy(&w, &f, sizeof w);
        return w;
    };
    event("sprite.regs", Word(hr), {writer.draws.load(), bits(v[0][0]), bits(v[1][0]),
          bits(v[2][0]), bits(v[3][0]), bits(v[4][0]), bits(v[5][0]), bits(v[6][0]),
          bits(v[7][0]), bits(v[8][0]), bits(v[9][0]), bits(v[10][0]), bits(v[11][0]),
          bits(p[0][0]), bits(p[6][0])});
}

template<class Declaration, class Signature>
inline void finish(Declaration *decl, const Signature &vs, const Signature &ps) {
    auto &s = pending;
    const Word n = writer.draws.load();
    if (vs.bytes == 6728 && vs.lo == 0x44f2aa5bu && vs.hi == 0x8f93c185u &&
        ps.bytes == 948 && ps.lo == 0x3d1378b0u && ps.hi == 0x994dfbadu) {
        if (!s.count || s.serial != frame() || s.ordinal != n) {
            event("phase.miss", 0, {n, 1});
        } else if (!decl) {
            event("phase.miss", 0, {n, 2});
        } else {
            D3DVERTEXELEMENT9 elements[MAXD3DDECLLENGTH + 1]{};
            UINT size = MAXD3DDECLLENGTH + 1;
            const HRESULT hr = decl->GetDeclaration(elements, &size);
            if (FAILED(hr) || size > MAXD3DDECLLENGTH + 1 || !samples(n, elements, size))
                event("phase.miss", 0, {n, 3});
        }
    }
    s.count = 0;
}
} // namespace fold_trace::phase
