#!/usr/bin/env python3
"""
tools/android/apply_dxvk_android_patch.py

Idempotently applies minimal, strictly `#if defined(__ANDROID__)`-guarded
Android runtime compatibility & KGSL coherency hooks to dxvk-native 3.2.0 so
libdxvk_d3d9.so:
  1. Uses libadrenotools/Turnip's vkGetInstanceProcAddr exported by libgta4recomp.so
     (`gta4_android_get_vk_instance_proc_addr`), resolving via RTLD_DEFAULT or
     `dlopen("libgta4recomp.so", RTLD_NOLOAD | RTLD_LAZY)` (required on Android
     Bionic because System.loadLibrary loads .so files with RTLD_LOCAL).
  2. Loads `libSDL2.so` (Android SONAME) instead of `libSDL2-2.0.so.0`.
  3. Returns Android Vulkan WSI instance extensions directly without calling
     SDL_Vulkan_LoadLibrary(nullptr).
  4. Implements Android ANativeWindow-backed WSI surface, window size, and
     monitor display mode queries without requiring SDL_INIT_VIDEO.
  5. Relaxes 8-bit SSBO/int8 requirements on Adreno 740 Turnip (unused by D3D9).
  6. Ignores VK_SUBOPTIMAL_KHR from rotated portrait OLED panels, tracks
     ANativeWindow generation, and bounds vkAcquireNextImageKHR timeouts.
  7. Prefers VK_FORMAT_R8G8B8A8_UNORM over B8G8R8A8_UNORM and forces opaque
     alpha (1.0f) in Present shader output for SurfaceFlinger compositing.
  8. Routes DXVK buffer/staging allocations away from HOST_CACHED BOs into
     uncached Write-Combined HOST_VISIBLE|HOST_COHERENT memory on Android KGSL.

The Android source tree also gets the upstream pipeline handle fix from 1970773e.
"""

import hashlib
from pathlib import Path
import sys


def patch_pipeline_handle(src: Path) -> None:
    """Backport doitsujin/dxvk 1970773e61a605666504394a4c6205d1c801bf33."""
    path = src / "dxvk/dxvk_graphics.h"
    raw = path.read_bytes()
    # A worker may publish fastHandle after getHandle took its snapshot.
    old, new = b"likely(fastHandle)", b"likely(result.handle)"
    # Accept only the pinned 19ed75f header or that same header with this fix.
    original = raw.replace(new, old, 1).replace(b"\r\n", b"\n")
    if hashlib.sha256(original).hexdigest() != "0937da51f307a04c402fc5016a5d5a30fc3a1b6e6c9ea6ff717457dd82904cb0":
        raise RuntimeError(f"Expected DXVK 19ed75f getHandle context in {path}")
    if old in raw:
        path.write_bytes(raw.replace(old, new, 1))
        print(f"[OK] Patched: {path.name}")


def patch_file(path: Path, marker: str, replacements: list[tuple[str, str]]) -> None:
    raw = path.read_bytes()
    eol = "\r\n" if b"\r\n" in raw else "\n"
    text = raw.decode("utf-8").replace("\r\n", "\n")

    if marker in text:
        print(f"[INFO] Already patched ({marker}): {path.name}")
        return

    for old, new in replacements:
        if old not in text:
            raise RuntimeError(f"Expected snippet not found in {path}:\n{old}")
        text = text.replace(old, new, 1)

    path.write_bytes(text.replace("\n", eol).encode("utf-8"))
    print(f"[OK] Patched: {path.name}")


def patch_fold8(src: Path) -> None:
    """Keep the other Android targets on their existing driver policy."""
    guard = 'std::getenv("GTA4_FOLD8_TURNIP")'
    patch_file(src / "vulkan/vulkan_loader.cpp", "Fold8 missing Vulkan hook", [
        ("#include <tuple>", "#include <tuple>\n#include <cstdlib>"),
        ("    static const std::array dllNames = {", f"""#if defined(__ANDROID__)
    if ({guard}) {{
      Logger::err("Fold8 missing Vulkan hook");
      return {{ }};
    }}
#endif
    static const std::array dllNames = {{"""),
    ])
    patch_file(src / "dxvk/dxvk_instance.cpp", "Fold8 requires Mesa Turnip", [
        ('      if (filter.testAdapter(*adapter)) {', """#if defined(__ANDROID__)
      if (env::getEnvVar("GTA4_FOLD8_TURNIP") == "1" &&
          adapter->info().driverId != VK_DRIVER_ID_MESA_TURNIP) {
        Logger::err("Fold8 requires Mesa Turnip");
        continue;
      }
#endif
      if (filter.testAdapter(*adapter)) {"""),
    ])
    patch_file(src / "d3d9/d3d9_device.cpp", "Fold8 texture budget", [
        ("#include <cfloat>", "#include <cfloat>\n#include <cstdlib>"),
        ("    return UINT(memory) & range;", f"""#if defined(__ANDROID__)
    // Fold8 texture budget. The driver reports usage including resources
    // already tracked by D3D9. Clamp the two estimates, never subtract twice.
    static const bool fold8 = {guard} != nullptr;
    if (fold8 && m_dxvkDevice->features().extMemoryBudget) {{
      const auto heaps = m_dxvkDevice->adapter()->getMemoryHeapInfo();
      VkDeviceSize largest = 0, remaining = 0;
      for (uint32_t i = 0; i < heaps.heapCount; ++i) {{
        const auto& h = heaps.heaps[i];
        if (!(h.heapFlags & VK_MEMORY_HEAP_DEVICE_LOCAL_BIT) || h.heapSize <= largest)
          continue;
        largest = h.heapSize;
        const auto budget = std::min(h.memoryBudget, h.heapSize);
        remaining = budget - std::min(budget, h.memoryAllocated);
      }}
      if (largest)
        memory = int64_t(std::min<VkDeviceSize>(VkDeviceSize(memory), remaining));
      static const bool logged = (Logger::info(str::format("Fold8 texture budget (MiB): ",
        remaining >> 20, ", D3D9: ", memory >> 20)), true);
      (void)logged;
    }} else if (fold8) {{
      static const bool warned = (Logger::warn("Fold8 texture budget unavailable"), true);
      (void)warned;
    }}
#endif
    return UINT(memory) & range;"""),
    ])
    monitor = src / "wsi/sdl2/wsi_monitor_sdl2.cpp"
    dims = "  static void gta4GetAndroidDisplayDims(uint32_t* outW, uint32_t* outH) {"
    mode = "    pMode->refreshRate  = WsiRational{ 60000, 1000 };"
    patch_file(monitor, "gta4AndroidRefreshMilliHz", [
        (dims, """  static uint32_t gta4AndroidRefreshMilliHz() {
    using Rate = uint32_t(*)();
    static auto rate = [] {
      auto h = dlopen("libgta4recomp.so", RTLD_NOLOAD | RTLD_LAZY);
      return reinterpret_cast<Rate>(dlsym(h ? h : RTLD_DEFAULT, "gta4_android_get_refresh_millihz"));
    }();
    const uint32_t value = rate ? rate() : 0u;
    return value ? value : 60000u;
  }

""" + dims),
        *[(mode, mode.replace("60000", "gta4AndroidRefreshMilliHz()"))] * 3,
    ])
    patch_file(src / "dxvk/dxvk_presenter.cpp", "Fold8 Android refresh", [
        ("    if (info.isVariableRefresh) {\n      // Note that VRR", """#if defined(__ANDROID__)
    // Fold8 Android refresh is authoritative for a fixed-rate display when
    // Vulkan reports a different period. Leave variable timing untouched.
    using Rate = uint32_t(*)();
    static auto rate = reinterpret_cast<Rate>(gta4PresenterSym("gta4_android_get_refresh_millihz"));
    const uint32_t mhz = rate ? rate() : 0u;
    if (mhz && !info.isVariableRefresh) {
      const uint64_t ns = 1000000000000ull / mhz;
      if (info.refreshIntervalNs < ns - ns / 100 || info.refreshIntervalNs > ns + ns / 100) {
        Logger::info(str::format("Fold8 Android refresh (mHz): ", mhz,
          ", Vulkan interval (ns): ", info.refreshIntervalNs));
        info.refreshIntervalNs = ns;
      }
    }
#endif
    if (info.isVariableRefresh) {
      // Note that VRR"""),
    ])


def patch_fold8_clock(src: Path) -> None:
    presenter = src / "dxvk/dxvk_presenter.cpp"
    previous = presenter.read_text()
    if "Fold8 display clock" in previous and "Fold8 display clock v2" not in previous:
        raise RuntimeError("Rebuild from clean DXVK sources to replace an older Fold8 clock")
    target = src / "dxvk/fold8_clock.h"
    data = Path(__file__).with_name(target.name).read_bytes()
    if not target.is_file() or target.read_bytes() != data:
        target.write_bytes(data)
    patch_file(src / "dxvk/dxvk_presenter.h", "m_foldClock", [
        ("#include <functional>", """#include <functional>
#if defined(__ANDROID__)
#include "fold8_clock.h"
#endif"""),
        ("    PresenterTimingInfo                     m_timingMode = { };", """    PresenterTimingInfo                     m_timingMode = { };
#if defined(__ANDROID__)
    FoldPresentClock                        m_foldClock;
#endif"""),
    ])
    patch_file(presenter, "Fold8 display clock v2", [
        ("#include <algorithm>", "#include <algorithm>\n#include <cstdlib>"),
        ("    m_timingMode.reference = PresenterTimingFeedback();", """    m_timingMode.reference = PresenterTimingFeedback();
#if defined(__ANDROID__)
    m_foldClock.resetPhase(); // Fold8 display clock v2
#endif"""),
        ("    m_timingMode = PresenterTimingInfo();", """    m_timingMode = PresenterTimingInfo();
#if defined(__ANDROID__)
    m_foldClock = { };
#endif"""),
        ("    // Calibrate all known time domains at once", """#if defined(__ANDROID__)
    const auto foldNow = uint64_t(dxvk::high_resolution_clock::get_counter());
    if (m_foldClock.retryAfter > foldNow)
      return false;
#endif

    // Calibrate all known time domains at once"""),
        ("      m_timingDomains->lastCalibration = dxvk::high_resolution_clock::time_point();", """#if defined(__ANDROID__)
      if (std::getenv("GTA4_FOLD8_TURNIP")) {
        if (!m_foldClock.retryAfter)
          Logger::warn(str::format("Fold8 display clock: calibration failed ", int(status)));
        m_foldClock.retryAfter = foldNow + 1000000000ull;
      }
#endif
      m_timingDomains->lastCalibration = dxvk::high_resolution_clock::time_point();"""),
        ("    // Remember when we last calibrated everything", """#if defined(__ANDROID__)
    m_foldClock.retryAfter = 0;
#endif
    // Remember when we last calibrated everything"""),
        ("""      updateTimingDomains();

      if (!recalibrateTimeDomains())
        return commitTimingFeedback(feedback, true);""", """#if defined(__ANDROID__)
      // The old report and retry timer belong to the previous clock domain.
      if (std::getenv("GTA4_FOLD8_TURNIP")) {
        m_foldClock = { };
        m_timingMode.lastReport = { };
        m_timingDomains.reset();
      }
#endif
      updateTimingDomains();

      if (!recalibrateTimeDomains()) {
#if defined(__ANDROID__)
        if (std::getenv("GTA4_FOLD8_TURNIP"))
          updateTimingMode();
#endif
        return commitTimingFeedback(feedback, true);
      }"""),
        ("      if (!m_timingMode.reference.frameId || updateReference)", """#if defined(__ANDROID__)
      // Take the first complete, calibrated report after a transient fault.
      if (feedback.presentTimeLocal && !m_timingMode.reference.presentTimeLocal &&
          std::getenv("GTA4_FOLD8_TURNIP"))
        updateReference = true;
#endif
      if (!m_timingMode.reference.frameId || updateReference)"""),
        ("""          timingInfo.targetTime = frameTargetTime.presentTimeLocal;
          timingInfo.targetTimeDomainPresentStage = m_timingMode.presentStage;

          if (m_timingDisplayInfo && !m_timingDisplayInfo->isVariableRefresh)""", """          timingInfo.targetTime = frameTargetTime.presentTimeLocal;
#if defined(__ANDROID__)
          if (std::getenv("GTA4_FOLD8_TURNIP")) {
            // A valid host limiter reference can have local time zero. Adding
            // the frame delta to it would submit deadlines near boot time.
            const auto& last = m_timingMode.lastReport;
            const auto now = uint64_t(dxvk::high_resolution_clock::get_counter());
            if (!m_timingMode.reference.presentTimeLocal) {
              const bool started = !m_foldClock.id;
              timingInfo.targetTime = m_foldClock.deadline(frameId, now, m_timingMode.frameIntervalNs,
                m_timingMode.timeDomainId, last.frameId, last.presentTimeLocal);
              if (started && timingInfo.targetTime)
                Logger::info(str::format("Fold8 display clock: local fallback at frame ", frameId));
            } else {
              m_foldClock.resetPhase();
              if (frameTargetTime.presentTimeHost <= now) {
                // Pause without a surface change. Resume from fresh feedback.
                m_timingMode.reference = { };
                m_timingMode.lastReport = { };
                timingInfo.targetTime = 0;
              }
            }
          }
#endif
          if (timingInfo.targetTime)
            timingInfo.targetTimeDomainPresentStage = m_timingMode.presentStage;

          if (timingInfo.targetTime && m_timingDisplayInfo && !m_timingDisplayInfo->isVariableRefresh)"""),
    ])
    patch_file(presenter, "A failed Turnip retry", [
        ("""      if (status && !i)
        return status;

      if (status || maxDeviation <= MaxDeviation)""", """#if defined(__ANDROID__)
      // A failed Turnip retry can partially overwrite the previous timestamp pair.
      if (status && (!i || std::getenv("GTA4_FOLD8_TURNIP")))
#else
      if (status && !i)
#endif
        return status;

      if (status || maxDeviation <= MaxDeviation)"""),
    ])


def patch_android_skipped_present(src: Path) -> None:
    """Drain graphics at teardown when no presentation was enqueued."""
    patch_file(src / "dxvk/dxvk_presenter.h", "m_androidDrainGraphics", [
        ("    uint32_t                    m_androidSurfaceGen = 0u;", """    uint32_t                    m_androidSurfaceGen = 0u;
    bool                        m_androidDrainGraphics = false;"""),
    ])
    patch_file(src / "dxvk/dxvk_presenter.cpp", "m_androidDrainGraphics", [
        ("""      m_dirtySurface = true;
    }
#else
    VkResult status = m_vkd->vkQueuePresentKHR(""", """      m_dirtySurface = true;
      // The graphics submission still owns the render-finished semaphore.
      // No presentation was enqueued, so its present fence cannot signal.
      m_androidDrainGraphics = true;
    }
#else
    VkResult status = m_vkd->vkQueuePresentKHR("""),
        ("""        currSync.fenceSignaled &= status != VK_ERROR_PRESENT_TIMING_QUEUE_FULL_EXT;""",
         """        currSync.fenceSignaled &= status != VK_ERROR_PRESENT_TIMING_QUEUE_FULL_EXT;
#if defined(__ANDROID__)
      if (m_androidDrainGraphics)
        currSync.fenceSignaled = false;
#endif"""),
        ("""    if (!m_hasSwapchainMaintenance1)
      m_device->waitForIdle();""",
         """    bool drainGraphics = !m_hasSwapchainMaintenance1;
#if defined(__ANDROID__)
    // Outside the submission lock, before destroying any swapchain sync.
    drainGraphics |= std::exchange(m_androidDrainGraphics, false);
#endif
    if (drainGraphics)
      m_device->waitForIdle();"""),
    ])
    # Upgrade existing Android trees too. If allocation fails, the blit can
    # still own its semaphore without a present fence to wait on. Never wait
    # here while the submission worker holds the device queue lock.
    present = """      status = m_vkd->vkQueuePresentKHR(
        m_device->queues().graphics.queueHandle, &info);
      if (status == VK_SUBOPTIMAL_KHR)
        status = VK_SUCCESS;"""
    failed = """
      else if (status == VK_ERROR_OUT_OF_HOST_MEMORY || status == VK_ERROR_OUT_OF_DEVICE_MEMORY)
        m_androidDrainGraphics = true;"""
    patch_file(src / "dxvk/dxvk_presenter.cpp", failed, [(present, present + failed)])


def patch_android_acquire(src: Path) -> None:
    """Upgrade the v2 Android paths in both clean and previously patched trees."""
    signature = "  VkResult Presenter::acquireNextImage(PresenterSync& sync, Rc<DxvkImage>& image) {"
    wait = """      PresenterSync sync = m_semaphores.at(m_frameIndex);

      waitForSwapchainFence(sync);"""
    acquire = """      m_acquireStatus = gta4AcquireNextImageAndroid(
        m_vkd, m_swapchain, sync.acquire, &m_imageIndex);"""
    patch_file(src / "dxvk/dxvk_presenter.cpp", "Fold8 acquire v3", [
        ("""      VkResult vr = vkd->vkAcquireNextImageKHR(
        vkd->device(), swapchain, kAcquireSliceNs,
        semaphore, VK_NULL_HANDLE, pImageIndex);
      if (vr == VK_SUBOPTIMAL_KHR)
        return VK_SUCCESS;
      if (vr != VK_TIMEOUT)
        return vr;""", """      uint32_t index = 0u;
      VkResult vr = vkd->vkAcquireNextImageKHR(
        vkd->device(), swapchain, kAcquireSliceNs,
        semaphore, VK_NULL_HANDLE, &index);
      if (vr == VK_SUCCESS || vr == VK_SUBOPTIMAL_KHR) {
        *pImageIndex = index;
        return VK_SUCCESS;
      }
      if (vr != VK_TIMEOUT)
        return vr;"""),
        ("""    return VK_NOT_READY;
  }
#endif""", """    Logger::info("Fold8 acquire v3: timed out waiting for a swapchain image");
    return VK_NOT_READY;
  }
#endif"""),
        (signature, signature + """
#if defined(__ANDROID__)
    sync = { };
    image = nullptr;
#endif"""),
        (wait, """#if defined(__ANDROID__)
      // A timeout may leave this same frame slot in use on the next call.
      // Record the fence reset on the slot itself, including for teardown.
      PresenterSync& sync = m_semaphores.at(m_frameIndex);
      waitForSwapchainFence(sync);
#else
""" + wait + """
#endif"""),
        # Existing chain: retry on the next frame without a second 40-slice wait.
        # Fresh chain: DXVK's negative-error check alone accepts VK_NOT_READY.
        *[(acquire + "\n#else", acquire + """
      if (m_acquireStatus == VK_NOT_READY)
        return VK_NOT_READY;
#else""")] * 2,
    ])


def patch_android_window(src: Path) -> None:
    """Pin the host window and its generation across synchronous and queued WSI calls."""
    marker = "struct Fold8WindowRef {"
    ref = """  struct Fold8WindowRef {
    using Acquire = void*(*)(uint32_t*);
    using Release = void(*)(void*);
    uint32_t generation = 0;
    void* window = nullptr;

    static Acquire acquire() {
      static auto fn = reinterpret_cast<Acquire>(lookup("gta4_android_acquire_window_v1"));
      return fn;
    }
    static Release release() {
      static auto fn = reinterpret_cast<Release>(lookup("gta4_android_release_window_v1"));
      return fn;
    }
    Fold8WindowRef() {
      if (acquire() && release())
        window = acquire()(&generation);
    }
    Fold8WindowRef(const Fold8WindowRef&) = delete;
    Fold8WindowRef& operator=(const Fold8WindowRef&) = delete;
    ~Fold8WindowRef() {
      if (window) release()(window);
    }
  };

"""
    api = """  extern "C" __attribute__((visibility("default"))) int gta4_dxvk_window_api_v1() {
    return Fold8WindowRef::acquire() && Fold8WindowRef::release();
  }

"""
    getter = "  static ANativeWindow* gta4GetAndroidNativeWindow() {"
    handle = ("""      static void* s_gta4 = nullptr;
      if (!s_gta4) s_gta4 = dlopen("libgta4recomp.so", RTLD_NOLOAD | RTLD_LAZY);
      if (!s_gta4) s_gta4 = dlopen("libgta4recomp.so", RTLD_LAZY);""",
              """      static void* const s_gta4 = [] {
        void* h = dlopen("libgta4recomp.so", RTLD_NOLOAD | RTLD_LAZY);
        return h ? h : dlopen("libgta4recomp.so", RTLD_LAZY);
      }();""")
    patch_file(src / "d3d9/d3d9.sym", "gta4_dxvk_window_api_v1;", [
        ("    Direct3DCreate9;", "    gta4_dxvk_window_api_v1;\n    Direct3DCreate9;"),
    ])
    patch_file(src / "wsi/sdl2/wsi_window_sdl2.cpp", marker, [
        handle, (getter, ref.replace("lookup(", "gta4AndroidWindowSym(") + getter),
        ("    if (ANativeWindow* nativeWin = gta4GetAndroidNativeWindow()) {",
         """    Fold8WindowRef use;
    if (ANativeWindow* nativeWin = static_cast<ANativeWindow*>(use.window)) {"""),
    ])
    # Both acquireNextImage and recreateSwapChain must keep the old generation
    # pinned. Only a successful createSurface can bind a new one to a presenter.
    generation = [
        ("    if (!gta4GetAndroidNativeWindow()) {",
         "    Fold8WindowRef use;\n    if (!use.window) {"),
        ("    const uint32_t curGen = gta4GetAndroidSurfaceGeneration();",
         "    const uint32_t curGen = use.generation;"),
        ("      m_androidSurfaceGen = curGen;\n", ""),
    ]
    patch_file(src / "dxvk/dxvk_presenter.cpp", marker, [
        handle, (getter, ref.replace("lookup(", "gta4PresenterSym(") + api + getter),
        ('    if (!fn) fn = reinterpret_cast<PfnGetWin>(gta4PresenterSym("gta4_android_get_native_window"));\n', ""),
        ('    if (!fn) fn = reinterpret_cast<PfnGetGen>(gta4PresenterSym("gta4_android_get_surface_generation"));\n', ""),
        *generation, *generation,
        ("""    if (!gta4GetAndroidNativeWindow())
      return VK_ERROR_SURFACE_LOST_KHR;""", """    Fold8WindowRef use;
    if (!use.window)
      return VK_ERROR_SURFACE_LOST_KHR;"""),
        ("      m_androidSurfaceGen = gta4GetAndroidSurfaceGeneration();",
         "      m_androidSurfaceGen = use.generation;"),
        ("""    if (gta4GetAndroidNativeWindow() &&
        gta4GetAndroidSurfaceGeneration() == m_androidSurfaceGen) {""",
         """    auto presentWindow = Fold8WindowRef();
    if (presentWindow.window && presentWindow.generation == m_androidSurfaceGen) {"""),
    ])


def patch_frame_events(src: Path) -> None:
    """Pass one scoped ticket through the existing WSI copies on Android."""
    folder = src / "dxvk"
    for name in ("fold8_frame_event.h", "fold8_frame_dxvk.h"):
        data = Path(__file__).with_name(name).read_bytes()
        dest = folder / name
        if not dest.is_file() or dest.read_bytes() != data:
            dest.write_bytes(data)

    def insert(filename, edits):
        # A partial previous patch must not silently turn into a producer
        # without the matching acquire, submit or raw-result observation.
        path = folder / filename
        raw = path.read_bytes()
        text = raw.decode().replace("\r\n", "\n")
        patched = any(extra in text for _, extra in edits)
        for anchor, extra in edits:
            if text.count(anchor) != 1:
                raise RuntimeError(f"Expected DXVK 19ed75f frame context in {path}: {anchor}")
            if patched:
                if text.count(extra) != 1 or anchor + extra not in text:
                    raise RuntimeError(f"Incomplete or duplicate Fold8 frame event in {path}")
            else:
                text = text.replace(anchor, anchor + extra)
        data = text.replace("\n", "\r\n" if b"\r\n" in raw else "\n").encode()
        if data != raw:
            path.write_bytes(data)

    insert("dxvk_presenter.h", [
        ('#include "../vulkan/vulkan_loader.h"', """
#if defined(__ANDROID__)
#include "fold8_frame_dxvk.h"
#endif"""),
        ("    VkBool32 fenceSignaled = VK_FALSE;", """
#if defined(FOLD8_FRAME_DXVK_H)
    uint64_t foldTicket = 0;
#endif"""),
        ("    FoldPresentClock                        m_foldClock;", """
    Fold8FrameEvents<FrameQueueSize>         m_foldFrames;"""),
    ])
    insert("dxvk_presenter.cpp", [
        ("    return sym;\n  }", """

  Fold8FrameHookV1 fold8FrameHook() {
    static const auto hook = []() -> Fold8FrameHookV1 {
      auto fn = reinterpret_cast<Fold8FrameHookV1>(gta4PresenterSym("gta4_android_frame_v1"));
      const auto hello = fold8Event(FOLD8_FRAME_HELLO);
      return fn && fn(&hello) == 1 ? fn : nullptr;
    }();
    return hook;
  }"""),
        ("    // Import actual swap chain images", """
#if defined(__ANDROID__)
    m_foldFrames.created(m_androidSurfaceGen);
#endif"""),
        ("    // Return relevant Vulkan objects for the acquired image", """
#if defined(FOLD8_FRAME_DXVK_H)
    // Also overwrite on a pre-acquire hit or a rejected capture.
    m_semaphores.at(m_frameIndex).foldTicket = m_foldFrames.capture(use.generation);
#endif"""),
        ("    VkPresentTimingInfoEXT timingInfo = { VK_STRUCTURE_TYPE_PRESENT_TIMING_INFO_EXT };", """
#if defined(__ANDROID__)
    const uint64_t foldTicket = currSync.foldTicket;
    EventV1 foldQueue;
#endif"""),
        ("      frameTargetTime = computeFrameTargetTime(frameId);", """
#if defined(__ANDROID__)
      if (foldTicket) {
        foldQueue = fold8Event(FOLD8_FRAME_QUEUE, foldTicket);
        foldQueue.interval_ns = m_timingMode.frameIntervalNs;
      }
#endif"""),
        ("                m_timingMode.timeDomainId, last.frameId, last.presentTimeLocal);", """
              if (foldTicket)
                m_foldFrames.decision(foldQueue, m_foldClock.lastDecision);"""),
        ("""            timingInfo.flags |= VK_PRESENT_TIMING_INFO_PRESENT_AT_NEAREST_REFRESH_CYCLE_BIT_EXT;
        }
      }""", """
#if defined(__ANDROID__)
      if (foldTicket)
        m_foldFrames.prepare(foldQueue, m_hasPresentId ? frameId : 0, timingInfo);
#endif"""),
        ("    if (presentWindow.window && presentWindow.generation == m_androidSurfaceGen) {", """
#if defined(FOLD8_FRAME_DXVK_H)
      if (foldTicket)
        m_foldFrames.hook(&foldQueue);
#endif"""),
        ("""      status = m_vkd->vkQueuePresentKHR(
        m_device->queues().graphics.queueHandle, &info);""", """
#if defined(FOLD8_FRAME_DXVK_H)
      if (foldTicket)
        m_foldFrames.exit(foldQueue, status);
#endif"""),
        ("""      Logger::warn(str::format("Presenter: Failed to query past present timings: ", status));
      return commitTimingFeedback(feedback, true);
    }""", """
#if defined(__ANDROID__)
    m_foldFrames.feedback(timingProperties, stageTimes);
#endif"""),
    ])
    insert("dxvk_cmdlist.cpp", [
        ("      // Finally, submit all graphics commands of the current submission", """
#if defined(__ANDROID__)
      if (isLast && m_wsiSemaphores.present && m_wsiSemaphores.foldTicket) {
        const auto e = fold8Event(FOLD8_FRAME_SUBMIT, m_wsiSemaphores.foldTicket);
        fold8FrameHook()(&e);
      }
#endif"""),
    ])


def main() -> int:
    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} <path-to-dxvk-src>", file=sys.stderr)
        return 2

    dxvk_root = Path(sys.argv[1])
    patch_pipeline_handle(dxvk_root / "src")

    # 1. src/vulkan/vulkan_loader.cpp
    vl_path = dxvk_root / "src/vulkan/vulkan_loader.cpp"
    vl_text = vl_path.read_text(encoding="utf-8").replace("\r\n", "\n")
    new_v2_block = (
        "#if defined(__ANDROID__)\n"
        "    // Prefer pre-loaded Mesa Turnip handle from libadrenotools (exported by libgta4recomp.so).\n"
        "    // Android System.loadLibrary opens .so files RTLD_LOCAL, so fall back to RTLD_NOLOAD lookup.\n"
        "    using PfnGta4GetVkProc = PFN_vkGetInstanceProcAddr(*)();\n"
        "    void* sym = dlsym(RTLD_DEFAULT, \"gta4_android_get_vk_instance_proc_addr\");\n"
        "    if (!sym) {\n"
        "      void* h = dlopen(\"libgta4recomp.so\", RTLD_NOLOAD | RTLD_LAZY);\n"
        "      if (!h) h = dlopen(\"libgta4recomp.so\", RTLD_LAZY);\n"
        "      if (h) sym = dlsym(h, \"gta4_android_get_vk_instance_proc_addr\");\n"
        "    }\n"
        "    if (auto getProcFn = reinterpret_cast<PfnGta4GetVkProc>(sym)) {\n"
        "      if (auto proc = getProcFn()) {\n"
        "        Logger::info(str::format(\n"
        "            \"Vulkan: Using libadrenotools/Turnip vkGetInstanceProcAddr @ 0x\",\n"
        "            std::hex, reinterpret_cast<uintptr_t>(proc)));\n"
        "        return std::make_pair(nullptr, proc);\n"
        "      }\n"
        "    }\n"
        "#endif"
    )
    if "RTLD_NOLOAD" not in vl_text:
        patch_file(
            vl_path,
            "RTLD_NOLOAD",
            [(
                "  static std::pair<HMODULE, PFN_vkGetInstanceProcAddr> loadVulkanLibrary() {\n"
                "    static const std::array dllNames = {",
                "  static std::pair<HMODULE, PFN_vkGetInstanceProcAddr> loadVulkanLibrary() {\n"
                + new_v2_block + "\n\n"
                "    static const std::array dllNames = {",
            )],
        )
    else:
        print(f"[INFO] Already patched (RTLD_NOLOAD): {vl_path.name}")

    # 2. src/wsi/sdl2/wsi_platform_sdl2.h
    patch_file(
        dxvk_root / "src/wsi/sdl2/wsi_platform_sdl2.h",
        "defined(__ANDROID__)",
        [
            (
                "    inline bool isDisplayValid(int32_t displayId) {\n"
                "      const int32_t displayCount = SDL_GetNumVideoDisplays();\n\n"
                "      return displayId < displayCount && displayId >= 0;\n"
                "    }",
                "    inline bool isDisplayValid(int32_t displayId) {\n"
                "#if defined(__ANDROID__)\n"
                "      return displayId == 0;\n"
                "#else\n"
                "      const int32_t displayCount = SDL_GetNumVideoDisplays();\n\n"
                "      return displayId < displayCount && displayId >= 0;\n"
                "#endif\n"
                "    }",
            )
        ],
    )

    # 3. src/wsi/sdl2/wsi_platform_sdl2.cpp
    patch_file(
        dxvk_root / "src/wsi/sdl2/wsi_platform_sdl2.cpp",
        "VK_KHR_android_surface",
        [
            (
                "#elif defined(__APPLE__)\n"
                "        \"libSDL2-2.0.0.dylib\"\n"
                "#else\n"
                "        \"libSDL2-2.0.so.0\"",
                "#elif defined(__APPLE__)\n"
                "        \"libSDL2-2.0.0.dylib\"\n"
                "#elif defined(__ANDROID__)\n"
                "        \"libSDL2.so\"\n"
                "#else\n"
                "        \"libSDL2-2.0.so.0\"",
            ),
            (
                "  std::vector<const char *> Sdl2WsiDriver::getInstanceExtensions() {\n"
                "    SDL_Vulkan_LoadLibrary(nullptr);",
                "  std::vector<const char *> Sdl2WsiDriver::getInstanceExtensions() {\n"
                "#if defined(__ANDROID__)\n"
                "    // Avoid SDL_Vulkan_LoadLibrary(nullptr) opening system libvulkan.so instead of Turnip.\n"
                "    return { \"VK_KHR_surface\", \"VK_KHR_android_surface\" };\n"
                "#else\n"
                "    SDL_Vulkan_LoadLibrary(nullptr);",
            ),
            (
                "    return extensionNames;\n"
                "  }",
                "    return extensionNames;\n"
                "#endif\n"
                "  }",
            ),
        ],
    )

    # 4. src/wsi/sdl2/wsi_window_sdl2.cpp
    ww_path = dxvk_root / "src/wsi/sdl2/wsi_window_sdl2.cpp"
    ww_text = ww_path.read_text(encoding="utf-8").replace("\r\n", "\n")
    if "gta4AndroidWindowSym" not in ww_text:
        repls = []
        if "gta4_android_get_native_window" not in ww_text:
            repls.append((
                "#include <windows.h>\n"
                "#include <SDL_vulkan.h>",
                "#include <windows.h>\n"
                "#include <SDL_vulkan.h>\n"
                "\n"
                "#if defined(__ANDROID__)\n"
                "#include <android/native_window.h>\n"
                "#include <dlfcn.h>\n"
                "#include <vulkan/vulkan_android.h>\n"
                "#endif",
            ))
        repls.append((
            "namespace dxvk::wsi {\n\n"
            "  void Sdl2WsiDriver::getWindowSize(\n"
            "        HWND      hWindow,\n"
            "        uint32_t* pWidth,\n"
            "        uint32_t* pHeight) {\n"
            "    SDL_Window* window = fromHwnd(hWindow);\n\n"
            "    int32_t w, h;\n"
            "    SDL_GetWindowSize(window, &w, &h);\n\n"
            "    if (pWidth)\n"
            "      *pWidth = uint32_t(w);\n\n"
            "    if (pHeight)\n"
            "      *pHeight = uint32_t(h);\n"
            "  }",
            "namespace dxvk::wsi {\n\n"
            "#if defined(__ANDROID__)\n"
            "  static void* gta4AndroidWindowSym(const char* name) {\n"
            "    void* sym = dlsym(RTLD_DEFAULT, name);\n"
            "    if (!sym) {\n"
            "      static void* s_gta4 = nullptr;\n"
            "      if (!s_gta4) s_gta4 = dlopen(\"libgta4recomp.so\", RTLD_NOLOAD | RTLD_LAZY);\n"
            "      if (!s_gta4) s_gta4 = dlopen(\"libgta4recomp.so\", RTLD_LAZY);\n"
            "      if (s_gta4) sym = dlsym(s_gta4, name);\n"
            "    }\n"
            "    return sym;\n"
            "  }\n\n"
            "  static ANativeWindow* gta4GetAndroidNativeWindow() {\n"
            "    using PfnGetWin = ANativeWindow*(*)();\n"
            "    auto fn = reinterpret_cast<PfnGetWin>(gta4AndroidWindowSym(\"gta4_android_get_native_window\"));\n"
            "    return fn ? fn() : nullptr;\n"
            "  }\n\n"
            "  static void gta4GetAndroidWindowSize(uint32_t* outW, uint32_t* outH) {\n"
            "    using PfnGetSize = void(*)(uint32_t*, uint32_t*);\n"
            "    auto fn = reinterpret_cast<PfnGetSize>(gta4AndroidWindowSym(\"gta4_android_get_window_size\"));\n"
            "    if (fn) { fn(outW, outH); return; }\n"
            "    if (outW) *outW = 1920u;\n"
            "    if (outH) *outH = 1080u;\n"
            "  }\n"
            "#endif\n\n"
            "  void Sdl2WsiDriver::getWindowSize(\n"
            "        HWND      hWindow,\n"
            "        uint32_t* pWidth,\n"
            "        uint32_t* pHeight) {\n"
            "#if defined(__ANDROID__)\n"
            "    (void)hWindow;\n"
            "    uint32_t w = 1920u, h = 1080u;\n"
            "    gta4GetAndroidWindowSize(&w, &h);\n"
            "    if (pWidth)  *pWidth  = w;\n"
            "    if (pHeight) *pHeight = h;\n"
            "#else\n"
            "    SDL_Window* window = fromHwnd(hWindow);\n\n"
            "    int32_t w, h;\n"
            "    SDL_GetWindowSize(window, &w, &h);\n\n"
            "    if (pWidth)\n"
            "      *pWidth = uint32_t(w);\n\n"
            "    if (pHeight)\n"
            "      *pHeight = uint32_t(h);\n"
            "#endif\n"
            "  }",
        ))
        repls.extend([
            (
                "  void Sdl2WsiDriver::resizeWindow(\n"
                "          HWND             hWindow,\n"
                "          DxvkWindowState* pState,\n"
                "          uint32_t         Width,\n"
                "          uint32_t         Height) {\n"
                "    SDL_Window* window = fromHwnd(hWindow);\n\n"
                "    SDL_SetWindowSize(window, int32_t(Width), int32_t(Height));\n"
                "  }",
                "  void Sdl2WsiDriver::resizeWindow(\n"
                "          HWND             hWindow,\n"
                "          DxvkWindowState* pState,\n"
                "          uint32_t         Width,\n"
                "          uint32_t         Height) {\n"
                "#if defined(__ANDROID__)\n"
                "    (void)hWindow; (void)pState; (void)Width; (void)Height;\n"
                "#else\n"
                "    SDL_Window* window = fromHwnd(hWindow);\n\n"
                "    SDL_SetWindowSize(window, int32_t(Width), int32_t(Height));\n"
                "#endif\n"
                "  }",
            ),
            (
                "  bool Sdl2WsiDriver::setWindowMode(\n"
                "          HMONITOR         hMonitor,\n"
                "          HWND             hWindow,\n"
                "          DxvkWindowState* pState,\n"
                "    const WsiMode&         pMode) {\n"
                "    const int32_t displayId    = fromHmonitor(hMonitor);",
                "  bool Sdl2WsiDriver::setWindowMode(\n"
                "          HMONITOR         hMonitor,\n"
                "          HWND             hWindow,\n"
                "          DxvkWindowState* pState,\n"
                "    const WsiMode&         pMode) {\n"
                "#if defined(__ANDROID__)\n"
                "    (void)hMonitor; (void)hWindow; (void)pState; (void)pMode;\n"
                "    return true;\n"
                "#else\n"
                "    const int32_t displayId    = fromHmonitor(hMonitor);",
            ),
            (
                "    if (SDL_SetWindowDisplayMode(window, &mode) != 0) {\n"
                "      Logger::err(str::format(\"SDL2 WSI: setWindowMode: SDL_SetWindowDisplayMode: \", SDL_GetError()));\n"
                "      return false;\n"
                "    }\n\n"
                "    return true;\n"
                "  }",
                "    if (SDL_SetWindowDisplayMode(window, &mode) != 0) {\n"
                "      Logger::err(str::format(\"SDL2 WSI: setWindowMode: SDL_SetWindowDisplayMode: \", SDL_GetError()));\n"
                "      return false;\n"
                "    }\n\n"
                "    return true;\n"
                "#endif\n"
                "  }",
            ),
            (
                "  bool Sdl2WsiDriver::enterFullscreenMode(\n"
                "          HMONITOR         hMonitor,\n"
                "          HWND             hWindow,\n"
                "          DxvkWindowState* pState,\n"
                "          bool             ModeSwitch) {\n"
                "    const int32_t displayId    = fromHmonitor(hMonitor);",
                "  bool Sdl2WsiDriver::enterFullscreenMode(\n"
                "          HMONITOR         hMonitor,\n"
                "          HWND             hWindow,\n"
                "          DxvkWindowState* pState,\n"
                "          bool             ModeSwitch) {\n"
                "#if defined(__ANDROID__)\n"
                "    (void)hMonitor; (void)hWindow; (void)pState; (void)ModeSwitch;\n"
                "    return true;\n"
                "#else\n"
                "    const int32_t displayId    = fromHmonitor(hMonitor);",
            ),
            (
                "    if (SDL_SetWindowFullscreen(window, flags) != 0) {\n"
                "      Logger::err(str::format(\"SDL2 WSI: enterFullscreenMode: SDL_SetWindowFullscreen: \", SDL_GetError()));\n"
                "      return false;\n"
                "    }\n\n"
                "    return true;\n"
                "  }",
                "    if (SDL_SetWindowFullscreen(window, flags) != 0) {\n"
                "      Logger::err(str::format(\"SDL2 WSI: enterFullscreenMode: SDL_SetWindowFullscreen: \", SDL_GetError()));\n"
                "      return false;\n"
                "    }\n\n"
                "    return true;\n"
                "#endif\n"
                "  }",
            ),
            (
                "  bool Sdl2WsiDriver::leaveFullscreenMode(\n"
                "          HWND             hWindow,\n"
                "          DxvkWindowState* pState) {\n"
                "    SDL_Window* window = fromHwnd(hWindow);\n\n"
                "    if (SDL_SetWindowFullscreen(window, 0) != 0) {\n"
                "      Logger::err(str::format(\"SDL2 WSI: leaveFullscreenMode: SDL_SetWindowFullscreen: \", SDL_GetError()));\n"
                "      return false;\n"
                "    }\n\n"
                "    return true;\n"
                "  }",
                "  bool Sdl2WsiDriver::leaveFullscreenMode(\n"
                "          HWND             hWindow,\n"
                "          DxvkWindowState* pState) {\n"
                "#if defined(__ANDROID__)\n"
                "    (void)hWindow; (void)pState;\n"
                "    return true;\n"
                "#else\n"
                "    SDL_Window* window = fromHwnd(hWindow);\n\n"
                "    if (SDL_SetWindowFullscreen(window, 0) != 0) {\n"
                "      Logger::err(str::format(\"SDL2 WSI: leaveFullscreenMode: SDL_SetWindowFullscreen: \", SDL_GetError()));\n"
                "      return false;\n"
                "    }\n\n"
                "    return true;\n"
                "#endif\n"
                "  }",
            ),
            (
                "  HMONITOR Sdl2WsiDriver::getWindowMonitor(HWND hWindow) {\n"
                "    SDL_Window* window      = fromHwnd(hWindow);\n"
                "    const int32_t displayId = SDL_GetWindowDisplayIndex(window);\n\n"
                "    return toHmonitor(displayId);\n"
                "  }\n\n\n"
                "  bool Sdl2WsiDriver::isWindow(HWND hWindow) {\n"
                "    SDL_Window* window = fromHwnd(hWindow);\n"
                "    return window != nullptr;\n"
                "  }\n\n\n"
                "  bool Sdl2WsiDriver::isMinimized(HWND hWindow) {\n"
                "    SDL_Window* window = fromHwnd(hWindow);\n"
                "    return (SDL_GetWindowFlags(window) & SDL_WINDOW_MINIMIZED) != 0;\n"
                "  }",
                "  HMONITOR Sdl2WsiDriver::getWindowMonitor(HWND hWindow) {\n"
                "#if defined(__ANDROID__)\n"
                "    (void)hWindow;\n"
                "    return toHmonitor(0);\n"
                "#else\n"
                "    SDL_Window* window      = fromHwnd(hWindow);\n"
                "    const int32_t displayId = SDL_GetWindowDisplayIndex(window);\n\n"
                "    return toHmonitor(displayId);\n"
                "#endif\n"
                "  }\n\n\n"
                "  bool Sdl2WsiDriver::isWindow(HWND hWindow) {\n"
                "#if defined(__ANDROID__)\n"
                "    (void)hWindow;\n"
                "    return gta4GetAndroidNativeWindow() != nullptr;\n"
                "#else\n"
                "    SDL_Window* window = fromHwnd(hWindow);\n"
                "    return window != nullptr;\n"
                "#endif\n"
                "  }\n\n\n"
                "  bool Sdl2WsiDriver::isMinimized(HWND hWindow) {\n"
                "#if defined(__ANDROID__)\n"
                "    (void)hWindow;\n"
                "    return gta4GetAndroidNativeWindow() == nullptr;\n"
                "#else\n"
                "    SDL_Window* window = fromHwnd(hWindow);\n"
                "    return (SDL_GetWindowFlags(window) & SDL_WINDOW_MINIMIZED) != 0;\n"
                "#endif\n"
                "  }",
            ),
            (
                "    SDL_Window* window = fromHwnd(hWindow);\n\n"
                "    return SDL_Vulkan_CreateSurface(window, instance, pSurface)\n"
                "         ? VK_SUCCESS\n"
                "         : VK_ERROR_OUT_OF_HOST_MEMORY;\n"
                "  }",
                "#if defined(__ANDROID__)\n"
                "    if (ANativeWindow* nativeWin = gta4GetAndroidNativeWindow()) {\n"
                "      auto createAndroidSurface = reinterpret_cast<PFN_vkCreateAndroidSurfaceKHR>(\n"
                "          pfnVkGetInstanceProcAddr(instance, \"vkCreateAndroidSurfaceKHR\"));\n"
                "      if (createAndroidSurface) {\n"
                "        VkAndroidSurfaceCreateInfoKHR createInfo = { };\n"
                "        createInfo.sType  = VK_STRUCTURE_TYPE_ANDROID_SURFACE_CREATE_INFO_KHR;\n"
                "        createInfo.window = nativeWin;\n"
                "        return createAndroidSurface(instance, &createInfo, nullptr, pSurface);\n"
                "      }\n"
                "    }\n"
                "    return VK_ERROR_SURFACE_LOST_KHR;\n"
                "#else\n"
                "    SDL_Window* window = fromHwnd(hWindow);\n\n"
                "    return SDL_Vulkan_CreateSurface(window, instance, pSurface)\n"
                "         ? VK_SUCCESS\n"
                "         : VK_ERROR_OUT_OF_HOST_MEMORY;\n"
                "#endif\n"
                "  }",
            ),
        ])
        patch_file(ww_path, "gta4AndroidWindowSym", repls)
    else:
        print(f"[INFO] Already patched (gta4AndroidWindowSym): {ww_path.name}")

    # 5. src/wsi/sdl2/wsi_monitor_sdl2.cpp
    patch_file(
        dxvk_root / "src/wsi/sdl2/wsi_monitor_sdl2.cpp",
        "gta4GetAndroidDisplayDims",
        [
            (
                "#include <string>\n"
                "#include <sstream>\n\n\n"
                "namespace dxvk::wsi {",
                "#include <string>\n"
                "#include <sstream>\n"
                "#if defined(__ANDROID__)\n"
                "#include <algorithm>\n"
                "#include <dlfcn.h>\n"
                "#endif\n\n\n"
                "namespace dxvk::wsi {\n\n"
                "#if defined(__ANDROID__)\n"
                "  static void gta4GetAndroidDisplayDims(uint32_t* outW, uint32_t* outH) {\n"
                "    uint32_t w = 1920u, h = 1080u;\n"
                "    using PfnGetSize = void(*)(uint32_t*, uint32_t*);\n"
                "    void* sym = dlsym(RTLD_DEFAULT, \"gta4_android_get_window_size\");\n"
                "    if (!sym) {\n"
                "      static void* s_gta4 = nullptr;\n"
                "      if (!s_gta4) s_gta4 = dlopen(\"libgta4recomp.so\", RTLD_NOLOAD | RTLD_LAZY);\n"
                "      if (!s_gta4) s_gta4 = dlopen(\"libgta4recomp.so\", RTLD_LAZY);\n"
                "      if (s_gta4) sym = dlsym(s_gta4, \"gta4_android_get_window_size\");\n"
                "    }\n"
                "    if (auto fn = reinterpret_cast<PfnGetSize>(sym)) fn(&w, &h);\n"
                "    if (w < h) std::swap(w, h);\n"
                "    if (outW) *outW = w;\n"
                "    if (outH) *outH = h;\n"
                "  }\n"
                "#endif",
            ),
            (
                "    SDL_Rect rect = { };\n"
                "    SDL_GetDisplayBounds(displayId, &rect);\n\n"
                "    pRect->left   = rect.x;\n"
                "    pRect->top    = rect.y;\n"
                "    pRect->right  = rect.x + rect.w;\n"
                "    pRect->bottom = rect.y + rect.h;\n\n"
                "    return true;",
                "#if defined(__ANDROID__)\n"
                "    uint32_t w = 1920u, h = 1080u;\n"
                "    gta4GetAndroidDisplayDims(&w, &h);\n"
                "    pRect->left   = 0;\n"
                "    pRect->top    = 0;\n"
                "    pRect->right  = int32_t(w);\n"
                "    pRect->bottom = int32_t(h);\n"
                "    return true;\n"
                "#else\n"
                "    SDL_Rect rect = { };\n"
                "    SDL_GetDisplayBounds(displayId, &rect);\n\n"
                "    pRect->left   = rect.x;\n"
                "    pRect->top    = rect.y;\n"
                "    pRect->right  = rect.x + rect.w;\n"
                "    pRect->bottom = rect.y + rect.h;\n\n"
                "    return true;\n"
                "#endif",
            ),
            (
                "    SDL_DisplayMode mode = { };\n"
                "    if (SDL_GetDisplayMode(displayId, ModeNumber, &mode) != 0)\n"
                "      return false;\n\n"
                "    convertMode(mode, pMode);\n\n"
                "    return true;",
                "#if defined(__ANDROID__)\n"
                "    if (ModeNumber != 0) return false;\n"
                "    uint32_t w = 1920u, h = 1080u;\n"
                "    gta4GetAndroidDisplayDims(&w, &h);\n"
                "    pMode->width        = w;\n"
                "    pMode->height       = h;\n"
                "    pMode->refreshRate  = WsiRational{ 60000, 1000 };\n"
                "    pMode->bitsPerPixel = 32;\n"
                "    pMode->interlaced   = false;\n"
                "    return true;\n"
                "#else\n"
                "    SDL_DisplayMode mode = { };\n"
                "    if (SDL_GetDisplayMode(displayId, ModeNumber, &mode) != 0)\n"
                "      return false;\n\n"
                "    convertMode(mode, pMode);\n\n"
                "    return true;\n"
                "#endif",
            ),
            (
                "    SDL_DisplayMode mode = { };\n"
                "    if (SDL_GetCurrentDisplayMode(displayId, &mode) != 0) {\n"
                "      Logger::err(str::format(\"SDL_GetCurrentDisplayMode: \", SDL_GetError()));\n"
                "      return false;\n"
                "    }\n\n"
                "    convertMode(mode, pMode);\n\n"
                "    return true;",
                "#if defined(__ANDROID__)\n"
                "    uint32_t w = 1920u, h = 1080u;\n"
                "    gta4GetAndroidDisplayDims(&w, &h);\n"
                "    pMode->width        = w;\n"
                "    pMode->height       = h;\n"
                "    pMode->refreshRate  = WsiRational{ 60000, 1000 };\n"
                "    pMode->bitsPerPixel = 32;\n"
                "    pMode->interlaced   = false;\n"
                "    return true;\n"
                "#else\n"
                "    SDL_DisplayMode mode = { };\n"
                "    if (SDL_GetCurrentDisplayMode(displayId, &mode) != 0) {\n"
                "      Logger::err(str::format(\"SDL_GetCurrentDisplayMode: \", SDL_GetError()));\n"
                "      return false;\n"
                "    }\n\n"
                "    convertMode(mode, pMode);\n\n"
                "    return true;\n"
                "#endif",
            ),
            (
                "    SDL_DisplayMode mode = { };\n"
                "    if (SDL_GetDesktopDisplayMode(displayId, &mode) != 0) {\n"
                "      Logger::err(str::format(\"SDL_GetCurrentDisplayMode: \", SDL_GetError()));\n"
                "      return false;\n"
                "    }\n\n"
                "    convertMode(mode, pMode);\n\n"
                "    return true;",
                "#if defined(__ANDROID__)\n"
                "    uint32_t w = 1920u, h = 1080u;\n"
                "    gta4GetAndroidDisplayDims(&w, &h);\n"
                "    pMode->width        = w;\n"
                "    pMode->height       = h;\n"
                "    pMode->refreshRate  = WsiRational{ 60000, 1000 };\n"
                "    pMode->bitsPerPixel = 32;\n"
                "    pMode->interlaced   = false;\n"
                "    return true;\n"
                "#else\n"
                "    SDL_DisplayMode mode = { };\n"
                "    if (SDL_GetDesktopDisplayMode(displayId, &mode) != 0) {\n"
                "      Logger::err(str::format(\"SDL_GetCurrentDisplayMode: \", SDL_GetError()));\n"
                "      return false;\n"
                "    }\n\n"
                "    convertMode(mode, pMode);\n\n"
                "    return true;\n"
                "#endif",
            ),
        ],
    )

    # 6. src/dxvk/dxvk_device_info.cpp: Adreno 740 Turnip lacks 8-bit SSBO/int8 (unused by D3D9)
    patch_file(
        dxvk_root / "src/dxvk/dxvk_device_info.cpp",
        "GTA4_ANDROID_RELAX_8BIT",
        [
            (
                "      ENABLE_FEATURE(vk12, storageBuffer8BitAccess, true),",
                "#if defined(__ANDROID__) /* GTA4_ANDROID_RELAX_8BIT: D3D9 does not require 8-bit storage/int8 (Adreno 740 Turnip) */\n"
                "      ENABLE_FEATURE(vk12, storageBuffer8BitAccess, false),\n"
                "#else\n"
                "      ENABLE_FEATURE(vk12, storageBuffer8BitAccess, true),\n"
                "#endif",
            ),
            (
                "      ENABLE_FEATURE(vk12, shaderInt8, true),",
                "#if defined(__ANDROID__)\n"
                "      ENABLE_FEATURE(vk12, shaderInt8, false),\n"
                "#else\n"
                "      ENABLE_FEATURE(vk12, shaderInt8, true),\n"
                "#endif",
            ),
        ],
    )

    # 7 & 7b. src/dxvk/dxvk_presenter.h & dxvk_presenter.cpp
    patch_file(
        dxvk_root / "src/dxvk/dxvk_presenter.h",
        "GTA4_ANDROID_SURFACE_GEN_FIELD",
        [
            (
                "    bool                        m_dirtySwapchain = false;\n"
                "    bool                        m_dirtySurface = false;",
                "    bool                        m_dirtySwapchain = false;\n"
                "    bool                        m_dirtySurface = false;\n"
                "#if defined(__ANDROID__) /* GTA4_ANDROID_SURFACE_GEN_FIELD */\n"
                "    uint32_t                    m_androidSurfaceGen = 0u;\n"
                "#endif",
            ),
        ],
    )

    v2_acquire_fn = (
        "  static VkResult gta4AcquireNextImageAndroid(\n"
        "      const Rc<vk::DeviceFn>& vkd,\n"
        "      VkSwapchainKHR          swapchain,\n"
        "      VkSemaphore             semaphore,\n"
        "      uint32_t*               pImageIndex) {\n"
        "    constexpr uint64_t kAcquireSliceNs = 50000000ULL;\n"
        "    const uint32_t startGen = gta4GetAndroidSurfaceGeneration();\n"
        "    for (uint32_t attempt = 0; attempt < 40u; ++attempt) {\n"
        "      if (!gta4GetAndroidNativeWindow() ||\n"
        "          gta4GetAndroidSurfaceGeneration() != startGen)\n"
        "        return VK_ERROR_SURFACE_LOST_KHR;\n"
        "      VkResult vr = vkd->vkAcquireNextImageKHR(\n"
        "        vkd->device(), swapchain, kAcquireSliceNs,\n"
        "        semaphore, VK_NULL_HANDLE, pImageIndex);\n"
        "      if (vr == VK_SUBOPTIMAL_KHR)\n"
        "        return VK_SUCCESS;\n"
        "      if (vr != VK_TIMEOUT)\n"
        "        return vr;\n"
        "    }\n"
        "    if (!gta4GetAndroidNativeWindow() ||\n"
        "        gta4GetAndroidSurfaceGeneration() != startGen)\n"
        "      return VK_ERROR_SURFACE_LOST_KHR;\n"
        "    return VK_NOT_READY;\n"
        "  }"
    )

    v2_acquire_block = (
        "#if defined(__ANDROID__)\n"
        "    if (!gta4GetAndroidNativeWindow()) {\n"
        "      if (m_swapchain)\n"
        "        destroySwapchain();\n"
        "      if (m_surface)\n"
        "        destroySurface();\n"
        "      return VK_NOT_READY;\n"
        "    }\n"
        "    const uint32_t curGen = gta4GetAndroidSurfaceGeneration();\n"
        "    if (curGen != m_androidSurfaceGen) {\n"
        "      if (m_swapchain)\n"
        "        destroySwapchain();\n"
        "      if (m_surface)\n"
        "        destroySurface();\n"
        "      m_androidSurfaceGen = curGen;\n"
        "    }\n"
        "#endif\n\n"
        "    updateSwapChain();"
    )

    pres_cpp_path = dxvk_root / "src/dxvk/dxvk_presenter.cpp"
    patch_file(
        pres_cpp_path,
        "GTA4_ANDROID_SURFACE_LIFECYCLE_V2",
        [
            (
                "#include \"../wsi/wsi_window.h\"\n\n"
                "namespace dxvk {",
                "#include \"../wsi/wsi_window.h\"\n\n"
                "#if defined(__ANDROID__) /* GTA4_ANDROID_SURFACE_LIFECYCLE_V2 GTA4_ANDROID_IGNORE_SUBOPTIMAL */\n"
                "#include <android/native_window.h>\n"
                "#include <dlfcn.h>\n"
                "#endif\n\n"
                "namespace dxvk {\n\n"
                "#if defined(__ANDROID__)\n"
                "  static void* gta4PresenterSym(const char* name) {\n"
                "    void* sym = dlsym(RTLD_DEFAULT, name);\n"
                "    if (!sym) {\n"
                "      static void* s_gta4 = nullptr;\n"
                "      if (!s_gta4) s_gta4 = dlopen(\"libgta4recomp.so\", RTLD_NOLOAD | RTLD_LAZY);\n"
                "      if (!s_gta4) s_gta4 = dlopen(\"libgta4recomp.so\", RTLD_LAZY);\n"
                "      if (s_gta4) sym = dlsym(s_gta4, name);\n"
                "    }\n"
                "    return sym;\n"
                "  }\n\n"
                "  static ANativeWindow* gta4GetAndroidNativeWindow() {\n"
                "    using PfnGetWin = ANativeWindow*(*)();\n"
                "    static auto fn = reinterpret_cast<PfnGetWin>(gta4PresenterSym(\"gta4_android_get_native_window\"));\n"
                "    if (!fn) fn = reinterpret_cast<PfnGetWin>(gta4PresenterSym(\"gta4_android_get_native_window\"));\n"
                "    return fn ? fn() : nullptr;\n"
                "  }\n\n"
                "  static uint32_t gta4GetAndroidSurfaceGeneration() {\n"
                "    using PfnGetGen = uint32_t(*)();\n"
                "    static auto fn = reinterpret_cast<PfnGetGen>(gta4PresenterSym(\"gta4_android_get_surface_generation\"));\n"
                "    if (!fn) fn = reinterpret_cast<PfnGetGen>(gta4PresenterSym(\"gta4_android_get_surface_generation\"));\n"
                "    return fn ? fn() : 0u;\n"
                "  }\n\n"
                + v2_acquire_fn + "\n"
                "#endif",
            ),
            (
                "    updateSwapChain();\n\n"
                "    // Don't acquire if we already did so after present\n"
                "    if (m_acquireStatus == VK_NOT_READY && m_swapchain) {\n"
                "      PresenterSync sync = m_semaphores.at(m_frameIndex);\n\n"
                "      waitForSwapchainFence(sync);\n\n"
                "      m_acquireStatus = m_vkd->vkAcquireNextImageKHR(m_vkd->device(),\n"
                "        m_swapchain, std::numeric_limits<uint64_t>::max(),\n"
                "        sync.acquire, VK_NULL_HANDLE, &m_imageIndex);\n"
                "    }",
                v2_acquire_block + "\n\n"
                "    // Don't acquire if we already did so after present\n"
                "    if (m_acquireStatus == VK_NOT_READY && m_swapchain) {\n"
                "      PresenterSync sync = m_semaphores.at(m_frameIndex);\n\n"
                "      waitForSwapchainFence(sync);\n\n"
                "#if defined(__ANDROID__)\n"
                "      m_acquireStatus = gta4AcquireNextImageAndroid(\n"
                "        m_vkd, m_swapchain, sync.acquire, &m_imageIndex);\n"
                "#else\n"
                "      m_acquireStatus = m_vkd->vkAcquireNextImageKHR(m_vkd->device(),\n"
                "        m_swapchain, std::numeric_limits<uint64_t>::max(),\n"
                "        sync.acquire, VK_NULL_HANDLE, &m_imageIndex);\n"
                "#endif\n"
                "    }",
            ),
            (
                "      PresenterSync sync = m_semaphores.at(m_frameIndex);\n\n"
                "      m_acquireStatus = m_vkd->vkAcquireNextImageKHR(m_vkd->device(),\n"
                "        m_swapchain, std::numeric_limits<uint64_t>::max(),\n"
                "        sync.acquire, VK_NULL_HANDLE, &m_imageIndex);",
                "      PresenterSync sync = m_semaphores.at(m_frameIndex);\n\n"
                "#if defined(__ANDROID__)\n"
                "      m_acquireStatus = gta4AcquireNextImageAndroid(\n"
                "        m_vkd, m_swapchain, sync.acquire, &m_imageIndex);\n"
                "#else\n"
                "      m_acquireStatus = m_vkd->vkAcquireNextImageKHR(m_vkd->device(),\n"
                "        m_swapchain, std::numeric_limits<uint64_t>::max(),\n"
                "        sync.acquire, VK_NULL_HANDLE, &m_imageIndex);\n"
                "#endif",
            ),
            (
                "    VkResult status = m_vkd->vkQueuePresentKHR(\n"
                "      m_device->queues().graphics.queueHandle, &info);",
                "#if defined(__ANDROID__)\n"
                "    VkResult status = VK_ERROR_SURFACE_LOST_KHR;\n"
                "    if (gta4GetAndroidNativeWindow() &&\n"
                "        gta4GetAndroidSurfaceGeneration() == m_androidSurfaceGen) {\n"
                "      status = m_vkd->vkQueuePresentKHR(\n"
                "        m_device->queues().graphics.queueHandle, &info);\n"
                "      if (status == VK_SUBOPTIMAL_KHR)\n"
                "        status = VK_SUCCESS;\n"
                "    } else {\n"
                "      m_dirtySurface = true;\n"
                "    }\n"
                "#else\n"
                "    VkResult status = m_vkd->vkQueuePresentKHR(\n"
                "      m_device->queues().graphics.queueHandle, &info);\n"
                "#endif",
            ),
            (
                "    if (status == VK_SUCCESS) {\n"
                "      PresenterSync& nextSync = m_semaphores.at(m_frameIndex);\n"
                "      waitForSwapchainFence(nextSync);\n\n"
                "      m_acquireStatus = m_vkd->vkAcquireNextImageKHR(m_vkd->device(),\n"
                "        m_swapchain, std::numeric_limits<uint64_t>::max(),\n"
                "        nextSync.acquire, VK_NULL_HANDLE, &m_imageIndex);\n"
                "    }",
                "    if (status == VK_SUCCESS) {\n"
                "      PresenterSync& nextSync = m_semaphores.at(m_frameIndex);\n"
                "      waitForSwapchainFence(nextSync);\n\n"
                "#if defined(__ANDROID__)\n"
                "      if (!gta4GetAndroidNativeWindow() ||\n"
                "          gta4GetAndroidSurfaceGeneration() != m_androidSurfaceGen) {\n"
                "        m_acquireStatus = VK_ERROR_SURFACE_LOST_KHR;\n"
                "        m_dirtySurface = true;\n"
                "      } else {\n"
                "        m_acquireStatus = gta4AcquireNextImageAndroid(\n"
                "          m_vkd, m_swapchain, nextSync.acquire, &m_imageIndex);\n"
                "      }\n"
                "#else\n"
                "      m_acquireStatus = m_vkd->vkAcquireNextImageKHR(m_vkd->device(),\n"
                "        m_swapchain, std::numeric_limits<uint64_t>::max(),\n"
                "        nextSync.acquire, VK_NULL_HANDLE, &m_imageIndex);\n"
                "#endif\n"
                "    }",
            ),
            (
                "  VkResult Presenter::recreateSwapChain() {\n"
                "    VkResult vr;\n\n"
                "    if (m_swapchain)",
                "  VkResult Presenter::recreateSwapChain() {\n"
                "    VkResult vr;\n\n"
                "#if defined(__ANDROID__)\n"
                "    if (!gta4GetAndroidNativeWindow()) {\n"
                "      if (m_swapchain)\n"
                "        destroySwapchain();\n"
                "      if (m_surface)\n"
                "        destroySurface();\n"
                "      return VK_NOT_READY;\n"
                "    }\n"
                "    const uint32_t curGen = gta4GetAndroidSurfaceGeneration();\n"
                "    if (curGen != m_androidSurfaceGen) {\n"
                "      if (m_swapchain)\n"
                "        destroySwapchain();\n"
                "      if (m_surface)\n"
                "        destroySurface();\n"
                "      m_androidSurfaceGen = curGen;\n"
                "    }\n"
                "#endif\n\n"
                "    if (m_swapchain)",
            ),
            (
                "  VkResult Presenter::createSurface() {\n"
                "    VkResult vr = m_surfaceProc(&m_surface);\n\n"
                "    if (vr != VK_SUCCESS)\n"
                "      Logger::err(str::format(\"Presenter: Failed to create Vulkan surface: \", vr));\n\n"
                "    return vr;\n"
                "  }",
                "  VkResult Presenter::createSurface() {\n"
                "#if defined(__ANDROID__)\n"
                "    if (!gta4GetAndroidNativeWindow())\n"
                "      return VK_ERROR_SURFACE_LOST_KHR;\n"
                "#endif\n"
                "    VkResult vr = m_surfaceProc(&m_surface);\n\n"
                "    if (vr != VK_SUCCESS)\n"
                "      Logger::err(str::format(\"Presenter: Failed to create Vulkan surface: \", vr));\n"
                "#if defined(__ANDROID__)\n"
                "    else\n"
                "      m_androidSurfaceGen = gta4GetAndroidSurfaceGeneration();\n"
                "#endif\n\n"
                "    return vr;\n"
                "  }",
            ),
        ],
    )

    # 8. Prefer VK_FORMAT_R8G8B8A8_UNORM over B8G8R8A8_UNORM on Android SurfaceFlinger
    patch_file(
        pres_cpp_path,
        "GTA4_ANDROID_PREFER_RGBA8",
        [
            (
                "    // If the desired format is supported natively, use it\n"
                "    VkFormat fallback = VK_FORMAT_UNDEFINED;",
                "#if defined(__ANDROID__) /* GTA4_ANDROID_PREFER_RGBA8 */\n"
                "    if (format == VK_FORMAT_B8G8R8A8_UNORM)\n"
                "      format = VK_FORMAT_R8G8B8A8_UNORM;\n"
                "#endif\n\n"
                "    // If the desired format is supported natively, use it\n"
                "    VkFormat fallback = VK_FORMAT_UNDEFINED;",
            ),
        ],
    )

    # 9. src/dxvk/shaders/dxvk_present_common.glsl: force opaque alpha (1.0)
    present_common = dxvk_root / "src/dxvk/shaders/dxvk_present_common.glsl"
    was_patched = "GTA4_OPAQUE_PRESENT_ALPHA" in present_common.read_text(encoding="utf-8")
    patch_file(
        present_common,
        "GTA4_OPAQUE_PRESENT_ALPHA",
        [
            (
                "vec4 sc_rgb_to_output(vec4 color) {",
                "vec4 sc_rgb_to_output(vec4 color) {\n"
                "  /* GTA4_OPAQUE_PRESENT_ALPHA: D3D9 X8R8G8B8 backbuffers may contain alpha=0.0 */\n"
                "  color.a = 1.0f;",
            ),
        ],
    )
    if not was_patched:
        for frag_name in (
            "dxvk_present_frag.frag",
            "dxvk_present_frag_blit.frag",
            "dxvk_present_frag_ms.frag",
            "dxvk_present_frag_ms_blit.frag",
        ):
            frag_path = dxvk_root / "src/dxvk/shaders" / frag_name
            if frag_path.exists():
                frag_path.touch()

    # 10. src/dxvk/dxvk_memory.cpp: KGSL Write-Combined BO patch (disable HOST_CACHED on Android)
    patch_file(
        dxvk_root / "src/dxvk/dxvk_memory.cpp",
        "GTA4_ANDROID_NO_HOST_CACHED_BO",
        [
            (
                "#include <algorithm>\n"
                "#include <iomanip>",
                "#include <algorithm>\n"
                "#include <cstdlib>\n"
                "#include <iomanip>",
            ),
            (
                "    Logger::info(str::format(\"Memory type mask for buffer resources: \"\n"
                "      \"0x\", std::hex, m_globalBufferMemoryTypes, \", usage: 0x\", m_globalBufferUsageFlags));",
                "#if defined(__ANDROID__) /* GTA4_ANDROID_NO_HOST_CACHED_BO */\n"
                "    const char* allowCachedBuf = std::getenv(\"GTA4_ALLOW_HOST_CACHED_VK_MEM\");\n"
                "    if (!allowCachedBuf || allowCachedBuf[0] != '1') {\n"
                "      uint32_t cachedMask = 0u;\n"
                "      for (uint32_t i = 0; i < m_memTypeCount; i++) {\n"
                "        if (m_memTypes[i].properties.propertyFlags & VK_MEMORY_PROPERTY_HOST_CACHED_BIT)\n"
                "          cachedMask |= (1u << i);\n"
                "      }\n"
                "      if (m_globalBufferMemoryTypes & ~cachedMask)\n"
                "        m_globalBufferMemoryTypes &= ~cachedMask;\n"
                "    }\n"
                "#endif\n\n"
                "    Logger::info(str::format(\"Memory type mask for buffer resources: \"\n"
                "      \"0x\", std::hex, m_globalBufferMemoryTypes, \", usage: 0x\", m_globalBufferUsageFlags));",
            ),
            (
                "    if (m_device->perfHints().preferCachedMemory) {\n"
                "      m_memTypesByPropertyFlags[hostCoherentIndex] = m_memTypesByPropertyFlags[hostCachedIndex];\n"
                "      m_memTypesByPropertyFlags[hostVisibleVramIndex] = m_memTypesByPropertyFlags[hostCachedIndex];\n"
                "    }",
                "    if (m_device->perfHints().preferCachedMemory) {\n"
                "      m_memTypesByPropertyFlags[hostCoherentIndex] = m_memTypesByPropertyFlags[hostCachedIndex];\n"
                "      m_memTypesByPropertyFlags[hostVisibleVramIndex] = m_memTypesByPropertyFlags[hostCachedIndex];\n"
                "    }\n\n"
                "#if defined(__ANDROID__) /* GTA4_ANDROID_NO_HOST_CACHED_BO */\n"
                "    const char* allowCached = std::getenv(\"GTA4_ALLOW_HOST_CACHED_VK_MEM\");\n"
                "    if (!allowCached || allowCached[0] != '1') {\n"
                "      uint32_t cachedTypeMask = 0u;\n"
                "      uint32_t uncachedCoherentMask = 0u;\n"
                "      for (uint32_t j = 0; j < m_memTypeCount; j++) {\n"
                "        VkMemoryPropertyFlags tf = m_memTypes[j].properties.propertyFlags;\n"
                "        if (tf & VK_MEMORY_PROPERTY_HOST_CACHED_BIT) {\n"
                "          cachedTypeMask |= (1u << j);\n"
                "        } else if ((tf & (VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT))\n"
                "                      == (VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)) {\n"
                "          uncachedCoherentMask |= (1u << j);\n"
                "        }\n"
                "      }\n"
                "      if (cachedTypeMask && uncachedCoherentMask) {\n"
                "        for (uint32_t i = 0; i < m_memTypesByPropertyFlags.size(); i++) {\n"
                "          uint32_t stripped = m_memTypesByPropertyFlags[i] & ~cachedTypeMask;\n"
                "          if (!stripped && m_memTypesByPropertyFlags[i]) {\n"
                "            uint32_t baseIdx = i & ~uint32_t(VK_MEMORY_PROPERTY_HOST_CACHED_BIT);\n"
                "            stripped = m_memTypesByPropertyFlags[baseIdx] & ~cachedTypeMask;\n"
                "            if (!stripped)\n"
                "              stripped = uncachedCoherentMask;\n"
                "          }\n"
                "          m_memTypesByPropertyFlags[i] = stripped;\n"
                "        }\n"
                "        Logger::info(str::format(\"Android KGSL coherency guard: disabled HOST_CACHED memory types (cached=0x\",\n"
                "          std::hex, cachedTypeMask, \" -> uncached=0x\", uncachedCoherentMask, \")\"));\n"
                "      }\n"
                "    }\n"
                "#endif",
            ),
        ],
    )
    patch_fold8(dxvk_root / "src")
    patch_fold8_clock(dxvk_root / "src")
    patch_android_skipped_present(dxvk_root / "src")
    patch_android_acquire(dxvk_root / "src")
    patch_android_window(dxvk_root / "src")
    patch_frame_events(dxvk_root / "src")
    import fold8_rotation
    fold8_rotation.apply(dxvk_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
