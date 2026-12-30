#include "../../runtime/d3d9_bridge/fold8_shadow_meter.h"
#include <cassert>
#include <cstdio>

using M = fold_batch::box::Meter;
using Mode = M::Mode;
static_assert(M::total == 4188 && M::warm == 108 && M::span == 102);
static_assert(M::parse("boxaa102") == Mode::Same);
static_assert(M::parse("boxab102") == Mode::Forward);
static_assert(M::parse("boxba102") == Mode::Reverse);
static_assert(M::parse("box36") == Mode::Invalid);
static_assert(M::parse("boxaa102 ") == Mode::Invalid);
static_assert(M::parse(std::string_view("boxab102\0", 9)) == Mode::Invalid);

int main() {
    for (Mode mode : {Mode::Forward, Mode::Reverse, Mode::Same}) {
        unsigned counts[3]{}, sums[3]{}, phase[3][12]{}, hits[3]{}, nclock = 0;
        for (unsigned i=0; i < M::total; ++i) {
            const unsigned a = M::arm(i, mode);
            assert(a <= 2 && M::arm(i,Mode::Invalid) == M::Stock);
            if ((i+1)%3 == 0) ++nclock;
            if (i < 108) {
                assert(a == ("011220"[i/18]-'0'+0u));
                ++hits[a];
                continue;
            }
            unsigned j = i-108;
            unsigned pair = j/204;
            bool second = j%204 >= 102;
            bool b = pair < 10 ? second : !second;
            if (mode == Mode::Reverse) b = !b;
            assert(a == (b ? M::Remove : M::Stock));
            if (i>108 && j%102) assert(a == M::arm(i-1,mode));
            ++counts[a];
            sums[a] += i;
            ++phase[a][i % 12];
        }
        assert(nclock == 1396 && M::arm(4188,mode) == M::Stock);
        for (auto v : hits) assert(v == 36);
        assert(counts[0] == 2040 && !counts[1] && counts[2] == 2040);
        assert(sums[0] == sums[2]);
        for (auto j : {0,2}) for (auto v : phase[j]) assert(v == 170);
    }
    unsigned reads = 0;
    errno = EAGAIN;
    const auto pt = M::sample([&](unsigned i) {
        constexpr unsigned order[] = {0,1,2,0};
        assert(reads < 4 && i == order[reads]);
        errno = EINVAL;
        return uint64_t(11+reads++);
    });
    assert(reads==4 && errno==EAGAIN);
    assert(pt.before==11 && pt.boot==12 && pt.process==13 && pt.after==14);
    assert(pt.valid(12) && !pt.valid(13) && !pt.valid(14));
    for (M::Point x : {M::Point{0,2,3,4}, M::Point{1,0,3,4}, M::Point{1,2,0,4},
                       M::Point{5,2,3,4}}) assert(!x.valid(0));
    std::puts("Fold8 shadow meter: warm-up, sham, two 102-Present orders, 12 phases and bracketed clocks passed");
}
