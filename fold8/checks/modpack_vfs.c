/* Adapted from gta4-recomp fold8-sdk6 (3074f25), fold8/checks/modpack_vfs.c. */
/* Host-only: exercise the same resolver, handle table, VFS and reads as CE. */
#include "../../runtime/win32/kernel32_shim.c"
#include <assert.h>

static uint8_t arena[0x01b68000];
void gta4_user32_reset(void) {}
void gta4_misc_win32_reset(void) {}
void gta4_crypt_ws2_reset(void) {}
void gta4_offline_trilogy_reset(void) {}
CPU *gta4_tls_get_current_cpu(void) { return NULL; }

static int legacy_transform(const char *rel, const char *path, uint8_t **out,
                            size_t *size, int *owned, void *user) {
    (void)rel; (void)path; (void)out; (void)size; (void)owned; (void)user;
    abort(); /* Indexed data must never enter CE visualsettings/HUD transforms. */
}

static void check_file(const char *guest, const char *disk, size_t size, int mounted) {
    static CPU cpu;
    char path[1024];
    assert(!gta4_win32_resolve_path(guest, path, sizeof(path), 0) && !strcmp(path, disk));
    assert(query_file_attributes_common(NULL, guest) == 0x80);
    uint32_t h = open_win32_file(&cpu, guest, 0x80000000u, 3, 0);
    assert(h != UINT32_MAX);
    cpu.esp = 64;
    wr32(68, h);
    wr32(72, 512);
    wr32(76, 65536);
    wr32(80, 128);
    wr32(84, 0);
    k32_ReadFile(&cpu);
    assert(cpu.eax == 1);
    size_t bytes = rd32(128);
    FILE *f = fopen(disk, "rb");
    unsigned char expected[65536];
    assert(bytes == (size < sizeof(expected) ? size : sizeof(expected)));
    assert(f && fread(expected, 1, sizeof(expected), f) == bytes && !memcmp(arena + 512, expected, bytes));
    fclose(f);
    assert(kobj_destroy_locked(&g_htbl[h - GTA4_HANDLE_BASE]));
    kobj_t search = {0};
    assert(find_collect_matches(&search, guest) && search.u.find.count == 1);
    assert(search.u.find.items[0].size == size);
    free(search.u.find.items);
    if (!mounted) return;
    assert(!gta4_win32_resolve_path(guest, path, sizeof(path), 1) && pack_read_only(path));
    assert(open_win32_file(&cpu, guest, 0x40000000u, 3, 0) == UINT32_MAX);
    assert(gta4_get_last_error(&cpu) == GTA4_ERROR_ACCESS_DENIED);
    assert(change_guest_file(path, NULL, FILE_DELETE) == GTA4_ERROR_ACCESS_DENIED);
    assert(change_guest_file(path, "unused", FILE_MOVE) == GTA4_ERROR_ACCESS_DENIED);
    assert(change_guest_file("unused", path, FILE_COPY) == GTA4_ERROR_ACCESS_DENIED);
}

static unsigned images, lists;
static const char *names[2];

void L_01425AA0(CPU *c) {
    assert(images < 2 && names[images]);
    assert(rd32(c->esp + 8) == 1 && rd32(c->esp + 12) == UINT32_MAX);
    assert(!strcmp(names[images++], GTA4_PTR(rd32(c->esp + 4))));
    memset(c, 0xab, offsetof(CPU, ic));
}

void __real_L_01366080(CPU *c) {
    assert(c->esp == 0x100000 && c->eax == 0x1234);
    ++lists;
}

static void check_images(unsigned episode, const char *list, const char *a, const char *b) {
    static CPU c;
    c.esp = 0x100000;
    c.eax = 0x1234;
    wr32(c.esp + 4, 0x102000);
    wr32(0x01B66FD0, episode);
    strcpy(GTA4_PTR(0x102000), list);
    names[0] = a;
    names[1] = b;
    lists = images = 0;
    __wrap_L_01366080(&c);
    assert(lists == 1 && images == (a != NULL) + (b != NULL));
}

int main(int argc, char **argv) {
    assert(argc == 2);
    g_gta4_mem_base = arena;
    gta4_win32_set_game_dir("game");
    if (strcmp(argv[1], "mount")) {
        assert((gta4_win32_start_modpack("files", 0) == 0) == !strcmp(argv[1], "absent"));
        assert(!g_pack && gta4_win32_start_modpack("files", 1) != 0 && !g_pack);
        return 0;
    }
    gta4_vfs_register_overlay_hook(legacy_transform, NULL);
    assert(!gta4_win32_start_modpack("files", 1) && g_pack);
    assert(gta4_win32_start_modpack("files", 0) != 0);
    assert(query_file_attributes_common(NULL, "C:\\GTAIV\\UPDATE") == 0x10);
    char path[1024], guest[512];
    assert(pack_path("update", path, 1) < 0 && !path[0]);
    for (size_t i = 0; i < g_pack->count; ++i) {
        fold_asset *asset = &g_pack->assets[i];
        snprintf(path, sizeof(path), "%s/%s", g_pack->root, asset->path);
        snprintf(guest, sizeof(guest), "C:\\GTAIV\\%s", asset->path + (asset->episodes ? 0 : 7));
        for (char *p = guest; *p; ++p) *p = *p == '/' ? '\\' : toupper((unsigned char)*p);
        check_file(guest, path, asset->size, 1);
    }
    assert(!pack_path("extras/IV/foo.img", path, sizeof(path)));
    assert(!pack_path("common/data/extra.dat", path, sizeof(path)));
    check_file("update/common/data/hud.dat", "files/modpack/update/common/data/hud.dat", 7, 1);
    const char *shared = "update:/Extras/base.img";
    const char *list = "common/data/images.txt";
    check_images(0, list, shared, "update:/Extras/IV/foo.img");
    check_images(1, list, shared, "update:/Extras/TLAD/bar.img");
    check_images(2, list, shared, NULL);
    check_images(1, "common:/data/images.txt", NULL, NULL);
    gta4_win32_shutdown();
    assert(!g_pack);
    gta4_vfs_register_overlay_hook(NULL, NULL);
    check_images(0, list, NULL, NULL);
    check_file("common/data/hud.dat", "game/common/data/hud.dat", 5, 0);
    return 0;
}
