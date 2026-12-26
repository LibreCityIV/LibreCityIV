#include "vk_draw.h"
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <mutex>
#include <unordered_map>
#include <unistd.h>

namespace fold_vk {
thread_local Tag next, cs;
thread_local bool armed = false;
static std::atomic<uint32_t> serial{1};
static std::mutex guard;
static std::unordered_map<VkPipeline, Pipeline> catalog;

// Record VkGraphicsPipelineCreateInfo while it is still live. The linked
// path inherits depth dynamics from the actual fragment library used.
void created(VkPipeline pipeline, const VkGraphicsPipelineCreateInfo& info,
             uint32_t vs, uint32_t fs, VkPipeline fragmentLibrary) {
  std::lock_guard lock(guard);
  Pipeline p;
  if (fragmentLibrary) {
    auto lib = catalog.find(fragmentLibrary);
    if (lib != catalog.end()) {
      p = lib->second;
      p.library = p.id;
    }
  }
  p.id = serial++;
  p.vs = vs;
  p.fs = fs;
  if (auto* d = info.pDepthStencilState)
    p.depth = {int(d->depthTestEnable), int(d->depthWriteEnable), int(d->depthCompareOp)};
  if (auto* d = info.pDynamicState) {
    for (uint32_t i = 0; i < d->dynamicStateCount; ++i) {
      auto s = d->pDynamicStates[i];
      if (s == VK_DYNAMIC_STATE_DEPTH_TEST_ENABLE) p.dynamic |= 1;
      if (s == VK_DYNAMIC_STATE_DEPTH_WRITE_ENABLE) p.dynamic |= 2;
      if (s == VK_DYNAMIC_STATE_DEPTH_COMPARE_OP) p.dynamic |= 4;
    }
  }
  catalog[pipeline] = p;
}

void destroyed(VkPipeline pipeline) {
  std::lock_guard lock(guard);
  catalog.erase(pipeline);
}

void Recorder::reset() {
  *this = Recorder{};
}

void Recorder::begin(const VkRenderingInfo& info) {
  pass = {};
  pass.id = serial++;
  pass.width = info.renderArea.extent.width;
  pass.height = info.renderArea.extent.height;
  pass.colors = info.colorAttachmentCount;
  if (pass.colors) {
    pass.rt = info.pColorAttachments[0].imageView;
    pass.rtLayout = int(info.pColorAttachments[0].imageLayout);
  }
  if (auto* d = info.pDepthAttachment) {
    pass.ds = d->imageView;
    pass.dsLayout = int(d->imageLayout);
    pass.dsLoad = int(d->loadOp);
    pass.dsStore = int(d->storeOp);
  }
}

// Opaque local labels only, never raw Vulkan handles or host pointers.
template<class T> static uint32_t label(T h) {
  if (!h) return 0;
  static std::unordered_map<T, uint32_t> labels;
  auto& value = labels[h];
  if (!value) value = serial++;
  return value;
}

static void emit(const Sample& s, const Pass& pass, VkCommandBuffer primary) {
  const char* dir = std::getenv("GTA4_FOLD_VK_DIR");
  if (!dir || *dir != '/') return;
  int root = open(dir, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
  if (root < 0) return;
  char file[32];
  std::snprintf(file, sizeof(file), "%u.vk", s.tag.frame);
  int fd = openat(root, file, O_WRONLY | O_APPEND | O_CREAT | O_NOFOLLOW | O_CLOEXEC, 0600);
  close(root);
  if (fd < 0) return;
  std::lock_guard lock(guard);
  const auto& p = s.pipe;
  const char* kinds[] = {"?", "DrawPrimitive", "DrawIndexedPrimitive", "DrawPrimitiveUP", "DrawIndexedPrimitiveUP"};
  dprintf(fd, R"({"frame":%u,"ordinal":%u,"d3d9":"%s","op":"%s","cb":%u,"primary":%u,"vkCmdExecuteCommands":%u,"vkCmdBeginRendering":%u,"extent":[%u,%u],"colors":%u,"rt0":%u,"rtLayout":%d,"ds":%u,"dsLayout":%d,"dsLoad":%d,"dsStore":%d,"vkCmdBindPipeline":%u,"fragmentLibrary":%u,"vs":%u,"fs":%u,"dynamicMask":%u,"depthTest":%d,"depthWrite":%d,"depthCompare":%d,"seq":{"bind":%u,"vkCmdSetDepthTestEnable":%u,"vkCmdSetDepthWriteEnable":%u,"vkCmdSetDepthCompareOp":%u,"draw":%u},"count":%u,"instances":%u,"first":%u,"vertexOffset":%d,"firstInstance":%u})" "\n",
      s.tag.frame, s.tag.ordinal, kinds[s.tag.kind], s.indexed ? "vkCmdDrawIndexed" : "vkCmdDraw",
      label(s.buffer), label(primary), unsigned(s.buffer != primary), pass.id, pass.width,
      pass.height, pass.colors, label(pass.rt), pass.rtLayout, label(pass.ds),
      pass.dsLayout, pass.dsLoad, pass.dsStore, p.id, p.library, p.vs, p.fs, p.dynamic,
      (p.dynamic & 1) ? s.dyn.test : p.depth.test,
      (p.dynamic & 2) ? s.dyn.write : p.depth.write,
      (p.dynamic & 4) ? s.dyn.compare : p.depth.compare,
      s.bind, (p.dynamic & 1) ? s.test : 0u, (p.dynamic & 2) ? s.write : 0u,
      (p.dynamic & 4) ? s.compare : 0u, s.seq, s.count, s.instances, s.first, s.offset, s.firstInstance);
  close(fd);
}

void Recorder::draw(VkCommandBuffer buffer, VkCommandBuffer parent, bool indexed,
                    uint32_t count, uint32_t instances, uint32_t first,
                    int32_t offset, uint32_t firstInstance) {
  Sample s{cs, {}, dyn, ++seq, bind, test, write, compare,
           count, instances, first, firstInstance, offset, indexed, buffer};
  {
    std::lock_guard lock(guard);
    auto it = catalog.find(pipeline);
    if (it != catalog.end()) s.pipe = it->second;
  }
  if (parent) pending.push_back(s);
  else emit(s, pass, buffer);
}

void Recorder::execute(VkCommandBuffer primary, uint32_t count, const VkCommandBuffer* secondary) {
  for (uint32_t i = 0; i < count; ++i)
    for (const Sample& s : pending)
      if (secondary[i] == s.buffer) emit(s, pass, primary);
  reset();
}
}
