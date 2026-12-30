/* Adapted from gta4-recomp fold8-sdk6 (3074f25), runtime/win32/fold_mod_img.h.
 * FusionFix v5.1.2 ImgListHook, CE 1.2.0.59. Private to fold_modpack.h. */
#pragma once

static unsigned pack_episodes(const char *path) {
    const char *const labels[] = {"IV", "TLAD", "TBoGT", "VICECITY"};
    unsigned mask = 0;
    const char *slash;
    while ((slash = strchr(path, '/'))) {
        size_t len = (size_t)(slash - path);
        for (unsigned i = 0; i < 4; ++i)
            if (len == strlen(labels[i]) && !strncasecmp(labels[i], path, len))
                mask |= 1u << i;
        path = slash + 1;
    }
    return mask ? mask : 7u;
}

/* Called at entry to L_01366080, before opening IMGLIST. Preserve the guest
 * register file, not the CPU's call cache. The existing cdecl L_01425AA0
 * copies the name to a 128-byte slot before returning. Only the guest owns
 * the slots, device selection, archive parsing and object conflict rules. */
extern void L_01425AA0(CPU *);
extern void __real_L_01366080(CPU *);

static void gta4_win32_add_imgs(CPU *c) {
    if (!g_pack || !g_pack->images) return;
    uint32_t ep = rd32(GVA(0x01B66FD0)); /* comvars.ixx:3109, both CE patterns */
    if (ep > 2) return;
    uint32_t list = rd32(c->esp + 4);
    if (ep && list && strchr((const char *)GTA4_PTR(list), ':')) return;

    unsigned char saved[offsetof(CPU, ic)];
    memcpy(saved, c, sizeof(saved));
    for (size_t i = 0; i < g_pack->images; ++i) {
        fold_asset *asset = &g_pack->assets[i];
        if (!(asset->episodes & (1u << ep))) continue;
        c->esp -= 128;
        uint32_t name = c->esp;
        snprintf((char *)GTA4_PTR(name), 128, "update:/%s", asset->path + 7);
        push32(c, UINT32_MAX);
        push32(c, 1);
        push32(c, name);
        push32(c, 0x0136608Au);
        L_01425AA0(c);
        memcpy(c, saved, sizeof(saved));
#ifdef GTA4_MAC_MODS
        fprintf(stderr, "[FoldPack] register %s\n", asset->path);
#endif
    }
}

/* The Builder and opt-in Mac city profiles register IMG archives in the same order. */
void __wrap_L_01366080(CPU *c) {
    gta4_win32_add_imgs(c);
    __real_L_01366080(c);
}
