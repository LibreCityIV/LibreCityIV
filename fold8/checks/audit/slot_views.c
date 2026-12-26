// A save may be published only after its last writable reference.
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <assert.h>
#include <errno.h>
#include <unistd.h>

enum failure { NONE, SHORT, FULL, ZERO, IO, SYNC };
static enum failure fault;
static void (*after_pread)(void);
static void (*after_dup)(void);
static void (*before_pwrite)(void);
static void (*during_write)(void);

static void run_hook(void (**hook)(void)) {
    void (*fn)(void) = *hook;
    *hook = NULL;
    if (fn) fn();
}

static int test_dup(int fd) {
    int result = dup(fd);
    run_hook(&after_dup);
    return result;
}

static ssize_t test_pread(int fd, void *buf, size_t n, off_t off) {
    ssize_t r = pread(fd, buf, n, off);
    run_hook(&after_pread);
    return r;
}

static ssize_t test_write(int fd, const void *buf, size_t n) {
    ssize_t result = write(fd, buf, n);
    run_hook(&during_write);
    return result;
}

static ssize_t test_pwrite(int fd, const void *buf, size_t n, off_t off) {
    run_hook(&before_pwrite);
    if (fault == SHORT) {
        assert(n == 2);
        fault = FULL;
        return pwrite(fd, buf, 1, off);
    }
    if (fault == ZERO) return 0;
    if (fault == FULL || fault == IO) {
        errno = fault == FULL ? ENOSPC : EIO;
        return -1;
    }
    return pwrite(fd, buf, n, off);
}

static int test_fsync(int fd) {
    if (fault != SYNC) return fsync(fd);
    errno = EIO;
    return -1;
}

#define dup test_dup
#define pread test_pread
#define pwrite test_pwrite
#define write test_write
#define fsync test_fsync
#include "../../../runtime/win32/kernel32_shim.c"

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
    if (order != FILE_LAST) {
        assert(call(k32_CreateFileA, open_args, 7) == UINT32_MAX);
        assert(gta4_get_last_error(&cpu) == GTA4_ERROR_SHARING_VIOLATION);
        assert(call(k32_GetFileAttributesA, &name, 1) == 0x80);
        assert(!access("SGTA400.tmp", F_OK));
    }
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

static void failed_writeback(uint32_t name, enum failure cause, int view_last) {
    assert(!gta4_atomic_write_file("SGTA400", "0", 1));
    assert(!gta4_atomic_write_file("SGTA400", "A", 1));
    uint32_t open_args[] = {name, 0xc0000000u, 0, 0, 3, 0, 0};
    uint32_t file = call(k32_CreateFileA, open_args, 7);
    assert(file && file != UINT32_MAX);
    uint32_t map_args[] = {file, 0, 4, 0, 2, 0};
    uint32_t mapping = call(k32_CreateFileMappingA, map_args, 6);
    assert(mapping);
    uint32_t args[] = {mapping, 2, 0, 0, 2};
    uint32_t view = call(k32_MapViewOfFile, args, 5);
    assert(view && rd8(view) == 'A');
    assert(call(k32_CloseHandle, &file, 1));
    if (view_last) assert(call(k32_CloseHandle, &mapping, 1));
    wr8(view, 'B');
    wr8(view + 1, 'C');
    fault = cause;
    int ok = call(k32_UnmapViewOfFile, &view, 1);
    assert(ok == (cause == SYNC && !view_last));
    if (!ok) assert(gta4_get_last_error(&cpu) ==
                    (cause == SHORT ? GTA4_ERROR_DISK_FULL : GTA4_ERROR_WRITE_FAULT));
    if (!view_last) {
        assert(!call(k32_CloseHandle, &mapping, 1));
        assert(gta4_get_last_error(&cpu) == GTA4_ERROR_WRITE_FAULT);
    }
    fault = NONE;
    assert(!g_save_claims && !call(k32_UnmapViewOfFile, &view, 1));
    assert(!gta4_atomic_recover_file("SGTA400"));
    assert(version("SGTA400") == 'A' && version("SGTA400.bak") == '0');
    assert(access("SGTA400.tmp", F_OK) != 0 && errno == ENOENT);
    assert(!gta4_atomic_write_file("SGTA400", "R", 1));
    assert(version("SGTA400") == 'R' && version("SGTA400.bak") == 'A');
}

static void read_only_mapping(uint32_t name) {
    uint32_t open_args[] = {name, 0xc0000000u, 0, 0, 3, 0, 0};
    uint32_t file = call(k32_CreateFileA, open_args, 7);
    uint32_t map_args[] = {file, 0, 2, 0, 0, 0}; // PAGE_READONLY
    uint32_t mapping = call(k32_CreateFileMappingA, map_args, 6);
    assert(mapping && call(k32_CloseHandle, &file, 1));
    assert(!g_save_claims);
    uint32_t view_args[] = {mapping, 2, 0, 0, 1};
    assert(!call(k32_MapViewOfFile, view_args, 5));
    assert(gta4_get_last_error(&cpu) == GTA4_ERROR_ACCESS_DENIED);
    view_args[1] = 4;
    uint32_t view = call(k32_MapViewOfFile, view_args, 5);
    assert(view && call(k32_CloseHandle, &mapping, 1));
    assert(call(k32_UnmapViewOfFile, &view, 1));
}

static uint32_t closing;
static void close_during_io(void) {
    assert(call(k32_CloseHandle, &closing, 1));
    assert(g_save_claims);
}

static void read_during_close(uint32_t name, enum failure cause) {
    assert(!gta4_atomic_write_file("SGTA400", "0", 1));
    assert(!gta4_atomic_write_file("SGTA400", "A", 1));
    uint32_t open_args[] = {name, 0xc0000000u, 0, 0, 3, 0, 0};
    uint32_t file = call(k32_CreateFileA, open_args, 7);
    uint32_t map_args[] = {file, 0, 4, 0, 0, 0};
    closing = call(k32_CreateFileMappingA, map_args, 6);
    uint32_t args[] = {closing, 2, 0, 0, 1};
    uint32_t view = call(k32_MapViewOfFile, args, 5);
    assert(view && rd8(view) == 'A');
    wr8(view, 'B');
    assert(call(k32_UnmapViewOfFile, &view, 1));
    assert(call(k32_CloseHandle, &file, 1));

    // CloseHandle drops the mapping handle between pread and the temporary
    // FILE_MAP_READ reference's release. That release now commits the save.
    args[1] = 4;
    after_pread = close_during_io;
    fault = cause;
    view = call(k32_MapViewOfFile, args, 5);
    fault = NONE;
    assert(!after_pread && !g_save_claims);
    assert(access("SGTA400.tmp", F_OK) != 0 && errno == ENOENT);
    if (cause == SYNC) {
        assert(version("SGTA400") == 'A' && version("SGTA400.bak") == '0');
        assert(!view && gta4_get_last_error(&cpu) == GTA4_ERROR_WRITE_FAULT);
    } else {
        assert(view && rd8(view) == 'B' && call(k32_UnmapViewOfFile, &view, 1));
        assert(version("SGTA400") == 'B' && version("SGTA400.bak") == 'A');
    }
    for (int i = 0; i < GTA4_MAX_MAP_VIEWS; ++i) assert(!g_mapviews[i].used);
}

static void mapping_during_close(uint32_t name) {
    assert(!gta4_atomic_write_file("SGTA400", "0", 1));
    assert(!gta4_atomic_write_file("SGTA400", "A", 1));
    uint32_t open_args[] = {name, 0xc0000000u, 0, 0, 3, 0, 0};
    closing = call(k32_CreateFileA, open_args, 7);
    uint32_t write_args[] = {closing, name, 1, 0, 0};
    assert(call(k32_WriteFile, write_args, 5));
    uint32_t map_args[] = {closing, 0, 2, 0, 0, 0};
    after_dup = close_during_io;
    fault = SYNC;
    assert(!call(k32_CreateFileMappingA, map_args, 6));
    assert(gta4_get_last_error(&cpu) == GTA4_ERROR_WRITE_FAULT);
    fault = NONE;
    assert(!after_dup && !g_save_claims);
    assert(version("SGTA400") == 'A' && version("SGTA400.bak") == '0');
}

enum operation { WRITE, WRITE_AT, READ_AT };
static void io_during_close(uint32_t name, enum failure cause, enum operation op) {
    assert(!gta4_atomic_write_file("SGTA400", "0", 1));
    assert(!gta4_atomic_write_file("SGTA400", "A", 1));
    uint32_t open_args[] = {name, 0xc0000000u, 0, 0, 3, 0, 0};
    closing = call(k32_CreateFileA, open_args, 7);
    uint32_t ovl = op != WRITE ? name + 16 : 0;
    uint32_t event = 0;
    wr8(name + 8, 'B');
    if (ovl) {
        event = htbl_alloc(HOBJ_EVENT, NULL);
        assert(event);
        memset(GTA4_PTR(ovl), 0, 20);
        wr32(ovl, UINT32_MAX);
        wr32(ovl + 16, event);
        if (op == READ_AT) {
            uint32_t args[] = {closing, name + 8, 1, 0, 0};
            assert(call(k32_WriteFile, args, 5));
            wr8(name + 8, 0);
            after_pread = close_during_io;
        } else {
            before_pwrite = close_during_io;
        }
    } else {
        during_write = close_during_io;
    }
    uint32_t args[] = {closing, name + 8, 1, name + 12, ovl};
    fault = cause;
    int ok = call(op == READ_AT ? k32_ReadFile : k32_WriteFile, args, 5);
    fault = NONE;
    assert(!after_pread && !before_pwrite && !during_write && !g_save_claims);
    if (cause == SYNC) {
        assert(version("SGTA400") == 'A' && version("SGTA400.bak") == '0');
        assert(!ok && gta4_get_last_error(&cpu) == GTA4_ERROR_WRITE_FAULT);
        if (ovl) assert(rd32(ovl) != 0);
    } else {
        assert(ok && rd32(name + 12) == 1 && rd8(name + 8) == 'B');
        if (ovl) assert(!rd32(ovl) && rd32(ovl + 4) == 1);
        assert(version("SGTA400") == 'B' && version("SGTA400.bak") == 'A');
    }
    if (event) {
        assert(gta4_kernel32_is_event_signaled(event) == ok);
        assert(call(k32_CloseHandle, &event, 1));
    }
}

static void expect_pair(const char *path, const char *pair) {
    FILE *f = fopen(path, "rb");
    assert(f && fgetc(f) == pair[0] && fgetc(f) == pair[1]);
    assert(fgetc(f) == EOF && !ferror(f) && !fclose(f));
}

static uint32_t competing_view[] = {0, 2, 0, 0, 2};
static void reject_overlap(void) {
    assert(!call(k32_MapViewOfFile, competing_view, 5));
    assert(gta4_get_last_error(&cpu) == GTA4_ERROR_SHARING_VIOLATION);
}

enum writers { SAME_MAPPING, OTHER_MAPPING, ADJACENT, DIRECT };
static void conflicting_writers(uint32_t name, enum writers mode) {
    assert(!gta4_atomic_write_file("SGTA400", "AA", 2));
    uint32_t open_args[] = {name, 0xc0000000u, 0, 0, 3, 0, 0};
    uint32_t file = call(k32_CreateFileA, open_args, 7);
    uint32_t map_args[] = {file, 0, 4, 0, 0, 0};
    uint32_t m = call(k32_CreateFileMappingA, map_args, 6);
    uint32_t m2 = mode == OTHER_MAPPING ? call(k32_CreateFileMappingA, map_args, 6) : m;
    assert(m && m2);
    competing_view[0] = m2;
    uint32_t first_args[] = {m, 2, 0, 0, mode == ADJACENT ? 1 : 2};
    after_pread = reject_overlap;
    uint32_t first = call(k32_MapViewOfFile, first_args, 5);
    assert(first && !after_pread && rd8(first) == 'A');
    reject_overlap();
    uint32_t second = 0;
    uint32_t write_args[] = {file, name + 8, 1, name + 12, 0};
    if (mode == DIRECT) {
        wr8(first + 1, 'C');
        wr8(name + 8, 'B');
        wr32(name + 12, UINT32_MAX);
        assert(!call(k32_WriteFile, write_args, 5) && !rd32(name + 12));
        assert(gta4_get_last_error(&cpu) == GTA4_ERROR_SHARING_VIOLATION);
        assert(!call(k32_SetEndOfFile, &file, 1));
        assert(gta4_get_last_error(&cpu) == GTA4_ERROR_SHARING_VIOLATION);
        expect_pair("SGTA400.tmp", "AA");
        assert(call(k32_UnmapViewOfFile, &first, 1));
        during_write = reject_overlap;
        assert(call(k32_WriteFile, write_args, 5) && rd32(name + 12) == 1 && !during_write);
    } else {
        wr8(first, 'B');
        if (mode == ADJACENT) {
            uint32_t adjacent[] = {m, 2, 0, 1, 1};
            second = call(k32_MapViewOfFile, adjacent, 5);
            assert(second && rd8(second) == 'A');
            wr8(second, 'C');
        } else {
            before_pwrite = reject_overlap;
            assert(call(k32_UnmapViewOfFile, &first, 1) && !before_pwrite);
            second = call(k32_MapViewOfFile, competing_view, 5);
            assert(second && rd8(second) == 'B');
            wr8(second + 1, 'C');
        }
    }
    assert(call(k32_CloseHandle, &file, 1));
    assert(!call(k32_WriteFile, write_args, 5) && !rd32(name + 12));
    assert(gta4_get_last_error(&cpu) == GTA4_ERROR_INVALID_HANDLE);
    if (m2 != m) assert(call(k32_CloseHandle, &m2, 1));
    assert(call(k32_CloseHandle, &m, 1));
    if (mode == ADJACENT) assert(call(k32_UnmapViewOfFile, &first, 1));
    if (second) {
        expect_pair("SGTA400", "AA");
        assert(g_save_claims && call(k32_UnmapViewOfFile, &second, 1));
    }
    assert(!g_save_claims);
    expect_pair("SGTA400", "BC");
    expect_pair("SGTA400.bak", "AA");
}

int main(void) {
    const char *tmp = getenv("TMPDIR");
    char dir[] = "fold8-views-XXXXXX", root[960];
    assert(tmp && tmp[0] == '/' && !chdir(tmp));
    assert(mkdtemp(dir) && !chdir(dir) && getcwd(root, sizeof(root)));
    gta4_win32_set_writable_base_dir(root);
    gta4_win32_set_game_dir(root);
    assert(!gta4_mem_init());
    uint32_t bottom, name = gta4_heap_alloc(48, 1);
    cpu.esp = gta4_stack_alloc(0x20000u, &bottom);
    assert(cpu.esp && name);
    strcpy((char *)GTA4_PTR(name), "SGTA400");
    probe(name, FILE_LAST);
    int early = probe(name, KEEP_MAPPING);
    early += probe(name, KEEP_VIEW);
    for (int last = 0; last < 2; ++last) {
        failed_writeback(name, SHORT, last);
        failed_writeback(name, ZERO, last);
        failed_writeback(name, IO, last);
        failed_writeback(name, SYNC, last);
    }
    read_only_mapping(name);
    read_during_close(name, NONE);
    read_during_close(name, SYNC);
    mapping_during_close(name);
    for (int op = WRITE; op <= READ_AT; ++op) {
        io_during_close(name, NONE, op);
        io_during_close(name, SYNC, op);
    }
    conflicting_writers(name, SAME_MAPPING);
    conflicting_writers(name, OTHER_MAPPING);
    conflicting_writers(name, ADJACENT);
    conflicting_writers(name, DIRECT);
    gta4_mem_shutdown();
    assert(!unlink("SGTA400") && !unlink("SGTA400.bak") && !chdir("..") && !rmdir(dir));
    printf("Premature publications: %d/2\n", early);
    return early != 0;
}
