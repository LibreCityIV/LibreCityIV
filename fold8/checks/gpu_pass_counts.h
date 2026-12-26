// Fold8 D3D9 records on its CS thread. Each row covers 30 endFrame calls
// on that thread. Attachment counts are API operations, not memory bytes.
#include <android/log.h>
#include <cstdlib>
#include <cstring>

namespace {
struct Fold8Passes {
  bool enabled = false;
  unsigned frames = 0, passes = 0, four = 0, full = 0;
  unsigned loads = 0, stores = 0, discards = 0;
  unsigned copies = 0, inlineTries = 0, active = 0, eligible = 0;
  unsigned noM10 = 0, layout = 0, inlined = 0;

  void attachment(const VkRenderingAttachmentInfo* a) {
    if (!a || !a->imageView) return;
    loads += a->loadOp == VK_ATTACHMENT_LOAD_OP_LOAD;
    stores += a->storeOp == VK_ATTACHMENT_STORE_OP_STORE;
    discards += a->storeOp == VK_ATTACHMENT_STORE_OP_DONT_CARE;
  }
  void begin(const VkRenderingInfo& r) {
    ++passes;
    unsigned n = 0;
    for (unsigned i = 0; i < r.colorAttachmentCount; ++i) {
      attachment(&r.pColorAttachments[i]);
      n += r.pColorAttachments[i].imageView != VK_NULL_HANDLE;
    }
    attachment(r.pDepthAttachment);
    const auto extent = r.renderArea.extent;
    if (extent.width == 2040 && extent.height == 1540) {
      ++full;
      four += n == 4;
    }
  }
  void finish() {
    if (!enabled || ++frames < 30) return;
    __android_log_print(ANDROID_LOG_INFO, "Fold8Pass",
      "v1 %u %u %u %u %u %u %u %u %u %u %u %u %u %u",
      frames, passes, full, four, loads, stores, discards, copies, inlineTries,
      active, eligible, noM10, layout, inlined);
    *this = Fold8Passes{true};
  }
};
thread_local Fold8Passes fold8Passes{[] {
  const char* v = std::getenv("FOLD8_PASS_STATS");
  return v && !std::strcmp(v, "1");
}()};
}
