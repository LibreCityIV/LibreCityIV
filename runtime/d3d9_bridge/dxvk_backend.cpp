/*
 * runtime/d3d9_bridge/dxvk_backend.cpp
 *
 * Real D3D9 graphics backend powered by dxvk-native (libdxvk_d3d9.so -> Vulkan).
 * Bridges 32-bit guest RAGE D3D9 COM handles, structs, MRT, FP16/INTZ/ATI2,
 * IDirect3DSwapChain9, ANativeWindow surface-generation hot-recreate, and a
 * 16 MiB double-buffered dynamic VB/IB ring staging suballocator to 64-bit
 * dxvk-native interfaces.
 */
#if defined(GTA4_ENABLE_DXVK_NATIVE) || defined(DW8_ENABLE_DXVK_NATIVE)

#include "dxvk_backend.h"
#include "rp6_glyphs.h"
#include "../core/mem.h"
#include "../host/fold8_host.h"

#include <d3d9.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <type_traits>
#include <unordered_map>
#include <vector>

#ifdef __APPLE__
#include <SDL2/SDL.h>
#include <errno.h>
#include <pthread.h>
#include <sys/stat.h>
#include <sys/sysctl.h>
#endif

#ifndef D3DPTFILTERCAPS_MINFPOINT
#define D3DPTFILTERCAPS_MINFPOINT 0x00000100u
#endif
#ifndef D3DPTFILTERCAPS_MAGFPOINT
#define D3DPTFILTERCAPS_MAGFPOINT 0x01000000u
#endif

#ifndef GTA4_FOURCC_INTZ
#define GTA4_FOURCC_INTZ MAKEFOURCC('I', 'N', 'T', 'Z')
#define GTA4_FOURCC_DF24 MAKEFOURCC('D', 'F', '2', '4')
#define GTA4_FOURCC_DF16 MAKEFOURCC('D', 'F', '1', '6')
#define GTA4_FOURCC_RAWZ MAKEFOURCC('R', 'A', 'W', 'Z')
#define GTA4_FOURCC_NULL MAKEFOURCC('N', 'U', 'L', 'L')
#define GTA4_FOURCC_ATI1 MAKEFOURCC('A', 'T', 'I', '1')
#define GTA4_FOURCC_ATI2 MAKEFOURCC('A', 'T', 'I', '2')
#endif

/* Weak optional platform window/lifecycle symbols (also settable via gta4_d3d9_set_window_hooks) */
extern "C" {
#ifdef __APPLE__
__attribute__((weak)) void    *gta4_host_get_native_window(uint32_t guest_hwnd) { (void)guest_hwnd; return nullptr; }
__attribute__((weak)) void     gta4_host_pump_events(void) {}
__attribute__((weak)) int      gta4_sdl_get_desktop_pixel_size(uint32_t *out_w, uint32_t *out_h) {
    (void)out_w; (void)out_h;
    return -1;
}
#else
__attribute__((weak)) void    *gta4_host_get_native_window(uint32_t guest_hwnd);
__attribute__((weak)) void     gta4_host_pump_events(void);
#endif
#ifdef __ANDROID__
__attribute__((weak)) void    *dw8_host_get_native_window(uint32_t guest_hwnd);
__attribute__((weak)) int      gta4_android_begin_present(void);
__attribute__((weak)) void     gta4_android_end_present(void);
__attribute__((weak)) uint32_t gta4_android_get_surface_generation(void);
__attribute__((weak)) int      gta4_android_wait_for_surface(uint32_t timeout_ms);
__attribute__((weak)) int      dw8_android_begin_present(void);
__attribute__((weak)) void     dw8_android_end_present(void);
__attribute__((weak)) uint32_t dw8_android_get_surface_generation(void);
__attribute__((weak)) int      dw8_android_wait_for_surface(uint32_t timeout_ms);
#endif
}

/* Verify ABI assumptions for structs directly copied between 32-bit guest and 64-bit host */
static_assert(sizeof(D3DDISPLAYMODE) == 16, "D3DDISPLAYMODE layout mismatch");
static_assert(sizeof(D3DVIEWPORT9) == 24, "D3DVIEWPORT9 layout mismatch");
static_assert(sizeof(RECT) == 16, "RECT layout mismatch");
static_assert(sizeof(D3DRECT) == 16, "D3DRECT layout mismatch");
static_assert(sizeof(POINT) == 8, "POINT layout mismatch");
static_assert(sizeof(D3DSURFACE_DESC) == 32, "D3DSURFACE_DESC layout mismatch");
static_assert(sizeof(D3DVERTEXBUFFER_DESC) == 24, "D3DVERTEXBUFFER_DESC layout mismatch");
static_assert(sizeof(D3DINDEXBUFFER_DESC) == 20, "D3DINDEXBUFFER_DESC layout mismatch");
static_assert(sizeof(D3DVERTEXELEMENT9) == 8, "D3DVERTEXELEMENT9 layout mismatch");
static_assert(sizeof(D3DMATRIX) == 64, "D3DMATRIX layout mismatch");
static_assert(sizeof(D3DCAPS9) == 304, "D3DCAPS9 layout mismatch");
static_assert(sizeof(D3DVOLUME_DESC) == 28, "D3DVOLUME_DESC layout mismatch");
static_assert(sizeof(D3DBOX) == 24, "D3DBOX layout mismatch");
static_assert(sizeof(D3DGAMMARAMP) == 1536, "D3DGAMMARAMP layout mismatch");

#ifdef GTA4_FOLD8_CE
#ifdef __ANDROID__
#define GTA4_FOLD_ALPHA 1
#endif
#include "fold8_trace.h"
#ifdef GTA4_FOLD_ALPHA
#include "fold8_alpha_observe.h"
#include "fold8_alpha_samples.h"
static_assert(D3DPOOL_SYSTEMMEM==2 && D3DPOOL_DEFAULT==0);
#endif
#include "fold8_draw.h"
#include "fold8_sky.h"
#if defined(GTA4_PASS953) && defined(__ANDROID__)
#include "fold8_ripple_probe.h"
#endif
#include "fold8_batch_dxvk.h"
#include "fold8_submit.h"
#ifdef __ANDROID__
#include "fold8_post_check.h"
#endif

extern "C" void gta4_fold_start(const char *files) {
#ifdef __ANDROID__
    if (fold8_post_init_v1) fold8_post_init_v1(files && *files ? gta4_sha256_matches : nullptr);
#endif
    fold_trace::writer.start(files);
#ifdef GTA4_FOLD_ALPHA
    fold_alpha::session.start(fold_alpha::requested(files),fold_alpha::requested(files,"/fold-xyz"));
#endif
    fold_batch::recorder.start(files);
    fold_batch::gpu.start(files);
}
extern "C" void gta4_fold_action(const char *op, uint32_t first, uint32_t second) {
    fold_trace::writer.action(op, first, second);
}
#ifdef GTA4_PASS953
extern "C" int gta4_pass953_arm(uint32_t game_ms) {
    return fold_trace::writer.pass953(game_ms);
}
#if defined(__ANDROID__) || defined(GTA4_MAC_VISUAL)
extern "C" uint32_t gta4_pass953_step(uint32_t game_ms) {
    auto &rec = fold_trace::writer;
    return rec.pass953(game_ms, true) ? rec.first953.load() : 0;
}
#endif
// Schedule the next complete backbuffers. These are colour-only observations,
// distinct from the original three FoldInputs command streams at the gate.
extern "C" uint32_t gta4_pass953_photo(uint32_t slot, uint32_t count) {
    if (slot >= 16 || !count || count > 3) return 0;
    auto &rec = fold_trace::writer;
    std::string prefix;
    uint32_t first;
    {
        std::lock_guard<std::mutex> hold(rec.mutex);
        if (!rec.enabled.load() || !rec.frames || rec.commands || rec.remaining) return 0;
        first = rec.next + 1;
        prefix = rec.directory + "/shot-" + std::to_string(slot) + "-";
    }
    for (uint32_t i=0; i<count; ++i) {
        const auto path = prefix + std::to_string(i) + ".p6";
        gta4_dxvk_add_dump_frame(first+i, path.c_str());
    }
    return first;
}
#endif
// The Android bridge deliberately returns D3D_OK on a skipped Present.
// Track the real call separately, without changing the HRESULT seen by CE.
static thread_local uint32_t fold_presented_frame;
extern "C" int gta4_fold_present(uint32_t frame, uint32_t hr, uint32_t draws,
        uint32_t tex, uint32_t vb, uint32_t ib, uint32_t rt, uint32_t vs, uint32_t ps,
        uint64_t states, uint64_t hits, uint64_t constants) {
    const bool called = frame && fold_presented_frame == frame;
    fold_presented_frame = 0;
#ifdef GTA4_FOLD_ALPHA
    auto boundary=fold_batch::gpu.observeBoundary();
#endif
    fold_trace::writer.presented(frame, hr, {draws, tex, vb, ib, rt, vs, ps, states, hits, constants}, called);
    fold_batch::recorder.present(frame, hr, draws);
    fold_batch::gpu.present(frame, hr, draws, called);
    return called;
}
#endif

namespace {

std::mutex                 g_win_hooks_mtx;
gta4_d3d9_window_hooks_t   g_win_hooks{};

static void call_ensure_video_init(void) {
    void (*fn)(void) = nullptr;
    {
        std::lock_guard<std::mutex> lk(g_win_hooks_mtx);
        fn = g_win_hooks.ensure_video_init;
    }
    if (fn) fn();
}

static void *call_get_native_window(uint32_t guest_hwnd) {
    void *(*fn)(uint32_t) = nullptr;
    {
        std::lock_guard<std::mutex> lk(g_win_hooks_mtx);
        fn = g_win_hooks.get_native_window;
    }
    if (fn) return fn(guest_hwnd);
    if (gta4_host_get_native_window) return gta4_host_get_native_window(guest_hwnd);
#ifdef __ANDROID__
    if (dw8_host_get_native_window)  return dw8_host_get_native_window(guest_hwnd);
#endif
    return nullptr;
}

static uint32_t call_get_surface_generation(void) {
    uint32_t (*fn)(void) = nullptr;
    {
        std::lock_guard<std::mutex> lk(g_win_hooks_mtx);
        fn = g_win_hooks.get_surface_generation;
    }
    if (fn) return fn();
#ifdef __ANDROID__
    if (gta4_android_get_surface_generation) return gta4_android_get_surface_generation();
    if (dw8_android_get_surface_generation)  return dw8_android_get_surface_generation();
#endif
    return 0u;
}

static int call_wait_for_surface(uint32_t timeout_ms) {
    int (*fn)(uint32_t) = nullptr;
    {
        std::lock_guard<std::mutex> lk(g_win_hooks_mtx);
        fn = g_win_hooks.wait_for_surface;
    }
    if (fn) return fn(timeout_ms);
#ifdef __ANDROID__
    if (gta4_android_wait_for_surface) return gta4_android_wait_for_surface(timeout_ms);
    if (dw8_android_wait_for_surface)  return dw8_android_wait_for_surface(timeout_ms);
#endif
    return 1;
}

static int call_begin_present(void) {
    int (*fn)(void) = nullptr;
    {
        std::lock_guard<std::mutex> lk(g_win_hooks_mtx);
        fn = g_win_hooks.begin_present;
    }
    if (fn) return fn();
#ifdef __ANDROID__
    if (gta4_android_begin_present) return gta4_android_begin_present();
    if (dw8_android_begin_present)  return dw8_android_begin_present();
#endif
    return 1;
}

static void call_end_present(void) {
    void (*fn)(void) = nullptr;
    {
        std::lock_guard<std::mutex> lk(g_win_hooks_mtx);
        fn = g_win_hooks.end_present;
    }
    if (fn) { fn(); return; }
#ifdef __ANDROID__
    if (gta4_android_end_present) { gta4_android_end_present(); return; }
    if (dw8_android_end_present)  { dw8_android_end_present();  return; }
#endif
}

#if defined(__ANDROID__) && defined(GTA4_FOLD8_CE)
struct WindowUse {
    uint32_t generation = 0;
    void *window = gta4_android_acquire_window_v1(&generation);
    WindowUse() = default;
    WindowUse(const WindowUse &) = delete;
    WindowUse &operator=(const WindowUse &) = delete;
    ~WindowUse() {
        if (window) gta4_android_release_window_v1(window);
    }
};
#endif

struct ObjEntry {
    IUnknown             *ptr = nullptr;
#ifdef GTA4_FOLD8_CE
    // The first Create/Get hands the guest one reference. DXVK surfaces and
    // volumes can share their COM refcount with the containing texture.
    uint32_t              owned_refs = 1u;
#endif
    gta4_d3d9_obj_kind_t  kind = GTA4_D3D9_KIND_D3D9;
    uint32_t              length_bytes = 0;
    uint32_t              format = 0;
    uint32_t              width = 0;
    uint32_t              height = 0;
    uint32_t              depth = 0;
    uint32_t              usage = 0;
    uint32_t              guest_focus_hwnd = 0;
    uint32_t              slot_idx = 0;
    uint32_t              parent_va = 0;
    uint16_t              parent_subres = 0;
    bool                  allow_first_upload = false;
    bool                  has_shadow = false;
};

/*
 * Compact O(1) collision-free object slot table (16,384 x 64 B = 1.00 MiB).
 * Every 32-byte guest D3D9 COM object stores a 32-bit slot tag at guest_va + 0x18:
 *   0xD3000000u | ((gen & 0xFFu) << 16) | (slot_idx & 0x3FFFu)   (slot_idx in 1..16383)
 */
static constexpr uint32_t kObjSlotMagicMask = 0xFF00C000u;
static constexpr uint32_t kObjSlotMagicVal  = 0xD3000000u;
static constexpr uint32_t kObjSlotCap       = 16384u; /* slot 0 reserved as invalid */

struct alignas(64) ObjSlot {
    std::atomic<uint32_t>   tag{0};               /* +0x00: 0 when free, else tagged generation|idx */
    std::atomic<uint32_t>   va{0};                /* +0x04: guest_va */
    std::atomic<IUnknown *> ptr{nullptr};         /* +0x08: real DXVK COM pointer */
    uint32_t                length_bytes{0};      /* +0x10 */
    uint32_t                format{0};            /* +0x14 */
    uint32_t                width{0};             /* +0x18 */
    uint32_t                height{0};            /* +0x1C */
    uint32_t                usage{0};             /* +0x20 */
    uint8_t                 kind{0};              /* +0x24 */
    uint8_t                 gen{0};               /* +0x25 */
    uint8_t                 buf_locked{0};        /* +0x26: 0=unlocked, 1=rw, 2=readonly */
    uint8_t                 buf_ever_unlocked{0}; /* +0x27 */
    void                   *buf_real_ptr{nullptr};/* +0x28 */
    uint32_t                buf_shadow_va{0};     /* +0x30 */
    uint32_t                buf_shadow_cap{0};    /* +0x34 */
    uint32_t                buf_lock_va{0};       /* +0x38: buf_shadow_va + offset */
    uint32_t                buf_linear_size{0};   /* +0x3C */
};
static_assert(sizeof(ObjSlot) == 64, "ObjSlot must fit in one 64-byte cache line");

ObjSlot  g_obj_slots[kObjSlotCap];
struct ObjHot {
    std::atomic<uint32_t>   tag{0};
    std::atomic<uint32_t>   va{0};
    std::atomic<IUnknown *> ptr{nullptr};
};
static_assert(sizeof(ObjHot) == 16, "ObjHot must be 16 bytes");
ObjHot   g_slot_hot[kObjSlotCap];
uint16_t g_slot_freelist[kObjSlotCap];
uint32_t g_slot_free_cnt = 0;
uint32_t g_slot_next     = 1u;

/* ============================================================================
 * 16 MiB Double-Buffered Dynamic VB/IB Ring Staging Suballocator
 * ============================================================================ */
static constexpr uint32_t kDynArenaTotalBytes = 16u * 1024u * 1024u;
static constexpr uint32_t kDynArenaHalfBytes  = 8u * 1024u * 1024u;
static constexpr uint32_t kDynMaxSpansPerBuf  = 16u;
static constexpr uint32_t kDynDirtySlotCap    = 1024u;

struct DynSpan {
    uint32_t offset;
    uint32_t size;
    uint32_t staging_va;
    uint32_t flags;
};

struct DynBufState {
    uint8_t  deferred_locked;
    uint8_t  span_count;
    bool     flushing;
    uint32_t cur_offset;
    uint32_t cur_size;
    uint32_t cur_staging_va;
    uint32_t cur_flags;
    DynSpan  spans[kDynMaxSpansPerBuf];
};

DynBufState g_dyn_states[kObjSlotCap];
// Queue membership belongs to the slot index. Release/rebind clears its data
// but the index still has a place in the queue until the next complete flush.
bool        g_dyn_queued[kObjSlotCap]{};
uint32_t    g_dirty_dyn_slots[kDynDirtySlotCap];
uint32_t    g_dirty_dyn_count = 0u;

uint32_t    g_dyn_arena_va    = 0u;
uint32_t    g_dyn_arena_half  = 0u;
uint32_t    g_dyn_arena_bump  = 0u;

std::atomic<uint64_t> g_stat_dyn_deferred{0};
std::atomic<uint64_t> g_stat_dyn_flushes{0};
std::atomic<uint64_t> g_stat_dyn_bytes{0};

#ifdef GTA4_FOLD8_CE
// One bounded diagnostic summary per session. A successful draw only checks
// its return code. No device readback or per-draw logging.
struct Fold8Failure {
    std::atomic<uint32_t> count{0}, first{0};
    void record(uint32_t hr) {
        if (FAILED(static_cast<HRESULT>(hr)) && !count.fetch_add(1, std::memory_order_relaxed))
            first.store(hr, std::memory_order_relaxed);
    }
};

struct Fold8Depth {
    const char *op;
    uint32_t fmt, actual, usage, hr, width, height, count;
};

struct Fold8Diagnostics {
    Fold8Failure texture, lock, unlock, draw, depth, stage_lock, stage_unlock;
    Fold8Failure set_rt, clear, set_rs, set_texture;
    std::atomic<uint32_t> missing_tex{0}, missing_vs{0}, missing_ps{0};
    std::atomic<uint32_t> missing_vb{0}, missing_ib{0}, missing_rt{0};
    std::atomic<uint32_t> clear_zero_rect{0};
    std::atomic<uint32_t> plain{0}, discard{0}, nooverwrite{0}, both{0}, overlap{0}, reversed{0};
    std::atomic<uint32_t> lost{0}, superseded{0}, fallback{0}, missing_draw{0}, missing_depth{0};
    std::mutex depth_lock;
    Fold8Depth rows[24]{};
    uint32_t used = 0, overflow = 0;

    static bool is_depth(uint32_t fmt, uint32_t usage) {
        return (usage & D3DUSAGE_DEPTHSTENCIL) || fmt == GTA4_FOURCC_DF24 ||
               fmt == GTA4_FOURCC_DF16 || fmt == GTA4_FOURCC_INTZ || fmt == GTA4_FOURCC_RAWZ;
    }

    void note(const char *op, uint32_t fmt, uint32_t actual, uint32_t usage,
              uint32_t hr, uint32_t w, uint32_t h) {
        std::lock_guard<std::mutex> lk(depth_lock);
        for (uint32_t i = 0; i < used; ++i) {
            auto &r = rows[i];
            if (r.fmt == fmt && r.actual == actual && r.hr == hr && r.usage == usage &&
                r.width == w && r.height == h && !std::strcmp(r.op, op)) {
                ++r.count;
                return;
            }
        }
        if (used < std::size(rows))
            rows[used++] = {op, fmt, actual, usage, hr, w, h, 1};
        else
            ++overflow;
    }

    template<typename T>
    void created(const char *op, T *object, uint32_t fmt, uint32_t usage,
                 HRESULT hr, uint32_t w, uint32_t h) {
        if (!is_depth(fmt, usage) && SUCCEEDED(hr) && object) return;
        uint32_t actual = 0;
        if (SUCCEEDED(hr) && object) {
            if constexpr (std::is_same_v<T, IDirect3DSurface9>) {
                D3DSURFACE_DESC d{};
                if (SUCCEEDED(object->GetDesc(&d))) actual = d.Format;
            } else {
                std::conditional_t<std::is_same_v<T, IDirect3DVolumeTexture9>,
                                   D3DVOLUME_DESC, D3DSURFACE_DESC> d{};
                if (SUCCEEDED(object->GetLevelDesc(0, &d))) actual = d.Format;
            }
        }
        note(op, fmt, actual, usage, hr, w, h);
    }

    void queued(const DynBufState &ds) {
        auto flags = ds.cur_flags & (D3DLOCK_DISCARD | D3DLOCK_NOOVERWRITE);
        auto &counter = !flags ? plain : flags == D3DLOCK_DISCARD ? discard
                        : flags == D3DLOCK_NOOVERWRITE ? nooverwrite : both;
        counter.fetch_add(1, std::memory_order_relaxed);
        if (flags & D3DLOCK_DISCARD) {
            if (ds.span_count) superseded.fetch_add(ds.span_count, std::memory_order_relaxed);
            return;
        }
        for (uint32_t i = 0; i < ds.span_count; ++i) {
            const auto &p = ds.spans[i];
            if (p.offset < ds.cur_offset + ds.cur_size && ds.cur_offset < p.offset + p.size) {
                overlap.fetch_add(1, std::memory_order_relaxed);
                if (p.offset > ds.cur_offset) reversed.fetch_add(1, std::memory_order_relaxed);
            }
        }
    }

    void dropped(const DynBufState &ds) {
        uint32_t n = ds.span_count + ds.deferred_locked;
        if (n) lost.fetch_add(n, std::memory_order_relaxed);
    }

    void report() {
        std::lock_guard<std::mutex> lk(depth_lock);
        for (uint32_t i = 0; i < used; ++i) {
            const auto &r = rows[i];
            std::fprintf(stderr, "[Fold8DX] %s fmt=%08X actual=%08X usage=%08X hr=%08X %ux%u n=%u\n",
                         r.op, r.fmt, r.actual, r.usage, r.hr, r.width, r.height, r.count);
        }
        const uint32_t missing_ds = missing_depth.exchange(0);
        std::fprintf(stderr, "[Fold8DX] fail/firstHR tex=%u/%08X lock=%u/%08X unlock=%u/%08X "
                     "draw=%u/%08X depth=%u/%08X missingDraw=%u missingDepth=%u overflow=%u\n",
                     texture.count.exchange(0), texture.first.exchange(0), lock.count.exchange(0),
                     lock.first.exchange(0), unlock.count.exchange(0), unlock.first.exchange(0),
                     draw.count.exchange(0), draw.first.exchange(0), depth.count.exchange(0),
                     depth.first.exchange(0), missing_draw.exchange(0), missing_ds, overflow);
        std::fprintf(stderr, "[Fold8DX] bindMiss tex=%u vs=%u ps=%u vb=%u ib=%u rt=%u ds=%u "
                     "clearZeroRect=%u fail/firstHR setRT=%u/%08X clear=%u/%08X setRS=%u/%08X setTex=%u/%08X\n",
                     missing_tex.exchange(0), missing_vs.exchange(0), missing_ps.exchange(0),
                     missing_vb.exchange(0), missing_ib.exchange(0), missing_rt.exchange(0), missing_ds,
                     clear_zero_rect.exchange(0), set_rt.count.exchange(0), set_rt.first.exchange(0), clear.count.exchange(0),
                     clear.first.exchange(0), set_rs.count.exchange(0), set_rs.first.exchange(0),
                     set_texture.count.exchange(0), set_texture.first.exchange(0));
        std::fprintf(stderr, "[Fold8DX] staging plain=%u discard=%u nooverwrite=%u both=%u overlap=%u "
                     "reversed=%u superseded=%u fallback=%u lost=%u lock=%u/%08X unlock=%u/%08X\n",
                     plain.exchange(0), discard.exchange(0), nooverwrite.exchange(0), both.exchange(0),
                     overlap.exchange(0), reversed.exchange(0), superseded.exchange(0), fallback.exchange(0),
                     lost.exchange(0), stage_lock.count.exchange(0), stage_lock.first.exchange(0),
                     stage_unlock.count.exchange(0), stage_unlock.first.exchange(0));
        used = overflow = 0;
    }
};
Fold8Diagnostics g_fold_dx;
#define FOLD8_TRACK(kind, fn) [](auto... args) -> uint32_t { \
    uint32_t hr = fn(args...); \
    if (hr & 0x80000000u) g_fold_dx.kind.record(hr); \
    return hr; \
}
#else
#define FOLD8_TRACK(kind, fn) fn
#endif

static void dyn_arena_ensure_init() {
    if (__builtin_expect(g_dyn_arena_va == 0u, 0)) {
        g_dyn_arena_va   = gta4_heap_alloc(kDynArenaTotalBytes, 0);
        g_dyn_arena_half = 0u;
        g_dyn_arena_bump = 0u;
    }
}

static void dyn_arena_flip(uint32_t frame_num) {
    // Keep failed uploads and outstanding locks alive. If the current half
    // fills before they drain, subsequent locks take the synchronous path.
    if (g_dyn_arena_va == 0u || g_dirty_dyn_count != 0u) return;
    g_dyn_arena_half = (frame_num & 1u);
    g_dyn_arena_bump = 0u;
}

static void dyn_arena_shutdown() {
    g_dirty_dyn_count = 0u;
    std::memset(g_dyn_queued, 0, sizeof(g_dyn_queued));
#ifdef GTA4_FOLD8_CE
    for (const auto &ds : g_dyn_states) g_fold_dx.dropped(ds);
    g_fold_dx.report();
#endif
    std::memset(g_dyn_states, 0, sizeof(g_dyn_states));
    if (g_dyn_arena_va != 0u) {
        gta4_heap_free(g_dyn_arena_va);
        g_dyn_arena_va = 0u;
    }
    g_dyn_arena_half = 0u;
    g_dyn_arena_bump = 0u;
}

static inline uint32_t dyn_arena_alloc(uint32_t bytes) {
    if (bytes > kDynArenaHalfBytes) return 0u;
    dyn_arena_ensure_init();
    if (__builtin_expect(g_dyn_arena_va == 0u, 0)) return 0u;
    uint32_t aligned_off = (g_dyn_arena_bump + 15u) & ~15u;
    uint32_t aligned_sz  = (bytes + 15u) & ~15u;
    if (aligned_sz == 0u) aligned_sz = 16u;
    if (__builtin_expect(aligned_off + aligned_sz > kDynArenaHalfBytes, 0)) {
        return 0u;
    }
    g_dyn_arena_bump = aligned_off + aligned_sz;
    return g_dyn_arena_va + g_dyn_arena_half * kDynArenaHalfBytes + aligned_off;
}

struct LockShadow {
    uint32_t shadow_va = 0;
    uint32_t shadow_cap = 0;
    void    *real_ptr = nullptr;
    uint32_t pitch = 0;
    uint32_t rows = 0;
    uint32_t slice_pitch = 0;
    uint32_t slices = 0;
    uint32_t copy_row_bytes = 0;
    uint32_t linear_size = 0;
    uint32_t flags = 0;
    bool     has_subrect = false;
    bool     ever_unlocked = false;
    bool     ever_written = false;
    bool     locked = false;
};

static constexpr uint32_t kSlotStripes = 256u;
std::recursive_mutex g_slot_stripes[kSlotStripes];

struct ExtraBufLock {
    void    *real_ptr = nullptr;
    uint32_t shadow_va = 0;
    uint32_t lock_va = 0;
    uint32_t linear_size = 0;
    uint32_t flags = 0;
};
std::mutex g_extra_locks_mtx;
std::unordered_map<uint32_t, std::vector<ExtraBufLock>> g_extra_buf_locks;

std::recursive_mutex g_mtx;
std::unordered_map<uint32_t, ObjEntry>              g_guest_to_obj;
std::unordered_map<IUnknown *, uint32_t>            g_real_to_guest;
std::unordered_map<uint64_t, LockShadow>            g_shadows;
std::unordered_map<uint32_t, std::vector<uint64_t>> g_obj_shadow_keys;
std::unordered_map<uint32_t, std::vector<uint32_t>> g_parent_children;
uint32_t                                            g_stale_evict_logs = 0;
std::atomic<uint32_t>                               g_extra_buf_lock_count{0};

static void free_shadows_for_object_locked(uint32_t guest_obj);

std::atomic<IDirect3DDevice9 *> g_active_device{nullptr};
std::atomic<uint32_t>           g_active_device_va{0};
std::atomic<bool>               g_backend_active{false};
std::atomic<bool>               g_has_dump_frames{false};
std::atomic<uint32_t>           g_in_present{0};
std::atomic<uint32_t>           g_android_surface_gen{0};
D3DPRESENT_PARAMETERS           g_last_present_pp{};
uint32_t                        g_last_guest_dev_hwnd = 0u;
uint32_t                        g_last_hot_recreate_us = 0u;

/* DXVK ID3D9VkInteropDevice (2eaa4b89-0107-4bdb-87f7-0f541c493ce0) */
struct Gta4DxvkInteropDevice : public IUnknown {
    virtual void STDMETHODCALLTYPE GetVulkanHandles(void *pInstance, void *pPhysDev, void *pDevice) = 0;
    virtual void STDMETHODCALLTYPE GetSubmissionQueue(void *pQueue, uint32_t *pQueueIndex, uint32_t *pQueueFamilyIndex) = 0;
    virtual void STDMETHODCALLTYPE TransitionTextureLayout(void *pTexture, const void *pSubresources, uint32_t OldLayout, uint32_t NewLayout) = 0;
    virtual void STDMETHODCALLTYPE FlushRenderingCommands() = 0;
    virtual void STDMETHODCALLTYPE LockSubmissionQueue() = 0;
    virtual void STDMETHODCALLTYPE ReleaseSubmissionQueue() = 0;
    virtual void STDMETHODCALLTYPE LockDevice() = 0;
    virtual void STDMETHODCALLTYPE UnlockDevice() = 0;
    virtual bool STDMETHODCALLTYPE WaitForResource(IDirect3DResource9 *pResource, DWORD MapFlags) = 0;
    virtual HRESULT STDMETHODCALLTYPE CreateImage(const void *desc, IDirect3DResource9 **ppResult) = 0;
};

static constexpr GUID kIID_ID3D9VkInteropDevice = {
    0x2eaa4b89u, 0x0107u, 0x4bdbu, { 0x87u, 0xf7u, 0x0fu, 0x54u, 0x1cu, 0x49u, 0x3cu, 0xe0u }
};

std::atomic<Gta4DxvkInteropDevice *> g_active_ext_dev{nullptr};
std::recursive_mutex                   g_dxvk_scene_mtx;
std::atomic<uint64_t>                  g_render_thread_token{0u};
std::atomic<uint64_t>                  g_next_thread_token{1u};
std::atomic<bool>                      g_bg_streaming_dirty{false};
thread_local uint64_t                  t_thread_token = 0u;
thread_local uint32_t                  g_tls_scene_lock_depth = 0u;
thread_local uint32_t                  g_tls_nested_begin_scene = 0u;
thread_local bool                      g_tls_frame_had_bg_dirty = false;

static inline uint64_t get_thread_token() {
    uint64_t tok = t_thread_token;
    if (__builtin_expect(tok == 0u, 0)) {
        tok = g_next_thread_token.fetch_add(1u, std::memory_order_relaxed);
        if (tok == 0u) tok = g_next_thread_token.fetch_add(1u, std::memory_order_relaxed);
        t_thread_token = tok;
    }
    return tok;
}

static inline bool is_render_thread() {
    const uint64_t rtok = g_render_thread_token.load(std::memory_order_acquire);
    return (rtok != 0u && get_thread_token() == rtok);
}

static inline void note_render_thread(bool force_claim) {
    const uint64_t tok = get_thread_token();
    if (force_claim) {
        if (g_render_thread_token.load(std::memory_order_relaxed) != tok) {
            g_render_thread_token.store(tok, std::memory_order_release);
        }
    } else {
        uint64_t expected = 0u;
        if (g_render_thread_token.load(std::memory_order_relaxed) == 0u) {
            g_render_thread_token.compare_exchange_strong(expected, tok, std::memory_order_acq_rel);
        }
    }
}

struct DxvkDeviceLockGuard {
    bool locked = false;
    bool active;
    explicit DxvkDeviceLockGuard(bool acquire = true) : active(acquire) {
        if (!acquire) return;
        const uint64_t tok = get_thread_token();
        const uint64_t rtok = g_render_thread_token.load(std::memory_order_acquire);
        const bool is_bg = (rtok != 0u && tok != rtok);
        if (is_bg) {
            g_bg_streaming_dirty.store(true, std::memory_order_release);
        }
        /* D3DCREATE_MULTITHREADED is always enabled on the DXVK device; never
         * hold g_dxvk_scene_mtx across BeginScene..EndScene or sleep 25ms here,
         * which previously caused lock-order inversion with guest CS 0x026290C0. */
        if (g_tls_scene_lock_depth == 0u) {
            g_dxvk_scene_mtx.lock();
            locked = true;
        }
        ++g_tls_scene_lock_depth;
    }
    ~DxvkDeviceLockGuard() {
        if (!active) return;
        if (g_tls_scene_lock_depth > 0u) {
            --g_tls_scene_lock_depth;
        }
        if (locked) {
            g_dxvk_scene_mtx.unlock();
        }
    }
    DxvkDeviceLockGuard(const DxvkDeviceLockGuard &) = delete;
    DxvkDeviceLockGuard &operator=(const DxvkDeviceLockGuard &) = delete;
};

static inline void enter_render_frame_gate(bool force_claim_render_thread) {
    note_render_thread(force_claim_render_thread);
    const uint64_t tok = get_thread_token();
    if (g_render_thread_token.load(std::memory_order_acquire) != tok) {
        return;
    }
    if (__builtin_expect(g_bg_streaming_dirty.exchange(false, std::memory_order_acq_rel), 0)) {
        g_tls_frame_had_bg_dirty = true;
    }
}

static inline void leave_render_frame_gate(bool flush_if_bg_dirty) {
    (void)flush_if_bg_dirty;
    g_tls_frame_had_bg_dirty = false;
    g_tls_nested_begin_scene = 0u;
}

struct DumpEntry {
    uint32_t    frame_num = 0;
    std::string ppm_path;
};

std::vector<DumpEntry> g_dump_frames;

#ifndef GTA4_FOLD8_CE
static const D3DDISPLAYMODE kStdGta4Modes[] = {
    {  640,  480, 60, D3DFMT_X8R8G8B8 },
    {  800,  600, 60, D3DFMT_X8R8G8B8 },
    { 1024,  768, 60, D3DFMT_X8R8G8B8 },
    { 1280,  720, 60, D3DFMT_X8R8G8B8 },
    { 1280,  768, 60, D3DFMT_X8R8G8B8 },
    { 1280,  960, 60, D3DFMT_X8R8G8B8 },
    { 1280, 1024, 60, D3DFMT_X8R8G8B8 },
    { 1440,  900, 60, D3DFMT_X8R8G8B8 },
    { 1600,  900, 60, D3DFMT_X8R8G8B8 },
    { 1600, 1200, 60, D3DFMT_X8R8G8B8 },
    { 1680, 1050, 60, D3DFMT_X8R8G8B8 },
    { 1920, 1080, 60, D3DFMT_X8R8G8B8 },
    { 1920, 1200, 60, D3DFMT_X8R8G8B8 },
    { 2560, 1440, 60, D3DFMT_X8R8G8B8 },
    { 2560, 1600, 60, D3DFMT_X8R8G8B8 },
};
#endif

static std::vector<D3DDISPLAYMODE> build_adapter_modes(IDirect3D9 *d3d, uint32_t adapter, D3DFORMAT fmt) {
    std::vector<D3DDISPLAYMODE> modes;
    if (d3d) {
        uint32_t n = d3d->GetAdapterModeCount(adapter, fmt);
        modes.reserve(n + 20);
        for (uint32_t i = 0; i < n; ++i) {
            D3DDISPLAYMODE dm{};
            if (SUCCEEDED(d3d->EnumAdapterModes(adapter, fmt, i, &dm))) {
                modes.push_back(dm);
            }
        }
    }
#ifndef GTA4_FOLD8_CE
    if (fmt == D3DFMT_X8R8G8B8 || fmt == D3DFMT_A8R8G8B8) {
        for (const auto &stdm : kStdGta4Modes) {
            bool found = false;
            for (const auto &m : modes) {
                if (m.Width == stdm.Width && m.Height == stdm.Height) {
                    found = true;
                    break;
                }
            }
            if (!found) {
                D3DDISPLAYMODE add = stdm;
                add.Format = fmt;
                modes.push_back(add);
            }
        }
#ifdef __APPLE__
        uint32_t nat_w = 0u, nat_h = 0u;
        (void)gta4_sdl_get_desktop_pixel_size(&nat_w, &nat_h);
        if ((nat_w < 640u || nat_h < 480u) && pthread_main_np() != 0) {
            SDL_DisplayMode sdm{};
            if (SDL_GetDisplayMode(0, 0, &sdm) == 0 && sdm.w >= 640 && sdm.h >= 480) {
                nat_w = static_cast<uint32_t>(sdm.w);
                nat_h = static_cast<uint32_t>(sdm.h);
            }
        }
        if (nat_w >= 640u && nat_h >= 480u) {
            bool found = false;
            for (const auto &m : modes) {
                if (m.Width == nat_w && m.Height == nat_h) {
                    found = true;
                    break;
                }
            }
            if (!found) {
                D3DDISPLAYMODE nat_dm{};
                nat_dm.Width       = nat_w;
                nat_dm.Height      = nat_h;
                nat_dm.RefreshRate = 60u;
                nat_dm.Format      = fmt;
                modes.push_back(nat_dm);
            }
        }
#endif
    }
#endif
    return modes;
}

static inline uint16_t level_key(uint32_t level, uint32_t face = 0) {
    return static_cast<uint16_t>(((face & 0xFu) << 8) | (level & 0xFFu));
}

static inline uint64_t make_lock_key(uint32_t guest_obj, uint16_t subres) {
    return (static_cast<uint64_t>(guest_obj) << 16) | static_cast<uint64_t>(subres);
}

static inline uint32_t hr_u32(HRESULT hr) {
    return static_cast<uint32_t>(hr);
}

static inline bool is_valid_guest_com_va(uint32_t va) {
    if (__builtin_expect((va & 15u) != 0u, 0)) return false;
    if (__builtin_expect(va >= GTA4_COM_ARENA_BASE && va + 32u <= GTA4_COM_ARENA_END, 1)) return true;
    return (va >= GTA4_HEAP_BASE && va + 32u <= GTA4_HEAP_END);
}

static inline ObjSlot *lookup_slot(uint32_t guest_va) {
    if (__builtin_expect(!is_valid_guest_com_va(guest_va), 0)) return nullptr;

    uint32_t gtag = __atomic_load_n(
        reinterpret_cast<const uint32_t *>(GTA4_PTR(guest_va + 0x18u)),
        __ATOMIC_ACQUIRE);
    if (__builtin_expect((gtag & kObjSlotMagicMask) != kObjSlotMagicVal, 0)) return nullptr;
    uint32_t idx = gtag & 0x3FFFu;
    if (__builtin_expect(idx == 0u, 0)) return nullptr;
    ObjSlot &s = g_obj_slots[idx];
    if (__builtin_expect(s.tag.load(std::memory_order_relaxed) == gtag &&
                         s.va.load(std::memory_order_relaxed) == guest_va, 1)) {
        return &s;
    }
    return nullptr;
}

static inline IUnknown *lookup_slot_ptr(uint32_t guest_va) {
    if (__builtin_expect(!is_valid_guest_com_va(guest_va), 0)) return nullptr;

    uint32_t gtag = __atomic_load_n(
        reinterpret_cast<const uint32_t *>(GTA4_PTR(guest_va + 0x18u)),
        __ATOMIC_ACQUIRE);
    if (__builtin_expect((gtag & kObjSlotMagicMask) != kObjSlotMagicVal, 0)) return nullptr;
    uint32_t idx = gtag & 0x3FFFu;
    if (__builtin_expect(idx == 0u, 0)) return nullptr;
    ObjHot &h = g_slot_hot[idx];
    if (__builtin_expect(h.tag.load(std::memory_order_relaxed) == gtag &&
                         h.va.load(std::memory_order_relaxed) == guest_va, 1)) {
        return h.ptr.load(std::memory_order_relaxed);
    }
    return nullptr;
}

static void slot_release_locked(uint32_t guest_va, uint32_t slot_idx) {
    if (is_valid_guest_com_va(guest_va)) {
        __atomic_store_n(reinterpret_cast<uint32_t *>(GTA4_PTR(guest_va + 0x18u)), 0u, __ATOMIC_RELEASE);
    }
    if (slot_idx != 0u && slot_idx < kObjSlotCap) {
        std::lock_guard<std::recursive_mutex> slk(g_slot_stripes[slot_idx & (kSlotStripes - 1u)]);
        ObjSlot &s = g_obj_slots[slot_idx];
        ObjHot  &h = g_slot_hot[slot_idx];
        h.tag.store(0u, std::memory_order_release);
        h.ptr.store(nullptr, std::memory_order_relaxed);
        h.va.store(0u, std::memory_order_relaxed);
        s.tag.store(0u, std::memory_order_release);
        s.ptr.store(nullptr, std::memory_order_relaxed);
        s.va.store(0u, std::memory_order_relaxed);
        if (s.buf_shadow_va != 0u) {
            gta4_heap_free(s.buf_shadow_va);
        }
        s.buf_real_ptr      = nullptr;
        s.buf_shadow_va     = 0u;
        s.buf_shadow_cap    = 0u;
        s.buf_lock_va       = 0u;
        s.buf_linear_size   = 0u;
        s.buf_locked        = 0u;
        s.buf_ever_unlocked = 0u;
#ifdef GTA4_FOLD8_CE
        g_fold_dx.dropped(g_dyn_states[slot_idx]);
#endif
        std::memset(&g_dyn_states[slot_idx], 0, sizeof(g_dyn_states[slot_idx]));
        g_slot_freelist[g_slot_free_cnt++] = static_cast<uint16_t>(slot_idx);
    }
    {
        std::lock_guard<std::mutex> elk(g_extra_locks_mtx);
        auto eit = g_extra_buf_locks.find(guest_va);
        if (eit != g_extra_buf_locks.end()) {
            for (const ExtraBufLock &el : eit->second) {
                if (el.shadow_va) gta4_heap_free(el.shadow_va);
            }
            g_extra_buf_lock_count.fetch_sub(static_cast<uint32_t>(eit->second.size()), std::memory_order_relaxed);
            g_extra_buf_locks.erase(eit);
        }
    }
}

static uint32_t slot_bind_locked(uint32_t guest_va, const ObjEntry &e) {
    if (!is_valid_guest_com_va(guest_va) || !e.ptr) return 0u;
    if (ObjSlot *existing = lookup_slot(guest_va)) {
        uint32_t old_idx = static_cast<uint32_t>(existing - g_obj_slots);
        slot_release_locked(guest_va, old_idx);
    }
    uint32_t idx = 0u;
    if (g_slot_free_cnt > 0u) {
        idx = g_slot_freelist[--g_slot_free_cnt];
    } else if (g_slot_next < kObjSlotCap) {
        idx = g_slot_next++;
    } else {
        __atomic_store_n(reinterpret_cast<uint32_t *>(GTA4_PTR(guest_va + 0x18u)), 0u, __ATOMIC_RELEASE);
        return 0u;
    }

    std::lock_guard<std::recursive_mutex> slk(g_slot_stripes[idx & (kSlotStripes - 1u)]);
    ObjSlot &s = g_obj_slots[idx];
    uint8_t gen = static_cast<uint8_t>(s.gen + 1u);
    s.gen               = gen;
    s.length_bytes      = e.length_bytes;
    s.format            = e.format;
    s.width             = e.width;
    s.height            = e.height;
    s.usage             = e.usage;
    s.kind              = static_cast<uint8_t>(e.kind);
    s.buf_locked        = 0u;
    s.buf_ever_unlocked = 0u;
    s.buf_real_ptr      = nullptr;
    s.buf_shadow_va     = 0u;
    s.buf_shadow_cap    = 0u;
    s.buf_lock_va       = 0u;
    s.buf_linear_size   = 0u;
    std::memset(&g_dyn_states[idx], 0, sizeof(g_dyn_states[idx]));
    s.va.store(guest_va, std::memory_order_relaxed);
    s.ptr.store(e.ptr, std::memory_order_relaxed);

    uint32_t new_tag = kObjSlotMagicVal | (static_cast<uint32_t>(gen) << 16) | idx;
    ObjHot &h = g_slot_hot[idx];
    h.va.store(guest_va, std::memory_order_relaxed);
    h.ptr.store(e.ptr, std::memory_order_relaxed);
    h.tag.store(new_tag, std::memory_order_release);
    s.tag.store(new_tag, std::memory_order_release);
    __atomic_store_n(reinterpret_cast<uint32_t *>(GTA4_PTR(guest_va + 0x18u)), new_tag, __ATOMIC_RELEASE);
    return idx;
}

#include "fold8_events.h"

static void evict_guest_obj_locked(uint32_t guest_va, bool cascade_parent,
                                   std::vector<uint32_t> &to_recycle) {
    auto it = g_guest_to_obj.find(guest_va);
    if (it == g_guest_to_obj.end()) return;

    IUnknown *u        = it->second.ptr;
    bool had_shadow    = it->second.has_shadow;
    uint32_t slot_idx  = it->second.slot_idx;
    uint32_t parent_va = it->second.parent_va;

#ifdef GTA4_FOLD8_CE
    fold_events::retired(guest_va, it->second);
#endif
    slot_release_locked(guest_va, slot_idx);
    if (u && u == static_cast<IUnknown *>(g_active_device.load(std::memory_order_relaxed))) {
        g_active_ext_dev.store(nullptr, std::memory_order_release);
        g_active_device_va.store(0u, std::memory_order_release);
        g_active_device.store(nullptr, std::memory_order_release);
    }
    if (u) {
        auto rit = g_real_to_guest.find(u);
        if (rit != g_real_to_guest.end() && rit->second == guest_va) {
            g_real_to_guest.erase(rit);
        }
    }
    g_guest_to_obj.erase(it);
    if (had_shadow) {
        free_shadows_for_object_locked(guest_va);
    }
    to_recycle.push_back(guest_va);

    if (parent_va != 0u) {
        auto pit = g_parent_children.find(parent_va);
        if (pit != g_parent_children.end()) {
            auto &vec = pit->second;
            vec.erase(std::remove(vec.begin(), vec.end(), guest_va), vec.end());
            if (vec.empty()) g_parent_children.erase(pit);
        }
    }

    auto cit = g_parent_children.find(guest_va);
    if (cit != g_parent_children.end()) {
        std::vector<uint32_t> children = std::move(cit->second);
        g_parent_children.erase(cit);
        for (uint32_t child_va : children) {
#ifdef GTA4_FOLD8_CE
            // A live child has its own references. The parent wrapper's
            // recycled guest address must no longer identify its container.
            auto child = g_guest_to_obj.find(child_va);
            if (child != g_guest_to_obj.end()) child->second.parent_va = 0u;
#else
            evict_guest_obj_locked(child_va, false, to_recycle);
#endif
        }
    }

    if (cascade_parent && parent_va != 0u) {
        auto pit = g_guest_to_obj.find(parent_va);
        if (pit != g_guest_to_obj.end() &&
            (pit->second.kind == GTA4_D3D9_KIND_TEXTURE ||
             pit->second.kind == GTA4_D3D9_KIND_CUBETEXTURE ||
             pit->second.kind == GTA4_D3D9_KIND_VOLTEXTURE)) {
            evict_guest_obj_locked(parent_va, false, to_recycle);
        }
    }
}

static void register_child_locked(uint32_t parent_va, uint32_t child_va) {
    if (!parent_va || !child_va || parent_va == child_va) return;
    auto &vec = g_parent_children[parent_va];
    if (std::find(vec.begin(), vec.end(), child_va) == vec.end()) {
        vec.push_back(child_va);
    }
}

static void bind_existing_guest(uint32_t guest_va, IUnknown *ptr, gta4_d3d9_obj_kind_t kind,
                                uint32_t w = 0, uint32_t h = 0, uint32_t fmt = 0,
                                uint32_t len_bytes = 0, uint32_t focus_hwnd = 0,
                                uint32_t usage = 0) {
    std::lock_guard<std::recursive_mutex> lk(g_mtx);
    auto old_it = g_guest_to_obj.find(guest_va);
#ifdef GTA4_FOLD8_CE
    if (old_it != g_guest_to_obj.end()) fold_events::retired(guest_va, old_it->second);
#endif
    if (old_it != g_guest_to_obj.end() && old_it->second.slot_idx != 0u) {
        slot_release_locked(guest_va, old_it->second.slot_idx);
    }
    ObjEntry e;
    e.ptr = ptr;
    e.kind = kind;
    e.width = w;
    e.height = h;
    e.format = fmt;
    e.length_bytes = len_bytes;
    e.usage = usage;
    e.guest_focus_hwnd = focus_hwnd;
    if (ptr) {
        e.slot_idx = slot_bind_locked(guest_va, e);
        g_real_to_guest[ptr] = guest_va;
    }
    g_guest_to_obj[guest_va] = e;
#ifdef GTA4_FOLD8_CE
    fold_events::registered(guest_va, e);
#endif
}

static uint32_t wrap_real_obj(IUnknown *ptr, gta4_d3d9_obj_kind_t kind,
                              uint32_t w = 0, uint32_t h = 0, uint32_t fmt = 0,
                              uint32_t len_bytes = 0, uint32_t focus_hwnd = 0,
                              uint32_t usage = 0, bool is_new = false,
                              uint32_t parent_va = 0, uint32_t depth = 0,
                              uint16_t parent_subres = 0) {
    if (!ptr) return 0u;
    std::vector<uint32_t> evicted;
    uint32_t va = 0u;
    {
        std::lock_guard<std::recursive_mutex> lk(g_mtx);
        auto it = g_real_to_guest.find(ptr);
        if (it != g_real_to_guest.end()) {
            uint32_t existing_va = it->second;
            auto git = g_guest_to_obj.find(existing_va);
            bool parent_ok = (parent_va == 0u ||
                              (git != g_guest_to_obj.end() &&
                               (git->second.parent_va == 0u || git->second.parent_va == parent_va)));
            if (!is_new && git != g_guest_to_obj.end() &&
                git->second.ptr == ptr && git->second.kind == kind && parent_ok) {
#ifdef GTA4_FOLD8_CE
                // A successful Get already called AddRef, even on a cache hit.
                ++git->second.owned_refs;
#endif
                if (parent_va != 0u && git->second.parent_va == 0u) {
                    git->second.parent_va = parent_va;
                    git->second.parent_subres = parent_subres;
                    register_child_locked(parent_va, existing_va);
                }
#ifdef GTA4_FOLD8_CE
                if (fold_trace::active())
                    fold_trace::event("acquire", 0, {existing_va, fold_trace::id(ptr),
                                      uint32_t(kind), git->second.parent_va, git->second.owned_refs});
#endif
                return existing_va;
            }
            if (g_stale_evict_logs < 20u) {
                ++g_stale_evict_logs;
                std::fprintf(stderr,
                             "[d3d9/dxvk] evicting stale host ptr %p (old_va=0x%08X old_kind=%d new_kind=%d is_new=%d)\n",
                             static_cast<void *>(ptr), existing_va,
                             (git != g_guest_to_obj.end()) ? static_cast<int>(git->second.kind) : -1,
                             static_cast<int>(kind), is_new ? 1 : 0);
            }
            if (git != g_guest_to_obj.end()) {
                evict_guest_obj_locked(existing_va, false, evicted);
            }
            g_real_to_guest.erase(ptr);
        }
        va = gta4_d3d9_alloc_guest_obj(kind, w, h, fmt);
        if (va) {
            ObjEntry e;
            e.ptr = ptr;
            e.kind = kind;
            e.width = w;
            e.height = h;
            e.depth = depth;
            e.format = fmt;
            e.length_bytes = len_bytes;
            e.usage = usage;
            e.guest_focus_hwnd = focus_hwnd;
            e.parent_va = parent_va;
            e.parent_subres = parent_subres;
            // A Get can recreate a wrapper for an already populated resource.
            e.allow_first_upload = is_new && !(usage & (D3DUSAGE_RENDERTARGET | D3DUSAGE_DEPTHSTENCIL)) &&
                (kind == GTA4_D3D9_KIND_TEXTURE || kind == GTA4_D3D9_KIND_CUBETEXTURE || kind == GTA4_D3D9_KIND_SURFACE);
            e.slot_idx = slot_bind_locked(va, e);
            g_guest_to_obj[va] = e;
            g_real_to_guest[ptr] = va;
#ifdef GTA4_FOLD8_CE
            fold_events::registered(va, e);
#endif
            if (parent_va != 0u) {
                register_child_locked(parent_va, va);
            }
        }
    }
#ifdef GTA4_FOLD8_CE
    if (va && is_new && fold_trace::active()) {
        if (kind == GTA4_D3D9_KIND_VSHADER)
            fold_events::shader_digest(static_cast<IDirect3DVertexShader9 *>(ptr), va);
        if (kind == GTA4_D3D9_KIND_PSHADER)
            fold_events::shader_digest(static_cast<IDirect3DPixelShader9 *>(ptr), va);
    }
#endif
    for (uint32_t eva : evicted) {
        gta4_d3d9_recycle_guest_obj(eva);
    }
    if (!va) ptr->Release();
    return va;
}

static inline uint32_t wrap_new_obj(IUnknown *ptr, gta4_d3d9_obj_kind_t kind,
                                    uint32_t w = 0, uint32_t h = 0, uint32_t fmt = 0,
                                    uint32_t len_bytes = 0, uint32_t focus_hwnd = 0,
                                    uint32_t usage = 0, uint32_t depth = 0) {
    return wrap_real_obj(ptr, kind, w, h, fmt, len_bytes, focus_hwnd, usage, true, 0u, depth);
}

template <typename T>
static inline T *lookup_as(uint32_t guest_va) {
    if (__builtin_expect(!guest_va, 0)) return nullptr;
    if constexpr (std::is_same_v<T, IDirect3DDevice9>) {
        if (__builtin_expect(guest_va == g_active_device_va.load(std::memory_order_acquire), 1)) {
            IDirect3DDevice9 *dev = g_active_device.load(std::memory_order_acquire);
            if (__builtin_expect(dev != nullptr, 1)) {
                return dev;
            }
        }
    } else if constexpr (std::is_same_v<T, IUnknown>) {
        if (guest_va == g_active_device_va.load(std::memory_order_acquire)) {
            IDirect3DDevice9 *dev = g_active_device.load(std::memory_order_acquire);
            if (dev != nullptr) {
                return static_cast<IUnknown *>(dev);
            }
        }
    }
    if (IUnknown *p = lookup_slot_ptr(guest_va)) {
        return static_cast<T *>(p);
    }
    std::lock_guard<std::recursive_mutex> lk(g_mtx);
    auto it = g_guest_to_obj.find(guest_va);
    if (it == g_guest_to_obj.end()) return nullptr;
    return static_cast<T *>(it->second.ptr);
}

static inline bool lookup_entry(uint32_t guest_va, ObjEntry *out) {
    if (__builtin_expect(!guest_va, 0)) return false;
    if (ObjSlot *s = lookup_slot(guest_va)) {
        IUnknown *p = s->ptr.load(std::memory_order_relaxed);
        if (__builtin_expect(p != nullptr && s->kind != GTA4_D3D9_KIND_DEVICE, 1)) {
            if (out) {
                out->ptr              = p;
                out->kind             = static_cast<gta4_d3d9_obj_kind_t>(s->kind);
                out->length_bytes     = s->length_bytes;
                out->format           = s->format;
                out->width            = s->width;
                out->height           = s->height;
                out->usage            = s->usage;
                out->guest_focus_hwnd = 0u;
                out->slot_idx         = static_cast<uint32_t>(s - g_obj_slots);
            }
            return true;
        }
    }
    std::lock_guard<std::recursive_mutex> lk(g_mtx);
    auto it = g_guest_to_obj.find(guest_va);
    if (it == g_guest_to_obj.end()) return false;
    if (out) *out = it->second;
    return true;
}

static uint32_t ensure_shadow_buf(LockShadow &ls, uint32_t needed_bytes) {
    if (needed_bytes == 0) needed_bytes = 16u;
    if (ls.shadow_va == 0 || ls.shadow_cap < needed_bytes) {
        if (ls.shadow_va) {
            gta4_heap_free(ls.shadow_va);
            ls.shadow_va = 0;
            ls.shadow_cap = 0;
        }
        uint32_t va = gta4_heap_alloc(needed_bytes, 1);
        if (!va) return 0u;
        ls.shadow_va = va;
        ls.shadow_cap = needed_bytes;
    }
    return ls.shadow_va;
}

static LockShadow &get_or_create_shadow_locked(uint32_t guest_obj, uint16_t subres_key,
                                               const ObjEntry **created_for = nullptr) {
    uint64_t key = make_lock_key(guest_obj, subres_key);
    auto [it, inserted] = g_shadows.try_emplace(key);
    if (created_for) *created_for = nullptr;
    if (inserted) {
        g_obj_shadow_keys[guest_obj].push_back(key);
        auto oit = g_guest_to_obj.find(guest_obj);
        if (oit != g_guest_to_obj.end()) {
            oit->second.has_shadow = true;
            if (created_for) *created_for = &oit->second;
        }
    }
    return it->second;
}

// Keep lock buffers local to each interface. Touching a surface also records
// its level on the texture, so Release of the surface cannot erase its history.
static bool touch_surface_parent_locked(const ObjEntry &surface) {
#ifdef GTA4_FOLD_ALPHA
    fold_alpha::session.update([&](auto &a) { a.invalidate(surface.parent_va); });
#endif
    auto parent = g_guest_to_obj.find(surface.parent_va);
    if (parent == g_guest_to_obj.end() || !parent->second.allow_first_upload) return false;
    const ObjEntry *created;
    get_or_create_shadow_locked(surface.parent_va, surface.parent_subres, &created);
    return created != nullptr;
}

// Mark before handing the write to DXVK: another thread may lock the level
// as soon as the driver returns. On failure the next lock just copies more.
static void note_2d_destination(uint32_t va, [[maybe_unused]] bool update=false) {
#ifdef GTA4_FOLD_ALPHA
    if (!update) fold_alpha::session.update([&](auto &a) { a.invalidate(va); });
#endif
    std::lock_guard<std::recursive_mutex> lk(g_mtx);
    auto it = g_guest_to_obj.find(va);
    if (it == g_guest_to_obj.end()) return;
    auto &obj = it->second;
    if (obj.kind == GTA4_D3D9_KIND_SURFACE && obj.parent_va)
        touch_surface_parent_locked(obj);
    else
        obj.allow_first_upload = false;  // UpdateTexture may write multiple levels.
}

static void free_shadows_for_object_locked(uint32_t guest_obj) {
    auto sit = g_obj_shadow_keys.find(guest_obj);
    if (sit == g_obj_shadow_keys.end()) return;
    for (uint64_t key : sit->second) {
        auto it = g_shadows.find(key);
        if (it != g_shadows.end()) {
            if (it->second.shadow_va) {
                gta4_heap_free(it->second.shadow_va);
            }
            g_shadows.erase(it);
        }
    }
    g_obj_shadow_keys.erase(sit);
}

/* Compute memory rows & byte width of a locked 2D rect for block-compressed, HDR/float, and linear D3DFORMATs. */
static void calc_surface_lock_layout(D3DFORMAT fmt, uint32_t lw, uint32_t lh,
                                     uint32_t *out_rows, uint32_t *out_row_bytes) {
    if (lw == 0) lw = 1;
    if (lh == 0) lh = 1;

    switch (static_cast<uint32_t>(fmt)) {
        /* 4x4 block compressed, 8 bytes/block */
        case D3DFMT_DXT1:
        case GTA4_FOURCC_ATI1:
            *out_rows = std::max(1u, (lh + 3u) / 4u);
            *out_row_bytes = std::max(1u, (lw + 3u) / 4u) * 8u;
            return;
        /* 4x4 block compressed, 16 bytes/block (BC2/BC3/BC5 normal maps) */
        case D3DFMT_DXT2:
        case D3DFMT_DXT3:
        case D3DFMT_DXT4:
        case D3DFMT_DXT5:
        case GTA4_FOURCC_ATI2:
            *out_rows = std::max(1u, (lh + 3u) / 4u);
            *out_row_bytes = std::max(1u, (lw + 3u) / 4u) * 16u;
            return;
        /* 1 byte/pixel */
        case D3DFMT_R3G3B2:
        case D3DFMT_A8:
        case D3DFMT_P8:
        case D3DFMT_L8:
        case D3DFMT_A4L4:
            *out_rows = lh;
            *out_row_bytes = lw * 1u;
            return;
        /* 2 bytes/pixel */
        case D3DFMT_R5G6B5:
        case D3DFMT_X1R5G5B5:
        case D3DFMT_A1R5G5B5:
        case D3DFMT_A4R4G4B4:
        case D3DFMT_A8R3G3B2:
        case D3DFMT_X4R4G4B4:
        case D3DFMT_A8P8:
        case D3DFMT_A8L8:
        case D3DFMT_V8U8:
        case D3DFMT_L6V5U5:
        case D3DFMT_R16F:
        case D3DFMT_L16:
        case D3DFMT_D16:
        case D3DFMT_D16_LOCKABLE:
        case D3DFMT_D15S1:
        case D3DFMT_YUY2:
        case D3DFMT_UYVY:
        case GTA4_FOURCC_DF16:
            *out_rows = lh;
            *out_row_bytes = lw * 2u;
            return;
        /* 3 bytes/pixel */
        case D3DFMT_R8G8B8:
            *out_rows = lh;
            *out_row_bytes = lw * 3u;
            return;
        /* 8 bytes/pixel */
        case D3DFMT_A16B16G16R16:
        case D3DFMT_Q16W16V16U16:
        case D3DFMT_A16B16G16R16F:
        case D3DFMT_G32R32F:
            *out_rows = lh;
            *out_row_bytes = lw * 8u;
            return;
        /* 16 bytes/pixel */
        case D3DFMT_A32B32G32R32F:
            *out_rows = lh;
            *out_row_bytes = lw * 16u;
            return;
        /* 4 bytes/pixel (A8R8G8B8, X8R8G8B8, R32F, G16R16F, A2R10G10B10, A2B10G10R10, INTZ, DF24, etc.) */
        case D3DFMT_G16R16F:
        case D3DFMT_R32F:
        case D3DFMT_A2R10G10B10:
        case D3DFMT_A2B10G10R10:
        case GTA4_FOURCC_INTZ:
        case GTA4_FOURCC_DF24:
        default:
            *out_rows = lh;
            *out_row_bytes = lw * 4u;
            return;
    }
}

static HWND resolve_guest_hwnd(uint32_t guest_hwnd, uint32_t fallback_hwnd = 0) {
    void *native = nullptr;
    if (guest_hwnd) native = call_get_native_window(guest_hwnd);
    if (!native && fallback_hwnd) native = call_get_native_window(fallback_hwnd);
    if (!native) native = call_get_native_window(0u);
    if (!native && call_wait_for_surface(50)) {
        if (guest_hwnd) native = call_get_native_window(guest_hwnd);
        if (!native && fallback_hwnd) native = call_get_native_window(fallback_hwnd);
        if (!native) native = call_get_native_window(0u);
    }
    return reinterpret_cast<HWND>(native);
}

static void read_guest_pp(uint32_t pp_va, uint32_t focus_hwnd, D3DPRESENT_PARAMETERS *out_pp, uint32_t *out_guest_dev_hwnd) {
    std::memset(out_pp, 0, sizeof(*out_pp));
    uint32_t g_dev_hwnd = rd32(pp_va + 0x1C);
    if (out_guest_dev_hwnd) *out_guest_dev_hwnd = g_dev_hwnd;

    out_pp->BackBufferWidth            = rd32(pp_va + 0x00);
    out_pp->BackBufferHeight           = rd32(pp_va + 0x04);
    out_pp->BackBufferFormat           = static_cast<D3DFORMAT>(rd32(pp_va + 0x08));
    out_pp->BackBufferCount            = rd32(pp_va + 0x0C);
    out_pp->MultiSampleType            = static_cast<D3DMULTISAMPLE_TYPE>(rd32(pp_va + 0x10));
    out_pp->MultiSampleQuality         = rd32(pp_va + 0x14);
    out_pp->SwapEffect                 = static_cast<D3DSWAPEFFECT>(rd32(pp_va + 0x18));
    out_pp->hDeviceWindow              = resolve_guest_hwnd(g_dev_hwnd, focus_hwnd);
    out_pp->Windowed                   = static_cast<BOOL>(rd32(pp_va + 0x20));
    out_pp->EnableAutoDepthStencil     = static_cast<BOOL>(rd32(pp_va + 0x24));
    out_pp->AutoDepthStencilFormat     = static_cast<D3DFORMAT>(rd32(pp_va + 0x28));
    out_pp->Flags                      = rd32(pp_va + 0x2C);
    out_pp->FullScreen_RefreshRateInHz = rd32(pp_va + 0x30);
    out_pp->PresentationInterval       = rd32(pp_va + 0x34);

    const char *force_win = std::getenv("GTA4_FORCE_WINDOWED");
    if (!force_win) force_win = std::getenv("DW8_FORCE_WINDOWED");
    if (force_win && force_win[0] == '1') {
        out_pp->Windowed = TRUE;
        out_pp->FullScreen_RefreshRateInHz = 0;
    }
    if (out_pp->Windowed) {
        out_pp->FullScreen_RefreshRateInHz = 0;
    }
    const char *imm = std::getenv("GTA4_PRESENT_IMMEDIATE");
    if (imm && imm[0] == '1') {
        out_pp->PresentationInterval = D3DPRESENT_INTERVAL_IMMEDIATE;
    }
}

static void write_guest_pp(uint32_t pp_va, const D3DPRESENT_PARAMETERS &pp, uint32_t guest_dev_hwnd) {
    wr32(pp_va + 0x00, pp.BackBufferWidth);
    wr32(pp_va + 0x04, pp.BackBufferHeight);
    wr32(pp_va + 0x08, static_cast<uint32_t>(pp.BackBufferFormat));
    wr32(pp_va + 0x0C, pp.BackBufferCount);
    wr32(pp_va + 0x10, static_cast<uint32_t>(pp.MultiSampleType));
    wr32(pp_va + 0x14, pp.MultiSampleQuality);
    wr32(pp_va + 0x18, static_cast<uint32_t>(pp.SwapEffect));
    wr32(pp_va + 0x1C, guest_dev_hwnd);
    wr32(pp_va + 0x20, static_cast<uint32_t>(pp.Windowed));
    wr32(pp_va + 0x24, static_cast<uint32_t>(pp.EnableAutoDepthStencil));
    wr32(pp_va + 0x28, static_cast<uint32_t>(pp.AutoDepthStencilFormat));
    wr32(pp_va + 0x2C, pp.Flags);
    wr32(pp_va + 0x30, pp.FullScreen_RefreshRateInHz);
    wr32(pp_va + 0x34, pp.PresentationInterval);
}

static void write_guest_adapter_id(uint32_t id_va, const D3DADAPTER_IDENTIFIER9 &id) {
    D3DADAPTER_IDENTIFIER9 patched = id;
#ifdef __APPLE__
    if (patched.Description[0] == '\0' ||
        std::strstr(patched.Description, "DXVK") != nullptr ||
        std::strstr(patched.Description, "Vulkan") != nullptr ||
        std::strstr(patched.Description, "Adapter") != nullptr) {
        char brand[128] = "";
        size_t blen = sizeof(brand) - 1u;
        if (sysctlbyname("machdep.cpu.brand_string", brand, &blen, nullptr, 0) == 0 && brand[0] != '\0') {
            std::snprintf(patched.Description, sizeof(patched.Description), "%s (Metal / DXVK)", brand);
        } else {
            std::snprintf(patched.Description, sizeof(patched.Description), "Apple Silicon GPU (Metal / DXVK)");
        }
    }
#endif
    uint8_t *dst = static_cast<uint8_t *>(GTA4_PTR(id_va));
    std::memset(dst, 0, 1100);
    std::memcpy(dst + 0,    patched.Driver, 512);
    std::memcpy(dst + 512,  patched.Description, 512);
    std::memcpy(dst + 1024, patched.DeviceName, 32);
    wr32(id_va + 1056, patched.DriverVersion.LowPart);
    wr32(id_va + 1060, static_cast<uint32_t>(patched.DriverVersion.HighPart));
    wr32(id_va + 1064, patched.VendorId);
    wr32(id_va + 1068, patched.DeviceId);
    wr32(id_va + 1072, patched.SubSysId);
    wr32(id_va + 1076, patched.Revision);
    std::memcpy(dst + 1080, &patched.DeviceIdentifier, 16);
    wr32(id_va + 1096, patched.WHQLLevel);
}

#ifndef GTA4_FOLD8_CE
static void patch_rage_caps(D3DCAPS9 &caps) {
    caps.NumSimultaneousRTs = std::max<DWORD>(caps.NumSimultaneousRTs, 4u);
    caps.PrimitiveMiscCaps |= D3DPMISCCAPS_MRTPOSTPIXELSHADERBLENDING |
                              D3DPMISCCAPS_MRTINDEPENDENTBITDEPTHS;
    caps.MaxAnisotropy = std::max<DWORD>(caps.MaxAnisotropy, 16u);
    caps.VertexTextureFilterCaps |= D3DPTFILTERCAPS_MINFPOINT | D3DPTFILTERCAPS_MAGFPOINT;
    caps.VertexShaderVersion = 0xFFFE0300u;
    caps.PixelShaderVersion  = 0xFFFF0300u;
    caps.MaxVertexShaderConst = std::max<DWORD>(caps.MaxVertexShaderConst, 256u);
}
#endif

static uint32_t bridge_lock_2d(uint32_t guest_obj, uint16_t subres_key,
                               const D3DSURFACE_DESC &desc,
                               const D3DLOCKED_RECT &real_lr,
                               const RECT *rect, DWORD flags,
                               uint32_t guest_lr_va) {
    uint32_t lw = desc.Width;
    uint32_t lh = desc.Height;
    bool has_subrect = false;
    if (rect) {
        int32_t rw = rect->right - rect->left;
        int32_t rh = rect->bottom - rect->top;
        lw = rw > 0 ? static_cast<uint32_t>(rw) : 1u;
        lh = rh > 0 ? static_cast<uint32_t>(rh) : 1u;
        has_subrect = true;
    }

    uint32_t rows = 1, row_bytes = 4;
    calc_surface_lock_layout(desc.Format, lw, lh, &rows, &row_bytes);

    /* DXVK reports width (e.g. 64) for ATI1/ATI2 FourCC pitch instead of block-row bytes;
     * clamp up to calc_surface_lock_layout's row_bytes so block-compressed surfaces never truncate. */
    uint32_t dxvk_pitch = real_lr.Pitch > 0 ? static_cast<uint32_t>(real_lr.Pitch) : row_bytes;
    uint32_t pitch = std::max(row_bytes, dxvk_pitch);
    uint32_t copy_row = std::min(row_bytes, pitch);
    uint64_t total_sz64 = static_cast<uint64_t>(pitch) * static_cast<uint64_t>(rows);
    if (total_sz64 == 0) total_sz64 = 16;
    if (total_sz64 > 256ULL * 1024ULL * 1024ULL) total_sz64 = 256ULL * 1024ULL * 1024ULL;
    uint32_t total_sz = static_cast<uint32_t>(total_sz64);

    uint32_t sva = 0;
    bool should_readback = false;
    {
        std::lock_guard<std::recursive_mutex> lk(g_mtx);
        const ObjEntry *created;
        LockShadow &ls = get_or_create_shadow_locked(guest_obj, subres_key, &created);
        bool fresh = created && created->allow_first_upload;
        if (created && created->parent_va)
            fresh = touch_surface_parent_locked(*created);
        sva = ensure_shadow_buf(ls, total_sz);
        if (!sva) {
            return hr_u32(E_OUTOFMEMORY);
        }

        // A writable lock may change only a few bytes. DXVK ignores DISCARD
        // for subrects, non-default pools and NOOVERWRITE. READONLY always
        // needs the mapping, even with a cached level-zero descriptor.
        const bool full = !rect || (!rect->left && !rect->top && lw == desc.Width && lh == desc.Height);
        const bool discard = (flags & D3DLOCK_DISCARD) && !(flags & D3DLOCK_NOOVERWRITE) &&
                             desc.Pool == D3DPOOL_DEFAULT;
        should_readback = (flags & D3DLOCK_READONLY) || !full || (!fresh && !discard);
        ls.real_ptr = real_lr.pBits;
        ls.pitch = pitch;
        ls.rows = rows;
        ls.copy_row_bytes = copy_row;
        ls.linear_size = 0;
        ls.flags = flags;
        ls.has_subrect = has_subrect;
        ls.locked = true;
    }

    if (real_lr.pBits && should_readback) {
        uint8_t *dst = static_cast<uint8_t *>(GTA4_PTR(sva));
        const uint8_t *src = static_cast<const uint8_t *>(real_lr.pBits);
        if (!has_subrect) {
            std::memcpy(dst, src, total_sz);
        } else {
            for (uint32_t r = 0; r < rows; ++r) {
                std::memcpy(dst + static_cast<size_t>(r) * pitch,
                            src + static_cast<size_t>(r) * pitch,
                            copy_row);
            }
        }
    }

    if (guest_lr_va) {
        wr32(guest_lr_va + 0, pitch);
        wr32(guest_lr_va + 4, sva);
    }
    return hr_u32(D3D_OK);
}

static void bridge_unlock_2d_commit(uint32_t guest_obj, uint16_t subres_key) {
    void    *real_ptr = nullptr;
    uint32_t shadow_va = 0;
    uint32_t pitch = 0;
    uint32_t rows = 0;
    uint32_t copy_row_bytes = 0;
    bool     has_subrect = false;
    bool     do_copy = false;
#ifndef GTA4_FOLD8_CE
    uint32_t btn_tex_va = 0;
    uint32_t btn_w = 0;
    uint32_t btn_h = 0;
#endif
    {
        std::lock_guard<std::recursive_mutex> lk(g_mtx);
        auto it = g_shadows.find(make_lock_key(guest_obj, subres_key));
        if (it == g_shadows.end()) return;
        LockShadow &ls = it->second;
        if (ls.locked) {
            if (!(ls.flags & D3DLOCK_READONLY) && ls.real_ptr && ls.shadow_va && ls.rows > 0) {
                real_ptr       = ls.real_ptr;
                shadow_va      = ls.shadow_va;
                pitch          = ls.pitch;
                rows           = ls.rows;
                copy_row_bytes = ls.copy_row_bytes;
                has_subrect    = ls.has_subrect;
#ifdef GTA4_FOLD_ALPHA
                fold_alpha::session.update([&](auto &a) {
                    a.copy(guest_obj, subres_key, static_cast<const uint8_t *>(GTA4_PTR(shadow_va)),
                           pitch, rows, ls.shadow_cap, !has_subrect && (!ls.flags || ls.flags == D3DLOCK_NOSYSLOCK));
                });
#endif
                ls.ever_written = true;
                do_copy        = true;
#ifndef GTA4_FOLD8_CE
                if (subres_key == 0u && !has_subrect) {
                    auto is_btn_fmt = [](uint32_t fmt) {
                        return fmt == static_cast<uint32_t>(D3DFMT_A8R8G8B8) ||
                               fmt == static_cast<uint32_t>(D3DFMT_X8R8G8B8) ||
                               fmt == static_cast<uint32_t>(D3DFMT_A8B8G8R8) ||
                               fmt == static_cast<uint32_t>(D3DFMT_X8B8G8R8);
                    };
                    auto oit = g_guest_to_obj.find(guest_obj);
                    if (oit != g_guest_to_obj.end()) {
                        if (oit->second.kind == GTA4_D3D9_KIND_TEXTURE &&
                            is_btn_fmt(oit->second.format) &&
                            oit->second.width > 0u && oit->second.width <= 1024u &&
                            oit->second.height > 0u && oit->second.height <= 1024u &&
                            rows == oit->second.height &&
                            copy_row_bytes >= oit->second.width * 4u &&
                            pitch >= oit->second.width * 4u) {
                            btn_tex_va = guest_obj;
                            btn_w      = oit->second.width;
                            btn_h      = oit->second.height;
                        } else if (oit->second.kind == GTA4_D3D9_KIND_SURFACE &&
                                   oit->second.parent_va != 0u) {
                            auto pit = g_guest_to_obj.find(oit->second.parent_va);
                            if (pit != g_guest_to_obj.end() &&
                                pit->second.kind == GTA4_D3D9_KIND_TEXTURE &&
                                is_btn_fmt(pit->second.format) &&
                                oit->second.width == pit->second.width &&
                                oit->second.height == pit->second.height &&
                                pit->second.width > 0u && pit->second.width <= 1024u &&
                                pit->second.height > 0u && pit->second.height <= 1024u &&
                                rows == pit->second.height &&
                                copy_row_bytes >= pit->second.width * 4u &&
                                pitch >= pit->second.width * 4u) {
                                btn_tex_va = oit->second.parent_va;
                                btn_w      = pit->second.width;
                                btn_h      = pit->second.height;
                            }
                        }
                    }
                }
#endif
            }
            ls.locked = false;
            ls.real_ptr = nullptr;
        }
    }
    if (do_copy) {
#ifndef GTA4_FOLD8_CE
        if (btn_tex_va != 0u && is_valid_guest_com_va(btn_tex_va)) {
            int btn = gta4_rp6_identify_button_tex(btn_w, btn_h, pitch, GTA4_PTR(shadow_va));
            if (btn > GTA4_RP6_BTN_NONE) {
                __atomic_store_n(reinterpret_cast<uint32_t *>(GTA4_PTR(btn_tex_va + 0x1Cu)),
                                 static_cast<uint32_t>(static_cast<int32_t>(btn)),
                                 __ATOMIC_RELEASE);
            }
        }
#endif
        uint8_t *dst = static_cast<uint8_t *>(real_ptr);
        const uint8_t *src = static_cast<const uint8_t *>(GTA4_PTR(shadow_va));
        if (!has_subrect) {
            std::memcpy(dst, src, static_cast<size_t>(pitch) * rows);
        } else {
            for (uint32_t r = 0; r < rows; ++r) {
                std::memcpy(dst + static_cast<size_t>(r) * pitch,
                            src + static_cast<size_t>(r) * pitch,
                            copy_row_bytes);
            }
        }
    }
}

static uint32_t bridge_lock_3d(uint32_t guest_obj, uint16_t subres_key,
                               const D3DVOLUME_DESC &desc,
                               const D3DLOCKED_BOX &real_lb,
                               const D3DBOX *box, DWORD flags,
                               uint32_t guest_lb_va) {
    uint32_t lw = desc.Width;
    uint32_t lh = desc.Height;
    uint32_t ld = desc.Depth;
    bool has_subbox = false;
    if (box) {
        lw = (box->Right > box->Left) ? (box->Right - box->Left) : 1u;
        lh = (box->Bottom > box->Top) ? (box->Bottom - box->Top) : 1u;
        ld = (box->Back > box->Front) ? (box->Back - box->Front) : 1u;
        has_subbox = true;
    }

    uint32_t rows = 1, row_bytes = 4;
    calc_surface_lock_layout(desc.Format, lw, lh, &rows, &row_bytes);

    uint32_t row_pitch = real_lb.RowPitch > 0 ? static_cast<uint32_t>(real_lb.RowPitch) : row_bytes;
    uint64_t min_slice64 = static_cast<uint64_t>(row_pitch) * static_cast<uint64_t>(rows);
    uint32_t slice_pitch = (real_lb.SlicePitch > 0 && static_cast<uint64_t>(real_lb.SlicePitch) >= min_slice64)
        ? static_cast<uint32_t>(real_lb.SlicePitch)
        : static_cast<uint32_t>(std::min<uint64_t>(min_slice64, 256ULL * 1024ULL * 1024ULL));
    uint32_t slices = std::max(1u, ld);
    uint32_t copy_row = std::min(row_bytes, row_pitch);
    uint64_t total_sz64 = static_cast<uint64_t>(slice_pitch) * static_cast<uint64_t>(slices);
    if (total_sz64 == 0) total_sz64 = 16;
    if (total_sz64 > 256ULL * 1024ULL * 1024ULL) total_sz64 = 256ULL * 1024ULL * 1024ULL;
    uint32_t total_sz = static_cast<uint32_t>(total_sz64);

    uint32_t sva = 0;
    bool should_readback = false;
    {
        std::lock_guard<std::recursive_mutex> lk(g_mtx);
        LockShadow &ls = get_or_create_shadow_locked(guest_obj, subres_key);
        sva = ensure_shadow_buf(ls, total_sz);
        if (!sva) {
            return hr_u32(E_OUTOFMEMORY);
        }

        should_readback = (ls.ever_written && !(flags & D3DLOCK_DISCARD)) ||
                          ((flags & D3DLOCK_READONLY) != 0 && desc.Pool == D3DPOOL_SYSTEMMEM);
        ls.real_ptr = real_lb.pBits;
        ls.pitch = row_pitch;
        ls.rows = rows;
        ls.slice_pitch = slice_pitch;
        ls.slices = slices;
        ls.copy_row_bytes = copy_row;
        ls.linear_size = 0;
        ls.flags = flags;
        ls.has_subrect = has_subbox;
        ls.locked = true;
    }

    if (real_lb.pBits && should_readback) {
        uint8_t *dst = static_cast<uint8_t *>(GTA4_PTR(sva));
        const uint8_t *src = static_cast<const uint8_t *>(real_lb.pBits);
        if (!has_subbox) {
            std::memcpy(dst, src, total_sz);
        } else {
            for (uint32_t z = 0; z < slices; ++z) {
                size_t z_off = static_cast<size_t>(z) * slice_pitch;
                for (uint32_t r = 0; r < rows; ++r) {
                    size_t off = z_off + static_cast<size_t>(r) * row_pitch;
                    std::memcpy(dst + off, src + off, copy_row);
                }
            }
        }
    }

    if (guest_lb_va) {
        wr32(guest_lb_va + 0, row_pitch);
        wr32(guest_lb_va + 4, slice_pitch);
        wr32(guest_lb_va + 8, sva);
    }
    return hr_u32(D3D_OK);
}

static void bridge_unlock_3d_commit(uint32_t guest_obj, uint16_t subres_key) {
    void    *real_ptr = nullptr;
    uint32_t shadow_va = 0;
    uint32_t row_pitch = 0;
    uint32_t rows = 0;
    uint32_t slice_pitch = 0;
    uint32_t slices = 0;
    uint32_t copy_row_bytes = 0;
    bool     has_subbox = false;
    bool     do_copy = false;
    {
        std::lock_guard<std::recursive_mutex> lk(g_mtx);
        auto it = g_shadows.find(make_lock_key(guest_obj, subres_key));
        if (it == g_shadows.end()) return;
        LockShadow &ls = it->second;
        if (ls.locked) {
            if (!(ls.flags & D3DLOCK_READONLY) && ls.real_ptr && ls.shadow_va &&
                ls.rows > 0 && ls.slices > 0) {
                real_ptr       = ls.real_ptr;
                shadow_va      = ls.shadow_va;
                row_pitch      = ls.pitch;
                rows           = ls.rows;
                slice_pitch    = ls.slice_pitch;
                slices         = ls.slices;
                copy_row_bytes = ls.copy_row_bytes;
                has_subbox     = ls.has_subrect;
                ls.ever_written = true;
                do_copy        = true;
            }
            ls.locked = false;
            ls.real_ptr = nullptr;
        }
    }
    if (do_copy) {
        uint8_t *dst = static_cast<uint8_t *>(real_ptr);
        const uint8_t *src = static_cast<const uint8_t *>(GTA4_PTR(shadow_va));
        if (!has_subbox) {
            std::memcpy(dst, src, static_cast<size_t>(slice_pitch) * slices);
        } else {
            for (uint32_t z = 0; z < slices; ++z) {
                size_t z_off = static_cast<size_t>(z) * slice_pitch;
                for (uint32_t r = 0; r < rows; ++r) {
                    size_t off = z_off + static_cast<size_t>(r) * row_pitch;
                    std::memcpy(dst + off, src + off, copy_row_bytes);
                }
            }
        }
    }
}

#ifdef GTA4_MAC_VISUAL
extern "C" bool visual_wants_frame(uint32_t);
extern "C" FILE *visual_capture(uint32_t, unsigned, unsigned);
#endif

static void dump_backbuffer_to_ppm(IDirect3DDevice9 *dev, uint32_t frame_num, const std::string &path) {
    if (!dev || path.empty()) return;

    IDirect3DSurface9 *bb = nullptr;
    HRESULT hr = dev->GetBackBuffer(0, 0, D3DBACKBUFFER_TYPE_MONO, &bb);
    if (FAILED(hr) || !bb) {
        std::fprintf(stderr, "[d3d9/dxvk] Frame dump #%u: GetBackBuffer failed (hr=0x%08X)\n",
                     frame_num, hr_u32(hr));
        return;
    }

    D3DSURFACE_DESC desc{};
    bb->GetDesc(&desc);

    IDirect3DSurface9 *resolved = nullptr;
    IDirect3DSurface9 *src_surf = bb;
    if (desc.MultiSampleType != D3DMULTISAMPLE_NONE) {
        hr = dev->CreateRenderTarget(desc.Width, desc.Height, desc.Format,
                                     D3DMULTISAMPLE_NONE, 0, FALSE, &resolved, nullptr);
        if (SUCCEEDED(hr) && resolved) {
            if (SUCCEEDED(dev->StretchRect(bb, nullptr, resolved, nullptr, D3DTEXF_NONE))) {
                src_surf = resolved;
            }
        }
    }

    IDirect3DSurface9 *sys_surf = nullptr;
    hr = dev->CreateOffscreenPlainSurface(desc.Width, desc.Height, desc.Format,
                                          D3DPOOL_SYSTEMMEM, &sys_surf, nullptr);
    if (FAILED(hr) || !sys_surf) {
        std::fprintf(stderr, "[d3d9/dxvk] Frame dump #%u: CreateOffscreenPlainSurface failed (hr=0x%08X)\n",
                     frame_num, hr_u32(hr));
        if (resolved) resolved->Release();
        bb->Release();
        return;
    }

    hr = dev->GetRenderTargetData(src_surf, sys_surf);
    if (FAILED(hr)) {
        std::fprintf(stderr, "[d3d9/dxvk] Frame dump #%u: GetRenderTargetData failed (hr=0x%08X)\n",
                     frame_num, hr_u32(hr));
        sys_surf->Release();
        if (resolved) resolved->Release();
        bb->Release();
        return;
    }

    D3DLOCKED_RECT lr{};
    hr = sys_surf->LockRect(&lr, nullptr, D3DLOCK_READONLY);
    if (SUCCEEDED(hr) && lr.pBits) {
#ifdef GTA4_MAC_VISUAL
        FILE *fp = path == ":visual:" ? visual_capture(frame_num,desc.Width,desc.Height)
                                      : std::fopen(path.c_str(), "wb");
#else
        FILE *fp = std::fopen(path.c_str(), "wb");
#endif
        if (fp) {
            std::fprintf(fp, "P6\n%u %u\n255\n", desc.Width, desc.Height);
            std::vector<uint8_t> row_rgb(static_cast<size_t>(desc.Width) * 3u);
            const uint8_t *base = static_cast<const uint8_t *>(lr.pBits);
            bool is_rgba = (desc.Format == D3DFMT_A8B8G8R8 || desc.Format == D3DFMT_X8B8G8R8);
            bool is_565  = (desc.Format == D3DFMT_R5G6B5);
            for (uint32_t y = 0; y < desc.Height; ++y) {
                const uint8_t *row = base + static_cast<size_t>(y) * static_cast<size_t>(lr.Pitch);
                if (is_565) {
                    const uint16_t *p16 = reinterpret_cast<const uint16_t *>(row);
                    for (uint32_t x = 0; x < desc.Width; ++x) {
                        uint16_t v = p16[x];
                        row_rgb[x * 3 + 0] = static_cast<uint8_t>(((v >> 11) & 0x1F) * 255 / 31);
                        row_rgb[x * 3 + 1] = static_cast<uint8_t>(((v >> 5) & 0x3F) * 255 / 63);
                        row_rgb[x * 3 + 2] = static_cast<uint8_t>((v & 0x1F) * 255 / 31);
                    }
                } else if (is_rgba) {
                    for (uint32_t x = 0; x < desc.Width; ++x) {
                        row_rgb[x * 3 + 0] = row[x * 4 + 0];
                        row_rgb[x * 3 + 1] = row[x * 4 + 1];
                        row_rgb[x * 3 + 2] = row[x * 4 + 2];
                    }
                } else {
                    for (uint32_t x = 0; x < desc.Width; ++x) {
                        row_rgb[x * 3 + 0] = row[x * 4 + 2];
                        row_rgb[x * 3 + 1] = row[x * 4 + 1];
                        row_rgb[x * 3 + 2] = row[x * 4 + 0];
                    }
                }
                std::fwrite(row_rgb.data(), 1, row_rgb.size(), fp);
            }
#ifdef GTA4_MAC_VISUAL
            if (path == ":visual:") std::fflush(fp);
            else
#endif
            {
            std::fclose(fp);
            std::fprintf(stderr, "[d3d9/dxvk] Dumped frame #%u (%ux%u, fmt=%u) to %s\n",
                         frame_num, desc.Width, desc.Height, static_cast<uint32_t>(desc.Format), path.c_str());
            }
        }
        sys_surf->UnlockRect();
    }

    sys_surf->Release();
    if (resolved) resolved->Release();
    bb->Release();
}

static HRESULT flush_dyn_slot_spans(uint32_t slot_idx) {
    if (slot_idx == 0u || slot_idx >= kObjSlotCap) return D3DERR_INVALIDCALL;
    std::unique_lock<std::recursive_mutex> stripe(g_slot_stripes[slot_idx & (kSlotStripes - 1u)]);
    DynBufState &live = g_dyn_states[slot_idx];
    if (live.flushing) return D3DERR_INVALIDCALL;
    if (!live.span_count) return D3D_OK;

    ObjSlot &s = g_obj_slots[slot_idx];
    const auto tag = s.tag.load(std::memory_order_acquire);
    IUnknown *u = s.ptr.load(std::memory_order_relaxed);
    if (!tag || !u) {
#ifdef GTA4_FOLD8_CE
        if (fold_trace::active()) fold_trace::event("stage_drop", 0, {slot_idx, live.span_count, tag ? 2u : 1u});
        g_fold_dx.dropped(live);
#endif
        live.span_count = 0u;
        return D3D_OK;
    }

    // Release can retire and rebind this slot during a driver call. Pin the
    // COM object and snapshot only the committed ranges, never the slot.
    const auto kind = s.kind;
    [[maybe_unused]] const auto va = s.va.load(std::memory_order_relaxed);
    const uint32_t n = live.span_count;
    DynSpan spans[kDynMaxSpansPerBuf];
    std::memcpy(spans, live.spans, n * sizeof(DynSpan));
    u->AddRef();
    live.span_count = 0u; // Retiring the slot must not count in-flight writes as lost.
    live.flushing = true;
    stripe.unlock();
#ifdef GTA4_FOLD8_CE
    if (fold_trace::active()) {
        for (uint32_t k = 0; k < n; ++k) {
            const DynSpan &sp = spans[k];
            fold_trace::event("stage_span", 0, {va, fold_trace::id(u), k, sp.offset, sp.size, sp.flags});
        }
    }
#endif
    HRESULT result = D3D_OK;
    // Merge consecutive touching ranges with identical flags, but always copy
    // in guest order. A later overlapping write wins even at a lower offset.
    uint32_t i = 0u;
    while (i < n) {
        const DWORD lock_flags = spans[i].flags;
        uint32_t lock_off = spans[i].offset;
        uint32_t end = lock_off + spans[i].size;
        uint32_t j = i + 1u;
        while (j < n && spans[j].flags == lock_flags) {
            const DynSpan &next = spans[j];
            if (next.offset > end || next.offset + next.size < lock_off) break;
            if (next.offset < lock_off) lock_off = next.offset;
            if (next.offset + next.size > end) end = next.offset + next.size;
            ++j;
        }
        const uint32_t lock_sz = end - lock_off;
        void *real_ptr = nullptr;
        HRESULT hr = D3DERR_INVALIDCALL;
        if (kind == GTA4_D3D9_KIND_VBUFFER) {
            hr = static_cast<IDirect3DVertexBuffer9 *>(u)->Lock(lock_off, lock_sz, &real_ptr, lock_flags);
        } else if (kind == GTA4_D3D9_KIND_IBUFFER) {
            hr = static_cast<IDirect3DIndexBuffer9 *>(u)->Lock(lock_off, lock_sz, &real_ptr, lock_flags);
        }
#ifdef GTA4_FOLD8_CE
        if (fold_trace::active())
            fold_trace::event("stage_lock", hr_u32(hr), {va,
                              fold_trace::id(u), lock_off, lock_sz, uint32_t(lock_flags), j - i, real_ptr != nullptr});
#endif
        if (SUCCEEDED(hr)) {
            if (real_ptr) {
                auto *dst = static_cast<uint8_t *>(real_ptr);
                for (uint32_t k = i; k < j; ++k) {
                    const DynSpan &sp = spans[k];
                    std::memcpy(dst + (sp.offset - lock_off), GTA4_PTR(sp.staging_va), sp.size);
                }
            }
            hr = kind == GTA4_D3D9_KIND_VBUFFER
                ? static_cast<IDirect3DVertexBuffer9 *>(u)->Unlock()
                : static_cast<IDirect3DIndexBuffer9 *>(u)->Unlock();
#ifdef GTA4_FOLD8_CE
            if (fold_trace::active())
                fold_trace::event("stage_unlock", hr_u32(hr), {va,
                                  fold_trace::id(u), lock_off, lock_sz});
            g_fold_dx.stage_unlock.record(hr);
#endif
            if (!real_ptr && SUCCEEDED(hr)) hr = D3DERR_INVALIDCALL;
#ifdef GTA4_FOLD8_CE
            if (!real_ptr) g_fold_dx.stage_lock.record(D3DERR_INVALIDCALL);
        } else {
            g_fold_dx.stage_lock.record(hr);
#endif
        }
        if (FAILED(hr)) {
            result = hr;
            break;
        }
        g_stat_dyn_flushes.fetch_add(1ull, std::memory_order_relaxed);
        i = j;
    }

    stripe.lock();
    if (live.flushing && s.tag.load(std::memory_order_relaxed) == tag &&
        s.ptr.load(std::memory_order_relaxed) == u) {
        live.flushing = false;
        // Never replay a committed DISCARD when retrying the remaining tail.
        if (i) s.buf_ever_unlocked = 1u;
        if (i < n) {
            live.span_count = static_cast<uint8_t>(n - i);
            std::memcpy(live.spans, spans + i, live.span_count * sizeof(DynSpan));
        }
#ifdef GTA4_FOLD8_CE
    } else if (i < n) {
        g_fold_dx.lost.fetch_add(n - i, std::memory_order_relaxed);
#endif
    }
    stripe.unlock();
    u->Release();
    return result;
}

#ifdef __APPLE__
static void mkdir_recursive(const std::string &path) {
    if (path.empty()) return;
    std::string cur;
    cur.reserve(path.size());
    for (size_t i = 0; i < path.size(); ++i) {
        cur.push_back(path[i]);
        if ((path[i] == '/' && i > 0) || i + 1 == path.size()) {
            if (mkdir(cur.c_str(), 0755) != 0 && errno != EEXIST) {
                /* best effort */
            }
        }
    }
}
#endif

static void apply_turnip_dxvk_defaults() {
    setenv("DXVK_WSI_DRIVER", "SDL2", 0);
    setenv("DXVK_STATE_CACHE", "1", 0);
#ifdef __APPLE__
    setenv("MVK_CONFIG_RESUME_LOST_DEVICE", "1", 0);
    setenv("MVK_CONFIG_FAST_MATH_ENABLED", "1", 0);
#endif
    const char *home = std::getenv("HOME");
#ifdef __APPLE__
    const char *existing_cache = std::getenv("DXVK_STATE_CACHE_PATH");
    if (!existing_cache || !existing_cache[0]) {
        std::string cache_dir = (home && home[0])
            ? (std::string(home) + "/Library/Caches/LibreCityIV/dxvk")
            : std::string("/tmp/gta4_dxvk_cache");
        mkdir_recursive(cache_dir);
        setenv("DXVK_STATE_CACHE_PATH", cache_dir.c_str(), 1);
    }
#else
    if (home && home[0]) {
        std::string cache_dir = std::string(home) + "/.cache/gta4_dxvk_cache";
        setenv("DXVK_STATE_CACHE_PATH", cache_dir.c_str(), 0);
    } else {
        setenv("DXVK_STATE_CACHE_PATH", "/tmp/gta4_dxvk_cache", 0);
    }
#endif
#ifdef __APPLE__
    setenv("DXVK_CONFIG",
           "dxvk.enableGraphicsPipelineLibrary = False; "
           "dxvk.numCompilerThreads = 4; "
           "dxvk.trackPipelineLifetime = True; "
           "dxvk.maxMemoryBudget = 4096; "
#ifdef GTA4_MAC_VISUAL
           // Same depth-format choice as Fold8. Exposing DF24 selects
           // a different CE waterFx pass even for identical vendor IDs.
           "d3d9.supportDFFormats = False; d3d9.maxFrameRate = 30; "
#endif
           "d3d9.maxAvailableMemory = 1792; "
           "d3d9.deferSurfaceCreation = True; "
           "d3d9.maxFrameLatency = 1; "
           "d3d9.numBackBuffers = 3",
           0);
#elif !defined(GTA4_FOLD8_CE)
    setenv("DXVK_CONFIG",
           "dxvk.enableGraphicsPipelineLibrary = False; "
           "dxvk.numCompilerThreads = 3; "
           "dxvk.trackPipelineLifetime = True; "
           "dxvk.maxMemoryBudget = 3072; "
           "d3d9.maxAvailableMemory = 2048; "
           "d3d9.deferSurfaceCreation = True; "
           "d3d9.maxFrameLatency = 1; "
           "d3d9.numBackBuffers = 3",
           0);
#endif
}

static uint32_t do_hot_recreate_swapchain(IDirect3DDevice9 *dev) {
    if (!dev) return hr_u32(D3DERR_INVALIDCALL);
#if defined(__ANDROID__) && defined(GTA4_FOLD8_CE)
    WindowUse use;
    if (!use.window) return hr_u32(D3DERR_DEVICELOST);
#endif
    auto t0 = std::chrono::steady_clock::now();

    /* On Android, DXVK's patched D3D9SwapChainEx monitors gta4_android_get_surface_generation()
     * inside Present and recreates only VkSwapchainKHR without destroying VkDevice/VkPipeline.
     * When IDirect3DDevice9Ex is active, ResetEx recreates only the swapchain while preserving
     * all D3DPOOL_DEFAULT resources and compiled VkPipelines. */
    HRESULT hr = D3D_OK;
    IDirect3DDevice9Ex *dev_ex = nullptr;
    if (SUCCEEDED(dev->QueryInterface(IID_IDirect3DDevice9Ex, reinterpret_cast<void **>(&dev_ex))) && dev_ex) {
        D3DPRESENT_PARAMETERS pp = g_last_present_pp;
        pp.hDeviceWindow = resolve_guest_hwnd(g_last_guest_dev_hwnd);
        if (pp.BackBufferWidth > 0u && pp.BackBufferHeight > 0u) {
#ifdef GTA4_FOLD_ALPHA
            auto boundary=fold_batch::gpu.observeBoundary(true);
#endif
            hr = dev_ex->ResetEx(&pp, nullptr);
            if (hr == D3DERR_INVALIDCALL) {
                /* Default-pool resources can prohibit ResetEx. Let the primary
                 * Present recover; a probe swapchain can retire the live one. */
                IDirect3DSwapChain9 *sc = nullptr;
                if (SUCCEEDED(dev->GetSwapChain(0, &sc)) && sc) {
                    D3DPRESENT_PARAMETERS cur_pp{};
                    if (SUCCEEDED(sc->GetPresentParameters(&cur_pp))) {
                        g_last_present_pp = cur_pp;
                    }
                    sc->Release();
                }
            }
        }
        dev_ex->Release();
    } else {
        /* For non-Ex device, attempt Reset if no unmanaged default resources block it;
         * otherwise swapchain recovery happens transparently via DXVK surface generation / Present. */
        IDirect3DSwapChain9 *sc = nullptr;
        if (SUCCEEDED(dev->GetSwapChain(0, &sc)) && sc) {
            D3DPRESENT_PARAMETERS pp{};
            if (SUCCEEDED(sc->GetPresentParameters(&pp))) {
                g_last_present_pp = pp;
            }
            sc->Release();
        }
    }

    auto t1 = std::chrono::steady_clock::now();
    g_last_hot_recreate_us = static_cast<uint32_t>(
        std::chrono::duration_cast<std::chrono::microseconds>(t1 - t0).count());
    return hr_u32(hr);
}

static std::atomic<uint32_t> g_dxvk_frame_seq{1u};

static uint32_t common_present_impl(IDirect3DDevice9 *dev, IDirect3DSwapChain9 *sc,
                                    uint32_t src_rect_va, uint32_t dst_rect_va,
                                    uint32_t override_hwnd, uint32_t dirty_va,
                                    uint32_t flags, uint32_t frame_num) {
    g_dxvk_frame_seq.fetch_add(1u, std::memory_order_relaxed);
    gta4_dxvk_flush_dynamic_buffers();
#ifdef GTA4_FOLD8_CE
    if (fold_batch::gpu.phaseActive.load(std::memory_order_acquire))
        fold_batch::gpu.beforePresent(dev, frame_num);
#endif
    leave_render_frame_gate(false);
    note_render_thread(true);

    // Pin the window before resolving any HWND or attempting a device reset.
    if ((!dev && !sc) || !call_begin_present()) {
        dyn_arena_flip(frame_num);
        return hr_u32(D3D_OK);
    }

    // DXVK's Presenter compares its own surface generation on each acquire,
    // including swap-chain Present. D3D_OK can mean no image was acquired.
    // Leave retries to that presenter, without resetting the whole device.
    const bool primary = dev && !sc && dev == g_active_device.load(std::memory_order_acquire);

#ifdef GTA4_MAC_VISUAL
    if (dev && visual_wants_frame(frame_num))
        dump_backbuffer_to_ppm(dev, frame_num, ":visual:");
#endif
    /* Capture backbuffer BEFORE Present() so D3DSWAPEFFECT_DISCARD preserves rendered frame */
#ifdef GTA4_FOLD8_CE
    if (dev && fold_trace::active()) {
        const auto output = fold_trace::writer.image(frame_num);
        if (!output.empty()) dump_backbuffer_to_ppm(dev, frame_num, output);
    }
#endif
    if (__builtin_expect(g_has_dump_frames.load(std::memory_order_acquire), 0) && dev) {
        std::vector<std::string> dump_paths;
        {
            std::lock_guard<std::recursive_mutex> lk(g_mtx);
            for (const auto &entry : g_dump_frames) {
                if (entry.frame_num == frame_num && !entry.ppm_path.empty()) {
                    dump_paths.push_back(entry.ppm_path);
                }
            }
        }
        for (const auto &p : dump_paths) {
            dump_backbuffer_to_ppm(dev, frame_num, p);
        }
    }

    const RECT *src_rect = src_rect_va ? static_cast<const RECT *>(GTA4_PTR(src_rect_va)) : nullptr;
    const RECT *dst_rect = dst_rect_va ? static_cast<const RECT *>(GTA4_PTR(dst_rect_va)) : nullptr;
    HWND win = override_hwnd ? resolve_guest_hwnd(override_hwnd) : nullptr;
    const RGNDATA *dirty = dirty_va ? static_cast<const RGNDATA *>(GTA4_PTR(dirty_va)) : nullptr;

    HRESULT hr = D3D_OK;
    g_in_present.fetch_add(1u, std::memory_order_acq_rel);
    if (sc) hr = sc->Present(src_rect, dst_rect, win, dirty, flags);
    else    hr = dev->Present(src_rect, dst_rect, win, dirty);
    g_in_present.fetch_sub(1u, std::memory_order_acq_rel);

#ifdef GTA4_FOLD8_CE
    fold_presented_frame = frame_num;
#endif
    if (hr == D3DERR_DEVICELOST && primary)
        (void)do_hot_recreate_swapchain(dev);
    call_end_present();
    dyn_arena_flip(frame_num);
    return hr_u32(hr);
}

} /* anonymous namespace */

extern "C" {

void gta4_d3d9_set_window_hooks(const gta4_d3d9_window_hooks_t *hooks) {
    std::lock_guard<std::mutex> lk(g_win_hooks_mtx);
    if (hooks) g_win_hooks = *hooks;
    else       std::memset(&g_win_hooks, 0, sizeof(g_win_hooks));
}

int gta4_dxvk_is_active(void) {
    return g_backend_active.load(std::memory_order_acquire) ? 1 : 0;
}

gta4_dxvk_surface_wait_t gta4_dxvk_wait_for_surface_event(void) {
    if (!g_backend_active.load(std::memory_order_acquire))
        return GTA4_DXVK_WAIT_NO_DEVICE;
#ifdef GTA4_FOLD8_CE
    // The UI can lose its surface while the guest releases the device or
    // shuts down. Pin under the registry lock, then drop the lock before
    // waiting or calling into DXVK.
    fold_batch::Ref<IDirect3DDevice9> pinned;
    {
        std::lock_guard hold(g_mtx);
        pinned.p = g_active_device.load(std::memory_order_acquire);
        if (pinned.p) pinned.p->AddRef();
    }
    IDirect3DDevice9 *dev = pinned.p;
#else
    IDirect3DDevice9 *dev = g_active_device.load(std::memory_order_acquire);
#endif
    if (!dev) return GTA4_DXVK_WAIT_NO_DEVICE;
    for (int w = 0; w < 50 && g_in_present.load(std::memory_order_acquire) != 0u; ++w) {
        std::this_thread::sleep_for(std::chrono::milliseconds(2));
    }
    if (g_in_present.load(std::memory_order_acquire) != 0u)
        return GTA4_DXVK_WAIT_PRESENT_TIMEOUT;

    // Guest EVENT queries can report synthetic completion. Use the native query directly.
    IDirect3DQuery9 *ev = nullptr;
    const HRESULT created = dev->CreateQuery(D3DQUERYTYPE_EVENT, &ev);
    auto release = [](IDirect3DQuery9 *q) { q->Release(); };
    std::unique_ptr<IDirect3DQuery9, decltype(release)> query(ev, release);
    if (created != S_OK || !query) return GTA4_DXVK_WAIT_CREATE_FAILED;
    if (query->Issue(D3DISSUE_END) != S_OK) return GTA4_DXVK_WAIT_ISSUE_FAILED;

    for (int i = 0; i < 250; ++i) {
        BOOL signaled = FALSE;
        const HRESULT hr = query->GetData(&signaled, sizeof(signaled), D3DGETDATA_FLUSH);
        if (hr == S_OK)
            return signaled == TRUE ? GTA4_DXVK_WAIT_EVENT_SIGNALED : GTA4_DXVK_WAIT_UNCONFIRMED;
        if (hr != S_FALSE)
            return FAILED(hr) ? GTA4_DXVK_WAIT_GET_DATA_FAILED : GTA4_DXVK_WAIT_UNCONFIRMED;
        std::this_thread::sleep_for(std::chrono::milliseconds(2));
    }
    return GTA4_DXVK_WAIT_EVENT_TIMEOUT;
}

void gta4_dxvk_wait_idle_for_surface_loss(void) {
    (void)gta4_dxvk_wait_for_surface_event();
}

void gta4_dxvk_notify_surface_changed(uint32_t generation) {
    if (generation == 0u) {
        uint32_t g = call_get_surface_generation();
        generation = g ? g : (g_android_surface_gen.load(std::memory_order_acquire) + 1u);
    }
    g_android_surface_gen.store(generation, std::memory_order_release);
}

uint32_t gta4_dxvk_get_surface_generation(void) {
    return g_android_surface_gen.load(std::memory_order_acquire);
}

uint32_t gta4_dxvk_hot_recreate_swapchain(uint32_t dev_va, uint32_t *out_elapsed_us) {
    IDirect3DDevice9 *dev = dev_va ? lookup_as<IDirect3DDevice9>(dev_va)
                                   : g_active_device.load(std::memory_order_acquire);
    uint32_t hr = do_hot_recreate_swapchain(dev);
    if (out_elapsed_us) *out_elapsed_us = g_last_hot_recreate_us;
    return hr;
}

static HRESULT flush_pending_dynamic_buffers() {
    if (!g_dirty_dyn_count) return D3D_OK;
    HRESULT result = D3D_OK;
    uint32_t kept = 0u;
    for (uint32_t i = 0u; i < g_dirty_dyn_count; ++i) {
        const uint32_t slot = g_dirty_dyn_slots[i];
        const HRESULT hr = flush_dyn_slot_spans(slot);
        if (FAILED(hr) && SUCCEEDED(result)) result = hr;
        std::lock_guard<std::recursive_mutex> stripe(g_slot_stripes[slot & (kSlotStripes - 1u)]);
        const auto &state = g_dyn_states[slot];
        if (FAILED(hr) || state.deferred_locked || state.span_count)
            g_dirty_dyn_slots[kept++] = slot;
        else
            g_dyn_queued[slot] = false;
    }
    g_dirty_dyn_count = kept;
    return result;
}

void gta4_dxvk_flush_dynamic_buffers(void) {
    (void)flush_pending_dynamic_buffers();
}

void gta4_dxvk_get_dyn_staging_stats(uint64_t *out_deferred, uint64_t *out_flushes, uint64_t *out_bytes) {
    if (out_deferred) *out_deferred = g_stat_dyn_deferred.load(std::memory_order_relaxed);
    if (out_flushes)  *out_flushes  = g_stat_dyn_flushes.load(std::memory_order_relaxed);
    if (out_bytes)    *out_bytes    = g_stat_dyn_bytes.load(std::memory_order_relaxed);
}

void gta4_dxvk_shutdown(void) {
#ifdef GTA4_FOLD_ALPHA
    fold_alpha::session.start(false);
#endif
#ifdef GTA4_FOLD8_CE
    fold_trace::writer.close();
    fold_batch::recorder.close();
    fold_batch::gpu.close();
#endif
    leave_render_frame_gate(false);
    g_render_thread_token.store(0u, std::memory_order_release);
    g_bg_streaming_dirty.store(false, std::memory_order_release);
    std::vector<IUnknown *> rel_resources;
    std::vector<IUnknown *> rel_devices;
    std::vector<IUnknown *> rel_d3d9;
    {
        std::lock_guard<std::recursive_mutex> lk(g_mtx);
        g_backend_active.store(false, std::memory_order_release);
        g_active_ext_dev.store(nullptr, std::memory_order_release);
        g_active_device.store(nullptr, std::memory_order_release);
        g_active_device_va.store(0u, std::memory_order_release);
        g_has_dump_frames.store(false, std::memory_order_release);
        g_in_present.store(0u, std::memory_order_release);
        g_android_surface_gen.store(0u, std::memory_order_release);

        rel_resources.reserve(g_guest_to_obj.size());
        for (const auto &kv : g_guest_to_obj) {
            IUnknown *u = kv.second.ptr;
            if (!u) continue;
            auto &pending = kv.second.kind == GTA4_D3D9_KIND_D3D9 ? rel_d3d9
                          : kv.second.kind == GTA4_D3D9_KIND_DEVICE ? rel_devices
                          : rel_resources;
#ifdef GTA4_FOLD8_CE
            pending.insert(pending.end(), kv.second.owned_refs, u);
#else
            pending.push_back(u);
#endif
        }

        for (auto &skv : g_shadows) {
            if (skv.second.shadow_va) {
                gta4_heap_free(skv.second.shadow_va);
                skv.second.shadow_va = 0u;
            }
        }
        for (uint32_t i = 0; i < kObjSlotCap; ++i) {
            ObjSlot &s = g_obj_slots[i];
            ObjHot  &h = g_slot_hot[i];
            if (s.buf_shadow_va != 0u) {
                gta4_heap_free(s.buf_shadow_va);
            }
            h.tag.store(0u, std::memory_order_relaxed);
            h.va.store(0u, std::memory_order_relaxed);
            h.ptr.store(nullptr, std::memory_order_relaxed);
            s.tag.store(0u, std::memory_order_relaxed);
            s.va.store(0u, std::memory_order_relaxed);
            s.ptr.store(nullptr, std::memory_order_relaxed);
            s.length_bytes      = 0u;
            s.format            = 0u;
            s.width             = 0u;
            s.height            = 0u;
            s.usage             = 0u;
            s.kind              = 0u;
            s.gen               = 0u;
            s.buf_locked        = 0u;
            s.buf_ever_unlocked = 0u;
            s.buf_real_ptr      = nullptr;
            s.buf_shadow_va     = 0u;
            s.buf_shadow_cap    = 0u;
            s.buf_lock_va       = 0u;
            s.buf_linear_size   = 0u;
        }
        std::memset(g_slot_freelist, 0, sizeof(g_slot_freelist));
        g_slot_free_cnt    = 0u;
        g_slot_next        = 1u;
        g_stale_evict_logs = 0u;
        dyn_arena_shutdown();

        {
            std::lock_guard<std::mutex> elk(g_extra_locks_mtx);
            for (const auto &ekv : g_extra_buf_locks) {
                for (const ExtraBufLock &el : ekv.second) {
                    if (el.shadow_va) gta4_heap_free(el.shadow_va);
                }
            }
            g_extra_buf_locks.clear();
            g_extra_buf_lock_count.store(0u, std::memory_order_release);
        }
        g_guest_to_obj.clear();
        g_real_to_guest.clear();
        g_shadows.clear();
        g_obj_shadow_keys.clear();
        g_parent_children.clear();
        g_dump_frames.clear();
    }

#ifdef GTA4_FOLD8_CE
    std::fprintf(stderr, "[d3d9/dxvk] releasing guest refs: resources=%zu devices=%zu d3d9=%zu\n",
                 rel_resources.size(), rel_devices.size(), rel_d3d9.size());
#endif
    for (IUnknown *u : rel_resources) u->Release();
    for (IUnknown *u : rel_devices)   u->Release();
    for (IUnknown *u : rel_d3d9)      u->Release();
#ifdef GTA4_FOLD8_CE
    std::fprintf(stderr, "[d3d9/dxvk] guest refs released\n");
#endif
}

void gta4_dxvk_set_dump_frame(uint32_t frame_num, const char *ppm_path) {
    std::lock_guard<std::recursive_mutex> lk(g_mtx);
    g_dump_frames.clear();
    if (frame_num > 0 && ppm_path && ppm_path[0]) {
        g_dump_frames.push_back({ frame_num, ppm_path });
    }
    g_has_dump_frames.store(!g_dump_frames.empty(), std::memory_order_release);
}

void gta4_dxvk_add_dump_frame(uint32_t frame_num, const char *ppm_path) {
    std::lock_guard<std::recursive_mutex> lk(g_mtx);
    if (frame_num > 0 && ppm_path && ppm_path[0] && g_dump_frames.size() < 32) {
        g_dump_frames.push_back({ frame_num, ppm_path });
    }
    g_has_dump_frames.store(!g_dump_frames.empty(), std::memory_order_release);
}

uint32_t gta4_dxvk_addref(uint32_t guest_obj) {
#ifdef GTA4_FOLD8_CE
    std::lock_guard<std::recursive_mutex> lk(g_mtx);
    auto it = g_guest_to_obj.find(guest_obj);
    if (it == g_guest_to_obj.end() || !it->second.ptr) return 2u;
    ++it->second.owned_refs;
    return static_cast<uint32_t>(it->second.ptr->AddRef());
#else
    IUnknown *u = lookup_as<IUnknown>(guest_obj);
    if (!u) return 2u;
    return static_cast<uint32_t>(u->AddRef());
#endif
}

uint32_t gta4_dxvk_release(uint32_t guest_obj) {
    std::vector<uint32_t> to_recycle;
    ULONG rc = 1u;
    const bool is_active_dev = (guest_obj != 0u && guest_obj == g_active_device_va.load(std::memory_order_acquire));
    DxvkDeviceLockGuard dev_lock(!is_active_dev);
    {
        std::lock_guard<std::recursive_mutex> lk(g_mtx);
        auto it = g_guest_to_obj.find(guest_obj);
        if (__builtin_expect(it == g_guest_to_obj.end() || !it->second.ptr, 0)) {
            return 1u;
        }
        IUnknown *u = it->second.ptr;
        uint32_t sidx = it->second.slot_idx;
        std::unique_lock<std::recursive_mutex> slk;
        if (sidx != 0u && sidx < kObjSlotCap)
            slk = std::unique_lock<std::recursive_mutex>(g_slot_stripes[sidx & (kSlotStripes - 1u)]);
        rc = u->Release();
#ifdef GTA4_FOLD8_CE
        // rc describes the underlying COM owner, not this guest interface.
        // Drop its wrapper as soon as our last reference has been returned.
        if (--it->second.owned_refs == 0u || rc == 0u)
            evict_guest_obj_locked(guest_obj, false, to_recycle);
#else
        if (__builtin_expect(rc == 0, 0))
            evict_guest_obj_locked(guest_obj, true, to_recycle);
#endif
    }
    for (uint32_t va : to_recycle) {
        gta4_d3d9_recycle_guest_obj(va);
    }
    return static_cast<uint32_t>(rc);
}

uint32_t gta4_dxvk_get_resource_type(uint32_t guest_obj) {
    IDirect3DResource9 *res = lookup_as<IDirect3DResource9>(guest_obj);
    if (!res) return D3DRTYPE_SURFACE;
    return static_cast<uint32_t>(res->GetType());
}

uint32_t gta4_dxvk_res_get_device(uint32_t guest_obj, uint32_t *out_dev_va) {
    IDirect3DResource9 *res = lookup_as<IDirect3DResource9>(guest_obj);
    if (!res) {
        if (out_dev_va) *out_dev_va = g_active_device_va.load(std::memory_order_acquire);
        return hr_u32(D3D_OK);
    }
    IDirect3DDevice9 *dev = nullptr;
    HRESULT hr = res->GetDevice(&dev);
    if (SUCCEEDED(hr) && dev && !out_dev_va) dev->Release();
    if (SUCCEEDED(hr) && dev && out_dev_va) {
        *out_dev_va = wrap_real_obj(dev, GTA4_D3D9_KIND_DEVICE);
        if (!*out_dev_va) return hr_u32(E_OUTOFMEMORY);
    }
    return hr_u32(hr);
}

/* ============================================================================
 * Direct3DCreate9 / Direct3DCreate9Ex & IDirect3D9
 * ============================================================================ */
#ifdef GTA4_FOLD8_CE
static gta4_fold8_adapter fold_adapter{};

gta4_fold8_adapter gta4_fold8_get_adapter(void) {
    std::lock_guard<std::recursive_mutex> lock(g_mtx);
    return fold_adapter;
}

static void fold_cache_adapter(IDirect3D9 *d3d) {
    D3DADAPTER_IDENTIFIER9 id{};
    if (FAILED(d3d->GetAdapterIdentifier(D3DADAPTER_DEFAULT, 0, &id))) return;
    std::lock_guard<std::recursive_mutex> lock(g_mtx);
    std::snprintf(fold_adapter.name, sizeof(fold_adapter.name), "%.511s", id.Description);
    fold_adapter.vendor = id.VendorId;
    fold_adapter.device = id.DeviceId;
    fold_adapter.version_high = uint32_t(id.DriverVersion.HighPart);
    fold_adapter.version_low = id.DriverVersion.LowPart;
}
#endif

int gta4_dxvk_direct3d_create9(uint32_t sdk_ver, uint32_t d3d_guest_va) {
    apply_turnip_dxvk_defaults();
    call_ensure_video_init();

    IDirect3D9 *d3d = Direct3DCreate9(sdk_ver ? sdk_ver : D3D_SDK_VERSION);
    if (!d3d) {
        std::fprintf(stderr, "[d3d9/dxvk] Direct3DCreate9(sdk=0x%X) returned NULL!\n", sdk_ver);
        return 0;
    }
#ifdef GTA4_FOLD8_CE
    fold_cache_adapter(d3d);
#endif
    bind_existing_guest(d3d_guest_va, d3d, GTA4_D3D9_KIND_D3D9, GTA4_DEFAULT_WIDTH, GTA4_DEFAULT_HEIGHT, D3DFMT_X8R8G8B8);
    g_backend_active.store(true, std::memory_order_release);
    std::fprintf(stderr, "[d3d9/dxvk] Direct3DCreate9(sdk=0x%X) -> real dxvk IDirect3D9 %p (guest 0x%08X)\n",
                 sdk_ver, static_cast<void *>(d3d), d3d_guest_va);
    return 1;
}

uint32_t gta4_dxvk_direct3d_create9_ex(uint32_t sdk_ver, uint32_t d3d_guest_va) {
    apply_turnip_dxvk_defaults();
    call_ensure_video_init();

    IDirect3D9Ex *d3d_ex = nullptr;
    HRESULT hr = Direct3DCreate9Ex(sdk_ver ? sdk_ver : D3D_SDK_VERSION, &d3d_ex);
    if (FAILED(hr) || !d3d_ex) {
        std::fprintf(stderr, "[d3d9/dxvk] Direct3DCreate9Ex(sdk=0x%X) failed (hr=0x%08X)\n",
                     sdk_ver, hr_u32(hr));
        return hr_u32(FAILED(hr) ? hr : E_FAIL);
    }
#ifdef GTA4_FOLD8_CE
    fold_cache_adapter(d3d_ex);
#endif
    bind_existing_guest(d3d_guest_va, static_cast<IDirect3D9 *>(d3d_ex),
                        GTA4_D3D9_KIND_D3D9, GTA4_DEFAULT_WIDTH, GTA4_DEFAULT_HEIGHT, D3DFMT_X8R8G8B8);
    g_backend_active.store(true, std::memory_order_release);
    return hr_u32(D3D_OK);
}

uint32_t gta4_dxvk_d3d9_get_adapter_count(uint32_t d3d_va) {
    IDirect3D9 *d3d = lookup_as<IDirect3D9>(d3d_va);
    return d3d ? d3d->GetAdapterCount() : 1u;
}

uint32_t gta4_dxvk_d3d9_get_adapter_identifier(uint32_t d3d_va, uint32_t adapter, uint32_t flags, uint32_t id_va) {
    IDirect3D9 *d3d = lookup_as<IDirect3D9>(d3d_va);
    if (!d3d || !id_va) return hr_u32(D3DERR_INVALIDCALL);
    D3DADAPTER_IDENTIFIER9 id{};
    HRESULT hr = d3d->GetAdapterIdentifier(adapter, flags, &id);
    if (SUCCEEDED(hr)) write_guest_adapter_id(id_va, id);
    return hr_u32(hr);
}

uint32_t gta4_dxvk_d3d9_get_adapter_mode_count(uint32_t d3d_va, uint32_t adapter, uint32_t fmt) {
    IDirect3D9 *d3d = lookup_as<IDirect3D9>(d3d_va);
    if (!d3d) return 0u;
    return static_cast<uint32_t>(build_adapter_modes(d3d, adapter, static_cast<D3DFORMAT>(fmt)).size());
}

uint32_t gta4_dxvk_d3d9_enum_adapter_modes(uint32_t d3d_va, uint32_t adapter, uint32_t fmt, uint32_t mode, uint32_t pmode_va) {
    IDirect3D9 *d3d = lookup_as<IDirect3D9>(d3d_va);
    if (!d3d || !pmode_va) return hr_u32(D3DERR_INVALIDCALL);
    auto modes = build_adapter_modes(d3d, adapter, static_cast<D3DFORMAT>(fmt));
    if (mode >= modes.size()) return hr_u32(D3DERR_INVALIDCALL);
    std::memcpy(GTA4_PTR(pmode_va), &modes[mode], sizeof(D3DDISPLAYMODE));
    return hr_u32(D3D_OK);
}

uint32_t gta4_dxvk_d3d9_get_adapter_display_mode(uint32_t d3d_va, uint32_t adapter, uint32_t pmode_va) {
    IDirect3D9 *d3d = lookup_as<IDirect3D9>(d3d_va);
    if (!d3d || !pmode_va) return hr_u32(D3DERR_INVALIDCALL);
    D3DDISPLAYMODE dm{};
    HRESULT hr = d3d->GetAdapterDisplayMode(adapter, &dm);
    if (SUCCEEDED(hr)) std::memcpy(GTA4_PTR(pmode_va), &dm, sizeof(dm));
    return hr_u32(hr);
}

uint32_t gta4_dxvk_d3d9_check_device_type(uint32_t d3d_va, uint32_t adapter, uint32_t dev_type, uint32_t disp_fmt, uint32_t bb_fmt, uint32_t windowed) {
    IDirect3D9 *d3d = lookup_as<IDirect3D9>(d3d_va);
    if (!d3d) return hr_u32(D3DERR_INVALIDCALL);
    return hr_u32(d3d->CheckDeviceType(adapter, static_cast<D3DDEVTYPE>(dev_type),
                                       static_cast<D3DFORMAT>(disp_fmt), static_cast<D3DFORMAT>(bb_fmt),
                                       static_cast<BOOL>(windowed)));
}

uint32_t gta4_dxvk_d3d9_check_device_format(uint32_t d3d_va, uint32_t adapter, uint32_t dev_type,
                                            uint32_t adapter_fmt, uint32_t usage, uint32_t rtype, uint32_t check_fmt) {
#ifdef GTA4_FOLD8_CE
    auto record = [&](uint32_t hr) {
        if (Fold8Diagnostics::is_depth(check_fmt, usage))
            g_fold_dx.note("check", check_fmt, 0, usage, hr, 0, 0);
        return hr;
    };
#else
    auto record = [](uint32_t hr) { return hr; };
    if (check_fmt == GTA4_FOURCC_RAWZ) {
        return record(hr_u32(D3DERR_NOTAVAILABLE));
    }
#endif
    IDirect3D9 *d3d = lookup_as<IDirect3D9>(d3d_va);
    if (!d3d) return record(hr_u32(D3DERR_INVALIDCALL));
    return record(hr_u32(d3d->CheckDeviceFormat(adapter, static_cast<D3DDEVTYPE>(dev_type),
                                         static_cast<D3DFORMAT>(adapter_fmt), usage,
                                         static_cast<D3DRESOURCETYPE>(rtype), static_cast<D3DFORMAT>(check_fmt))));
}

uint32_t gta4_dxvk_d3d9_check_device_multisample_type(uint32_t d3d_va, uint32_t adapter, uint32_t dev_type, uint32_t surf_fmt, uint32_t windowed, uint32_t ms_type, uint32_t pquality_va) {
    IDirect3D9 *d3d = lookup_as<IDirect3D9>(d3d_va);
    if (!d3d) return hr_u32(D3DERR_INVALIDCALL);
    DWORD quality = 0;
    HRESULT hr = d3d->CheckDeviceMultiSampleType(adapter, static_cast<D3DDEVTYPE>(dev_type),
                                                 static_cast<D3DFORMAT>(surf_fmt), static_cast<BOOL>(windowed),
                                                 static_cast<D3DMULTISAMPLE_TYPE>(ms_type),
                                                 pquality_va ? &quality : nullptr);
    if (SUCCEEDED(hr) && pquality_va) wr32(pquality_va, quality);
    return hr_u32(hr);
}

uint32_t gta4_dxvk_d3d9_check_depth_stencil_match(uint32_t d3d_va, uint32_t adapter, uint32_t dev_type, uint32_t adapter_fmt, uint32_t rt_fmt, uint32_t ds_fmt) {
    IDirect3D9 *d3d = lookup_as<IDirect3D9>(d3d_va);
    if (!d3d) return hr_u32(D3DERR_INVALIDCALL);
    return hr_u32(d3d->CheckDepthStencilMatch(adapter, static_cast<D3DDEVTYPE>(dev_type),
                                              static_cast<D3DFORMAT>(adapter_fmt), static_cast<D3DFORMAT>(rt_fmt),
                                              static_cast<D3DFORMAT>(ds_fmt)));
}

uint32_t gta4_dxvk_d3d9_check_device_format_conversion(uint32_t d3d_va, uint32_t adapter, uint32_t dev_type, uint32_t src_fmt, uint32_t dst_fmt) {
    IDirect3D9 *d3d = lookup_as<IDirect3D9>(d3d_va);
    if (!d3d) return hr_u32(D3DERR_INVALIDCALL);
    return hr_u32(d3d->CheckDeviceFormatConversion(adapter, static_cast<D3DDEVTYPE>(dev_type),
                                                   static_cast<D3DFORMAT>(src_fmt), static_cast<D3DFORMAT>(dst_fmt)));
}

uint32_t gta4_dxvk_d3d9_get_device_caps(uint32_t d3d_va, uint32_t adapter, uint32_t dev_type, uint32_t caps_va) {
    IDirect3D9 *d3d = lookup_as<IDirect3D9>(d3d_va);
    if (!d3d || !caps_va) return hr_u32(D3DERR_INVALIDCALL);
    D3DCAPS9 caps{};
    HRESULT hr = d3d->GetDeviceCaps(adapter, static_cast<D3DDEVTYPE>(dev_type), &caps);
    if (SUCCEEDED(hr)) {
#ifndef GTA4_FOLD8_CE
        patch_rage_caps(caps);
#endif
        std::memcpy(GTA4_PTR(caps_va), &caps, sizeof(caps));
    }
    return hr_u32(hr);
}

static uint32_t create_device_common(IDirect3D9 *d3d, bool is_ex, uint32_t adapter, uint32_t dev_type,
                                     uint32_t guest_hwnd, uint32_t behavior_flags,
                                     uint32_t pp_va, uint32_t mode_ex_va, uint32_t *out_dev_va) {
    if (!d3d || !pp_va || !out_dev_va) return hr_u32(D3DERR_INVALIDCALL);

#ifdef __ANDROID__
    (void)call_wait_for_surface(3000u);
#endif
#if defined(__ANDROID__) && defined(GTA4_FOLD8_CE)
    WindowUse use;
    if (!use.window) {
        *out_dev_va = 0;
        return hr_u32(D3DERR_DEVICELOST);
    }
#endif

    D3DPRESENT_PARAMETERS pp{};
    uint32_t guest_dev_hwnd = 0;
    read_guest_pp(pp_va, guest_hwnd, &pp, &guest_dev_hwnd);

    HWND focus_win = resolve_guest_hwnd(guest_hwnd, guest_dev_hwnd);
    if (!pp.hDeviceWindow) pp.hDeviceWindow = focus_win;

    const uint32_t mt_flags = behavior_flags | D3DCREATE_MULTITHREADED;
    IDirect3DDevice9 *dev = nullptr;
    HRESULT hr = E_FAIL;

    if (is_ex) {
        IDirect3D9Ex *d3d_ex = nullptr;
        if (SUCCEEDED(d3d->QueryInterface(IID_IDirect3D9Ex, reinterpret_cast<void **>(&d3d_ex))) && d3d_ex) {
            IDirect3DDevice9Ex *dev_ex = nullptr;
            D3DDISPLAYMODEEX mode_ex{};
            if (mode_ex_va) {
                std::memcpy(&mode_ex, GTA4_PTR(mode_ex_va), sizeof(mode_ex));
            }
            hr = d3d_ex->CreateDeviceEx(adapter, static_cast<D3DDEVTYPE>(dev_type),
                                        focus_win, mt_flags, &pp,
                                        (!pp.Windowed && mode_ex_va) ? &mode_ex : nullptr, &dev_ex);
            if (FAILED(hr) && (!pp.Windowed || pp.MultiSampleType != D3DMULTISAMPLE_NONE)) {
                pp.Windowed = TRUE;
                pp.FullScreen_RefreshRateInHz = 0;
                pp.MultiSampleType = D3DMULTISAMPLE_NONE;
                pp.MultiSampleQuality = 0;
                hr = d3d_ex->CreateDeviceEx(adapter, static_cast<D3DDEVTYPE>(dev_type),
                                            focus_win, mt_flags, &pp, nullptr, &dev_ex);
            }
            dev = dev_ex;
            d3d_ex->Release();
        }
    }

    if (!dev) {
        hr = d3d->CreateDevice(adapter, static_cast<D3DDEVTYPE>(dev_type),
                               focus_win, mt_flags, &pp, &dev);
        if (FAILED(hr) && (!pp.Windowed || pp.MultiSampleType != D3DMULTISAMPLE_NONE)) {
            std::fprintf(stderr, "[d3d9/dxvk] CreateDevice failed (hr=0x%08X, win=%d, ms=%u); retrying windowed...\n",
                         hr_u32(hr), pp.Windowed, static_cast<uint32_t>(pp.MultiSampleType));
            pp.Windowed = TRUE;
            pp.FullScreen_RefreshRateInHz = 0;
            pp.MultiSampleType = D3DMULTISAMPLE_NONE;
            pp.MultiSampleQuality = 0;
            hr = d3d->CreateDevice(adapter, static_cast<D3DDEVTYPE>(dev_type),
                                   focus_win, mt_flags, &pp, &dev);
        }
    }

    if (FAILED(hr) || !dev) {
        if (static_cast<D3DDEVTYPE>(dev_type) != D3DDEVTYPE_HAL) {
            std::fprintf(stderr, "[d3d9/dxvk] Non-HAL CreateDevice probe (dev_type=%u) rejected (hr=0x%08X)\n",
                         dev_type, hr_u32(hr));
        } else {
            std::fprintf(stderr, "[d3d9/dxvk] IDirect3D9::CreateDevice FAILED (hr=0x%08X, hwnd=%p, %ux%u)\n",
                         hr_u32(hr), static_cast<void *>(focus_win), pp.BackBufferWidth, pp.BackBufferHeight);
        }
        *out_dev_va = 0;
        return hr_u32(hr);
    }

#ifdef GTA4_FOLD8_CE
    if (pp.EnableAutoDepthStencil) {
        IDirect3DSurface9 *depth = nullptr;
        HRESULT status = dev->GetDepthStencilSurface(&depth);
        g_fold_dx.created("autoDepth", depth, pp.AutoDepthStencilFormat, D3DUSAGE_DEPTHSTENCIL,
                          status, pp.BackBufferWidth, pp.BackBufferHeight);
        if (SUCCEEDED(status) && depth) depth->Release();
    }
#endif
    Gta4DxvkInteropDevice *ext_dev = nullptr;
    if (SUCCEEDED(dev->QueryInterface(kIID_ID3D9VkInteropDevice, reinterpret_cast<void **>(&ext_dev))) && ext_dev) {
        ext_dev->Release();
    } else {
        ext_dev = nullptr;
    }

    uint32_t dev_va = wrap_new_obj(dev, GTA4_D3D9_KIND_DEVICE,
                                   pp.BackBufferWidth, pp.BackBufferHeight,
                                   static_cast<uint32_t>(pp.BackBufferFormat),
                                   0, guest_hwnd);
    if (!dev_va) {
        *out_dev_va = 0;
        return hr_u32(E_OUTOFMEMORY);
    }
    write_guest_pp(pp_va, pp, guest_dev_hwnd);
    {
        std::lock_guard<std::recursive_mutex> lk(g_mtx);
#ifdef GTA4_FOLD8_CE
        // RAGE creates temporary devices on a second HWND to query VRAM.
        // Keep shader constants and interop bound to the live game device.
        if (!g_active_device.load(std::memory_order_acquire))
#endif
        {
            g_active_device.store(dev, std::memory_order_release);
            g_active_device_va.store(dev_va, std::memory_order_release);
            g_active_ext_dev.store(ext_dev, std::memory_order_release);
            g_last_present_pp = pp;
            g_last_guest_dev_hwnd = guest_dev_hwnd ? guest_dev_hwnd : guest_hwnd;
        }
    }
    dyn_arena_ensure_init();
    note_render_thread(false);
    *out_dev_va = dev_va;
    std::fprintf(stderr, "[d3d9/dxvk] IDirect3D9::CreateDevice(guest_hwnd=0x%08X -> native=%p, %ux%u, fmt=%u, win=%d) -> real %p (guest 0x%08X)\n",
                 guest_hwnd, static_cast<void *>(focus_win), pp.BackBufferWidth, pp.BackBufferHeight,
                 static_cast<uint32_t>(pp.BackBufferFormat), pp.Windowed,
                 static_cast<void *>(dev), dev_va);
    return hr_u32(D3D_OK);
}

uint32_t gta4_dxvk_d3d9_create_device(uint32_t d3d_va, uint32_t adapter, uint32_t dev_type,
                                      uint32_t guest_hwnd, uint32_t behavior_flags,
                                      uint32_t pp_va, uint32_t *out_dev_va) {
    IDirect3D9 *d3d = lookup_as<IDirect3D9>(d3d_va);
    return create_device_common(d3d, false, adapter, dev_type, guest_hwnd, behavior_flags, pp_va, 0u, out_dev_va);
}

uint32_t gta4_dxvk_d3d9_create_device_ex(uint32_t d3d_va, uint32_t adapter, uint32_t dev_type,
                                         uint32_t guest_hwnd, uint32_t behavior_flags,
                                         uint32_t pp_va, uint32_t mode_ex_va, uint32_t *out_dev_va) {
    IDirect3D9 *d3d = lookup_as<IDirect3D9>(d3d_va);
    return create_device_common(d3d, true, adapter, dev_type, guest_hwnd, behavior_flags, pp_va, mode_ex_va, out_dev_va);
}

/* ============================================================================
 * IDirect3DSwapChain9
 * ============================================================================ */
uint32_t gta4_dxvk_dev_create_additional_swap_chain(uint32_t dev_va, uint32_t pp_va, uint32_t *out_sc_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !pp_va || !out_sc_va) return hr_u32(D3DERR_INVALIDCALL);
#if defined(__ANDROID__) && defined(GTA4_FOLD8_CE)
    WindowUse use;
    if (!use.window) {
        *out_sc_va = 0;
        return hr_u32(D3DERR_DEVICELOST);
    }
#endif
    D3DPRESENT_PARAMETERS pp{};
    uint32_t g_hwnd = 0u;
    read_guest_pp(pp_va, g_last_guest_dev_hwnd, &pp, &g_hwnd);
    IDirect3DSwapChain9 *sc = nullptr;
    HRESULT hr = dev->CreateAdditionalSwapChain(&pp, &sc);
    if (SUCCEEDED(hr) && sc) {
        write_guest_pp(pp_va, pp, g_hwnd);
        *out_sc_va = wrap_new_obj(sc, GTA4_D3D9_KIND_SWAPCHAIN,
                                  pp.BackBufferWidth, pp.BackBufferHeight,
                                  static_cast<uint32_t>(pp.BackBufferFormat),
                                  0, g_hwnd);
        if (!*out_sc_va) return hr_u32(E_OUTOFMEMORY);
    } else {
        *out_sc_va = 0u;
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_get_swap_chain(uint32_t dev_va, uint32_t swapchain_idx, uint32_t *out_sc_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_sc_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DSwapChain9 *sc = nullptr;
    HRESULT hr = dev->GetSwapChain(swapchain_idx, &sc);
    if (SUCCEEDED(hr) && sc) {
        D3DPRESENT_PARAMETERS pp{};
        sc->GetPresentParameters(&pp);
        *out_sc_va = wrap_real_obj(sc, GTA4_D3D9_KIND_SWAPCHAIN,
                                   pp.BackBufferWidth, pp.BackBufferHeight,
                                   static_cast<uint32_t>(pp.BackBufferFormat),
                                   0, g_last_guest_dev_hwnd, 0, false, dev_va);
        if (!*out_sc_va) return hr_u32(E_OUTOFMEMORY);
    } else {
        *out_sc_va = 0u;
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_get_number_of_swap_chains(uint32_t dev_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    return dev ? dev->GetNumberOfSwapChains() : 1u;
}

uint32_t gta4_dxvk_sc_present(uint32_t sc_va, uint32_t src_rect_va, uint32_t dst_rect_va,
                              uint32_t override_hwnd, uint32_t dirty_va, uint32_t flags, uint32_t frame_num) {
    IDirect3DSwapChain9 *sc = lookup_as<IDirect3DSwapChain9>(sc_va);
    IDirect3DDevice9 *dev = g_active_device.load(std::memory_order_acquire);
    if (sc && !dev) {
        IDirect3DDevice9 *sc_dev = nullptr;
        if (SUCCEEDED(sc->GetDevice(&sc_dev)) && sc_dev) {
            dev = sc_dev;
            sc_dev->Release();
        }
    }
    return common_present_impl(dev, sc, src_rect_va, dst_rect_va, override_hwnd, dirty_va, flags, frame_num);
}

uint32_t gta4_dxvk_sc_get_front_buffer_data(uint32_t sc_va, uint32_t dest_surf_va) {
    IDirect3DSwapChain9 *sc = lookup_as<IDirect3DSwapChain9>(sc_va);
    IDirect3DSurface9 *dst = lookup_as<IDirect3DSurface9>(dest_surf_va);
    if (!sc || !dst) return hr_u32(D3DERR_INVALIDCALL);
    note_2d_destination(dest_surf_va);
    return hr_u32(sc->GetFrontBufferData(dst));
}

uint32_t gta4_dxvk_sc_get_back_buffer(uint32_t sc_va, uint32_t backbuf, uint32_t type, uint32_t *out_surf_va) {
    IDirect3DSwapChain9 *sc = lookup_as<IDirect3DSwapChain9>(sc_va);
    if (!sc || !out_surf_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DSurface9 *surf = nullptr;
    HRESULT hr = sc->GetBackBuffer(backbuf, static_cast<D3DBACKBUFFER_TYPE>(type), &surf);
    if (SUCCEEDED(hr) && surf) {
        D3DSURFACE_DESC d{};
        surf->GetDesc(&d);
        *out_surf_va = wrap_real_obj(surf, GTA4_D3D9_KIND_SURFACE, d.Width, d.Height,
                                     static_cast<uint32_t>(d.Format), 0, 0, d.Usage, false, sc_va);
        if (!*out_surf_va) return hr_u32(E_OUTOFMEMORY);
    } else {
        *out_surf_va = 0u;
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_sc_get_raster_status(uint32_t sc_va, uint32_t status_va) {
    IDirect3DSwapChain9 *sc = lookup_as<IDirect3DSwapChain9>(sc_va);
    if (!sc || !status_va) return hr_u32(D3DERR_INVALIDCALL);
    D3DRASTER_STATUS st{};
    HRESULT hr = sc->GetRasterStatus(&st);
    if (SUCCEEDED(hr)) std::memcpy(GTA4_PTR(status_va), &st, sizeof(st));
    return hr_u32(hr);
}

uint32_t gta4_dxvk_sc_get_display_mode(uint32_t sc_va, uint32_t pmode_va) {
    IDirect3DSwapChain9 *sc = lookup_as<IDirect3DSwapChain9>(sc_va);
    if (!sc || !pmode_va) return hr_u32(D3DERR_INVALIDCALL);
    D3DDISPLAYMODE dm{};
    HRESULT hr = sc->GetDisplayMode(&dm);
    if (SUCCEEDED(hr)) {
        if (dm.RefreshRate == 0u) dm.RefreshRate = gta4_display_hz();
        std::memcpy(GTA4_PTR(pmode_va), &dm, sizeof(dm));
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_sc_get_device(uint32_t sc_va, uint32_t *out_dev_va) {
    IDirect3DSwapChain9 *sc = lookup_as<IDirect3DSwapChain9>(sc_va);
    if (!sc || !out_dev_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DDevice9 *dev = nullptr;
    HRESULT hr = sc->GetDevice(&dev);
    *out_dev_va = (SUCCEEDED(hr) && dev) ? wrap_real_obj(dev, GTA4_D3D9_KIND_DEVICE) : 0u;
    if (SUCCEEDED(hr) && dev && !*out_dev_va) return hr_u32(E_OUTOFMEMORY);
    return hr_u32(hr);
}

uint32_t gta4_dxvk_sc_get_present_parameters(uint32_t sc_va, uint32_t pp_va) {
    IDirect3DSwapChain9 *sc = lookup_as<IDirect3DSwapChain9>(sc_va);
    if (!sc || !pp_va) return hr_u32(D3DERR_INVALIDCALL);
    D3DPRESENT_PARAMETERS pp{};
    HRESULT hr = sc->GetPresentParameters(&pp);
    if (SUCCEEDED(hr)) write_guest_pp(pp_va, pp, g_last_guest_dev_hwnd);
    return hr_u32(hr);
}

/* ============================================================================
 * IDirect3DDevice9 core
 * ============================================================================ */
uint32_t gta4_dxvk_dev_test_cooperative_level(uint32_t dev_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    return dev ? hr_u32(dev->TestCooperativeLevel()) : hr_u32(D3D_OK);
}

uint32_t gta4_dxvk_dev_get_available_texture_mem(uint32_t dev_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
#ifdef GTA4_FOLD8_CE
    return dev ? dev->GetAvailableTextureMem() : 0u;
#else
    return dev ? dev->GetAvailableTextureMem() : (2048u * 1024u * 1024u);
#endif
}

uint32_t gta4_dxvk_dev_evict_managed_resources(uint32_t dev_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    return dev ? hr_u32(dev->EvictManagedResources()) : hr_u32(D3D_OK);
}

uint32_t gta4_dxvk_dev_get_direct3d(uint32_t dev_va, uint32_t *out_d3d_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_d3d_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3D9 *d3d = nullptr;
    HRESULT hr = dev->GetDirect3D(&d3d);
    if (SUCCEEDED(hr) && d3d) {
        *out_d3d_va = wrap_real_obj(d3d, GTA4_D3D9_KIND_D3D9);
        if (!*out_d3d_va) return hr_u32(E_OUTOFMEMORY);
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_get_device_caps(uint32_t dev_va, uint32_t caps_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !caps_va) return hr_u32(D3DERR_INVALIDCALL);
    D3DCAPS9 caps{};
    HRESULT hr = dev->GetDeviceCaps(&caps);
    if (SUCCEEDED(hr)) {
#ifndef GTA4_FOLD8_CE
        patch_rage_caps(caps);
#endif
        std::memcpy(GTA4_PTR(caps_va), &caps, sizeof(caps));
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_get_display_mode(uint32_t dev_va, uint32_t swapchain, uint32_t pmode_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !pmode_va) return hr_u32(D3DERR_INVALIDCALL);
    D3DDISPLAYMODE dm{};
    HRESULT hr = dev->GetDisplayMode(swapchain, &dm);
    if (SUCCEEDED(hr)) {
        if (dm.RefreshRate == 0u) dm.RefreshRate = gta4_display_hz();
        std::memcpy(GTA4_PTR(pmode_va), &dm, sizeof(dm));
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_get_creation_parameters(uint32_t dev_va, uint32_t params_va) {
    ObjEntry e;
    if (!lookup_entry(dev_va, &e) || !e.ptr || !params_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DDevice9 *dev = static_cast<IDirect3DDevice9 *>(e.ptr);
    D3DDEVICE_CREATION_PARAMETERS cp{};
    HRESULT hr = dev->GetCreationParameters(&cp);
    if (SUCCEEDED(hr)) {
        wr32(params_va + 0x00, cp.AdapterOrdinal);
        wr32(params_va + 0x04, static_cast<uint32_t>(cp.DeviceType));
        wr32(params_va + 0x08, e.guest_focus_hwnd);
        wr32(params_va + 0x0C, cp.BehaviorFlags);
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_reset(uint32_t dev_va, uint32_t pp_va) {
#ifdef GTA4_FOLD_ALPHA
    fold_alpha::session.update([](auto &a) { a.clear(); });
#endif
#ifdef GTA4_FOLD8_CE
    fold_batch::gpu.reset();
    fold_batch::recorder.update([](auto &c) { c.invalidate(); });
#endif
    gta4_dxvk_flush_dynamic_buffers();
    leave_render_frame_gate(false);
    ObjEntry e;
    if (!lookup_entry(dev_va, &e) || !e.ptr || !pp_va) return hr_u32(D3DERR_INVALIDCALL);
#if defined(__ANDROID__) && defined(GTA4_FOLD8_CE)
    WindowUse use;
    if (!use.window) return hr_u32(D3DERR_DEVICELOST);
#endif
    IDirect3DDevice9 *dev = static_cast<IDirect3DDevice9 *>(e.ptr);
    D3DPRESENT_PARAMETERS pp{};
    uint32_t guest_dev_hwnd = 0;
    read_guest_pp(pp_va, e.guest_focus_hwnd, &pp, &guest_dev_hwnd);
    HRESULT hr = dev->Reset(&pp);
    if (FAILED(hr) && !pp.Windowed) {
        pp.Windowed = TRUE;
        pp.FullScreen_RefreshRateInHz = 0;
        hr = dev->Reset(&pp);
    }
    if (SUCCEEDED(hr)) {
        g_last_present_pp = pp;
        g_last_guest_dev_hwnd = guest_dev_hwnd ? guest_dev_hwnd : e.guest_focus_hwnd;
        write_guest_pp(pp_va, pp, guest_dev_hwnd);
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_present(uint32_t dev_va, uint32_t src_rect_va, uint32_t dst_rect_va,
                               uint32_t override_hwnd, uint32_t dirty_va, uint32_t frame_num) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    return common_present_impl(dev, nullptr, src_rect_va, dst_rect_va, override_hwnd, dirty_va, 0u, frame_num);
}

uint32_t gta4_dxvk_dev_get_back_buffer(uint32_t dev_va, uint32_t swapchain, uint32_t backbuf,
                                       uint32_t type, uint32_t *out_surf_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_surf_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DSurface9 *surf = nullptr;
    HRESULT hr = dev->GetBackBuffer(swapchain, backbuf, static_cast<D3DBACKBUFFER_TYPE>(type), &surf);
    if (SUCCEEDED(hr) && surf) {
        D3DSURFACE_DESC d{};
        surf->GetDesc(&d);
        *out_surf_va = wrap_real_obj(surf, GTA4_D3D9_KIND_SURFACE, d.Width, d.Height, static_cast<uint32_t>(d.Format), 0, 0, d.Usage);
        if (!*out_surf_va) return hr_u32(E_OUTOFMEMORY);
    } else {
        *out_surf_va = 0;
    }
    return hr_u32(hr);
}

void gta4_dxvk_dev_set_gamma_ramp(uint32_t dev_va, uint32_t swapchain, uint32_t flags, uint32_t ramp_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !ramp_va) return;
    D3DGAMMARAMP ramp{};
    std::memcpy(&ramp, GTA4_PTR(ramp_va), sizeof(ramp));
    dev->SetGammaRamp(swapchain, flags, &ramp);
}

void gta4_dxvk_dev_get_gamma_ramp(uint32_t dev_va, uint32_t swapchain, uint32_t ramp_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !ramp_va) return;
    D3DGAMMARAMP ramp{};
    dev->GetGammaRamp(swapchain, &ramp);
    std::memcpy(GTA4_PTR(ramp_va), &ramp, sizeof(ramp));
}

/* ============================================================================
 * IDirect3DDevice9 resource creation
 * ============================================================================ */
uint32_t gta4_dxvk_dev_create_texture(uint32_t dev_va, uint32_t w, uint32_t h, uint32_t levels,
                                      uint32_t usage, uint32_t fmt, uint32_t pool, uint32_t *out_tex_va) {
    DxvkDeviceLockGuard dev_lock;
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_tex_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DTexture9 *tex = nullptr;
    HRESULT hr = dev->CreateTexture(w, h, levels, usage, static_cast<D3DFORMAT>(fmt),
                                    static_cast<D3DPOOL>(pool), &tex, nullptr);
#ifdef GTA4_FOLD8_CE
    g_fold_dx.created("tex2d", tex, fmt, usage, hr, w, h);
#endif
    if (SUCCEEDED(hr) && tex) {
        *out_tex_va = wrap_new_obj(tex, GTA4_D3D9_KIND_TEXTURE, w, h, fmt, 0, 0, usage);
        if (!*out_tex_va) return hr_u32(E_OUTOFMEMORY);
#ifdef GTA4_FOLD_ALPHA
        if (fold_alpha::session.active()) {
            const UINT actual = tex->GetLevelCount();
            fold_alpha::session.update([&](auto &a) { a.describe(*out_tex_va, tex, pool, actual); });
        }
#endif
    } else {
        *out_tex_va = 0;
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_create_volume_texture(uint32_t dev_va, uint32_t w, uint32_t h, uint32_t depth,
                                             uint32_t levels, uint32_t usage, uint32_t fmt,
                                             uint32_t pool, uint32_t *out_tex_va) {
    DxvkDeviceLockGuard dev_lock;
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_tex_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DVolumeTexture9 *tex = nullptr;
    HRESULT hr = dev->CreateVolumeTexture(w, h, depth, levels, usage, static_cast<D3DFORMAT>(fmt),
                                          static_cast<D3DPOOL>(pool), &tex, nullptr);
#ifdef GTA4_FOLD8_CE
    g_fold_dx.created("volume", tex, fmt, usage, hr, w, h);
#endif
    if (SUCCEEDED(hr) && tex) {
        *out_tex_va = wrap_new_obj(tex, GTA4_D3D9_KIND_VOLTEXTURE, w, h, fmt, 0, 0, usage, depth);
        if (!*out_tex_va) return hr_u32(E_OUTOFMEMORY);
    } else {
        *out_tex_va = 0;
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_create_cube_texture(uint32_t dev_va, uint32_t edge, uint32_t levels,
                                           uint32_t usage, uint32_t fmt, uint32_t pool, uint32_t *out_tex_va) {
    DxvkDeviceLockGuard dev_lock;
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_tex_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DCubeTexture9 *tex = nullptr;
    HRESULT hr = dev->CreateCubeTexture(edge, levels, usage, static_cast<D3DFORMAT>(fmt),
                                        static_cast<D3DPOOL>(pool), &tex, nullptr);
#ifdef GTA4_FOLD8_CE
    g_fold_dx.created("cube", tex, fmt, usage, hr, edge, edge);
#endif
    if (SUCCEEDED(hr) && tex) {
        *out_tex_va = wrap_new_obj(tex, GTA4_D3D9_KIND_CUBETEXTURE, edge, edge, fmt, 0, 0, usage);
        if (!*out_tex_va) return hr_u32(E_OUTOFMEMORY);
    } else {
        *out_tex_va = 0;
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_create_vertex_buffer(uint32_t dev_va, uint32_t length, uint32_t usage,
                                            uint32_t fvf, uint32_t pool, uint32_t *out_vb_va) {
    DxvkDeviceLockGuard dev_lock;
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_vb_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DVertexBuffer9 *vb = nullptr;
    HRESULT hr = dev->CreateVertexBuffer(length, usage, fvf, static_cast<D3DPOOL>(pool), &vb, nullptr);
    if (SUCCEEDED(hr) && vb) {
        *out_vb_va = wrap_new_obj(vb, GTA4_D3D9_KIND_VBUFFER, length, 1, 0, length, 0, usage);
        if (!*out_vb_va) return hr_u32(E_OUTOFMEMORY);
    } else {
        *out_vb_va = 0;
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_create_index_buffer(uint32_t dev_va, uint32_t length, uint32_t usage,
                                           uint32_t fmt, uint32_t pool, uint32_t *out_ib_va) {
    DxvkDeviceLockGuard dev_lock;
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_ib_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DIndexBuffer9 *ib = nullptr;
    HRESULT hr = dev->CreateIndexBuffer(length, usage, static_cast<D3DFORMAT>(fmt),
                                        static_cast<D3DPOOL>(pool), &ib, nullptr);
    if (SUCCEEDED(hr) && ib) {
        *out_ib_va = wrap_new_obj(ib, GTA4_D3D9_KIND_IBUFFER, length, 1, fmt, length, 0, usage);
        if (!*out_ib_va) return hr_u32(E_OUTOFMEMORY);
    } else {
        *out_ib_va = 0;
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_create_render_target(uint32_t dev_va, uint32_t w, uint32_t h, uint32_t fmt,
                                            uint32_t ms_type, uint32_t ms_qual, uint32_t lockable,
                                            uint32_t *out_surf_va) {
    DxvkDeviceLockGuard dev_lock;
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_surf_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DSurface9 *surf = nullptr;
    const BOOL effective_lockable = (w <= 64u && h <= 64u) ? static_cast<BOOL>(lockable) : FALSE;
    HRESULT hr = dev->CreateRenderTarget(w, h, static_cast<D3DFORMAT>(fmt),
                                         static_cast<D3DMULTISAMPLE_TYPE>(ms_type), ms_qual,
                                         effective_lockable, &surf, nullptr);
    if (SUCCEEDED(hr) && surf) {
        *out_surf_va = wrap_new_obj(surf, GTA4_D3D9_KIND_SURFACE, w, h, fmt, 0, 0, D3DUSAGE_RENDERTARGET);
        if (!*out_surf_va) return hr_u32(E_OUTOFMEMORY);
    } else {
        *out_surf_va = 0;
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_create_depth_stencil_surface(uint32_t dev_va, uint32_t w, uint32_t h, uint32_t fmt,
                                                    uint32_t ms_type, uint32_t ms_qual, uint32_t discard,
                                                    uint32_t *out_surf_va) {
    DxvkDeviceLockGuard dev_lock;
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_surf_va) return hr_u32(D3DERR_INVALIDCALL);
    BOOL effective_discard = static_cast<BOOL>(discard);
    if (fmt == static_cast<uint32_t>(D3DFMT_D24S8) ||
        fmt == static_cast<uint32_t>(D3DFMT_D24X8) ||
        fmt == static_cast<uint32_t>(D3DFMT_D16)) {
        effective_discard = TRUE;
    }
    IDirect3DSurface9 *surf = nullptr;
    HRESULT hr = dev->CreateDepthStencilSurface(w, h, static_cast<D3DFORMAT>(fmt),
                                                static_cast<D3DMULTISAMPLE_TYPE>(ms_type), ms_qual,
                                                effective_discard, &surf, nullptr);
#ifdef GTA4_FOLD8_CE
    g_fold_dx.created(effective_discard ? "depthDiscard" : "depthKeep", surf, fmt,
                      D3DUSAGE_DEPTHSTENCIL, hr, w, h);
#endif
    if (SUCCEEDED(hr) && surf) {
        *out_surf_va = wrap_new_obj(surf, GTA4_D3D9_KIND_SURFACE, w, h, fmt, 0, 0, D3DUSAGE_DEPTHSTENCIL);
        if (!*out_surf_va) return hr_u32(E_OUTOFMEMORY);
    } else {
        *out_surf_va = 0;
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_create_offscreen_plain_surface(uint32_t dev_va, uint32_t w, uint32_t h,
                                                      uint32_t fmt, uint32_t pool, uint32_t *out_surf_va) {
    DxvkDeviceLockGuard dev_lock;
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_surf_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DSurface9 *surf = nullptr;
    HRESULT hr = dev->CreateOffscreenPlainSurface(w, h, static_cast<D3DFORMAT>(fmt),
                                                  static_cast<D3DPOOL>(pool), &surf, nullptr);
    if (SUCCEEDED(hr) && surf) {
        *out_surf_va = wrap_new_obj(surf, GTA4_D3D9_KIND_SURFACE, w, h, fmt);
        if (!*out_surf_va) return hr_u32(E_OUTOFMEMORY);
    } else {
        *out_surf_va = 0;
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_create_vertex_declaration(uint32_t dev_va, uint32_t elems_va, uint32_t *out_decl_va) {
    DxvkDeviceLockGuard dev_lock;
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !elems_va || !out_decl_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DVertexDeclaration9 *decl = nullptr;
    const D3DVERTEXELEMENT9 *elems = static_cast<const D3DVERTEXELEMENT9 *>(GTA4_PTR(elems_va));
    HRESULT hr = dev->CreateVertexDeclaration(elems, &decl);
    if (SUCCEEDED(hr) && decl) {
        *out_decl_va = wrap_new_obj(decl, GTA4_D3D9_KIND_VDECL);
        if (!*out_decl_va) return hr_u32(E_OUTOFMEMORY);
    } else {
        *out_decl_va = 0;
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_create_vertex_shader(uint32_t dev_va, uint32_t func_va, uint32_t *out_vs_va) {
    DxvkDeviceLockGuard dev_lock;
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !func_va || !out_vs_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DVertexShader9 *vs = nullptr;
    const DWORD *tokens = static_cast<const DWORD *>(GTA4_PTR(func_va));
    HRESULT hr = dev->CreateVertexShader(tokens, &vs);
    if (SUCCEEDED(hr) && vs) {
        *out_vs_va = wrap_new_obj(vs, GTA4_D3D9_KIND_VSHADER);
        if (!*out_vs_va) return hr_u32(E_OUTOFMEMORY);
    } else {
        *out_vs_va = 0;
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_create_pixel_shader(uint32_t dev_va, uint32_t func_va, uint32_t *out_ps_va) {
    DxvkDeviceLockGuard dev_lock;
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !func_va || !out_ps_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DPixelShader9 *ps = nullptr;
    const DWORD *tokens = static_cast<const DWORD *>(GTA4_PTR(func_va));
    HRESULT hr = dev->CreatePixelShader(tokens, &ps);
    if (SUCCEEDED(hr) && ps) {
        *out_ps_va = wrap_new_obj(ps, GTA4_D3D9_KIND_PSHADER);
        if (!*out_ps_va) return hr_u32(E_OUTOFMEMORY);
    } else {
        *out_ps_va = 0;
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_create_state_block(uint32_t dev_va, uint32_t type, uint32_t *out_sb_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_sb_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DStateBlock9 *sb = nullptr;
    HRESULT hr = dev->CreateStateBlock(static_cast<D3DSTATEBLOCKTYPE>(type), &sb);
    if (SUCCEEDED(hr) && sb) {
        *out_sb_va = wrap_new_obj(sb, GTA4_D3D9_KIND_STATEBLOCK);
        if (!*out_sb_va) return hr_u32(E_OUTOFMEMORY);
    } else {
        *out_sb_va = 0;
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_create_query(uint32_t dev_va, uint32_t type, uint32_t *out_q_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DQuery9 *q = nullptr;
    HRESULT hr = dev->CreateQuery(static_cast<D3DQUERYTYPE>(type), out_q_va ? &q : nullptr);
    if (out_q_va) {
        *out_q_va = (SUCCEEDED(hr) && q) ? wrap_new_obj(q, GTA4_D3D9_KIND_QUERY, 0, 0, type) : 0u;
        if (SUCCEEDED(hr) && q && !*out_q_va) return hr_u32(E_OUTOFMEMORY);
    }
    return hr_u32(hr);
}

/* ============================================================================
 * IDirect3DDevice9 surface/texture ops & MRT render targets
 * ============================================================================ */
uint32_t gta4_dxvk_dev_update_surface(uint32_t dev_va, uint32_t src_surf, uint32_t src_rect_va,
                                      uint32_t dst_surf, uint32_t dst_pt_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DSurface9 *s = lookup_as<IDirect3DSurface9>(src_surf);
    IDirect3DSurface9 *d = lookup_as<IDirect3DSurface9>(dst_surf);
    const RECT *sr = src_rect_va ? static_cast<const RECT *>(GTA4_PTR(src_rect_va)) : nullptr;
    const POINT *dp = dst_pt_va ? static_cast<const POINT *>(GTA4_PTR(dst_pt_va)) : nullptr;
    note_2d_destination(dst_surf);
    return hr_u32(dev->UpdateSurface(s, sr, d, dp));
}

uint32_t gta4_dxvk_dev_update_texture(uint32_t dev_va, uint32_t src_tex, uint32_t dst_tex) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DBaseTexture9 *s = lookup_as<IDirect3DBaseTexture9>(src_tex);
    IDirect3DBaseTexture9 *d = lookup_as<IDirect3DBaseTexture9>(dst_tex);
#ifdef GTA4_FOLD_ALPHA
    fold_alpha::Move transfer{};
    fold_alpha::session.update([&](auto &a) { transfer=a.begin(src_tex,dst_tex,s,d); });
#endif
    note_2d_destination(dst_tex, true);
    HRESULT hr = dev->UpdateTexture(s, d);
#ifdef GTA4_FOLD_ALPHA
    if (transfer.dst)
        fold_alpha::session.update([&](auto &a) { a.finish(transfer, hr == D3D_OK); });
#endif
    if (SUCCEEDED(hr) && is_valid_guest_com_va(src_tex) && is_valid_guest_com_va(dst_tex)) {
        uint32_t tag = __atomic_load_n(reinterpret_cast<const uint32_t *>(GTA4_PTR(src_tex + 0x1Cu)),
                                       __ATOMIC_RELAXED);
        __atomic_store_n(reinterpret_cast<uint32_t *>(GTA4_PTR(dst_tex + 0x1Cu)),
                         tag, __ATOMIC_RELEASE);
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_get_render_target_data(uint32_t dev_va, uint32_t rt_surf, uint32_t dst_surf) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DSurface9 *rt = lookup_as<IDirect3DSurface9>(rt_surf);
    IDirect3DSurface9 *dst = lookup_as<IDirect3DSurface9>(dst_surf);
    note_2d_destination(dst_surf);
    return hr_u32(dev->GetRenderTargetData(rt, dst));
}

uint32_t gta4_dxvk_dev_stretch_rect(uint32_t dev_va, uint32_t src_surf, uint32_t src_rect_va,
                                    uint32_t dst_surf, uint32_t dst_rect_va, uint32_t filter) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DSurface9 *s = lookup_as<IDirect3DSurface9>(src_surf);
    IDirect3DSurface9 *d = lookup_as<IDirect3DSurface9>(dst_surf);
    const RECT *sr = src_rect_va ? static_cast<const RECT *>(GTA4_PTR(src_rect_va)) : nullptr;
    const RECT *dr = dst_rect_va ? static_cast<const RECT *>(GTA4_PTR(dst_rect_va)) : nullptr;
    note_2d_destination(dst_surf);
    return hr_u32(dev->StretchRect(s, sr, d, dr, static_cast<D3DTEXTUREFILTERTYPE>(filter)));
}

uint32_t gta4_dxvk_dev_color_fill(uint32_t dev_va, uint32_t surf, uint32_t rect_va, uint32_t color) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DSurface9 *s = lookup_as<IDirect3DSurface9>(surf);
    const RECT *r = rect_va ? static_cast<const RECT *>(GTA4_PTR(rect_va)) : nullptr;
    note_2d_destination(surf);
    return hr_u32(dev->ColorFill(s, r, static_cast<D3DCOLOR>(color)));
}

uint32_t gta4_dxvk_dev_set_render_target(uint32_t dev_va, uint32_t rt_idx, uint32_t surf_va) {
    enter_render_frame_gate(false);
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev) return hr_u32(D3DERR_INVALIDCALL);
    if (rt_idx == 0u && surf_va == 0u) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DSurface9 *s = surf_va ? lookup_as<IDirect3DSurface9>(surf_va) : nullptr;
#ifdef GTA4_FOLD8_CE
    if (surf_va && !s) g_fold_dx.missing_rt.fetch_add(1, std::memory_order_relaxed);
    if (!rt_idx) fold_batch::gpu.changingTarget(dev, s);
#endif
    if (surf_va != 0u && !s) return hr_u32(D3DERR_INVALIDCALL);
    return hr_u32(dev->SetRenderTarget(rt_idx, s));
}

uint32_t gta4_dxvk_dev_get_render_target(uint32_t dev_va, uint32_t rt_idx, uint32_t *out_surf_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_surf_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DSurface9 *surf = nullptr;
    HRESULT hr = dev->GetRenderTarget(rt_idx, &surf);
    if (SUCCEEDED(hr) && surf) {
        D3DSURFACE_DESC d{};
        surf->GetDesc(&d);
        *out_surf_va = wrap_real_obj(surf, GTA4_D3D9_KIND_SURFACE, d.Width, d.Height, static_cast<uint32_t>(d.Format));
        if (!*out_surf_va) return hr_u32(E_OUTOFMEMORY);
    } else {
        *out_surf_va = 0;
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_set_depth_stencil_surface(uint32_t dev_va, uint32_t surf_va) {
    enter_render_frame_gate(false);
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DSurface9 *s = surf_va ? lookup_as<IDirect3DSurface9>(surf_va) : nullptr;
#ifdef GTA4_FOLD8_CE
    if (surf_va && !s) g_fold_dx.missing_depth.fetch_add(1, std::memory_order_relaxed);
#endif
    return hr_u32(dev->SetDepthStencilSurface(s));
}

uint32_t gta4_dxvk_dev_get_depth_stencil_surface(uint32_t dev_va, uint32_t *out_surf_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_surf_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DSurface9 *surf = nullptr;
    HRESULT hr = dev->GetDepthStencilSurface(&surf);
    if (SUCCEEDED(hr) && surf) {
        D3DSURFACE_DESC d{};
        surf->GetDesc(&d);
        *out_surf_va = wrap_real_obj(surf, GTA4_D3D9_KIND_SURFACE, d.Width, d.Height, static_cast<uint32_t>(d.Format));
        if (!*out_surf_va) return hr_u32(E_OUTOFMEMORY);
    } else {
        *out_surf_va = 0;
    }
    return hr_u32(hr);
}

/* ============================================================================
 * IDirect3DDevice9 scene, clear, transforms, viewport, scissor
 * ============================================================================ */
uint32_t gta4_dxvk_dev_begin_scene(uint32_t dev_va) {
    enter_render_frame_gate(true);
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev) return hr_u32(D3D_OK);
    const uint64_t tok = get_thread_token();
    if (g_render_thread_token.load(std::memory_order_acquire) == tok) {
        ++g_tls_nested_begin_scene;
    }
    return hr_u32(dev->BeginScene());
}

uint32_t gta4_dxvk_dev_end_scene(uint32_t dev_va) {
    gta4_dxvk_flush_dynamic_buffers();
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    const HRESULT hr = dev ? dev->EndScene() : D3D_OK;
    const uint64_t tok = get_thread_token();
    if (g_render_thread_token.load(std::memory_order_acquire) == tok) {
        if (g_tls_nested_begin_scene > 0u) {
            --g_tls_nested_begin_scene;
        }
        if (g_tls_nested_begin_scene == 0u) {
            leave_render_frame_gate(true);
        }
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_clear(uint32_t dev_va, uint32_t count, uint32_t rects_va, uint32_t flags,
                             uint32_t color, float z, uint32_t stencil) {
#ifdef GTA4_FOLD8_CE
    if (!count && rects_va) g_fold_dx.clear_zero_rect.fetch_add(1, std::memory_order_relaxed);
#endif
    enter_render_frame_gate(false);
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev) return hr_u32(D3D_OK);
    const D3DRECT *rects = (count && rects_va) ? static_cast<const D3DRECT *>(GTA4_PTR(rects_va)) : nullptr;
    const HRESULT hr = dev->Clear(count, rects, flags, static_cast<D3DCOLOR>(color), z, stencil);
#ifdef GTA4_FOLD8_CE
    if (SUCCEEDED(hr) && !count && flags == D3DCLEAR_ZBUFFER && z == 1.f && stencil == 7)
        fold_batch::gpu.begin(dev);
#endif
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_set_transform_host(uint32_t dev_va, uint32_t state, const void *mat_host) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !mat_host) return hr_u32(D3DERR_INVALIDCALL);
    return hr_u32(dev->SetTransform(static_cast<D3DTRANSFORMSTATETYPE>(state),
                                    static_cast<const D3DMATRIX *>(mat_host)));
}

uint32_t gta4_dxvk_dev_get_transform_host(uint32_t dev_va, uint32_t state, void *mat_host) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !mat_host) return hr_u32(D3DERR_INVALIDCALL);
    D3DMATRIX m{};
    HRESULT hr = dev->GetTransform(static_cast<D3DTRANSFORMSTATETYPE>(state), &m);
    if (SUCCEEDED(hr)) std::memcpy(mat_host, &m, sizeof(m));
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_set_transform(uint32_t dev_va, uint32_t state, uint32_t mat_va) {
    return gta4_dxvk_dev_set_transform_host(dev_va, state, mat_va ? GTA4_PTR(mat_va) : nullptr);
}

uint32_t gta4_dxvk_dev_get_transform(uint32_t dev_va, uint32_t state, uint32_t mat_va) {
    return gta4_dxvk_dev_get_transform_host(dev_va, state, mat_va ? GTA4_PTR(mat_va) : nullptr);
}

uint32_t gta4_dxvk_dev_set_viewport_host(uint32_t dev_va, const void *vp_host) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !vp_host) return hr_u32(D3DERR_INVALIDCALL);
    return hr_u32(dev->SetViewport(static_cast<const D3DVIEWPORT9 *>(vp_host)));
}

uint32_t gta4_dxvk_dev_get_viewport_host(uint32_t dev_va, void *vp_host) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !vp_host) return hr_u32(D3DERR_INVALIDCALL);
    D3DVIEWPORT9 vp{};
    HRESULT hr = dev->GetViewport(&vp);
    if (SUCCEEDED(hr)) std::memcpy(vp_host, &vp, sizeof(vp));
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_set_viewport(uint32_t dev_va, uint32_t vp_va) {
    return gta4_dxvk_dev_set_viewport_host(dev_va, vp_va ? GTA4_PTR(vp_va) : nullptr);
}

uint32_t gta4_dxvk_dev_get_viewport(uint32_t dev_va, uint32_t vp_va) {
    return gta4_dxvk_dev_get_viewport_host(dev_va, vp_va ? GTA4_PTR(vp_va) : nullptr);
}

uint32_t gta4_dxvk_dev_set_scissor_rect_host(uint32_t dev_va, const void *rect_host) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !rect_host) return hr_u32(D3DERR_INVALIDCALL);
    return hr_u32(dev->SetScissorRect(static_cast<const RECT *>(rect_host)));
}

uint32_t gta4_dxvk_dev_get_scissor_rect_host(uint32_t dev_va, void *rect_host) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !rect_host) return hr_u32(D3DERR_INVALIDCALL);
    RECT r{};
    HRESULT hr = dev->GetScissorRect(&r);
    if (SUCCEEDED(hr)) std::memcpy(rect_host, &r, sizeof(r));
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_set_scissor_rect(uint32_t dev_va, uint32_t rect_va) {
    return gta4_dxvk_dev_set_scissor_rect_host(dev_va, rect_va ? GTA4_PTR(rect_va) : nullptr);
}

uint32_t gta4_dxvk_dev_get_scissor_rect(uint32_t dev_va, uint32_t rect_va) {
    return gta4_dxvk_dev_get_scissor_rect_host(dev_va, rect_va ? GTA4_PTR(rect_va) : nullptr);
}

uint32_t gta4_dxvk_dev_set_clip_plane_host(uint32_t dev_va, uint32_t idx, const void *plane_host) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev) return hr_u32(D3D_OK);
    if (!plane_host) return hr_u32(D3DERR_INVALIDCALL);
    return hr_u32(dev->SetClipPlane(idx, static_cast<const float *>(plane_host)));
}

uint32_t gta4_dxvk_dev_get_clip_plane_host(uint32_t dev_va, uint32_t idx, void *plane_host) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !plane_host) return hr_u32(D3DERR_INVALIDCALL);
    float plane[4] = {};
    HRESULT hr = dev->GetClipPlane(idx, plane);
    if (SUCCEEDED(hr)) std::memcpy(plane_host, plane, sizeof(plane));
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_set_clip_plane(uint32_t dev_va, uint32_t idx, uint32_t plane_va) {
    return gta4_dxvk_dev_set_clip_plane_host(dev_va, idx, plane_va ? GTA4_PTR(plane_va) : nullptr);
}

uint32_t gta4_dxvk_dev_get_clip_plane(uint32_t dev_va, uint32_t idx, uint32_t plane_va) {
    return gta4_dxvk_dev_get_clip_plane_host(dev_va, idx, plane_va ? GTA4_PTR(plane_va) : nullptr);
}

/* ============================================================================
 * IDirect3DDevice9 states, textures, stateblocks
 * ============================================================================ */
uint32_t gta4_dxvk_dev_set_render_state(uint32_t dev_va, uint32_t state, uint32_t value) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev) return hr_u32(D3D_OK);
    return hr_u32(dev->SetRenderState(static_cast<D3DRENDERSTATETYPE>(state), value));
}

uint32_t gta4_dxvk_dev_get_render_state(uint32_t dev_va, uint32_t state, uint32_t out_val_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_val_va) return hr_u32(D3DERR_INVALIDCALL);
    DWORD v = 0;
    HRESULT hr = dev->GetRenderState(static_cast<D3DRENDERSTATETYPE>(state), &v);
    if (SUCCEEDED(hr)) wr32(out_val_va, v);
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_begin_state_block(uint32_t dev_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    const HRESULT hr = dev ? dev->BeginStateBlock() : D3D_OK;
#ifdef GTA4_FOLD8_CE
    if (dev && SUCCEEDED(hr)) fold_batch::gpu.stateBlock(true);
#endif
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_end_state_block(uint32_t dev_va, uint32_t *out_sb_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_sb_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DStateBlock9 *sb = nullptr;
    HRESULT hr = dev->EndStateBlock(&sb);
#ifdef GTA4_FOLD8_CE
    if (SUCCEEDED(hr)) fold_batch::gpu.stateBlock(false);
#endif
    if (SUCCEEDED(hr) && sb) {
        *out_sb_va = wrap_new_obj(sb, GTA4_D3D9_KIND_STATEBLOCK);
        if (!*out_sb_va) return hr_u32(E_OUTOFMEMORY);
    } else {
        *out_sb_va = 0;
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_get_texture(uint32_t dev_va, uint32_t stage, uint32_t *out_tex_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_tex_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DBaseTexture9 *tex = nullptr;
    HRESULT hr = dev->GetTexture(stage, &tex);
    if (SUCCEEDED(hr) && tex) {
        gta4_d3d9_obj_kind_t k = GTA4_D3D9_KIND_TEXTURE;
        D3DRESOURCETYPE rt = tex->GetType();
        if (rt == D3DRTYPE_CUBETEXTURE) k = GTA4_D3D9_KIND_CUBETEXTURE;
        else if (rt == D3DRTYPE_VOLUMETEXTURE) k = GTA4_D3D9_KIND_VOLTEXTURE;
        *out_tex_va = wrap_real_obj(tex, k);
        if (!*out_tex_va) return hr_u32(E_OUTOFMEMORY);
    } else {
        *out_tex_va = 0;
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_set_texture(uint32_t dev_va, uint32_t stage, uint32_t tex_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev) return hr_u32(D3D_OK);
    IDirect3DBaseTexture9 *tex = lookup_as<IDirect3DBaseTexture9>(tex_va);
#ifdef GTA4_FOLD8_CE
    if (tex_va && !tex) g_fold_dx.missing_tex.fetch_add(1, std::memory_order_relaxed);
#endif
    return hr_u32(dev->SetTexture(stage, tex));
}

uint32_t gta4_dxvk_dev_get_texture_stage_state(uint32_t dev_va, uint32_t stage, uint32_t type, uint32_t out_val_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_val_va) return hr_u32(D3DERR_INVALIDCALL);
    DWORD v = 0;
    HRESULT hr = dev->GetTextureStageState(stage, static_cast<D3DTEXTURESTAGESTATETYPE>(type), &v);
    if (SUCCEEDED(hr)) wr32(out_val_va, v);
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_set_texture_stage_state(uint32_t dev_va, uint32_t stage, uint32_t type, uint32_t value) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev) return hr_u32(D3D_OK);
    return hr_u32(dev->SetTextureStageState(stage, static_cast<D3DTEXTURESTAGESTATETYPE>(type), value));
}

uint32_t gta4_dxvk_dev_get_sampler_state(uint32_t dev_va, uint32_t sampler, uint32_t type, uint32_t out_val_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_val_va) return hr_u32(D3DERR_INVALIDCALL);
    DWORD v = 0;
    HRESULT hr = dev->GetSamplerState(sampler, static_cast<D3DSAMPLERSTATETYPE>(type), &v);
    if (SUCCEEDED(hr)) wr32(out_val_va, v);
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_set_sampler_state(uint32_t dev_va, uint32_t sampler, uint32_t type, uint32_t value) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev) return hr_u32(D3D_OK);
    return hr_u32(dev->SetSamplerState(sampler, static_cast<D3DSAMPLERSTATETYPE>(type), value));
}

uint32_t gta4_dxvk_dev_validate_device(uint32_t dev_va, uint32_t out_passes_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev) return hr_u32(D3D_OK);
    DWORD passes = 1;
    HRESULT hr = dev->ValidateDevice(&passes);
    if (out_passes_va) wr32(out_passes_va, passes);
    return hr_u32(hr);
}

/* ============================================================================
 * IDirect3DDevice9 shaders, constants, streams, drawing
 * ============================================================================ */
uint32_t gta4_dxvk_dev_set_vertex_declaration(uint32_t dev_va, uint32_t decl_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev) return hr_u32(D3D_OK);
    IDirect3DVertexDeclaration9 *decl = lookup_as<IDirect3DVertexDeclaration9>(decl_va);
    return hr_u32(dev->SetVertexDeclaration(decl));
}

uint32_t gta4_dxvk_dev_get_vertex_declaration(uint32_t dev_va, uint32_t *out_decl_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_decl_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DVertexDeclaration9 *decl = nullptr;
    HRESULT hr = dev->GetVertexDeclaration(&decl);
    *out_decl_va = (SUCCEEDED(hr) && decl) ? wrap_real_obj(decl, GTA4_D3D9_KIND_VDECL) : 0u;
    if (SUCCEEDED(hr) && decl && !*out_decl_va) return hr_u32(E_OUTOFMEMORY);
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_set_fvf(uint32_t dev_va, uint32_t fvf) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    return dev ? hr_u32(dev->SetFVF(fvf)) : hr_u32(D3D_OK);
}

uint32_t gta4_dxvk_dev_get_fvf(uint32_t dev_va, uint32_t out_fvf_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_fvf_va) return hr_u32(D3DERR_INVALIDCALL);
    DWORD fvf = 0;
    HRESULT hr = dev->GetFVF(&fvf);
    if (SUCCEEDED(hr)) wr32(out_fvf_va, fvf);
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_set_vertex_shader(uint32_t dev_va, uint32_t vs_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev) return hr_u32(D3D_OK);
    IDirect3DVertexShader9 *vs = lookup_as<IDirect3DVertexShader9>(vs_va);
#ifdef GTA4_FOLD8_CE
    if (vs_va && !vs) g_fold_dx.missing_vs.fetch_add(1, std::memory_order_relaxed);
#endif
    return hr_u32(dev->SetVertexShader(vs));
}

uint32_t gta4_dxvk_dev_get_vertex_shader(uint32_t dev_va, uint32_t *out_vs_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_vs_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DVertexShader9 *vs = nullptr;
    HRESULT hr = dev->GetVertexShader(&vs);
    *out_vs_va = (SUCCEEDED(hr) && vs) ? wrap_real_obj(vs, GTA4_D3D9_KIND_VSHADER) : 0u;
    if (SUCCEEDED(hr) && vs && !*out_vs_va) return hr_u32(E_OUTOFMEMORY);
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_set_pixel_shader(uint32_t dev_va, uint32_t ps_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev) return hr_u32(D3D_OK);
    IDirect3DPixelShader9 *ps = lookup_as<IDirect3DPixelShader9>(ps_va);
#ifdef GTA4_FOLD8_CE
    if (ps_va && !ps) g_fold_dx.missing_ps.fetch_add(1, std::memory_order_relaxed);
#endif
    return hr_u32(dev->SetPixelShader(ps));
}

uint32_t gta4_dxvk_dev_get_pixel_shader(uint32_t dev_va, uint32_t *out_ps_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_ps_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DPixelShader9 *ps = nullptr;
    HRESULT hr = dev->GetPixelShader(&ps);
    *out_ps_va = (SUCCEEDED(hr) && ps) ? wrap_real_obj(ps, GTA4_D3D9_KIND_PSHADER) : 0u;
    if (SUCCEEDED(hr) && ps && !*out_ps_va) return hr_u32(E_OUTOFMEMORY);
    return hr_u32(hr);
}

void gta4_dxvk_set_shader_const_f(int is_ps, uint32_t start_reg, const float *data, uint32_t vec4_count) {
    IDirect3DDevice9 *dev = g_active_device.load(std::memory_order_acquire);
    if (!dev || !data || vec4_count == 0) return;
    if (is_ps) dev->SetPixelShaderConstantF(start_reg, data, vec4_count);
    else       dev->SetVertexShaderConstantF(start_reg, data, vec4_count);
}

void gta4_dxvk_set_shader_const_i(int is_ps, uint32_t start_reg, const int32_t *data, uint32_t vec4_count) {
    IDirect3DDevice9 *dev = g_active_device.load(std::memory_order_acquire);
    if (!dev || !data || vec4_count == 0) return;
    if (is_ps) dev->SetPixelShaderConstantI(start_reg, data, vec4_count);
    else       dev->SetVertexShaderConstantI(start_reg, data, vec4_count);
}

void gta4_dxvk_set_shader_const_b(int is_ps, uint32_t start_reg, const uint32_t *data, uint32_t count) {
    IDirect3DDevice9 *dev = g_active_device.load(std::memory_order_acquire);
    if (!dev || !data || count == 0) return;
    if (is_ps) dev->SetPixelShaderConstantB(start_reg, reinterpret_cast<const BOOL *>(data), count);
    else       dev->SetVertexShaderConstantB(start_reg, reinterpret_cast<const BOOL *>(data), count);
}

void gta4_dxvk_sync_shader_consts(float *vs_f, int32_t *vs_i, uint32_t *vs_b,
                                  float *ps_f, int32_t *ps_i, uint32_t *ps_b) {
    IDirect3DDevice9 *dev = g_active_device.load(std::memory_order_acquire);
    if (!dev) return;
    if (vs_f) (void)dev->GetVertexShaderConstantF(0, vs_f, 256);
    if (vs_i) (void)dev->GetVertexShaderConstantI(0, vs_i, 16);
    if (vs_b) {
        BOOL tmp_b[16]{};
        if (SUCCEEDED(dev->GetVertexShaderConstantB(0, tmp_b, 16))) {
            for (uint32_t i = 0; i < 16u; ++i) vs_b[i] = tmp_b[i] ? 1u : 0u;
        }
    }
    if (ps_f) (void)dev->GetPixelShaderConstantF(0, ps_f, 224);
    if (ps_i) (void)dev->GetPixelShaderConstantI(0, ps_i, 16);
    if (ps_b) {
        BOOL tmp_b[16]{};
        if (SUCCEEDED(dev->GetPixelShaderConstantB(0, tmp_b, 16))) {
            for (uint32_t i = 0; i < 16u; ++i) ps_b[i] = tmp_b[i] ? 1u : 0u;
        }
    }
}

uint32_t gta4_dxvk_dev_set_stream_source(uint32_t dev_va, uint32_t stream, uint32_t vb_va,
                                         uint32_t offset_bytes, uint32_t stride) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    IDirect3DVertexBuffer9 *vb = dev ? lookup_as<IDirect3DVertexBuffer9>(vb_va) : nullptr;
#ifdef GTA4_FOLD8_CE
    if (fold_batch::gpu.inside.load(std::memory_order_relaxed) &&
        fold_batch::gpu.deferStream(dev, stream, vb, offset_bytes, stride)) return hr_u32(D3D_OK);
    if (vb_va && !vb) g_fold_dx.missing_vb.fetch_add(1, std::memory_order_relaxed);
#endif
    if (!dev) return hr_u32(D3D_OK);
    const HRESULT hr = dev->SetStreamSource(stream, vb, offset_bytes, stride);
#ifdef GTA4_FOLD8_CE
    if (fold_batch::gpu.inside.load(std::memory_order_relaxed))
        fold_batch::gpu.bound(dev, SUCCEEDED(hr) && !stream && vb && !offset_bytes && stride == 36, vb);
#endif
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_get_stream_source(uint32_t dev_va, uint32_t stream, uint32_t *out_vb_va,
                                         uint32_t out_off_va, uint32_t out_stride_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DVertexBuffer9 *vb = nullptr;
    UINT off = 0, stride = 0;
    HRESULT hr = dev->GetStreamSource(stream, &vb, &off, &stride);
    if (SUCCEEDED(hr)) {
        if (out_vb_va) {
            *out_vb_va = vb ? wrap_real_obj(vb, GTA4_D3D9_KIND_VBUFFER) : 0u;
            if (vb && !*out_vb_va) return hr_u32(E_OUTOFMEMORY);
        } else if (vb) vb->Release();
        if (out_off_va) wr32(out_off_va, off);
        if (out_stride_va) wr32(out_stride_va, stride);
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_set_stream_source_freq(uint32_t dev_va, uint32_t stream, uint32_t setting) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    return dev ? hr_u32(dev->SetStreamSourceFreq(stream, setting)) : hr_u32(D3D_OK);
}

uint32_t gta4_dxvk_dev_set_indices(uint32_t dev_va, uint32_t ib_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    IDirect3DIndexBuffer9 *ib = dev ? lookup_as<IDirect3DIndexBuffer9>(ib_va) : nullptr;
#ifdef GTA4_FOLD8_CE
    if (fold_batch::gpu.inside.load(std::memory_order_relaxed) &&
        fold_batch::gpu.deferIndices(dev, ib)) return hr_u32(D3D_OK);
    if (ib_va && !ib) g_fold_dx.missing_ib.fetch_add(1, std::memory_order_relaxed);
#endif
    if (!dev) return hr_u32(D3D_OK);
    const HRESULT hr = dev->SetIndices(ib);
#ifdef GTA4_FOLD8_CE
    if (fold_batch::gpu.inside.load(std::memory_order_relaxed))
        fold_batch::gpu.bound(dev, SUCCEEDED(hr) && ib, nullptr, ib);
#endif
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_get_indices(uint32_t dev_va, uint32_t *out_ib_va) {
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !out_ib_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DIndexBuffer9 *ib = nullptr;
    HRESULT hr = dev->GetIndices(&ib);
    *out_ib_va = (SUCCEEDED(hr) && ib) ? wrap_real_obj(ib, GTA4_D3D9_KIND_IBUFFER) : 0u;
    if (SUCCEEDED(hr) && ib && !*out_ib_va) return hr_u32(E_OUTOFMEMORY);
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_draw_primitive(uint32_t dev_va, uint32_t prim_type, uint32_t start_vertex, uint32_t prim_count) {
    if (HRESULT hr = flush_pending_dynamic_buffers(); FAILED(hr)) return hr_u32(hr);
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
#ifdef GTA4_FOLD8_CE
    if (!dev) g_fold_dx.missing_draw.fetch_add(1, std::memory_order_relaxed);
#endif
    if (!dev) return hr_u32(D3D_OK);
#if defined(GTA4_FOLD8_CE) && defined(__ANDROID__)
    uint32_t result;
    if (fold_trace::active() && fold_trace::sky::replay(dev, prim_type, start_vertex, prim_count, result))
        return result;
#ifdef GTA4_PASS953
    if (fold_trace::active() && fold_trace::ripple::observe(dev, prim_type, start_vertex, prim_count, result))
        return result;
#endif
#endif
    const auto type = static_cast<D3DPRIMITIVETYPE>(prim_type);
    const HRESULT hr = dev->DrawPrimitive(type, start_vertex, prim_count);
#if defined(GTA4_FOLD8_CE) && defined(__ANDROID__)
    if (fold8_post_control && prim_count == 2 && SUCCEEDED(hr)) {
        const auto check = fold_batch::gpu.postCheckFrame.load(std::memory_order_acquire);
        if (check && fold8_post_control(2) && !fold_batch::gpu.comparePost(check, [&] {
                return fold_batch::postCompare(dev, type, start_vertex, prim_count, check);
            }))
            __android_log_print(ANDROID_LOG_ERROR, "Fold8PostCheck", "unverified frame=%u", check);
    }
#endif
#ifdef GTA4_FOLD8_CE
    if (fold_batch::gpu.inside.load(std::memory_order_relaxed))
        fold_batch::gpu.primitive(dev, type, start_vertex, prim_count, hr);
#endif
    return hr_u32(hr);
}

uint32_t gta4_dxvk_dev_draw_indexed_primitive(uint32_t dev_va, uint32_t prim_type, int32_t base_vtx,
                                              uint32_t min_idx, uint32_t num_verts,
                                              uint32_t start_idx, uint32_t prim_count) {
    if (HRESULT hr = flush_pending_dynamic_buffers(); FAILED(hr)) return hr_u32(hr);
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
#ifdef GTA4_FOLD8_CE
    if (!dev) g_fold_dx.missing_draw.fetch_add(1, std::memory_order_relaxed);
#endif
    if (!dev) return hr_u32(D3D_OK);
#ifdef GTA4_FOLD8_CE
    if (fold_batch::gpu.inside.load(std::memory_order_relaxed))
        return hr_u32(fold_batch::gpu.indexed(dev, static_cast<D3DPRIMITIVETYPE>(prim_type),
                                              base_vtx, min_idx, num_verts, start_idx, prim_count));
#endif
    return hr_u32(dev->DrawIndexedPrimitive(static_cast<D3DPRIMITIVETYPE>(prim_type),
                                            base_vtx, min_idx, num_verts, start_idx, prim_count));
}

uint32_t gta4_dxvk_dev_draw_primitive_up(uint32_t dev_va, uint32_t prim_type, uint32_t prim_count,
                                         uint32_t data_va, uint32_t stride) {
    if (HRESULT hr = flush_pending_dynamic_buffers(); FAILED(hr)) return hr_u32(hr);
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !data_va) return hr_u32(D3DERR_INVALIDCALL);
    return hr_u32(dev->DrawPrimitiveUP(static_cast<D3DPRIMITIVETYPE>(prim_type),
                                       prim_count, GTA4_PTR(data_va), stride));
}

uint32_t gta4_dxvk_dev_draw_indexed_primitive_up(uint32_t dev_va, uint32_t prim_type,
                                                 uint32_t min_vtx, uint32_t num_verts, uint32_t prim_count,
                                                 uint32_t idx_va, uint32_t idx_fmt,
                                                 uint32_t vtx_va, uint32_t stride) {
    if (HRESULT hr = flush_pending_dynamic_buffers(); FAILED(hr)) return hr_u32(hr);
    IDirect3DDevice9 *dev = lookup_as<IDirect3DDevice9>(dev_va);
    if (!dev || !idx_va || !vtx_va) return hr_u32(D3DERR_INVALIDCALL);
    return hr_u32(dev->DrawIndexedPrimitiveUP(static_cast<D3DPRIMITIVETYPE>(prim_type),
                                              min_vtx, num_verts, prim_count,
                                              GTA4_PTR(idx_va), static_cast<D3DFORMAT>(idx_fmt),
                                              GTA4_PTR(vtx_va), stride));
}

/* ============================================================================
 * IDirect3DSurface9
 * ============================================================================ */
uint32_t gta4_dxvk_surf_get_desc(uint32_t surf_va, uint32_t desc_va) {
    IDirect3DSurface9 *surf = lookup_as<IDirect3DSurface9>(surf_va);
    if (!surf || !desc_va) return hr_u32(D3DERR_INVALIDCALL);
    D3DSURFACE_DESC d{};
    HRESULT hr = surf->GetDesc(&d);
    if (SUCCEEDED(hr)) std::memcpy(GTA4_PTR(desc_va), &d, sizeof(d));
    return hr_u32(hr);
}

uint32_t gta4_dxvk_surf_lock_rect(uint32_t surf_va, uint32_t lr_va, uint32_t rect_va, uint32_t flags) {
    DxvkDeviceLockGuard dev_lock;
    ObjEntry e;
    if (!lookup_entry(surf_va, &e) || !e.ptr || !lr_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DSurface9 *surf = static_cast<IDirect3DSurface9 *>(e.ptr);
    D3DSURFACE_DESC desc{};
    if (e.width != 0 && e.height != 0 && e.format != 0 && !(flags & D3DLOCK_DISCARD)) {
        desc.Width  = e.width;
        desc.Height = e.height;
        desc.Format = static_cast<D3DFORMAT>(e.format);
    } else {
        surf->GetDesc(&desc);
    }
    const RECT *rect = rect_va ? static_cast<const RECT *>(GTA4_PTR(rect_va)) : nullptr;
    D3DLOCKED_RECT real_lr{};
    HRESULT hr = surf->LockRect(&real_lr, rect, flags);
    if (FAILED(hr)) return hr_u32(hr);
    uint32_t br = bridge_lock_2d(surf_va, 0, desc, real_lr, rect, flags, lr_va);
    if (br != hr_u32(D3D_OK)) surf->UnlockRect();
    return br;
}

uint32_t gta4_dxvk_surf_unlock_rect(uint32_t surf_va) {
    DxvkDeviceLockGuard dev_lock;
    IDirect3DSurface9 *surf = lookup_as<IDirect3DSurface9>(surf_va);
    if (!surf) return hr_u32(D3D_OK);
    bridge_unlock_2d_commit(surf_va, 0);
    return hr_u32(surf->UnlockRect());
}

/* ============================================================================
 * IDirect3DTexture9
 * ============================================================================ */
uint32_t gta4_dxvk_tex_get_level_count(uint32_t tex_va) {
    IDirect3DBaseTexture9 *tex = lookup_as<IDirect3DBaseTexture9>(tex_va);
    return tex ? tex->GetLevelCount() : 1u;
}

uint32_t gta4_dxvk_tex_set_lod(uint32_t tex_va, uint32_t lod) {
    IDirect3DBaseTexture9 *tex = lookup_as<IDirect3DBaseTexture9>(tex_va);
    return tex ? tex->SetLOD(lod) : 0u;
}

uint32_t gta4_dxvk_tex_get_lod(uint32_t tex_va) {
    IDirect3DBaseTexture9 *tex = lookup_as<IDirect3DBaseTexture9>(tex_va);
    return tex ? tex->GetLOD() : 0u;
}

void gta4_dxvk_tex_generate_mip_sublevels(uint32_t tex_va) {
#ifdef GTA4_FOLD_ALPHA
    fold_alpha::session.update([&](auto &a) { a.invalidate(tex_va); });
#endif
    IDirect3DBaseTexture9 *tex = lookup_as<IDirect3DBaseTexture9>(tex_va);
    if (tex) tex->GenerateMipSubLevels();
}

uint32_t gta4_dxvk_tex_get_level_desc(uint32_t tex_va, uint32_t level, uint32_t desc_va) {
    IDirect3DTexture9 *tex = lookup_as<IDirect3DTexture9>(tex_va);
    if (!tex || !desc_va) return hr_u32(D3DERR_INVALIDCALL);
    D3DSURFACE_DESC d{};
    HRESULT hr = tex->GetLevelDesc(level, &d);
    if (SUCCEEDED(hr)) std::memcpy(GTA4_PTR(desc_va), &d, sizeof(d));
    return hr_u32(hr);
}

uint32_t gta4_dxvk_tex_get_surface_level(uint32_t tex_va, uint32_t level, uint32_t *out_surf_va) {
    IDirect3DTexture9 *tex = lookup_as<IDirect3DTexture9>(tex_va);
    if (!tex || !out_surf_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DSurface9 *surf = nullptr;
    HRESULT hr = tex->GetSurfaceLevel(level, &surf);
    if (SUCCEEDED(hr) && surf) {
        D3DSURFACE_DESC d{};
        surf->GetDesc(&d);
        *out_surf_va = wrap_real_obj(surf, GTA4_D3D9_KIND_SURFACE, d.Width, d.Height,
                                     static_cast<uint32_t>(d.Format), 0, 0, d.Usage,
                                     false, tex_va, 0, level_key(level));
        if (!*out_surf_va) return hr_u32(E_OUTOFMEMORY);
    } else {
        *out_surf_va = 0;
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_tex_lock_rect(uint32_t tex_va, uint32_t level, uint32_t lr_va, uint32_t rect_va, uint32_t flags) {
    DxvkDeviceLockGuard dev_lock;
    ObjEntry e;
    if (!lookup_entry(tex_va, &e) || !e.ptr || !lr_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DTexture9 *tex = static_cast<IDirect3DTexture9 *>(e.ptr);
    D3DSURFACE_DESC desc{};
    if (level == 0 && e.width != 0 && e.height != 0 && e.format != 0 && !(flags & D3DLOCK_DISCARD)) {
        desc.Width  = e.width;
        desc.Height = e.height;
        desc.Format = static_cast<D3DFORMAT>(e.format);
    } else {
        tex->GetLevelDesc(level, &desc);
    }
    const RECT *rect = rect_va ? static_cast<const RECT *>(GTA4_PTR(rect_va)) : nullptr;
    D3DLOCKED_RECT real_lr{};
#ifdef GTA4_FOLD_ALPHA
    fold_alpha::session.update([&](auto &a) {
        a.lock(tex_va, level, !rect && (!flags || flags == D3DLOCK_NOSYSLOCK));
    });
#endif
    HRESULT hr = tex->LockRect(level, &real_lr, rect, flags);
    if (FAILED(hr)) return hr_u32(hr);
    uint16_t subres = level_key(level);
    uint32_t br = bridge_lock_2d(tex_va, subres, desc, real_lr, rect, flags, lr_va);
    if (br != hr_u32(D3D_OK)) tex->UnlockRect(level);
    return br;
}

uint32_t gta4_dxvk_tex_unlock_rect(uint32_t tex_va, uint32_t level) {
    DxvkDeviceLockGuard dev_lock;
    IDirect3DTexture9 *tex = lookup_as<IDirect3DTexture9>(tex_va);
    if (!tex) return hr_u32(D3D_OK);
    bridge_unlock_2d_commit(tex_va, level_key(level));
    const auto hr = hr_u32(tex->UnlockRect(level));
#ifdef GTA4_FOLD_ALPHA
    fold_alpha::session.update([&](auto &a) { a.unlock(tex_va, tex, level, hr == 0); });
#endif
    return hr;
}

uint32_t gta4_dxvk_tex_add_dirty_rect(uint32_t tex_va, uint32_t rect_va) {
    IDirect3DTexture9 *tex = lookup_as<IDirect3DTexture9>(tex_va);
    if (!tex) return hr_u32(D3D_OK);
    const RECT *r = rect_va ? static_cast<const RECT *>(GTA4_PTR(rect_va)) : nullptr;
    return hr_u32(tex->AddDirtyRect(r));
}

static uint32_t tex_upload_bgra_impl(uint32_t tex_va, const uint8_t *bgra_top_down,
                                     uint32_t width, uint32_t height, uint32_t src_stride,
                                     bool bottom_up) {
    if (!gta4_dxvk_is_active() || !bgra_top_down || !width || !height) {
        return hr_u32(D3DERR_INVALIDCALL);
    }
    IDirect3DTexture9 *tex = lookup_as<IDirect3DTexture9>(tex_va);
    if (!tex) {
        return hr_u32(D3DERR_INVALIDCALL);
    }

    D3DSURFACE_DESC desc{};
    HRESULT hr = tex->GetLevelDesc(0, &desc);
    if (FAILED(hr)) {
        return hr_u32(hr);
    }

    const uint32_t copy_w = std::min(width, static_cast<uint32_t>(desc.Width));
    const uint32_t copy_h = std::min(height, static_cast<uint32_t>(desc.Height));
    if (!copy_w || !copy_h) {
        return hr_u32(D3DERR_INVALIDCALL);
    }

    RECT sub_rect = { 0, 0, static_cast<LONG>(copy_w), static_cast<LONG>(copy_h) };
    D3DLOCKED_RECT real_lr{};
    hr = tex->LockRect(0, &real_lr, &sub_rect, 0);
    if (FAILED(hr)) {
        hr = tex->LockRect(0, &real_lr, nullptr, 0);
        if (FAILED(hr)) {
            return hr_u32(hr);
        }
    }

    if (!real_lr.pBits || real_lr.Pitch <= 0) {
        tex->UnlockRect(0);
        return hr_u32(D3DERR_INVALIDCALL);
    }

    uint8_t *dst_base = static_cast<uint8_t *>(real_lr.pBits);
    const size_t dst_pitch = static_cast<size_t>(real_lr.Pitch);
    const size_t row_bytes = static_cast<size_t>(copy_w) * 4u;
    for (uint32_t y = 0; y < copy_h; ++y) {
        const uint8_t *src_row = bgra_top_down + static_cast<size_t>(y) * src_stride;
        const uint32_t dst_y = bottom_up ? (copy_h - 1u - y) : y;
        uint8_t *dst_row = dst_base + static_cast<size_t>(dst_y) * dst_pitch;
        std::memcpy(dst_row, src_row, row_bytes);
    }

    tex->UnlockRect(0);
    return hr_u32(D3D_OK);
}

uint32_t gta4_dxvk_tex_upload_bgra_bottom_up(uint32_t tex_va, const uint8_t *bgra_top_down,
                                             uint32_t width, uint32_t height, uint32_t src_stride) {
    return tex_upload_bgra_impl(tex_va, bgra_top_down, width, height, src_stride, true);
}

uint32_t gta4_dxvk_tex_upload_bgra_top_down(uint32_t tex_va, const uint8_t *bgra_top_down,
                                            uint32_t width, uint32_t height, uint32_t src_stride) {
    return tex_upload_bgra_impl(tex_va, bgra_top_down, width, height, src_stride, false);
}

/* ============================================================================
 * IDirect3DCubeTexture9
 * ============================================================================ */
uint32_t gta4_dxvk_cube_get_level_desc(uint32_t cube_va, uint32_t level, uint32_t desc_va) {
    IDirect3DCubeTexture9 *cube = lookup_as<IDirect3DCubeTexture9>(cube_va);
    if (!cube || !desc_va) return hr_u32(D3DERR_INVALIDCALL);
    D3DSURFACE_DESC d{};
    HRESULT hr = cube->GetLevelDesc(level, &d);
    if (SUCCEEDED(hr)) std::memcpy(GTA4_PTR(desc_va), &d, sizeof(d));
    return hr_u32(hr);
}

uint32_t gta4_dxvk_cube_get_cubemap_surface(uint32_t cube_va, uint32_t face, uint32_t level, uint32_t *out_surf_va) {
    IDirect3DCubeTexture9 *cube = lookup_as<IDirect3DCubeTexture9>(cube_va);
    if (!cube || !out_surf_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DSurface9 *surf = nullptr;
    HRESULT hr = cube->GetCubeMapSurface(static_cast<D3DCUBEMAP_FACES>(face), level, &surf);
    if (SUCCEEDED(hr) && surf) {
        D3DSURFACE_DESC d{};
        surf->GetDesc(&d);
        *out_surf_va = wrap_real_obj(surf, GTA4_D3D9_KIND_SURFACE, d.Width, d.Height,
                                     static_cast<uint32_t>(d.Format), 0, 0, d.Usage,
                                     false, cube_va, 0, level_key(level, face));
        if (!*out_surf_va) return hr_u32(E_OUTOFMEMORY);
    } else {
        *out_surf_va = 0;
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_cube_lock_rect(uint32_t cube_va, uint32_t face, uint32_t level,
                                  uint32_t lr_va, uint32_t rect_va, uint32_t flags) {
    DxvkDeviceLockGuard dev_lock;
    IDirect3DCubeTexture9 *cube = lookup_as<IDirect3DCubeTexture9>(cube_va);
    if (!cube || !lr_va) return hr_u32(D3DERR_INVALIDCALL);
    D3DSURFACE_DESC desc{};
    cube->GetLevelDesc(level, &desc);
    const RECT *rect = rect_va ? static_cast<const RECT *>(GTA4_PTR(rect_va)) : nullptr;
    D3DLOCKED_RECT real_lr{};
    HRESULT hr = cube->LockRect(static_cast<D3DCUBEMAP_FACES>(face), level, &real_lr, rect, flags);
    if (FAILED(hr)) return hr_u32(hr);
    uint16_t subres = level_key(level, face);
    uint32_t br = bridge_lock_2d(cube_va, subres, desc, real_lr, rect, flags, lr_va);
    if (br != hr_u32(D3D_OK)) cube->UnlockRect(static_cast<D3DCUBEMAP_FACES>(face), level);
    return br;
}

uint32_t gta4_dxvk_cube_unlock_rect(uint32_t cube_va, uint32_t face, uint32_t level) {
    DxvkDeviceLockGuard dev_lock;
    IDirect3DCubeTexture9 *cube = lookup_as<IDirect3DCubeTexture9>(cube_va);
    if (!cube) return hr_u32(D3D_OK);
    uint16_t subres = level_key(level, face);
    bridge_unlock_2d_commit(cube_va, subres);
    return hr_u32(cube->UnlockRect(static_cast<D3DCUBEMAP_FACES>(face), level));
}

uint32_t gta4_dxvk_cube_add_dirty_rect(uint32_t cube_va, uint32_t face, uint32_t rect_va) {
    IDirect3DCubeTexture9 *cube = lookup_as<IDirect3DCubeTexture9>(cube_va);
    if (!cube) return hr_u32(D3D_OK);
    const RECT *r = rect_va ? static_cast<const RECT *>(GTA4_PTR(rect_va)) : nullptr;
    return hr_u32(cube->AddDirtyRect(static_cast<D3DCUBEMAP_FACES>(face), r));
}

/* ============================================================================
 * IDirect3DVolumeTexture9 & IDirect3DVolume9
 * ============================================================================ */
uint32_t gta4_dxvk_voltex_get_level_desc(uint32_t voltex_va, uint32_t level, uint32_t desc_va) {
    IDirect3DVolumeTexture9 *voltex = lookup_as<IDirect3DVolumeTexture9>(voltex_va);
    if (!voltex || !desc_va) return hr_u32(D3DERR_INVALIDCALL);
    D3DVOLUME_DESC d{};
    HRESULT hr = voltex->GetLevelDesc(level, &d);
    if (SUCCEEDED(hr)) std::memcpy(GTA4_PTR(desc_va), &d, sizeof(d));
    return hr_u32(hr);
}

uint32_t gta4_dxvk_voltex_get_volume_level(uint32_t voltex_va, uint32_t level, uint32_t *out_vol_va) {
    IDirect3DVolumeTexture9 *voltex = lookup_as<IDirect3DVolumeTexture9>(voltex_va);
    if (!voltex || !out_vol_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DVolume9 *vol = nullptr;
    HRESULT hr = voltex->GetVolumeLevel(level, &vol);
    if (SUCCEEDED(hr) && vol) {
        D3DVOLUME_DESC d{};
        vol->GetDesc(&d);
        *out_vol_va = wrap_real_obj(vol, GTA4_D3D9_KIND_VOLUME, d.Width, d.Height,
                                    static_cast<uint32_t>(d.Format), 0, 0, d.Usage,
                                    false, voltex_va, d.Depth);
        if (!*out_vol_va) return hr_u32(E_OUTOFMEMORY);
    } else {
        *out_vol_va = 0;
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_voltex_lock_box(uint32_t voltex_va, uint32_t level, uint32_t lb_va, uint32_t box_va, uint32_t flags) {
    DxvkDeviceLockGuard dev_lock;
    ObjEntry e;
    if (!lookup_entry(voltex_va, &e) || !e.ptr || !lb_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DVolumeTexture9 *voltex = static_cast<IDirect3DVolumeTexture9 *>(e.ptr);
    D3DVOLUME_DESC desc{};
    if (level == 0 && e.width != 0 && e.height != 0 && e.depth != 0 && e.format != 0) {
        desc.Width  = e.width;
        desc.Height = e.height;
        desc.Depth  = e.depth;
        desc.Format = static_cast<D3DFORMAT>(e.format);
    } else {
        voltex->GetLevelDesc(level, &desc);
    }
    const D3DBOX *box = box_va ? static_cast<const D3DBOX *>(GTA4_PTR(box_va)) : nullptr;
    D3DLOCKED_BOX real_lb{};
    HRESULT hr = voltex->LockBox(level, &real_lb, box, flags);
    if (FAILED(hr)) return hr_u32(hr);
    uint16_t subres = static_cast<uint16_t>(level & 0xFFu);
    uint32_t br = bridge_lock_3d(voltex_va, subres, desc, real_lb, box, flags, lb_va);
    if (br != hr_u32(D3D_OK)) voltex->UnlockBox(level);
    return br;
}

uint32_t gta4_dxvk_voltex_unlock_box(uint32_t voltex_va, uint32_t level) {
    DxvkDeviceLockGuard dev_lock;
    IDirect3DVolumeTexture9 *voltex = lookup_as<IDirect3DVolumeTexture9>(voltex_va);
    if (!voltex) return hr_u32(D3D_OK);
    bridge_unlock_3d_commit(voltex_va, static_cast<uint16_t>(level & 0xFFu));
    return hr_u32(voltex->UnlockBox(level));
}

uint32_t gta4_dxvk_voltex_add_dirty_box(uint32_t voltex_va, uint32_t box_va) {
    IDirect3DVolumeTexture9 *voltex = lookup_as<IDirect3DVolumeTexture9>(voltex_va);
    if (!voltex) return hr_u32(D3D_OK);
    const D3DBOX *b = box_va ? static_cast<const D3DBOX *>(GTA4_PTR(box_va)) : nullptr;
    return hr_u32(voltex->AddDirtyBox(b));
}

uint32_t gta4_dxvk_vol_get_device(uint32_t vol_va, uint32_t *out_dev_va) {
    IDirect3DVolume9 *vol = lookup_as<IDirect3DVolume9>(vol_va);
    if (!vol || !out_dev_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DDevice9 *dev = nullptr;
    HRESULT hr = vol->GetDevice(&dev);
    *out_dev_va = (SUCCEEDED(hr) && dev) ? wrap_real_obj(dev, GTA4_D3D9_KIND_DEVICE) : 0u;
    if (SUCCEEDED(hr) && dev && !*out_dev_va) return hr_u32(E_OUTOFMEMORY);
    return hr_u32(hr);
}

uint32_t gta4_dxvk_vol_get_container(uint32_t vol_va, uint32_t iid_va, uint32_t *out_va) {
    IDirect3DVolume9 *vol = lookup_as<IDirect3DVolume9>(vol_va);
    if (!vol || !iid_va || !out_va) return hr_u32(D3DERR_INVALIDCALL);
    IID iid{};
    std::memcpy(&iid, GTA4_PTR(iid_va), sizeof(iid));
    void *container = nullptr;
    HRESULT hr = vol->GetContainer(iid, &container);
    if (SUCCEEDED(hr) && container) {
        *out_va = wrap_real_obj(static_cast<IUnknown *>(container), GTA4_D3D9_KIND_VOLTEXTURE);
        if (!*out_va) return hr_u32(E_OUTOFMEMORY);
    } else {
        *out_va = 0u;
    }
    return hr_u32(hr);
}

uint32_t gta4_dxvk_vol_get_desc(uint32_t vol_va, uint32_t desc_va) {
    IDirect3DVolume9 *vol = lookup_as<IDirect3DVolume9>(vol_va);
    if (!vol || !desc_va) return hr_u32(D3DERR_INVALIDCALL);
    D3DVOLUME_DESC d{};
    HRESULT hr = vol->GetDesc(&d);
    if (SUCCEEDED(hr)) std::memcpy(GTA4_PTR(desc_va), &d, sizeof(d));
    return hr_u32(hr);
}

uint32_t gta4_dxvk_vol_lock_box(uint32_t vol_va, uint32_t lb_va, uint32_t box_va, uint32_t flags) {
    DxvkDeviceLockGuard dev_lock;
    ObjEntry e;
    if (!lookup_entry(vol_va, &e) || !e.ptr || !lb_va) return hr_u32(D3DERR_INVALIDCALL);
    IDirect3DVolume9 *vol = static_cast<IDirect3DVolume9 *>(e.ptr);
    D3DVOLUME_DESC desc{};
    if (e.width != 0 && e.height != 0 && e.depth != 0 && e.format != 0) {
        desc.Width  = e.width;
        desc.Height = e.height;
        desc.Depth  = e.depth;
        desc.Format = static_cast<D3DFORMAT>(e.format);
    } else {
        vol->GetDesc(&desc);
    }
    const D3DBOX *box = box_va ? static_cast<const D3DBOX *>(GTA4_PTR(box_va)) : nullptr;
    D3DLOCKED_BOX real_lb{};
    HRESULT hr = vol->LockBox(&real_lb, box, flags);
    if (FAILED(hr)) return hr_u32(hr);
    uint32_t br = bridge_lock_3d(vol_va, 0, desc, real_lb, box, flags, lb_va);
    if (br != hr_u32(D3D_OK)) vol->UnlockBox();
    return br;
}

uint32_t gta4_dxvk_vol_unlock_box(uint32_t vol_va) {
    DxvkDeviceLockGuard dev_lock;
    IDirect3DVolume9 *vol = lookup_as<IDirect3DVolume9>(vol_va);
    if (!vol) return hr_u32(D3D_OK);
    bridge_unlock_3d_commit(vol_va, 0);
    return hr_u32(vol->UnlockBox());
}

/* ============================================================================
 * IDirect3DVertexBuffer9 & IDirect3DIndexBuffer9
 * (16 MiB double-buffered dynamic ring staging + static shadow fallback)
 * ============================================================================ */
uint32_t gta4_dxvk_buf_lock(uint32_t buf_va, uint32_t offset, uint32_t size,
                            uint32_t ppdata_va, uint32_t flags) {
#ifdef GTA4_FOLD8_CE
    fold_batch::resource([&](auto &c) { c.lock(buf_va, !offset && !flags); });
#ifdef GTA4_FOLD_ALPHA
    fold_alpha::session.update([&](auto &a) {
        a.meshes.lock(buf_va, !offset && (!flags || flags == D3DLOCK_NOSYSLOCK));
    });
#endif
#endif
    if (!ppdata_va) return hr_u32(D3DERR_INVALIDCALL);

    /* Fast dynamic VB/IB ring-staging path on main render thread */
    if (ObjSlot *s = lookup_slot(buf_va)) {
        uint32_t slot_idx = static_cast<uint32_t>(s - g_obj_slots);
        std::unique_lock<std::recursive_mutex> stripe(g_slot_stripes[slot_idx & (kSlotStripes - 1u)]);
        const auto tag = s->tag.load(std::memory_order_relaxed);
        if (!tag || s->va.load(std::memory_order_relaxed) != buf_va || g_dyn_states[slot_idx].flushing)
            return hr_u32(D3DERR_INVALIDCALL);
        const uint32_t mode = flags & (D3DLOCK_NOOVERWRITE | D3DLOCK_DISCARD);
        if (__builtin_expect((s->usage & D3DUSAGE_DYNAMIC) != 0u &&
                             (mode == D3DLOCK_DISCARD || mode == D3DLOCK_NOOVERWRITE) &&
                             !(flags & D3DLOCK_READONLY) &&
                             s->buf_locked == 0u &&
                             is_render_thread() &&
                             (g_dyn_queued[slot_idx] || g_dirty_dyn_count < kDynDirtySlotCap) &&
                             s->length_bytes > 0u, 1)) {
            DynBufState &ds = g_dyn_states[slot_idx];
            if (!ds.deferred_locked) {
                uint32_t lock_bytes = size;
                if (lock_bytes == 0u) {
                    lock_bytes = (offset < s->length_bytes) ? (s->length_bytes - offset) : s->length_bytes;
                }
                if (lock_bytes == 0u) lock_bytes = 64u;
                if (static_cast<uint64_t>(offset) + static_cast<uint64_t>(lock_bytes) <= s->length_bytes) {
                    if (ds.span_count >= kDynMaxSpansPerBuf && mode != D3DLOCK_DISCARD) {
                        stripe.unlock();
                        const HRESULT hr = flush_dyn_slot_spans(slot_idx);
                        if (FAILED(hr)) return hr_u32(hr);
                        stripe.lock();
                        if (s->tag.load(std::memory_order_relaxed) != tag || ds.flushing ||
                            ds.deferred_locked || ds.span_count >= kDynMaxSpansPerBuf)
                            return hr_u32(D3DERR_INVALIDCALL);
                    }
                    uint32_t sva = dyn_arena_alloc(lock_bytes);
                    if (sva != 0u) {
                        // Reserve space before exposing the staging address. A
                        // failed transfer must always have a queue entry.
                        if (!g_dyn_queued[slot_idx]) {
                            g_dyn_queued[slot_idx] = true;
                            g_dirty_dyn_slots[g_dirty_dyn_count++] = slot_idx;
                        }
                        ds.deferred_locked = 1u;
                        ds.cur_offset      = offset;
                        ds.cur_size        = lock_bytes;
                        ds.cur_staging_va  = sva;
                        ds.cur_flags       = flags;
                        g_stat_dyn_deferred.fetch_add(1ull, std::memory_order_relaxed);
                        g_stat_dyn_bytes.fetch_add(lock_bytes, std::memory_order_relaxed);
                        wr32(ppdata_va, sva);
                        return hr_u32(D3D_OK);
                    }
#ifdef GTA4_FOLD8_CE
                    g_fold_dx.fallback.fetch_add(1, std::memory_order_relaxed);
#endif
                }
            }
        }
    }

    /* Standard striped-locked path (static buffers, readonly, background thread, or arena full) */
    DxvkDeviceLockGuard dev_lock;
    if (ObjSlot *s = lookup_slot(buf_va)) {
        uint32_t slot_idx = static_cast<uint32_t>(s - g_obj_slots);
        const HRESULT pending = flush_dyn_slot_spans(slot_idx);
        if (FAILED(pending)) return hr_u32(pending);
        std::lock_guard<std::recursive_mutex> slk(g_slot_stripes[slot_idx & (kSlotStripes - 1u)]);
        uint32_t cur_gtag = __atomic_load_n(
            reinterpret_cast<const uint32_t *>(GTA4_PTR(buf_va + 0x18u)),
            __ATOMIC_ACQUIRE);
        if (__builtin_expect(cur_gtag != 0u &&
                             s->tag.load(std::memory_order_acquire) == cur_gtag &&
                             s->va.load(std::memory_order_relaxed) == buf_va, 1)) {
            IUnknown *u = s->ptr.load(std::memory_order_relaxed);
            if (!u) return hr_u32(D3DERR_INVALIDCALL);

            void *real_ptr = nullptr;
            HRESULT hr = D3DERR_INVALIDCALL;
            uint32_t total_len = s->length_bytes;
            uint32_t usage     = s->usage;

            if (s->kind == GTA4_D3D9_KIND_VBUFFER) {
                IDirect3DVertexBuffer9 *vb = static_cast<IDirect3DVertexBuffer9 *>(u);
                if (__builtin_expect(total_len == 0u, 0)) {
                    D3DVERTEXBUFFER_DESC d{};
                    if (SUCCEEDED(vb->GetDesc(&d))) {
                        total_len = d.Size;
                        usage     = d.Usage;
                        s->length_bytes = total_len;
                        s->usage        = usage;
                    }
                }
                hr = vb->Lock(offset, size, &real_ptr, flags);
            } else if (s->kind == GTA4_D3D9_KIND_IBUFFER) {
                IDirect3DIndexBuffer9 *ib = static_cast<IDirect3DIndexBuffer9 *>(u);
                if (__builtin_expect(total_len == 0u, 0)) {
                    D3DINDEXBUFFER_DESC d{};
                    if (SUCCEEDED(ib->GetDesc(&d))) {
                        total_len = d.Size;
                        usage     = d.Usage;
                        s->length_bytes = total_len;
                        s->usage        = usage;
                    }
                }
                hr = ib->Lock(offset, size, &real_ptr, flags);
            } else {
                return hr_u32(D3DERR_INVALIDCALL);
            }

            if (FAILED(hr)) return hr_u32(hr);

            uint32_t lock_bytes = size;
            if (lock_bytes == 0u) {
                lock_bytes = (offset < total_len) ? (total_len - offset) : total_len;
            }
            if (lock_bytes == 0u) lock_bytes = 64u;

            uint64_t end64 = static_cast<uint64_t>(offset) + static_cast<uint64_t>(lock_bytes);
            if (__builtin_expect(end64 > 256ULL * 1024ULL * 1024ULL, 0)) {
                if (s->kind == GTA4_D3D9_KIND_VBUFFER) static_cast<IDirect3DVertexBuffer9 *>(u)->Unlock();
                else static_cast<IDirect3DIndexBuffer9 *>(u)->Unlock();
                return hr_u32(D3DERR_INVALIDCALL);
            }
            uint32_t needed_cap = std::max(total_len, static_cast<uint32_t>(end64));
            if (needed_cap == 0u) needed_cap = 64u;

            const bool need_readback =
                (real_ptr != nullptr &&
                 s->buf_ever_unlocked != 0u &&
                 !(flags & (D3DLOCK_DISCARD | D3DLOCK_NOOVERWRITE)) &&
                 !(usage & D3DUSAGE_WRITEONLY));

            if (__builtin_expect(s->buf_locked != 0u, 0)) {
                uint32_t extra_sva = gta4_heap_alloc(lock_bytes, 1);
                if (!extra_sva) {
                    if (s->kind == GTA4_D3D9_KIND_VBUFFER) static_cast<IDirect3DVertexBuffer9 *>(u)->Unlock();
                    else static_cast<IDirect3DIndexBuffer9 *>(u)->Unlock();
                    return hr_u32(E_OUTOFMEMORY);
                }
                if (need_readback) {
                    std::memcpy(GTA4_PTR(extra_sva), real_ptr, lock_bytes);
                }
                {
                    std::lock_guard<std::mutex> elk(g_extra_locks_mtx);
                    g_extra_buf_locks[buf_va].push_back(ExtraBufLock{
                        real_ptr, extra_sva, extra_sva, lock_bytes, flags
                    });
                    g_extra_buf_lock_count.fetch_add(1u, std::memory_order_relaxed);
                }
                wr32(ppdata_va, extra_sva);
                return hr_u32(D3D_OK);
            }

            if (__builtin_expect(s->buf_shadow_va == 0u || s->buf_shadow_cap < needed_cap, 0)) {
                uint32_t new_va = gta4_heap_alloc(needed_cap, 1);
                if (!new_va) {
                    if (s->kind == GTA4_D3D9_KIND_VBUFFER) static_cast<IDirect3DVertexBuffer9 *>(u)->Unlock();
                    else static_cast<IDirect3DIndexBuffer9 *>(u)->Unlock();
                    return hr_u32(E_OUTOFMEMORY);
                }
                if (s->buf_shadow_va != 0u) {
                    if (s->buf_ever_unlocked) {
                        std::memcpy(GTA4_PTR(new_va), GTA4_PTR(s->buf_shadow_va), s->buf_shadow_cap);
                    }
                    gta4_heap_free(s->buf_shadow_va);
                }
                s->buf_shadow_va  = new_va;
                s->buf_shadow_cap = needed_cap;
            }

            uint32_t lock_va = s->buf_shadow_va + offset;
            s->buf_real_ptr    = real_ptr;
            s->buf_lock_va     = lock_va;
            s->buf_linear_size = lock_bytes;
            s->buf_locked      = (flags & D3DLOCK_READONLY) ? 2u : 1u;

            if (__builtin_expect(need_readback, 0)) {
                std::memcpy(GTA4_PTR(lock_va), real_ptr, lock_bytes);
            }

            wr32(ppdata_va, lock_va);
            return hr_u32(D3D_OK);
        }
    }

    ObjEntry e;
    if (!lookup_entry(buf_va, &e) || !e.ptr) return hr_u32(D3DERR_INVALIDCALL);

    void *real_ptr = nullptr;
    HRESULT hr = D3DERR_INVALIDCALL;
    uint32_t total_len = e.length_bytes;

    if (e.kind == GTA4_D3D9_KIND_VBUFFER) {
        IDirect3DVertexBuffer9 *vb = static_cast<IDirect3DVertexBuffer9 *>(e.ptr);
        if (total_len == 0) {
            D3DVERTEXBUFFER_DESC d{};
            if (SUCCEEDED(vb->GetDesc(&d))) {
                total_len = d.Size;
                e.usage = d.Usage;
            }
        }
        hr = vb->Lock(offset, size, &real_ptr, flags);
    } else if (e.kind == GTA4_D3D9_KIND_IBUFFER) {
        IDirect3DIndexBuffer9 *ib = static_cast<IDirect3DIndexBuffer9 *>(e.ptr);
        if (total_len == 0) {
            D3DINDEXBUFFER_DESC d{};
            if (SUCCEEDED(ib->GetDesc(&d))) {
                total_len = d.Size;
                e.usage = d.Usage;
            }
        }
        hr = ib->Lock(offset, size, &real_ptr, flags);
    } else {
        return hr_u32(D3DERR_INVALIDCALL);
    }

    if (FAILED(hr)) return hr_u32(hr);

    uint32_t lock_bytes = size;
    if (lock_bytes == 0) {
        lock_bytes = (offset < total_len) ? (total_len - offset) : total_len;
    }
    if (lock_bytes == 0) lock_bytes = 64u;

    uint32_t sva = 0;
    bool ever_unlocked = false;
    {
        std::lock_guard<std::recursive_mutex> lk(g_mtx);
        LockShadow &ls = get_or_create_shadow_locked(buf_va, 0);
        sva = ensure_shadow_buf(ls, lock_bytes);
        if (!sva) {
            if (e.kind == GTA4_D3D9_KIND_VBUFFER) static_cast<IDirect3DVertexBuffer9 *>(e.ptr)->Unlock();
            else static_cast<IDirect3DIndexBuffer9 *>(e.ptr)->Unlock();
            return hr_u32(E_OUTOFMEMORY);
        }

        ls.real_ptr = real_ptr;
        ls.linear_size = lock_bytes;
        ls.flags = flags;
        ls.locked = true;
        ever_unlocked = ls.ever_unlocked;
    }

    if (real_ptr && ever_unlocked &&
        !(flags & (D3DLOCK_DISCARD | D3DLOCK_NOOVERWRITE)) &&
        !(e.usage & D3DUSAGE_WRITEONLY)) {
        std::memcpy(GTA4_PTR(sva), real_ptr, lock_bytes);
    }

    wr32(ppdata_va, sva);
    return hr_u32(D3D_OK);
}

uint32_t gta4_dxvk_buf_unlock(uint32_t buf_va) {
    /* Fast dynamic ring-staging unlock */
    if (ObjSlot *s = lookup_slot(buf_va)) {
        uint32_t slot_idx = static_cast<uint32_t>(s - g_obj_slots);
        std::lock_guard<std::recursive_mutex> stripe(g_slot_stripes[slot_idx & (kSlotStripes - 1u)]);
        if (s->va.load(std::memory_order_relaxed) != buf_va) return hr_u32(D3DERR_INVALIDCALL);
        DynBufState &ds = g_dyn_states[slot_idx];
        if (ds.flushing) return hr_u32(D3DERR_INVALIDCALL);
        if (__builtin_expect(ds.deferred_locked != 0u, 1)) {
#ifdef GTA4_FOLD8_CE
            g_fold_dx.queued(ds);
#endif
            ds.deferred_locked = 0u;
            if (ds.cur_flags & D3DLOCK_DISCARD) {
                /* DISCARD supersedes all previously queued dirty writes in this buffer */
                ds.span_count = 0u;
            }
            ds.spans[ds.span_count++] = DynSpan{
                ds.cur_offset, ds.cur_size, ds.cur_staging_va, ds.cur_flags
            };
            return hr_u32(D3D_OK);
        }
    }

    DxvkDeviceLockGuard dev_lock;
    if (ObjSlot *s = lookup_slot(buf_va)) {
        uint32_t slot_idx = static_cast<uint32_t>(s - g_obj_slots);
        std::lock_guard<std::recursive_mutex> slk(g_slot_stripes[slot_idx & (kSlotStripes - 1u)]);
        uint32_t cur_gtag = __atomic_load_n(
            reinterpret_cast<const uint32_t *>(GTA4_PTR(buf_va + 0x18u)),
            __ATOMIC_ACQUIRE);
        if (__builtin_expect(cur_gtag != 0u &&
                             s->tag.load(std::memory_order_acquire) == cur_gtag &&
                             s->va.load(std::memory_order_relaxed) == buf_va, 1)) {
            IUnknown *u = s->ptr.load(std::memory_order_relaxed);
            if (!u) return hr_u32(D3D_OK);

            bool popped_extra = false;
            ExtraBufLock el{};
            if (__builtin_expect(g_extra_buf_lock_count.load(std::memory_order_acquire) != 0u, 0)) {
                std::lock_guard<std::mutex> elk(g_extra_locks_mtx);
                auto eit = g_extra_buf_locks.find(buf_va);
                if (eit != g_extra_buf_locks.end() && !eit->second.empty()) {
                    el = eit->second.back();
                    eit->second.pop_back();
                    if (eit->second.empty()) g_extra_buf_locks.erase(eit);
                    g_extra_buf_lock_count.fetch_sub(1u, std::memory_order_relaxed);
                    popped_extra = true;
                }
            }
            if (__builtin_expect(popped_extra, 0)) {
                if (!(el.flags & D3DLOCK_READONLY) && el.real_ptr && el.lock_va && el.linear_size > 0u) {
                    std::memcpy(el.real_ptr, GTA4_PTR(el.lock_va), el.linear_size);
                    s->buf_ever_unlocked = 1u;
                }
                if (el.shadow_va) gta4_heap_free(el.shadow_va);
            } else if (s->buf_locked != 0u) {
                if (s->buf_locked == 1u && s->buf_real_ptr && s->buf_lock_va && s->buf_linear_size > 0u) {
                    std::memcpy(s->buf_real_ptr, GTA4_PTR(s->buf_lock_va), s->buf_linear_size);
#ifdef GTA4_FOLD8_CE
                    fold_batch::resource([&](auto &c) {
                        c.upload(buf_va, GTA4_PTR(s->buf_lock_va), s->buf_linear_size);
                    });
#ifdef GTA4_FOLD_ALPHA
                    fold_alpha::session.update([&](auto &a) {
                        a.meshes.upload(buf_va, GTA4_PTR(s->buf_lock_va), s->buf_linear_size);
                    });
#endif
#endif
                    s->buf_ever_unlocked = 1u;
                }
                s->buf_locked   = 0u;
                s->buf_real_ptr = nullptr;
            }
            if (s->kind == GTA4_D3D9_KIND_VBUFFER) {
                return hr_u32(static_cast<IDirect3DVertexBuffer9 *>(u)->Unlock());
            } else if (s->kind == GTA4_D3D9_KIND_IBUFFER) {
                return hr_u32(static_cast<IDirect3DIndexBuffer9 *>(u)->Unlock());
            }
            return hr_u32(D3D_OK);
        }
    }

    ObjEntry e;
    if (!lookup_entry(buf_va, &e) || !e.ptr) return hr_u32(D3D_OK);

    void    *real_ptr = nullptr;
    uint32_t shadow_va = 0;
    uint32_t linear_size = 0;
    {
        std::lock_guard<std::recursive_mutex> lk(g_mtx);
        auto it = g_shadows.find(make_lock_key(buf_va, 0));
        if (it != g_shadows.end() && it->second.locked) {
            LockShadow &ls = it->second;
            if (!(ls.flags & D3DLOCK_READONLY) && ls.real_ptr && ls.shadow_va && ls.linear_size > 0) {
                real_ptr    = ls.real_ptr;
                shadow_va   = ls.shadow_va;
                linear_size = ls.linear_size;
                ls.ever_unlocked = true;
            }
            ls.locked = false;
            ls.real_ptr = nullptr;
        }
    }

    if (linear_size > 0) {
        std::memcpy(real_ptr, GTA4_PTR(shadow_va), linear_size);
    }

    if (e.kind == GTA4_D3D9_KIND_VBUFFER) {
        return hr_u32(static_cast<IDirect3DVertexBuffer9 *>(e.ptr)->Unlock());
    } else if (e.kind == GTA4_D3D9_KIND_IBUFFER) {
        return hr_u32(static_cast<IDirect3DIndexBuffer9 *>(e.ptr)->Unlock());
    }
    return hr_u32(D3D_OK);
}

uint32_t gta4_dxvk_buf_get_desc(uint32_t buf_va, uint32_t desc_va) {
    ObjEntry e;
    if (!lookup_entry(buf_va, &e) || !e.ptr || !desc_va) return hr_u32(D3DERR_INVALIDCALL);
    if (e.kind == GTA4_D3D9_KIND_VBUFFER) {
        D3DVERTEXBUFFER_DESC d{};
        HRESULT hr = static_cast<IDirect3DVertexBuffer9 *>(e.ptr)->GetDesc(&d);
        if (SUCCEEDED(hr)) std::memcpy(GTA4_PTR(desc_va), &d, sizeof(d));
        return hr_u32(hr);
    } else if (e.kind == GTA4_D3D9_KIND_IBUFFER) {
        D3DINDEXBUFFER_DESC d{};
        HRESULT hr = static_cast<IDirect3DIndexBuffer9 *>(e.ptr)->GetDesc(&d);
        if (SUCCEEDED(hr)) std::memcpy(GTA4_PTR(desc_va), &d, sizeof(d));
        return hr_u32(hr);
    }
    return hr_u32(D3DERR_INVALIDCALL);
}

/* ============================================================================
 * IDirect3DStateBlock9 & IDirect3DQuery9
 * ============================================================================ */
uint32_t gta4_dxvk_sb_capture(uint32_t sb_va) {
    IDirect3DStateBlock9 *sb = lookup_as<IDirect3DStateBlock9>(sb_va);
    return sb ? hr_u32(sb->Capture()) : hr_u32(D3D_OK);
}

uint32_t gta4_dxvk_sb_apply(uint32_t sb_va) {
    IDirect3DStateBlock9 *sb = lookup_as<IDirect3DStateBlock9>(sb_va);
    return sb ? hr_u32(sb->Apply()) : hr_u32(D3D_OK);
}

uint32_t gta4_dxvk_query_issue(uint32_t q_va, uint32_t flags) {
    ObjSlot *s = lookup_slot(q_va);
    if (s && s->format == 8u) {
        return hr_u32(D3D_OK);
    }
    IDirect3DQuery9 *q = lookup_as<IDirect3DQuery9>(q_va);
    if (!q) return hr_u32(D3D_OK);
    if (s && s->format == 9u) {
        s->length_bytes = 0u;
        s->height = 0u;
    }
    const HRESULT hr = q->Issue(flags);
#ifdef GTA4_FOLD8_CE
    if (SUCCEEDED(hr)) fold_batch::gpu.query(q_va, flags);
#endif
    return hr_u32(hr);
}

uint32_t gta4_dxvk_query_get_data(uint32_t q_va, uint32_t data_va, uint32_t size, uint32_t flags) {
    ObjSlot *s = lookup_slot(q_va);
    void *dst = (data_va && size) ? GTA4_PTR(data_va) : nullptr;
    if (s && s->format == 8u) {
        if (dst) {
            if (size >= 4u) {
                *reinterpret_cast<uint32_t *>(dst) = 1u;
            } else {
                std::memset(dst, 1, size);
            }
        }
        return hr_u32(S_OK);
    }
    IDirect3DQuery9 *q = lookup_as<IDirect3DQuery9>(q_va);
    if (!q) return hr_u32(S_OK);
    uint32_t eff_flags = flags;
    if (s && s->format == 9u) {
        eff_flags = flags & ~1u;
    }
    HRESULT hr = q->GetData(dst, size, eff_flags);
    if (s && s->format == 9u) {
        if (hr == S_OK) {
            s->length_bytes = 0u;
            if (dst && size >= 4u) {
                s->width = *reinterpret_cast<const uint32_t *>(dst);
            }
        } else if (hr == S_FALSE) {
            uint32_t cur_f = g_dxvk_frame_seq.load(std::memory_order_relaxed);
            if (s->height != cur_f) {
                s->height = cur_f;
                s->length_bytes = 1u;
            } else {
                ++s->length_bytes;
            }
            if (s->length_bytes > 8u) {
                if (dst) {
                    if (size >= 4u) {
                        *reinterpret_cast<uint32_t *>(dst) = s->width;
                    } else {
                        std::memset(dst, s->width ? 1 : 0, size);
                    }
                }
                hr = S_OK;
            }
        }
    }
    return hr_u32(hr);
}

const gta4_d3d9_backend_ops_t g_gta4_dxvk_backend_ops = {
    "dxvk",
    GTA4_BACKEND_DXVK,
    gta4_dxvk_is_active,
    gta4_dxvk_shutdown,
    gta4_dxvk_wait_idle_for_surface_loss,
    gta4_dxvk_notify_surface_changed,
    gta4_dxvk_get_surface_generation,
    gta4_dxvk_hot_recreate_swapchain,
    gta4_dxvk_set_dump_frame,
    gta4_dxvk_add_dump_frame,
    gta4_dxvk_flush_dynamic_buffers,
    gta4_dxvk_get_dyn_staging_stats,
    FOLD8_OP(Ordinary, addref),
    FOLD8_OP(Ordinary, release),
    FOLD8_OP(Ordinary, get_resource_type),
    FOLD8_OP(Resource, res_get_device),
    FOLD8_OP(Ordinary, direct3d_create9),
    FOLD8_OP(Ordinary, direct3d_create9_ex),
    FOLD8_OP(Ordinary, d3d9_get_adapter_count),
    FOLD8_OP(Ordinary, d3d9_get_adapter_identifier),
    FOLD8_OP(Ordinary, d3d9_get_adapter_mode_count),
    FOLD8_OP(Ordinary, d3d9_enum_adapter_modes),
    FOLD8_OP(Ordinary, d3d9_get_adapter_display_mode),
    FOLD8_OP(Ordinary, d3d9_check_device_type),
    FOLD8_OP(Ordinary, d3d9_check_device_format),
    FOLD8_OP(Ordinary, d3d9_check_device_multisample_type),
    FOLD8_OP(Ordinary, d3d9_check_depth_stencil_match),
    FOLD8_OP(Ordinary, d3d9_check_device_format_conversion),
    FOLD8_OP(Ordinary, d3d9_get_device_caps),
    FOLD8_OP(Resource, d3d9_create_device),
    FOLD8_OP(Resource, d3d9_create_device_ex),
    FOLD8_OP(Resource, dev_create_additional_swap_chain),
    FOLD8_OP(Resource, dev_get_swap_chain),
    FOLD8_OP(Ordinary, dev_get_number_of_swap_chains),
    FOLD8_OP(Ordinary, sc_present),
    FOLD8_OP(Ordinary, sc_get_front_buffer_data),
    FOLD8_OP(Resource, sc_get_back_buffer),
    FOLD8_OP(Ordinary, sc_get_raster_status),
    FOLD8_OP(Ordinary, sc_get_display_mode),
    FOLD8_OP(Resource, sc_get_device),
    FOLD8_OP(Ordinary, sc_get_present_parameters),
    FOLD8_OP(Ordinary, dev_test_cooperative_level),
    FOLD8_OP(Ordinary, dev_get_available_texture_mem),
    FOLD8_OP(Ordinary, dev_evict_managed_resources),
    FOLD8_OP(Resource, dev_get_direct3d),
    FOLD8_OP(Ordinary, dev_get_device_caps),
    FOLD8_OP(Ordinary, dev_get_display_mode),
    FOLD8_OP(Ordinary, dev_get_creation_parameters),
    FOLD8_OP(Ordinary, dev_reset),
    FOLD8_OP(Ordinary, dev_present),
    FOLD8_OP(Resource, dev_get_back_buffer),
    FOLD8_OP(Ordinary, dev_set_gamma_ramp),
    FOLD8_OP(Ordinary, dev_get_gamma_ramp),
    FOLD8_TRACK(texture, FOLD8_OP(Resource, dev_create_texture)),
    FOLD8_TRACK(texture, FOLD8_OP(Resource, dev_create_volume_texture)),
    FOLD8_TRACK(texture, FOLD8_OP(Resource, dev_create_cube_texture)),
    FOLD8_OP(Resource, dev_create_vertex_buffer),
    FOLD8_OP(Resource, dev_create_index_buffer),
    FOLD8_OP(Resource, dev_create_render_target),
    FOLD8_TRACK(depth, FOLD8_OP(Resource, dev_create_depth_stencil_surface)),
    FOLD8_OP(Resource, dev_create_offscreen_plain_surface),
    FOLD8_OP(Resource, dev_create_vertex_declaration),
    FOLD8_OP(Resource, dev_create_vertex_shader),
    FOLD8_OP(Resource, dev_create_pixel_shader),
    FOLD8_OP(Resource, dev_create_state_block),
    FOLD8_OP(Resource, dev_create_query),
    FOLD8_OP(Ordinary, dev_update_surface),
    FOLD8_OP(Ordinary, dev_update_texture),
    FOLD8_OP(Ordinary, dev_get_render_target_data),
    FOLD8_OP(Ordinary, dev_stretch_rect),
    FOLD8_OP(Ordinary, dev_color_fill),
    FOLD8_TRACK(set_rt, FOLD8_OP(Bind2, dev_set_render_target)),
    FOLD8_OP(Resource, dev_get_render_target),
    FOLD8_TRACK(depth, FOLD8_OP(Bind1, dev_set_depth_stencil_surface)),
    FOLD8_OP(Resource, dev_get_depth_stencil_surface),
    FOLD8_OP(Ordinary, dev_begin_scene),
    FOLD8_OP(Ordinary, dev_end_scene),
    FOLD8_TRACK(clear, FOLD8_OP(Ordinary, dev_clear)),
    FOLD8_OP(Ordinary, dev_set_transform),
    FOLD8_OP(Ordinary, dev_get_transform),
    FOLD8_OP(Ordinary, dev_set_transform_host),
    FOLD8_OP(Ordinary, dev_get_transform_host),
    FOLD8_OP(Ordinary, dev_set_viewport),
    FOLD8_OP(Ordinary, dev_get_viewport),
    FOLD8_RECT(true, dev_set_viewport_host),
    FOLD8_OP(Ordinary, dev_get_viewport_host),
    FOLD8_OP(Ordinary, dev_set_scissor_rect),
    FOLD8_OP(Ordinary, dev_get_scissor_rect),
    FOLD8_RECT(false, dev_set_scissor_rect_host),
    FOLD8_OP(Ordinary, dev_get_scissor_rect_host),
    FOLD8_OP(Ordinary, dev_set_clip_plane),
    FOLD8_OP(Ordinary, dev_get_clip_plane),
    FOLD8_OP(Ordinary, dev_set_clip_plane_host),
    FOLD8_OP(Ordinary, dev_get_clip_plane_host),
    FOLD8_TRACK(set_rs, FOLD8_OP(Ordinary, dev_set_render_state)),
    FOLD8_OP(Ordinary, dev_get_render_state),
    FOLD8_OP(Ordinary, dev_begin_state_block),
    FOLD8_OP(Resource, dev_end_state_block),
    FOLD8_OP(Resource, dev_get_texture),
    FOLD8_TRACK(set_texture, FOLD8_OP(Bind2, dev_set_texture)),
    FOLD8_OP(Ordinary, dev_get_texture_stage_state),
    FOLD8_OP(Ordinary, dev_set_texture_stage_state),
    FOLD8_OP(Ordinary, dev_get_sampler_state),
    FOLD8_OP(Ordinary, dev_set_sampler_state),
    FOLD8_OP(Ordinary, dev_validate_device),
    FOLD8_OP(Bind1, dev_set_vertex_declaration),
    FOLD8_OP(Resource, dev_get_vertex_declaration),
    FOLD8_OP(Ordinary, dev_set_fvf),
    FOLD8_OP(Ordinary, dev_get_fvf),
    FOLD8_OP(Bind1, dev_set_vertex_shader),
    FOLD8_OP(Resource, dev_get_vertex_shader),
    FOLD8_OP(Bind1, dev_set_pixel_shader),
    FOLD8_OP(Resource, dev_get_pixel_shader),
    FOLD8_OP(Ordinary, set_shader_const_f),
    FOLD8_OP(Ordinary, set_shader_const_i),
    FOLD8_OP(Ordinary, set_shader_const_b),
    FOLD8_OP(Ordinary, sync_shader_consts),
    FOLD8_OP(Bind2, dev_set_stream_source),
    FOLD8_OP(Resource, dev_get_stream_source),
    FOLD8_OP(Ordinary, dev_set_stream_source_freq),
    FOLD8_OP(Bind1, dev_set_indices),
    FOLD8_OP(Resource, dev_get_indices),
    FOLD8_TRACK(draw, FOLD8_OP(Draw, dev_draw_primitive)),
    FOLD8_TRACK(draw, FOLD8_OP(Draw, dev_draw_indexed_primitive)),
    FOLD8_TRACK(draw, FOLD8_OP(Draw, dev_draw_primitive_up)),
    FOLD8_TRACK(draw, FOLD8_OP(Draw, dev_draw_indexed_primitive_up)),
    FOLD8_OP(Ordinary, surf_get_desc),
    FOLD8_TRACK(lock, FOLD8_OP(Ordinary, surf_lock_rect)),
    FOLD8_TRACK(unlock, FOLD8_OP(Ordinary, surf_unlock_rect)),
    FOLD8_OP(Ordinary, tex_get_level_count),
    FOLD8_OP(Ordinary, tex_set_lod),
    FOLD8_OP(Ordinary, tex_get_lod),
    FOLD8_OP(Ordinary, tex_generate_mip_sublevels),
    FOLD8_OP(Ordinary, tex_get_level_desc),
    FOLD8_OP(Resource, tex_get_surface_level),
    FOLD8_TRACK(lock, FOLD8_OP(Ordinary, tex_lock_rect)),
    FOLD8_TRACK(unlock, FOLD8_OP(Ordinary, tex_unlock_rect)),
    FOLD8_OP(Ordinary, tex_add_dirty_rect),
    FOLD8_OP(Ordinary, tex_upload_bgra_bottom_up),
    FOLD8_OP(Ordinary, tex_upload_bgra_top_down),
    FOLD8_OP(Ordinary, cube_get_level_desc),
    FOLD8_OP(Resource, cube_get_cubemap_surface),
    FOLD8_TRACK(lock, FOLD8_OP(Ordinary, cube_lock_rect)),
    FOLD8_TRACK(unlock, FOLD8_OP(Ordinary, cube_unlock_rect)),
    FOLD8_OP(Ordinary, cube_add_dirty_rect),
    FOLD8_OP(Ordinary, voltex_get_level_desc),
    FOLD8_OP(Resource, voltex_get_volume_level),
    FOLD8_TRACK(lock, FOLD8_OP(Ordinary, voltex_lock_box)),
    FOLD8_TRACK(unlock, FOLD8_OP(Ordinary, voltex_unlock_box)),
    FOLD8_OP(Ordinary, voltex_add_dirty_box),
    FOLD8_OP(Resource, vol_get_device),
    FOLD8_OP(Resource, vol_get_container),
    FOLD8_OP(Ordinary, vol_get_desc),
    FOLD8_TRACK(lock, FOLD8_OP(Ordinary, vol_lock_box)),
    FOLD8_TRACK(unlock, FOLD8_OP(Ordinary, vol_unlock_box)),
    FOLD8_TRACK(lock, FOLD8_OP(Ordinary, buf_lock)),
    FOLD8_TRACK(unlock, FOLD8_OP(Ordinary, buf_unlock)),
    FOLD8_OP(Ordinary, buf_get_desc),
    FOLD8_OP(Ordinary, sb_capture),
    FOLD8_OP(Ordinary, sb_apply),
    FOLD8_OP(Ordinary, query_issue),
    FOLD8_OP(Ordinary, query_get_data),
    nullptr,
    nullptr,
    nullptr
};

} /* extern "C" */

#endif /* GTA4_ENABLE_DXVK_NATIVE || DW8_ENABLE_DXVK_NATIVE */
