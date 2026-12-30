#include "cpu.h"
#include "dxvk_backend.h"
#include "win32_common.h"
#include <cstdio>
#include <cstdlib>
#include <unistd.h>
#include <cstdint>
#include <cerrno>
#ifdef GTA4_MAC_VISIBILITY
extern "C" void visibility_frame(uint32_t);
extern "C" bool visibility_finish();
#endif

extern "C" bool visual_wants_frame(uint32_t frame) {
#ifdef GTA4_MAC_VISIBILITY
    visibility_frame(frame);
#endif
    static const char *watch = getenv("GTA4_MAC_WATCH");
    if (watch && *watch == '1') {
        while (!access("pause",F_OK) && access("stop",F_OK)) {
            if (unlink("step") == 0) break;
            usleep(10000);
        }
    }
    if (!access("stop",F_OK)) {
#ifdef GTA4_MAC_VISIBILITY
        // The frame limit ends in _exit. Flush completed intervals here.
        if (!visibility_finish()) {
            fprintf(stderr, "MacVisual visibility write failed\n");
            gta4_win32_request_process_exit(1);
            return false;
        }
#endif
        gta4_d3d9_set_max_frames(frame);
        return false;
    }
    static const bool active = getenv("GTA4_MAC_FD") != nullptr;
    return active && (frame == 1 || frame % 50 == 0 || access("fold-pass953",F_OK) != 0);
}

extern "C" FILE *visual_capture(uint32_t frame, unsigned w, unsigned h) {
    static FILE *times = fopen("frames.csv","wx");
    static FILE *output = fdopen(atoi(getenv("GTA4_MAC_FD")), "wb");
    if (!times || !output || ferror(output)) {
        fprintf(stderr, "MacVisual capture pipe unavailable\n");
        gta4_win32_request_process_exit(1);
        return nullptr;
    }
    fprintf(times,"%u,%llu,%u,%u,%u\n",frame,(unsigned long long)gta4_monotonic_ms(),w,h,rd32(GVA(0x01B035B4u)));
    fflush(times);
    return output;
}
