#include "adreno_driver.h"

#include <cerrno>
#include <cstdlib>
#include <dlfcn.h>
#include <mutex>
#include <sys/stat.h>
#include <unistd.h>

#ifdef GTA4_HAVE_ADRENOTOOLS
#include <adrenotools/driver.h>
#ifdef GTA4_FOLD8_CE
#include <android/log.h>
#include <fcntl.h>
#include <sys/system_properties.h>
#ifdef __ANDROID__
#include "fold8_ps3_driver.h"
#endif
#endif
#endif

namespace {
// DXVK can keep function pointers across game restarts. The APK contains
// exactly one Turnip build, so retain its handle for the process lifetime.
std::mutex driver_mutex;
void *vulkan_handle = nullptr;
void *get_proc = nullptr;

#ifdef GTA4_HAVE_ADRENOTOOLS
bool setup_cache(const std::string &root, const std::string &path, const char *variable) {
    const auto dir = root + "/" + path;
    if (mkdir(dir.c_str(), 0700) != 0) {
        struct stat st{};
        if (errno != EEXIST || lstat(dir.c_str(), &st) || !S_ISDIR(st.st_mode)) return false;
    }
    return setenv(variable, dir.c_str(), 1) == 0;
}

#ifdef GTA4_FOLD8_CE
// The optional marker selects an isolated pair of cold/warm runs. Changing
// it requires a fresh process, just like changing the bundled Vulkan driver.
std::string private_option(const std::string &path) {
    const int fd = open(path.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return errno == ENOENT ? "default" : "invalid";
    struct stat st{};
    char buf[24];
    const auto n = !fstat(fd, &st) && S_ISREG(st.st_mode) ? read(fd, buf, sizeof buf) : -1;
    close(fd);
    if (n <= 0 || n != st.st_size) return "invalid";
    std::string mode(buf, n);
    if (mode.back() == '\n') mode.pop_back();
    return mode;
}

std::string mesa_mode(const std::string &root) {
    const auto mode = private_option(root + "/fold-mesa");
    if (mode == "default") return mode;
    return mode == "on" || mode == "off" || mode == "driver" ? mode : "invalid";
}

// Turnip reads its tuning policy once, before the first command buffer.
// Leave drirc alone for normal launches. Never pass arbitrary strings to Mesa.
bool setup_gpu(const std::string &root) {
    auto mode = private_option(root + "/fold-autotune");
    auto trace = private_option(root + "/fold-gpu-trace");
    if (mode == "default" && trace == "default") return true;
    if (mode == "bandwidth" || mode == "profiled" || mode == "profiled_imm" ||
        mode == "prefer_gmem" || mode == "prefer_sysmem") {
        if (setenv("TU_AUTOTUNE_ALGO", mode.c_str(), 1)) return false;
    } else if (mode != "default") {
        mode = "invalid";
    }
    if (trace == "startup" || trace == "passes" || trace == "capture" || trace == "both") {
        if (setenv("TU_DEBUG", "startup", 1) || setenv("MESA_LOG_LEVEL", "debug", 1) ||
            setenv("FOLD8_PASS_STATS", "1", 1)) return false;
        if (trace == "passes" || trace == "both") {
            if (!setup_cache(root, "fold-pass-traces", "FOLD8_PASS_DIR") ||
                setenv("MESA_GPU_TRACES", "print", 1) ||
                setenv("TU_GPU_TRACEPOINT", "-all,render_pass", 1) ||
                setenv("MESA_GPU_TRACEFILE", (root + "/fold-pass-traces/gpu-%p-%i.log").c_str(), 1))
                return false;
        }
        if ((trace == "capture" || trace == "both") &&
            !setup_cache(root, "fold-shader-capture", "FOLD8_SHADER_CAPTURE")) return false;
    } else if (trace == "use") {
        if (setenv("FOLD8_SHADER_USE", "1", 1)) return false;
    } else if (trace != "default") {
        trace = "invalid";
    }
    __android_log_print(ANDROID_LOG_INFO, "GTA4Native",
                        "Fold8 GPU autotune=%s trace=%s", mode.c_str(), trace.c_str());
    return true;
}

bool setup_mesa(const std::string &root) {
    const std::string mode = mesa_mode(root);
    const bool diagnostic = mode == "on" || mode == "off" || mode == "driver";
    const auto path = diagnostic ? "mesa_shader_cache_" + mode : "mesa_shader_cache";
    constexpr char key[] = "MESA_SHADER_CACHE_DISABLE";
    char prop[PROP_VALUE_MAX];
    const char *source;
    if (!setup_cache(root, path, "MESA_SHADER_CACHE_DIR")) {
        // Never allow a failed private path to spill into a driver default.
        if (setenv(key, "true", 1)) return false;
        source = "unavailable-off";
    } else if (mode == "off") {
        if (setenv(key, "true", 1)) return false;
        source = "control-off";
    } else if (getenv(key)) {
        source = "environment";
    } else if (__system_property_get("debug.mesa.shader.cache.disable", prop) > 0) {
        source = "debug-property";
    } else if (__system_property_get("vendor.mesa.shader.cache.disable", prop) > 0) {
        source = "vendor-property";
    } else if (mode == "driver" || mode == "invalid") {
        source = "driver-default";
    } else {
        // Mesa f5b314d7e3 defaults to disabled on Android even with a path.
        if (setenv(key, "false", 0)) return false;
        source = "app-on";
    }
    if (diagnostic && setenv("MESA_SHADER_CACHE_SHOW_STATS", "true", 0)) return false;
    __android_log_print(ANDROID_LOG_INFO, "GTA4Native",
                        "Mesa disk cache mode=%s policy=%s", mode.c_str(), source);
    return true;
}
#else
bool setup_mesa(const std::string &root) {
    return setup_cache(root, "mesa_shader_cache", "MESA_SHADER_CACHE_DIR");
}
#endif
#endif
}

std::string gta4::android::LoadBundledTurnip(const std::string &native_lib_dir,
                                            const std::string &data_dir) {
    std::lock_guard<std::mutex> lock(driver_mutex);
    if (vulkan_handle) return {};
#ifdef GTA4_HAVE_ADRENOTOOLS
    if (native_lib_dir.empty() || data_dir.empty()) return "Missing app directories";
    const std::string dir = native_lib_dir + "/";
    constexpr char library[] = "libvulkan_freedreno.so";
    if (access((dir + library).c_str(), R_OK) != 0) return "Missing bundled Mesa Turnip 27";

    unsetenv("TU_DEBUG");
    unsetenv("FD_DEV_FEATURES");
    unsetenv("DXVK_HUD");
#ifdef GTA4_FOLD8_CE
    if (!setup_gpu(data_dir)) return "Cannot initialize Fold8 GPU options";
#endif
    if (!setup_cache(data_dir, "dxvk_shader_cache", "DXVK_SHADER_CACHE_PATH") ||
        !setup_cache(data_dir, "dxvk_state_cache", "DXVK_STATE_CACHE_PATH") ||
        !setup_mesa(data_dir) ||
        setenv("DXVK_STATE_CACHE", "1", 1) != 0)
        return "Cannot initialize shader caches";

    void *handle = adrenotools_open_libvulkan(
        RTLD_NOW | RTLD_LOCAL, ADRENOTOOLS_DRIVER_CUSTOM, nullptr,
        dir.c_str(), dir.c_str(), library, nullptr, nullptr);
    if (!handle) return "Cannot load bundled Mesa Turnip";
    get_proc = dlsym(handle, "vkGetInstanceProcAddr");
    if (!get_proc) {
        dlclose(handle);
        return "Turnip missing vkGetInstanceProcAddr";
    }
#if defined(GTA4_FOLD8_CE) && defined(__ANDROID__)
    struct stat probe{};
    if (data_dir.ends_with("/com.gta4recomp.fold8.lab3/files") &&
        !lstat((data_dir+"/fold-ps3-driver").c_str(),&probe) &&
        S_ISREG(probe.st_mode) && probe.st_uid==getuid() && probe.st_nlink==1 && !probe.st_size) {
        fold_ps3::gpa=reinterpret_cast<PFN_vkGetInstanceProcAddr>(get_proc);
        get_proc=reinterpret_cast<void*>(fold_ps3::instanceProc);
    }
#endif
    vulkan_handle = handle;
    return {};
#else
    return "Missing libadrenotools";
#endif
}

extern "C" {
__attribute__((visibility("default")))
void *gta4_android_get_vk_instance_proc_addr(void) {
    std::lock_guard<std::mutex> lock(driver_mutex);
    return get_proc;
}

__attribute__((visibility("default")))
void *gta4_android_get_vulkan_handle(void) {
    std::lock_guard<std::mutex> lock(driver_mutex);
    return vulkan_handle;
}

__attribute__((visibility("default")))
int gta4_android_is_using_turnip(void) {
    return gta4_android_get_vk_instance_proc_addr() != nullptr;
}
}
