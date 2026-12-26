/* Keep both sides of the guest's non-local return inside one C stack frame. */
#include "guest_entry.h"
#include "../core/dispatch.h"
#include "../core/tls_seh.h"
#include "../win32/win32_common.h"
#include <setjmp.h>

gta4_guest_return_t gta4_guest_run(CPU *cpu, int (*admit)(void *),
                                  void (*dispatching)(uint32_t), void *context) {
    const uint32_t entry = cpu->eip;
    if (!entry || !gta4_dispatch_lookup(entry)) return GTA4_GUEST_MISSING_ENTRY;
    volatile int dispatched = 0;
    gta4_guest_return_t result;
    jmp_buf exit_jb;
    if (setjmp(exit_jb) == 0) {
        /* Installing the buffer clears the shutdown flag. Do it before
         * allowing a concurrent close to post WM_CLOSE or start its timer. */
        gta4_win32_set_main_exit_jmpbuf(&exit_jb, 1);
        gta4_dispatch_set_fault_handler(gta4_win32_dispatch_fault);
        if (!admit(context)) {
            result = GTA4_GUEST_CANCELLED;
        } else {
            gta4_tls_set_current_cpu(cpu);
            gta4_tls_run_callbacks(cpu, GTA4_DLL_PROCESS_ATTACH);
            if (gta4_win32_is_shutting_down()) {
                result = GTA4_GUEST_TLS_INTERRUPTED;
            } else {
                if (dispatching) dispatching(entry);
                dispatched = 1;
                dispatch(cpu, entry);
                result = GTA4_GUEST_RETURNED;
            }
        }
    } else {
        result = gta4_win32_exit_result().host_error ? GTA4_GUEST_HOST_ERROR :
                 dispatched ? GTA4_GUEST_EXITED : GTA4_GUEST_TLS_INTERRUPTED;
    }
    gta4_win32_set_main_exit_jmpbuf(NULL, 0);
    gta4_tls_set_current_cpu(NULL);
    return result;
}
