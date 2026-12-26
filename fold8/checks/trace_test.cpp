// From the repository root, with OUT set to a temporary directory:
// clang++ -std=c++17 -O1 -g -Wall -Wextra -Werror -pthread -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer -Iruntime/d3d9_bridge fold8/checks/trace_test.cpp -o "$OUT/trace_test" && "$OUT/trace_test"
// Exercises the production writer with synthetic input. No Android, GPU or game data.
#include "fold8_trace.h"
#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <set>
#include <stdexcept>
#include <vector>

using namespace fold_trace;
namespace fs = std::filesystem;
using std::string;

#define CHECK(test) do { if (!(test)) throw std::runtime_error( \
    "trace_test.cpp:" + std::to_string(__LINE__) + " " #test); } while (false)

// Pin the disk layout independently of how the writer initializes the record.
static_assert(sizeof(Record) == 144 && offsetof(Record, ns) == 0 && offsetof(Record, tid) == 8);
static_assert(offsetof(Record, frame) == 16 && offsetof(Record, seq) == 20);
static_assert(offsetof(Record, hr) == 24 && offsetof(Record, count) == 28);
static_assert(offsetof(Record, op) == 32 && offsetof(Record, args) == 80);
constexpr Stats stats{11, 12, 13, 14, 15, 16, 17, 5000000001, 5000000002, 5000000003};
constexpr char frame_header[] =
    "frame,ns,draws,tex,vb,ib,rt,vs,ps,states,hits,constants,inputs,hr,events,dropped,capture";
constexpr char action_header[] = "frame,ns,op,a,b";
constexpr char counters[] = ",11,12,13,14,15,16,17,5000000001,5000000002,5000000003,";
constexpr char pixel[] = "P6\n1 1\n255\nRGB";
static fs::path root;

static void put(const fs::path &path, const string &data) {
    std::ofstream out(path, std::ios::binary);
    out << data;
    out.close();
    CHECK(out.good());
}

static fs::path start() {
    writer.start(root.c_str());
    CHECK(writer.enabled && !active() && writer.image(0).empty());
    return writer.directory;
}

static void arm(const string &length) {
    put(root / "fold-capture", length);
    CHECK(!active() && writer.image(1).empty());
    writer.presented(1, 0, stats);
    CHECK(!fs::exists(root / "fold-capture"));
    CHECK(frame() == 2 && writer.image(1).empty() && writer.image(3).empty());
}

// Compare all columns except the monotonic timestamp, which has its own check.
static void csv(const fs::path &path, const char *header, const std::vector<string> &expected) {
    std::ifstream in(path);
    string row;
    CHECK(std::getline(in, row) && row == header);
    uint64_t previous = 0;
    for (const auto &want : expected) {
        CHECK(std::getline(in, row));
        const auto first = row.find(',') + 1;
        const auto stamp = row.substr(first, row.find(',', first) - first);
        const auto ns = std::stoull(stamp);
        CHECK(ns && ns >= previous && ns <= now() && stamp == std::to_string(ns));
        previous = ns;
        CHECK(row.erase(first - 1, stamp.size() + 1) == want);
    }
    CHECK(!std::getline(in, row) && in.eof());
}

static std::vector<Record> read_frame(const fs::path &dir, Word n, Word count, bool part = false) {
    const auto base = dir / std::to_string(n);
    const auto path = base.string() + (part ? ".bin.part" : ".bin");
    CHECK(fs::file_size(path) == size_t(count) * 144);
    std::ifstream in(path, std::ios::binary);
    std::vector<Record> records(count);
    CHECK(in.read(reinterpret_cast<char *>(records.data()), count * 144));
    uint64_t previous = 0;
    for (Word i = 0; i < count; ++i) {
        const auto &r = records[i];
        CHECK(r.ns && r.ns >= previous && r.frame == n && r.seq == i + 1);
        CHECK(r.count <= 16 && r.op[0] && !r.op[47]);
        for (auto j = std::strlen(r.op); j < 48; ++j) CHECK(!r.op[j]);
        for (Word j = r.count; j < 16; ++j) CHECK(!r.args[j]);
        previous = r.ns;
    }
    CHECK(previous <= now());
    if (!part) {
        CHECK(!fs::exists(base.string() + ".bin.part") && !fs::exists(base.string() + ".ppm.part"));
        std::ifstream image(base.string() + ".ppm", std::ios::binary);
        CHECK(string(std::istreambuf_iterator<char>(image), {}) == pixel);
    }
    return records;
}

static void match(const Record &r, const string &op, Word hr, std::initializer_list<Word> args) {
    CHECK(op == r.op && r.hr == hr && args.size() == r.count);
    CHECK(std::equal(args.begin(), args.end(), r.args));
}

static void disabled() {
    put(root / "fold-capture", "1");
    for (const char *files : {static_cast<const char *>(nullptr), "", root.c_str()}) {
        writer.start(files);
        writer.action("ignored", 0, 0);
        event("ignored", 0, {});
        writer.presented(1, 0, stats);
        CHECK(!writer.enabled && !active() && writer.image(2).empty());
        CHECK(!fs::exists(root / "fold-traces") && fs::exists(root / "fold-capture"));
    }
    fs::remove(root / "fold-capture");
    put(root / "fold-watch", "");
}

static void independent_float_modes() {
    for (const string mode : {"depth", "noftz", "fp", "noftz", "depth", "noftzX"}) {
        put(root / "fold-sky", mode);
        start();
        const auto* ftz = std::getenv("GTA4_FOLD_NO_FTZ32");
        const auto* fc2 = std::getenv("GTA4_FOLD_NO_FC2");
        CHECK((mode == "noftz") ? (ftz && string(ftz) == "1") : ftz == nullptr);
        CHECK((mode == "fp") ? (fc2 && string(fc2) == "1") : fc2 == nullptr);
        CHECK(!std::getenv("GTA4_FOLD_VECTOR"));
        CHECK(writer.inspect == (mode != "noftzX") && !writer.literal && !writer.coords);
    }
    fs::remove(root / "fold-sky");
}

static void boundary_and_ids() {
    const auto dir = start();
    writer.presented(28, 0, stats);
    writer.action("key", 41, 1);
    put(root / "fold-capture", "1");
    event("before", 0, {});
    writer.presented(29, 0, stats);
    CHECK(frame() == 30 && writer.image(29).empty() && writer.image(31).empty());
    CHECK(writer.image(30) == dir / "30.ppm.part");
    CHECK(fs::exists(dir / "30.bin.part") && !fs::exists(dir / "30.bin"));
    int objects[2]{};
    const Word handle = id(objects);
    CHECK(id(nullptr) == 0 && handle && handle == id(objects) && handle != id(objects + 1));
    event("register", 0, {101, handle, 2, 64, 32, 0, 21, 1, 0, 100});
    writer.action("key", 41, 0);
    event("draw", 0x8876086c, {101, 2, 0xffffffffu});
    event("retire", 0, {101, handle, 2});
    put(writer.image(30), pixel);
    writer.presented(30, 0, stats);
    CHECK(!active() && writer.image(30).empty());
    event("after", 0, {});
    auto records = read_frame(dir, 30, 6);
    match(records[0], "frame.begin", 0, {1});
    match(records[1], "register", 0, {101, handle, 2, 64, 32, 0, 21, 1, 0, 100});
    match(records[2], "key", 0, {41, 0});
    match(records[3], "draw", 0x8876086c, {101, 2, 0xffffffffu});
    match(records[4], "retire", 0, {101, handle, 2});
    match(records[5], "frame.end", 0, {11, 0});
    for (auto &row : records) CHECK(row.tid == std::hash<std::thread::id>{}(std::this_thread::get_id()));
    // A completed capture must already be readable, before shutdown.
    csv(dir / "actions.csv", action_header, {"29,key,41,1", "30,key,41,0"});
    std::vector<string> rows = {"28" + string(counters) + "0,0,0,0,off",
                                "29" + string(counters) + "1,0,0,0,off",
                                "30" + string(counters) + "1,0,6,0,ok"};
    csv(dir / "frames.csv", frame_header, rows);
    writer.presented(31, 0, stats);
    writer.close();
    rows.push_back("31" + string(counters) + "0,0,0,0,off");
    csv(dir / "frames.csv", frame_header, rows);
    CHECK(!fs::exists(dir / "29.bin") && !fs::exists(dir / "31.bin"));
}

static void lengths() {
    for (const string length : {"0", "4", "x", "10", "3junk", "1\n2", "2\n\n"}) {
        const auto dir = start();
        put(root / "fold-capture", length);
        writer.presented(1, 0, stats);
        CHECK(!active() && !fs::exists(root / "fold-capture") && !fs::exists(dir / "2.bin.part"));
    }
    for (const string length : {"", "1", "2\n", "3"}) {
        const auto dir = start();
        arm(length);
        const Word total = length.empty() ? 1 : length[0] - '0';
        std::vector<string> rows{"1" + string(counters) + "0,0,0,0,off"};
        for (Word n = 2; n < 2 + total; ++n) {
            CHECK(frame() == n && writer.image(n) == dir / (std::to_string(n) + ".ppm.part"));
            const Word hr = n == 3 ? 0x80000001u : 0;
            put(writer.image(n), pixel);
            writer.presented(n, hr, stats);
            const auto records = read_frame(dir, n, 2);
            match(records.front(), "frame.begin", 0, {1});
            match(records.back(), "frame.end", hr, {11, 0});
            rows.push_back(std::to_string(n) + counters +
                           (hr ? "0,2147483649,2,0,present_error" : "0,0,2,0,ok"));
        }
        CHECK(!active() && writer.image(2 + total).empty());
        csv(dir / "frames.csv", frame_header, rows);
        csv(dir / "actions.csv", action_header, {});
    }
}

static void interrupted() {
    const auto dir = start();
    arm("3");
    writer.action("press", 1, 2);
    put(writer.image(2), pixel);
    const auto again = start(); // implicitly closes an unfinished capture
    CHECK(again != dir && fs::exists(dir / "2.ppm.part") && !fs::exists(dir / "2.ppm"));
    CHECK(!fs::exists(dir / "2.bin"));
    match(read_frame(dir, 2, 2, true).back(), "press", 0, {1, 2});
    csv(dir / "actions.csv", action_header, {"2,press,1,2"});
    csv(dir / "frames.csv", frame_header, {"1" + string(counters) + "0,0,0,0,off"});
    writer.action("fresh", 3, 4);
    writer.presented(1, 0, stats);
    CHECK(!active());
    writer.close();
    writer.close();
    csv(again / "actions.csv", action_header, {"1,fresh,3,4"});
    csv(again / "frames.csv", frame_header, {"1" + string(counters) + "1,0,0,0,off"});

    for (Word n : {2u, 3u}) {
        const auto failed = start();
        arm("3");
        if (n == 3) put(writer.image(2), pixel); // misaligned Present, otherwise missing image
        writer.presented(n, 0, stats);
        CHECK(!active() && !fs::exists(failed / "2.bin") && !fs::exists(failed / "2.ppm"));
        match(read_frame(failed, 2, 2, true).back(), "frame.end", 0, {11, 0});
        csv(failed / "frames.csv", frame_header, {"1" + string(counters) + "0,0,0,0,off",
                                                std::to_string(n) + counters + "0,0,2,0,failed"});
    }
}

static void skipped() {
    const auto dir = start();
    arm("1");
    put(writer.image(2), pixel); // A backbuffer readback can precede a skipped Present.
    writer.presented(2, 0, stats, false);
    csv(dir / "frames.csv", frame_header, {"1" + string(counters) + "0,0,0,0,off",
                                          "2" + string(counters) + "0,0,2,0,skipped"});
}

static void parallel_events() {
    const auto dir = start();
    arm("1");
    constexpr Word producers = 4, events = 1024;
    std::array<std::thread, producers> workers;
    std::atomic<Word> ready{0};
    for (Word i = 0; i < producers; ++i) {
        workers[i] = std::thread([i, &ready] {
            ++ready;
            while (ready.load() < producers) std::this_thread::yield();
            for (Word n = 0; n < events; ++n) event("worker", 0, {i, n});
        });
    }
    for (auto &worker : workers) worker.join();
    put(writer.image(2), pixel);
    writer.presented(2, 0, stats);
    const auto records = read_frame(dir, 2, producers * events + 2);
    match(records.front(), "frame.begin", 0, {1});
    match(records.back(), "frame.end", 0, {11, 0});
    std::array<uint64_t, producers> tids{};
    std::array<Word, producers> seen{};
    for (size_t j = 1; j + 1 < records.size(); ++j) {
        const auto &r = records[j];
        const Word i = r.args[0];
        CHECK(i < producers);
        if (!seen[i]) tids[i] = r.tid;
        CHECK(tids[i] == r.tid);
        match(r, "worker", 0, {i, seen[i]++});
    }
    CHECK(std::set<uint64_t>(tids.begin(), tids.end()).size() == producers);
    for (Word count : seen) CHECK(count == events);
}

static void capacity() {
    const auto dir = start();
    arm("1");
    constexpr Word limit = 196608;
    const auto max_op = string(47, 'X');
    event(max_op.c_str(), 0, {1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16});
    event((max_op + "Y").c_str(), 0, {});
    event("oversized", 0, {1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17});
    for (Word seq = 3; seq <= limit; ++seq) event("item", 0, {seq});
    event("excess", 0, {});
    put(writer.image(2), pixel);
    writer.presented(2, 0, stats);
    const auto records = read_frame(dir, 2, limit + 1);
    match(records.front(), "frame.begin", 0, {1});
    match(records[1], max_op, 0, {1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16});
    for (Word seq = 3; seq <= limit; ++seq) match(records[seq - 1], "item", 0, {seq});
    match(records.back(), "frame.end", 0, {11, 3});
    csv(dir / "frames.csv", frame_header, {"1" + string(counters) + "0,0,0,0,off",
                                          "2" + string(counters) + "0,0,196609,3,partial"});
}

int main() {
    auto pattern = (fs::temp_directory_path() / "fold8-trace-XXXXXX").string();
    if (!::mkdtemp(pattern.data())) return 2;
    root = pattern;
    try {
        disabled();
        independent_float_modes();
        boundary_and_ids();
        lengths();
        interrupted();
        skipped();
        parallel_events();
        capacity();
        writer.close();
        fs::remove_all(root);
        std::puts("PASS: default off, n+1, 144-byte ABI, IDs, CSV, lengths, interruption, restart, "
                  "missing/misaligned image, four producers, 196608 events plus frame.end");
        return 0;
    } catch (const std::exception &error) {
        writer.close();
        std::fprintf(stderr, "FAIL: %s (trace directory %s)\n", error.what(), root.c_str());
        return 1;
    }
}
