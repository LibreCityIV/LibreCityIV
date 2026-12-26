// Offline host probe. Stub Android calls and use an in-memory ELF fixture.
#include <array>
#include <atomic>
#include <cassert>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <limits.h>
#include <string>
#include <sys/mman.h>
#include <sys/stat.h>
#include <thread>
#include <unistd.h>

namespace names {
struct android_namespace_t {};
struct android_dlextinfo {
    int flags, library_fd;
    android_namespace_t *library_namespace;
};
constexpr int ANDROID_DLEXT_USE_NAMESPACE = 1, ANDROID_DLEXT_USE_LIBRARY_FD = 2;
static std::atomic<int> opens{}, closes{}, loads{}, seen[1000]{};
static thread_local int current;
static int new_fd() { return current = opens.fetch_add(1); }
static int open(const char *, int, int) { return new_fd(); }
static int close(int fd) { assert(fd == current); ++closes; return 0; }
static bool elf_soname_patch(const char *, int fd, const char *name) {
    assert(current == fd && strlen(name) == 3 && strspn(name, "0123456789") == 3);
    int id = atoi(name);
    assert(!seen[id].exchange(1));
    return id % 2 == 0;
}
static void *android_dlopen_ext(const char *path, int, android_dlextinfo *info) {
    assert(info->library_fd == current && path == "/proc/self/fd/" + std::to_string(current));
    ++loads;
    return nullptr;
}
#define syscall(...) new_fd()
#include "names.inc"
#undef syscall
static void run() {
    std::thread callers[8];
    for (auto &t : callers) t = std::thread([] {
        for (int i = 0; i < 130; ++i)
            assert(!linkernsbypass_namespace_dlopen_unique("fixture", i % 2 ? "tmp" : nullptr, 0, nullptr));
    });
    for (auto &t : callers) t.join();
    assert(opens == 1000 && closes == 1000 && loads == 500);
    for (auto &n : seen) assert(n == 1);
}
}

namespace copying {
// Model only fields used by the routine. NDK compilation checks the actual ABI.
struct Ehdr { size_t e_shoff, e_shnum, e_shentsize; };
struct Shdr { size_t sh_type, sh_link, sh_entsize, sh_offset, sh_size; };
struct Dyn { int d_tag; struct { size_t d_val; } d_un; };
using Half = uint16_t;
using Xword = uint64_t;
constexpr int SHT_DYNAMIC = 6, DT_SONAME = 14;
struct File {
    Ehdr header;
    Shdr sections[2];
    Dyn symbol;
    char name[16];
};
static File in, out;
static int opened, closed, mapped, unmapped, reads;
enum Failure { None, NoMap, ShortRead, NoInput, NoSize };
static Failure failure;
static int open(const char *, int) { if (failure == NoInput) return -1; ++opened; return 0; }
static int close(int fd) { assert(fd == 0); ++closed; return 0; }
static int fake_stat(int, struct stat *st) { st->st_size = sizeof(in); return 0; }
static int ftruncate(int, off_t) { return failure == NoSize ? -1 : 0; }
static void *mmap(void *, size_t, int, int, int, off_t) {
    if (failure == NoMap) return MAP_FAILED;
    ++mapped;
    return &out;
}
static int munmap(void *p, size_t n) { assert(p == &out && n == sizeof(out)); ++unmapped; return 0; }
static ssize_t read(int fd, void *p, size_t n) {
    assert(fd == 0);
    if (!reads++) { errno = EINTR; return -1; }
    if (failure == ShortRead && reads > 2) return 0;
    size_t take = n > 13 ? 13 : n;
    memcpy(p, reinterpret_cast<char *>(&in) + sizeof(in) - n, take);
    return take;
}
#define ElfW(t) t
#define fstat fake_stat
#include "copy.inc"
#undef fstat
#undef ElfW
static void run() {
    for (int i = 0; i < 11; ++i) {
        in = {{offsetof(File, sections), 2, sizeof(Shdr)},
              {{SHT_DYNAMIC, 1, sizeof(Dyn), offsetof(File, symbol), sizeof(Dyn)},
               {0, 0, 0, offsetof(File, name), sizeof(in.name)}},
              {DT_SONAME, {0}}, "libfixture.so"};
        failure = i <= NoSize ? static_cast<Failure>(i) : None;
        if (i == 5) in.header.e_shoff = sizeof(in);
        if (i == 6) in.sections[0].sh_link = 2;
        if (i == 7) in.sections[0].sh_entsize = 0;
        if (i == 8) in.symbol.d_un.d_val = sizeof(in.name);
        if (i == 9) in.sections[1].sh_size = 2;
        if (i == 10) in.symbol.d_tag = 0;
        reads = 0;
        assert(elf_soname_patch("fixture", 7, "009") == (i == 0));
        if (!i) assert(!strcmp(out.name, "009fixture.so"));
        assert(opened == closed && mapped == unmapped);
    }
}
}
int main() {
    names::run();
    copying::run();
    puts("PASS: 1000 unique names, 8 callers, failure cleanup, 11 copy cases");
}
