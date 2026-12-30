#pragma once
#include <cerrno>
#include <filesystem>
#include <fcntl.h>
#include <stdexcept>
#include <sys/file.h>
#include <unistd.h>

// Keep successful locks until process exit, including guest shutdown and _exit.
// A crashed process releases its claims without deleting any shared lock file.
namespace visual_session {
constexpr int maximum = 4;
class Claim {
    int fd = -1;
public:
    Claim() = default;
    Claim(const Claim&) = delete;
    ~Claim() { release(); }
    void release() {
        if (fd >= 0) close(fd);
        fd = -1;
    }
    bool take(const std::filesystem::path &file, int kind) {
        if (fd < 0) fd = open(file.c_str(), O_CREAT|O_RDWR|O_CLOEXEC|O_NOFOLLOW, 0600);
        if (fd < 0) throw std::runtime_error("cannot open Mac session lock");
        if (!flock(fd, kind|LOCK_NB)) return true;
        if (errno == EWOULDBLOCK) return false;
        throw std::runtime_error("cannot lock Mac session");
    }
};

class Admission {
    Claim gate, global, slots[maximum];
public:
    // Called repeatedly by one waiter. Serialize admission while an exclusive
    // request drains prior sessions. Legacy EX users still use the same inode.
    int attempt(const std::filesystem::path &dir, int limit) {
        if (limit < 0 || limit > maximum) throw std::runtime_error("invalid session limit");
        if (limit && !gate.take(dir/"gta4-visual-admit.lock", LOCK_EX)) return -1;
        if (!global.take(dir/"gta4-visual-session.lock", limit > 1 ? LOCK_SH : LOCK_EX)) return -1;
        if (limit <= 1) { gate.release(); return 0; }
        auto file = [&](int i) { return dir/("gta4-visual-slot-" + std::to_string(i) + ".lock"); };
        // Block slots above our own limit until exit, even if a different
        // checkout requests a wider pool. Lowering a limit drains excess slots.
        for (int i = limit; i < maximum; ++i)
            if (!slots[i].take(file(i), LOCK_SH)) return -1;
        for (int i = 0; i < limit; ++i) {
            if (slots[i].take(file(i), LOCK_EX)) {
                gate.release();
                return i;
            }
        }
        return -1;
    }
};
}
