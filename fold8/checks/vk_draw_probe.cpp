// Mac test. Include selected methods from the temporary patched tree only.
#include <vulkan/vulkan_core.h>
#include <cassert>
#include <functional>
#include <thread>
#include "vk_draw.inc"
#include "marker.inc"

#define unlikely(x) (x)
#define likely(x) (x)
#define STDMETHODCALLTYPE
enum class DxvkCmdBuffer { ExecBuffer };
enum class D3D9CmdType { None, Draw, DrawIndexed };
using UINT = unsigned;
using INT = int;
using D3DPRIMITIVETYPE = int;
using D3D9DeviceLock = int;
using HRESULT = int;
constexpr int D3DERR_INVALIDCALL = -1, D3D_OK = 0;
const auto primary = VkCommandBuffer(uintptr_t(1));
const auto secondary = VkCommandBuffer(uintptr_t(2));
const auto library = VkPipeline(uintptr_t(3));
const auto linked = VkPipeline(uintptr_t(4));
const auto optimized = VkPipeline(uintptr_t(5));

struct Commands {
  fold_vk::Recorder m_fold;
  VkCommandBuffer m_execBuffer = VK_NULL_HANDLE;
  VkCommandBuffer getCmdBuffer(DxvkCmdBuffer = DxvkCmdBuffer::ExecBuffer) {
    return m_execBuffer ? secondary : primary;
  }
  bool m_checkpoints = false;
  struct { bool execCommands; } m_cmd{};
  template<class... A> void debugDraw(A...) { abort(); }
  template<class... A> void debugMarker(A...) { abort(); }
  struct MockVk {
    unsigned indexed = 0, direct = 0;
    template<class... A> void vkCmdDrawIndexed(A...) { ++indexed; }
    template<class... A> void vkCmdDraw(A...) { ++direct; }
    template<class... A> void vkCmdSetDepthTestEnable(A...) {}
    template<class... A> void vkCmdSetDepthWriteEnable(A...) {}
    template<class... A> void vkCmdSetDepthCompareOp(A...) {}
    template<class... A> void vkCmdBindPipeline(A...) {}
    template<class... A> void vkCmdBeginRendering(A...) {}
    template<class... A> void vkCmdEndRendering(A...) {}
  } driver, *m_vkd = &driver;
#include "commands.inc"
};

struct DxvkContext {
  Commands* m_cmd;
  template<bool Indexed, class T> void run(uint32_t count, T* draws) {
    // Simulate an internal helper blit during commitGraphicsState.
    m_cmd->cmdDraw(3, 1, 0, 0);
#include "draw.inc"
  }
  void draw(UINT n, const VkDrawIndirectCommand* d) { run<false>(n, d); }
  void drawIndexed(UINT n, VkDrawIndexedIndirectCommand* d) { run<true>(n, d); }
};

struct D3D9DeviceEx {
  struct { const char* vertexDecl = "present"; } m_state;
  struct { bool streamsInstanced = false, streamsUsed = false; } m_iaState;
  int LockDevice() { return 0; }
  int GetInstanceCount() { return 2; }
  UINT GetVertexCount(int, UINT count) { return count * 3; }
  template<class... A> void UploadPerDrawData(A...) {}
  template<class... A> void PrepareDraw(A...) {}
  struct Block {
    alignas(16) char buf[64];
    void* first() { return buf; }
    void* pushData(Block*, UINT) { abort(); }
  } block, *m_csData = &block, *m_csChunk = &block;
  D3D9CmdType m_csDataType = D3D9CmdType::Draw;
  std::function<void(DxvkContext*)> work;
  template<class T, class F> void EmitCsCmd(D3D9CmdType type, UINT n, F fn) {
    m_csDataType = type;
    work = [this, n, fn](DxvkContext* c) { fn(c, static_cast<T*>(block.first()), n); };
  }
  int DrawPrimitive(int, UINT, UINT);
  int DrawIndexedPrimitive(int, INT, UINT, UINT, UINT, UINT);
};
#include "device.inc"

int main() {
  VkDynamicState dyn[] = {VK_DYNAMIC_STATE_DEPTH_TEST_ENABLE, VK_DYNAMIC_STATE_DEPTH_WRITE_ENABLE,
                          VK_DYNAMIC_STATE_DEPTH_COMPARE_OP};
  VkPipelineDynamicStateCreateInfo state{};
  state.dynamicStateCount = 3;
  state.pDynamicStates = dyn;
  VkGraphicsPipelineCreateInfo ci{};
  ci.pDynamicState = &state;
  fold_vk::created(library, ci, 0, 0);
  fold_vk::created(linked, {}, 11, 12, library);
  VkPipelineDepthStencilStateCreateInfo depth{};
  depth.depthTestEnable = depth.depthWriteEnable = 1;
  depth.depthCompareOp = VK_COMPARE_OP_GREATER;
  ci = {};
  ci.pDepthStencilState = &depth;
  fold_vk::created(optimized, ci, 13, 14);

  VkRenderingAttachmentInfo color{}, ds{};
  color.imageView = VkImageView(uintptr_t(6));
  ds.imageView = VkImageView(uintptr_t(7));
  VkRenderingInfo info{};
  info.pColorAttachments = &color;
  info.colorAttachmentCount = 1;
  info.pDepthAttachment = &ds;
  info.renderArea.extent = {1200, 800};
  auto exec = DxvkCmdBuffer::ExecBuffer;
  Commands cmd;
  DxvkContext context{&cmd};
  D3D9DeviceEx d;
  fold8_dxvk_marker(19, 91);
  assert(d.DrawPrimitive(0, 0, 0) == 0 && !fold_vk::next.frame && !d.work);
  cmd.m_execBuffer = primary;
  for (auto op : {VK_COMPARE_OP_LESS_OR_EQUAL, VK_COMPARE_OP_NEVER, VK_COMPARE_OP_LESS_OR_EQUAL}) {
    fold8_dxvk_marker(21, 17);
    assert(d.DrawPrimitive(0, 4, 2) == 0 && d.m_csDataType == D3D9CmdType::None);
    fold8_dxvk_marker(0, 0);
    std::thread consumer([&] {
      cmd.cmdBindPipeline(exec, VK_PIPELINE_BIND_POINT_GRAPHICS, linked);
      cmd.cmdSetDepthTest(true);
      cmd.cmdSetDepthWrite(false);
      cmd.cmdSetDepthCompareOp(op);
      d.work(&context);
    });
    consumer.join();
  }
  assert(access("21.vk", F_OK) && cmd.m_fold.pending.size() == 3);
  cmd.m_execBuffer = nullptr;
  cmd.cmdBeginRendering(exec, &info);
  cmd.m_fold.execute(primary, 1, &secondary);
  cmd.cmdEndRendering(exec);
  fold8_dxvk_marker(21, 18);
  assert(d.DrawIndexedPrimitive(0, -3, 0, 9, 7, 3) == 0);
  cmd.cmdBeginRendering(exec, &info);
  cmd.cmdBindPipeline(exec, VK_PIPELINE_BIND_POINT_GRAPHICS, optimized);
  d.work(&context);
  cmd.cmdEndRendering(exec);
  assert(cmd.driver.direct == 7 && cmd.driver.indexed == 1);
  fold_vk::destroyed(optimized);
}
