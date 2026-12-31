/* Adapted from gta4-recomp fold8-sdk6 (3074f25), runtime/win32/fold_modpack.h.
 * Private to kernel32_shim.c. Load once before starting the guest. The
 * immutable index is valid until shutdown, after guest handles have closed. */
#pragma once

#if defined(__APPLE__)
#include <CommonCrypto/CommonDigest.h>
#elif defined(GTA4_ENABLE_FFMPEG)
#include <libavutil/sha.h>
#include <libavutil/mem.h>
#endif

typedef struct {
    const char *path; /* update/... in the pinned index */
    uint64_t size;
    unsigned episodes; /* nonzero only for IMG registered via addImgFile */
#if defined(GTA4_MAC_MODS) || defined(GTA4_PLAY_CHECK)
    int opened;
#endif
} fold_asset;

typedef struct {
    char root[768];
    char *index;
    fold_asset *assets; /* additional IMG first, in registration order */
    fold_asset **sorted;
    size_t count, images;
} fold_pack;

static fold_pack *g_pack;
#include "fold_mod_img.h"

/* Inputs are private, immutable for this entire game session. Check every
 * byte including large IMG files, without materialising them in memory. */
static int pack_verify(const char *file, uint64_t size, const char *digest, char *out) {
    unsigned char hash[32], chunk[32768];
    int fd = open(file, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return 0;
    struct stat st;
    int ok = !fstat(fd, &st) && S_ISREG(st.st_mode) && st.st_uid == getuid() &&
             st.st_nlink == 1 && st.st_size > 0 && (uint64_t)st.st_size == size;
#if defined(__APPLE__)
    CC_SHA256_CTX ctx;
    CC_SHA256_Init(&ctx);
#elif defined(GTA4_ENABLE_FFMPEG)
    struct AVSHA *ctx = av_sha_alloc();
    ok = ok && ctx && av_sha_init(ctx, 256) == 0;
#else
#error "Builder modpacks need CommonCrypto or libavutil"
#endif
    while (ok && size) {
        size_t want = size < sizeof(chunk) ? (size_t)size : sizeof(chunk);
        ssize_t n = read(fd, chunk, want);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) { ok = 0; break; }
        if (out) { memcpy(out, chunk, (size_t)n); out += n; }
#if defined(__APPLE__)
        CC_SHA256_Update(&ctx, chunk, (CC_LONG)n);
#else
        av_sha_update(ctx, chunk, (size_t)n);
#endif
        size -= (size_t)n;
    }
    ok = ok && read(fd, chunk, 1) == 0;
    close(fd);
#if defined(__APPLE__)
    if (ok) CC_SHA256_Final(hash, &ctx);
#else
    if (ok) av_sha_final(ctx, hash);
    av_free(ctx);
#endif
    if (!ok) return 0;
    static const char digits[] = "0123456789abcdef";
    for (size_t i = 0; i < sizeof(hash); ++i)
        if (digest[2*i] != digits[hash[i] >> 4] || digest[2*i+1] != digits[hash[i] & 15]) return 0;
    return 1;
}

static int pack_compare(const void *a, const void *b) {
    const fold_asset *left = *(fold_asset *const *)a;
    const fold_asset *right = *(fold_asset *const *)b;
    return strcasecmp(left->path + 7, right->path + 7);
}

static int pack_match(const void *name, const void *entry) {
    return strcasecmp((const char *)name, (*(fold_asset *const *)entry)->path + 7);
}

static fold_asset *pack_lookup(const char *relative) {
    fold_asset **res = bsearch(relative, g_pack->sorted, g_pack->count,
                              sizeof(*g_pack->sorted), pack_match);
    return res ? *res : NULL;
}

static int pack_directory(const char *path) {
    struct stat st;
    return !lstat(path, &st) && S_ISDIR(st.st_mode) && st.st_uid == getuid();
}

/* Check each component, including intermediate directories. No guest names
 * enter host paths except those from a verified regular file in this index. */
static int pack_check_file(const fold_pack *p, const char *path, uint64_t size, const char *digest) {
    char full[1024];
    if (strlen(path) > 247 || snprintf(full, sizeof(full), "%s/%s", p->root, path) >= (int)sizeof(full))
        return 0;
    char *part = full + strlen(p->root) + 1;
    for (char *s = part; ; ++s) {
        if (*s == '/' || !*s) {
            if (s == part || s[-1] == '.' || s[-1] == ' ') return 0;
            if (!*s) break;
            *s = 0;
            if (!pack_directory(full)) return 0;
            *s = '/';
            part = s + 1;
        } else if ((unsigned char)*s > 127 || (!isalnum((unsigned char)*s) && !strchr(" ._+-()", *s))) return 0;
    }
    return pack_verify(full, size, digest, NULL);
}

/* Mirror the data-only part of SDK 6 classify(). Never admit executable
 * modules, effect programs, menu settings or a second registration list. */
static int pack_data_file(const char *name) {
    static const char *const roots[] = {"common/", "pc/", "tlad/", "tbogt/", "movies/", "update/"};
    static const char *const types[] = {".img", ".dat", ".ide", ".ipl", ".wpl", ".xml", ".gxt",
        ".wtd", ".wpfl", ".rpf", ".wdr", ".wdd", ".wft", ".wbd", ".wbn", ".wbu", ".wbs", ".wad"};
    /* CE's timecycle modifier table needs a separate slot-by-slot validation. */
    static const char *const excluded[] = {"/images.txt", "/frontend_menus.xml",
        "/timecyclemodifiers.dat", "/timecyclemodifiers2.dat", "/timecyclemodifiers3.dat",
        "/timecyclemodifiers4.dat"};
    const char *leaf = strrchr(name, '/');
    if (!leaf) return 0;
    for (size_t i = 0; i < sizeof(excluded)/sizeof(*excluded); ++i)
        if (!strcasecmp(leaf, excluded[i])) return 0;
    const char *ext = strrchr(leaf, '.');
    if (!ext || ext == leaf + 1) return 0;
    const char *base = name;
    if (!strncasecmp(base, "tlad/", 5)) base += 5;
    else if (!strncasecmp(base, "tbogt/", 6)) base += 6;
    if (!strncasecmp(base, "pc/audio/config/", 16) && base + 15 == leaf &&
        (!strcasecmp(ext, ".dat12") || !strcasecmp(ext, ".dat15") || !strcasecmp(ext, ".dat16")))
        return 1;
    for (size_t i = 0; i < sizeof(roots)/sizeof(*roots); ++i)
        if (!strncasecmp(name, roots[i], strlen(roots[i]))) {
            for (size_t j = 0; j < sizeof(types)/sizeof(*types); ++j)
                if (!strcasecmp(ext, types[j])) return 1;
            return 0;
        }
    return 0;
}

static int pack_load(fold_pack *p, const char *dir, const char *digest) {
    char full[1024];
    struct stat st;
    if (snprintf(p->root, sizeof(p->root), "%s/modpack", dir) >= (int)sizeof(p->root) ||
        !pack_directory(p->root)) return 0;
    snprintf(full, sizeof(full), "%s/index.tsv", p->root);
    if (lstat(full, &st) || !S_ISREG(st.st_mode) || st.st_nlink != 1 ||
        st.st_size <= 0 || st.st_size > 2 * 1024 * 1024) return 0;
    size_t size = (size_t)st.st_size;
    char *line = p->index = calloc(size + 1, 1);
    if (!line || !pack_verify(full, size, digest, line) || memchr(line, 0, size) ||
        line[size - 1] != '\n') return 0;
    size_t rows = 0;
    for (size_t i = 0; i < size; ++i) if (line[i] == '\n') ++rows;
    if (rows < 2 || rows > 4097) return 0;
    p->assets = calloc(rows - 1, sizeof(*p->assets));
    p->sorted = calloc(rows - 1, sizeof(*p->sorted));
    if (!p->assets || !p->sorted) return 0;

    char *header = strsep(&line, "\n");
    if (strcmp(header, "fold8-mod-1\tdata")) return 0;
    /* 255 CE slots, one possible update.img, 125 IV and 47/69 DLC entries. */
    unsigned slots[] = {126, 173, 195};
    while (*line) {
        char *path = strsep(&line, "\n");
        char *kind = strsep(&path, "\t");
        char *bytes = strsep(&path, "\t");
        char *sha = strsep(&path, "\t");
        if (!path || !*bytes || *bytes == '0' || strlen(bytes) > 10 || strspn(bytes, "0123456789") != strlen(bytes) ||
            strlen(sha) != 64 || strspn(sha, "0123456789abcdef") != 64) return 0;
        uint64_t n = strtoull(bytes, NULL, 10);
        if (strncmp(path, "update/", 7) || strcasestr(path, "/shaders/")) return 0;
        fold_asset *asset = &p->assets[p->count];
        asset->path = path;
        asset->size = n;
        if (!strcmp(kind, "img")) {
            if (p->count != p->images || strlen(path) > 126 ||
                strcasecmp(path + strlen(path) - 4, ".img")) return 0;
            asset->episodes = pack_episodes(path + 7);
            for (unsigned ep = 0; ep < 3; ++ep)
                if ((asset->episodes & (1u << ep)) && ++slots[ep] > 255) return 0;
            ++p->images;
        } else if (strcmp(kind, "file") || !pack_data_file(path + 7)) return 0;
        if (!pack_check_file(p, path, n, sha)) return 0;
        p->sorted[p->count++] = asset;
    }
    qsort(p->sorted, p->count, sizeof(*p->sorted), pack_compare);
    for (size_t i = 1; i < p->count; ++i)
        if (!pack_compare(&p->sorted[i-1], &p->sorted[i])) return 0;
    return 1;
}

static void pack_free(fold_pack *p) {
    free(p->index);
    free(p->assets);
    free(p->sorted);
    free(p);
}

int gta4_win32_start_modpack(const char *dir, int required) {
    char marker[1024], digest[65] = {0};
    struct stat st;
    if (g_pack || !dir || !*dir || !pack_directory(dir) ||
        snprintf(marker, sizeof(marker), "%s/fold-modpack", dir) >= (int)sizeof(marker)) return -1;
    int fd = open(marker, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return !required && errno == ENOENT ? 0 : -1;
    int ok = !fstat(fd, &st) && S_ISREG(st.st_mode) && st.st_uid == getuid() &&
             st.st_nlink == 1 && st.st_size == 64 && read(fd, digest, sizeof(digest)) == 64 &&
             strspn(digest, "0123456789abcdef") == 64;
    close(fd);
    if (!ok) return -1;
    fold_pack *p = calloc(1, sizeof(*p));
    if (!p) return -1;
    if (!pack_load(p, dir, digest)) { pack_free(p); return -1; }
    g_pack = p;
#ifdef GTA4_MAC_MODS
    fprintf(stderr, "[FoldPack] episode=0 FF=0 index=%.64s\n", digest);
#else
    fprintf(stderr, "[FoldPack] files=%zu images=%zu\n", p->count, p->images);
#endif
    return 0;
}

static void pack_stop(void) {
    if (g_pack) pack_free(g_pack);
    g_pack = NULL;
}

static int pack_path(const char *relative, char *out, size_t capacity) {
    const char *path = "update";
    /* The guest checks update/ before mounting update:/. */
    if (strcasecmp(relative, "update") && strcasecmp(relative, "update/")) {
        int direct = !strncasecmp(relative, "update/", 7);
        const char *rel = relative + (direct ? 7 : 0);
        fold_asset *asset = pack_lookup(rel);
        if (!asset || (!direct && asset->episodes)) return 0;
        path = asset->path;
    }
    int n = snprintf(out, capacity, "%s/%s", g_pack->root, path);
    if (n < 0 || (size_t)n >= capacity) { out[0] = 0; return -1; }
    return 1;
}

static int pack_read_only(const char *host) {
    if (!g_pack) return 0;
    size_t n = strlen(g_pack->root);
    return !strncmp(host, g_pack->root, n) && (!host[n] || host[n] == '/');
}

#ifdef GTA4_PLAY_CHECK
#include <android/log.h>
#endif
#if defined(GTA4_MAC_MODS) || defined(GTA4_PLAY_CHECK)
static void pack_opened(const char *host) {
    if (!pack_read_only(host)) return;
    const char *rel = host + strlen(g_pack->root);
    if (strncmp(rel, "/update/", 8)) return;
    fold_asset *asset = pack_lookup(rel + 8);
    if (asset && !__atomic_exchange_n(&asset->opened, 1, __ATOMIC_RELAXED))
#ifdef GTA4_PLAY_CHECK
        __android_log_print(ANDROID_LOG_INFO, "PlayAssets", "opened=%zu", (size_t)(asset - g_pack->assets));
#else
        fprintf(stderr, "[FoldPack] open %s\n", asset->path);
#endif
}
#endif
