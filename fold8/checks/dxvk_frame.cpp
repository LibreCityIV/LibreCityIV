// CPU-only WSI probe. The generated include contains methods from the local pin.
#include "fold8_frame_dxvk.h"
#include <cassert>
#include <chrono>
#include <string_view>
#include <vector>

#undef VK_NULL_HANDLE
#undef VK_TRUE
#undef VK_FALSE
static std::string_view mode;
static unsigned lookups, hellos;
static thread_local uint64_t ticket;
static thread_local uint32_t windowId;
static std::vector<EventV1> events;

static uint64_t receive(const EventV1* e) {
  assert(e->size == sizeof(*e) && (e->flags & FOLD8_FRAME_DXVK));
  if (e->kind == FOLD8_FRAME_HELLO) {
    ++hellos;
    return mode == "on" ? 1 : mode == "invalid" ? 2 : 0;
  }
  assert(mode == "on");
  events.push_back(*e);
  if (e->kind != FOLD8_FRAME_CAPTURE) return 0;
  assert(ticket && e->swapchain);
  return windowId == e->window ? ticket : 0;
}

namespace dxvk {
  static void* gta4PresenterSym(std::string_view name) {
    assert(name == "gta4_android_frame_v1");
    ++lookups;
    return mode == "missing" ? nullptr : reinterpret_cast<void*>(receive);
  }
  struct high_resolution_clock {
    static uint64_t get_counter() { return 1000000000; }
    static auto get_time_from_counter(uint64_t t) { return std::chrono::nanoseconds(t); }
    template<class T> static uint64_t get_ticks(T t) { return t.count(); }
  };
}

namespace fake {
  using dxvk::fold8Event;
  using dxvk::fold8FrameHook;
  using dxvk::Fold8FrameEvents;
  namespace Logger { void warn(const char*) { assert(false); } }
  struct PresenterTimingFeedback { uint64_t frameId, presentTimeLocal, presentTimeHost; };
  struct PresenterTimingInfo {
    uint64_t frameIntervalNs = 33333333, timeDomainId = 9;
    uint32_t presentStage = 4;
    bool relativeTiming = false, absoluteTiming = true;
    PresenterTimingFeedback lastReport = {20, 999000000, 0}, reference = {};
  };
}
#include "frame.inc"

namespace fake {
namespace env { bool isWineVulkan() { return false; } }

struct Calibration {
  bool m_calibrationFailed = false, m_calibrationWarned = false;
  Calibration *m_vkd = this, *m_device = this;
  struct { VkDriverId driverID = VK_DRIVER_ID_MESA_TURNIP; } vk12;
  auto& properties() { return *this; }
  auto device() { return this; }
  unsigned calls = 0, failAt = 0, preciseAt = 0;
  VkResult vkGetCalibratedTimestampsKHR(Calibration*, uint32_t, const VkCalibratedTimestampInfoKHR*,
                                        uint64_t* times, uint64_t* deviation) {
    // Turnip can overwrite part of the output even when a clock read fails.
    times[0] = ++calls;
    if (calls == failAt) return VK_ERROR_OUT_OF_HOST_MEMORY;
    times[1] = calls;
    *deviation = calls == preciseAt ? 1000 : 2000000;
    return VK_SUCCESS;
  }
#include "calibration.inc"
};

static void checkCalibration() {
  VkCalibratedTimestampInfoKHR info[2] = {};
  uint64_t times[2] = {};
  for (unsigned attempt = 1; attempt <= 5; ++attempt) {
    Calibration c;
    c.failAt = attempt;
    assert(c.getCalibratedTimestamps(2, info, times) == VK_ERROR_OUT_OF_HOST_MEMORY);
    assert(c.calls == attempt);
  }
  for (unsigned precise : {1u, 3u, 0u}) {
    Calibration c;
    c.preciseAt = precise;
    assert(c.getCalibratedTimestamps(2, info, times) == VK_SUCCESS);
    assert(c.calls == (precise ? precise : 5) && times[0] == c.calls && times[1] == c.calls);
  }
}

static void run() {
  checkCalibration();
  const bool on = mode == "on";
  generation = 7;
  Presenter p;
  auto& d = p.driver;
  auto frame = [&](uint64_t token, uint64_t id, bool revoke = false, bool mismatch = false,
                   bool hasId = true, int result = VK_SUCCESS) {
    events.clear();
    PresenterSync sync{};
    Rc<DxvkImage> image = nullptr;
    ticket = token;
    windowId = generation + mismatch;
    assert(dispatch(p.acquireNextImage(sync, image)));
    ticket = 0;
    const bool linked = on && !mismatch;
    assert(sync.foldTicket == (linked ? token : 0) && !leases);
    if (revoke) generation += 2;  // publish the same address with a new generation
    const auto calls = d.presents;
    p.raw = id;
    p.m_hasPresentId = hasId;
    d.presentResult = result;
    d.enter = [&](auto name) {
      if (name == "queue-present" && linked)
        assert(events.size() == 3 && events.back().kind == FOLD8_FRAME_QUEUE);
    };
    // A copy must survive the end of the BEGIN scope. Neither worker has TLS.
    auto cs = std::async(std::launch::async, [cSync = sync] {
      assert(!ticket);
      Cs c;
      c.synchronizeWsi(cSync);
      return c.m_wsiSemaphores;
    });
    std::thread worker([&, copy = cs.get()] {
      assert(!ticket);
      Cs c;
      c.setWsiSemaphores(copy);
      c.submit(false);
      c.submit(true);
      int status = p.complete(copy);
      assert(status == (revoke ? VK_ERROR_SURFACE_LOST_KHR : result == VK_SUBOPTIMAL_KHR ? VK_SUCCESS : result));
    });
    worker.join();
    d.enter = [](auto) {};
    assert(d.presents == calls + !revoke && !leases);
    assert(events.size() == (linked ? (revoke ? 2u : 4u) : on ? 1u : 0u));
    if (on) assert(events[0].kind == FOLD8_FRAME_CAPTURE);
    if (!linked) return;
    assert(events[1].kind == FOLD8_FRAME_SUBMIT && events[1].ticket == token);
    if (revoke) return;
    const auto& q = events[2];
    assert(q.kind == FOLD8_FRAME_QUEUE && q.window == generation && q.ticket == token);
    assert(q.swapchain == events[0].swapchain && q.interval_ns == 33333333);
    assert(bool(q.flags & FOLD8_FRAME_ID) == hasId && q.present_id == (hasId ? id : 0));
    const auto& exit = events.back();
    assert(exit.kind == FOLD8_FRAME_EXIT && exit.ticket == token && (exit.flags & FOLD8_FRAME_RESULT));
    assert(exit.result == result && exit.swapchain == q.swapchain);
  };

  frame(101, 21, false, false, true, VK_SUBOPTIMAL_KHR);
  auto serial = p.m_foldFrames.serial;
  if (on) {
    const auto& q = events[2];
    assert((q.flags & FOLD8_FRAME_DECISION) && q.clock_version == 2 && q.branch == 1);
    assert(q.clock_frame == 21 && q.clock_domain == 9 && q.sample_ns == 1000000000);
    assert(q.target_ns == 1021000000 && q.requested_ns == q.target_ns);
  }
  p.m_timingMode.absoluteTiming = false;
  frame(102, 22);  // pre-acquired image, lastDecision still contains 21
  if (on) assert(!(events[2].flags & FOLD8_FRAME_DECISION) && !events[2].target_ns);
  frame(103, 23, true);
  assert(d.presents == 2);
  // Delayed, batched feedback after revoke still belongs to the old chain.
  std::array<VkPresentStageTimeEXT, 64> times = {};
  times[0] = {4, 42000000};
  VkPastPresentationTimingEXT reports[2] = {};
  reports[0].presentId = 22;
  reports[0].presentStageCount = 1;
  reports[0].pPresentStages = times.data();
  reports[0].timeDomain = VK_TIME_DOMAIN_PRESENT_STAGE_LOCAL_EXT;
  reports[0].timeDomainId = 9;
  reports[0].reportComplete = 1;
  reports[1].presentId = 21;
  VkPastPresentationTimingPropertiesEXT props = {};
  props.timeDomainsCounter = 1ull << 40;
  props.presentationTimingCount = 2;
  props.pPresentationTimings = reports;
  events.clear();
  p.m_foldFrames.feedback(props, times);
  if (on) {
    assert(events.size() == 2 && events[0].kind == FOLD8_FRAME_FEEDBACK);
    const auto& f = events[0];
    assert(f.ticket == 102 && f.window == 7 && f.swapchain == serial && f.present_id == 22);
    assert(f.stage == 4 && f.stage_time_ns == 42000000 && f.domain_id == 9);
    assert(f.time_domain == VK_TIME_DOMAIN_PRESENT_STAGE_LOCAL_EXT && f.domains_counter == 1ull << 40);
    assert((f.flags & FOLD8_FRAME_COMPLETE) && (f.flags & FOLD8_FRAME_STAGE));
    assert(events[1].ticket == 101 && !(events[1].flags & (FOLD8_FRAME_COMPLETE | FOLD8_FRAME_STAGE)));
  } else assert(events.empty());
  frame(201, 21);  // new window, reused Vulkan id
  if (on) {
    assert(events[2].swapchain != serial);
    // The next query is on the new swapchain. Its batch cannot be
    // correlated using the old map even if a raw id was reused.
    times[1] = {4, 51000000};
    reports[1].presentStageCount = 1;
    reports[1].pPresentStages = &times[1];
    reports[1].reportComplete = 1;
    ++props.timeDomainsCounter;
    p.m_foldFrames.feedback(props, times);
    assert(!events[4].ticket && events[5].ticket == 201);
    assert(events[5].stage_time_ns == 51000000 && events[5].window == 9);
    serial = events[2].swapchain;
  }
  frame(202, 22, false, false, false);
  frame(203, 23, false, true);  // slot formerly owned by 201 must be cleared
  p.m_reportQueueTakeId = 21;
  p.m_timingMode.absoluteTiming = true;
  p.m_timingMode.lastReport = {};
  frame(204, 85);  // displaces 21 from the same chain's 64-entry map
  if (on) {
    assert((events[2].flags & FOLD8_FRAME_DECISION) && !events[2].target_ns && events[2].branch == 9);
    reports[0].presentId = 85;
    p.m_foldFrames.feedback(props, times);
    assert(events[4].ticket == 204 && !events[5].ticket);
  }
  p.m_reportQueueTakeId = 85;
  frame(205, 86, false, false, true, VK_ERROR_OUT_OF_DATE_KHR);
  frame(206, 87, false, false, true, VK_ERROR_SURFACE_LOST_KHR);
  if (on) assert(events[2].swapchain != serial && events[2].window == 9);
  p.destroyResources();
  assert(d.presents == 8 && d.destroyed == 3 && !leases);
  assert(lookups == 1 && hellos == (mode != "missing"));
}
}

int main(int argc, char** argv) {
  assert(argc == 2);
  mode = argv[1];
  fake::run();
}
