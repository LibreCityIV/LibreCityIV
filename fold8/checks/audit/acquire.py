"""Run the Android DXVK presenter from FOLD8_ANDROID_DXVK. Exit 1: regression, 2: invalid probe."""
import os
from pathlib import Path
from string import Template
import subprocess
import sys
import tempfile


def method(source, signature):
    if source.count(signature) != 1:
        raise ValueError(f"expected one {signature}")
    start = source.index(signature)
    return source[start:source.index("\n  }", start) + 4]


def harness(src):
    dx = (src / "dxvk/dxvk_presenter.cpp").read_text()
    header = (src / "dxvk/dxvk_presenter.h").read_text()
    d3d = (src / "d3d9/d3d9_swapchain.cpp").read_text()
    submit = method(d3d, "void D3D9SwapChainEx::PresentImage(")
    start = submit.index("if (", submit.index("->acquireNextImage("))
    guard = submit[start:submit.index("VkRect2D srcRect", start)].strip()
    present = method(dx, "VkResult Presenter::presentImage(")
    # Supply a fake VkPresentInfo and omit only the frame statistics queue
    # between submission and pre-acquiring the next frame.
    start = present.index("    VkResult status = VK_ERROR_SURFACE_LOST_KHR;")
    queue = present[present.rindex("#if defined(__ANDROID__)", 0, start):
                    present.index("    // Add frame to waiter queue", start)]
    finish = present[present.index("    // On a successful present", start):present.rindex("}")]
    methods = "\n".join(method(dx, name + "(") for name in (
        "VkResult Presenter::acquireNextImage", "VkResult Presenter::recreateSwapChain",
        "void Presenter::updateSwapChain", "VkResult Presenter::softError",
        "void Presenter::waitForSwapchainFence", "void Presenter::destroyResources",
        "void Presenter::destroySwapchain", "void Presenter::destroySurface"))
    ref = ""
    if "struct Fold8WindowRef {" in dx:
        ref = "#define FOLD8_WINDOW_API 1\n" + method(dx, "struct Fold8WindowRef {") + ";"
        ref += "\n" + method(dx, 'extern "C" __attribute__((visibility("default"))) int gta4_dxvk_window_api_v1()')
    return CPP.substitute(helper=method(dx, "static VkResult gta4AcquireNextImageAndroid("),
                          sync=method(header, "struct PresenterSync {"), methods=methods,
                          guard=guard, queue=queue, finish=finish, ref=ref)


CPP = Template(r"""
#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <functional>
#include <future>
#include <mutex>
#include <optional>
#include <stdexcept>
#include <string_view>
#include <thread>
#include <utility>
#include <vector>
#define __ANDROID__ 1
#define CHECK(c) do { if (!(c)) { std::fprintf(stderr, "Presenter regression: %s\n", #c); std::exit(1); } } while (0)
using VkResult = int;
using VkSemaphore = int;
using VkSwapchainKHR = int;
using VkFence = int;
using VkBool32 = int;
enum { VK_NULL_HANDLE = 0, VK_FALSE = 0, VK_TRUE = 1, VK_SUCCESS = 0, VK_NOT_READY = 1,
       VK_TIMEOUT = 2, VK_SUBOPTIMAL_KHR = 1000001003, VK_ERROR_OUT_OF_DATE_KHR = -1000001004,
       VK_ERROR_SURFACE_LOST_KHR = -1000000000, VK_ERROR_OUT_OF_HOST_MEMORY = -1,
       VK_ERROR_OUT_OF_DEVICE_MEMORY = -2, VK_ERROR_DEVICE_LOST = -4,
       VK_ERROR_PRESENT_TIMING_QUEUE_FULL_EXT = -5, VK_LATENCY_MARKER_PRESENT_END_NV = 6 };
template<class T> using Rc = T*;
namespace str { template<class... T> const char* format(T...) { return ""; } }
namespace Logger {
    void info(const char* text) {
        static bool logged = false;
        if (*text && !std::exchange(logged, true)) std::puts(text);
    }
    void err(const char*) { std::exit(1); }
}
bool window = true;
uint32_t generation = 1;
bool gta4GetAndroidNativeWindow() { return window; }
uint32_t gta4GetAndroidSurfaceGeneration() { return generation; }
int leases = 0;
void* borrowWindow(uint32_t* gen) {
    if (!window) return nullptr;
    ++leases;
    *gen = generation;
    return &window;
}
void dropWindow(void* w) { CHECK(leases > 0 && w == &window); --leases; }
void* gta4PresenterSym(std::string_view name) {
    if (name == "gta4_android_acquire_window_v1") return reinterpret_cast<void*>(borrowWindow);
    if (name == "gta4_android_release_window_v1") return reinterpret_cast<void*>(dropWindow);
    return nullptr;
}
$ref
namespace vk {
struct DeviceFn {
    int attempts = 0, timeouts = 0, changeAt = 0, presents = 0;
    int waits = 0, resets = 0, idles = 0, destroyed = 0;
    VkResult status = VK_SUCCESS, result = VK_SUCCESS, presentResult = VK_SUCCESS;
    uint32_t nextIndex = 1;
    std::array<bool, 3> signaled{};
    // The fake finishes the acquire signal on return. Track the owning
    // chain until the graphics wait or retirement of an unused pre-acquire.
    std::array<int, 3> acquired{};
    int consumed = 0, retired = 0;
    std::array<bool, 5> graphicsBusy{};
    std::array<int, 5> releases{};
    std::function<void(std::string_view)> enter = [](auto) {};
    void plan(int delay, VkResult outcome, uint32_t index = 1) {
        attempts = 0; timeouts = delay; result = outcome; nextIndex = index;
    }
    int device() { return 1; }
    int instance() { return 1; }
    VkResult getDeviceStatus() { return status; }
    VkResult vkAcquireNextImageKHR(int, int chain, uint64_t ns, int sem, int fence, uint32_t* index) {
#ifdef FOLD8_WINDOW_API
        CHECK(leases > 0);
#endif
        CHECK(chain && ns == 50000000 && (sem == 1 || sem == 2) && !fence);
        CHECK(!acquired.at(sem) && !graphicsBusy.at(sem) && !signaled.at(sem) && ++attempts <= 40);
        enter("acquire");
        if (attempts == changeAt) { ++generation; changeAt = 0; }
        if (attempts <= timeouts) return VK_TIMEOUT;
        if (result == VK_SUCCESS || result == VK_SUBOPTIMAL_KHR) {
            acquired.at(sem) = chain;
            *index = nextIndex;
        }
        return result;
    }
    struct Queues { struct { int queueHandle; } graphics; };
    Queues queues() { return {}; }
    VkResult vkQueuePresentKHR(int, int* fence) {
#ifdef FOLD8_WINDOW_API
        CHECK(leases > 0);
#endif
        CHECK(!signaled.at(*fence));
        enter("queue-present");
        // An allocation failure can leave the presentation unqueued.
        signaled.at(*fence) = presentResult != VK_ERROR_OUT_OF_HOST_MEMORY
                           && presentResult != VK_ERROR_OUT_OF_DEVICE_MEMORY;
        ++presents;
        return presentResult;
    }
    VkResult vkWaitForFences(int, int n, const int* fence, int, uint64_t) {
        CHECK(n == 1 && signaled.at(*fence));
        enter("present-fence");
        graphicsBusy.at(*fence) = false;
        graphicsBusy.at(*fence + 2) = false;
        ++waits;
        return VK_SUCCESS;
    }
    VkResult vkResetFences(int, int n, const int* fence) {
        CHECK(n == 1 && std::exchange(signaled.at(*fence), false));
        ++resets;
        return VK_SUCCESS;
    }
    void waitForIdle() {
        enter("teardown-idle");
        graphicsBusy.fill(false);
        ++idles;
    }
    void vkDestroySemaphore(int, int sem, void*) {
        CHECK(!graphicsBusy.at(sem));
        if (sem < 3 && acquired.at(sem)) {
            CHECK(std::exchange(acquired.at(sem), 0) == destroyed + 1);
            ++retired;
        }
        CHECK(++releases.at(sem) == destroyed + 1);
    }
    void vkDestroyFence(int, int fence, void*) { CHECK(!signaled.at(fence)); }
    void vkDestroySwapchainKHR(int, int chain, void*) {
        CHECK(chain == ++destroyed);
        for (int sem = 1; sem <= 4; ++sem) CHECK(releases.at(sem) == destroyed);
    }
    void vkDestroySurfaceKHR(int, int, void*) {}
    struct Features { bool extHdrMetadata; };
    Features features() { return {}; }
    void vkSetHdrMetadataEXT(...) { std::exit(2); }
    void vkSetLatencySleepModeNV(...) { std::exit(2); }
};
}
$helper

// No background thread advances these predicates in the fixture.
struct Gate {
    struct Blocked {};
    template<class L, class F> void wait(L&, F predicate) {
        if (!predicate()) throw Blocked{};
    }
    template<class F> static bool run(F call) {
        try { call(); } catch (Blocked) { return false; }
        return true;
    }
    void notify_one() {}
};
$sync;
struct PresenterTimingInfo { uint64_t frameIntervalNs = 0; };
struct DxvkImage {};
struct Presenter {
    vk::DeviceFn driver;
    vk::DeviceFn *m_device = &driver, *m_vkd = &driver, *m_vki = &driver;
    Gate m_surfaceCond, m_frameDrain;
    std::mutex m_surfaceMutex, m_timingMutex, m_frameMutex;
    uint32_t m_androidSurfaceGen = generation, m_frameIndex = 0, m_imageIndex = 0;
    int m_frameQueuePopId = 0, m_frameQueuePushId = 0, m_reportQueueAddId = 0;
    int m_surface = 1, m_swapchain = VK_NULL_HANDLE;
    int creates = 0;
    VkResult m_acquireStatus = VK_NOT_READY;
    bool m_presentPending = false, m_presentRepaint = false, m_dirtySwapchain = false;
    bool m_dirtySurface = false, m_androidDrainGraphics = false;
    bool m_hasSwapchainMaintenance1 = true, m_hasGamescopeFenceSignalBug = false, m_hasNvidiaFenceSignalBug = false;
    std::vector<PresenterSync> m_semaphores;
    DxvkImage images[2];
    std::vector<Rc<DxvkImage>> m_images;
    VkResult createSurface() { m_surface = 1; m_androidSurfaceGen = generation; return VK_SUCCESS; }
    VkResult createSwapChain() {
        CHECK(!m_swapchain && m_surface && m_semaphores.empty());
        m_swapchain = ++creates;
        m_frameIndex = m_imageIndex = 0;
        m_images = {images, images + 1};
        m_semaphores = {{1, 3, 1}, {2, 4, 2}};
        return VK_SUCCESS;
    }
    void setLatencyMarker(int, int) {}
    // Unused optional features in the unmodified acquire method.
    bool m_hdrMetadataDirty = false, m_latencySleepSupported = false;
    int *m_hdrMetadata = nullptr, m_presentMode = 0, m_preferredSyncInterval = 1;
    struct Sleep { bool lowLatencyMode; uint32_t minimumIntervalUs; };
    std::optional<Sleep> m_latencySleepMode;
    std::atomic<bool> m_latencySleepModeDirty{false};
    bool m_hasPresentId = false, m_hasPresentWait = false, m_hasIncrementalPresent = false;
    bool m_calibrationFailed = false, m_calibrationWarned = false;
    std::optional<int> m_timingDomains, m_timingDisplayInfo;
    PresenterTimingInfo m_timingMode{};
    int m_foldClock = 0;
    std::vector<int> m_dynamicModes;
    VkResult acquireNextImage(PresenterSync&, Rc<DxvkImage>&);
    VkResult recreateSwapChain();
    VkResult softError(VkResult);
    void updateSwapChain();
    void waitForSwapchainFence(PresenterSync&);
    void destroySwapchain();
    void destroySurface();
    void destroyResources();
    VkResult complete(const PresenterSync& submitted) {
        CHECK(m_presentPending);
        PresenterSync& currSync = m_semaphores.at(m_frameIndex);
        // D3D9 submits the blit before it queues the present. The graphics
        // submission can still own the render-finished semaphore on failure.
        CHECK(submitted.acquire == currSync.acquire && submitted.present == currSync.present);
        CHECK(std::exchange(driver.acquired.at(submitted.acquire), 0) == m_swapchain);
        ++driver.consumed;
        CHECK(!std::exchange(driver.graphicsBusy.at(submitted.acquire), true));
        CHECK(!std::exchange(driver.graphicsBusy.at(submitted.present), true));
        int info = currSync.fence, latencyFrameId = 0, frameId = 1;
        struct { bool presentStageQueries = false; } timingInfo;
        $queue
        $finish
    }
};
$methods

bool dispatch(VkResult status) {
    $guard
        return true;
    }
    return false;
}

void retry(Presenter& p) {
    PresenterSync sync{};
    Rc<DxvkImage> image = nullptr;
    auto& d = p.driver;
    d.plan(0, VK_SUCCESS, 0);
    CHECK(dispatch(p.acquireNextImage(sync, image)) && p.m_presentPending);
    CHECK(d.attempts == 1 && image == &p.images[0] && sync.acquire && !sync.fenceSignaled);
    // A successful present may pre-acquire a SUBOPTIMAL image. Consume it
    // on the next frame without acquiring twice on the same semaphore.
    d.presentResult = VK_SUBOPTIMAL_KHR;
    d.plan(0, VK_SUBOPTIMAL_KHR, 1);
    CHECK(p.complete(sync) == VK_SUCCESS && !p.m_presentPending && d.attempts == 1);
    d.plan(40, VK_TIMEOUT);
    CHECK(dispatch(p.acquireNextImage(sync, image)) && p.m_presentPending);
    CHECK(!d.attempts && image == &p.images[1] && sync.acquire);
    CHECK(p.complete(sync) == VK_SUCCESS && !p.m_presentPending && d.attempts == 40);
}

void trial(const char* name, bool existing, int delay, VkResult result, VkResult expected,
           int changeAt = 0) {
    Presenter p;
    auto& d = p.driver;
    if (existing) {
        CHECK(p.createSwapChain() == VK_SUCCESS);
        p.m_imageIndex = 1; // stale image from a previous frame
        p.m_semaphores[0].fenceSignaled = d.signaled[1] = true;
    }
    d.plan(delay, result, existing ? 0 : 1);
    d.changeAt = changeAt;
    PresenterSync sync{99, 99, 99, VK_TRUE};
    Rc<DxvkImage> image = &p.images[existing ? 1 : 0];
    VkResult status = p.acquireNextImage(sync, image);
    int attempts = d.attempts;
    bool before = p.m_presentPending, dispatched = dispatch(status);
    if (dispatched) {
        CHECK(sync.acquire == 1 && !sync.fenceSignaled && image == &p.images[existing ? 0 : 1]);
        d.plan(40, VK_TIMEOUT);
        CHECK(p.complete(sync) == VK_SUCCESS && d.attempts == 40 && p.m_acquireStatus == VK_NOT_READY);
    }
    bool after = p.m_presentPending;
    CHECK(d.presents == int(dispatched));
    CHECK(p.creates == 1 && d.waits == int(existing));
    bool next = Gate::run([&] { retry(p); });
    bool destroy = Gate::run([&] { p.destroyResources(); });
    std::printf("%s attempts=%d result=%d d3d9_dispatch=%d pending=%d->%d next_acquire=%d destroy=%d image_returned=%d\n",
        name, attempts, status, dispatched, before, after, next, destroy, image != nullptr);
    CHECK(attempts == (changeAt ? changeAt : std::min(40, delay + 1)) && status == expected);
    CHECK(dispatched == (expected == VK_SUCCESS) && before == dispatched && !after);
    if (!dispatched) CHECK(!image && !sync.acquire && !sync.present && !sync.fence && !sync.fenceSignaled);
    CHECK(next && destroy && !p.m_swapchain && !p.m_surface && !p.m_presentPending);
    CHECK(p.creates == 1 + int(changeAt != 0) && d.destroyed == p.creates);
    CHECK(!d.idles && d.waits == d.resets && d.waits == d.presents + int(existing));
    CHECK(!leases);
}

void teardownAfterTimeout() {
    Presenter p;
    PresenterSync sync{};
    Rc<DxvkImage> image = nullptr;
    p.driver.plan(40, VK_TIMEOUT);
    for (int i = 0; i < 2; ++i) {
        p.driver.attempts = 0;
        CHECK(p.acquireNextImage(sync, image) == VK_NOT_READY && !image && !p.m_presentPending);
        CHECK(p.creates == 1 && p.driver.attempts == 40 && !p.driver.presents);
    }
    p.destroyResources();
    CHECK(!p.m_swapchain && !p.m_surface && p.driver.destroyed == 1 && !p.driver.waits);
    window = false;
    CHECK(p.acquireNextImage(sync, image) == VK_NOT_READY && !image && !p.m_presentPending);
    window = true;
    p.driver.status = VK_ERROR_DEVICE_LOST;
    CHECK(p.acquireNextImage(sync, image) == VK_ERROR_DEVICE_LOST && !image && !p.m_presentPending);
    CHECK(p.creates == 1);
    p.destroyResources();
    std::puts("repeated timeouts, immediate teardown, missing window and lost device: OK");
}

// A driver call that never returns is different from a returned VK_TIMEOUT.
// Hold it until the test observes ownership, then let the driver return.
template<class Call>
void hold(Presenter& p, std::string_view stage, Call call) {
    std::promise<void> entered, resume;
    auto reached = entered.get_future(), proceed = resume.get_future();
    bool armed = true;
    p.driver.enter = [&](auto name) {
        if (stage == name && std::exchange(armed, false)) {
            entered.set_value();
            proceed.wait();
        }
    };
    std::thread worker(call);
    CHECK(reached.wait_for(std::chrono::seconds(2)) == std::future_status::ready);
    CHECK(p.m_swapchain && !p.driver.destroyed && !p.driver.idles);
    CHECK(leases == int(stage != "teardown-idle"));
    std::printf("held=%s leases=%d destroyed=0\n", stage.data(), leases);
    window = false;
    ++generation;
    resume.set_value();
    worker.join();
    p.driver.enter = [](auto) {};
    CHECK(!leases);
}

void cancelAndRestart(std::string_view stage) {
    Presenter p;
    PresenterSync sync{};
    Rc<DxvkImage> image = nullptr;
    auto& d = p.driver;
    if (stage == "acquire") {
        d.plan(40, VK_TIMEOUT);
        hold(p, stage, [&] { CHECK(p.acquireNextImage(sync, image) == VK_NOT_READY); });
        CHECK(d.attempts == 1 && !image && !sync.acquire && !d.presents);
    } else {
        CHECK(dispatch(p.acquireNextImage(sync, image)));
        // Teardown must wait for the pending submission before touching its resources.
        CHECK(!Gate::run([&] { p.destroyResources(); }) && !d.destroyed);
        if (stage == "teardown-idle") {
            window = false;
            CHECK(p.complete(sync) == VK_ERROR_SURFACE_LOST_KHR && !d.presents);
            hold(p, stage, [&] { p.destroyResources(); });
            CHECK(d.idles == 1 && !d.waits);
        } else {
            if (stage == "present-fence")
                p.m_semaphores[1].fenceSignaled = d.signaled[2] = true;
            hold(p, stage, [&] { CHECK(p.complete(sync) == VK_SUCCESS); });
            CHECK(d.presents == 1 && d.attempts == 1 && p.m_dirtySurface);
            // A present waiter still owns its frame, even after submission returned.
            ++p.m_frameQueuePushId;
            CHECK(!Gate::run([&] { p.destroyResources(); }) && !d.destroyed);
            ++p.m_frameQueuePopId;
        }
    }
    CHECK(!p.m_presentPending);
    p.destroyResources();
    CHECK(d.destroyed == 1 && !p.m_surface && !p.m_swapchain && !leases);
    window = true;
    retry(p);
    CHECK(p.m_androidSurfaceGen == generation && p.creates == 2);
    p.destroyResources();
    CHECK(d.destroyed == 2 && !leases && d.waits == d.resets);
}

void revokeDuringSuccess(VkResult result, bool preAcquire, bool replaceImmediately) {
    Presenter p;
    auto& d = p.driver;
    PresenterSync sync{};
    Rc<DxvkImage> image = nullptr;
    if (preAcquire) CHECK(dispatch(p.acquireNextImage(sync, image)));
    d.plan(0, result, 1);
    hold(p, "acquire", [&] {
        if (preAcquire) CHECK(p.complete(sync) == VK_SUCCESS);
        else CHECK(dispatch(p.acquireNextImage(sync, image)) && image == &p.images[1]);
    });
    CHECK(d.attempts == 1 && p.m_androidSurfaceGen != generation);
    CHECK(p.m_presentPending == !preAcquire && p.m_acquireStatus == VK_SUCCESS);
    // Reuse the same window address with a new generation before the queued
    // work runs, or leave a gap where no window can be borrowed.
    if (replaceImmediately) { window = true; ++generation; }
    if (!preAcquire) CHECK(p.complete(sync) == VK_ERROR_SURFACE_LOST_KHR);
    CHECK(!p.m_presentPending && d.presents == int(preAcquire) && d.consumed == 1);
    if (!replaceImmediately) {
        CHECK(p.acquireNextImage(sync, image) == VK_NOT_READY && !image && !sync.acquire);
        window = true;
        ++generation;
    }
    // The first acquire on the replacement must actually call the driver.
    retry(p);
    CHECK(p.creates == 2 && d.destroyed == 1 && p.m_androidSurfaceGen == generation);
    CHECK(d.consumed == 3 && d.retired == int(preAcquire) && d.idles == int(!preAcquire));
    p.destroyResources();
    CHECK(d.destroyed == 2 && !leases && d.waits == d.resets && d.waits == d.presents);
    std::printf("revoked result=%d pre_acquire=%d immediate=%d consumed=%d retired=%d\n",
        result, preAcquire, replaceImmediately, d.consumed, d.retired);
}

enum class Recovery { Retry, Teardown, Revoke };

void failedPresent(VkResult error, bool queued, Recovery recovery) {
    Presenter p;
    auto& d = p.driver;
    PresenterSync sync{};
    Rc<DxvkImage> image = nullptr;
    CHECK(dispatch(p.acquireNextImage(sync, image)));
    d.presentResult = error;
    auto submit = [&] { CHECK(p.complete(sync) == error); };
    if (recovery == Recovery::Revoke) {
        hold(p, "queue-present", submit);
        window = true;
        ++generation;
    } else {
        submit();
    }
    CHECK(!p.m_presentPending && !leases && d.consumed == 1);
    CHECK(p.m_semaphores[0].fenceSignaled == queued && d.signaled.at(sync.fence) == queued);
    CHECK(d.presents == 1 && !d.idles && !d.waits);
    std::printf("present=%d queued=%d drain=%d teardown=%d revoke=%d\n", error, queued, p.m_androidDrainGraphics,
        recovery == Recovery::Teardown, recovery == Recovery::Revoke);
    if (recovery == Recovery::Teardown) {
        p.destroyResources();
        p.destroyResources();
        CHECK(d.destroyed == 1 && !p.m_androidDrainGraphics && !leases);
    }
    // Either explicit destruction or the next acquire must retire the old chain once.
    retry(p);
    p.destroyResources();
    CHECK(d.idles == int(!queued) && d.waits == int(queued) + 2 && d.resets == d.waits);
    CHECK(d.destroyed == 2 && !p.m_androidDrainGraphics && !leases);
}

int main() try {
#ifdef FOLD8_WINDOW_API
    CHECK(gta4_dxvk_window_api_v1() == 1);
#endif
    trial("success@40", false, 39, VK_SUCCESS, VK_SUCCESS);
    trial("timeout*40", false, 40, VK_TIMEOUT, VK_NOT_READY);
    trial("old/success@40", true, 39, VK_SUCCESS, VK_SUCCESS);
    trial("old/timeout*40", true, 40, VK_TIMEOUT, VK_NOT_READY);
    trial("not-ready", false, 0, VK_NOT_READY, VK_NOT_READY);
    trial("old/not-ready", true, 0, VK_NOT_READY, VK_NOT_READY);
    trial("suboptimal", false, 0, VK_SUBOPTIMAL_KHR, VK_SUCCESS);
    trial("old/suboptimal@40", true, 39, VK_SUBOPTIMAL_KHR, VK_SUCCESS);
    trial("window-changed", false, 40, VK_TIMEOUT, VK_NOT_READY, 3);
    trial("window-changed@40", false, 40, VK_TIMEOUT, VK_NOT_READY, 40);
    teardownAfterTimeout();
    for (auto stage : {"acquire", "queue-present", "present-fence", "teardown-idle"})
        cancelAndRestart(stage);
    for (auto result : {VK_SUCCESS, VK_SUBOPTIMAL_KHR})
        for (bool preAcquire : {false, true})
            for (bool replace : {false, true})
                revokeDuringSuccess(result, preAcquire, replace);
    for (auto recovery : {Recovery::Retry, Recovery::Teardown, Recovery::Revoke}) {
        failedPresent(VK_ERROR_SURFACE_LOST_KHR, true, recovery);
        failedPresent(VK_ERROR_OUT_OF_DATE_KHR, true, recovery);
        failedPresent(VK_ERROR_OUT_OF_HOST_MEMORY, false, recovery);
        failedPresent(VK_ERROR_OUT_OF_DEVICE_MEMORY, false, recovery);
    }
    CHECK(!leases);
    return 0;
} catch (Gate::Blocked) {
    std::fprintf(stderr, "Presenter would block without a pending submission\n");
    return 1;
} catch (const std::out_of_range&) {
    std::fprintf(stderr, "Invalid swapchain index\n");
    return 1;
}
""")


def main():
    try:
        code = harness(Path(os.environ["FOLD8_ANDROID_DXVK"]) / "src")
        with tempfile.TemporaryDirectory(prefix="fold8-acquire-") as work:
            exe = Path(work) / "acquire"
            subprocess.run(["clang++", "-std=c++17", "-pthread", "-x", "c++", "-", "-o", exe],
                           input=code, text=True, check=True, timeout=30)
            result = subprocess.run([exe], timeout=5)
            if result.returncode not in (0, 1):
                result.check_returncode()
            return result.returncode
    except (KeyError, ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f"Invalid acquire probe: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
