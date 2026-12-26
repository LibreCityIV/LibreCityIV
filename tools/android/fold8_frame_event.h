#pragma once

#include <stddef.h>
#include <stdint.h>

// Optional in-process C ABI between the D3D9 shim, Android DXVK and JNI.
// Zero-initialize each event. Only the fields specified below are meaningful.
// The receiver timestamps entry with CLOCK_MONOTONIC, copies synchronously
// and must never block, re-enter DXVK or retain the pointer.
enum {
    FOLD8_FRAME_HELLO = 1,   // Once per producer. Return 1 to opt in for this process.
    FOLD8_FRAME_BEGIN,       // D3D9 frame, SC flag. Push receiver TLS before waiting.
    FOLD8_FRAME_END,         // Same frame and path, HRESULT bits if valid. Pop TLS.
    FOLD8_FRAME_CAPTURE,     // Successful acquire, window and swapchain. See below.
    FOLD8_FRAME_SUBMIT,      // Entry to graphics submit signalling the WSI semaphore.
    FOLD8_FRAME_QUEUE,       // Entry to vkQueuePresentKHR, after checking the window.
    FOLD8_FRAME_EXIT,        // Same ticket as QUEUE, original VkResult.
    FOLD8_FRAME_FEEDBACK,    // Raw VK_EXT_present_timing report. See below.
};

enum {
    FOLD8_FRAME_DXVK     = 1u << 0, // DXVK producer (also in HELLO)
    FOLD8_FRAME_SC       = 1u << 1, // D3D9 swapchain path, otherwise device
    FOLD8_FRAME_RESULT   = 1u << 2, // END or EXIT has a real result
    FOLD8_FRAME_ID       = 1u << 3, // Vulkan present_id supplied
    FOLD8_FRAME_DECISION = 1u << 4, // deadline() called, including a zero return
    FOLD8_FRAME_COMPLETE = 1u << 5, // reportComplete
    FOLD8_FRAME_STAGE    = 1u << 6, // report contains a stage sample
    FOLD8_FRAME_TIMING   = 1u << 7, // VkPresentTimingInfoEXT attached
    FOLD8_FRAME_RELATIVE = 1u << 8, // attached target is a relative interval
};

// CAPTURE returns a unique process ticket (logical present) bound to the
// active BEGIN and its session only if its window matches. Zero disables
// this attempt. SUBMIT, QUEUE and EXIT carry the captured ticket by value.
// FEEDBACK belongs to (swapchain, window, present_id). Require an exact
// QUEUE match even when a ticket is available. Never use current TLS or the
// most recent window. A zero ticket means no verified producer-side link.
// All events except HELLO and CAPTURE ignore the return value.
typedef struct EventV1 {
    uint32_t size;            // sizeof(EventV1), reject any mismatch
    uint32_t kind;
    uint32_t flags;
    uint32_t frame;           // guest D3D9 frame on BEGIN and END only
    uint64_t ticket;
    uint64_t swapchain;       // nonzero serial per successful Vulkan creation
    uint64_t present_id;      // raw Vulkan ID, distinct from ticket and frame
    uint32_t window;          // borrowed surface generation
    int32_t result;

    // QUEUE timing configuration and actual extension payload.
    uint64_t interval_ns;     // effective DXVK frame interval, 0 if uncapped
    uint64_t requested_ns;    // timingInfo.targetTime if TIMING
    uint64_t domain_id;       // timingInfo.timeDomainId or raw report.timeDomainId
    uint32_t stage;           // queried stages or raw report stage
    uint32_t target_stage;    // targetTimeDomainPresentStage

    // QUEUE with DECISION only. Copy FoldPresentClock::lastDecision verbatim.
    uint64_t clock_frame;
    uint64_t clock_domain;
    uint64_t sample_ns;
    uint64_t target_ns;
    uint32_t clock_version;
    uint32_t branch;

    // FEEDBACK only. Preserve the driver's clock, including local domains.
    uint64_t stage_time_ns;
    uint64_t domains_counter;
    uint32_t time_domain;     // VkTimeDomainKHR
    uint32_t reserved;
} EventV1;

#ifdef __cplusplus
extern "C" {
#endif
typedef uint64_t (*Fold8FrameHookV1)(const EventV1*);
uint64_t gta4_android_frame_v1(const EventV1*);
#ifdef __cplusplus
}
#endif

#if defined(__cplusplus)
static_assert(sizeof(EventV1) == 144 && offsetof(EventV1, clock_frame) == 80);
#else
_Static_assert(sizeof(EventV1) == 144 && offsetof(EventV1, clock_frame) == 80, "frame ABI v1");
#endif
