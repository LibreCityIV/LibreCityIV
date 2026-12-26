#pragma once

#include "session.h"
#include "../core/pe_loader.h"

namespace gta4 {

// The adapter supplies paths, the verified image and platform services.
// All callbacks run on the guest thread. stopServices must tolerate a
// partially completed startServices. No callback owns runtime memory.
struct GuestHooks {
    std::function<bool()> configure;
    std::function<bool()> startServices;
    std::function<int(gta4_pe_info_t &)> load;
    std::function<void(uint32_t, uint32_t, uint32_t)> beforeEntry;
    void (*dispatching)(uint32_t);
    void (*draining)();
    void (*waiting)(uint32_t);
    std::function<void(bool)> stopServices;
};

void runGuest(Session &session, SessionResult &result, const char *files, const GuestHooks &hooks);

} // namespace gta4
