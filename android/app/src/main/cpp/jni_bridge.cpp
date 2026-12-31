// Fold8 CE Android lifecycle, input, display and telemetry.

#include "adreno_driver.h"
#include "session.h"

#include <android/log.h>
#include <android/native_window.h>
#include <android/native_window_jni.h>
#include <algorithm>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <dirent.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <fstream>
#include <jni.h>
#include <memory>
#include <mutex>
#include <new>
#include <optional>
#include <pthread.h>
#include <sched.h>
#include <sstream>
#include <string>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/types.h>
#include <thread>
#include <unistd.h>
#include <utility>
#include <vector>

#ifdef GTA4_LINK_RUNTIME
#include "guest_runtime.h"
#ifdef GTA4_BUILDER_MODS
extern "C" int gta4_win32_start_modpack(const char *dir, int required);
#endif
#include "iv_slot.h"
#include "audio_backend.h"
#include "fold8_host.h"
#include "binkw32_shim.h"
#include "dispatch.h"
#include "dxvk_backend.h"
#include "mem.h"
#include "native_overrides.h"
#include "pe_loader.h"
#include "rage_fixes.h"
#include "rp6_glyphs.h"
#include "sched_rp6.h"
#include "tls_seh.h"
#include "win32_common.h"

#ifdef GTA4_ENABLE_SDL2
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL_main.h>
#include "sdl_rp6_input.h"
#endif
#else
#ifdef GTA4_ENABLE_SDL2
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL_main.h>
#endif
#endif

#define GTA4_JNI_LOGI(...) __android_log_print(ANDROID_LOG_INFO, "GTA4JNI", __VA_ARGS__)
#define GTA4_JNI_LOGW(...) __android_log_print(ANDROID_LOG_WARN, "GTA4JNI", __VA_ARGS__)
#define GTA4_JNI_LOGE(...) __android_log_print(ANDROID_LOG_ERROR, "GTA4JNI", __VA_ARGS__)

#include "frame_times.h"
#include "battery_meter.h"
#include "suspend_marker.h"
#include "fold8_window.h"
#ifdef GTA4_IV_WEATHER
#include "iv_weather.h"
#include "iv_ripples.h"
#endif
#ifdef GTA4_IV_GETUP
#include "ce_getup.h"
#endif
#ifdef GTA4_FOLD8_CE
#include "fold8_adpf.h"
#endif

#if defined(GTA4_FOLD8_CE) && defined(GTA4_ENABLE_DXVK_NATIVE)
extern "C" int gta4_dxvk_window_api_v1(void);
extern "C" void gta4_fold_start(const char *files);
extern "C" int gta4_fold_profiler_start(int fd);
extern "C" void gta4_fold_profiler_pause(int paused);
extern "C" void gta4_fold_profiler_flush(void);
extern "C" void gta4_fold_profiler_stop(void);
extern "C" void gta4_fold_action(const char *op, uint32_t first, uint32_t second);
#endif

namespace {

std::mutex g_state_mutex;
// A recreated Activity can request a launch while its predecessor is still
// finishing an import. Keep disk I/O off the UI thread and never wait here.
std::mutex g_slot_launch_mutex;
FoldWindow g_window;
std::atomic<bool> g_app_paused{false};
std::atomic<uint32_t> g_refresh_millihz{0};

std::atomic<int> g_ui_scale_mode{1};       // 0=1.0x, 1=1.25x (Default), 2=1.40x
std::atomic<int> g_glyph_mode{0};          // 0=Auto(FW), 1=Retro, 2=Xbox, 3=Original
std::atomic<int> g_micro_hud_mode{1};      // 0=Off, 1=Compact, 2=Detailed
std::atomic<bool> g_rumble_enabled{true};
std::atomic<bool> g_touch_shortcuts{true};

std::thread g_telemetry_thread;
std::mutex g_telem_mtx;
std::mutex g_telem_cv_mtx;
std::condition_variable g_telem_cv;
std::atomic<bool> g_telem_stop{false};
std::string g_last_status = "Idle (ready to configure)";
std::string g_game_data_dir;
std::string g_internal_data_dir;
std::string g_active_docs_dir;

// JVM + Activity callback state for Silver-core isolated GTA4_Rumble thread ONLY.
// CRITICAL: Never attach GTA4_Main (on Prime CPU 7) to ART/JavaVM!
JavaVM *g_jvm = nullptr;
std::mutex g_jni_cb_mutex;
jobject g_activity_ref = nullptr;
jmethodID g_mid_on_rumble = nullptr;

std::atomic<int64_t> g_last_hot_recreate_us{0};
std::atomic<int32_t> g_main_thread_tid{0};
std::atomic<bool> g_main_thread_promoted{false};
std::atomic<bool> g_render_thread_pinned{false};
std::atomic<bool> g_affinity_needs_refresh{false};
std::atomic<uint32_t> g_present_tick_counter{0};
std::atomic<int> g_telem_cpu7_mhz{0};
std::atomic<bool> g_bench_extracted{false};
BatteryMeter g_battery;
FrameTimes g_frame_times;
thread_local uint64_t g_present_segment = 0;
gta4::Session g_session;
#ifdef GTA4_FOLD8_CE
std::atomic<bool> g_wake_on_stop{false};
#endif

int64_t MonotonicNowNs() {
    struct timespec ts{};
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return static_cast<int64_t>(ts.tv_sec) * 1000000000LL + static_cast<int64_t>(ts.tv_nsec);
}

void SetTelemetryActive(bool active) {
    const auto phase = g_session.phase();
    active = active && (phase == gta4::Session::Phase::Running || phase == gta4::Session::Phase::Loading);
    const int64_t now = MonotonicNowNs();
    g_frame_times.setActive(active, now);
    g_battery.setActive(active, now);
    if (!active) g_telem_cpu7_mhz.store(0, std::memory_order_relaxed);
}

void StopSurfaceWaits() {
    SetTelemetryActive(false);
    g_window.stop(true);
}

void RevokeWindow() {
    SetTelemetryActive(false);
    const uint32_t generation = g_window.generation();
    const int64_t start = MonotonicNowNs();
    auto *old = static_cast<ANativeWindow *>(g_window.revoke(
        std::chrono::milliseconds(1500), [generation](uint32_t pending) {
            GTA4_JNI_LOGE("Surface retirement timed out: gen=%u users=%u", generation, pending);
            g_session.surfaceTimeout([] {
                StopSurfaceWaits();
#ifdef GTA4_LINK_RUNTIME
                gta4_win32_wake_for_shutdown();
#endif
            });
        }));
    if (!old) return;
#if defined(GTA4_LINK_RUNTIME) && defined(GTA4_ENABLE_DXVK_NATIVE)
    GTA4_JNI_LOGI("Surface gen=%u users=0 retire_ms=%.3f", generation, (MonotonicNowNs() - start) / 1e6);
    // A native event only covers work preceding it. A timeout does not
    // authorize dropping a borrow, and a signal does not confirm display.
    const int64_t query = MonotonicNowNs();
    const auto event = gta4_dxvk_wait_for_surface_event();
    const double wait_ms = (MonotonicNowNs() - query) / 1e6;
    if (event == GTA4_DXVK_WAIT_EVENT_SIGNALED || event == GTA4_DXVK_WAIT_NO_DEVICE) {
        GTA4_JNI_LOGI("Surface gen=%u event=%s wait_ms=%.3f", generation,
                      event == GTA4_DXVK_WAIT_EVENT_SIGNALED ? "signaled" : "no_device", wait_ms);
    } else {
        GTA4_JNI_LOGW("Surface gen=%u event=unconfirmed code=%d wait_ms=%.3f",
                      generation, static_cast<int>(event), wait_ms);
    }
    gta4_dxvk_notify_surface_changed(g_window.generation());
#endif
    ANativeWindow_release(old);
    GTA4_JNI_LOGI("Surface gen=%u released total_ms=%.3f", generation, (MonotonicNowNs() - start) / 1e6);
}

void ApplyNativeWindowFrameRate(ANativeWindow *win) {
    // Resolve the Android 11 API lazily for the API 29 build.
    using SetRate = int32_t (*)(ANativeWindow *, float, int8_t);
    static const auto set_rate = reinterpret_cast<SetRate>(
        dlsym(RTLD_DEFAULT, "ANativeWindow_setFrameRate"));
    if (win && set_rate) {
        const int32_t rc = set_rate(win, 60.0f, 0);
        if (rc) GTA4_JNI_LOGW("Initial 60 Hz request failed (%d)", rc);
    }
}

std::string JStringToStd(JNIEnv *env, jstring jstr) {
    if (!jstr) return {};
    const char *chars = env->GetStringUTFChars(jstr, nullptr);
    if (!chars) return {};
    std::string result(chars);
    env->ReleaseStringUTFChars(jstr, chars);
    return result;
}

bool OwnsActivity(JNIEnv *env, jobject thiz) {
    std::lock_guard<std::mutex> lk(g_jni_cb_mutex);
    return g_activity_ref && env->IsSameObject(g_activity_ref, thiz);
}

#ifdef GTA4_LINK_RUNTIME
struct RumbleAttachment {
    JNIEnv *env = nullptr;
    JavaVM *attached = nullptr;
    ~RumbleAttachment() {
        if (attached) attached->DetachCurrentThread();
    }
};

// Executed exclusively on sched_rp6's Silver-core (CPU 0-2) GTA4_Rumble thread.
// Attaches to JavaVM ONCE on that dedicated Silver thread and never touches GTA4_Main (CPU 7).
void AndroidRumbleWorkerHandler(const gta4_rumble_event_t *ev, void * /*user*/) {
    if (!ev || !g_rumble_enabled.load(std::memory_order_acquire)) return;
    JavaVM *jvm = g_jvm;
    if (!jvm) return;

    thread_local RumbleAttachment thread;
    if (!thread.env) {
        const jint rc = jvm->GetEnv(reinterpret_cast<void **>(&thread.env), JNI_VERSION_1_6);
        if (rc == JNI_EDETACHED) {
            JavaVMAttachArgs args{};
            args.version = JNI_VERSION_1_6;
            args.name = const_cast<char *>("GTA4_Rumble");
            if (jvm->AttachCurrentThread(&thread.env, &args) != JNI_OK) return;
            thread.attached = jvm;
        } else if (rc != JNI_OK) {
            return;
        }
    }
    JNIEnv *env = thread.env;
    jobject act;
    jmethodID mid;
    {
        std::lock_guard<std::mutex> lk(g_jni_cb_mutex);
        if (!g_activity_ref || !g_mid_on_rumble) return;
        act = env->NewLocalRef(g_activity_ref);
        mid = g_mid_on_rumble;
    }
    // The Activity may be replaced while Java posts to the main looper.
    if (act) {
        env->CallVoidMethod(act, mid, static_cast<jlong>(g_session.current()),
            static_cast<jint>(0), static_cast<jint>(ev->left_motor),
            static_cast<jint>(ev->right_motor), static_cast<jint>(ev->duration_ms));
        env->DeleteLocalRef(act);
    }
    if (env->ExceptionCheck()) env->ExceptionClear();
}

extern "C" {
#ifdef GTA4_FOLD8_CE
void           gta4_user32_request_close(void);
#endif
ANativeWindow *gta4_android_get_native_window(void);
void           gta4_android_get_window_size(uint32_t *out_w, uint32_t *out_h);
uint32_t       gta4_android_get_surface_generation(void);
int            gta4_android_wait_for_surface(uint32_t timeout_ms);
int            gta4_android_begin_present(void);
void           gta4_android_end_present(void);
}

void WireAndroidPlatformHooks() {
    gta4_d3d9_window_hooks_t win_hooks{};
    win_hooks.get_native_window = [](uint32_t) -> void * {
        return gta4_android_get_native_window();
    };
    win_hooks.pump_events = []() {
#ifdef GTA4_ENABLE_SDL2
        gta4_sdl_pump_events();
#endif
    };
    win_hooks.get_surface_generation = gta4_android_get_surface_generation;
    win_hooks.wait_for_surface = gta4_android_wait_for_surface;
    win_hooks.begin_present = gta4_android_begin_present;
    win_hooks.end_present = gta4_android_end_present;
    gta4_d3d9_set_window_hooks(&win_hooks);

#ifdef GTA4_ENABLE_SDL2
    gta4_window_hooks_t u32_hooks{};
    u32_hooks.create_window = gta4_sdl_create_window;
    u32_hooks.destroy_window = gta4_sdl_destroy_window;
    u32_hooks.resize_window = gta4_sdl_resize_window;
    u32_hooks.get_native_window = gta4_sdl_get_window;
    u32_hooks.pump_events = gta4_sdl_pump_events;
    u32_hooks.consume_quit = gta4_sdl_consume_quit;
    u32_hooks.get_display_size = gta4_android_get_window_size;
    gta4_user32_set_window_hooks(&u32_hooks);
#endif
}
#endif

#ifdef GTA4_FOLD8_CE
bool FileExists(const std::string &path) {
    struct stat st{};
    return stat(path.c_str(), &st) == 0 && S_ISREG(st.st_mode);
}
#ifdef GTA4_IV_WEATHER
// Respect the same writable and update overlays as IV. A replacement
// lighting effect can repurpose ReflectionParams or change pass indices.
bool StockWeatherShader(const char *shader, off_t length, uint64_t expected) {
    char path[1024]{};
    if (gta4_win32_resolve_path(shader,
                                path, sizeof(path), 0)) return false;
    struct stat st{};
    if (stat(path, &st) || !S_ISREG(st.st_mode) || st.st_size != length) return false;
    FILE *file = fopen(path, "rb");
    if (!file) return false;
    uint64_t hash = UINT64_C(14695981039346656037);
    uint8_t bytes[4096];
    while (size_t n = fread(bytes, 1, sizeof(bytes), file)) {
        for (size_t i = 0; i < n; ++i) hash = (hash ^ bytes[i]) * UINT64_C(1099511628211);
    }
    const bool match = feof(file) && !ferror(file) && hash == expected;
    fclose(file);
    return match;
}
#endif
#endif

bool DirExists(const std::string &path) {
    struct stat st{};
    return stat(path.c_str(), &st) == 0 && S_ISDIR(st.st_mode);
}

bool EnsureDir(const std::string &dir) {
    if (dir.empty()) return false;
    std::string cur;
    for (size_t i = 0; i < dir.size(); ++i) {
        cur.push_back(dir[i]);
        if (dir[i] == '/' && cur.size() > 1) {
            mkdir(cur.c_str(), 0755);
        }
    }
    return mkdir(cur.c_str(), 0755) == 0 || DirExists(dir);
}

std::string JoinPath(const std::string &a, const std::string &b) {
    if (a.empty()) return b;
    if (a.back() == '/') return a + b;
    return a + "/" + b;
}

bool EndsWithNoCase(const std::string &s, const char *suffix) {
    const size_t slen = strlen(suffix);
    if (s.size() < slen) return false;
    return strncasecmp(s.c_str() + s.size() - slen, suffix, slen) == 0;
}

std::atomic<bool> g_logcat_pipe_started{false};

void StartStderrLogcatForwarder() {
    if (g_logcat_pipe_started.exchange(true)) return;
    int pfd[2];
    if (pipe(pfd) != 0) return;
    setvbuf(stderr, nullptr, _IOLBF, 0);
    dup2(pfd[1], STDERR_FILENO);
    close(pfd[1]);
    const int read_fd = pfd[0];
    std::thread([read_fd]() {
        (void)pthread_setname_np(pthread_self(), "GTA4_LogPipe");
#ifdef GTA4_LINK_RUNTIME
        gta4_sched_pin_role(GTA4_THREAD_BACKGROUND);
#endif
        char buf[1024];
        std::string line;
        for (;;) {
            const ssize_t n = read(read_fd, buf, sizeof(buf));
            if (n <= 0) break;
            for (ssize_t i = 0; i < n; ++i) {
                if (buf[i] == '\n') {
                    if (!line.empty()) {
                        __android_log_write(ANDROID_LOG_INFO, "GTA4Native", line.c_str());
                        line.clear();
                    }
                } else if (buf[i] != '\r') {
                    line.push_back(buf[i]);
                    if (line.size() >= 960) {
                        __android_log_write(ANDROID_LOG_INFO, "GTA4Native", line.c_str());
                        line.clear();
                    }
                }
            }
        }
        if (!line.empty()) {
            __android_log_write(ANDROID_LOG_INFO, "GTA4Native", line.c_str());
        }
        close(read_fd);
    }).detach();
}

// Android identifies the process as app_process64, so DXVK misses the GTAIV.exe profile.
constexpr char kDxvkConfig[] =
    "d3d9.deferSurfaceCreation = True; d3d9.maxFrameRate = 30; d3d9.supportDFFormats = False";

#if defined(GTA4_FOLD8_CE) && defined(GTA4_ENABLE_DXVK_NATIVE)
// Presence is only a startup observation. A nonempty directory does not
// establish that this particular scene was already compiled.
const char *CacheContents(const char *variable) {
    const char *path = getenv(variable);
    DIR *dir = path ? opendir(path) : nullptr;
    if (!dir) return "unknown";
    const char *state = "empty";
    errno = 0;
    while (dirent *entry = readdir(dir)) {
        if (strcmp(entry->d_name, ".") && strcmp(entry->d_name, "..")) {
            state = "nonempty";
            break;
        }
    }
    if (errno) state = "unknown";
    closedir(dir);
    return state;
}

struct FoldProfileSession {
    explicit FoldProfileSession(const std::string &dir, int episode, bool run_guest) {
        auto requested = [&](const char *name) {
            return access(JoinPath(dir, name).c_str(), F_OK) == 0;
        };
        if (!run_guest || episode || dir.empty() || !FileExists(JoinPath(dir, "fold-profiler"))) return;
        const auto file = JoinPath(dir, "fold-profiler-" + std::to_string(getpid()) +
                                  "-" + std::to_string(MonotonicNowNs()) + ".csv");
        const int fd = open(file.c_str(), O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600);
        if (fd < 0) {
            GTA4_JNI_LOGW("FoldProfiler open failed (%d)", errno);
            return;
        }
        if (dprintf(fd, "# version=1\n# dxvk_sha256=%s\n# dxvk_config=%s\n"
                    "# turnip=%d\n# refresh_millihz=%u\n# default_size=%ux%u\n"
                    "# dxvk_shader_cache=%s\n# dxvk_state_cache=%s\n# mesa_cache=%s\n"
                    "# watch_requested=%d\n# capture_at_start=%d\n# batch_requested=%d\n"
                    "# trace_files=%d\n# stream_wait=%d\n# adpf_requested=%d\n",
                    FOLD_DXVK_SHA, getenv("DXVK_CONFIG") ? getenv("DXVK_CONFIG") : "unset",
                    gta4_android_is_using_turnip(), g_refresh_millihz.load(),
                    GTA4_DEFAULT_WIDTH, GTA4_DEFAULT_HEIGHT,
                    CacheContents("DXVK_SHADER_CACHE_PATH"), CacheContents("DXVK_STATE_CACHE_PATH"),
                    CacheContents("MESA_SHADER_CACHE_DIR"), requested("fold-watch"),
                    requested("fold-capture"), requested("fold-batch"), !!getenv("GTA4_TRACE_FILES"),
                    !FileExists(JoinPath(dir, "fold-stream-off")),
                    FileExists(JoinPath(dir, "fold-adpf"))) < 0) {
            close(fd);
        } else if (gta4_fold_profiler_start(fd)) {  // Takes ownership in all cases.
            gta4_fold_profiler_pause(g_app_paused.load());
            return;
        }
        unlink(file.c_str());
        GTA4_JNI_LOGW("FoldProfiler unavailable");
    }
    ~FoldProfileSession() { gta4_fold_profiler_stop(); }
};
#endif

void SetStatus(const std::string &status) {
    std::lock_guard<std::mutex> lock(g_state_mutex);
    g_last_status = status;
}

struct CachedSysfsNode {
    const char *path = nullptr;
    int fd = -1;
    bool probed = false;
    bool permanently_blocked = false;
    bool retry_on_enoent = false;
    int64_t retry_after_ns = 0;
};

std::mutex g_sysfs_mtx;

bool ReadCachedSysfsLong(CachedSysfsNode *node, long *out_val, bool entire = false) {
    if (!node || !node->path) return false;
    std::lock_guard<std::mutex> lk(g_sysfs_mtx);
    if (node->permanently_blocked) return false;

    if (node->fd < 0) {
        const int64_t now = MonotonicNowNs();
        if (node->probed && now < node->retry_after_ns) {
            return false;
        }
        node->probed = true;
        if (::access(node->path, R_OK) != 0) {
            if (!node->retry_on_enoent || errno == EACCES || errno == EPERM) {
                node->permanently_blocked = true;
            } else {
                node->retry_after_ns = now + 5000000000LL;
            }
            return false;
        }
        const int fd = ::open(node->path, O_RDONLY | O_CLOEXEC);
        if (fd < 0) {
            if (!node->retry_on_enoent || errno == EACCES || errno == EPERM) {
                node->permanently_blocked = true;
            } else {
                node->retry_after_ns = now + 5000000000LL;
            }
            return false;
        }
        node->fd = fd;
    }

    char buf[64]{};
    const ssize_t n = ::pread(node->fd, buf, sizeof(buf) - 1, 0);
    if (n <= 0) {
        const int err = errno;
        ::close(node->fd);
        node->fd = -1;
        if (!node->retry_on_enoent || err == EACCES || err == EPERM) {
            node->permanently_blocked = true;
        } else {
            node->retry_after_ns = MonotonicNowNs() + 5000000000LL;
        }
        return false;
    }
    buf[n] = '\0';
    char *endp = nullptr;
    errno = 0;
    const long v = std::strtol(buf, &endp, 10);
    if (endp == buf || errno == ERANGE) return false;
    if (entire && (n == sizeof(buf) - 1 || endp + std::strspn(endp, " \t\n\r") != buf + n)) return false;
    if (out_val) *out_val = v;
    return true;
}

CachedSysfsNode g_node_usb_online  {"/sys/class/power_supply/usb/online"};
CachedSysfsNode g_node_usb_curr    {"/sys/class/power_supply/usb/current_now"};
CachedSysfsNode g_node_usb_volt    {"/sys/class/power_supply/usb/voltage_now"};
CachedSysfsNode g_node_kgsl_mhz    {"/sys/class/kgsl/kgsl-3d0/clock_mhz"};
CachedSysfsNode g_node_kgsl_hz     {"/sys/class/kgsl/kgsl-3d0/gpuclk"};
CachedSysfsNode g_node_kgsl_busy   {"/sys/class/kgsl/kgsl-3d0/gpu_busy_percentage"};
CachedSysfsNode g_node_cpu7_freq   {"/sys/devices/system/cpu/cpu7/cpufreq/scaling_cur_freq", -1, false, false, true, 0};

// Keep the signed USB sensor product separate. Charger efficiency and the
// power used by other sources are unknown. Never infer board demand here.
BatteryMeter::Watts ReadUsbPower() {
    long online = 0, ua = 0, uv = 0;
    if (!ReadCachedSysfsLong(&g_node_usb_online, &online, true) || online != 1 ||
        !ReadCachedSysfsLong(&g_node_usb_curr, &ua, true) || ua <= INT32_MIN || ua > INT32_MAX ||
        !ReadCachedSysfsLong(&g_node_usb_volt, &uv, true) || uv <= 0 || uv > INT32_MAX)
        return {};
    return static_cast<double>(ua) * uv / 1e12;
}

std::string PowerValue(std::optional<double> value, int digits = 3) {
    if (!value) return "NA";
    char text[48];
    std::snprintf(text, sizeof(text), "%.*f", digits, *value);
    return text;
}

void ReadKgslStats(int *out_mhz, int *out_busy) {
    long mhz = 0;
    long busy = 0;
    if (!ReadCachedSysfsLong(&g_node_kgsl_mhz, &mhz)) {
        long hz = 0;
        if (ReadCachedSysfsLong(&g_node_kgsl_hz, &hz) && hz > 0) {
            mhz = hz / 1000000L;
        }
    }
    (void)ReadCachedSysfsLong(&g_node_kgsl_busy, &busy);
    if (out_mhz) *out_mhz = static_cast<int>(mhz);
    if (out_busy) *out_busy = static_cast<int>(busy);
}

int ReadCpu7FreqMhz() {
    long khz = 0;
    if (ReadCachedSysfsLong(&g_node_cpu7_freq, &khz) && khz > 0) {
        return static_cast<int>(khz / 1000L);
    }
    return 0;
}

void StopTelemetryThread() {
    std::lock_guard<std::mutex> lk(g_telem_mtx);
    g_telem_stop.store(true, std::memory_order_release);
    g_telem_cv.notify_all();
    if (g_telemetry_thread.joinable()) {
        g_telemetry_thread.join();
    }
}

void StartTelemetryThread() {
    StopTelemetryThread();
    std::lock_guard<std::mutex> lk(g_telem_mtx);
    g_telem_stop.store(false, std::memory_order_release);
    g_telemetry_thread = std::thread([]() {
        (void)pthread_setname_np(pthread_self(), "GTA4_Telemetry");
#ifdef GTA4_LINK_RUNTIME
        gta4_sched_pin_role(GTA4_THREAD_BACKGROUND);
#endif
        while (!g_telem_stop.load(std::memory_order_acquire) &&
               g_session.active()) {
            {
                std::unique_lock<std::mutex> cv_lk(g_telem_cv_mtx);
                g_telem_cv.wait_for(cv_lk, std::chrono::milliseconds(1000), [] {
                    return g_telem_stop.load(std::memory_order_acquire) ||
                           !g_session.active();
                });
            }
            if (g_telem_stop.load(std::memory_order_acquire) ||
                !g_session.active()) {
                break;
            }
#if defined(GTA4_FOLD8_CE) && defined(GTA4_ENABLE_DXVK_NATIVE)
            gta4_fold_profiler_flush();
#endif
            if (g_app_paused.load(std::memory_order_acquire)) {
                continue;
            }
            const uint32_t frame_num = g_present_tick_counter.load(std::memory_order_relaxed);
            const int64_t now = MonotonicNowNs();
            const auto stats = g_frame_times.read(now);
            const auto pwr = g_battery.read(now);
            const auto usb = ReadUsbPower();
            const int cpu7_mhz = ReadCpu7FreqMhz();
            g_telem_cpu7_mhz.store(cpu7_mhz, std::memory_order_relaxed);
            int kgsl_mhz = 0;
            int kgsl_busy = 0;
            ReadKgslStats(&kgsl_mhz, &kgsl_busy);

            GTA4_JNI_LOGI(
                "[FOLD8_TELEM] frame=%u fps=%.2f p99_ms=%.2f watts=%s usb_w=%s batt_w=%s "
                "cpu7_mhz=%d kgsl_mhz=%d kgsl_busy=%d "
                "timing=cpu_present intervals=%zu pending_ns=%lld max_ns=%lld stalls=%llu partial_stalls=%llu "
                "mono_ns=%lld power_source=android_battery plugged=%d current_ns=%lld status_ns=%lld "
                "active_ns=%lld covered_ns=%lld energy_j=%s",
                frame_num, stats.fps, stats.p99_ms, PowerValue(pwr.drain_w).c_str(),
                PowerValue(usb).c_str(), PowerValue(pwr.battery_w).c_str(),
                cpu7_mhz, kgsl_mhz, kgsl_busy, stats.count,
                static_cast<long long>(stats.pending_ns), static_cast<long long>(stats.max_ns),
                static_cast<unsigned long long>(stats.stalls),
                static_cast<unsigned long long>(stats.partial_stalls),
                static_cast<long long>(now), pwr.plugged, static_cast<long long>(pwr.sample_ns),
                static_cast<long long>(pwr.status_ns), static_cast<long long>(pwr.active_ns),
                static_cast<long long>(pwr.covered_ns),
                pwr.covered_ns ? PowerValue(pwr.joules, 6).c_str() : "NA");
        }
    });
}

}  // namespace

extern "C" {

JNIEXPORT jint JNICALL JNI_OnLoad(JavaVM *vm, void * /*reserved*/) {
    g_jvm = vm;
    return JNI_VERSION_1_6;
}

// Activity attachment, surface callbacks and commands are serialized by
// Android's main looper. Only the rumble worker reads the reference off it.
JNIEXPORT void JNICALL
Java_com_gta4recomp_MainActivity_nativeAttachActivity(JNIEnv *env, jobject thiz) {
    if (OwnsActivity(env, thiz)) return;
    jclass cls = env->GetObjectClass(thiz);
    if (!cls) return;
    jmethodID mid = env->GetMethodID(cls, "onNativeRumble", "(JIIII)V");
    env->DeleteLocalRef(cls);
    if (!mid) return;
    jobject ref = env->NewGlobalRef(thiz);
    if (!ref) return;
    RevokeWindow();
    std::lock_guard<std::mutex> lock(g_jni_cb_mutex);
    g_battery.detach();
    if (g_activity_ref) env->DeleteGlobalRef(g_activity_ref);
    g_activity_ref = ref;
    g_mid_on_rumble = mid;
}

JNIEXPORT void JNICALL
Java_com_gta4recomp_MainActivity_nativeDetachActivity(JNIEnv *env, jobject thiz) {
    if (!OwnsActivity(env, thiz)) return;
    RevokeWindow();
    std::lock_guard<std::mutex> lock(g_jni_cb_mutex);
    g_battery.detach();
    env->DeleteGlobalRef(g_activity_ref);
    g_activity_ref = nullptr;
    g_mid_on_rumble = nullptr;
}

JNIEXPORT jlong JNICALL
Java_com_gta4recomp_MainActivity_nativeSessionId(JNIEnv *env, jobject thiz) {
    return OwnsActivity(env, thiz) ? static_cast<jlong>(g_session.current()) : -1;
}

JNIEXPORT jboolean JNICALL
Java_com_gta4recomp_MainActivity_nativeIvSaveUnconfirmed(JNIEnv *, jobject) {
    return gta4_win32_iv_save_unconfirmed() ? JNI_TRUE : JNI_FALSE;
}

JNIEXPORT jboolean JNICALL
Java_com_gta4recomp_MainActivity_nativeIsStopping(JNIEnv *env, jobject thiz) {
    const auto phase = g_session.phase();
    return OwnsActivity(env, thiz) && (phase == gta4::Session::Phase::Closing ||
           phase == gta4::Session::Phase::Draining) ? JNI_TRUE : JNI_FALSE;
}

// Exported C accessors consumed by libdxvk_d3d9.so and dxvk_backend.cpp
__attribute__((visibility("default")))
ANativeWindow *gta4_android_get_native_window(void) {
    return static_cast<ANativeWindow *>(g_window.view());
}

__attribute__((visibility("default")))
void *gta4_android_acquire_window_v1(uint32_t *generation) {
    return generation ? g_window.borrow(generation) : nullptr;
}

__attribute__((visibility("default")))
void gta4_android_release_window_v1(void *window) {
    if (window) g_window.release(window);
}

__attribute__((visibility("default")))
void gta4_android_get_window_size(uint32_t *out_w, uint32_t *out_h) {
#ifdef GTA4_FOLD8_CE
    uint32_t w = GTA4_DEFAULT_WIDTH;
    uint32_t h = GTA4_DEFAULT_HEIGHT;
#else
    uint32_t w = 1920u;
    uint32_t h = 1080u;
#endif
    uint32_t generation;
    if (auto *window = static_cast<ANativeWindow *>(g_window.borrow(&generation))) {
        const int32_t nw = ANativeWindow_getWidth(window);
        const int32_t nh = ANativeWindow_getHeight(window);
        g_window.release(window);
        if (nw > 0 && nh > 0) {
            w = static_cast<uint32_t>(nw);
            h = static_cast<uint32_t>(nh);
        }
    }
    if (out_w) *out_w = w;
    if (out_h) *out_h = h;
}

__attribute__((visibility("default")))
int gta4_android_is_game_running(void) {
    return g_session.active() ? 1 : 0;
}

__attribute__((visibility("default")))
uint32_t gta4_android_get_refresh_millihz(void) {
    return g_refresh_millihz.load(std::memory_order_relaxed);
}

JNIEXPORT jint JNICALL
Java_com_gta4recomp_MainActivity_nativeFoldHost(
    JNIEnv *env, jobject thiz, jlong total, jlong available, jlong threshold, jint milliHz) {
    if (!OwnsActivity(env, thiz)) return 0;
#ifdef GTA4_FOLD8_CE
    if (total > 0 && available >= 0 && available <= total && threshold >= 0)
        gta4_fold8_memory(total, available, threshold);
    if (milliHz > 0 && g_refresh_millihz.exchange(milliHz) != uint32_t(milliHz))
        GTA4_JNI_LOGI("Fold8 display: %d mHz", milliHz);
#endif
    return static_cast<jint>(g_present_tick_counter.load(std::memory_order_relaxed));
}

__attribute__((visibility("default")))
uint32_t gta4_android_get_surface_generation(void) {
    return g_window.generation();
}

__attribute__((visibility("default")))
int gta4_android_wait_for_surface(uint32_t timeout_ms) {
    return g_window.wait(timeout_ms);
}

__attribute__((visibility("default")))
int gta4_android_begin_present(void) {
    if (!g_window.beginPresent([] {
#ifdef GTA4_LINK_RUNTIME
            if (gta4_win32_is_shutting_down()) return false;
#endif
            return g_session.active();
        })) return 0;
    g_present_segment = g_frame_times.begin(MonotonicNowNs());

#ifdef GTA4_LINK_RUNTIME
    const int32_t cur_tid = static_cast<int32_t>(syscall(SYS_gettid));
    const int32_t main_tid = g_main_thread_tid.load(std::memory_order_acquire);
    if (main_tid > 0 && cur_tid != main_tid) {
        if (!g_render_thread_pinned.exchange(true, std::memory_order_acq_rel)) {
            (void)pthread_setname_np(pthread_self(), "GTA4_Render");
            gta4_sched_register_render_thread();
        }
    } else if (!g_main_thread_promoted.exchange(true, std::memory_order_acq_rel)) {
        (void)pthread_setname_np(pthread_self(), "GTA4_Main");
        gta4_sched_pin_main_thread();
    }
    if (g_affinity_needs_refresh.exchange(false, std::memory_order_acq_rel)) {
        (void)gta4_sched_refresh_main_affinity(1);
    }
#endif
    return 1;
}

__attribute__((visibility("default")))
void gta4_android_end_present(void) {
    g_frame_times.end(g_present_segment, MonotonicNowNs());
    g_present_tick_counter.fetch_add(1u, std::memory_order_relaxed);
    g_window.release();
}

// 1. Initialize Mesa Turnip (via libadrenotools) before DXVK initialization.
JNIEXPORT jstring JNICALL
Java_com_gta4recomp_MainActivity_nativeInitDriver(
    JNIEnv *env,
    jobject thiz,
    jstring jHookLibDir,
    jstring jInternalDataDir) {

    if (!OwnsActivity(env, thiz)) return env->NewStringUTF("DRIVER_ERR: inactive Activity");
    if (g_session.active()) {
        const std::string err = "DRIVER_ERR: Cannot re-init Vulkan driver while game is running";
        GTA4_JNI_LOGW("%s", err.c_str());
        return env->NewStringUTF(err.c_str());
    }

    const auto internal_dir = JStringToStd(env, jInternalDataDir);
    const auto hook_dir = JStringToStd(env, jHookLibDir);
    if (setenv("GTA4_FOLD8_TURNIP", "1", 1) != 0)
        return env->NewStringUTF("DRIVER_ERR: Cannot enforce Mesa Turnip");
    {
        std::lock_guard<std::mutex> lk(g_state_mutex);
        g_internal_data_dir = internal_dir;
    }

    const auto error = gta4::android::LoadBundledTurnip(hook_dir, internal_dir);
    const std::string msg = error.empty() ? "TURNIP_OK: Mesa Turnip 27" : "DRIVER_ERR: " + error;
    GTA4_JNI_LOGI("nativeInitDriver -> %s", msg.c_str());
    SetStatus(msg);
    return env->NewStringUTF(msg.c_str());
}

JNIEXPORT void JNICALL
Java_com_gta4recomp_MainActivity_nativeUpdateUiConfig(
    JNIEnv *env,
    jobject thiz,
    jboolean userSwap,
    jboolean gyroEnabled,
    jfloat gyroSens,
    jboolean touchShortcuts,
    jint microHudMode) {
    if (!OwnsActivity(env, thiz)) return;
    const int clamped_scale = GTA4_UI_SCALE_ORIGINAL;
    const int clamped_glyph = GTA4_GLYPH_MODE_ORIG;
    const int clamped_hud = std::clamp(static_cast<int>(microHudMode), 0, 2);

    g_ui_scale_mode.store(clamped_scale, std::memory_order_release);
    g_glyph_mode.store(clamped_glyph, std::memory_order_release);
    g_micro_hud_mode.store(clamped_hud, std::memory_order_release);
    g_touch_shortcuts.store(touchShortcuts == JNI_TRUE, std::memory_order_release);

#ifdef GTA4_LINK_RUNTIME
    gta4_win32_set_ui_scale(static_cast<gta4_ui_scale_mode_t>(clamped_scale));
    gta4_win32_invalidate_path_cache();

    gta4_rp6_set_hw_retro_swap(0);
    gta4_rp6_set_user_swap(userSwap == JNI_TRUE ? 1 : 0);
    gta4_rp6_set_glyph_mode(clamped_glyph);

#ifdef GTA4_ENABLE_SDL2
    gta4_input_set_hw_retro_mode(0);
    gta4_input_set_user_swap(userSwap == JNI_TRUE ? 1 : 0);
    gta4_input_set_gyro_enabled(gyroEnabled == JNI_TRUE ? 1 : 0);
    gta4_input_set_gyro_sensitivity(static_cast<float>(gyroSens));
#else
    (void)gyroEnabled; (void)gyroSens;
#endif
#else
    (void)userSwap;
    (void)gyroEnabled; (void)gyroSens;
#endif
}

// 4. Serialize replacement and destruction on the main looper.
JNIEXPORT void JNICALL
Java_com_gta4recomp_MainActivity_nativeResumeSurface(
    JNIEnv *env,
    jobject thiz,
    jobject jSurface) {

    if (!OwnsActivity(env, thiz) || !jSurface) {
        return;
    }

    const auto t0 = std::chrono::steady_clock::now();

    RevokeWindow();
    ANativeWindow *new_win = ANativeWindow_fromSurface(env, jSurface);
    if (!new_win) {
        GTA4_JNI_LOGE("nativeResumeSurface: invalid Surface");
        return;
    }
    ApplyNativeWindowFrameRate(new_win);
    SetTelemetryActive(!g_app_paused.load(std::memory_order_acquire));
    const uint32_t notify_gen = g_window.publish(new_win);
    GTA4_JNI_LOGI("nativeResumeSurface: attached ANativeWindow %dx%d (gen=%u)",
                  ANativeWindow_getWidth(new_win), ANativeWindow_getHeight(new_win), notify_gen);

#if defined(GTA4_LINK_RUNTIME) && defined(GTA4_ENABLE_DXVK_NATIVE)
    gta4_dxvk_notify_surface_changed(notify_gen);
#endif
#ifdef GTA4_LINK_RUNTIME
    g_session.withGuest([] {
        if (!g_app_paused.load(std::memory_order_acquire)) {
            gta4_audio_set_paused(0);
            gta4_bink_set_paused(0);
        }
    });
#endif
    const auto t1 = std::chrono::steady_clock::now();
    const int64_t elapsed_us = std::chrono::duration_cast<std::chrono::microseconds>(t1 - t0).count();
    g_last_hot_recreate_us.store(elapsed_us, std::memory_order_release);
    GTA4_JNI_LOGI("nativeResumeSurface completed in %.2f ms", static_cast<double>(elapsed_us) / 1000.0);
}

JNIEXPORT void JNICALL
Java_com_gta4recomp_MainActivity_nativeSurfaceDestroyed(
    JNIEnv *env,
    jobject thiz) {
    if (!OwnsActivity(env, thiz)) return;

    RevokeWindow();

    if (g_session.phase() == gta4::Session::Phase::Closing) StopSurfaceWaits();
#ifdef GTA4_LINK_RUNTIME
    g_session.withGuest([] {
        gta4_audio_set_paused(1);
        gta4_bink_set_paused(1);
#ifdef GTA4_ENABLE_SDL2
        gta4_input_release_held_controls();
#endif
    });
#endif
}

static void ApplyPause(bool paused) {
#ifdef GTA4_FOLD8_CE
    gta4_sched_adpf_pause(paused);
#endif
#if defined(GTA4_FOLD8_CE) && defined(GTA4_ENABLE_DXVK_NATIVE)
    gta4_fold_profiler_pause(paused);
#endif
#ifdef GTA4_LINK_RUNTIME
    gta4_win32_set_app_paused(paused ? 1 : 0);
    gta4_fixes_set_paused(paused ? 1 : 0);
    if (paused || !gta4_audio_resume_on_dma())
        gta4_audio_set_paused(paused ? 1 : 0);
    else
        GTA4_JNI_LOGI("FoldResume on audio DMA");
    gta4_bink_set_paused(paused ? 1 : 0);
#ifdef GTA4_ENABLE_SDL2
    if (paused) gta4_input_release_held_controls();
#endif
#endif
}

JNIEXPORT void JNICALL
Java_com_gta4recomp_MainActivity_nativePause(
    JNIEnv *env,
    jobject thiz,
    jboolean jPaused) {
    if (!OwnsActivity(env, thiz)) return;
    const bool paused = (jPaused == JNI_TRUE);
    const bool prev = g_app_paused.exchange(paused, std::memory_order_acq_rel);
    if (prev == paused) return;

    if (paused && g_session.phase() == gta4::Session::Phase::Closing) {
        StopSurfaceWaits();
        return;
    }
    SetTelemetryActive(!paused && g_window.view());
    g_window.pause(paused);
    GTA4_JNI_LOGI("nativePause(%d)", paused ? 1 : 0);
    g_session.withGuest([&] { ApplyPause(paused); });

    if (!paused) {
        g_affinity_needs_refresh.store(true, std::memory_order_release);
    }
}

// 5. Record a diagnostic on a background thread. Never touch a game slot.
JNIEXPORT jboolean JNICALL
Java_com_gta4recomp_MainActivity_nativeRecordSuspendMarker(
    JNIEnv *env, jobject thiz, jlong session, jint batteryPct) {
#ifdef GTA4_LINK_RUNTIME
    if (session <= 0 || !OwnsActivity(env, thiz)) return JNI_FALSE;
    std::string files;
    {
        std::lock_guard<std::mutex> lk(g_state_mutex);
        files = g_internal_data_dir;
    }
    const auto presents = g_present_tick_counter.load(std::memory_order_relaxed);
    if (g_session.current() != static_cast<uint64_t>(session) ||
        (batteryPct < 0 && !g_app_paused.load())) return JNI_FALSE;
    return WriteSuspendMarker(files, session, batteryPct, gta4_monotonic_ms(),
                              presents, gta4_atomic_write_file) ? JNI_TRUE : JNI_FALSE;
#else
    return JNI_FALSE;
#endif
}

// 6. Micro-HUD telemetry snapshot: FPS | P99 | Watt | CPU7 MHz | Mem MiB | Prime% | Violators
JNIEXPORT jstring JNICALL
Java_com_gta4recomp_MainActivity_nativeGetMicroHudStats(
    JNIEnv *env,
    jobject /*thiz*/) {

    const int64_t now = MonotonicNowNs();
    const auto stats = g_frame_times.read(now);
    const auto watts = PowerValue(g_battery.read(now).drain_w, 1);
    const int cpu7_mhz = g_telem_cpu7_mhz.load(std::memory_order_relaxed);

    double mem_mb = 0.0;
    double prime_pct = 0.0;
    uint64_t little_violators = 0;

#ifdef GTA4_LINK_RUNTIME
    gta4_heap_stats_t hst{};
    gta4_stream_stats_t sst{};
    gta4_sched_stats_t sch{};
    g_session.withGuest([&] {
        gta4_heap_get_stats(&hst);
        gta4_stream_get_stats(&sst);
        gta4_sched_get_stats(&sch);
    });
    const uint64_t used_heap = (hst.cursor_va > GTA4_HEAP_BASE)
        ? (static_cast<uint64_t>(hst.cursor_va - GTA4_HEAP_BASE) - hst.free_bytes)
        : 0ull;
    mem_mb = static_cast<double>(used_heap + sst.alloc_bytes) / (1024.0 * 1024.0);
    const uint64_t tot_frames = sch.prime_residency_frames + sch.fallback_frames;
    if (tot_frames > 0) {
        prime_pct = (static_cast<double>(sch.prime_residency_frames) * 100.0) / static_cast<double>(tot_frames);
    } else if (sch.main_on_prime) {
        prime_pct = 100.0;
    }
    little_violators = sch.little_violator_fixes;
#endif

    char out[256];
    std::snprintf(out, sizeof(out),
                  "%.1f\t%.1f\t%s\t%d\t%.0f\t%.1f\t%llu\t%lld",
                  stats.fps, stats.p99_ms, watts.c_str(), cpu7_mhz, mem_mb, prime_pct,
                  static_cast<unsigned long long>(little_violators),
                  static_cast<long long>(stats.pending_ns / 1000000));
    return env->NewStringUTF(out);
}

#ifdef GTA4_LINK_RUNTIME
void ExtractAndLogBenchmarkResults(const std::string &docs_dir, const std::string &game_dir) {
    if (g_bench_extracted.exchange(true, std::memory_order_acq_rel)) return;

    const auto stats = g_frame_times.read(MonotonicNowNs());
    GTA4_JNI_LOGI("[FOLD8_PRESENT] timing=cpu_present max_ns=%lld stalls=%llu partial_stalls=%llu",
                  static_cast<long long>(stats.max_ns), static_cast<unsigned long long>(stats.stalls),
                  static_cast<unsigned long long>(stats.partial_stalls));
    gta4_d3d9_telemetry_t tel{};
    gta4_d3d9_get_telemetry(&tel);
    const auto pwr = g_battery.read(MonotonicNowNs());
    const auto avg_watts = pwr.average();
    const double avg_fps = (tel.bench_avg_fps > 0.0) ? tel.bench_avg_fps : tel.avg_fps;
    const double min_1s = (tel.rolling_1s_min_fps > 0.0) ? tel.rolling_1s_min_fps : avg_fps;
    const double avg_cpu = (tel.bench_avg_cpu_frame_ms > 0.0) ? tel.bench_avg_cpu_frame_ms : tel.avg_cpu_frame_ms;
    const double p99_cpu = (tel.bench_p99_cpu_frame_ms > 0.0) ? tel.bench_p99_cpu_frame_ms : tel.p99_cpu_frame_ms;

    GTA4_JNI_LOGI(
        "[RP6_TEL_SUMMARY] avg_fps=%.2f min_1s_fps=%.2f avg_cpu_ms=%.3f p99_cpu_ms=%.3f watts=%s "
        "power_source=android_battery samples=%llu valid=%llu active_ns=%lld covered_ns=%lld energy_j=%s j_per_min=%s",
        avg_fps, min_1s, avg_cpu, p99_cpu, PowerValue(avg_watts).c_str(),
        static_cast<unsigned long long>(pwr.samples), static_cast<unsigned long long>(pwr.valid),
        static_cast<long long>(pwr.active_ns), static_cast<long long>(pwr.covered_ns),
        pwr.covered_ns ? PowerValue(pwr.joules, 6).c_str() : "NA",
        avg_watts ? PowerValue(*avg_watts * 60).c_str() : "NA");

    const std::string src_bench_dir = JoinPath(docs_dir, "Rockstar Games/GTA IV/Benchmarks");
    DIR *d = opendir(src_bench_dir.c_str());
    if (!d) return;

    const std::string dst_bench_dir = JoinPath(game_dir, "Benchmarks");
    (void)EnsureDir(dst_bench_dir);

    struct dirent *ent = nullptr;
    while ((ent = readdir(d)) != nullptr) {
        if (ent->d_name[0] == '.') continue;
        if (strncasecmp(ent->d_name, "Benchmark", 9) != 0 || !EndsWithNoCase(ent->d_name, ".txt")) continue;

        const std::string src_file = JoinPath(src_bench_dir, ent->d_name);
        std::ifstream ifs(src_file, std::ios::binary);
        if (!ifs.is_open()) continue;

        std::string content((std::istreambuf_iterator<char>(ifs)), std::istreambuf_iterator<char>());
        ifs.close();

        std::istringstream iss(content);
        std::string line;
        while (std::getline(iss, line)) {
            if (!line.empty() && line.back() == '\r') line.pop_back();
            GTA4_JNI_LOGI("[RP6_BENCH_TXT:%s] %s", ent->d_name, line.c_str());
        }

        const std::string dst_file = JoinPath(dst_bench_dir, ent->d_name);
        std::ofstream ofs(dst_file, std::ios::binary | std::ios::trunc);
        if (ofs.is_open()) {
            ofs.write(content.data(), static_cast<std::streamsize>(content.size()));
            ofs.flush();
            ofs.close();
            GTA4_JNI_LOGI("Copied official benchmark %s -> %s", src_file.c_str(), dst_file.c_str());
        }
    }
    closedir(d);
}

void OnPreExitExtractBenchmark(void) {
    std::string docs_dir;
    std::string game_dir;
    {
        std::lock_guard<std::mutex> lk(g_state_mutex);
        docs_dir = g_active_docs_dir;
        game_dir = g_game_data_dir;
    }
    if (!docs_dir.empty() && !game_dir.empty()) {
        ExtractAndLogBenchmarkResults(docs_dir, game_dir);
    }
}
#endif

static void ForceGuestExit() {
    StopSurfaceWaits();
#ifdef GTA4_FOLD8_CE
    GTA4_JNI_LOGW("WM_CLOSE timeout: requesting guest shutdown");
#else
    GTA4_JNI_LOGW("WM_QUIT timeout: requesting guest shutdown");
#endif
#ifdef GTA4_LINK_RUNTIME
    gta4_win32_wake_for_shutdown();
#endif
}

static void PublishSession(const gta4::SessionResult &result) {
    if (result.failure) SetStatus(std::string("ERROR: ") + result.failure);
    else if (result.surfaceFailed) SetStatus("ERROR: surface retirement timeout");
    else if (result.sectionFailed) SetStatus("ERROR: guest critical section unavailable");
    else if (result.hostError) SetStatus("ERROR: host error " + std::to_string(result.hostError));
    else if (result.exitCode) SetStatus("ERROR: guest exit " + std::to_string(result.exitCode));
    else if (result.profileFailed) SetStatus("ERROR: PGO publication failed");
    else if (result.cancelled) SetStatus("Launch cancelled");
    else if (result.forced || result.slowWorkers) SetStatus("Stopped after timeout");
    else if (result.entered) SetStatus("Stopped cleanly");
    else SetStatus("Dry-run complete (GTA4_LINK_RUNTIME=OFF)");
    GTA4_JNI_LOGI("Session %llu: stage=%s source=%d exit=%u host=%d cancelled=%d forced=%d "
                  "slow_workers=%d section_failed=%d surface_failed=%d profile_failed=%d",
                  (unsigned long long)result.id, result.failure ? result.failure : "finished",
                  result.exitSource, result.exitCode, result.hostError, result.cancelled, result.forced,
                  result.slowWorkers, result.sectionFailed, result.surfaceFailed, result.profileFailed);
    GTA4_JNI_LOGI("Game thread teardown complete");
}

// The provider supplies bytes only. The profile belongs to this Activity.
JNIEXPORT jstring JNICALL
Java_com_gta4recomp_MainActivity_nativeImportSlot(
    JNIEnv *env, jobject thiz, jstring jProfile, jbyteArray jBytes) {
#if defined(GTA4_LINK_RUNTIME) && defined(GTA4_FOLD8_CE)
    const jsize size = jBytes ? env->GetArrayLength(jBytes) : 0;
    if (size <= 0 || size > 16 * 1024 * 1024)
        return env->NewStringUTF("ERROR: Invalid slot size");
    std::unique_ptr<jbyte[]> data(new (std::nothrow) jbyte[size]);
    if (!data) return env->NewStringUTF("ERROR: Insufficient memory to import");
    env->GetByteArrayRegion(jBytes, 0, size, data.get());
    if (env->ExceptionCheck()) return nullptr;
    if (gta4_classify_slot(data.get(), size) != GTA4_SLOT_IV_STRUCTURED)
        return env->NewStringUTF("ERROR: Expected a complete main IV CE slot. Profile unchanged.");
    const auto profile = JStringToStd(env, jProfile);
    if (env->ExceptionCheck()) return nullptr;
    const auto path = JoinPath(profile, "SGTA400");
    if (profile.empty() || path.size() >= 1024)
        return env->NewStringUTF("ERROR: Invalid profile directory");
    std::unique_lock<std::mutex> guard(g_slot_launch_mutex, std::try_to_lock);
    if (!guard.owns_lock() || !OwnsActivity(env, thiz) || g_session.active())
        return env->NewStringUTF("ERROR: Import cancelled. Stop the game and retry.");
    if (gta4_import_iv_slot(path.c_str(), data.get(), size))
        return env->NewStringUTF("ERROR: Import unconfirmed. Check SGTA400 and its backup before retrying.");
    return env->NewStringUTF("Imported SGTA400. Load it in-game to verify progress.");
#else
    return env->NewStringUTF("ERROR: Import requires the CE runtime");
#endif
}

// 7. Launch native ARM64 recompiled GTA IV / TLAD / TBoGT game thread.
JNIEXPORT jboolean JNICALL
Java_com_gta4recomp_MainActivity_nativeStartGame(
    JNIEnv *env,
    jobject thiz,
    jstring jGameDir,
    jstring jInternalDataDir,
    jint jEpisode,
    jbyteArray jVerifiedExe) {

    std::unique_lock<std::mutex> guard(g_slot_launch_mutex, std::try_to_lock);
    if (!guard.owns_lock()) {
        SetStatus("A save import is in progress. Try launching again.");
        return JNI_FALSE;
    }
    if (!OwnsActivity(env, thiz) || g_session.active()) return JNI_FALSE;

    std::vector<uint8_t> verified;
#ifdef GTA4_FOLD8_CE
#ifdef GTA4_ENABLE_DXVK_NATIVE
    if (gta4_dxvk_window_api_v1() != 1) {
        SetStatus("ERROR: incompatible DXVK window API");
        return JNI_FALSE;
    }
#endif
    if (!gta4_android_is_using_turnip() || !gta4_android_get_vk_instance_proc_addr()) {
        SetStatus("ERROR: Mesa Turnip unavailable");
        return JNI_FALSE;
    }
    if (!jVerifiedExe || env->GetArrayLength(jVerifiedExe) != 17425752) {
        SetStatus("ERROR: verified CE executable missing");
        GTA4_JNI_LOGE("Fold8: verified CE executable missing");
        return JNI_FALSE;
    }
    // Copy before returning to ART. Never reopen the external file after hashing.
    verified.resize(env->GetArrayLength(jVerifiedExe));
    env->GetByteArrayRegion(jVerifiedExe, 0, static_cast<jsize>(verified.size()),
                            reinterpret_cast<jbyte *>(verified.data()));
    if (env->ExceptionCheck()) return JNI_FALSE;
#else
    if (jVerifiedExe) {
        SetStatus("ERROR: Fold8 launcher requires the CE runtime");
        return JNI_FALSE;
    }
#endif
    StartStderrLogcatForwarder();

    const std::string game_dir = JStringToStd(env, jGameDir);
    const std::string internal_dir = JStringToStd(env, jInternalDataDir);
    const int episode = std::clamp(static_cast<int>(jEpisode), 0, 2);
    const std::string docs_dir = JoinPath(internal_dir, "gta4_docs");
    if (env->ExceptionCheck()) return JNI_FALSE;
    if (game_dir.empty() || internal_dir.empty() || !DirExists(game_dir) || !EnsureDir(internal_dir)) {
        SetStatus("ERROR: runtime directories unavailable");
        return JNI_FALSE;
    }

    {
        std::lock_guard<std::mutex> lk(g_state_mutex);
        g_game_data_dir = game_dir;
        if (!internal_dir.empty()) g_internal_data_dir = internal_dir;
        g_active_docs_dir = docs_dir;
    }

    g_window.stop(false);
    g_window.pause(false);
    g_app_paused.store(false, std::memory_order_release);
#ifdef GTA4_FOLD8_CE
    gta4_sched_adpf_pause(0);
#endif
    g_main_thread_tid.store(0, std::memory_order_release);
    g_main_thread_promoted.store(false, std::memory_order_release);
    g_render_thread_pinned.store(false, std::memory_order_release);
    g_affinity_needs_refresh.store(false, std::memory_order_release);
    g_present_tick_counter.store(0u, std::memory_order_release);
    const bool foreground = g_window.view() != nullptr;
    g_frame_times.reset(foreground);
    g_battery.reset(foreground, MonotonicNowNs());
    g_telem_cpu7_mhz.store(0, std::memory_order_relaxed);
    g_bench_extracted.store(false, std::memory_order_release);

    setenv("SDL_AUDIODRIVER", "aaudio", 1);
#ifdef GTA4_FOLD8_CE
    // Let Turnip expose all compatible coherent host-visible memory types.
    setenv("GTA4_ALLOW_HOST_CACHED_VK_MEM", "1", 1);
    if (episode == 0) setenv("GTA4_FOLD_FILES", internal_dir.c_str(), 1);
    else unsetenv("GTA4_FOLD_FILES");
    if (episode == 0 && FileExists(JoinPath(internal_dir, "fold-frame-sleep")))
        setenv("GTA4_FOLD8_FRAME_SLEEP", "1", 1);
    else unsetenv("GTA4_FOLD8_FRAME_SLEEP");
    if (FileExists(JoinPath(internal_dir, "trace-files"))) {
        setenv("GTA4_TRACE_FILES", "1", 1);
    } else {
        unsetenv("GTA4_TRACE_FILES");
    }
#endif
    setenv("DXVK_CONFIG", kDxvkConfig, 1);
    GTA4_JNI_LOGI("DXVK_CONFIG: %s", kDxvkConfig);

    if (!internal_dir.empty()) {
        EnsureDir(internal_dir);
        const std::string alsoft_conf = JoinPath(internal_dir, "alsoft_rp6.conf");
        std::ofstream ofs(alsoft_conf, std::ios::binary | std::ios::trunc);
        if (ofs.is_open()) {
            ofs << "[general]\n"
                << "frequency = 48000\n"
                << "period_size = 480\n"
                << "periods = 4\n"
                << "resampler = cubic\n"
                << "output-limiter = true\n"
                << "dither = true\n\n"
                << "[oboe]\n"
                << "sharing-mode = shared\n"
                << "performance-mode = low-latency\n"
                << "buffer-capacity = 1920\n";
            ofs.flush();
            ofs.close();
            setenv("ALSOFT_CONF", alsoft_conf.c_str(), 1);
            setenv("ALSOFT_LOGLEVEL", "3", 1);
            GTA4_JNI_LOGI("Configured ALSOFT_CONF -> %s", alsoft_conf.c_str());
        }
    }

#ifdef GTA4_ENABLE_SDL2
    SDL_SetMainReady();
#endif

#ifdef GTA4_LINK_RUNTIME
    gta4_d3d9_set_frame_pacer(0);
#endif

    const bool started = g_session.start([game_dir, internal_dir, docs_dir, episode,
            verified = std::move(verified)](gta4::SessionResult &result) mutable {
        (void)pthread_setname_np(pthread_self(), "GTA4_Main");
        g_main_thread_tid.store(static_cast<int32_t>(syscall(SYS_gettid)), std::memory_order_release);

        GTA4_JNI_LOGI("Game thread started (dir=%s, ep=%d, turnip=%d)",
                      game_dir.c_str(), episode, gta4_android_is_using_turnip());

        SetStatus("Running: initializing 4 GiB LAA guest window...");

#ifdef GTA4_LINK_RUNTIME
#ifdef GTA4_FOLD8_CE
        auto marker = [&](const char *name) {
            return !episode && !internal_dir.empty() && FileExists(JoinPath(internal_dir, name));
        };
        const bool wait_enabled = !episode && !marker("fold-stream-off");
        const bool wait_trace = marker("fold-profiler");
        const bool adpf_requested = marker("fold-adpf");
#ifdef GTA4_ENABLE_DXVK_NATIVE
        std::optional<FoldProfileSession> profiler;
#endif
#endif
        gta4::GuestHooks hooks{};
        hooks.configure = [&] {
#ifdef GTA4_FOLD8_CE
            gta4_stream_wait_configure(wait_enabled, wait_trace);
            // Only nativeStopGame enables the targeted wake after the guest starts.
            g_wake_on_stop.store(!episode && !internal_dir.empty() && !marker("fold-stop-off"));
            fold8_adpf::configure(adpf_requested ? fold8_adpf::load() : fold8_adpf::Api{});
            GTA4_JNI_LOGI("FoldStream enabled=%d trace=%d FoldADPF requested=%d available=%d",
                          wait_enabled, wait_trace, adpf_requested, fold8_adpf::api.complete());
#endif
            const std::string writable_dir = JoinPath(internal_dir, "gta4_writable");
            const std::string save_dir = JoinPath(docs_dir, "Rockstar Games/GTA IV/Profiles/F0000001");
            if (!EnsureDir(writable_dir) || !EnsureDir(save_dir) || game_dir.size() >= 1024 ||
                writable_dir.size() >= 1024 || save_dir.size() >= 1024) return false;
            gta4_win32_set_save_override_dir(save_dir.c_str());
            gta4_win32_set_app_paused(g_app_paused.load());
            gta4_win32_set_game_dir(game_dir.c_str());
#ifdef GTA4_BUILDER_MODS
            if (episode == 0) {
                const auto mods = JoinPath(internal_dir, "builder-mods/current");
                if (!DirExists(mods) || gta4_win32_start_modpack(mods.c_str(), 1) != 0) return false;
            }
#endif
            gta4_win32_set_writable_base_dir(writable_dir.c_str());
            gta4_win32_set_docs_dir(docs_dir.c_str());
            gta4_win32_set_exe_path("C:\\GTAIV\\GTAIV.exe");
            gta4_trilogy_set_episode(static_cast<gta4_episode_t>(episode));
            const char *ep_arg = (episode == 1) ? "--episode=tlad"
                               : (episode == 2) ? "--episode=tbogt"
                                                : "--episode=iv";
            char cmdline[1024];
            uint32_t width, height;
            gta4_android_get_window_size(&width, &height);
            std::snprintf(cmdline, sizeof(cmdline),
                          "\"C:\\GTAIV\\GTAIV.exe\" -rglLanguage=ru-RU -width %u -height %u "
                          "-windowed %s", width, height, ep_arg);
            gta4_win32_set_command_line(cmdline);
            GTA4_JNI_LOGI("Fold8: memory ready, private profile F0000001, cmdline=%s", cmdline);
            gta4_win32_set_ui_scale(static_cast<gta4_ui_scale_mode_t>(g_ui_scale_mode.load()));
            return true;
        };

        hooks.startServices = [&] {
            StartTelemetryThread();
            gta4_d3d9_set_max_frames(0u);
            gta4_d3d9_set_benchmark_auto_exit(0u);
            gta4_d3d9_set_pre_exit_hook(OnPreExitExtractBenchmark);
            WireAndroidPlatformHooks();
#ifdef GTA4_FOLD8_CE
            gta4_sched_attach_adpf_threads(nullptr, 0, GTA4_ADPF_TARGET_30HZ_NS);
#else
            gta4_sched_attach_adpf_threads(nullptr, 0, GTA4_ADPF_TARGET_60HZ_NS);
#endif
            gta4_rp6_set_glyph_mode(g_glyph_mode.load(std::memory_order_acquire));
            if (gta4_rumble_start_worker(AndroidRumbleWorkerHandler, nullptr) != 0)
                GTA4_JNI_LOGW("Controller vibration unavailable");
            return true;
        };
        hooks.load = [&](gta4_pe_info_t &pe_info) {
#ifdef GTA4_FOLD8_CE
            GTA4_JNI_LOGI("Fold8: loading verified PE (%zu bytes)", verified.size());
            const int load_result = gta4_pe_load_from_memory(verified.data(), verified.size(), &pe_info);
            std::vector<uint8_t>().swap(verified);
#else
            const std::string exe_path = JoinPath(game_dir, "GTAIV.exe");
            const int load_result = gta4_pe_load(exe_path.c_str(), &pe_info);
#endif
            if (load_result != 0) return load_result;
            GTA4_JNI_LOGI("Loaded GTAIV.exe: entry=0x%08X imports=%u/%u lifted=%u",
                          pe_info.entry_point_va, pe_info.resolved_imports,
                          pe_info.total_imports, g_gta4_lifted_count);

#if defined(GTA4_IV_WEATHER) || defined(GTA4_IV_GETUP)
            auto iv_enabled = [&](const char *name) {
                struct stat st{};
                return !episode && !internal_dir.empty() && pe_info.image_base == GTA4_IMAGE_BASE &&
                       pe_info.entry_point_va == GTA4_IMAGE_BASE + GTA4_ENTRY_POINT_RVA &&
                       lstat(JoinPath(internal_dir, name).c_str(), &st) == 0 &&
                       S_ISREG(st.st_mode) && st.st_uid == getuid() && st.st_nlink == 1 && st.st_size == 0;
            };
#endif
#ifdef GTA4_IV_WEATHER
            const bool ripples = iv_enabled("iv-contact-ripples") && StockWeatherShader(
                "common/shaders/win32_30_nv8/deferred_lighting.fxc", 107962, UINT64_C(0x02ead8b1096d6d5f));
            const bool gusts = iv_enabled("iv-rain-gusts") && StockWeatherShader(
                "common/shaders/win32_30_nv8/gpuptfx_update.fxc", 24983, UINT64_C(0x6bbb4e474eb80684));
            gta4_weather_start(0, gusts);
            gta4_ripples_start(ripples);
#endif
#ifdef GTA4_IV_GETUP
            gta4_getup_start(0); // Pass 953 observes the original choice.
#endif
            return load_result;
        };
        hooks.beforeEntry = [&](uint32_t bottom, uint32_t top, uint32_t tib) {
#if defined(GTA4_FOLD8_CE) && defined(GTA4_ENABLE_DXVK_NATIVE)
            gta4_fold_start(episode == 0 ? internal_dir.c_str() : nullptr);
            profiler.emplace(internal_dir, episode, true);
#endif
            GTA4_JNI_LOGI("TLS attach: stack=%08X..%08X TIB=%08X", bottom, top, tib);
        };
        hooks.dispatching = [](uint32_t entry) {
            g_session.withGuest([] {
                ApplyPause(g_app_paused.load());
                SetStatus("Running: executing lifted ARM64 GTAIV.exe...");
            });
            GTA4_JNI_LOGI("Dispatching guest entry %08X", entry);
        };
        hooks.draining = [] {
            StopSurfaceWaits();
            GTA4_JNI_LOGI("Guest returned, starting teardown");
        };
        hooks.waiting = [](uint32_t count) {
            SetStatus("Stopping: waiting for guest workers: " + std::to_string(count));
            GTA4_JNI_LOGW("Guest workers still active: %u, deferring teardown", count);
        };
        hooks.stopServices = [&](bool entered) {
            StopTelemetryThread();
            gta4_rumble_stop_worker();
#if defined(GTA4_FOLD8_CE) && defined(GTA4_ENABLE_DXVK_NATIVE)
            profiler.reset();
#endif
            if (entered) {
                gta4_d3d9_print_stats();
                ExtractAndLogBenchmarkResults(docs_dir, game_dir);
            }
#ifdef GTA4_FOLD8_CE
            if (adpf_requested) {
                gta4_sched_stats_t stats{};
                gta4_sched_get_stats(&stats);
                GTA4_JNI_LOGI("FoldADPF active=%d reports=%llu", stats.adpf_active,
                              (unsigned long long)stats.adpf_reports);
            }
            if (wait_trace) {
                gta4_stream_wait_stats_t stats{};
                gta4_stream_wait_get_stats(&stats);
                GTA4_JNI_LOGI("FoldStream enabled=%d waits=%llu timeouts=%llu failed=%llu "
                              "skipped=%llu wait_ns=%llu sleep_ns=%llu", wait_enabled,
                              (unsigned long long)stats.waits, (unsigned long long)stats.timeouts,
                              (unsigned long long)stats.failures, (unsigned long long)stats.skipped_sleeps,
                              (unsigned long long)stats.wait_ns, (unsigned long long)stats.sleep_ns);
            }
#endif
        };
        gta4::runGuest(g_session, result, internal_dir.c_str(), hooks);
#else
        GTA4_JNI_LOGW("Built without GTA4_LINK_RUNTIME; dry-run complete");
#endif
    }, ForceGuestExit, PublishSession);
    if (!started) SetStatus("ERROR: cannot start game thread");
    return started ? JNI_TRUE : JNI_FALSE;
}

JNIEXPORT void JNICALL
Java_com_gta4recomp_MainActivity_nativeStopGame(
    JNIEnv *env,
    jobject thiz,
    jboolean destroyingActivity) {
    if (!OwnsActivity(env, thiz)) return;
    const auto id = g_session.current();
    if (!id) return;
    SetTelemetryActive(false);
    // Foreground stop keeps the display available for WM_CLOSE. Destruction
    // revokes display waits immediately; the supervisor joins off the UI.
    if (destroyingActivity == JNI_TRUE) StopSurfaceWaits();
    g_session.close(id, [] {
        if (!g_window.view()) StopSurfaceWaits();
        g_app_paused.store(false, std::memory_order_release);
        g_window.pause(false);
        SetStatus("Stopping (flushing saves & caches)...");

#ifdef GTA4_LINK_RUNTIME
        gta4_win32_set_app_paused(0);
        gta4_fixes_set_paused(0);
        gta4_audio_set_paused(0);
#ifdef GTA4_FOLD8_CE
        gta4_bink_set_paused(0);
        if (g_wake_on_stop.load()) {
            gta4_win32_enable_close_wake();
            GTA4_JNI_LOGI("FoldStop wake enabled");
        }
        GTA4_JNI_LOGI("WM_CLOSE requested");
        gta4_user32_request_close();
#else
        GTA4_JNI_LOGI("WM_QUIT requested");
        gta4_user32_enqueue_message(0, 0x0012u /* WM_QUIT */, 0, 0);
#endif
#endif
    });
}

JNIEXPORT jboolean JNICALL
Java_com_gta4recomp_MainActivity_nativeIsGameRunning(JNIEnv * /*env*/, jobject /*thiz*/) {
    return g_session.active() ? JNI_TRUE : JNI_FALSE;
}

JNIEXPORT jstring JNICALL
Java_com_gta4recomp_MainActivity_nativeGetRuntimeStatus(JNIEnv *env, jobject /*thiz*/) {
    std::lock_guard<std::mutex> lock(g_state_mutex);
    return env->NewStringUTF(g_last_status.c_str());
}

JNIEXPORT void JNICALL
Java_com_gta4recomp_MainActivity_nativeSetRumbleEnabled(
    JNIEnv *env, jobject thiz, jboolean enabled) {
    if (!OwnsActivity(env, thiz)) return;
    g_rumble_enabled.store(enabled == JNI_TRUE, std::memory_order_release);
}

// 8. Native gamepad, keyboard & 200Hz IMU gyro input passthrough
JNIEXPORT void JNICALL
Java_com_gta4recomp_MainActivity_nativeOnPadButton(
    JNIEnv *env, jobject thiz, jint padIdx, jint btnIdx, jboolean down) {
    if (!OwnsActivity(env, thiz)) return;
#if defined(GTA4_FOLD8_CE) && defined(GTA4_ENABLE_DXVK_NATIVE)
    gta4_fold_action("input.button", (uint32_t(padIdx) << 16) | (btnIdx & 0xffff), down);
#endif
#if defined(GTA4_LINK_RUNTIME) && defined(GTA4_ENABLE_SDL2)
    gta4_input_inject_pad_button(static_cast<int>(padIdx), static_cast<int>(btnIdx),
                                 (down == JNI_TRUE) ? 1 : 0);
#else
    (void)padIdx; (void)btnIdx; (void)down;
#endif
}

#if defined(GTA4_FOLD8_CE) && defined(GTA4_ENABLE_DXVK_NATIVE)
static void TracePadAxis(jint padIdx, jint axisIdx, jfloat value) {
    uint32_t raw;
    std::memcpy(&raw, &value, sizeof(raw));
    gta4_fold_action("input.axis", (uint32_t(padIdx) << 16) | (axisIdx & 0xffff), raw);
}
#endif

JNIEXPORT void JNICALL
Java_com_gta4recomp_MainActivity_nativeOnPadMotion(
    JNIEnv *env, jobject thiz, jint padIdx, jfloat lx, jfloat ly, jfloat rx, jfloat ry,
    jfloat lt, jfloat rt, jint l2Edge, jint r2Edge, jint pov) {
    if (!OwnsActivity(env, thiz)) return;
    const float axes[] = {lx, ly, rx, ry, lt, rt};
#if defined(GTA4_FOLD8_CE) && defined(GTA4_ENABLE_DXVK_NATIVE)
    for (int i = 0; i < 6; ++i)
        if (i < 4 || axes[i] >= 0) TracePadAxis(padIdx, i, axes[i]);
    if (l2Edge >= 0) gta4_fold_action("input.button", (uint32_t(padIdx) << 16) | 10u, l2Edge);
    if (r2Edge >= 0) gta4_fold_action("input.button", (uint32_t(padIdx) << 16) | 11u, r2Edge);
#endif
#if defined(GTA4_LINK_RUNTIME) && defined(GTA4_ENABLE_SDL2)
    gta4_input_inject_pad_motion(padIdx, axes, l2Edge, r2Edge, pov);
#else
    (void)padIdx; (void)axes; (void)l2Edge; (void)r2Edge; (void)pov;
#endif
}

JNIEXPORT void JNICALL
Java_com_gta4recomp_MainActivity_nativeOnPadAxis(
    JNIEnv *env, jobject thiz, jint padIdx, jint axisIdx, jfloat value) {
    if (!OwnsActivity(env, thiz)) return;
#if defined(GTA4_FOLD8_CE) && defined(GTA4_ENABLE_DXVK_NATIVE)
    TracePadAxis(padIdx, axisIdx, value);
#endif
#if defined(GTA4_LINK_RUNTIME) && defined(GTA4_ENABLE_SDL2)
    gta4_input_inject_pad_axis(padIdx, axisIdx, value);
#else
    (void)padIdx; (void)axisIdx; (void)value;
#endif
}

JNIEXPORT void JNICALL
Java_com_gta4recomp_MainActivity_nativeOnPadPov(
    JNIEnv *env, jobject thiz, jint padIdx, jint povHundredthsDeg) {
    if (!OwnsActivity(env, thiz)) return;
#if defined(GTA4_LINK_RUNTIME) && defined(GTA4_ENABLE_SDL2)
    gta4_input_inject_pad_pov(static_cast<int>(padIdx), static_cast<int>(povHundredthsDeg));
#else
    (void)padIdx; (void)povHundredthsDeg;
#endif
}

JNIEXPORT void JNICALL
Java_com_gta4recomp_MainActivity_nativeSetPadConnected(
    JNIEnv *env, jobject thiz, jint padIdx, jboolean connected) {
    if (!OwnsActivity(env, thiz)) return;
#if defined(GTA4_LINK_RUNTIME) && defined(GTA4_ENABLE_SDL2)
    gta4_input_set_pad_connected(static_cast<int>(padIdx), (connected == JNI_TRUE) ? 1 : 0);
#else
    (void)padIdx; (void)connected;
#endif
}

JNIEXPORT void JNICALL
Java_com_gta4recomp_MainActivity_nativeOnKey(
    JNIEnv *env, jobject thiz, jint dikCode, jboolean down) {
    if (!OwnsActivity(env, thiz)) return;
#if defined(GTA4_FOLD8_CE) && defined(GTA4_ENABLE_DXVK_NATIVE)
    gta4_fold_action("input.key", uint32_t(dikCode), down);
#endif
#if defined(GTA4_LINK_RUNTIME) && defined(GTA4_ENABLE_SDL2)
    gta4_input_inject_key(static_cast<uint8_t>(dikCode & 0xFF), (down == JNI_TRUE) ? 1 : 0);
#else
    (void)dikCode; (void)down;
#endif
}

JNIEXPORT void JNICALL
Java_com_gta4recomp_MainActivity_nativeUpdateBatteryTelemetry(
    JNIEnv *env, jobject thiz, jint voltageMv, jint currentUa, jint plugged) {
    if (!OwnsActivity(env, thiz)) return;
    const int64_t now = MonotonicNowNs();
    if (voltageMv == -1 && plugged == -1) g_battery.current(currentUa, now);
    else g_battery.status(voltageMv, currentUa, plugged, now);
}

JNIEXPORT void JNICALL
Java_com_gta4recomp_MainActivity_nativeOnImuGyro(
    JNIEnv *env, jobject thiz,
    jfloat pitchRateRadS, jfloat yawRateRadS, jfloat rollRateRadS, jlong timestampNs) {
    if (!OwnsActivity(env, thiz)) return;
#if defined(GTA4_LINK_RUNTIME) && defined(GTA4_ENABLE_SDL2)
    gta4_input_push_imu_gyro(static_cast<float>(pitchRateRadS),
                             static_cast<float>(yawRateRadS),
                             static_cast<float>(rollRateRadS),
                             static_cast<uint64_t>(timestampNs));
#else
    (void)pitchRateRadS; (void)yawRateRadS; (void)rollRateRadS; (void)timestampNs;
#endif
}

}  // extern "C"
