#include "../../runtime/d3d9_bridge/fold8_pace.h"
#include <cassert>
#include <cstdio>

int main() {
    using fold_batch::Pace;
    static_assert(Pace::total == 3492 && Pace::warm == 36);
    unsigned last = 0, changes = 0;
    for (unsigned base = 0; base < Pace::total; base += 36) {
        unsigned count[2][3]{}, sum[2]{};
        for (unsigned n = base; n < base + 36; ++n) {
            unsigned arm = Pace::packed(n);
            ++count[arm][n%3];
            sum[arm] += n;
            if (n && Pace::packed(n-1) != arm) {
                assert(n-last == (last ? 18 : 9));
                ++changes;
                last = n;
            }
        }
        assert(sum[0] == sum[1]);
        for (auto &a : count) for (auto c : a) assert(c == 6);
    }
    assert(Pace::total-last == 9 && changes == 194);
    std::puts("PASS: fixed warm-up, 96 centered cycles, 194 transitions and balanced phases");
}
