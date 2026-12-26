// Exercise the production session and cleanup policy without an Android VM,
// game image, driver or profile. The separate Win32 test runs the real C entry.
#include "../../runtime/composition/guest_runtime.h"
#include "../../runtime/composition/guest_entry.h"
#include "../../runtime/composition/registry.h"
#include "../../runtime/composition/training.h"
#include "../../runtime/core/dispatch.h"
#include "../../runtime/core/mem.h"
#include "../../runtime/core/tls_seh.h"
#include "../../runtime/win32/win32_common.h"

#include <cassert>
#include <cstdio>
#include <set>
#include <string>

namespace {
using namespace std::chrono_literals;
enum Case {
    Scheduler, Memory, Tls, Storage, Dispatcher, Registration, Services, Image,
    Imports, ImageRegistration, Entry, Stack, Tib, Begin, Attach, Exit37, Worker, Slow, Section,
    LateRegistration, Cleanup, DrainFailure,
    Finish, Normal, Last
};
Case test;
std::set<Case> live;
bool drained, published, dispatched, registered, loaded, cancelled;
int audioStep;
uint8_t ram[2048];
int acquire(Case stage) {
    if (test == stage) return -1;
    assert(live.insert(stage).second);
    return 0;
}
void release(Case stage) {
    assert(drained && live.erase(stage) == 1);
}
}

extern "C" {
uint8_t *g_gta4_mem_base = ram;
int gta4_sched_init() { return acquire(Scheduler); }
int gta4_sched_pin_main_thread() { return 1; }
int gta4_mem_init() { return acquire(Memory); }
int gta4_tls_init() { return acquire(Tls); }
int gta4_dispatch_init() { return acquire(Dispatcher); }
int gta4_dispatch_registration_failed() {
    return test == ImageRegistration || (test == LateRegistration && dispatched);
}
int gta4_register_all_shims() {
    assert(live.count(Dispatcher) && !registered);
    registered = true;
    return test == Registration ? -1 : 0;
}
gta4_lifted_fn gta4_dispatch_lookup(uint32_t) {
    if (test == Entry) return nullptr;
    return [](CPU *) {};
}
uint32_t gta4_stack_alloc(uint32_t, uint32_t *bottom) {
    if (acquire(Stack)) return 0;
    *bottom = 512;
    return sizeof(ram);
}
uint32_t gta4_tib_alloc(uint32_t, uint32_t, uint32_t) { return acquire(Tib) ? 0 : 1024; }
int gta4_pgo_begin(const char *) { return acquire(Begin); }
gta4_guest_return_t gta4_guest_run(CPU *cpu, int (*admit)(void *), void (*dispatching)(uint32_t), void *ctx) {
    assert(live.count(Tib) && live.count(Begin) && admit(ctx));
    if (test == Attach) return GTA4_GUEST_TLS_INTERRUPTED;
    dispatching(cpu->eip);
    return test == Exit37 ? GTA4_GUEST_EXITED : GTA4_GUEST_RETURNED;
}
void gta4_win32_wake_for_shutdown() {}
int gta4_win32_wait_for_guests(uint32_t ms) {
    if (test == Slow && ms == 1500) return 0;
    if (ms) drained = true;
    return 1;
}
uint32_t gta4_win32_guest_count() { return 2; }
int gta4_win32_section_failed() { return test == Section; }
gta4_exit_result_t gta4_win32_exit_result() {
    assert(drained && live.count(Storage));
    if (test == Exit37) return {GTA4_EXIT_MAIN, 37, 0};
    if (test == Worker) return {GTA4_EXIT_WORKER, 37, 0};
    return {};
}
void gta4_d3d9_set_pre_exit_hook(void (*)(void)) {}
void gta4_bink_shutdown() { assert(drained && audioStep++ == 0); }
void gta4_wmvcore_shutdown() { assert(audioStep++ == 1); }
void gta4_winmm_audio_shutdown() { assert(audioStep++ == 2); }
void gta4_audio_shutdown() { assert(audioStep++ == 3); }
void gta4_d3d9_shutdown() { assert(registered && live.count(Memory) && !live.count(Services)); }
void gta4_d3d9_set_max_anisotropy_cap(uint32_t) {}
void gta4_dinput8_shutdown() {}
void gta4_input_shutdown() {}
void gta4_sched_shutdown() { release(Scheduler); }
void gta4_win32_shutdown() { release(Storage); }
void gta4_dispatch_shutdown() { release(Dispatcher); }
void gta4_tib_free(uint32_t) { release(Tib); }
void gta4_stack_free(uint32_t, uint32_t) { release(Stack); }
void gta4_tls_shutdown() { release(Tls); }
void gta4_mem_shutdown() {
    release(Memory);
    assert(live.size() == live.count(Begin));
}
void gta4_pgo_cancel() { release(Begin); cancelled = true; }
int gta4_pgo_finish() {
    release(Begin);
    assert(live.empty() && !published);
    published = true;
    return test == Finish ? -1 : 0;
}
}

int main() {
    gta4::Session session;
    for (int i = 0; i < Last; ++i) {
        test = static_cast<Case>(i);
        published = dispatched = registered = loaded = cancelled = false;
        drained = test < Storage;
        audioStep = 0;
        gta4::GuestHooks hooks{};
        hooks.configure = [] { live.insert(Storage); return test != Storage; };
        hooks.startServices = [] { live.insert(Services); return test != Services; };
        hooks.load = [](gta4_pe_info_t &pe) {
            loaded = true;
            pe.entry_point_va = 0x178922b;
            if (test == Imports) pe.unresolved_imports = 1;
            return test == Image ? -1 : 0;
        };
        hooks.beforeEntry = [](uint32_t, uint32_t, uint32_t) {};
        hooks.dispatching = [](uint32_t) { dispatched = true; };
        hooks.draining = [] { if (test == DrainFailure) throw 1; };
        hooks.waiting = [](uint32_t n) { assert(n == 2 && live.count(Stack) && live.count(Memory)); };
        hooks.stopServices = [](bool) {
            release(Services);
            if (test == Cleanup) throw 1;
        };
        assert(session.start([&](gta4::SessionResult &r) { gta4::runGuest(session, r, "", hooks); },
                             [] { assert(false); }, [](const auto &) { assert(live.empty()); }));
        const auto end = std::chrono::steady_clock::now() + 3s;
        while (session.active()) {
            assert(std::chrono::steady_clock::now() < end);
            std::this_thread::yield();
        }
        const auto result = session.lastResult();
        assert(result.clean() == (test == Normal));
        assert(registered == (test >= Registration) && loaded == (test >= Image));
        assert(dispatched == (test > Attach) && (!registered || audioStep == 4));
        assert(published == (test == Normal || test == Finish));
        assert(cancelled == (test >= Attach && test < Finish));
        assert(result.profileFailed == (test == Finish) && result.slowWorkers == (test == Slow));
        assert((result.exitCode == 37) == (test == Exit37 || test == Worker));
    }
    std::printf("PASS: %d session outcomes, resource lifetime and GEN publication\n", Last);
}
