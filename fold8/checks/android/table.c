/* Empty fixture for the dispatch.h test contract. No game code. */
#include "dispatch.h"

const gta4_func_entry_t g_gta4_lifted_funcs[] = {{0}};
const uint32_t g_gta4_lifted_count = 0;

#ifdef FORCE_REGISTRATION
#include "native_overrides.h"
/* The export keeps CRT registration reachable under --gc-sections. */
__attribute__((visibility("default"))) void force_link(void) {
    gta4_register_native_overrides();
}
#endif
