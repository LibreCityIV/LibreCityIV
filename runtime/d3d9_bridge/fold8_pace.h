#pragma once
#include <cstdint>

namespace fold_batch {
// One warm-up cycle followed by 96 fixed cycles. Each physical arm lasts
// 18 Presents. Splitting P at the edges balances the centers of P and B.
// Advance on Present, never on a successful query or draw.
struct Pace {
    static constexpr uint32_t cycle = 36, warm = cycle, total = warm + 96 * cycle;
    static constexpr bool packed(uint32_t n) {
        return n % cycle >= 9 && n % cycle < 27;
    }
};
}
