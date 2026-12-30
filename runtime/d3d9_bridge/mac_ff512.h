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

// A cut from the trial apartment to the street carries the previous view's
// luminance. During the existing fade only, let FF PS5 use the current view.
// The compiled shader and its history targets stay intact.
static std::atomic<unsigned> ff_meter_frames{0};
extern "C" unsigned gta4_ff_meter_view(unsigned frames) {
    return ff_meter_frames.exchange(frames, std::memory_order_acq_rel);
}

static bool ff_meter_quad(IDirect3DDevice9 *dev) {
    unsigned n = ff_meter_frames.load(std::memory_order_acquire);
    if (!n) return false;
    static std::atomic<unsigned> last_frame{0};
    unsigned frame = g_dxvk_frame_seq.load(std::memory_order_relaxed);
    if (frame == last_frame.load(std::memory_order_relaxed)) return false;
    D3DVIEWPORT9 vp{};
    fold_batch::Ref<IDirect3DPixelShader9> ps;
    if (FAILED(dev->GetViewport(&vp)) || vp.Width != 1 || vp.Height != 1 ||
        FAILED(dev->GetPixelShader(&ps.p)) ||
        !fold_batch::matches(ps.p, 396, 0x7a43bdec1f98aefbull)) return false;
    float orig[4];
    if (FAILED(dev->GetPixelShaderConstantF(72, orig, 1)) ||
        !(orig[0] >= 1.f && orig[0] < 100.f)) return false;
    // PS5 uses the current luminance directly below one. This is IV's
    // AdaptTime for RAIN at 21:49, not a change to the timecycle table.
    const float current[4] = {.8f, orig[1], orig[2], orig[3]};
    if (FAILED(dev->SetPixelShaderConstantF(72, current, 1))) return false;
    HRESULT draw = dev->DrawPrimitive(D3DPT_TRIANGLELIST, 0, 2);
    HRESULT restore = dev->SetPixelShaderConstantF(72, orig, 1);
    last_frame.store(frame, std::memory_order_relaxed);
    if (SUCCEEDED(draw) && SUCCEEDED(restore))
        ff_meter_frames.compare_exchange_strong(n, n-1, std::memory_order_acq_rel);
    fprintf(stderr, "IvTrial: meter_view frame=%u adapt=%.8g draw=%x restore=%x\n",
            frame, orig[0], unsigned(draw), unsigned(restore));
    return SUCCEEDED(draw);
}

static bool ff_intercept_quad(IDirect3DDevice9 *dev) {
    const unsigned stage = ff_draw_take();
    if (!stage) return ff_meter_quad(dev);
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
                    "scene_h=%u scene_m=%u base_h=%u base_m=%u exposure=%.8g texture=%u aniso=%u\n",
                    ff::post.draws, ff::post.copies, ff::post.failed, ps[0][3], ps[0][2], ps[8][2],
                    ps[9][0], ps[11][2], ps[12][0], ps[14][0], ps[14][3],
                    ps[1][1], ps[2][0], frame[0][0], ff::post.skies, ff::post.rays, ff::post.aa,
                    ff::post.ambient, ff::post.ao.deferred, ps[8][3], ps[9][1], ps[9][2],
                    rd32(GVA(FF_BIND_PS218)), gta4_ff_scene_clock(),
                    rd32(GVA(FF_GAME_HOUR)), rd32(GVA(FF_GAME_MINUTE)),
                    rd32(GVA(FF_GAME_HOUR - FF_GAME_CLOCK_DELTA)),
                    rd32(GVA(FF_GAME_MINUTE - FF_GAME_CLOCK_DELTA)), ps[13][0],
                    rd32(GVA(FF_PREF_TEXTURE_QUALITY)), rd32(GVA(FF_PREF_ANISO_QUALITY)));
        }
    }
    return handled;
}
