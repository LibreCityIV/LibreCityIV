/* Private to kernel32_shim.c. Load once before starting the guest. The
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
    int opened;
} fold_asset;

typedef struct {
    char root[768];
    char *index;
    fold_asset *assets; /* additional IMG first, in registration order */
    fold_asset **sorted;
    size_t count, images;
    int fusion, shaders;
} fold_pack;

static fold_pack *g_pack;
#include "fold_mod_img.h"

int gta4_win32_modpack_active(void) { return g_pack != NULL; }
int gta4_win32_modpack_fusion(void) { return g_pack && g_pack->fusion; }

static int pack_digest(const void *data, size_t size, const char *expected) {
    unsigned char hash[32];
#if defined(__APPLE__)
    CC_SHA256(data, (CC_LONG)size, hash);
#elif defined(GTA4_ENABLE_FFMPEG)
    struct AVSHA *ctx = av_sha_alloc();
    if (!ctx) return 0;
    av_sha_init(ctx, 256);
    av_sha_update(ctx, data, size);
    av_sha_final(ctx, hash);
    av_free(ctx);
#else
    (void)data;
    (void)size;
    return 0;
#endif
    static const char digits[] = "0123456789abcdef";
    for (size_t i = 0; i < sizeof(hash); ++i)
        if (expected[2*i] != digits[hash[i] >> 4] || expected[2*i+1] != digits[hash[i] & 15]) return 0;
    return 1;
}

static char *pack_read(const char *file, size_t size, const char *digest) {
    FILE *f = fopen(file, "rb");
    if (!f) return NULL;
    char *buf = malloc(size + 1);
    int ok = buf && fread(buf, 1, size + 1, f) == size && feof(f) && !ferror(f);
    fclose(f);
    if (!ok || !pack_digest(buf, size, digest)) { free(buf); return NULL; }
    buf[size] = 0;
    return buf;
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
    return !lstat(path, &st) && S_ISDIR(st.st_mode);
}

/* Check each component, including intermediate directories. No guest names
 * enter host paths except those from a verified regular file in this index. */
static int pack_check_file(const fold_pack *p, const char *path, uint64_t size, const char *digest) {
    char full[1024];
    struct stat st;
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
        } else if (!isalnum((unsigned char)*s) && !strchr(" ._+-()", *s)) return 0;
    }
    if (lstat(full, &st) || !S_ISREG(st.st_mode) || st.st_nlink != 1 ||
        st.st_size <= 0 || (uint64_t)st.st_size != size) return 0;
    /* Full hashes at deployment. Avoid streaming multiple GiB at startup. */
    if (size > 4 * 1024 * 1024) return 1;
    char *data = pack_read(full, (size_t)size, digest);
    if (!data) return 0;
    free(data);
    return 1;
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
    char *line = p->index = pack_read(full, size, digest);
    if (!line || memchr(line, 0, size) || line[size - 1] != '\n') return 0;
    size_t rows = 0;
    for (size_t i = 0; i < size; ++i) if (line[i] == '\n') ++rows;
    if (rows < 2 || rows > 4097) return 0;
    p->assets = calloc(rows - 1, sizeof(*p->assets));
    p->sorted = calloc(rows - 1, sizeof(*p->sorted));
    if (!p->assets || !p->sorted) return 0;

    char *header = strsep(&line, "\n");
    if (!strcmp(header, "fold8-mod-1\tff512")) p->fusion = 1;
    else if (!strcmp(header, "fold8-mod-1\tff512-fxc")) p->shaders = p->fusion = 1;
    else if (strcmp(header, "fold8-mod-1\tdata")) return 0;
    /* 255 CE slots, one possible update.img, 125 IV and 47/69 DLC entries. */
    unsigned slots[] = {126, 173, 195};
    unsigned configs = 0, fxc = 0, preload = 0;
    while (*line) {
        char *path = strsep(&line, "\n");
        char *kind = strsep(&path, "\t");
        char *bytes = strsep(&path, "\t");
        char *sha = strsep(&path, "\t");
        if (!path || !*bytes || strlen(bytes) > 10 || strspn(bytes, "0123456789") != strlen(bytes) ||
            strlen(sha) != 64 || strspn(sha, "0123456789abcdef") != 64) return 0;
        uint64_t n = strtoull(bytes, NULL, 10);
        if (!pack_check_file(p, path, n, sha)) {
            fprintf(stderr, "[FoldPack] invalid file: %.247s\n", path);
            return 0;
        }
        if (!strcmp(kind, "config")) {
            unsigned bit = !strcmp(path, "plugins/GTAIV.EFLC.FusionFix.ini") ? 1 :
                           !strcmp(path, "plugins/GTAIV.EFLC.FusionFix.cfg") ? 2 :
                           !strcmp(path, "plugins/ff-resources.bin") ? 4 : 0;
            if (bit == 4 &&
                strcmp(sha, "2da16b7621504de1eb6f0445706c16f044ee0eda4bb0a345737f9626a7fa5bac") &&
                strcmp(sha, "ade982dd1e14b3521e6708381e8032ee456e5275090d104dbc74cdbeee6f897e"))
                return 0;
            if (!p->fusion || !bit || (configs & bit) || n > 1024*1024) return 0;
            configs |= bit;
            continue;
        }
        if (strncmp(path, "update/", 7)) return 0;
        if (!strcasecmp(path + strlen(path) - 4, ".fxc")) ++fxc;
        if (!strcasecmp(path, "update/common/shaders/preload.list")) ++preload;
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
        } else if (strcmp(kind, "file")) return 0;
        p->sorted[p->count++] = asset;
    }
    if (!p->count || configs != (p->shaders ? 7u : p->fusion ? 3u : 0u) ||
        fxc != (p->shaders ? 103u : 0u) || preload != (unsigned)p->shaders) return 0;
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

int gta4_win32_start_modpack(const char *dir, int episode) {
    char marker[1024], digest[65];
    struct stat st;
    if (g_pack || episode < 0 || episode > 2 || !dir || !*dir ||
        snprintf(marker, sizeof(marker), "%s/fold-modpack", dir) >= (int)sizeof(marker)) return -1;
    if (lstat(marker, &st)) return errno == ENOENT ? 0 : -1;
    if (!S_ISREG(st.st_mode) || st.st_uid != getuid() || st.st_nlink != 1 || st.st_size != 64)
        return -1;
    FILE *f = fopen(marker, "rb");
    if (!f) return -1;
    int ok = fread(digest, 1, sizeof(digest), f) == 64 && feof(f) && !ferror(f);
    fclose(f);
    if (!ok) return -1;
#ifdef GTA4_PLUGIN_INDEX
    if (memcmp(digest, GTA4_PLUGIN_INDEX, 64)) return -1;
#endif
    fold_pack *p = calloc(1, sizeof(*p));
    if (!p) return -1;
    if (!pack_load(p, dir, digest)) { pack_free(p); return -1; }
    g_pack = p;
    fprintf(stderr, "[FoldPack] episode=%d FF=%d index=%.64s\n", episode, p->fusion, digest);
    return 0;
}

static void pack_stop(void) {
    if (!g_pack) return;
    size_t opened = 0;
    for (size_t i = 0; i < g_pack->count; ++i) opened += g_pack->assets[i].opened;
    fprintf(stderr, "[FoldPack] opened=%zu indexed=%zu\n", opened, g_pack->count);
    pack_free(g_pack);
    g_pack = NULL;
}

static const char *pack_normalize_shader(const char *rel, char mapped[256]) {
    static const char shader[] = "common/shaders/win32_30";
    static const char *const variants[] = {"_atidx10", "_low_ati", "_nv6", "_nv7", "_nv8"};
    if (strncasecmp(rel, shader, sizeof(shader) - 1)) return rel;
    const char *tail = rel + sizeof(shader) - 1;
    for (size_t i = 0; i < sizeof(variants)/sizeof(*variants); ++i) {
        size_t n = strlen(variants[i]);
        if (!strncasecmp(tail, variants[i], n) && (!tail[n] || tail[n] == '/') &&
            snprintf(mapped, 256, "%s%s", shader, tail + n) < 256) return mapped;
    }
    return rel;
}

int gta4_win32_modpack_path(const char *relative, char *out, size_t capacity) {
    if (!out || !capacity || !relative) return -1;
    if (!g_pack) return 0;
    const char *path = "update";
    /* L_0125498F checks that update/ exists before mounting update:/. */
    if (g_pack->fusion && !strcasecmp(relative, "plugins/GTAIV.EFLC.FusionFix.ini"))
        path = "plugins/GTAIV.EFLC.FusionFix.ini";
    else if (g_pack->fusion && !strcasecmp(relative, "plugins/GTAIV.EFLC.FusionFix.cfg"))
        path = "plugins/GTAIV.EFLC.FusionFix.cfg";
    else if (g_pack->shaders && !strcasecmp(relative, "plugins/ff-resources.bin"))
        path = "plugins/ff-resources.bin";
    else if (strcasecmp(relative, "update") && strcasecmp(relative, "update/")) {
        int direct = !strncasecmp(relative, "update/", 7);
        const char *rel = relative + (direct ? 7 : 0);
        char mapped[256];
        fold_asset *asset = pack_lookup(pack_normalize_shader(rel, mapped));
        if (!asset || (!direct && asset->episodes)) return 0;
        path = asset->path;
    }
    int n = snprintf(out, capacity, "%s/%s", g_pack->root, path);
    if (n < 0 || (size_t)n >= capacity) { out[0] = 0; return -1; }
    return 1;
}

/* A PS read through the host never passes through CE's FXC loader.
 * Pin these exact bytes before passing them to D3D9. */
int gta4_mac_xenon_code(void **out) {
    char file[1024];
    *out = NULL;
    if (!g_pack || !g_pack->shaders) return 0;
    int found = gta4_win32_modpack_path("update/common/shaders/ff_xenon.ps", file, sizeof(file));
    if (found != 1) return found;
    *out = pack_read(file, 852, "5540e57adf069805e44bc0f63285ad74e03a4cb392e811000eff963cfc0f8762");
    return *out ? 1 : -1;
}

static int pack_read_only(const char *host) {
    if (!g_pack) return 0;
    size_t n = strlen(g_pack->root);
    return !strncmp(host, g_pack->root, n) && (!host[n] || host[n] == '/');
}

static void pack_opened(const char *host) {
    if (!pack_read_only(host)) return;
    const char *rel = host + strlen(g_pack->root);
    if (strncmp(rel, "/update/", 8)) return;
    fold_asset *asset = pack_lookup(rel + 8);
    if (asset && !__atomic_exchange_n(&asset->opened, 1, __ATOMIC_RELAXED))
        fprintf(stderr, "[FoldPack] open %s\n", asset->path);
}
