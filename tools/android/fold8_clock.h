#pragma once

#include <cstdint>

// One instance per Presenter, protected by m_timingMutex. All values are ns.
// Only the measured Fold8 Turnip FIFO path uses this fallback. Preserve the
// host limiter and Vulkan feedback separately from the display deadline.
struct FoldPresentClock {
  // Stable v2 IDs for deadline_audit.py. None means no call since reset.
  enum class Branch : uint8_t {
    None = 0, Seed = 1, SeedClamp = 2, Regular = 3, Late = 4,
    Early = 5, EarlyClamp = 6, Repeat = 7, ResetInput = 8,
    ResetFeedback = 9, ResetLead = 10,
  };

  // Copy immediately after deadline() under the presenter lock. A repeat
  // returns zero even though the previous successful target is retained.
  struct Decision {
    static constexpr uint8_t version = 2;
    uint64_t frameId = 0;
    uint64_t domainId = 0;
    uint64_t sampleNs = 0;
    uint64_t targetNs = 0;
    Branch branch = Branch::None;
  };

  uint64_t id = 0;
  uint64_t target = 0;
  uint64_t phase = 0;
  uint64_t domain = 0;
  uint64_t retryAfter = 0;
  Decision lastDecision;

  void resetPhase() {
    id = target = phase = domain = 0;
    lastDecision = {};
  }

  uint64_t deadline(uint64_t frame, uint64_t now, uint64_t period,
                    uint64_t domainId, uint64_t reportId, uint64_t reported) {
    auto record = [&](Branch branch, uint64_t result) {
      lastDecision = {frame, domainId, now, result, branch};
      return result;
    };
    // Don't infer the epoch from the frame number. Require recent evidence
    // that local display times are in Android's monotonic clock domain.
    // Start only on a fresh pair. Once established, permit a short gap in
    // feedback (one DXVK report queue, ~2.13 s) while submits continue.
    // Turnip can retain the previous Android timestamp on a targetless frame.
    if (period != 33333333 || now > UINT64_MAX - 3 * period) {
      resetPhase();
      return record(Branch::ResetInput, 0);
    }
    const bool sameStream = id && domainId == domain;
    if (sameStream && frame <= id)
      return record(Branch::Repeat, 0);
    const bool running = sameStream && frame == id + 1 && now < target + 2 * period;
    const uint64_t maxFrames = running ? 64 : 8;
    if (!reportId || reportId >= frame || frame - reportId > maxFrames ||
        !reported || reported > now || now - reported > maxFrames * period) {
      resetPhase();
      return record(Branch::ResetFeedback, 0);
    }
    if (sameStream && target >= now + period) {
      resetPhase();
      return record(Branch::ResetLead, 0);
    }

    // At 30 FPS on the Fold8's 60 Hz path each frame spans two refreshes.
    // Keep the cadence separate from the timestamp of a delayed buffer.
    const auto refresh = period / 2;
    const auto earliest = now + 2000000;
    const auto latest = now + period;
    uint64_t candidate;
    Branch branch;
    if (!running) {
      branch = Branch::Seed;
      phase = now + 21000000;
      // A skipped frame ID can restart before the old slot is free.
      if (sameStream && phase <= target) {
        phase = latest;
        branch = Branch::SeedClamp;
      }
      candidate = phase;
    } else {
      phase += period;
      if (phase <= earliest) {
        // Let this buffer through as soon as possible. Advance the reference
        // by whole refreshes only, never by the submit jitter or another 21 ms.
        phase += ((earliest - phase) / refresh + 1) * refresh;
        candidate = earliest;
        branch = Branch::Late;
      } else {
        // If a submission races ahead, use the intervening refresh. Saturate
        // exceptional bursts at one frame of lead, without blocking the CPU.
        branch = Branch::Regular;
        if (phase > latest) {
          phase -= refresh;
          branch = Branch::Early;
        }
        if (phase > latest) {
          phase = latest;
          branch = Branch::EarlyClamp;
        }
        candidate = phase;
      }
    }
    target = candidate;
    domain = domainId;
    id = frame;
    return record(branch, target);
  }
};
