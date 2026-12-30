/* Private Mac probe, CE 1.2.0.59. One exact member per run, no IMG parsing.
 * Include beside fold_modpack.h when wrapping L_01425090. No pack required. */
#pragma once

#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

static struct {
    char name[24]; /* Exact leaf and NUL within CE's 24-byte lookup buffer. */
    char image[128];
    uint32_t table, index, locator, bytes;
    unsigned matches, type;
} fold_selection;
static pthread_once_t fold_selection_once = PTHREAD_ONCE_INIT;
static pthread_mutex_t fold_selection_lock = PTHREAD_MUTEX_INITIALIZER;

static void fold_selection_init(void) {
    const char *s = getenv("FOLD_MOD_WATCH");
    if (!s || !*s) return;
    size_t n = strnlen(s, sizeof(fold_selection.name));
    if (n < 5 || n >= sizeof(fold_selection.name) || s[n-4] != '.' ||
        strspn(s, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-") != n) {
        fprintf(stderr, "[FoldSelection] invalid member name\n");
        return;
    }
    memcpy(fold_selection.name, s, n+1);
    fprintf(stderr, "[FoldSelection] watch=%s\n", s);
}

/* Only matched members reach the guest page query. Slot zero is valid. */
static void fold_selection_read(uint32_t id, unsigned candidate, int report) {
    const uint32_t manager = GVA(0x019CE8D0u);
    uint32_t table = rd32(manager), base, size;
    uint64_t row = table + (uint64_t)id * 24;
    int prot;
    if (id >= 0xffff || id >= rd32(manager+4) || !table || row+24 > (1ull<<32) ||
        gta4_mem_query((uint32_t)row, &base, &size, &prot) != 1 ||
        !(prot & GTA4_PROT_READ) || row < base || row+24 > (uint64_t)base+size)
        goto unknown;
    uint32_t locator = rd32((uint32_t)row+4), slot = locator & 255;
    /* CE's 0x1268400 tests the two low bits for 1 on the ordinary
     * HAS_MODEL_LOADED path. They may change without a new registration. */
    uint32_t packed = rd32((uint32_t)row+8), bytes = packed >> 2;
    unsigned type = rd8((uint32_t)row+23);
    if (slot == 255 || !bytes || (!report && slot != candidate)) goto unknown;

    /* Only the IMG leaf is logged, never a host or guest directory. */
    const char *img = GTA4_PTR(GVA(0x01C8B3C8u) + 160*slot);
    const char *end = memchr(img, 0, 128);
    if (!end || end == img) goto unknown;
    for (const char *p = img; p < end; ++p) {
        if (*p == '/' || *p == '\\') img = p+1;
    }
    if (end-img < 5 || strcasecmp(end-4, ".img") || strpbrk(img, "\r\n\t")) goto unknown;
    const char *state = "accepted";
    if (report) {
        state = table == fold_selection.table && locator == fold_selection.locator &&
                bytes == fold_selection.bytes && type == fold_selection.type &&
                !strcmp(img, fold_selection.image) ? "retained" : "changed";
    } else {
        fold_selection.table = table;
        fold_selection.index = id;
        fold_selection.locator = locator;
        fold_selection.bytes = bytes;
        fold_selection.type = type;
        memcpy(fold_selection.image, img, (size_t)(end-img)+1);
    }
    fprintf(stderr, "[FoldSelection] name=%s state=%s id=%u slot=%u bytes=%u img=%s stream=%u\n",
            fold_selection.name, state, id, slot, bytes, img, packed & 3u);
    return;
unknown:
    fprintf(stderr, "[FoldSelection] name=%s state=unknown id=%u\n", fold_selection.name, id);
}

void __real_L_01425090(CPU *);
void __wrap_L_01425090(CPU *c) {
    pthread_once(&fold_selection_once, fold_selection_init);
    const char *name = fold_selection.name;
    if (!*name || c->ecx != GVA(0x019CE8D0u)) {
        __real_L_01425090(c);
        return;
    }
    /* The guest reads this same argument before calling its name resolver.
     * Reject unrelated entries on the first byte, with no table scan. */
    uint32_t sp = STACK_BASE(c) + c->esp, src = rd32(sp+4);
    uint32_t slot = rd32(sp+16);
    __real_L_01425090(c);
    if (!src || src > UINT32_MAX-23 || (rd8(src) | 32) != (name[0] | 32) ||
        strncasecmp(GTA4_PTR(src), name, sizeof(fold_selection.name))) return;
    pthread_mutex_lock(&fold_selection_lock);
    ++fold_selection.matches;
    if (c->eax == 0xffff) {
        fprintf(stderr, "[FoldSelection] name=%s state=rejected candidate=%u\n", name, slot);
    } else {
        fold_selection.table = 0;
        fold_selection_read(c->eax, slot, 0);
    }
    pthread_mutex_unlock(&fold_selection_lock);
}

/* Optional single snapshot from the game thread after streaming has settled.
 * A retained registration does not establish a draw or a physical contact. */
void gta4_win32_mod_selection_report(void) {
    pthread_once(&fold_selection_once, fold_selection_init);
    if (!*fold_selection.name) return;
    pthread_mutex_lock(&fold_selection_lock);
    if (fold_selection.table)
        fold_selection_read(fold_selection.index, 0, 1);
    else
        fprintf(stderr, "[FoldSelection] name=%s state=unconfirmed matches=%u\n",
                fold_selection.name, fold_selection.matches);
    pthread_mutex_unlock(&fold_selection_lock);
}
