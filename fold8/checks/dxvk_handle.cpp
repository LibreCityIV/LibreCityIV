// The test runner extracts the actual instance and result types from dxvk_graphics.h.
#include <atomic>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <future>
#include <thread>

using VkPipeline = unsigned;
using VkBool32 = unsigned;
using DxvkAttachmentMask = unsigned;
constexpr unsigned VK_NULL_HANDLE = 0, VK_FALSE = 0;

// Pause after the first fastHandle load, before evaluating the branch operand.
static std::promise<void> sampled, published;
static auto resumeReader = published.get_future();
static bool pauseReader = false;
static void beforeBranch() {
    if (pauseReader) {
        sampled.set_value();
        resumeReader.wait();
    }
}
#define likely(x) (beforeBranch(), bool(x))
#include "dxvk_instance_probe.h"

int main() {
    using Type = DxvkGraphicsPipelineType;
    DxvkGraphicsPipelineInstance pipeline(1, 0, 123);
    auto base = pipeline.getHandle();
    auto start = sampled.get_future();
    std::thread worker([&] {
        start.wait();
        pipeline.fastHandle.store(2);
        published.set_value();
    });
    pauseReader = true;
    auto concurrent = pipeline.getHandle();
    pauseReader = false;
    worker.join();
    auto fast = pipeline.getHandle();

    assert(base.type == Type::BasePipeline && fast.type == Type::FastPipeline);
    assert(concurrent.type == (concurrent.handle == 1 ? Type::BasePipeline : Type::FastPipeline));
    assert(base.attachments == 123 && concurrent.attachments == 123 && fast.attachments == 123);
    std::printf("%u/%u/%u\n", base.handle, concurrent.handle, fast.handle);
}
