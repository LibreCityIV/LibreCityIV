#pragma once
/* Private Mac street take, after fold8_visual_shelter.h. Call once on a live,
 * intact bm_busstop7 with its long axis along world Y. The caller selects
 * the entrance side and releases the returned handle on the same thread. */
#ifdef GTA4_MAC_CITY
enum {
    FD_START_PTFX = 0x01564350, /* 3A774777 */
    FD_STOP_PTFX  = 0x015644A0  /* 0EAA4429 */
};

static inline uint32_t gta4_shelter_drips_start(struct fold_drive_call *d,
                                                float x, float y, float z, int from_east) {
    float wet = rdf32(GVA(0x01C6DE98u));
    if (d->failed || !(wet >= .7f && wet <= 1) || rd8(GVA(0x01B6923Cu)) ||
        !isfinite(x) || !isfinite(y) || !isfinite(z) ||
        !gta4_dispatch_lookup(FD_START_PTFX) || !gta4_dispatch_lookup(FD_STOP_PTFX)) return 0;

    /* sign.ide gives a half-width of .906 m and a height of 2.562 m.
     * Verify the lip on both sides of that boundary. Stay out of the
     * walker's path and use the actual roof height, including after rain. */
    float side = from_east ? 1.f : -1.f;
    float in = x + side*.81f, out = x + side*.97f;
    y += 1.25f;
    /* The road query (mask 6) excludes the live shelter (type 0x80).
     * Require that very body inside and a clean miss outside. A foreign
     * hit or lost object cannot establish either side of the lip. */
    struct fold_shelter_hit roof, outside;
    if (fold_shelter_ray(d,in,y,z+2.8f,in,y,z+2.25f,&roof) != 1 ||
        !(roof.z >= z+2.35f && roof.z <= z+2.62f) ||
        fold_shelter_ray(d,out,y,z+2.8f,out,y,z+2.25f,&outside) != 0 || d->failed) return 0;

    /* The core dictionary already contains this looping emitter in IV
     * and FF. START_PTFX hashes its name synchronously and registers the
     * handle for cleanup. The guest context leaves bytes 96..127 free. */
    static const char name[] = "ambient_water_drips";
    memcpy(GTA4_PTR(d->ctx+96),name,sizeof(name));
    return FD(START_PTFX,d->ctx+96,FD_F(x+side*.93f),FD_F(y),FD_F(roof.z-.06f),
              0,0,0,FD_F(1.f));
}

static inline void gta4_shelter_drips_stop(struct fold_drive_call *d, uint32_t fx) {
    if (fx) FD(STOP_PTFX,fx);
}
#endif
