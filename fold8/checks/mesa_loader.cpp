// Build the original Android loader with a stand-in for the three platform APIs.
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <dlfcn.h>
#include <sys/system_properties.h>
#include <thread>
#include "adreno_driver.h"

int __system_property_get(const char *key, char *out) {
    const char *value = std::getenv(key);
    if (!value) return 0;
    assert(std::strlen(value) < PROP_VALUE_MAX);
    std::strcpy(out, value);
    return int(std::strlen(value));
}

extern "C" void vkGetInstanceProcAddr() {}

static int loads = 0;
void *adrenotools_open_libvulkan(int, int, const char *, const char *, const char *,
                                const char *, const char *, void **) {
    ++loads;
    // Observe the policy at driver load time, before any game code can set it.
    for (const char *key : {"MESA_SHADER_CACHE_DIR", "MESA_SHADER_CACHE_DISABLE",
                            "MESA_SHADER_CACHE_SHOW_STATS", "DXVK_SHADER_CACHE_PATH",
                            "TU_AUTOTUNE_ALGO", "TU_DEBUG", "MESA_LOG_LEVEL", "MESA_GPU_TRACES",
                            "MESA_GPU_TRACEFILE", "TU_GPU_TRACEPOINT", "FOLD8_SHADER_CAPTURE",
                            "FOLD8_SHADER_USE", "FOLD8_PASS_STATS"}) {
        const auto *v = std::getenv(key);
        if (v) std::printf("%s=%s\n", key, v);
    }
    return dlopen(nullptr, RTLD_NOW);
}

int main() {
    using gta4::android::LoadBundledTurnip;
    assert(!gta4_android_is_using_turnip());
    std::thread workers[6];
    for (auto &worker : workers) worker = std::thread([] {
        assert(LoadBundledTurnip(".", "files").empty());
        assert(gta4_android_is_using_turnip());
        assert(gta4_android_get_vk_instance_proc_addr() && gta4_android_get_vulkan_handle());
    });
    for (auto &worker : workers) worker.join();
    assert(loads == 1);
    // A changed control takes effect in the next process only.
    const bool saved = !std::rename("files/fold-mesa", "files/fold-mesa.old");
    FILE *marker = std::fopen("files/fold-mesa", "w");
    assert(marker && std::fputs("off\n", marker) >= 0 && !std::fclose(marker));
    const char *before = std::getenv("MESA_SHADER_CACHE_DISABLE");
    const std::string policy = before ? before : "";
    assert(LoadBundledTurnip(".", "files").empty() && loads == 1);
    const char *after = std::getenv("MESA_SHADER_CACHE_DISABLE");
    assert(policy == (after ? after : ""));
    assert(!std::remove("files/fold-mesa"));
    if (saved) assert(!std::rename("files/fold-mesa.old", "files/fold-mesa"));
}
