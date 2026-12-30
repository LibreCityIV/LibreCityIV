// macOS diagnostic only. Verify the D3D9 path used by the game before launching CE.
// Run from a writable, isolated directory. The first argument is the absolute
// path to the same Vulkan loader used by the visual bench.
#include <d3d9.h>
#include <SDL.h>
#include <SDL_vulkan.h>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>

static void check(HRESULT hr, const char* op) {
    if (FAILED(hr)) {
        std::fprintf(stderr, "%s failed (0x%08x)\n", op, unsigned(hr));
        std::exit(2);
    }
}
#define D3D(call) check((call), #call)

static constexpr int width = 320;
static constexpr int height = 180;

static void draw(IDirect3DDevice9* dev, float z) {
    struct Vertex { float x, y, z, rhw, u, v; };
    const Vertex quad[] = {
        {80, 45, z, 1, 0, 0}, {240, 45, z, 1, 1, 0},
        {80, 135, z, 1, 0, 1}, {240, 135, z, 1, 1, 1},
    };
    D3D(dev->DrawPrimitiveUP(D3DPT_TRIANGLESTRIP, 2, quad, sizeof(Vertex)));
}

int main(int argc, char** argv) {
    if (argc != 2) {
        std::fprintf(stderr, "Usage: %s /path/to/libvulkan.dylib\n", argv[0]);
        return 2;
    }
    setenv("DXVK_WSI_DRIVER", "SDL2", 1);
    setenv("DXVK_CONFIG", "dxvk.enableGraphicsPipelineLibrary = False; "
           "dxvk.numCompilerThreads = 2; d3d9.deferSurfaceCreation = True", 1);
    if (SDL_Init(SDL_INIT_VIDEO) || SDL_Vulkan_LoadLibrary(argv[1])) {
        std::fprintf(stderr, "SDL Vulkan initialization: %s\n", SDL_GetError());
        return 2;
    }
    SDL_Window* win = SDL_CreateWindow("D3D9 check", 0, 0, width, height,
                                       SDL_WINDOW_HIDDEN | SDL_WINDOW_VULKAN);
    if (!win) {
        std::fprintf(stderr, "SDL window: %s\n", SDL_GetError());
        return 2;
    }
    IDirect3D9* api = Direct3DCreate9(D3D_SDK_VERSION);
    if (!api) {
        std::fprintf(stderr, "Direct3DCreate9 failed\n");
        return 2;
    }
    D3DPRESENT_PARAMETERS pp{};
    pp.BackBufferWidth = width;
    pp.BackBufferHeight = height;
    pp.BackBufferCount = 1;
    pp.BackBufferFormat = D3DFMT_X8R8G8B8;
    pp.Windowed = TRUE;
    pp.hDeviceWindow = reinterpret_cast<HWND>(win);
    pp.EnableAutoDepthStencil = TRUE;
    pp.AutoDepthStencilFormat = D3DFMT_D24S8;
    pp.SwapEffect = D3DSWAPEFFECT_DISCARD;
    pp.PresentationInterval = D3DPRESENT_INTERVAL_IMMEDIATE;
    IDirect3DDevice9* dev = nullptr;
    D3D(api->CreateDevice(0, D3DDEVTYPE_HAL, pp.hDeviceWindow,
                          D3DCREATE_HARDWARE_VERTEXPROCESSING | D3DCREATE_MULTITHREADED,
                          &pp, &dev));

    IDirect3DSurface9 *target = nullptr, *readback = nullptr, *back = nullptr;
    IDirect3DTexture9* texture = nullptr;
    D3D(dev->GetRenderTarget(0, &back));
    D3D(dev->CreateRenderTarget(width, height, D3DFMT_A16B16G16R16F,
                                D3DMULTISAMPLE_NONE, 0, FALSE, &target, nullptr));
    D3D(dev->CreateOffscreenPlainSurface(width, height, D3DFMT_A16B16G16R16F,
                                         D3DPOOL_SYSTEMMEM, &readback, nullptr));
    D3D(dev->CreateTexture(1, 1, 1, 0, D3DFMT_A8R8G8B8, D3DPOOL_MANAGED, &texture, nullptr));
    D3DLOCKED_RECT lock{};
    D3D(texture->LockRect(0, &lock, nullptr, 0));
    const unsigned pixel = D3DCOLOR_ARGB(128, 255, 0, 0);
    std::memcpy(lock.pBits, &pixel, sizeof(pixel));
    D3D(texture->UnlockRect(0));
    D3D(dev->SetRenderTarget(0, target));
    D3D(dev->Clear(0, nullptr, D3DCLEAR_TARGET | D3DCLEAR_ZBUFFER | D3DCLEAR_STENCIL,
                   D3DCOLOR_ARGB(255, 0, 0, 255), 1.0f, 0));
    D3D(dev->BeginScene());
    D3D(dev->SetFVF(D3DFVF_XYZRHW | D3DFVF_TEX1));
    D3D(dev->SetTexture(0, texture));
    D3D(dev->SetRenderState(D3DRS_LIGHTING, FALSE));
    D3D(dev->SetRenderState(D3DRS_CULLMODE, D3DCULL_NONE));
    D3D(dev->SetRenderState(D3DRS_ALPHABLENDENABLE, TRUE));
    D3D(dev->SetRenderState(D3DRS_SRCBLEND, D3DBLEND_SRCALPHA));
    D3D(dev->SetRenderState(D3DRS_DESTBLEND, D3DBLEND_INVSRCALPHA));
    D3D(dev->SetRenderState(D3DRS_ZENABLE, D3DZB_TRUE));
    D3D(dev->SetRenderState(D3DRS_STENCILENABLE, TRUE));
    D3D(dev->SetRenderState(D3DRS_STENCILREF, 1));
    D3D(dev->SetRenderState(D3DRS_STENCILPASS, D3DSTENCILOP_REPLACE));
    draw(dev, 0.5f);
    draw(dev, 0.9f); // Must fail the depth test, or red will increase.
    D3D(dev->SetRenderState(D3DRS_STENCILFUNC, D3DCMP_NOTEQUAL));
    draw(dev, 0.1f); // Must fail the stencil test.
    // The fixed-function quad alone never exercises dxbc-spirv. Render a
    // separate green patch through a minimal ps_3_0 "mov oC0, c0".
    constexpr DWORD ps[] = {D3DPS_VERSION(3, 0), 0x02000001u,
                            0x800f0800u, 0xa0e40000u, D3DPS_END()};
    IDirect3DPixelShader9* shader = nullptr;
    D3D(dev->CreatePixelShader(ps, &shader));
    D3D(dev->SetPixelShader(shader));
    constexpr float color[] = {0.f, 0.5f, 0.f, 1.f};
    D3D(dev->SetPixelShaderConstantF(0, color, 1));
    D3D(dev->SetRenderState(D3DRS_STENCILFUNC, D3DCMP_EQUAL));
    const RECT patch{90, 60, 110, 80};
    D3D(dev->SetScissorRect(&patch));
    D3D(dev->SetRenderState(D3DRS_SCISSORTESTENABLE, TRUE));
    draw(dev, 0.1f);
    D3D(dev->SetRenderState(D3DRS_SCISSORTESTENABLE, FALSE));
    D3D(dev->SetPixelShader(nullptr));
    shader->Release();
    D3D(dev->EndScene());

    D3D(dev->GetRenderTargetData(target, readback));
    D3D(readback->LockRect(&lock, nullptr, D3DLOCK_READONLY));
    auto sample = [&](int x, int y, int channel) {
        __fp16 value;
        std::memcpy(&value, static_cast<char*>(lock.pBits) + y * lock.Pitch + x * 8 + channel * 2,
                    sizeof(value));
        return float(value);
    };
    const float r = sample(160, 90, 0), b = sample(160, 90, 2);
    const float corner_r = sample(10, 10, 0), corner_b = sample(10, 10, 2);
    const float green = sample(100, 70, 1);
    D3D(readback->UnlockRect());
    D3D(dev->SetRenderTarget(0, back));
    D3D(dev->StretchRect(target, nullptr, back, nullptr, D3DTEXF_NONE));
    D3D(dev->Present(nullptr, nullptr, nullptr, nullptr));
    D3D(dev->SetTexture(0, nullptr));
    texture->Release();
    readback->Release();
    target->Release();
    back->Release();
    dev->Release();
    api->Release();
    SDL_DestroyWindow(win);
    SDL_Quit();
    const bool match = std::fabs(r - 0.5f) < 0.01f && std::fabs(b - 0.5f) < 0.01f &&
                       corner_r == 0.0f && corner_b == 1.0f && std::fabs(green - 0.5f) < 0.01f;
    std::printf("D3D9 ps_3_0 green %.5f\n", green);
    std::printf("D3D9 FP16 + alpha + D24S8 + Present, center RB %.5f %.5f, corner RB %.5f %.5f, %s\n",
                r, b, corner_r, corner_b, match ? "PASS" : "FAIL");
    return match ? 0 : 1;
}
