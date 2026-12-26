#pragma once

#include <algorithm>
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

  // Lab only. First-pixel local time matched MONOTONIC on the measured
  // Turnip path. These freshness checks cannot prove a common epoch.
  struct Grid {
    static constexpr uint64_t P = 33333333;
    static constexpr int64_t R = P / 2;
    // Cover ~2 ms of slower p95 Render on sleep. Even if submission
    // immediately follows release and the request clips to now + P,
    // 6.25 + 2 ms still points to this refresh under NEAREST.
    static constexpr int64_t RequestLead = 6250000, Reserve = 2000000;
    uint64_t report = 0, shown = 0, anchor = 0, first = 0;
    int64_t shift = 0;

    static int64_t wrap(int64_t delta) {
      delta %= R;
      return delta > R / 2 ? delta - R : delta < -R / 2 ? delta + R : delta;
    }

    static bool aligned(uint64_t gap) {
      const auto error = wrap(int64_t(gap % R));
      return error >= -1000000 && error <= 1000000;
    }

    void observe(uint64_t frame, uint64_t time) {
      if (frame == report && time == shown) return;
      if (!frame || !time || frame <= report || time <= shown) {
        *this = {};
        return;
      }
      const auto gap = time - shown;
      // One late display can be followed by a short interval. Drop the
      // lock only if two successive displays disagree with its phase.
      // A 50 ms interval was followed by 12.5 ms on miniroad04.
      if (frame - report > 8 || gap < 12000000 || gap > 8 * P ||
          (first && !aligned(time - anchor) && !aligned(shown - anchor)))
        *this = {};
      if (!first) anchor = aligned(gap) ? shown : 0;
      report = frame;
      shown = time;
    }
  } grid;

  // Called immediately after v2. Keep DXVK's reference and sample intact.
  bool applyGrid(uint64_t& host, uint64_t previous, uint64_t report) {
    constexpr uint64_t P = Grid::P;
    const uint64_t now = lastDecision.sampleNs;
    if (!lastDecision.targetNs || !grid.report ||
        grid.report != report || id - grid.report > 8 || grid.shown > now ||
        now - grid.shown > 8 * P || now > UINT64_MAX - 5 * P ||
        host < 3 * P || host > now + 5 * P || host > UINT64_MAX - 2 * P) {
      grid = {};
      return false;
    }
    if (!grid.first) {
      if (!grid.anchor || now - grid.anchor > 8 * P || host < now + 3 * P)
        return false;
      grid.shift = Grid::wrap(int64_t(grid.shown % Grid::R) - int64_t(host % Grid::R)
                              - Grid::RequestLead - Grid::Reserve);
      grid.anchor = grid.shown;
      grid.first = id;
    }
    const uint64_t shifted = grid.shift < 0 ? host - uint64_t(-grid.shift) : host + uint64_t(grid.shift);
    // Let four latency signals reach D3D9 before changing the WSI request.
    // A due wake returns immediately. Keep its phase until DXVK's own
    // deadlineHost (target + P), even if v2 has already reseeded.
    const bool warm = id - grid.first < 4;
    if (shifted + P <= now || shifted < 3 * P || (warm && host < now + 3 * P)) {
      grid = {};
      return false;
    }
    host = shifted;
    if (warm) return false;
    // Limit only this request. Falling back to v2 Early here moved
    // the request by half a frame, then added it back on re-entry.
    const auto earliest = std::max(now + 2000000, previous + 1);
    const auto due = shifted - 3 * P + Grid::Reserve;
    // deadline() already rejects previous >= now + P. Seed any later
    // v2 fallback with the actual last submitted target.
    target = phase = std::clamp(due, earliest, now + P);
    return true;
  }

  void resetPhase() {
    id = target = phase = domain = 0;
    lastDecision = {};
    grid = {};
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
    const bool contiguous = sameStream && frame == id + 1;
    if (id && !contiguous) grid = {};
    const bool running = contiguous && now < target + 2 * period;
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
