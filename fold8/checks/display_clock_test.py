"""Replay monotonic Fold8 timing observations and failures without Vulkan."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import deadline_audit as audit
import phase_replay

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parents[1] / "tools/android"


class DisplayClockTest(unittest.TestCase):
    def test_late_submission_replay(self):
        start, period = 10**12, phase_replay.P
        due = start+period+21_000_000
        raw = [(start, start-21_000_000), (due, start+period),
               (due+period, start+2*period-21_000_000)]
        frames = [dict(shown=start+5_000_000),
                  dict(shown=due+5_000_000, requested=due, ready=start+period+100_000,
                       prior=dict(deferred={due: (start+period+200_000, start+period+5_000_000)}))]
        test = phase_replay.replay(raw, frames)["clock_lead_us_0"]
        self.assertEqual(test["previous"]["before_expected"], 0)
        self.assertEqual(test["send_grid_time"]["before_expected"], 0)
        self.assertEqual(test["send_safe_time"]["before_expected_and_ready"], 1)
        self.assertEqual(test["send_safe_time"]["over_49_9ms"], 0)
        self.assertEqual(test["send_safe_time"]["above_period_lead"], 0)

    def patched_android(self, root):
        # Accept either the pinned upstream tree or a previous Android build.
        # The source supplied by the caller stays read-only.
        shutil.copytree(Path(os.environ["FOLD8_ANDROID_DXVK"]) / "src", root / "src")
        command = [sys.executable, "-B", TOOLS / "apply_dxvk_android_patch.py", root]
        dx = root / "src/dxvk"
        subprocess.run(command, stdout=subprocess.DEVNULL, check=True, timeout=30)
        files = [dx / name for name in ("dxvk_presenter.cpp", "dxvk_presenter.h")]
        files.extend([root / "src/d3d9/d3d9.sym", root / "src/wsi/sdl2/wsi_window_sdl2.cpp"])
        first = [p.read_bytes() for p in files]
        subprocess.run(command, stdout=subprocess.DEVNULL, check=True, timeout=30)
        self.assertEqual(first, [p.read_bytes() for p in files])
        return files[0].read_text()

    @unittest.skipUnless(os.getenv("FOLD8_ANDROID_DXVK"), "requires DXVK sources")
    def test_presenter_wait_keeps_the_same_deadline(self):
        from audit.acquire import method
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            code = self.patched_android(root)
            wait = method(code, "bool Presenter::waitUntilFrameTargetTime(")
            fields = (root / "src/dxvk/dxvk_presenter.h").read_text()
            fields = fields[fields.index("bool m_foldFrameSleep ="):].split("#endif", 1)[0]
            test = r"""
#include <cassert>
#include <cerrno>
#include <chrono>
#include <cstdlib>
#include <ctime>
#define __ANDROID__ 1
using ns = std::chrono::nanoseconds;
struct PresenterFrame { int64_t targetTimeHost; };
namespace dxvk { struct high_resolution_clock {
  static inline ns current{990000000};
  static ns now() { return current; }
  static ns get_time_from_counter(int64_t v) { return ns(v); }
}; }
namespace str { template<class... T> int format(T...) { return 0; } }
namespace Logger { void info(const char*) {} void warn(int) {} void err(int) {} }
namespace Sleep { ns remaining{}; void sleepUntil(ns t, ns deadline) { remaining=deadline-t; } }
int count=0;
constexpr int absolute=1;
int probe(int clock, int mode, const timespec* t, timespec* rest) {
  assert(clock==CLOCK_MONOTONIC && mode==absolute && !rest);
  assert(t->tv_sec==1 && t->tv_nsec==123);
  dxvk::high_resolution_clock::current+=ns(1000000);
  ++count;
  return count==1 ? EINTR : count==2 ? 0 : EINVAL;
}
#undef TIMER_ABSTIME
#define TIMER_ABSTIME absolute
#define clock_nanosleep probe
struct Presenter {
  FIELDS
  bool waitUntilFrameTargetTime(const PresenterFrame&);
};
WAIT
int main() {
  unsetenv("GTA4_FOLD8_FRAME_SLEEP");
  Presenter a;
  assert(a.waitUntilFrameTargetTime({1000000123}) && !count && Sleep::remaining==ns(10000123));
  setenv("GTA4_FOLD8_FRAME_SLEEP","1",1);
  Presenter b;
  Sleep::remaining=ns(0);
  assert(!b.waitUntilFrameTargetTime({0}) && b.waitUntilFrameTargetTime({12}));
  assert(!b.waitUntilFrameTargetTime({2000000000}) && !count);
  assert(b.waitUntilFrameTargetTime({1000000123}) && count==2 && !Sleep::remaining.count());
  assert(b.waitUntilFrameTargetTime({1000000123}) && count==3 && Sleep::remaining==ns(7000123));
  assert(b.waitUntilFrameTargetTime({1000000123}) && count==3);
}
"""
            exe = root / "probe"
            subprocess.run(["clang++", "-std=c++17", "-x", "c++",
                            "-", "-o", exe], input=test.replace("FIELDS", fields).replace("WAIT", wait),
                           check=True, text=True, timeout=30)
            subprocess.run([exe], check=True, timeout=5)

    @unittest.skipUnless(os.getenv("FOLD8_ANDROID_DXVK"), "requires DXVK sources")
    def test_partial_timestamp_retry(self):
        from audit.acquire import method

        pin = Path(os.environ["FOLD8_ANDROID_DXVK"])
        headers = Path(os.getenv("VULKAN_HEADERS", pin / "include/vulkan/include"))
        if not (headers / "vulkan/vulkan_core.h").is_file():
            self.skipTest("requires the pinned Vulkan headers")
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            code = self.patched_android(root)
            calibration = method(code, "VkResult Presenter::getCalibratedTimestamps(")
            (root / "calibration.inc").write_text(calibration.replace("Presenter::", "", 1))
            test = r"""
#include <vulkan/vulkan_core.h>
#include <algorithm>
#include <cassert>
#include <chrono>
#include <cstdlib>
#include <utility>
#define __ANDROID__ 1
namespace str { template<class... T> const char* format(T...) { return ""; } }
namespace Logger {
  void warn(const char*) { assert(false); }
  void err(const char*) { assert(false); }
}
namespace dxvk {
  struct high_resolution_clock {
    static uint64_t get_counter() { return 1000000000; }
    static auto get_time_from_counter(uint64_t t) { return std::chrono::nanoseconds(t); }
    template<class T> static uint64_t get_ticks(T t) { return t.count(); }
  };
}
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

int main() { checkCalibration(); }
"""
            exe = root / "probe"
            subprocess.run(["clang++", "-std=c++17", "-O2", "-I", root, "-I", headers,
                            "-x", "c++", "-", "-o", exe], input=test, text=True, check=True, timeout=30)
            subprocess.run([exe], check=True, timeout=10,
                           env={**os.environ, "GTA4_FOLD8_TURNIP": "1"})

    @unittest.skipUnless(os.getenv("FOLD8_ANDROID_DXVK"), "requires DXVK sources")
    def test_present_uses_current_size_after_one_successful_lookup(self):
        from audit.acquire import method
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            self.patched_android(root)
            code = (root / "src/wsi/sdl2/wsi_window_sdl2.cpp").read_text()
            test = r"""
#include <atomic>
#include <cassert>
#include <cstdint>
#include <cstring>
unsigned lookups = 0, calls = 0;
void size(uint32_t* w, uint32_t* h) {
  ++calls;
  *w = calls == 1 ? 2040 : 1540;
  *h = calls == 1 ? 1540 : 2040;
}
void* gta4AndroidWindowSym(const char* name) {
  assert(!std::strcmp(name, "gta4_android_get_window_size"));
  return ++lookups == 1 ? nullptr : reinterpret_cast<void*>(&size);
}
""" + method(code, "static void gta4GetAndroidWindowSize(") + r"""
int main() {
  uint32_t w, h;
  gta4GetAndroidWindowSize(&w, &h);
  assert(w == 1920 && h == 1080 && !calls);
  gta4GetAndroidWindowSize(&w, &h);
  assert(w == 2040 && h == 1540);
  gta4GetAndroidWindowSize(&w, &h);
  assert(w == 1540 && h == 2040 && lookups == 2 && calls == 2);
}
"""
            exe = root / "probe"
            subprocess.run(["clang++", "-std=c++17", "-O2", "-x", "c++", "-", "-o", exe],
                           input=test, text=True, check=True, timeout=30)
            subprocess.run([exe], check=True, timeout=10)

    @unittest.skipUnless(os.getenv("FOLD8_ANDROID_DXVK"), "requires DXVK sources")
    def test_acquire_retry_and_teardown(self):
        with tempfile.TemporaryDirectory(prefix="fold8-dxvk-") as work:
            code = self.patched_android(Path(work))
            self.assertEqual(code.count("Fold8 acquire v3"), 1)
            self.assertEqual(code.count("int gta4_dxvk_window_api_v1()"), 1)
            result = subprocess.run([sys.executable, "-B", HERE / "audit/acquire.py"],
                                    env={**os.environ, "FOLD8_ANDROID_DXVK": work},
                                    text=True, stdout=subprocess.PIPE, timeout=45)
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertIn("Fold8 acquire v3", result.stdout)

    @unittest.skipUnless(os.getenv("FOLD8_ANDROID_DXVK"), "requires DXVK sources")
    def test_present_fences(self):
        # Exercise the actual patched Android submit and teardown code. A
        # driver reporting SURFACE_LOST is distinct from skipping the call.
        with tempfile.TemporaryDirectory() as work:
            src = Path(work)
            code = self.patched_android(src)
            submit = code[code.index("VkResult status = VK_ERROR_SURFACE_LOST_KHR;"):]
            submit = submit[:submit.index("if (status >= 0)")]
            drain = code[code.index("bool drainGraphics = !m_hasSwapchainMaintenance1;"):]
            drain = drain[:drain.index("std::unique_lock lock(m_frameMutex)")]
            test = r"""
#include <cassert>
#include <utility>
using VkResult = int;
enum { VK_SUCCESS, VK_SUBOPTIMAL_KHR, VK_ERROR_SURFACE_LOST_KHR = -1,
       VK_ERROR_OUT_OF_DEVICE_MEMORY = -2, VK_ERROR_OUT_OF_HOST_MEMORY = -3,
       VK_ERROR_DEVICE_LOST = -4, VK_ERROR_PRESENT_TIMING_QUEUE_FULL_EXT = -5,
       VK_LATENCY_MARKER_PRESENT_END_NV = 6, VK_ERROR_OUT_OF_DATE_KHR = -7 };
void setLatencyMarker(int,int) {}
struct Harness {
  int generation = 1, m_androidSurfaceGen = 1, waits = 0, calls = 0;
  bool window = true, m_dirtySurface = false, m_androidDrainGraphics = false;
  bool m_hasSwapchainMaintenance1 = true, m_hasGamescopeFenceSignalBug = false,
       m_hasNvidiaFenceSignalBug = false;
  struct { bool fenceSignaled = false; } currSync;
  struct { struct { int queueHandle; } graphics; } queue{};
  auto queues() { return queue; }
  auto Fold8WindowRef() {
    struct View { bool window; int generation; };
    return View{window, generation};
  }
  int result = VK_SUCCESS;
  int vkQueuePresentKHR(int, int*) { ++calls; return result; }
  void waitForIdle() { ++waits; }
  Harness *m_vkd = this, *m_device = this;
  int submit() {
    int latencyFrameId = 0, info = 0;
#if defined(__ANDROID__)
""" + submit + """
    return status;
  }
  void teardown() {
""" + drain + """
  }
};
int main() {
  for (int reason = 0; reason < 2; ++reason) {
    Harness h;
    if (reason) ++h.generation;
    else h.window = false;
    assert(h.submit() == VK_ERROR_SURFACE_LOST_KHR && !h.calls && h.m_dirtySurface);
    assert(!h.currSync.fenceSignaled && !h.waits);
    h.teardown();
    assert(h.waits == 1 && !h.m_androidDrainGraphics);
    h.window = true; h.m_androidSurfaceGen = h.generation;
    assert(h.submit() == VK_SUCCESS && h.currSync.fenceSignaled && h.calls == 1);
    h.teardown();
    assert(h.waits == 1);
  }
  Harness h;
  h.result = VK_ERROR_SURFACE_LOST_KHR;
  assert(h.submit() == h.result && h.currSync.fenceSignaled && h.calls == 1);
  h.teardown();
  assert(!h.waits);
  h.result = VK_ERROR_OUT_OF_DATE_KHR;
  assert(h.submit() == h.result && h.currSync.fenceSignaled && h.calls == 2);
  h.result = VK_SUBOPTIMAL_KHR;
  assert(h.submit() == VK_SUCCESS && h.currSync.fenceSignaled && h.calls == 3);
  h.result = VK_ERROR_DEVICE_LOST;
  assert(h.submit() == h.result && !h.currSync.fenceSignaled);
  h.m_hasSwapchainMaintenance1 = false;
  h.teardown();
  assert(h.waits == 1);
}
"""
            exe = src / "present"
            subprocess.run(["clang++", "-std=c++17", "-D__ANDROID__", "-x", "c++",
                            "-", "-o", exe], check=True, text=True, input=test)
            subprocess.run([exe], check=True, timeout=5)

    def test_recorded_decisions(self):
        # Feed the exact A3 clock samples, not the later queue timestamps.
        data = json.loads((HERE/"frame_events_v1.json").read_text())
        calls, expected = [], []
        p, t = data["period_ns"], 2_000_000_000

        def call(frame, now, domain, target, branch, report, period=p):
            calls.append((frame, now, period, domain, *report))
            expected.append((target, branch))

        # Use a fresh reference from before the sampled submits in each domain.
        # The replaced buffer cannot provide a new display timestamp.
        reports = {1: (20, 955_000_000), 2: (20, 1_155_000_000)}
        for q in data["events"]:
            if q["kind"] == "queue":
                self.assertEqual(q["clock_version"], audit.CLOCK_VERSION)
                call(q["clock_frame"], q["sample_ns"], q["clock_domain"], q["target_ns"],
                     q["branch"], reports[q["clock_domain"]])

        # Each fresh domain seeds even when the frame ID goes backwards.
        for lead, step in [(3, p), (2, p), (1, p+1_000_000), (0, p+2_000_000)]:
            domain, base = 10-lead, t+21_000_000
            call(4, t, domain, base, "seed", (3, t-p))
            call(5, base+p-lead*1_000_000, domain, base+step, "regular" if lead == 3 else "late", (3, t-p))
            t += 3*p
        call(5, t, 10, 0, "repeat", (3, t-4*p))
        call(4, t, 10, 0, "repeat", (3, t-4*p))
        call(6, t, 10, 0, "reset_feedback", (0, 0))
        report = (5, t-10_000_000)
        call(7, t, 10, 0, "reset_input", report, period=p-1)
        call(8, t, 10, t+21_000_000, "seed", report)
        call(9, t+1, 10, t+1+p, "early_clamp", report)
        call(10, t+1, 10, 0, "reset_lead", report)
        call(11, t+p, 10, t+p+21_000_000, "seed", report)
        call(13, t+p, 10, t+2*p, "seed_clamp", report)
        with tempfile.TemporaryDirectory() as work:
            exe = Path(work)/"decisions"
            subprocess.run(["clang++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                            "-I", TOOLS, "-x", "c++", "-", "-o", exe], check=True, text=True,
                           input=r"""
#include <cassert>
#include <iostream>
#include "fold8_clock.h"
int main() {
  FoldPresentClock c;
  uint64_t f, t, p, d, r, s;
  while (std::cin >> f >> t >> p >> d >> r >> s) {
    auto result = c.deadline(f, t, p, d, r, s);
    auto a = c.lastDecision;
    assert(a.frameId == f && a.domainId == d && a.sampleNs == t && a.targetNs == result);
    std::cout << +a.version << " " << unsigned(a.branch) << " " << result << "\n";
  }
  c.resetPhase();
  assert(c.lastDecision.branch == FoldPresentClock::Branch::None && !c.lastDecision.targetNs);
}
""")
            payload = "\n".join(" ".join(map(str, row)) for row in calls)
            output = subprocess.check_output([exe], input=payload, text=True)
        records = [tuple(map(int, line.split())) for line in output.splitlines()]
        self.assertEqual({v for v, _, _ in records}, {audit.CLOCK_VERSION})
        self.assertEqual({code for _, code, _ in records}, set(audit.BRANCHES))
        self.assertEqual([(ns, audit.BRANCHES[code]) for _, code, ns in records], expected)
        for (_, code, ns), (_, sample, *_) in zip(records, calls):
            self.assertTrue(audit.valid_result(audit.BRANCHES[code], sample, ns))

    @unittest.skipUnless(os.getenv("FOLD8_ANDROID_DXVK"), "requires DXVK sources")
    def test_lab_reserve_marker(self):
        from audit.acquire import method
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            code = self.patched_android(root)
            start = code.index('    const auto dir = env::getEnvVar("GTA4_FOLD_FILES");')
            marker = code[start:code.index("#endif", start)]
            env = method((root / "src/util/util_env.cpp").read_text(), "std::string getEnvVar(")
            exe = root / "marker"
            subprocess.run(["clang++", "-std=c++17", "-x", "c++", "-", "-o", exe],
                           check=True, text=True, input=r"""
#include <cstdlib>
#include <string>
#include <string_view>
#include <sys/stat.h>
#include <unistd.h>
namespace env {
""" + env + """
}
int main() {
  bool m_foldReserveEnabled = false;
""" + marker + """
  return m_foldReserveEnabled;
}
""")
            lab = root / "com.gta4recomp.fold8.play/files"
            lab.mkdir(parents=True)
            flag = lab / "fold-reserve"
            other = root / "fold-reserve"
            other.touch()

            def enabled(path=lab, turnip="1", sleep="1"):
                return subprocess.run([exe], env={"GTA4_FOLD_FILES": path,
                    "GTA4_FOLD8_TURNIP": turnip, "GTA4_FOLD8_FRAME_SLEEP": sleep}).returncode

            self.assertEqual(enabled(), 0)
            flag.symlink_to(other)
            self.assertEqual(enabled(), 0)
            flag.unlink()
            flag.write_bytes(b"1")
            self.assertEqual(enabled(), 0)
            flag.write_bytes(b"")
            self.assertEqual((enabled(root), enabled(turnip="0"), enabled(sleep=""), enabled()), (0, 0, 0, 1))
            old = root / "com.gta4recomp.fold8.lab3/files"
            old.mkdir(parents=True)
            (old / "fold-reserve").touch()
            self.assertEqual(enabled(old), 0)
            os.link(flag, lab / "link")
            self.assertEqual(enabled(), 0)

    def test_lab_reserve_transition(self):
        # Feed the four shifted releases back into the submit times. A
        # positive shift can otherwise put the first WSI request beyond P.
        with tempfile.TemporaryDirectory() as work:
            exe = Path(work) / "grid"
            subprocess.run(["clang++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                            "-I", TOOLS, "-x", "c++", "-", "-o", exe], check=True, text=True,
                           input=r"""
#include <cassert>
#include <initializer_list>
#include "fold8_clock.h"
using u = uint64_t;
constexpr u p = 33333333, start = 10000000000, advance = 2000000, lead = 8250000;
int main() {
  for (int delta : {-8333332, -7600000, 0, 5000000, 8333332}) {
    FoldPresentClock c;
    c.grid.observe(19, start - 12*(p/2) + delta + lead);
    for (u n = 0; n < 16; ++n) {
      u h = start + n*p, host = h, old = c.target;
      u now = h - 4*p + 13000000 + (n < 4 ? 0 : delta);
      c.grid.observe(20+n, h - 10*(p/2) + delta + lead);
      auto v2 = c.deadline(22+n, now, p, 1, 20+n, c.grid.shown);
      bool used = c.applyGrid(host, old, 20+n);
      assert(host == h+delta && used == (n >= 4));
      assert(c.target == (used ? host-3*p+advance : v2));
      assert(c.target > old && now+2000000 <= c.target && c.target <= now+p);
      assert(c.lastDecision.targetNs == v2);
    }
    for (u ahead : {1999999ull, 2000000ull, 33333333ull, 33333334ull}) {
      auto t = c;
      u h = start+16*p, host = h, old = t.target, now = h+delta-3*p+advance-ahead;
      t.deadline(38, now, p, 1, t.grid.report, t.grid.shown);
      bool used = t.applyGrid(host, old, t.grid.report);
      assert(used && host == h+delta && t.target > old);
      assert(t.target == now+std::clamp<u>(ahead, 2000000, p));
    }
    // At P+1 ns the old grid fell back to v2 Early, then returned
    // after six frames with a 49,999,999 ns request step. Sweep to
    // the earliest possible submit after a paced D3D9 return.
    // Reuse miniroad02 #2501's measured preparation times. This
    // models the phase transition, not the unrecorded DXVK inputs.
    constexpr u queue = 18780000, acquire = 12480000;
    static_assert(queue+acquire > 22730000);
    for (u early : {1ull, 1000000ull, 2000000ull}) {
      auto t = c;
      for (u n = 16; n <= 23; ++n) {
        u h = start+n*p, host = h, old = t.target, due = h+delta-3*p+advance;
        u release = h+delta-4*p;
        u now = n==16 ? due-p-early : release+queue;
        t.grid.observe(20+n, h-10*(p/2)+delta+lead);
        assert(t.deadline(22+n, now, p, 1, 20+n, t.grid.shown));
        assert(t.applyGrid(host, old, 20+n) && host == h+delta);
        assert(t.target-old >= p-early && t.target-old <= p+early);
        assert(t.target >= now+2000000 && t.target <= now+p);
        assert(t.target == (n==16 ? due-early : due));
        u slot = release+p+lead;
        assert(slot-t.target < p/4 && now+acquire < slot);
        if (n==16) assert(t.lastDecision.branch == FoldPresentClock::Branch::Early);
      }
    }
    // CS stalls can reseed v2 while the existing host schedule is
    // still valid. Expiry and a change of time domain both disarm it.
    for (u stall : {u(95000000), u(145000000), 5*p-1, 5*p}) {
      auto t = c;
      u h = start+16*p, host = h, now = h+delta-4*p+stall;
      auto raw = t.deadline(38, now, p, 1, 35, t.grid.shown);
      assert(raw == now+21000000);
      bool used = t.applyGrid(host, c.target, 35);
      assert(used == (stall < 5*p));
      assert(host == (used ? h+delta : h));
      assert(t.target == (used ? now+2000000 : raw));
      assert(used || !t.grid.first);
    }
    // A 50/12.5/37.5 ms catch-up must not move the release grid.
    auto recovery = c;
    for (u n = 16; n < 19; ++n) {
      u h = start+n*p, host = h, old = recovery.target;
      u shown = h-10*(p/2)+delta+lead;
      if (n==16) shown += p/2;
      if (n==17) shown -= p/8;
      recovery.grid.observe(20+n, shown);
      assert(recovery.deadline(22+n, h+delta-4*p+13000000, p, 1, 20+n, shown));
      assert(recovery.applyGrid(host, old, 20+n) && host == h+delta);
      assert(recovery.target == old+p);
    }
    // A single 37.5/29.167 ms pair must not move the release grid.
    // Two displays in a different phase require new evidence.
    auto t = c;
    for (u n = 16; n < 20; ++n) {
      u h = start+n*p, host = h, old = t.target, now = h+delta-4*p+13000000;
      t.grid.observe(20+n, h-10*(p/2)+delta+lead+(n == 17 ? 0 : 4166666));
      auto v2 = t.deadline(22+n, now, p, 1, 20+n, t.grid.shown);
      bool used = t.applyGrid(host, old, 20+n);
      assert(used == (n < 19) && host == (used ? h+delta : h));
      assert(t.target == (used ? host-3*p+advance : v2));
    }
    for (u frame : {37, 38, 39}) {
      auto s = c;
      u h = start+16*p, host = h;
      auto v2 = s.deadline(frame, h+delta-4*p+1000000, p, frame==38 ? 2 : 1, 35, s.grid.shown);
      assert(!s.applyGrid(host, c.target, 35) && !s.grid.first && host == h);
      assert(frame == 37 ? !v2 : v2 == s.target);
    }
    // v2 tolerates a short report outage. The trial needs fresh evidence.
    for (u n = 16; n <= 22; ++n) {
      u h = start+n*p, host = h, old = c.target, now = h+delta-4*p+13000000;
      auto v2 = c.deadline(22+n, now, p, 1, 35, c.grid.shown);
      bool used = c.applyGrid(host, old, 35);
      assert(v2 && used == (22+n-35 <= 8));
      assert(used || (host == h && c.target == v2 && !c.grid.report));
    }
    auto pause = start + 300*p;
    assert(!c.deadline(45, pause, p, 1, 35, start+15*p) && !c.grid.first);
    assert(c.deadline(46, pause+p, p, 2, 45, pause) == pause+p+21000000);
  }
  FoldPresentClock c;
  c.grid.observe(7, start);
  c.grid.observe(7, start);
  assert(!c.grid.anchor);
  c.grid.observe(8, start+p+4166666);
  assert(!c.grid.anchor);
  c.grid.observe(9, start+2*p+4166666);
  assert(c.grid.anchor);
  c.resetPhase();
  assert(!c.grid.anchor && !c.grid.report);
}
""")
            subprocess.run([exe], check=True)

    def test_deadlines(self):
        with tempfile.TemporaryDirectory() as work:
            exe = Path(work) / "clock"
            subprocess.run(["clang++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                            "-I", TOOLS, "-x", "c++", "-", "-o", exe], check=True, text=True,
                           input=r"""
#include <cassert>
#include <initializer_list>
#include "fold8_clock.h"
int main() {
  FoldPresentClock c;
  const uint64_t start = 255086620069044ull, p = 33333333;
  const uint64_t last = 255086576854095ull;
  assert(!c.deadline(1, start, p, 1, 0, 0));
  assert(c.deadline(2430, start, p, 1, 2428, last) == start + 21000000);
  for (uint64_t i = 1; i < 7200; ++i) {
    auto t = start + i*p;
    auto now = i % 2 ? t+4200000 : t-3100000;
    assert(c.deadline(2430+i, now, p, 1, 2428+i, last+i*p) == t+21000000);
  }
  auto t = start + 7200*p + 5000000000;
  assert(!c.deadline(9630, t, p, 1, 9629, last + 7200*p));
  assert(c.deadline(9631, t+p, p, 1, 9630, t) == t+p+21000000);
  assert(c.deadline(9632, t+p+1000000, p, 1, 9630, t) == t+2*p+1000000);
  assert(c.deadline(9633, t+3*p, p, 1, 9632, t+2*p) == t+3*p+2000000);
  assert(c.deadline(9634, t+4*p+2000000, p, 2, 9633, t+3*p) == t+4*p+23000000);
  c.resetPhase();
  assert(!c.deadline(100, t, p, 1, 98, t+1));
  assert(!c.deadline(100, t, p, 1, 99, 0));
  assert(!c.deadline(100, t, p, 1, 100, t-p));
  assert(!c.deadline(100, t, p, 1, 90, t-p));
  assert(!c.deadline(100, t, 16666667, 1, 99, t-p));
  assert(!c.deadline(100, UINT64_MAX, p, 1, 99, UINT64_MAX-p));
  assert(c.deadline(6, t, p, 3, 5, t-p) == t+21000000);
  assert(c.deadline(7, t+20000000, p, 3, 5, t-p) == t+21000000+p-p/2);
  assert(c.deadline(8, t+30000000, p, 3, 5, t-p) == t+21000001+p);
  c.resetPhase();
  for (uint64_t i = 1; i <= 64; ++i)
    assert(c.deadline(100+i, t+i*p, p, 4, 100, t) == t+i*p+21000000);
  assert(!c.deadline(165, t+65*p, p, 4, 100, t));
  assert(!c.deadline(166, t+66*p, p, 4, 150, t+50*p));
  assert(c.deadline(167, t+67*p, p, 4, 166, t+66*p));
  assert(!c.deadline(168, t+68*p, p, 5, 151, t+51*p));

  // Late by one millisecond relative to the 2 ms margin. The next on-time
  // submission recovers exactly the old phase, without a 21 ms reset.
  c.resetPhase();
  const auto base = c.deadline(10, t, p, 3, 9, t-p);
  assert(c.deadline(11, base+p-1000000, p, 3, 9, t-p) == base+p+1000000);
  assert(c.phase == base+p+p/2);
  assert(c.deadline(12, t+2*p, p, 3, 11, t+p) == base+2*p);
  assert(!c.deadline(12, t+2*p+1, p, 3, 11, t+p));
  assert(c.deadline(13, t+3*p, p, 3, 12, t+2*p) == base+3*p);
  // Fresh feedback after a frame gap, a pause and a time-domain change.
  assert(c.deadline(15, t+5*p+1, p, 3, 14, t+4*p) == base+5*p+1);
  assert(c.deadline(16, t+20*p, p, 3, 15, t+19*p) == base+20*p);
  assert(c.deadline(17, t+21*p+2, p, 4, 16, t+20*p) == base+21*p+2);
  c.retryAfter = 123;
  c.resetPhase();
  assert(!c.phase && !c.target && !c.id && !c.domain && c.retryAfter == 123);
  // Keep the first grid point strictly after the 2 ms margin, including ties.
  for (auto late : {uint64_t(0), p/2-1, p/2, p/2+1, p-1, p, p+1}) {
    c.resetPhase();
    auto grid = c.deadline(2, t, p, 1, 1, t-p)+p;
    const auto submit = grid+late-2000000;
    assert(c.deadline(3, submit, p, 1, 2, t) == grid+late);
    assert((c.phase-grid) % (p/2) == 0);
    assert(c.phase > grid+late && c.phase <= grid+late+p/2);
  }
  c.resetPhase();
  // Sweep boundaries and seeded jitter including early bursts and stalls.
  uint64_t now = t, previous = 0;
  uint32_t random = 17;
  for (uint64_t frame = 2; frame < 100002; ++frame) {
    random = random * 1664525u + 1013904223u;
    now += 1 + random % (3*p);
    auto next = c.deadline(frame, now, p, 1, frame-1, now-p);
    assert(next >= now+2000000 && next <= now+p && next > previous);
    assert(c.phase >= next && c.phase <= now+p);
    previous = next;
  }
}
""")
            subprocess.run([exe], check=True)


if __name__ == "__main__":
    unittest.main()
