/* Private to dxvk_backend.cpp. Restore the SDK6 target lookup and sky
 * pass for the verified desktop pack. The CE render targets own the COM
 * resources. The guest still schedules and scopes the draw calls. */
#pragma once
#include "iv_ce_bindings.h"

extern "C" int gta4_ff_scene_clock(void);

static IDirect3DTexture9 *ff_texture(uint32_t rt) {
    ObjEntry entry;
    return rt && lookup_entry(ff::targets::texture(rt), &entry) && entry.kind == GTA4_D3D9_KIND_TEXTURE
        ? static_cast<IDirect3DTexture9 *>(entry.ptr) : nullptr;
}

extern "C" void ff_ambient_occlusion(void) {
    auto *dev = g_active_device.load(std::memory_order_acquire);
    if (!dev) return;
    const auto deferred = ff::post.ao.deferred;
    if (ff::post.ao.apply(dev, ff_texture(ff::targets::log_depth()), ff_texture(ff::targets::specular()),
                          ff::targets::viewport(), ff_ce.settings, ff_resource))
        ++ff::post.ambient;
    else if (ff::post.ao.deferred == deferred) ++ff::post.failed;
}

extern "C" void ff_draw_sky(CPU *c, void (*draw)(CPU *)) {
    auto *dev = g_active_device.load(std::memory_order_acquire);
    auto *diffuse = ff_texture(ff::targets::diffuse());
    if (!dev || !diffuse) return;
    fold_batch::Ref<IDirect3DSurface9> surface, old;
    fold_batch::Ref<IDirect3DPixelShader9> ps;
    HRESULT hr = dev->GetRenderTarget(1, &old.p);
    if ((FAILED(hr) && hr != D3DERR_NOTFOUND) || FAILED(dev->GetPixelShader(&ps.p)) ||
        FAILED(diffuse->GetSurfaceLevel(0, &surface.p)) ||
        FAILED(dev->SetRenderTarget(1, surface.p))) return;
    // 00FA9070 ends in ret 0x18. Pass a copy of the six guest arguments
    // and restore the caller for the normal sky draw at 0174C75F.
    unsigned char registers[offsetof(CPU, ic)];
    std::memcpy(registers, c, sizeof registers);
    c->esp -= 32;
    std::memcpy(GTA4_PTR(c->esp), GTA4_PTR(c->esp + 32), 24);
    push32(c, 0x0174C764);
    draw(c);
    std::memcpy(c, registers, sizeof registers);
    dev->SetPixelShader(ps.p);
    dev->SetRenderTarget(1, old.p);
    ++ff::post.skies;
}

static bool ff_intercept_quad(IDirect3DDevice9 *dev) {
    const unsigned stage = ff_draw_take();
    if (!stage) return false;
    const bool sun = stage == FF_POST && ff_ce.settings.sun_shafts;
    const bool handled = ff::post.draw(dev, stage, sun ? ff_texture(ff::targets::diffuse()) : nullptr,
                                       sun ? ff_texture(ff::targets::screen()) : nullptr);
    if (handled && stage == FF_POST) ff::xenon.request(dev);
    // Sample the active device after restore. A valid FXC alone says nothing
    // about the viewport or lighting constants reaching the submitted draws.
    if (handled && ff::post.draws % 120 == 1) {
        float frame[16][4]{};
        if (SUCCEEDED(dev->GetPixelShaderConstantF(208, frame[0], 16))) {
            const auto ps = frame + 1; // indexed relative to c209, depth
            fprintf(stderr, "[FF512] post=%u depth=%u failed=%u clip=%.6g ratio=%.6g "
                    "tone=%.6g softness=%.6g unclamp=%.6g filter=%.6g tree=%.6g night=%.6g "
                    "volume=%.6g density=%.6g sunlight=%.6g sky=%u rays=%u aa=%u ao=%u deferred=%u "
                    "no_shift=%.6g bias=%.6g chss=%.6g shadows=%u clock=%d "
                    "scene_h=%u scene_m=%u base_h=%u base_m=%u exposure=%.8g\n",
                    ff::post.draws, ff::post.copies, ff::post.failed, ps[0][3], ps[0][2], ps[8][2],
                    ps[9][0], ps[11][2], ps[12][0], ps[14][0], ps[14][3],
                    ps[1][1], ps[2][0], frame[0][0], ff::post.skies, ff::post.rays, ff::post.aa,
                    ff::post.ambient, ff::post.ao.deferred, ps[8][3], ps[9][1], ps[9][2],
                    rd32(GVA(FF_BIND_PS218)), gta4_ff_scene_clock(),
                    rd32(GVA(FF_GAME_HOUR)), rd32(GVA(FF_GAME_MINUTE)),
                    rd32(GVA(FF_GAME_HOUR - FF_GAME_CLOCK_DELTA)),
                    rd32(GVA(FF_GAME_MINUTE - FF_GAME_CLOCK_DELTA)), ps[13][0]);
        }
    }
    return handled;
}
