#pragma once
// Included only in the opt-in Android DXVK experiment. Operates on the final
// SPIR-V, after DXVK has applied the resource map, pipeline linkage and FP mode.
#include <atomic>
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <cstring>
#include <cstdint>
#include <fcntl.h>
#include <unistd.h>
#include <vector>
#ifdef __ANDROID__
#include <android/log.h>
#endif

namespace fold8_shader {
struct Entry {
  uint64_t key;
  size_t words;
  const uint32_t* original;
  size_t replacementWords;
  const uint32_t* replacement;
};

#include "fold8_shader_table.h"

inline uint64_t keyOf(const std::vector<uint32_t>& code) {
  uint64_t key = 14695981039346656037ull;
  for (auto word : code)
    key = (key ^ word) * 1099511628211ull;
  return key;
}

inline bool replace(std::vector<uint32_t>& code, uint64_t key) {
  for (const Entry& entry : table) {
    if (entry.words && entry.key == key && code.size() == entry.words
        && !std::memcmp(code.data(), entry.original, code.size() * sizeof(uint32_t))) {
      code.assign(entry.replacement, entry.replacement + entry.replacementWords);
      return true;
    }
  }
  return false;
}

// Never read replacement bytes from the device. Only export for a dedicated
// training run to a pre-created, private directory. No overwrites on repeats.
inline int capture(const char* root, uint64_t key, const std::vector<uint32_t>& code) {
  static std::atomic<size_t> bytes {0};
  size_t size = code.size() * sizeof(uint32_t);
  constexpr size_t limit = 64 * 1024 * 1024;
  if (size > limit || bytes.fetch_add(size) > limit - size) {
    if (size <= limit) bytes.fetch_sub(size);
    return -1;
  }
  int dir = open(root, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
  if (dir < 0) { bytes.fetch_sub(size); return -1; }
  char name[64];
  std::snprintf(name, sizeof(name), "fold8-%016llx-%zu.spv",
                static_cast<unsigned long long>(key), code.size());
  int fd = openat(dir, name, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600);
  int result = fd < 0 ? (errno == EEXIST ? 0 : -1) : 1;
  if (fd >= 0) {
    const char* data = reinterpret_cast<const char*>(code.data());
    for (size_t pos = 0; pos < size;) {
      ssize_t n = write(fd, data + pos, size - pos);
      if (n < 0 && errno == EINTR) continue;
      if (n <= 0) { result = -1; break; }
      pos += size_t(n);
    }
    if (close(fd) != 0) result = -1;
    if (result < 0) unlinkat(dir, name, 0);
  }
  close(dir);
  if (result != 1) bytes.fetch_sub(size);
  return result;
}

inline void process(std::vector<uint32_t>& code) {
  static const std::string root = [] {
    const char* path = std::getenv("FOLD8_SHADER_CAPTURE");
    return std::string(path ? path : "");
  }();
  static const bool collecting = !root.empty() && root[0] == '/';
  static const bool usingTable = [] {
    const char* value = std::getenv("FOLD8_SHADER_USE");
    return value && !std::strcmp(value, "1");
  }();
  if ((!collecting && !usingTable) || code.size() < 5 || code[0] != 0x07230203u)
    return;
  const uint64_t key = keyOf(code);
  static std::atomic<unsigned> hits{0}, skipped{0}, saved{0}, failed{0};
  // Always collect the unmodified baseline, even if both controls are set.
  int exported = collecting ? capture(root.c_str(), key, code) : 0;
  bool hit = !collecting && usingTable && replace(code, key);
  if (exported > 0) ++saved;
  if (exported < 0) ++failed;
  unsigned count = hit ? ++hits : ++skipped;
#ifdef __ANDROID__
  if (count == 1 || !(count % 64) || (exported < 0 && failed.load() == 1)) {
    __android_log_print(ANDROID_LOG_INFO, "Fold8Shader",
        "capture=%u applied=%u skipped=%u saved=%u failed=%u",
        unsigned(collecting), hits.load(), skipped.load(), saved.load(), failed.load());
  }
#else
  (void)count;
#endif
}
} // namespace fold8_shader
