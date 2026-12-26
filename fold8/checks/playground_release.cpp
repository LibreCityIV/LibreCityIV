// Build only against the privately generated header in playground_release_test.py.
#include "fold8_trace.h"
#include <cassert>
#include <filesystem>
#include <fstream>

using namespace fold_trace;
namespace fs = std::filesystem;

static void key(Word down) { writer.action("input.key", 17, down); }

static void negative() {
    for (unsigned i = 0; i < 11; ++i) {
        writer.start(".");
        assert(writer.enabled);
        if (i) writer.action("play.arm", i == 1 ? 4 : 3, 0);
        if (i == 2) writer.action("play.arm", 3, 0);
        if (i == 3) writer.play_deadline = now();
        if (i != 4) key(1);
        if (i == 5) key(1);
        writer.presented(1, 0, {});
        if (i == 6) writer.start(".");
        key(0);
        if (i == 10) key(0);
        assert(!active());
        writer.presented(i == 7 ? 3 : 2, i == 8 ? 1 : 0, {}, i != 9);
        assert(!active());
        // A bad sequence cannot be repaired by a later unrelated key pair.
        key(1);
        writer.presented(4, 0, {});
        key(0);
        writer.presented(5, 0, {});
        assert(!active());
        writer.close();
    }
}

int main() {
    std::ofstream("fold-watch").close();
    negative();
    // Interrupted frame must not arm a second capture.
    writer.start(".");
    writer.action("play.arm", 3, 0);
    key(1);
    writer.presented(1, 0, {});
    key(0);
    writer.presented(2, 0, {});
    assert(frame() == 3);
    writer.presented(3, 0, {}); // Missing .ppm.part
    assert(!active());
    writer.close();

    // Replay the frame numbers of the old trace. Inputs, pixels, commands
    // and monotonic timestamps are synthetic.
    for (Word count = 1; count <= 3; ++count) {
        writer.start(".");
        for (Word n = 1; n <= 2120; ++n) {
            if (n == 1479) {
                writer.action("teleport", 2, 1);
                writer.action("play.arm", count, 0);
                std::ofstream("fold-capture") << '1';
            }
            if (n == 1950) key(1);
            if (n == 1965) writer.action("input.button", 17, 0);
            if (n == 1988) key(0);
            bool capture = 1988 < n && n <= 1988 + count;
            assert(frame() == (capture ? n : 0));
            if (capture) {
                event("probe", 0, {n});
                std::ofstream(writer.image(n)) << "P6\n1 1\n255\nRGB";
            }
            writer.presented(n, 0, {});
        }
        writer.close();
        assert(fs::remove("fold-capture"));
        fs::rename(writer.directory, "trace" + std::to_string(count));
    }
}
