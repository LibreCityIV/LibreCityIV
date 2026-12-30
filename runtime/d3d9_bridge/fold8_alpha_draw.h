#pragma once

// Include after d3d9.h. The caller selects the shaders and checks draw state.
#include <bit>
#include <cstdint>
#include <utility>

namespace fold_alpha {

struct Sample {
    IDirect3DVertexBuffer9 *vb;
    IDirect3DIndexBuffer9 *ib;
    IDirect3DBaseTexture9 *s0;
    uint32_t reasons, stride, color_offset, color_type, format, width, height, levels, usage, address, filters;
    float fade;
};

// Zero means the requested metadata was available and the layout matched.
// It says nothing about alpha contents, DXVK's active Fetch4 mask or ATOC.
enum Reason : uint32_t {
    NoDevice       = 1u << 0,
    NoVertexBuffer = 1u << 1,
    BadOffset      = 1u << 2,
    BadStride      = 1u << 3,
    BadFrequency   = 1u << 4,
    NoIndexBuffer  = 1u << 5,
    BadIndexFormat = 1u << 6,
    BadDeclaration = 1u << 7,
    BadColor       = 1u << 8,
    NoTexture      = 1u << 9,
    Not2D          = 1u << 10,
    BadLevel       = 1u << 11,
    BadAddress     = 1u << 12,
    BadFilter      = 1u << 13,
    BadFade        = 1u << 14,
};

namespace detail {
template<class T> struct Ref {
    T *p = nullptr;
    ~Ref() { if (p) p->Release(); }
};

inline void color(IDirect3DDevice9 *device, Sample &s) noexcept {
    Ref<IDirect3DVertexDeclaration9> decl;
    // DXVK copies the entire immutable declaration regardless of input capacity.
    UINT count = 0;
    if (FAILED(device->GetVertexDeclaration(&decl.p)) || !decl.p ||
        FAILED(decl.p->GetDeclaration(nullptr, &count)) || !count || count > MAXD3DDECLLENGTH + 1) {
        s.reasons |= BadDeclaration;
        return;
    }
    D3DVERTEXELEMENT9 elements[MAXD3DDECLLENGTH + 1]{};
    UINT actual = count;
    if (FAILED(decl.p->GetDeclaration(elements, &actual)) || actual != count ||
        elements[count - 1].Stream != 0xff || elements[count - 1].Type != D3DDECLTYPE_UNUSED) {
        s.reasons |= BadDeclaration;
        return;
    }
    bool found = false;
    for (UINT i = 0; i + 1 < count; ++i) {
        const auto &e = elements[i];
        if (e.Stream == 0xff) {
            s.reasons |= BadDeclaration;
            break;
        }
        if (e.Usage != D3DDECLUSAGE_COLOR || e.UsageIndex != 0) continue;
        if (found) {
            s.reasons |= BadColor;
            break;
        }
        found = true;
        s.color_offset = e.Offset;
        s.color_type = e.Type;
        if (e.Stream != 0 || e.Method != D3DDECLMETHOD_DEFAULT || e.Type != D3DDECLTYPE_D3DCOLOR ||
            (s.stride && s.color_offset + 4 > s.stride)) s.reasons |= BadColor;
    }
    if (!found) s.reasons |= BadColor;
}

inline void texture(Sample &s) noexcept {
    s.levels = s.s0->GetLevelCount();
    if (!s.levels) s.reasons |= BadLevel;
    if (s.s0->GetType() != D3DRTYPE_TEXTURE) {
        s.reasons |= Not2D;
        return;
    }
    D3DSURFACE_DESC d{};
    if (FAILED(static_cast<IDirect3DTexture9 *>(s.s0)->GetLevelDesc(0, &d))) {
        s.reasons |= BadLevel;
        return;
    }
    s.format = uint32_t(d.Format);
    s.width = d.Width;
    s.height = d.Height;
    s.usage = d.Usage;
    if (!s.width || !s.height || d.Format == D3DFMT_UNKNOWN) s.reasons |= BadLevel;
}
} // namespace detail

// Borrowed pointers are valid through the single non-throwing callback only.
template<class F> inline void observe(IDirect3DDevice9 *device, F&& callback) noexcept {
    Sample s{};
    detail::Ref<IDirect3DVertexBuffer9> vb;
    detail::Ref<IDirect3DIndexBuffer9> ib;
    detail::Ref<IDirect3DBaseTexture9> tex;
    if (!device) {
        s.reasons = NoDevice;
    } else {
        UINT offset = 0, stride = 0, freq = 0;
        if (SUCCEEDED(device->GetStreamSource(0, &vb.p, &offset, &stride))) {
            s.vb = vb.p;
            s.stride = stride;
            if (offset) s.reasons |= BadOffset;
            if (stride != 36 && stride != 52) s.reasons |= BadStride;
        }
        if (!s.vb) s.reasons |= NoVertexBuffer;
        if (FAILED(device->GetStreamSourceFreq(0, &freq)) || freq != 1) s.reasons |= BadFrequency;
        detail::color(device, s);

        if (SUCCEEDED(device->GetIndices(&ib.p))) s.ib = ib.p;
        D3DINDEXBUFFER_DESC index{};
        if (!s.ib) s.reasons |= NoIndexBuffer;
        else if (FAILED(s.ib->GetDesc(&index)) || index.Format != D3DFMT_INDEX16) s.reasons |= BadIndexFormat;

        if (SUCCEEDED(device->GetTexture(0, &tex.p))) s.s0 = tex.p;
        if (!s.s0) s.reasons |= NoTexture;
        else detail::texture(s);

        // Low to high bytes: U,V,W and MIN,MAG,MIP. 0xff marks an unreadable byte.
        auto sampler = [&](D3DSAMPLERSTATETYPE key, Reason error) -> uint32_t {
            DWORD value = 0;
            if (SUCCEEDED(device->GetSamplerState(0, key, &value)) && value < 0xff) return value;
            s.reasons |= error;
            return 0xff;
        };
        s.address = sampler(D3DSAMP_ADDRESSU, BadAddress);
        s.address |= sampler(D3DSAMP_ADDRESSV, BadAddress) << 8;
        s.address |= sampler(D3DSAMP_ADDRESSW, BadAddress) << 16;
        s.filters = sampler(D3DSAMP_MINFILTER, BadFilter);
        s.filters |= sampler(D3DSAMP_MAGFILTER, BadFilter) << 8;
        s.filters |= sampler(D3DSAMP_MIPFILTER, BadFilter) << 16;

        float c39[4]{};
        if (FAILED(device->GetPixelShaderConstantF(39, c39, 1))) s.reasons |= BadFade;
        else {
            s.fade = c39[0];
            if ((std::bit_cast<uint32_t>(s.fade) & 0x7f800000u) == 0x7f800000u) s.reasons |= BadFade;
        }
    }
    std::forward<F>(callback)(std::as_const(s));
}
} // namespace fold_alpha
