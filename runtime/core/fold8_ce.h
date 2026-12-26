/* Private to pe_loader.c. The caller verifies the exact CE file digest before
 * loading. These checks cover the guest ranges accessed by this PE32 loader. */
#ifndef GTA4_FOLD8_CE_H
#define GTA4_FOLD8_CE_H

#define CE_FILE_SIZE 17425752u
#define CE_DISK_BASE 0x00400000u
#define CE_MAPPED_SIZE ((GTA4_IMAGE_SIZE + 4095u) & ~4095u)
_Static_assert(GTA4_IMAGE_BASE + CE_MAPPED_SIZE <= GTA4_IMAGE_MAX_END &&
               GTA4_IMAGE_MAX_END <= GTA4_STACK_BASE, "CE overlaps guest stacks");

typedef struct {
    uint32_t first;
    uint32_t end; /* exclusive */
} ce_span;

typedef struct {
    ce_span text, rdata, data, tls;
    const uint8_t *relocs;
    uint32_t reloc_size;
} ce_layout;

static int ce_contains(ce_span s, uint32_t pos, uint32_t size) {
    return pos >= s.first && pos <= s.end && size <= s.end - pos;
}

static int ce_sections(ce_layout *ce, const uint8_t *buf, const uint8_t *opt) {
    /* CE has nine sections, in increasing order. The raw relocation table
     * is needed even though its discardable guest section is not mapped. */
    const uint8_t *sections = opt + 224;
    uint32_t previous_end = 0x1000u, raw_end = 1024u;
    for (unsigned i = 0; i < 9; ++i) {
        const uint8_t *s = sections + 40u * i;
        uint32_t size = get_u32(s + 8), rva = get_u32(s + 12);
        uint32_t raw = get_u32(s + 16), offset = get_u32(s + 20);
        uint32_t span = size > raw ? size : raw;
        if (!size || !raw || (rva & 4095u) || rva < previous_end ||
            rva >= GTA4_IMAGE_SIZE || span > CE_MAPPED_SIZE - rva ||
            offset < raw_end || offset > CE_FILE_SIZE || raw > CE_FILE_SIZE - offset ||
            !memcmp(s, ".bind\0", 6)) return -1;
        previous_end = rva + span;
        raw_end = offset + raw;
        ce_span range = { rva, rva + size };
        if (i == 0 && !memcmp(s, ".text\0", 6)) ce->text = range;
        if (i == 1 && !memcmp(s, ".rdata\0", 7)) ce->rdata = range;
        if (i == 2 && !memcmp(s, ".data\0", 6)) ce->data = range;
        if (i == 3 && !memcmp(s, ".tls\0", 5)) ce->tls = range;
        if (!memcmp(s, ".reloc\0", 7)) {
            const uint8_t *dir = opt + 96 + 5 * 8;
            uint32_t bytes = get_u32(dir + 4);
            if (i != 6 || get_u32(dir) != rva || !bytes || bytes > raw || bytes > size ||
                !(get_u32(s + 36) & 0x02000000u)) return -1;
            ce->relocs = buf + offset;
            ce->reloc_size = bytes;
        }
    }
    return ce->text.first == 0x1000u && ce->text.end == GTA4_TEXT_MAX_RVA &&
           ce->rdata.first && ce->data.first && ce->tls.first && ce->relocs &&
           previous_end == CE_MAPPED_SIZE ? 0 : -1;
}

static int ce_relocate(const ce_layout *ce) {
    const uint8_t *p = ce->relocs;
    uint32_t left = ce->reloc_size, count = 0, previous_end = 0;
    while (left) {
        if (left < 8) return -1;
        uint32_t page = get_u32(p), bytes = get_u32(p + 4);
        if ((page & 4095u) || page >= GTA4_IMAGE_SIZE ||
            bytes < 8 || (bytes & 3u) || bytes > left) return -1;
        for (uint32_t off = 8; off < bytes; off += 2) {
            uint16_t item = get_u16(p + off);
            if ((item >> 12) == 0) continue; /* IMAGE_REL_BASED_ABSOLUTE padding */
            uint32_t rva = page + (item & 4095u);
            /* This CE contains only sorted, nonoverlapping HIGHLOW fixups. */
            if ((item >> 12) != 3 || rva < previous_end ||
                !(ce_contains(ce->text, rva, 4) || ce_contains(ce->rdata, rva, 4) ||
                  ce_contains(ce->data, rva, 4))) return -1;
            uint32_t va = GTA4_IMAGE_BASE + rva;
            uint32_t target = rd32(va) - CE_DISK_BASE;
            if (target >= GTA4_IMAGE_SIZE) return -1;
            wr32(va, GTA4_IMAGE_BASE + target);
            previous_end = rva + 4;
            ++count;
        }
        p += bytes;
        left -= bytes;
    }
    return count == 291922u ? 0 : -1;
}

static int ce_tls_and_seh(const ce_layout *ce, uint32_t tls, uint32_t lc) {
    if (!ce_contains(ce->rdata, tls, 24) || !ce_contains(ce->rdata, lc, 72)) return -1;
    tls += GTA4_IMAGE_BASE;
    lc += GTA4_IMAGE_BASE;
    if (rd32(tls) != GTA4_TLS_START_VA || rd32(tls + 4) != GTA4_TLS_END_VA ||
        rd32(tls + 8) != GTA4_TLS_INDEX_VA || rd32(tls + 12) != GTA4_TLS_CALLBACKS_VA ||
        !ce_contains(ce->tls, GTA4_TLS_START_VA - GTA4_IMAGE_BASE, GTA4_TLS_STATIC_SIZE) ||
        !ce_contains(ce->data, GTA4_TLS_INDEX_VA - GTA4_IMAGE_BASE, 4) ||
        !ce_contains(ce->rdata, GTA4_TLS_CALLBACKS_VA - GTA4_IMAGE_BASE, 4) ||
        rd32(GTA4_TLS_CALLBACKS_VA) || rd32(tls + 16)) return -1;
    uint32_t table = rd32(lc + 64);
    if (rd32(lc) != 72 || rd32(lc + 68) != 3 ||
        !ce_contains(ce->data, rd32(lc + 60) - GTA4_IMAGE_BASE, 4) ||
        !ce_contains(ce->rdata, table - GTA4_IMAGE_BASE, 12)) return -1;
    for (unsigned i = 0; i < 3; ++i)
        if (!ce_contains(ce->text, rd32(table + 4 * i), 1)) return -1;
    return 0;
}

static int ce_string(ce_span data, uint32_t rva, uint32_t capacity) {
    if (!ce_contains(data, rva, 1)) return 0;
    uint32_t left = data.end - rva;
    const char *s = GTA4_PTR(GTA4_IMAGE_BASE + rva);
    return *s && memchr(s, 0, left < capacity ? left : capacity) != NULL;
}

/* Validate all reads before overwriting any IAT slots. The CE import tables
 * have independent lookup strings/descriptors beyond the writable IAT. */
static int ce_imports(const ce_layout *ce, const uint8_t *opt, uint32_t imports) {
    enum { DLLS = 21, IMPORTS = 329, SLOTS = DLLS + IMPORTS };
    const uint8_t *dir = opt + 96 + 12 * 8;
    uint32_t iat = get_u32(dir);
    if (iat != ce->rdata.first || get_u32(dir + 4) != SLOTS * 4 ||
        !ce_contains(ce->rdata, iat, SLOTS * 4)) return -1;
    ce_span metadata = { iat + SLOTS * 4, ce->rdata.end };
    if (!ce_contains(metadata, imports, (DLLS + 1) * 20)) return -1;
    uint8_t used[SLOTS] = {0};
    uint32_t desc = GTA4_IMAGE_BASE + imports;
    unsigned count = 0;
    for (unsigned i = 0; i < DLLS; ++i, desc += 20) {
        uint32_t lookup = rd32(desc), first = rd32(desc + 16);
        if ((first & 3u) || first < iat || first >= metadata.first ||
            !ce_string(metadata, rd32(desc + 12), 128)) return -1;
        for (unsigned slot = (first - iat) / 4;; ++slot, lookup += 4) {
            if (slot >= SLOTS || used[slot] || !ce_contains(metadata, lookup, 4)) return -1;
            used[slot] = 1;
            uint32_t value = rd32(GTA4_IMAGE_BASE + lookup);
            if (!value) break;
            if (!(value & 0x80000000u) && !ce_string(metadata, value + 2, 192)) return -1;
            ++count;
        }
    }
    return count == IMPORTS && !rd32(desc) && !rd32(desc + 12) && !rd32(desc + 16) ? 0 : -1;
}
#endif
