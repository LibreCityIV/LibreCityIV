#ifndef FOLD8_FRAME_DXVK_H
#define FOLD8_FRAME_DXVK_H

#include <array>
#include <atomic>
#include <vulkan/vulkan_core.h>

#include "fold8_clock.h"
#include "fold8_frame_event.h"

namespace dxvk {

  Fold8FrameHookV1 fold8FrameHook();

  inline EventV1 fold8Event(uint32_t kind, uint64_t ticket = 0) {
    EventV1 e = {};
    e.size = sizeof(e);
    e.kind = kind;
    e.flags = FOLD8_FRAME_DXVK;
    e.ticket = ticket;
    return e;
  }

  // One presenter, one outstanding acquired image. The WSI command list
  // owns a copy of the slot ticket until the graphics submit runs.
  template<size_t N>
  struct Fold8FrameEvents {
    const Fold8FrameHookV1 hook = fold8FrameHook();
    uint64_t serial = 0;
    uint32_t window = 0;
    struct Link { uint64_t id, ticket; };
    std::array<Link, N> links = {};

    void created(uint32_t generation) {
      if (!hook) return;
      static std::atomic<uint64_t> next{1};
      serial = next.fetch_add(1, std::memory_order_relaxed);
      window = generation;
      links = {};
    }

    uint64_t capture(uint32_t generation) const {
      if (!hook || !serial || window != generation) return 0;
      auto e = fold8Event(FOLD8_FRAME_CAPTURE);
      e.swapchain = serial;
      e.window = generation;
      return hook(&e);
    }

    static void decision(EventV1& e, const FoldPresentClock::Decision& d) {
      e.flags |= FOLD8_FRAME_DECISION;
      e.clock_version = d.version;
      e.clock_frame = d.frameId;
      e.clock_domain = d.domainId;
      e.sample_ns = d.sampleNs;
      e.target_ns = d.targetNs;
      e.branch = uint32_t(d.branch);
    }

    // Prepare under the existing timing lock. This does not imply a call
    // to the driver. Only the subsequent checked QUEUE confirms a link.
    void prepare(EventV1& e, uint64_t id, const VkPresentTimingInfoEXT& timing) {
      e.swapchain = serial;
      e.window = window;
      if (!id) return;
      e.flags |= FOLD8_FRAME_ID;
      e.present_id = id;
      if (!timing.presentStageQueries && !timing.targetTimeDomainPresentStage) return;
      e.flags |= FOLD8_FRAME_TIMING;
      if (timing.flags & VK_PRESENT_TIMING_INFO_PRESENT_AT_RELATIVE_TIME_BIT_EXT)
        e.flags |= FOLD8_FRAME_RELATIVE;
      e.domain_id = timing.timeDomainId;
      e.stage = timing.presentStageQueries;
      e.target_stage = timing.targetTimeDomainPresentStage;
      e.requested_ns = timing.targetTime;
      if (e.stage) links[id % N] = {id, e.ticket};
    }

    void exit(const EventV1& q, int32_t result) const {
      auto e = fold8Event(FOLD8_FRAME_EXIT, q.ticket);
      e.flags |= FOLD8_FRAME_RESULT | (q.flags & FOLD8_FRAME_ID);
      e.window = q.window;
      e.swapchain = q.swapchain;
      e.present_id = q.present_id;
      e.result = result;
      hook(&e);
    }

    // Called under the same timing lock, before any domain recalibration.
    // The pinned presenter reserves one stage per report. A delayed or
    // overwritten report must never inherit the ticket of the newest slot.
    void feedback(const VkPastPresentationTimingPropertiesEXT& props,
                  const std::array<VkPresentStageTimeEXT, N>& stages) const {
      if (!hook || !serial) return;
      for (size_t i = 0; i < props.presentationTimingCount && i < N; ++i) {
        const auto& report = props.pPresentationTimings[i];
        const auto& link = links[report.presentId % N];
        auto e = fold8Event(FOLD8_FRAME_FEEDBACK, link.id == report.presentId ? link.ticket : 0);
        e.swapchain = serial;
        e.window = window;
        e.present_id = report.presentId;
        if (e.present_id) e.flags |= FOLD8_FRAME_ID;
        if (report.reportComplete) e.flags |= FOLD8_FRAME_COMPLETE;
        e.time_domain = uint32_t(report.timeDomain);
        e.domain_id = report.timeDomainId;
        e.domains_counter = props.timeDomainsCounter;
        if (report.presentStageCount == 1 && report.pPresentStages == &stages[i]) {
          e.flags |= FOLD8_FRAME_STAGE;
          e.stage = stages[i].stage;
          e.stage_time_ns = stages[i].time;
        }
        hook(&e);
      }
    }
  };

}
#endif
