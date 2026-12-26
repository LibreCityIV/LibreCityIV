#pragma once

// Android's C API starts at 33. Resolve it only on request, preserving API 29.
#include "sched_rp6.h"
#include <cstddef>
#include <dlfcn.h>
#ifdef __ANDROID__
#include <android/performance_hint.h>
#else
struct APerformanceHintManager;
struct APerformanceHintSession;
#endif

namespace fold8_adpf {
using Manager = APerformanceHintManager;
using Session = APerformanceHintSession;
struct Api {
    Manager *(*manager)();
    Session *(*create)(Manager *, const int32_t *, size_t, int64_t);
    int (*report)(Session *, int64_t);
    void (*close)(Session *);
    bool complete() const { return manager && create && report && close; }
};

inline Api load() {
    // The JNI library also links libandroid. Keep this reference for process lifetime.
    static void *const lib = dlopen("libandroid.so", RTLD_NOW | RTLD_LOCAL);
    if (!lib) return {};
    return {
        reinterpret_cast<decltype(Api::manager)>(dlsym(lib, "APerformanceHint_getManager")),
        reinterpret_cast<decltype(Api::create)>(dlsym(lib, "APerformanceHint_createSession")),
        reinterpret_cast<decltype(Api::report)>(dlsym(lib, "APerformanceHint_reportActualWorkDuration")),
        reinterpret_cast<decltype(Api::close)>(dlsym(lib, "APerformanceHint_closeSession"))
    };
}

inline Api api{}; // Set once per game before launching any guest threads.
inline void *create(const int32_t *tids, int count, int64_t ns) {
    auto *manager = api.manager();
    auto *s = manager ? api.create(manager, tids, static_cast<size_t>(count), ns) : nullptr;
    GTA4_JNI_LOGI("FoldADPF active=%d threads=%d target_ns=%lld", !!s, count, (long long)ns);
    return s;
}
inline int report(void *session, int64_t ns) {
    int status = api.report(static_cast<Session *>(session), ns);
    if (status) GTA4_JNI_LOGW("FoldADPF report failed (%d), closing session", status);
    return status;
}
inline void close(void *session) {
    api.close(static_cast<Session *>(session));
}
inline void configure(const Api &functions) {
    // A render-thread change reopens the session, including on Android 13.
    gta4_sched_register_adpf_hooks(nullptr);
    api = functions;
    if (api.complete()) {
        gta4_adpf_hooks_t hooks{};
        hooks.create_session = create;
        hooks.report_actual_work_duration = report;
        hooks.close_session = close;
        gta4_sched_register_adpf_hooks(&hooks);
    }
}
} // namespace fold8_adpf
