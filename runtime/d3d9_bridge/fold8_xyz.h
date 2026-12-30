#pragma once

// Metadata only, alongside FoldInputs. No vertex or index data leaves the
// upload callback. Callers verify the shader pair, other streams and targets.
#include "fold8_alpha_draw.h"

namespace fold_alpha {
struct Position {
    IDirect3DVertexBuffer9 *vb=nullptr;
    IDirect3DIndexBuffer9 *ib=nullptr;
    IDirect3DVertexDeclaration9 *decl=nullptr;
    uint32_t reasons=0, stride=0, offset=~0u, type=~0u;
};

inline bool layout(Position &s) {
    UINT count=0;
    if (!s.decl || FAILED(s.decl->GetDeclaration(nullptr,&count)) ||
        count<2 || count>MAXD3DDECLLENGTH+1) return false;
    D3DVERTEXELEMENT9 elements[MAXD3DDECLLENGTH+1]{};
    UINT actual=count;
    if (FAILED(s.decl->GetDeclaration(elements,&actual)) || actual!=count ||
        elements[count-1].Stream!=0xff || elements[count-1].Type!=D3DDECLTYPE_UNUSED) return false;
    bool found=false;
    for (UINT i=0;i+1<count;++i) {
        const auto &e=elements[i];
        if (e.Stream || e.Method!=D3DDECLMETHOD_DEFAULT || e.Type>=D3DDECLTYPE_UNUSED) return false;
        if (e.Usage!=D3DDECLUSAGE_POSITION || e.UsageIndex) continue;
        if (found) return false;
        found=true;
        s.offset=e.Offset;
        s.type=e.Type;
    }
    return found && s.type==D3DDECLTYPE_FLOAT3 && !(s.offset%4) && s.offset+12<=s.stride;
}

template<class F> inline void positions(IDirect3DDevice9 *dev,F callback) {
    detail::Ref<IDirect3DVertexBuffer9> vb;
    detail::Ref<IDirect3DIndexBuffer9> ib;
    detail::Ref<IDirect3DVertexDeclaration9> decl;
    Position s;
    if (dev) {
        UINT start=0, stride=0, freq=0;
        if (SUCCEEDED(dev->GetStreamSource(0,&vb.p,&start,&stride))) {
            s.vb=vb.p;
            s.stride=stride;
            if (start) s.reasons|=BadOffset;
            if (stride!=36 && stride!=52 && stride!=68 && stride!=76) s.reasons|=BadStride;
        }
        if (!s.vb) s.reasons|=NoVertexBuffer;
        if (FAILED(dev->GetStreamSourceFreq(0,&freq)) || freq!=1) s.reasons|=BadFrequency;
        if (SUCCEEDED(dev->GetIndices(&ib.p))) s.ib=ib.p;
        D3DINDEXBUFFER_DESC d{};
        if (!s.ib) s.reasons|=NoIndexBuffer;
        else if (FAILED(s.ib->GetDesc(&d)) || d.Format!=D3DFMT_INDEX16) s.reasons|=BadIndexFormat;
        if (SUCCEEDED(dev->GetVertexDeclaration(&decl.p))) s.decl=decl.p;
        if (!layout(s)) s.reasons|=BadDeclaration;
    } else s.reasons|=NoDevice;
    callback(s);
}
} // namespace fold_alpha
