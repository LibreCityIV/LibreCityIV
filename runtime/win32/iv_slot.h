#ifndef GTA4_IV_SLOT_H
#define GTA4_IV_SLOT_H

#include <stddef.h>
#include <stdint.h>
#include <string.h>

/* Structural check for a complete in-memory main IV CE slot. Mirrors
 * fold8/checks/iv_save.py. The caller bounds input and owns the bytes.
 * No checksum or loadability claim. Only IV_STRUCTURED confirms the layout
 * for import. UNKNOWN includes episodes and must not trigger repair. */
typedef enum {
    GTA4_SLOT_UNKNOWN,
    GTA4_SLOT_INVALID,
    GTA4_SLOT_IV_STRUCTURED
} gta4_slot_status_t;

static inline uint32_t gta4_slot_u32(const uint8_t *p) {
    return p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static inline int gta4_slot_episode_title(const uint8_t *p, size_t size) {
    return (size >= 30 && !memcmp(p + 16, "T\0L\0A\0D\0 \0-\0 \0", 14)) ||
           (size >= 32 && !memcmp(p + 16, "T\0B\0o\0G\0T\0 \0-\0 \0", 16));
}

/* Read only the fields needed for classification. A reader returns zero
 * for a complete read. Keep I/O failures (-1) separate from slot damage. */
typedef int (*gta4_slot_reader_t)(const void *, size_t, void *, size_t);
static inline int gta4_classify_slot_reader(const void *source, size_t size, gta4_slot_reader_t read_at) {
    uint8_t p[0x110], block[9], word[4];
    if (!size) return GTA4_SLOT_INVALID;
    if (size < 16) return GTA4_SLOT_UNKNOWN;
    if (read_at(source, 0, p, size < sizeof(p) ? size : sizeof(p))) return -1;
    if (gta4_slot_u32(p) != 0x39 || memcmp(p + 12, "SAVE", 4)) return GTA4_SLOT_UNKNOWN;
    if (gta4_slot_episode_title(p, size)) return GTA4_SLOT_UNKNOWN;
    /* A short CE prefix can already declare a missing full header. */
    if (size < sizeof(p))
        return gta4_slot_u32(p + 4) >= sizeof(p) ? GTA4_SLOT_INVALID : GTA4_SLOT_UNKNOWN;

    int terminated = 0, high = 0;
    for (size_t i = 16; i < sizeof(p); i += 2) {
        unsigned unit = p[i] | ((unsigned)p[i + 1] << 8);
        if (high != (unit >= 0xdc00 && unit <= 0xdfff)) return GTA4_SLOT_INVALID;
        high = unit >= 0xd800 && unit <= 0xdbff;
        if (!unit) terminated = 1;
    }
    if (high || !terminated || (!p[16] && !p[17])) return GTA4_SLOT_INVALID;

    size_t pos = sizeof(p);
    for (unsigned index = 0; index < 32; ++index) {
        if (size - pos < sizeof(block)) return GTA4_SLOT_INVALID;
        if (read_at(source, pos, block, sizeof(block))) return -1;
        if (memcmp(block, "BLOCK", 5)) return GTA4_SLOT_INVALID;
        size_t length = gta4_slot_u32(block + 5);
        if (length < 9 || length > size - pos) return GTA4_SLOT_INVALID;
        if (index == 13 && length != 0x1741) return GTA4_SLOT_UNKNOWN;
        if (index == 13) {
            if (read_at(source, pos + 5 + 0x6c + 4 * 253, word, sizeof(word))) return -1;
            if (gta4_slot_u32(word) > INT32_MAX) return GTA4_SLOT_INVALID;
        }
        pos += length;
    }
    if (gta4_slot_u32(p + 4) != size || size - pos != 8) return GTA4_SLOT_INVALID;
    if (read_at(source, pos + 4, word, sizeof(word))) return -1;
    return memcmp(word, "END\0", 4) ? GTA4_SLOT_INVALID : GTA4_SLOT_IV_STRUCTURED;
}

static inline int gta4_slot_read_memory(const void *src, size_t offset, void *dst, size_t n) {
    memcpy(dst, (const uint8_t *)src + offset, n);
    return 0;
}

static inline gta4_slot_status_t gta4_classify_slot(const void *data, size_t size) {
    if (!data) return GTA4_SLOT_INVALID;
    return (gta4_slot_status_t)gta4_classify_slot_reader(data, size, gta4_slot_read_memory);
}

#endif
