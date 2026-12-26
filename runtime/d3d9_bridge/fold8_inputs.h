#pragma once

// This path observes the game's depth-copy and backdrop without replay.
// Only the pinned DXVK implementation permits these INTZ texture readbacks.
#include "d3d9_ctab.h"

namespace fold_trace::sky {
inline void inputs(IDirect3DDevice9 *dev, Word ordinal) {
    for (Word i = 0; i <= 16; ++i) {
        const bool ps = i == 16;
        const Word reg = ps ? 66 : i;
        float actual[4]{}, cached[4]{};
        const HRESULT hr = ps ? dev->GetPixelShaderConstantF(reg, actual, 1)
                              : dev->GetVertexShaderConstantF(reg, actual, 1);
        gta4_d3d9_get_shader_const_f(ps, reg, cached, 1);
        using draw_detail::bits;
        event("inputs.register", Word(hr), {ordinal, Word(ps), reg,
              bits(actual[0]), bits(actual[1]), bits(actual[2]), bits(actual[3]),
              bits(cached[0]), bits(cached[1]), bits(cached[2]), bits(cached[3])});
    }
    IDirect3DVertexDeclaration9 *decl = nullptr;
    if (SUCCEEDED(dev->GetVertexDeclaration(&decl)) && decl) {
        D3DVERTEXELEMENT9 elements[MAXD3DDECLLENGTH+1]{};
        UINT size = MAXD3DDECLLENGTH+1;
        if (SUCCEEDED(decl->GetDeclaration(elements, &size))) {
            for (UINT i = 0; i < size && i <= MAXD3DDECLLENGTH; ++i) {
                const auto &e = elements[i];
                if (e.Stream == 0xff) break;
                event("inputs.element", 0, {ordinal, e.Stream,e.Offset,e.Type,e.Usage,e.UsageIndex});
            }
        }
        decl->Release();
    }
    IDirect3DVertexBuffer9 *vb = nullptr;
    UINT offset = 0, stride = 0;
    if (FAILED(dev->GetStreamSource(0, &vb, &offset, &stride)) || !vb) return;
    D3DVERTEXBUFFER_DESC desc{};
    void *data = nullptr;
    if (SUCCEEDED(vb->GetDesc(&desc)) && stride == 36 && offset <= desc.Size &&
        desc.Size - offset >= stride*6) {
        HRESULT hr = vb->Lock(offset, stride*6, &data, D3DLOCK_READONLY);
        if (SUCCEEDED(hr)) {
            for (Word i = 0; i < 6; ++i) {
                Word v[9];
                std::memcpy(v, static_cast<uint8_t *>(data) + i*stride, sizeof(v));
                event("inputs.v", 0, {ordinal,i,v[0],v[1],v[2],v[3],v[4],v[5],v[6],v[7],v[8]});
            }
            hr = vb->Unlock();
        }
        event("inputs.stream", Word(hr), {ordinal,id(vb),offset,stride});
    }
    vb->Release();
}

inline void depth(IDirect3DDevice9 *dev, Word ordinal, Word stage) {
    Surface s;
    if (stage == 0) {
        IDirect3DBaseTexture9 *tex = nullptr;
        if (SUCCEEDED(dev->GetTexture(0,&tex)) && tex) {
            if (tex->GetType() == D3DRTYPE_TEXTURE)
                static_cast<IDirect3DTexture9 *>(tex)->GetSurfaceLevel(0,&s.p);
            tex->Release();
        }
    } else dev->GetDepthStencilSurface(&s.p);
    D3DSURFACE_DESC d{};
    D3DLOCKED_RECT lock{};
    HRESULT hr = D3DERR_INVALIDCALL;
    if (s.p && SUCCEEDED(s.p->GetDesc(&d)) && d.Width == 2040 && d.Height == 1540 &&
        Word(d.Format) == MAKEFOURCC('I','N','T','Z') && d.MultiSampleType == D3DMULTISAMPLE_NONE)
        hr = s.p->LockRect(&lock, nullptr, D3DLOCK_READONLY);
    if (SUCCEEDED(hr)) {
        const auto name = writer.stem + "-" + std::to_string(ordinal) + "-" + std::to_string(stage) + ".z24";
        // DXVK packs INTZ as D24S8 in its compute copy, even on a D32S8 GPU image.
        FILE *f = (lock.Pitch == int(d.Width*4) || lock.Pitch == int(d.Width*8)) ? std::fopen(name.c_str(), "wb") : nullptr;
        const size_t count = size_t(d.Width)*d.Height;
        const bool saved = f && std::fwrite(lock.pBits, 4, count, f) == count;
        const bool closed = f && !std::fclose(f);
        hr = s.p->UnlockRect();
        if (!saved || !closed) hr = E_FAIL;
    }
    event("inputs.z", Word(hr), {ordinal,stage,id(s.p),d.Width,d.Height,Word(d.Format),Word(lock.Pitch)});
}

// The original pass writes the whole DS with ALWAYS and REPLACE. The
// third draw restores it. Only substitute the source of the reciprocal size.
inline void control(IDirect3DDevice9 *dev, Word current, Word ordinal) {
    draw_detail::Snapshot snap{dev,current};
    if (snap.rs(D3DRS_ZENABLE) != D3DZB_TRUE || !snap.rs(D3DRS_ZWRITEENABLE) ||
        snap.rs(D3DRS_ZFUNC) != D3DCMP_ALWAYS || !snap.rs(D3DRS_STENCILENABLE) ||
        snap.rs(D3DRS_STENCILFUNC) != D3DCMP_ALWAYS || snap.rs(D3DRS_STENCILPASS) != D3DSTENCILOP_REPLACE ||
        snap.rs(D3DRS_COLORWRITEENABLE) || snap.surface(1).token || snap.surface(2).token ||
        snap.surface(3).token || snap.error) return;
    IDirect3DPixelShader9 *ps = nullptr, *variant = nullptr;
    if (FAILED(dev->GetPixelShader(&ps)) || !ps) return;
    DWORD program[85]{};
    UINT size = sizeof(program);
    float c[4]{};
    HRESULT hr = ps->GetFunction(program,&size);
    if (SUCCEEDED(hr) && size == sizeof(program) && program[0] == D3DPS_VERSION(3,0) &&
        SUCCEEDED(dev->GetPixelShaderConstantF(66,c,1))) {
        // Def c66 with precisely the float32 values DXVK reports. No stored game code.
        const DWORD def[] = {0x05000051u,0xa00f0042u,draw_detail::bits(c[0]),
            draw_detail::bits(c[1]),draw_detail::bits(c[2]),draw_detail::bits(c[3])};
        std::vector<DWORD> shader(program, program+85);
        shader.insert(shader.begin()+1,def,def+6);
        hr = dev->CreatePixelShader(shader.data(), &variant);
        if (SUCCEEDED(hr) && variant) {
            const auto execute = [&](IDirect3DPixelShader9 *use, Word stage) {
                HRESULT res = dev->SetPixelShader(use);
                if (SUCCEEDED(res)) {
                    const auto mark = marker();
                    if (mark) mark(current, ordinal);
                    res = dev->DrawPrimitive(D3DPT_TRIANGLELIST, 0, 2);
                    if (mark) mark(0,0);
                    if (SUCCEEDED(res)) depth(dev,ordinal,stage);
                }
                event("inputs.repeat",Word(res),{ordinal,stage,id(use)});
            };
            execute(variant,3);
            if (writer.coords && program[77] == 0x03000042u && program[83] == 0x80000000u) {
                // Remove the single texld and send each coordinate to oDepth
                // directly. Keep the original program's c66 lookup for 5,6.
                const auto run = [&](const std::vector<DWORD> &code, Word phase) {
                    IDirect3DPixelShader9 *test = nullptr;
                    const HRESULT status = dev->CreatePixelShader(code.data(),&test);
                    if (SUCCEEDED(status) && test) {
                        execute(test,phase);
                        test->Release();
                    } else event("inputs.create",Word(status),{ordinal,phase});
                };
                std::vector<DWORD> uv(program,program+85);
                uv.erase(uv.begin()+77,uv.begin()+81);
                run(uv,5);
                uv[79] = 0x80550000u; // r0.y
                run(uv,6);
                // Replace reciprocal size with one. Normalized coordinates
                // should clamp to the far edge. Pixel offsets would not.
                shader[5] = shader[6] = draw_detail::bits(1.0f);
                run(shader,7);
            }
            execute(ps,4);
            variant->Release();
        }
    }
    event("inputs.control",Word(hr),{ordinal,size,id(ps)});
    ps->Release();
}
} // namespace fold_trace::sky
