#pragma once

// Fold-only, opt-in. The producer owns the Present boundary. Other threads
// may append events, but no GPU call is made while the writer lock is held.
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <cstdio>
#include <cstring>
#include <functional>
#include <initializer_list>
#include <mutex>
#include <string>
#include <thread>
#include <sys/stat.h>
#include <unistd.h>

namespace fold_trace {
using Word = uint32_t;
struct Record {
    uint64_t ns, tid;
    Word frame, seq, hr, count;
    char op[48];
    Word args[16];
};
static_assert(sizeof(Record) == 144, "unexpected Fold trace ABI");
static_assert(__BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__, "little-endian capture only");

inline uint64_t now() {
    using namespace std::chrono;
    return duration_cast<nanoseconds>(steady_clock::now().time_since_epoch()).count();
}

// A backend handle is useful only for identity during this process. Do not
// serialize native addresses. A new register after retire starts a new lifetime.
inline Word id(const void *p) {
    if (!p) return 0;
    uintptr_t x = reinterpret_cast<uintptr_t>(p);
    x ^= x >> 17;
    x *= UINT64_C(0x9e3779b97f4a7c15);
    Word token = Word(x ^ (x >> 32));
    return token ? token : 1;
}

struct Stats {
    Word draws, tex, vb, ib, rt, vs, ps;
    uint64_t states, hits, constants;
};

struct Recorder {
    std::mutex mutex;
    std::atomic<bool> enabled{false};
    std::atomic<Word> detail{0};
#if defined(GTA4_PASS953) && (defined(__ANDROID__) || defined(GTA4_MAC_VISUAL))
    std::atomic<Word> first953{0};
#endif
    std::atomic<Word> draws{0};
    bool probe = false, strict = false, inspect = false, literal = false, coords = false;
    std::string root, directory, request, stem;
    FILE *frames = nullptr, *actions = nullptr, *commands = nullptr;
    Word next = 1, remaining = 0, seq = 0, dropped = 0, inputs = 0;
    bool write_error = false;
    static constexpr Word limit = 196608; // 27 MiB, plus one final record
    static void close_file(FILE *&file) {
        if (file) std::fclose(file);
        file = nullptr;
    }
    void close() {
        std::lock_guard<std::mutex> hold(mutex);
        enabled.store(false);
        detail.store(0);
#if defined(GTA4_PASS953) && (defined(__ANDROID__) || defined(GTA4_MAC_VISUAL))
        first953.store(0);
#endif
        close_file(commands); // interrupted traces retain their .part suffix
        close_file(actions);
        close_file(frames);
        remaining = inputs = 0;
        next = 1;
    }
    void start(const char *files) {
        close();
        unsetenv("GTA4_FOLD_NO_FTZ32");
        unsetenv("GTA4_FOLD_NO_FC2");
        unsetenv("GTA4_FOLD_VECTOR");
        unsetenv("GTA4_FOLD_Z_DIR");
        unsetenv("GTA4_FOLD_VK_DIR");
        if (!files || !*files) return;
        std::lock_guard<std::mutex> hold(mutex);
        root = files;
        if (::access((root + "/fold-watch").c_str(), F_OK) != 0) return;
        const std::string parent = root + "/fold-traces";
        ::mkdir(parent.c_str(), 0700);
        directory = parent + "/" + std::to_string(now());
        if (::mkdir(directory.c_str(), 0700) != 0) return;
        request = root + "/fold-capture";
        probe = strict = inspect = literal = coords = false;
        if (FILE *test = std::fopen((root + "/fold-sky").c_str(), "r")) {
            char mode[8]{};
            const auto length = std::fread(mode, 1, sizeof(mode), test);
            strict = length == 4 && std::memcmp(mode, "less", 4) == 0;
            coords = length == 2 && std::memcmp(mode, "uv", 2) == 0;
            literal = coords || (length == 7 && std::memcmp(mode, "literal", 7) == 0);
            const bool vector = length == 6 && std::memcmp(mode, "vector", 6) == 0;
            const bool fp = length == 2 && std::memcmp(mode, "fp", 2) == 0;
            const bool noftz = length == 5 && std::memcmp(mode, "noftz", 5) == 0;
            inspect = literal || vector || fp || noftz || (length == 5 && std::memcmp(mode, "depth", 5) == 0);
            probe = (length == 0 || strict || inspect) && !std::ferror(test);
            std::fclose(test);
            if (probe && inspect) {
                setenv("GTA4_FOLD_Z_DIR", directory.c_str(), 1);
                if (fp) setenv("GTA4_FOLD_NO_FC2","1",1);
                if (noftz) setenv("GTA4_FOLD_NO_FTZ32", "1", 1);
                if (vector) setenv("GTA4_FOLD_VECTOR", "1", 1);
            }
            if (probe) setenv("GTA4_FOLD_VK_DIR", directory.c_str(), 1);
        }
        frames = std::fopen((directory + "/frames.csv").c_str(), "w");
        actions = std::fopen((directory + "/actions.csv").c_str(), "w");
        if (!frames || !actions) {
            close_file(frames);
            close_file(actions);
            return;
        }
        std::fputs("frame,ns,draws,tex,vb,ib,rt,vs,ps,states,hits,constants,inputs,hr,events,dropped,capture\n", frames);
        std::fputs("frame,ns,op,a,b\n", actions);
        std::fprintf(stderr, "[FoldTrace] start %s\n", directory.c_str());
        enabled.store(true);
    }
    void append(const char *op, Word hr, std::initializer_list<Word> args, bool final = false) {
        if (!commands) return;
        if ((seq >= limit && !final) || args.size() > 16 || std::strlen(op) >= 48) {
            ++dropped;
            return;
        }
        static thread_local const uint64_t tid = std::hash<std::thread::id>{}(std::this_thread::get_id());
        Record r{now(), tid, detail.load(), ++seq, hr, Word(args.size()), {}, {}};
        std::memcpy(r.op, op, std::strlen(op));
        if (args.size()) std::memcpy(r.args, args.begin(), args.size() * sizeof(Word));
        if (std::fwrite(&r, sizeof(r), 1, commands) != 1) write_error = true;
    }
    void action(const char *op, Word a, Word b) {
        if (!enabled.load(std::memory_order_relaxed)) return;
        std::lock_guard<std::mutex> hold(mutex);
        if (!actions) return;
        std::fprintf(actions, "%u,%llu,%s,%u,%u\n", next,
                     static_cast<unsigned long long>(now()), op, a, b);
        ++inputs;
        append(op, 0, {a, b});
    }
#ifdef GTA4_PASS953
    // Sampled while frame N is in progress. Start with the next complete frame.
    bool pass953(Word game_ms, bool foot = false) {
        std::lock_guard<std::mutex> hold(mutex);
        if (!enabled.load() || !actions || !frames || commands || remaining ||
            ::access(request.c_str(), F_OK) == 0) return false;
        if (std::fprintf(actions, "%u,%llu,pass953.%s,953,%u\n", next,
                         static_cast<unsigned long long>(now()), foot ? "foot" : "capture", game_ms) < 0) return false;
        ++inputs;
        remaining = 3;
#if defined(__ANDROID__) || defined(GTA4_MAC_VISUAL)
        first953.store(next + 1);
#endif
        return true;
    }
#endif
    void arm() {
        if (!remaining) {
#if defined(GTA4_PASS953) && (defined(__ANDROID__) || defined(GTA4_MAC_VISUAL))
            first953.store(0);
#endif
            if (::access(request.c_str(), F_OK) != 0) return;
            FILE *control = std::fopen(request.c_str(), "r");
            if (!control) return;
            const int c = std::fgetc(control);
            int tail = std::fgetc(control);
            if (tail == '\n') tail = std::fgetc(control);
            const bool valid = !std::ferror(control) && tail == EOF &&
                               (c == EOF || (c >= '1' && c <= '3'));
            std::fclose(control);
            if (::unlink(request.c_str()) != 0) return;
            if (!valid) {
                std::fprintf(stderr, "[FoldTrace] rejected capture length\n");
                return;
            }
            remaining = c == EOF ? 1u : Word(c - '0');
        }
        stem = directory + "/" + std::to_string(next);
        commands = std::fopen((stem + ".bin.part").c_str(), "wb");
        if (!commands) {
            remaining = 0;
            std::fprintf(stderr, "[FoldTrace] could not open frame %u\n", next);
            return;
        }
        std::setvbuf(commands, nullptr, _IOFBF, 128 * 1024);
        --remaining;
        write_error = false;
        seq = dropped = 0;
        draws.store(0);
        detail.store(next);
        append("frame.begin", 0, {1});
    }
    std::string image(Word n) {
        if (!n || n != detail.load()) return {};
        std::lock_guard<std::mutex> hold(mutex);
        return commands && n == detail.load() ? stem + ".ppm.part" : std::string{};
    }
    void presented(Word n, Word hr, const Stats &s, bool called = true) {
        if (!enabled.load(std::memory_order_relaxed)) return;
        std::lock_guard<std::mutex> hold(mutex);
        if (!frames) return;
        const bool captured = commands != nullptr;
        const char *status = called ? "off" : "skipped";
        if (captured) {
            append("frame.end", hr, {s.draws, dropped}, true);
            const bool aligned = n == detail.exchange(0);
            if (std::fclose(commands)) write_error = true;
            commands = nullptr;
            const bool saved = !write_error && aligned &&
                std::rename((stem + ".ppm.part").c_str(), (stem + ".ppm").c_str()) == 0 &&
                std::rename((stem + ".bin.part").c_str(), (stem + ".bin").c_str()) == 0;
            status = !saved ? "failed" : dropped ? "partial" :
                     !called ? "skipped" : hr ? "present_error" : "ok";
            std::fprintf(stderr, "[FoldTrace] frame=%u events=%u dropped=%u capture=%s\n", n, seq, dropped, status);
            if (!saved) remaining = 0;
        }
        std::fprintf(frames, "%u,%llu,%u,%u,%u,%u,%u,%u,%u,%llu,%llu,%llu,%u,%u,%u,%u,%s\n",
            n, (unsigned long long)now(), s.draws, s.tex, s.vb, s.ib, s.rt, s.vs, s.ps,
            (unsigned long long)s.states, (unsigned long long)s.hits, (unsigned long long)s.constants,
            inputs, hr, captured ? seq : 0, captured ? dropped : 0, status);
        if (captured || n % 30 == 0) {
            std::fflush(frames);
            std::fflush(actions);
        }
        inputs = 0;
        next = n + 1;
        arm();
    }
};
inline Recorder writer;
inline Word frame() { return writer.detail.load(std::memory_order_relaxed); }
inline bool active() { return frame() != 0; }
inline void event(const char *op, Word hr, std::initializer_list<Word> args) {
    Word n = frame();
    if (!n) return;
    std::lock_guard<std::mutex> hold(writer.mutex);
    if (frame() == n) writer.append(op, hr, args);
}
} // namespace fold_trace
