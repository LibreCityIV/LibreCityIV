#include <algorithm>
#include <cassert>
#include <new>
#include <utility>
#include "util/rc/util_rc.h"
#include "util/util_flags.h"

namespace dxvk {
class DxvkContext;
#include "chunk.inc"
}
using namespace dxvk;

// VkDrawIndexedIndirectCommand layout, also usable without the Vulkan submodule.
static unsigned destroyed;
struct Draw {
    uint32_t count, instances, index;
    int32_t base;
    uint32_t first;
    ~Draw() { ++destroyed; }
};
static_assert(sizeof(Draw) == 20 && alignof(Draw) == 4);

int main() {
    DxvkCsChunk chunk;
    chunk.init(DxvkCsChunkFlag::SingleUse);
    for (unsigned pass = 1; pass <= 2; ++pass) {
        unsigned seen = 0;
        auto draw = [&](DxvkContext*, Draw* args, uint32_t n) {
            assert(n == seen + 1);
            for (unsigned i = 0; i < n; ++i)
                assert(args[i].count == n && args[i].first == i);
        };
        using Cmd = DxvkCsDataCmd<decltype(draw), Draw>;
        constexpr auto full = (DxvkCsChunkSize - sizeof(Cmd)) / sizeof(Draw);
        for (unsigned n : {1u, 2u, 3u}) {
            auto* block = chunk.pushCmd<Draw>(draw, 1);
            assert(block);
            for (unsigned i = 0; i < n; ++i) {
                // A failed command must leave the preceding array appendable.
                if (i == 1)
                    assert(!chunk.pushCmd<Draw>(draw, full));
                void* ptr = i ? chunk.pushData(block, 1) : block->first();
                assert(ptr && ptr == block->at(i));
                new (ptr) Draw{n, 1, 0, -1, i};
            }
            assert(chunk.push([&](DxvkContext*) { ++seen; }));
        }
        chunk.executeAll(nullptr);
        assert(chunk.empty() && seen == 3 && destroyed == 6 * pass);
    }
}
