// Mac-only CE launcher. The supervisor owns guest cleanup, SDL stays on thread 0.
#include "guest_runtime.h"
#include "win32_common.h"
#include "dxvk_backend.h"
#include "sdl_rp6_input.h"
#include "iv_weather.h"
#include "iv_weather_assets.h"
#include "iv_ripples.h"
#ifdef GTA4_MAC_CITY
#include "iv_wheel_spray.h"
#endif
#include "ce_getup.h"
#include <SDL.h>
#include <SDL_vulkan.h>
#include <CommonCrypto/CommonDigest.h>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <sys/file.h>
#include <unistd.h>

namespace fs = std::filesystem;
extern "C" void visual_open_controls(void);
extern "C" void gta4_user32_request_close(void);
extern "C" void gta4_fold_start(const char *);
#ifdef GTA4_MAC_FF512
#include "ce_hooks.h"
static constexpr bool ff512 = true;
#else
static constexpr bool ff512 = false;
#endif
#ifdef GTA4_MAC_REPLY
extern "C" void gta4_mac_reply_timing(int);
#endif

static bool visual_asset(const char *asset, size_t length, uint64_t expected) {
    char path[1024]{};
    if (gta4_win32_resolve_path(asset,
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
    if (argc != 6) {
        fprintf(stderr, "usage: mac_visual GAME FILES VULKAN_DIR WIDTH HEIGHT\n");
        return 2;
    }
    // Per-user, across all builds and clones. Keep the descriptor open
    // through session cleanup. The kernel releases the lock even on a crash.
    char temp[PATH_MAX];
    const auto len = confstr(_CS_DARWIN_USER_TEMP_DIR, temp, sizeof temp);
    if (!len || len > sizeof temp) throw std::runtime_error("private temporary directory unavailable");
    const auto lockfile = fs::path(temp) / "gta4-visual-session.lock";
    const int guard = open(lockfile.c_str(), O_CREAT|O_RDWR|O_CLOEXEC|O_NOFOLLOW, 0600);
    if (guard < 0 || flock(guard, LOCK_EX|LOCK_NB))
        throw std::runtime_error("another visual take is running or cannot lock the session");
    const fs::path game = fs::canonical(argv[1]), files = fs::canonical(argv[2]);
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
#ifdef GTA4_MAC_DUEL_PROBE
    const char *trial = getenv("GTA4_MAC_DUEL");
#ifdef GTA4_MAC_REPLY
    if (!trial || (strcmp(trial, "reply") && strcmp(trial, "both") && strcmp(trial, "full-control")))
        throw std::runtime_error("expected a dedicated 200 ms reply table");
    const char *timing = getenv("GTA4_MAC_REPLY_TIMING");
    if (!timing || (strcmp(timing, "initial") && strcmp(timing, "adaptive")))
        throw std::runtime_error("expected an explicit reply timing");
    gta4_mac_reply_timing(!strcmp(timing, "adaptive"));
#endif
    // Pin both the staged file and the override actually resolved at load.
    // The host never accepts arbitrary loose tables from another profile.
    static constexpr struct { const char *name; size_t length; uint64_t hash; } rules[] = {
        {"stock", 469881, 0xfcfdbbdbdbe43e27ull},
        {"guard", 471579, 0x548b8b985301d8f6ull},
        {"reply", 470762, 0xdc2c4d77f0360b24ull},
        {"both",  472460, 0x01259024020109c1ull},
        {"feint", 470455, 0x52b128ef5e7d3317ull},
        {"full-control", 472776, 0x9529dfd3768594c2ull},
        {"full",  472780, 0x1f5b791d24ee1556ull},
        {"contact", 473080, 0xb9ad48ffa047016dull},
        {"contact-both", 473381, 0x495ce7122bbae8bfull},
        {"contact-y", 473369, 0xd9921e8d6200959full},
        {"contact-both-y", 473670, 0x2e72b80bbfc20c97ull},
        {"early-cover", 473082, 0x25f3d608f176ff4dull},
        {"hook-blend", 473317, 0x41157e00a0d0a509ull},
        {"long-hook", 473078, 0x59a04254cf18c7bfull},
    };
    auto *selected = &rules[0];
    if (trial) {
        for (const auto &rule : rules) if (!strcmp(trial, rule.name)) selected = &rule;
        if (strcmp(trial, selected->name) || getenv("GTA4_MAC_MANUAL") ||
            !fs::is_regular_file(files / "fold-pass953-actors") ||
            !fs::is_regular_file(files / "fold-pass953"))
            throw std::runtime_error("expected a dedicated melee trial");
        if (selected != &rules[0]) {
            const auto table = files / "motion-guard.csv";
            if (!fs::is_regular_file(fs::symlink_status(table)) || fs::file_size(table) != selected->length)
                throw std::runtime_error("missing melee trial data");
            fs::create_directories(write / "common/data");
            fs::copy_file(table, write / "common/data/action_table.csv");
        }
    }
#endif
    fs::current_path(files);
    setenv("GTA4_FOLD_FILES", files.c_str(), 1);
    const char *watch = getenv("GTA4_MAC_WATCH");
    bool interactive = false;
#ifdef GTA4_MAC_DUEL_PROBE
    const char *input = getenv("GTA4_MAC_DUEL_INPUT");
    interactive = trial && input && !strcmp(input,"play") && watch && *watch == '1';
#endif
    // Only a visible, player-controlled street or duel uses normal audio.
    if (!interactive) setenv("ALSOFT_DRIVERS", "null", 1);
#ifdef GTA4_MAC_DUEL_PROBE
    // Record this process's existing mix, never the microphone or system output.
    if (trial && getenv("GTA4_MAC_WAVE")) {
        if (fs::exists(fs::symlink_status("scene.wav"))) throw std::runtime_error("expected a fresh mix");
        FILE *config = fopen("scene-al.conf", "wx");
        if (!config) throw std::runtime_error("cannot open scene audio configuration");
        int rc = fputs("[general]\nchannels=stereo\nsample-type=int16\nfrequency=48000\n"
                       "[wave]\nfile=scene.wav\n",config);
        if (fclose(config) || rc<0) throw std::runtime_error("cannot configure scene audio");
        setenv("ALSOFT_CONF", (files/"scene-al.conf").c_str(), 1);
        setenv("ALSOFT_DRIVERS", "wave", 1);
    }
#endif
    setenv("VK_ICD_FILENAMES", (vk / "MoltenVK_icd.json").c_str(), 1);
    setenv("VK_DRIVER_FILES", (vk / "MoltenVK_icd.json").c_str(), 1);
    setenv("DXVK_STATE_CACHE_PATH", files.c_str(), 1);
    gta4_sdl_set_mouse_enabled(0);
    gta4_sdl_set_test_window_mode(1, width, height);
    if (interactive) gta4_sdl_enable_play_window(gta4_user32_request_close);
    gta4_sdl_set_use_metal_window(0);
    gta4_mac_init_main_thread_sdl(0);
    if (SDL_Vulkan_LoadLibrary((vk / "libvulkan.dylib").c_str()))
        throw std::runtime_error(SDL_GetError());
    if (watch && *watch == '1' && !interactive) visual_open_controls();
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
            const char *quality = "";
            const char *materials = "";
#ifdef GTA4_MAC_CITY
            // CE chooses the assets and sampler. Apply only to this launch,
            // without installing or editing a profile's SETTINGS.CFG.
            if (const char *detail = getenv("GTA4_MAC_STREET_DETAIL")) {
                if (!trial || !getenv("GTA4_MAC_STREET")) return false;
                if (!strcmp(detail,"textures")) materials = " -texturequality 2";
                else if (!strcmp(detail,"filter")) materials = " -renderquality 4";
                else if (!strcmp(detail,"both")) materials = " -texturequality 2 -renderquality 4";
                else return false;
            }
#endif
#ifdef GTA4_MAC_FF512
            // CE selects the render targets and shader settings. Scope the
            // argument to one private trial, without writing SETTINGS.CFG.
            if (const char *high = getenv("GTA4_MAC_FF_HIGH_SHADOWS")) {
                if (!trial || !getenv("GTA4_MAC_STREET") || strcmp(high,"1")) return false;
                quality = " -shadowquality 4";
            }
#endif
            snprintf(cmd, sizeof cmd, "\"C:\\GTAIV\\GTAIV.exe\" -rglLanguage=ru-RU -width %d -height %d "
                     "-windowed --episode=iv%s%s",width,height,quality,materials);
            gta4_win32_set_command_line(cmd);
            return true;
        };
        hooks.startServices = []{ return true; };
        hooks.load = [&](gta4_pe_info_t &pe) {
            if (gta4_pe_load_from_memory(data.data(), data.size(), &pe)) return -1;
            if (const char *pack = getenv("GTA4_MAC_MODS")) {
#ifdef GTA4_MAC_MODS
                if (!trial || !getenv("GTA4_MAC_STREET") || *pack != '/' ||
                    gta4_win32_start_modpack(pack, 0) || !gta4_win32_modpack_active() ||
                    bool(gta4_win32_modpack_fusion()) != ff512) {
                    fprintf(stderr, "MacVisual pack and renderer do not match\n");
                    return -1;
                }
#else
                fprintf(stderr, "MacVisual needs --mods for a pack\n");
                return -1;
#endif
            } else if (ff512) return -1;
#ifdef GTA4_MAC_FF512
            if (!ff_start(0) || !ff_ce.enabled || !ff_ce.shaders ||
                !visual_asset("common/shaders/win32_30_nv8/deferred_lighting.fxc",
                              111506, 0xf47d37c7b85ef542ull) ||
                !gta4_weather_rain_assets(true, true, visual_asset)) {
                fprintf(stderr, "MacVisual invalid FF 5.1.2 shader inputs\n");
                return -1;
            }
#endif
            auto has = [&](const char *name) { return fs::is_regular_file(files / name); };
            unsigned rain = 0;
            int foot_wave = 0;
            bool fading = false;
#ifdef GTA4_MAC_CITY
            const char *place = getenv("GTA4_MAC_CITY");
            if (place && !strcmp(place,"puddle")) {
                const char *value = getenv("GTA4_MAC_CITY_MODE");
                const char *axis = getenv("GTA4_MAC_STREET");
                if (!trial || !axis || strcmp(axis,"along") || !value ||
                    (strcmp(value,"0") && strcmp(value,"1") && strcmp(value,"2")) || has("iv-contact-ripples") ||
                    has("iv-wet-reflections") || has("iv-rain-gusts")) return -1;
                foot_wave = *value == '2' ? GTA4_RIPPLE_CONTRAST : *value == '1';
            }
            if (place && (!strcmp(place, "rain") || !strcmp(place, "crossing") ||
                          !strcmp(place, "avenue") || !strcmp(place, "parked"))) {
                const char *value = getenv("GTA4_MAC_CITY_MODE");
                if (!trial || !getenv("GTA4_MAC_STREET") || !value || !*value ||
                    strlen(value)>3 || strspn(value,"0123456789")!=strlen(value) ||
                    (rain=unsigned(atoi(value)))>255 || ((rain&64) && !(rain&8)) ||
                    ((rain&128) && (strcmp(place,"rain") || !(rain&32)))) return -1;
            }
            gta4_street_gust_start(!!(rain & 1));
            gta4_wheel_spray_start(!!(rain & 2));
            gta4_wheel_plume_start((rain & 128) ? GTA4_WHEEL_TRAIL : int(!!(rain & 32)));
            gta4_street_wake_start(!!(rain & 4));
            if (const char *sky = getenv("GTA4_MAC_CLEARING")) {
                if (!trial || !place || strcmp(place,"avenue") || (rain & 16) ||
                    has("iv-wet-reflections") || has("iv-contact-ripples") ||
                    (strcmp(sky,"stock") && strcmp(sky,"fade"))) return -1;
                fading = !strcmp(sky,"fade");
            }
#endif
            const int wet = fading ? GTA4_WET_FADE :
                (has("iv-wet-reflections") || (rain & 16)) ? GTA4_WET_EXTEND : GTA4_WET_STOCK;
            const bool gust = has("iv-rain-gusts") || (rain & 1);
            const bool wave = foot_wave || has("iv-contact-ripples") || (rain & 16);
            if (has("iv-obstacle-getup")) return -1;
#ifdef GTA4_MAC_DUEL_PROBE
            if (trial && !visual_asset("common/data/action_table.csv", selected->length, selected->hash))
                return -1;
#endif
            // Only the existing wet pass may fade with FusionFix. Its clock,
            // viewport and lighting uploads are established by ff_start.
            const bool lighting =
#ifdef GTA4_MAC_FF512
                foot_wave ? gta4_weather_ff_ripple_trial_asset(ff512, ff_ce.enabled && ff_ce.shaders,
                                                               wet, wave, visual_asset) :
                fading ? gta4_weather_lighting_asset(ff512, ff_ce.enabled && ff_ce.shaders,
                                                     wet, wave, visual_asset) :
#endif
                gta4_weather_lighting_asset(ff512, false, wet, wave, visual_asset);
            if (!lighting ||
                (gust && !ff512 && !gta4_weather_rain_assets(false, false, visual_asset))) {
                fprintf(stderr, "MacVisual incompatible weather shader\n");
                return -1;
            }
            gta4_weather_start(wet, gust);
            gta4_ripples_start(foot_wave ? foot_wave : int(wave));
            gta4_getup_start(0);
            fprintf(stderr, "MacVisual CE imports=%u/%u wet=%d gust=%d wave=%d wall=0\n",
                    pe.resolved_imports,pe.total_imports,wet,gust,wave);
            return 0;
        };
        hooks.beforeEntry = [&](uint32_t, uint32_t, uint32_t) { gta4_fold_start(files.c_str()); };
        hooks.dispatching = [](uint32_t pc){ fprintf(stderr, "MacVisual entry=%08x\n", pc); };
        hooks.draining = []{};
        hooks.waiting = [](uint32_t n){ fprintf(stderr, "MacVisual waiting=%u\n",n); };
        hooks.stopServices = [](bool){
#ifdef GTA4_MAC_FF512
            ff_stop();
#endif
        };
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
