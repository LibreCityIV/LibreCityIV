"""Cross the pinned DXVK WSI paths with a synthetic frame receiver and driver."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from audit.acquire import harness, method
from vk_draw_patch import PINS

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parents[1] / "tools/android"


def fixture(src):
    dx = src / "dxvk"
    presenter = (dx / "dxvk_presenter.cpp").read_text()
    cmd = (dx / "dxvk_cmdlist.cpp").read_text()
    d3d9 = (src / "d3d9/d3d9_swapchain.cpp").read_text()
    assert "cSync           = sync," in d3d9 and "ctx->synchronizeWsi(cSync);" in d3d9
    assert presenter.index("m_foldFrames.feedback(") < presenter.index("// Update display timing and time domains")

    def between(s, start, end):
        pos = s.index(start)
        return s[pos:s.index(end, pos)]

    # Reuse the WSI fixture's real acquire, checked driver call and teardown.
    # Supply its missing timing section, including the actual clock decision.
    code = harness(src).split("void retry(Presenter& p)")[0]
    includes, code = code.split("#define __ANDROID__ 1")
    code = code.replace("struct PresenterTimingInfo { uint64_t frameIntervalNs = 0; };", "")
    code = code.replace("m_timingDomains, m_timingDisplayInfo;", "m_timingDomains;")
    code = code.replace("int m_foldClock = 0;", """
    static constexpr size_t FrameQueueSize = 64;
    FoldPresentClock m_foldClock;
    Fold8FrameEvents<FrameQueueSize> m_foldFrames;
    uint64_t raw = 0, m_reportQueueTakeId = 0;
    struct Display { bool isVariableRefresh; }; std::optional<Display> m_timingDisplayInfo;
    PresenterTimingFeedback computeFrameTargetTime(uint64_t) { return {0, 1, 0}; }
    """)
    creation = between(presenter, "    m_foldFrames.created(", ";") + ";"
    code = code.replace("m_swapchain = ++creates;", "m_swapchain = ++creates;" + creation)
    start = code.index("int info = currSync.fence")
    code = code[:start] + """
        int info = currSync.fence, latencyFrameId = 0;
        uint64_t frameId = raw;
        bool isFifoMode = true;
    """ + between(presenter, "    auto frameTargetTime = PresenterTimingFeedback();",
                  "    VkPresentTimingsInfoEXT timingsInfo") + code[code.index("#if defined(__ANDROID__)", start):]
    hook = method(presenter, "Fold8FrameHookV1 fold8FrameHook(")
    submit = between(cmd, "      // Finally, submit all graphics commands", "      if ((status = m_commandSubmission.submit")
    wsi = [between((dx / name).read_text(), signature, "\n    }") + "\n    }" for name, signature in
           (("dxvk_cmdlist.h", "void setWsiSemaphores("), ("dxvk_context.h", "void synchronizeWsi("))]
    return (includes + "\n#define __ANDROID__ 1\nnamespace dxvk {\n" + hook +
            "\n}\nnamespace fake {\n" + code + "\nstruct Cs {\nPresenterSync m_wsiSemaphores; Cs* m_cmd = this;\n"
            + "\n".join(wsi) + "\nvoid submit(bool isLast) {\n" + submit + "\n}\n};\n}\n")


@unittest.skipUnless(os.getenv("FOLD8_ANDROID_DXVK"), "requires DXVK 19ed75f")
class FrameProducerTest(unittest.TestCase):
    def test_async_wsi(self):
        pin = Path(os.environ["FOLD8_ANDROID_DXVK"])
        headers = Path(os.getenv("VULKAN_HEADERS", pin / "include/vulkan/include"))
        if not (headers / "vulkan/vulkan_core.h").is_file():
            self.skipTest("requires the pinned Vulkan headers")
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            shutil.copytree(pin / "src", root / "src")
            cmd = [sys.executable, "-B", TOOLS / "apply_dxvk_android_patch.py", root]
            dx = root / "src/dxvk"
            for name in ("fold8_frame_event.h", "fold8_frame_dxvk.h"):
                (dx / name).write_bytes(b"stale")
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, timeout=30)
            self.assertEqual(hashlib.sha256((dx / "dxvk_cmdlist.cpp").read_bytes()).hexdigest(),
                             PINS["dxvk/dxvk_cmdlist.cpp"])
            for name in ("fold8_frame_event.h", "fold8_frame_dxvk.h"):
                self.assertEqual((dx / name).read_bytes(), (TOOLS / name).read_bytes())
            (root / "frame.inc").write_text(fixture(root / "src"))
            calibration = method((dx / "dxvk_presenter.cpp").read_text(),
                                 "VkResult Presenter::getCalibratedTimestamps(")
            (root / "calibration.inc").write_text(calibration.replace("Presenter::", "", 1))
            flags = os.getenv("FOLD8_FRAME_SANITIZE")
            extra = ["-fsanitize=" + flags, "-fno-sanitize-recover=all"] if flags else []
            exe = root / "probe"
            subprocess.run(["clang++", "-std=c++17", "-pthread", "-O2", *extra, "-I", root, "-I", dx,
                            "-I", headers, HERE / "dxvk_frame.cpp", "-o", exe], check=True, timeout=45)
            for mode in ("missing", "off", "invalid", "on"):
                with self.subTest(mode=mode):
                    subprocess.run([exe, mode], check=True, timeout=15, cwd=root,
                                   env={**os.environ, "GTA4_FOLD8_TURNIP": "1"})
            path = dx / "dxvk_presenter.cpp"
            original = path.read_text()
            block = "#if defined(FOLD8_FRAME_DXVK_H)\n      if (foldTicket)\n        m_foldFrames.hook(&foldQueue);\n#endif"
            self.assertEqual(original.count(block), 1)
            for copies in (0, 2):
                path.write_text(original.replace(block, (block + "\n") * copies))
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Incomplete or duplicate Fold8 frame event", result.stderr)


if __name__ == "__main__":
    unittest.main()
