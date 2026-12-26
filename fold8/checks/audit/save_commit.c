// One CE operation per process. Interpose only the shim's calls, never libc's.
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <errno.h>
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static const char *fault;
static int injected;

static int hit(const char *point) {
    if (strcmp(fault, point)) return 0;
    injected = 1;
    return 1;
}

static int probe_rename(const char *src, const char *dst) {
    const char *step = strstr(dst, ".bak") ? "backup" :
                       strstr(src, ".bak.tmp") ? "rollback" : "live";
    char point[32];
    snprintf(point, sizeof(point), "before-%s", step);
    if (hit(point)) _exit(80);
    snprintf(point, sizeof(point), "fail-%s", step);
    if (hit(point) || (!strcmp(step, "backup") && strstr(fault, "-rollback"))) {
        errno = EIO;
        return -1;
    }
    int rc = rename(src, dst);
    snprintf(point, sizeof(point), "after-%s", step);
    if (!rc && hit(point)) _exit(80);
    return rc;
}

static size_t probe_fwrite(const void *p, size_t size, size_t n, FILE *file) {
    if (hit("bad-magic")) {
        assert(size == 1 && n > 13);
        assert(fwrite(p, 1, 12, file) == 12 && fputc('!', file) == '!');
        return 13 + fwrite((const unsigned char *)p + 13, 1, n - 13, file);
    }
    if (!hit("short-write")) return fwrite(p, size, n, file);
    size_t written = fwrite(p, size, n / 2, file);
    errno = EIO;
    return written;
}

static ssize_t probe_write(int fd, const void *p, size_t n) {
    if (!strcmp(fault, "torn-cleanup")) {
        struct stat opened, staged;
        if (!fstat(fd, &opened) && !lstat("SGTA400.bak.tmp", &staged) &&
            opened.st_dev == staged.st_dev && opened.st_ino == staged.st_ino) {
            if (!injected) {
                injected = 1;
                assert(n > 8);
                return write(fd, p, 8);
            }
            errno = ENOSPC;
            return -1;
        }
    }
    if (injected && !strcmp(fault, "full")) {
        errno = ENOSPC;
        return -1;
    }
    return write(fd, p, hit("full") ? n / 2 : n);
}

static int probe_unlink(const char *path) {
    if (injected && !strcmp(fault, "torn-cleanup") && strstr(path, "SGTA400.bak.tmp")) {
        errno = EIO;
        return -1;
    }
    return unlink(path);
}

static ssize_t probe_pread(int fd, void *p, size_t n, off_t offset) {
    if (hit("read-slot") || (n == 4096 && hit("compare"))) {
        errno = EIO;
        return -1;
    }
    return pread(fd, p, n, offset);
}

static int probe_fsync(int fd) {
    static int files;
    struct stat st;
    if (fstat(fd, &st)) return -1;
    const char *point = S_ISDIR(st.st_mode) ? "sync-dir" :
                        ++files == 1 ? "sync-first" : "sync-second";
    if (hit(point)) {
        errno = EIO;
        return -1;
    }
    if (S_ISREG(st.st_mode) &&
        (hit(files == 1 ? "invalid-first" : "invalid-second") || hit("invalid-flush"))) {
        errno = EINVAL;
        return -1;
    }
    return fsync(fd);
}

#define rename probe_rename
#define unlink probe_unlink
#define fwrite probe_fwrite
#define write probe_write
#define pread probe_pread
#define fsync probe_fsync
#include "../../../runtime/win32/kernel32_shim.c"

static CPU cpu;

static uint32_t call(void (*fn)(CPU *), const uint32_t *args, size_t count) {
    cpu.esp = 128;
    while (count) push32(&cpu, args[--count]);
    push32(&cpu, 0);
    fn(&cpu);
    assert(cpu.esp == 128);
    return cpu.eax;
}

static void guest_paths(const char *slot) {
    static unsigned char arena[2048 + 65536];
    g_gta4_mem_base = arena;
    gta4_win32_set_writable_base_dir(".");
    gta4_win32_set_game_dir(".");
    gta4_win32_set_docs_dir(".");
    gta4_win32_set_save_override_dir(".");
    const char *profile = "C:\\Users\\Player\\Documents\\Rockstar Games\\GTA IV\\Profiles\\F0000001\\";
    assert(snprintf(GTA4_PTR(256), 512, "%s%s", profile, slot) < 512);
    snprintf(GTA4_PTR(768), 512, "%scandidate", profile);
}

static int guest_write(const char *slot, const unsigned char *data, size_t n) {
    guest_paths(slot);
    memcpy(GTA4_PTR(2048), data, n);
    uint32_t create[] = {256, 0x40000000u, 0, 0, 2, 0, 0}; // CREATE_ALWAYS
    uint32_t handle = call(k32_CreateFileA, create, 7);
    if (hit("reserved") && handle == UINT32_MAX) {
        assert(gta4_get_last_error(&cpu) == GTA4_ERROR_ACCESS_DENIED);
        return -1;
    }
    assert(handle && handle != UINT32_MAX);
    uint32_t args[] = {handle, 2048, (uint32_t)n, 160, 0};
    int ok = call(k32_WriteFile, args, 5);
    if (ok) assert(rd32(160) == n);
    else assert(gta4_get_last_error(&cpu) == GTA4_ERROR_DISK_FULL && rd32(160) == n / 2);
    if (!strcmp(fault, "invalid-flush")) {
        assert(!call(k32_FlushFileBuffers, &handle, 1));
        assert(gta4_get_last_error(&cpu) == GTA4_ERROR_WRITE_FAULT);
    }
    if (hit("move-pending") || hit("copy-pending")) {
        snprintf(GTA4_PTR(1280), 512, "%s.tmp", (char *)GTA4_PTR(256));
        if (!strcmp(fault, "move-pending"))
            assert(!call(k32_MoveFileA, (uint32_t[]){1280, 256}, 2));
        else
            assert(!call(k32_CopyFileA, (uint32_t[]){1280, 768, 0}, 3));
        assert(gta4_get_last_error(&cpu) == GTA4_ERROR_SHARING_VIOLATION);
    } else if (hit("delete-live")) {
        assert(!call(k32_DeleteFileA, (uint32_t[]){256}, 1));
        assert(gta4_get_last_error(&cpu) == GTA4_ERROR_SHARING_VIOLATION);
    } else if (hit("delete-live-wide")) {
        const char *path = GTA4_PTR(256);
        for (size_t i = 0; i <= strlen(path); ++i) wr16(1280 + 2*i, path[i]);
        assert(!call(k32_DeleteFileW, (uint32_t[]){1280}, 1));
        assert(gta4_get_last_error(&cpu) == GTA4_ERROR_SHARING_VIOLATION);
    }
    int closed = call(k32_CloseHandle, &handle, 1);
    assert(ok || !closed);
    if (!closed) assert(gta4_get_last_error(&cpu) == GTA4_ERROR_WRITE_FAULT);
    return closed ? 0 : -1;
}

int main(int argc, char **argv) {
    if (argc != 4) return 2;
    fault = argv[3];
    int rc;
    if (!strcmp(argv[1], "recover")) {
        rc = gta4_atomic_recover_file(argv[2]);
    } else if (!strcmp(argv[1], "delete")) {
        guest_paths(argv[2]);
        rc = call(k32_DeleteFileA, (uint32_t[]){256}, 1) ? 0 : -1;
    } else if (!strcmp(argv[1], "copy") || !strcmp(argv[1], "move")) {
        guest_paths(argv[2]);
        int move = !strcmp(argv[1], "move");
        if (hit("own-backup"))
            snprintf(GTA4_PTR(768), 512, "%s.bak", (char *)GTA4_PTR(256));
        uint32_t args[] = {768, 256, hit("exclusive")};
        rc = call(move ? k32_MoveFileA : k32_CopyFileA, args, move ? 2 : 3) ? 0 : -1;
    } else if (!strcmp(argv[1], "import")) {
        static unsigned char data[(16 << 20) + 2];
        size_t n = fread(data, 1, sizeof(data), stdin);
        if (!feof(stdin) || ferror(stdin)) return 2;
        const char *episode = getenv("TEST_EPISODE");
        gta4_episode_t ep = episode && !strcmp(episode, "tlad") ? GTA4_EPISODE_TLAD :
                            episode && !strcmp(episode, "tbogt") ? GTA4_EPISODE_TBOGT : GTA4_EPISODE_IV;
        gta4_trilogy_set_episode(ep);
        save_claim_t claim;
        int busy = hit("busy");
        if (busy) assert(save_claim(&claim, argv[2]));
        rc = gta4_import_iv_slot(argv[2], data, n);
        if (busy) save_release(&claim);
        assert(gta4_trilogy_get_episode() == ep);
    } else if (!strcmp(argv[1], "notice")) {
        unsigned char bytes[65536];
        size_t n = fread(bytes, 1, sizeof(bytes), stdin);
        assert(n && feof(stdin) && !ferror(stdin) && !gta4_win32_iv_save_unconfirmed());
        assert(guest_write(argv[2], bytes, n) == -1 && injected);
        assert(gta4_win32_iv_save_unconfirmed());
        fault = "";
        assert(guest_write("ProfileSettings", bytes, n) == 0);
        assert(gta4_win32_iv_save_unconfirmed());
        /* OPEN_EXISTING starts with a complete copy of the old save. Closing
         * it unchanged, or writing just its first byte, is not a retry. */
        guest_paths(argv[2]);
        wr8(2048, bytes[0]);
        for (int len = -1; len <= 1; ++len) {
            uint32_t h = call(k32_CreateFileA, (uint32_t[]){256, 0xc0000000u, 0, 0, 3, 0, 0}, 7);
            assert(h && h != UINT32_MAX);
            if (len >= 0)
                assert(call(k32_WriteFile, (uint32_t[]){h, 2048, (uint32_t)len, 160, 0}, 5));
            assert(call(k32_CloseHandle, &h, 1) && gta4_win32_iv_save_unconfirmed());
        }
        unsigned char zeros[0x110] = {0};
        assert(!guest_write("SGTA401", zeros, sizeof(zeros)) && gta4_win32_iv_save_unconfirmed());
        rc = guest_write(argv[2], bytes, n);
        assert(!rc && !gta4_win32_iv_save_unconfirmed());
        /* Even without an earlier failure, an opaque replacement of a
         * numbered IV slot cannot be confirmed to the player. */
        assert(!guest_write("SGTA402", bytes, 8) && gta4_win32_iv_save_unconfirmed());
    } else if (!strcmp(argv[1], "write") || !strcmp(argv[1], "guest")) {
        unsigned char bytes[65536];
        size_t n = fread(bytes, 1, sizeof(bytes), stdin);
        if (!feof(stdin) || ferror(stdin)) return 2;
        rc = !strcmp(argv[1], "guest") ? guest_write(argv[2], bytes, n)
                                        : gta4_atomic_write_file(argv[2], bytes, n);
    } else return 2;
    if (g_save_claims || (*fault && !injected)) return 3;
    printf("%d\n", rc);
    return 0;
}
