#include "guest_runtime.h"
#include "guest_entry.h"
#include "registry.h"
#include "training.h"

#include "../audio/audio_backend.h"
#include "../core/dispatch.h"
#include "../core/mem.h"
#include "../core/tls_seh.h"
#include "../d3d9_bridge/dxvk_backend.h"
#include "../input/sdl_rp6_input.h"
#include "../vcomp/sched_rp6.h"
#include "../video/binkw32_shim.h"
#include "../win32/win32_common.h"

namespace gta4 {
namespace {

struct GuestRun {
    Session &session;
    SessionResult &result;
    const GuestHooks &hooks;
    bool scheduler = false, memory = false, tls = false, win32 = false;
    bool dispatcher = false, subsystems = false, services = false, training = false;
    uint32_t stackBottom = 0, tib = 0;

    const char *execute(const char *files) {
        if (session.phase() != Session::Phase::Loading) return nullptr;
        if (gta4_sched_init() != 0) return "scheduler initialization";
        scheduler = true;
        gta4_sched_pin_main_thread(); // Optional on hosts with restricted affinity.
        if (gta4_mem_init() != 0) return "guest memory reservation";
        memory = true;
        if (gta4_tls_init() != 0) return "TLS initialization";
        tls = true;
        win32 = true;
        if (!hooks.configure()) return "runtime directories or configuration";
        if (session.phase() != Session::Phase::Loading) return nullptr;

        if (gta4_dispatch_init() != 0) return "dispatcher initialization";
        dispatcher = true;
        subsystems = true; // A failed registration can already own resources.
        if (gta4_register_all_shims() != 0) return "subsystem registration";
        services = true;
        if (!hooks.startServices()) return "platform services";
        if (session.phase() != Session::Phase::Loading) return nullptr;
        gta4_pe_info_t image{};
        if (hooks.load(image) != 0) return "PE loading";
        if (gta4_dispatch_registration_failed()) return "PE dispatch registration";
        if (image.unresolved_imports || image.resolved_imports != image.total_imports)
            return "unresolved PE imports";
        if (!gta4_dispatch_lookup(image.entry_point_va)) return "missing guest entry";
        if (session.phase() != Session::Phase::Loading) return nullptr;

        const uint32_t top = gta4_stack_alloc(GTA4_MAIN_STACK_SIZE, &stackBottom);
        if (!top) return "main guest stack";
        tib = gta4_tib_alloc(1, top, stackBottom);
        if (!tib) return "main guest TIB";
        CPU cpu{};
        cpu.esp = cpu.ebp = top - 0x40u;
        cpu.fs_base = tib;
        cpu.eip = image.entry_point_va;
        push32(&cpu, 0x0EFFFFFEu);
        hooks.beforeEntry(stackBottom, top, tib);
#ifdef GTA4_FOLD8_PGO_ID
        if (!gta4_win32_wait_for_guests(0) || gta4_pgo_begin(files) != 0)
            return "PGO initialization";
        training = true;
#else
        (void)files;
#endif
        const auto rc = gta4_guest_run(&cpu, [](void *ctx) -> int {
            auto &run = *static_cast<GuestRun *>(ctx);
            run.result.entered = run.session.enter(run.result.id);
            return run.result.entered;
        }, hooks.dispatching, this);
        if (rc == GTA4_GUEST_HOST_ERROR) return "guest dispatch";
        if (rc == GTA4_GUEST_MISSING_ENTRY) return "missing guest entry";
        if (rc == GTA4_GUEST_TLS_INTERRUPTED) return "interrupted TLS attach";
        return nullptr;
    }

    // A platform hook (for example, benchmark extraction) can throw. Do not
    // let it skip worker drainage or the remaining C cleanup calls.
    template<class Action>
    void cleanup(const char *stage, Action action) {
        try {
            action();
        } catch (...) {
            if (!result.failure) result.failure = stage;
        }
    }

    void shutdown() {
        session.drain(result);
        cleanup("drain notification", [&] { hooks.draining(); });
        if (win32) {
            gta4_win32_wake_for_shutdown();
            if (!gta4_win32_wait_for_guests(1500)) {
                result.slowWorkers = true;
                do {
                    cleanup("worker notification", [&] { hooks.waiting(gta4_win32_guest_count()); });
                    gta4_win32_wake_for_shutdown();
                } while (!gta4_win32_wait_for_guests(5000));
            }
            const auto code = gta4_win32_exit_result();
            result.exitCode = code.guest_code;
            result.exitSource = code.source;
            result.hostError = code.host_error;
#ifdef GTA4_FOLD8_CE
            result.sectionFailed = gta4_win32_section_failed();
#endif
        }
        if (dispatcher && !result.failure && gta4_dispatch_registration_failed())
            result.failure = "runtime dispatch registration";
        if (services) cleanup("platform cleanup", [&] { hooks.stopServices(result.entered); });
        if (subsystems) {
            gta4_d3d9_set_pre_exit_hook(nullptr);
            gta4_bink_shutdown();
            gta4_wmvcore_shutdown();
            gta4_winmm_audio_shutdown();
            gta4_audio_shutdown();
            gta4_d3d9_shutdown(); // also releases the glyph cache
            gta4_d3d9_set_max_anisotropy_cap(0u);
            gta4_dinput8_shutdown();
#ifdef GTA4_ENABLE_SDL2
            gta4_input_shutdown();
#endif
        }
        if (scheduler) gta4_sched_shutdown(); // includes rumble and ADPF
        if (win32) gta4_win32_shutdown();
        if (dispatcher) gta4_dispatch_shutdown();
        if (tib) gta4_tib_free(tib);
        if (stackBottom) gta4_stack_free(stackBottom, GTA4_MAIN_STACK_SIZE);
        if (tls) gta4_tls_shutdown();
        if (memory) gta4_mem_shutdown();
#ifdef GTA4_FOLD8_PGO_ID
        if (training) {
            session.drain(result); // include failures reported during worker drainage
            if (result.clean() && gta4_win32_wait_for_guests(0))
                result.profileFailed = gta4_pgo_finish() != 0;
            else
                gta4_pgo_cancel();
        }
#endif
    }
};

} // namespace

void runGuest(Session &session, SessionResult &result, const char *files, const GuestHooks &hooks) {
    GuestRun run{session, result, hooks};
    try {
        result.failure = run.execute(files);
    } catch (...) {
        result.failure = "runtime preparation";
    }
    run.shutdown();
}

} // namespace gta4
