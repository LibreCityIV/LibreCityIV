// Mac probe: a save may be published only after its last writable reference.
// Use the real Win32 handle table and a fresh directory of one-byte fixtures.
#include "../../../runtime/win32/kernel32_shim.c"
#include <assert.h>

#if !defined(GTA4_FOLD8_CE) || defined(NDEBUG)
#error Build with GTA4_FOLD8_CE and assertions enabled.
#endif

static CPU cpu;

static uint32_t call(void (*fn)(CPU *), const uint32_t *args, size_t count) {
    uint32_t esp = cpu.esp;
    while (count) push32(&cpu, args[--count]);
    push32(&cpu, 0);
    fn(&cpu);
    assert(cpu.esp == esp);
    return cpu.eax;
}

static int version(const char *path) {
    FILE *file = fopen(path, "rb");
    assert(file);
    int value = fgetc(file);
    assert(value != EOF && fgetc(file) == EOF && !ferror(file));
    assert(!fclose(file));
    return value;
}

enum order { FILE_LAST, KEEP_MAPPING, KEEP_VIEW };

static int probe(uint32_t name, enum order order) {
    assert(!gta4_atomic_write_file("SGTA400", "0", 1));
    assert(!gta4_atomic_write_file("SGTA400", "A", 1));
    assert(version("SGTA400") == 'A' && version("SGTA400.bak") == '0');

    // OPEN_EXISTING with read + write, PAGE_READWRITE and FILE_MAP_WRITE.
    uint32_t open_args[] = { name, 0xc0000000u, 0, 0, 3, 0, 0 };
    uint32_t file = call(k32_CreateFileA, open_args, 7);
    assert(file && file != UINT32_MAX && version("SGTA400.tmp") == 'A');
    uint32_t map_args[] = { file, 0, 4, 0, 0, 0 };
    uint32_t mapping = call(k32_CreateFileMappingA, map_args, 6);
    assert(mapping);
    uint32_t view_args[] = { mapping, 2, 0, 0, 1 };
    uint32_t view = call(k32_MapViewOfFile, view_args, 5);
    assert(view && rd8(view) == 'A');
    wr8(view, 'B');
    if (order != KEEP_VIEW) assert(call(k32_UnmapViewOfFile, &view, 1));
    if (order != KEEP_MAPPING) assert(call(k32_CloseHandle, &mapping, 1));
    assert(version("SGTA400") == 'A' && version("SGTA400.bak") == '0');
    assert(call(k32_CloseHandle, &file, 1));

    int live = version("SGTA400"), backup = version("SGTA400.bak");
    int early = order != FILE_LAST && (live != 'A' || backup != '0');
    if (order == KEEP_MAPPING) {
        // No views were open at file close. The mapping still permits a new one.
        view = call(k32_MapViewOfFile, view_args, 5);
        assert(view && rd8(view) == 'B');
        wr8(view, 'C');
        assert(call(k32_CloseHandle, &mapping, 1));
        // Closing the mapping still leaves its second writable view alive.
        int current = version("SGTA400"), prior = version("SGTA400.bak");
        printf("mapping closed with second view: %c/%c\n", current, prior);
        early |= current != 'A' || prior != '0';
    }
    if (order != FILE_LAST) assert(call(k32_UnmapViewOfFile, &view, 1));
    int final = version("SGTA400"), prior = version("SGTA400.bak");
    const char *labels[] = { "control", "mapping", "view" };
    printf("%s: file closed %c/%c, all closed %c/%c\n", labels[order], live, backup, final, prior);
    assert(final == (order == KEEP_MAPPING ? 'C' : 'B') && prior == 'A');
    assert(access("SGTA400.tmp", F_OK) != 0 && errno == ENOENT);
    if (order == FILE_LAST) assert(live == 'B' && backup == 'A');
    return early;
}

int main(void) {
    const char *tmp = getenv("TMPDIR");
    char dir[] = "fold8-views-XXXXXX", root[960];
    assert(tmp && tmp[0] == '/' && !chdir(tmp));
    assert(mkdtemp(dir) && !chdir(dir) && getcwd(root, sizeof(root)));
    gta4_win32_set_writable_base_dir(root);
    gta4_win32_set_game_dir(root);
    assert(!gta4_mem_init());
    uint32_t bottom, name = gta4_heap_alloc(16, 1);
    cpu.esp = gta4_stack_alloc(0x20000u, &bottom);
    assert(cpu.esp && name);
    strcpy((char *)GTA4_PTR(name), "SGTA400");
    probe(name, FILE_LAST);
    int early = probe(name, KEEP_MAPPING);
    early += probe(name, KEEP_VIEW);
    gta4_mem_shutdown();
    assert(!unlink("SGTA400") && !unlink("SGTA400.bak") && !chdir("..") && !rmdir(dir));
    printf("Premature publications: %d/2\n", early);
    return early != 0;
}
