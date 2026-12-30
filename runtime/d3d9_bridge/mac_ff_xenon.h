#pragma once
// Private Mac comparison for FF 5.1.2 ConsoleGamma_Dither, resource 134.
// The pack contains the original Xenon PS, never an executable module.
// Run on the backbuffer at EndScene, after the last CE draw including UI.
extern "C" int gta4_mac_xenon_code(void **code);

namespace ff {
struct Xenon {
    Target scene;
    IDirect3DPixelShader9 *shader = nullptr;
    IDirect3DDevice9 *owner = nullptr;
    D3DSURFACE_DESC size{};
    bool checked = false, pending = false;
    unsigned submitted = 0, draws = 0, failed = 0;

    void report() const {
        fprintf(stderr, "[FF512] xenon=%u submitted=%u failed=%u size=%ux%u\n",
                draws, submitted, failed, size.Width, size.Height);
    }

    void reset() {
        if (submitted || failed) report();
        release(shader);
        scene.clear();
        *this = Xenon{};
    }

    void request(IDirect3DDevice9 *d) {
        if (owner && owner != d) reset();
        if (!checked) {
            checked = true;
            void *code = nullptr;
            int found = gta4_mac_xenon_code(&code);
            if (!found) return;
            if (found < 0 || !ff_ce.x360_gamma || !code ||
                FAILED(d->CreatePixelShader(static_cast<const DWORD *>(code), &shader)) || !shader) {
                ++failed;
                report();
            }
            free(code);
            owner = d;
        }
        if (!shader || failed) return;
        ++submitted;
        if (pending) ++failed;
        pending = true;
    }

    bool draw(IDirect3DDevice9 *d, IDirect3DSurface9 *rt) {
        D3DSURFACE_DESC desc{};
        if (!rt || FAILED(rt->GetDesc(&desc)) || !desc.Width || !desc.Height ||
            (desc.Format != D3DFMT_A8R8G8B8 && desc.Format != D3DFMT_X8R8G8B8)) return false;
        if (size.Width != desc.Width || size.Height != desc.Height || size.Format != desc.Format) {
            scene.clear();
            size = desc;
        }
        if (!scene.ensure(d, {size.Width, size.Height, size.Format}) ||
            FAILED(d->StretchRect(rt, nullptr, scene.rt, nullptr, D3DTEXF_POINT))) return false;
        for (unsigned i = 1; i < 4; ++i)
            if (FAILED(d->SetRenderTarget(i, nullptr))) return false;

        // POSITIONT uses D3D9's transformed vertex path. Match FF's half
        // pixel offset, linear clamp sampling and unconverted output.
        const float w = float(size.Width), h = float(size.Height);
        const float screen[] = {w, h, 1/w, 1/h};
        const D3DVIEWPORT9 vp = {0, 0, size.Width, size.Height, 0.f, 1.f};
        struct Vertex { float x, y, z, rhw, u, v; };
        const Vertex quad[] = {{-.5f,-.5f,0,1,0,0}, {-.5f,h-.5f,0,1,0,1},
                               {w-.5f,-.5f,0,1,1,0}, {w-.5f,h-.5f,0,1,1,1}};
        for (auto flag : {D3DRS_ZENABLE, D3DRS_ZWRITEENABLE, D3DRS_ALPHABLENDENABLE,
                          D3DRS_ALPHATESTENABLE, D3DRS_STENCILENABLE, D3DRS_SCISSORTESTENABLE,
                          D3DRS_SRGBWRITEENABLE, D3DRS_FOGENABLE, D3DRS_CLIPPLANEENABLE})
            if (FAILED(d->SetRenderState(flag, 0))) return false;
        for (auto field : {D3DSAMP_MINFILTER, D3DSAMP_MAGFILTER, D3DSAMP_MIPFILTER})
            if (FAILED(d->SetSamplerState(0, field, D3DTEXF_LINEAR))) return false;
        return SUCCEEDED(d->SetViewport(&vp)) && SUCCEEDED(d->SetDepthStencilSurface(nullptr)) &&
               SUCCEEDED(d->SetRenderState(D3DRS_COLORWRITEENABLE, 15)) &&
               SUCCEEDED(d->SetRenderState(D3DRS_CULLMODE, D3DCULL_NONE)) &&
               SUCCEEDED(d->SetSamplerState(0, D3DSAMP_ADDRESSU, D3DTADDRESS_CLAMP)) &&
               SUCCEEDED(d->SetSamplerState(0, D3DSAMP_ADDRESSV, D3DTADDRESS_CLAMP)) &&
               SUCCEEDED(d->SetSamplerState(0, D3DSAMP_SRGBTEXTURE, 0)) &&
               SUCCEEDED(d->SetVertexShader(nullptr)) && SUCCEEDED(d->SetStreamSourceFreq(0, 1)) &&
               SUCCEEDED(d->SetFVF(D3DFVF_XYZRHW | D3DFVF_TEX1)) &&
               SUCCEEDED(d->SetTexture(0, scene.tex)) && SUCCEEDED(d->SetPixelShader(shader)) &&
               SUCCEEDED(d->SetPixelShaderConstantF(44, screen, 1)) &&
               SUCCEEDED(d->DrawPrimitiveUP(D3DPT_TRIANGLESTRIP, 2, quad, sizeof(Vertex)));
    }

    void end(IDirect3DDevice9 *d) {
        if (!pending || owner != d) return;
        pending = false;
        D3DState state;
        IDirect3DSurface9 *back = nullptr;
        bool ok = state.capture(d) && SUCCEEDED(d->GetBackBuffer(0, 0, D3DBACKBUFFER_TYPE_MONO, &back)) &&
                  state.rt0() == back && draw(d, back);
        release(back);
        if (!state.restore() || !ok) ++failed;
        else ++draws;
        if (failed || draws % 120 == 1) report();
    }
};
static Xenon xenon;
} // namespace ff
