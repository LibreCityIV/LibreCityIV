#pragma once
#include <cstdint>
#include <vector>

// The producer owns next. Only an explicit value captured in the DxvkCs
// command crosses threads. arm() runs after commitGraphicsState, excluding
// barrier resolves, clears and other internal draws emitted by that call.
namespace fold_vk {
struct Tag { uint32_t frame = 0, ordinal = 0, kind = 0; };
extern thread_local Tag next, cs;
extern thread_local bool armed;
inline Tag take(uint32_t kind) {
  Tag t = next;
  next = {};
  t.kind = kind;
  return t;
}
struct Scope {
  Tag saved;
  explicit Scope(Tag t) : saved(cs) { cs = t; }
  ~Scope() { cs = saved; }
};
struct Gate {
  Gate() { armed = cs.frame != 0; }
  ~Gate() { armed = false; }
};
struct Depth {
  int test = -1, write = -1, compare = -1;
};
struct Pipeline {
  uint32_t id = 0, vs = 0, fs = 0, library = 0, dynamic = 0;
  Depth depth;
};
void created(VkPipeline pipeline, const VkGraphicsPipelineCreateInfo& info,
             uint32_t vs, uint32_t fs, VkPipeline fragmentLibrary = VK_NULL_HANDLE);
void destroyed(VkPipeline pipeline);
struct Pass {
  uint32_t id = 0, width = 0, height = 0, colors = 0;
  VkImageView rt = VK_NULL_HANDLE, ds = VK_NULL_HANDLE;
  int rtLayout = -1, dsLayout = -1, dsLoad = -1, dsStore = -1;
};
struct Sample {
  Tag tag;
  Pipeline pipe;
  Depth dyn;
  uint32_t seq, bind, test, write, compare;
  uint32_t count, instances, first, firstInstance;
  int32_t offset;
  bool indexed;
  VkCommandBuffer buffer;
};
struct Recorder {
  Pass pass;
  VkPipeline pipeline = VK_NULL_HANDLE;
  Depth dyn;
  uint32_t seq = 0, bind = 0, test = 0, write = 0, compare = 0;
  std::vector<Sample> pending;
  void reset();
  void begin(const VkRenderingInfo& info);
  void execute(VkCommandBuffer primary, uint32_t count, const VkCommandBuffer* secondary);
  void draw(VkCommandBuffer buffer, VkCommandBuffer parent, bool indexed,
            uint32_t count, uint32_t instances, uint32_t first,
            int32_t offset, uint32_t firstInstance);
};
}
