// Mac-only CE launcher. The supervisor owns guest cleanup, SDL stays on thread 0.
#include "guest_runtime.h"
#include "win32_common.h"
#include "dxvk_backend.h"
#include "sdl_rp6_input.h"
#include "iv_weather.h"
#include "iv_ripples.h"
#include "ce_getup.h"
#include "session_lock.h"
#include <SDL.h>
#include <SDL_vulkan.h>
#include <CommonCrypto/CommonDigest.h>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>
#include <cstdio>
#include <fcntl.h>
#include <sys/file.h>
#include <unistd.h>
#ifdef GTA4_MAC_VISIBILITY
extern "C" bool visibility_start();
#endif

namespace fs = std::filesystem;
extern "C" void visual_open_controls(void);
extern "C" void gta4_fold_start(const char *);

static bool stock_shader(const char *shader, size_t length, uint64_t expected) {
    char path[1024]{};
    if (gta4_win32_resolve_path(shader,
                                  path, sizeof path, 0)) return false;
    std::ifstream input(path, std::ios::binary);
    uint64_t hash = 14695981039346656037ull;
    char c;
    size_t count = 0;
    while (input.get(c)) {
        hash = (hash ^ static_cast<uint8_t>(c)) * 1099511628211ull;
        ++count;
    }
    return input.eof() && count == length && hash == expected;
}

static std::vector<uint8_t> image(const fs::path &path) {
    std::ifstream file(path, std::ios::binary);
    std::vector<uint8_t> bytes(17425752);
    if (!file.read(reinterpret_cast<char *>(bytes.data()), bytes.size()) ||
        file.peek() != EOF) return {};
    unsigned char hash[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(bytes.data(), (CC_LONG)bytes.size(), hash);
    char digest[65]{};
    for (size_t i = 0; i < sizeof hash; ++i) snprintf(digest + i * 2, 3, "%02x", hash[i]);
    if (std::string(digest) != "9432ec0c4cf02234f027f4a216ae2d640237ae1d6fb3ee6180d423d7a5574c7e") return {};
    return bytes;
}

int main(int argc, char **argv) try {
    int limit = 0;
#ifdef GTA4_MAC_VISIBILITY
    if (argc == 7) {
        std::string mode(argv[6]);
        if (mode.size() != 1 || mode[0] < '1' || mode[0] > '0' + visual_session::maximum ||
            getenv("GTA4_MAC_WATCH") || getenv("GTA4_MAC_FD") || getenv("GTA4_MAC_MANUAL"))
            throw std::runtime_error("invalid unattended session");
        limit = mode[0] - '0';
    }
#endif
    if (!limit && argc != 6) {
        fprintf(stderr, "usage: mac_visual GAME FILES VULKAN_DIR WIDTH HEIGHT\n");
        return 2;
    }
    // Per-user, across all builds and clones. Keep the descriptor open
    // through session cleanup. The kernel releases the lock even on a crash.
    char temp[PATH_MAX];
    const auto len = confstr(_CS_DARWIN_USER_TEMP_DIR, temp, sizeof temp);
    if (!len || len > sizeof temp) throw std::runtime_error("private temporary directory unavailable");
    const fs::path game = fs::canonical(argv[1]), files = fs::canonical(argv[2]);
    static visual_session::Admission session_guard;
    int slot;
    while ((slot = session_guard.attempt(temp, limit)) < 0) {
        if (!limit) throw std::runtime_error("another visual take is running or cannot lock the session");
        if (fs::exists(files / "stop")) return 2;
        usleep(100000);
    }
    if (limit) {
        if (fs::exists(files / "stop")) return 2;
        if (setenv("GTA4_MAC_NO_PAD", "1", 1)) throw std::runtime_error("cannot isolate input");
        fprintf(stderr, "MacVisual admitted limit=%d slot=%d pad=off\n", limit, slot);
    }
    const fs::path vk = fs::canonical(argv[3]);
    const auto docs = files / "documents", write = files / "gta4_writable";
    const auto slots = docs / "Rockstar Games/GTA IV/Profiles/F0000001";
    const int width = std::stoi(argv[4]), height = std::stoi(argv[5]);
    if (width < 640 || width > 4096 || height < 360 || height > 2160 ||
        game.string().size() >= 900 || slots.string().size() >= 900 ||
        !fs::is_regular_file(files / ".mac-visual") || !fs::is_directory(slots) ||
        !fs::create_directory(write)) throw std::runtime_error("expected a fresh visual take");
    auto data = image(game / "GTAIV.exe");
    if (data.empty()) throw std::runtime_error("CE 1.2.0.59 image missing or different");
    fs::current_path(files);
#ifdef GTA4_MAC_VISIBILITY
    if (!visibility_start()) throw std::runtime_error("invalid visibility sampling mode");
#endif
    setenv("GTA4_FOLD_FILES", files.c_str(), 1);
    setenv("ALSOFT_DRIVERS", "null", 1);
    setenv("VK_ICD_FILENAMES", (vk / "MoltenVK_icd.json").c_str(), 1);
    setenv("VK_DRIVER_FILES", (vk / "MoltenVK_icd.json").c_str(), 1);
    setenv("DXVK_STATE_CACHE_PATH", files.c_str(), 1);
    gta4_sdl_set_mouse_enabled(0);
    gta4_sdl_set_test_window_mode(1, width, height);
    gta4_sdl_set_use_metal_window(0);
    gta4_mac_init_main_thread_sdl(0);
    if (SDL_Vulkan_LoadLibrary((vk / "libvulkan.dylib").c_str()))
        throw std::runtime_error(SDL_GetError());
    const char *watch = getenv("GTA4_MAC_WATCH");
    if (watch && *watch == '1') visual_open_controls();
    gta4_d3d9_set_frame_pacer(0);
    volatile int done = 0;
    int result = 1;
    gta4::Session session;
    auto run = [&](gta4::SessionResult &res) {
        gta4::GuestHooks hooks{};
        hooks.configure = [&] {
            gta4_win32_set_game_dir(game.c_str());
            gta4_win32_set_writable_base_dir(write.c_str());
            gta4_win32_set_docs_dir(docs.c_str());
            gta4_win32_set_save_override_dir(slots.c_str());
            gta4_win32_set_exe_path("C:\\GTAIV\\GTAIV.exe");
            gta4_trilogy_set_episode(GTA4_EPISODE_IV);
            char cmd[512];
            snprintf(cmd, sizeof cmd, "\"C:\\GTAIV\\GTAIV.exe\" -rglLanguage=ru-RU -width %d -height %d -windowed --episode=iv",width,height);
            gta4_win32_set_command_line(cmd);
            return true;
        };
        hooks.startServices = []{ return true; };
        hooks.load = [&](gta4_pe_info_t &pe) {
            if (gta4_pe_load_from_memory(data.data(), data.size(), &pe)) return -1;
            auto has = [&](const char *name) { return fs::is_regular_file(files / name); };
            const bool wet = has("iv-wet-reflections"), gust = has("iv-rain-gusts");
            const bool wave = has("iv-contact-ripples");
            if (has("iv-obstacle-getup")) return -1;
            if (((wet || wave) && !stock_shader("common/shaders/win32_30_nv8/deferred_lighting.fxc",
                                                  107962, 0x02ead8b1096d6d5full)) ||
                (gust && !stock_shader("common/shaders/win32_30_nv8/gpuptfx_update.fxc",
                                       24983, 0x6bbb4e474eb80684ull))) {
                fprintf(stderr, "MacVisual incompatible weather shader\n");
                return -1;
            }
            gta4_weather_start(wet, gust);
            gta4_ripples_start(wave);
            gta4_getup_start(0);
            fprintf(stderr, "MacVisual CE imports=%u/%u wet=%d gust=%d wave=%d wall=0\n",
                    pe.resolved_imports,pe.total_imports,wet,gust,wave);
            return 0;
        };
        hooks.beforeEntry = [&](uint32_t, uint32_t, uint32_t) { gta4_fold_start(files.c_str()); };
        hooks.dispatching = [](uint32_t pc){ fprintf(stderr, "MacVisual entry=%08x\n", pc); };
        hooks.draining = []{};
        hooks.waiting = [](uint32_t n){ fprintf(stderr, "MacVisual waiting=%u\n",n); };
        hooks.stopServices = [](bool){};
        gta4::runGuest(session,res,files.c_str(),hooks);
    };
    if (!session.start(run, []{ gta4_win32_request_process_exit(0); }, [&](const gta4::SessionResult &res) {
        fprintf(stderr,"MacVisual done=%d exit=%u failure=%s\n",res.clean(),res.exitCode,res.failure ? res.failure : "-");
        result = res.clean() ? 0 : 1;
        __atomic_store_n(&done, 1, __ATOMIC_RELEASE);
        gta4_mac_notify_guest_done();
    })) return 1;
    gta4_mac_run_main_event_loop(&done);
    return result;
} catch (const std::exception &e) {
    fprintf(stderr, "MacVisual: %s\n", e.what());
    return 2;
}
