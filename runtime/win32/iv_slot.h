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

static inline gta4_slot_status_t gta4_classify_slot(const void *data, size_t size) {
    const uint8_t *p = (const uint8_t *)data;
    const size_t header = 0x110;
    if (!p || !size) return GTA4_SLOT_INVALID;
    if (size < header + 9 || gta4_slot_u32(p) != 0x39 || memcmp(p + 12, "SAVE", 4) ||
        memcmp(p + header, "BLOCK", 5)) return GTA4_SLOT_UNKNOWN;
    if (!memcmp(p + 16, "T\0L\0A\0D\0 \0-\0 \0", 14) ||
        !memcmp(p + 16, "T\0B\0o\0G\0T\0 \0-\0 \0", 16)) return GTA4_SLOT_UNKNOWN;

    int terminated = 0, high = 0;
    for (size_t i = 16; i < header; i += 2) {
        unsigned unit = p[i] | ((unsigned)p[i + 1] << 8);
        if (high != (unit >= 0xdc00 && unit <= 0xdfff)) return GTA4_SLOT_INVALID;
        high = unit >= 0xd800 && unit <= 0xdbff;
        if (!unit) terminated = 1;
    }
    if (high || !terminated || (!p[16] && !p[17])) return GTA4_SLOT_INVALID;

    size_t pos = header;
    for (unsigned index = 0; index < 32; ++index) {
        if (size - pos < 9 || memcmp(p + pos, "BLOCK", 5)) return GTA4_SLOT_INVALID;
        size_t length = gta4_slot_u32(p + pos + 5);
        if (index == 13 && length != 0x1741) return GTA4_SLOT_UNKNOWN;
        if (length < 9 || length > size - pos) return GTA4_SLOT_INVALID;
        if (index == 13 && gta4_slot_u32(p + pos + 5 + 0x6c + 4 * 253) > INT32_MAX)
            return GTA4_SLOT_INVALID;
        pos += length;
    }
    if (gta4_slot_u32(p + 4) != size || size - pos != 8 || memcmp(p + pos + 4, "END\0", 4))
        return GTA4_SLOT_INVALID;
    return GTA4_SLOT_IV_STRUCTURED;
}

#endif
