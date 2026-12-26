// Compile with clang++ -std=c++17 -DGTA4_PASS953=1 -pthread in a host test.
// In the temporary directory used for pass953.c --save, supply capture.frame,
// capture.game_ms and done.frame from pass953_inspect.scene(). No GPU calls.
#include "../../runtime/d3d9_bridge/fold8_trace.h"
#include <cassert>
#include <charconv>
#include <filesystem>
#include <fstream>

namespace fs = std::filesystem;
using namespace fold_trace;

static Word number(const char *arg) {
    Word n;
    const auto *end=arg+std::strlen(arg);
    auto parsed=std::from_chars(arg,end,n);
    assert(parsed.ec==std::errc{} && parsed.ptr==end);
    return n;
}

int main(int argc, char **argv) {
    assert(argc==4);
    const Word trigger=number(argv[1]), stamp=number(argv[2]), last=number(argv[3]);
    assert(trigger && trigger<last && last<=10000 && last-trigger>=3);
    assert(!fs::exists("trace") && fs::create_directory("mock-recorder"));
    assert(!writer.pass953(stamp));
    std::ofstream("mock-recorder/fold-watch").close();
    writer.start("mock-recorder");
    assert(writer.enabled);
    for (Word n=1; n<=last; ++n) {
        if (n==trigger) {
            std::ofstream("mock-recorder/fold-capture").close();
            assert(!writer.pass953(stamp)); // an explicit capture takes precedence
            assert(fs::remove("mock-recorder/fold-capture"));
            assert(writer.pass953(stamp) && !writer.pass953(stamp));
        }
        if (n>trigger && n<=trigger+3) {
            assert(!writer.pass953(stamp) && frame()==n);
            // A single synthetic pixel lets the production writer finalize the pair.
            std::ofstream(writer.image(n),std::ios::binary) << "P6\n1 1\n255\nRGB";
        } else assert(!frame());
        writer.presented(n,0,{});
    }
    writer.close();
    assert(!writer.pass953(stamp));
    fs::rename(writer.directory,"trace");
    assert(fs::remove("mock-recorder/fold-watch"));
    assert(fs::remove("mock-recorder/fold-traces") && fs::remove("mock-recorder"));
    std::puts("PASS carrec953 production recorder, synthetic Presents and pixels");
}
