#pragma once
/* Private Mac street take, after fold8_visual_shelter.h. The low-level
 * start/stop pair and the managed walk below are alternative owners. */
#ifdef GTA4_MAC_CITY
enum {
    FD_START_PTFX = 0x01564350, /* 3A774777 */
    FD_STOP_PTFX  = 0x015644A0  /* 0EAA4429 */
};

static inline int gta4_shelter_drips_wet(void) {
    float wet = rdf32(GVA(0x01C6DE98u));
    return wet >= .7f && wet <= 1 && !rd8(GVA(0x01B6923Cu));
}

static inline uint32_t gta4_shelter_drips_start(struct fold_drive_call *d,
                                                float x, float y, float z, int from_east) {
    if (d->failed || !gta4_shelter_drips_wet() ||
        !isfinite(x) || !isfinite(y) || !isfinite(z) ||
        !gta4_dispatch_lookup(FD_START_PTFX) || !gta4_dispatch_lookup(FD_STOP_PTFX)) return 0;

    /* The shelter observation already matched the live model. Aim 2 cm
     * beyond the sign.ide half-width (.728 m in queens_m, .906 m in
     * manhat08). Verify both sides even with a replacement WFT. */
    float offset, scale=1.f;
    switch (fold_shelter_seen.site.model) {
        case 0x4bca75efu: /* bm_busstop5 */
            offset=.75f;
            /* A falling drop at the Dukes start occupies one pixel at
             * 540p. Try the native scale on this loop only. */
            scale=2.f;
            break;
        case 0xd52508a6u: offset=.93f; break; /* bm_busstop7 */
        default: return 0;
    }
    float side = from_east ? 1.f : -1.f;
    float in = x + side*(offset-.12f), out = x + side*(offset+.04f);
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
    float lip=x+side*offset;
    uint32_t fx=FD(START_PTFX,d->ctx+96,FD_F(lip),FD_F(y),FD_F(roof.z-.06f),
                   0,0,0,FD_F(scale));
#ifdef PASS953_LOG
    PASS953_LOG("shelter_drips ms=%u part=%u x=%.4f y=%.4f roof_z=%.4f started=%d scale=%.2f",
                rd32(GVA(0x01B035B4u)),roof.part,lip,y,roof.z,!!fx,scale);
#endif
    return fx;
}

static inline void gta4_shelter_drips_stop(struct fold_drive_call *d, uint32_t fx) {
    if (fx) FD(STOP_PTFX,fx);
}

/* The object can still be a dummy at city_start. Call after the existing
 * fold_shelter_step, once per tick of an opted-in walk. Only the first live
 * sample may cast rays or start a loop. Release on the street thread. */
static struct {
    uint32_t owner, fx, last_lookup;
    int checked;
} shelter_drips;

/* Outside the footprint fold_shelter_step skips the pool check and
 * leaves a cached object. Revalidate only this slot at most 4 Hz. */
static inline int gta4_shelter_drips_live(uint32_t obj, uint32_t owner) {
    if (!obj || owner!=shelter_drips.owner) return 0;
    if (fold_shelter_seen.last_list!=-2) return 1;
    uint32_t now=rd32(GVA(0x01B035B4u));
    if (now-shelter_drips.last_lookup<250u) return 1;
    shelter_drips.last_lookup=now;
    return pass953_object(rd32(GVA(0x01FC2C60u)),owner)==obj;
}

static inline void gta4_shelter_drips_release(struct fold_drive_call *d) {
    gta4_shelter_drips_stop(d,shelter_drips.fx);
    memset(&shelter_drips,0,sizeof shelter_drips);
}

static inline void gta4_shelter_drips_step(struct fold_drive_call *d, int from_east) {
    uint32_t obj=fold_shelter_seen.object, owner=fold_shelter_seen.handle;
    if (shelter_drips.checked) {
        if (shelter_drips.fx && (!gta4_shelter_drips_wet() || !gta4_shelter_drips_live(obj,owner))) {
            gta4_shelter_drips_stop(d,shelter_drips.fx);
            shelter_drips.fx=0;
        }
        return;
    }
    if (!obj || d->failed) return;
    shelter_drips.checked=1;
    shelter_drips.owner=owner;
    shelter_drips.last_lookup=rd32(GVA(0x01B035B4u));
    if (pass953_object(rd32(GVA(0x01FC2C60u)),owner)!=obj || !fold_trip_readable(obj,0x24)) return;
    uint32_t m=rd32(obj+0x20);
    if (!m || !fold_trip_readable(m,0x40)) return;
    /* The two WPLs turn the shelter around. Use the actual origin and
     * the walker's side in world space. Skip oblique replacements. */
    float axis=fabsf(rdss(m+0x10));
    if (!(axis>=.9999f && axis<=1.001f)) return;
    shelter_drips.fx=gta4_shelter_drips_start(d,rdf32(m+0x30),rdf32(m+0x34),rdf32(m+0x38),from_east);
}
#endif
