/* Host probe. Use real guest memory, PE, dispatch and TLS, without executing the game. */
#include "dispatch.h"
#include "mem.h"
#include "pe_loader.h"
#include "tls_seh.h"
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

const gta4_func_entry_t g_gta4_lifted_funcs[] = {{0, NULL}};
const uint32_t g_gta4_lifted_count = 0;

static void never_execute(CPU *cpu) { abort(); }

uint32_t probe_import(const char *dll, const char *name) {
    return gta4_register_import(dll, name, never_execute);
}

#define CHECK(test) do { if (!(test)) { fprintf(stderr, "probe failed: %s\n", #test); return -1; } } while (0)

int probe_load(const char *path) {
    gta4_pe_info_t image;
    CHECK(gta4_pe_load(path, &image) == 0);
    CHECK(image.image_base == GTA4_IMAGE_BASE && image.image_size == GTA4_IMAGE_SIZE);
    CHECK(image.entry_point_va == GTA4_ENTRY_POINT_VA && !g_image_delta);
    CHECK(image.loaded_sections == 8 && image.skipped_sections == 1);
    CHECK(image.text_rva_start == 4096 && image.text_rva_end == GTA4_TEXT_MAX_RVA);
    CHECK(image.dll_count == 21 && image.total_imports == 329 && !image.unresolved_imports);
    CHECK(image.resolved_imports == 329 && image.safeseh_count == 3);
    const uint32_t handlers[] = {
        GTA4_SEH_EXCEPT_HANDLER4, GTA4_SEH_CXX_FRAME_HANDLER3, GTA4_SEH_HANDLER_3
    };
    for (unsigned i = 0; i < 3; ++i) {
        uint32_t va = GTA4_IMAGE_BASE + rd32(image.safeseh_table_va + 4 * i);
        CHECK(va == handlers[i] && gta4_safeseh_is_valid_handler(va));
    }

    gta4_tls_dir_info_t tls;
    gta4_tls_get_directory_info(&tls);
    CHECK(tls.template_loaded && tls.raw_size == GTA4_TLS_STATIC_SIZE);
    CHECK(tls.start_va == GTA4_TLS_START_VA && tls.end_va == GTA4_TLS_END_VA);
    CHECK(tls.index_va == GTA4_TLS_INDEX_VA && !rd32(tls.index_va));
    CHECK(tls.callbacks_va == GTA4_TLS_CALLBACKS_VA && !rd32(tls.callbacks_va));

    uint32_t bottom, top = gta4_stack_alloc(GTA4_MAIN_STACK_SIZE, &bottom);
    CHECK(top > bottom && bottom > GTA4_STACK_BASE && top < GTA4_STACK_END);
    uint32_t tib = gta4_tib_alloc(1, top, bottom);
    CHECK(tib == GTA4_TIB_BASE);
    uint32_t array = rd32(tib + GTA4_TIB_OFF_TLS_PTR);
    CHECK(array == tib + GTA4_TIB_OFF_TLS_ARRAY);
    CHECK(rd32(array) == tib + GTA4_TIB_OFF_STATIC_TLS);
    CHECK(!memcmp(GTA4_PTR(rd32(array)), GTA4_PTR(tls.start_va), tls.raw_size));

    /* Claim the remaining pool without touching its contents. The guest page
     * directly below the lowest stack and the gap above CE must stay uncommitted. */
    uint32_t page = (uint32_t)sysconf(_SC_PAGESIZE);
    uint32_t last_size = bottom - GTA4_STACK_BASE - 2 * page;
    uint32_t low;
    uint32_t last_top = gta4_stack_alloc(last_size, &low);
    CHECK(last_top && last_top > low);
    CHECK(low == GTA4_STACK_BASE + page);
    CHECK(gta4_mem_query(low - 1, NULL, NULL, NULL) == 0);
    CHECK(gta4_mem_query(GTA4_IMAGE_MAX_END, NULL, NULL, NULL) == 0);
    CHECK(gta4_mem_query(GTA4_IMAGE_BASE + GTA4_IMAGE_SIZE - 1, NULL, NULL, NULL) == 1);
    printf("PE base=0x%08X CRT=0x%08X imports=%u/%u (test callbacks) TLS=%u SafeSEH=%u "
           "host_page=%u stack_floor=0x%08X\n", image.image_base, image.entry_point_va,
           image.resolved_imports, image.total_imports, tls.raw_size, image.safeseh_count,
           page, low);
    return 0;
}
