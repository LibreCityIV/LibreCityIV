#pragma once
/* Mac Visual, CE 1.2.0.59. Two read-only samples on the street thread.
 * No script handle requests, model loads, promotion of dummies or rays. */

static struct { uint32_t object, handle; } fold_shelter_seen;

/* CE 014B4EF0. -1 means unavailable, including disabled recording.
 * A zero is only a miss in this sample. Never follow contact pointers. */
static int fold_shelter_contact(uint32_t p, uint32_t object) {
    unsigned n=rd8(p+0x150);
    if (!(rd8(p+0x118)&16) || n>6) return -1;
    for (unsigned i=0;i<n;++i)
        if (rd32(p+0x154+4*i)==object) return 1;
    return 0;
}

/* On-foot branch of IS_CHAR_TOUCHING_OBJECT (015393C0). */
static int fold_shelter_touch(uint32_t object) {
    uint32_t h=fd_state.ped;
    if (!h || (h&0x80u)) return -1;
    uint32_t p=pass953_object(rd32(GVA(0x02246F1Cu)),h);
    if (!fold_trip_readable(p,0xab8) || (rd8(p+0x26c)&4)) return -1;
    return rd32(p+0xab4)==object ? 1 : fold_shelter_contact(p,object);
}

static int fold_shelter_pool(uint32_t ms, uint32_t pool, int dummy) {
    const uint32_t model=0xd52508a6u; /* bm_busstop7 */
    if (!fold_trip_readable(pool,16)) return 0;
    uint32_t base=rd32(pool), tags=rd32(pool+4), n=rd32(pool+8), step=rd32(pool+12);
    if (!base || !n || n>65536 || step<0x30 || !fold_trip_readable(tags,n) ||
        (uint64_t)n*step>UINT32_MAX-base || !fold_trip_readable(base,n*step)) return 0;
    uint32_t chosen=0, handle=0, index=0, matrix=0;
    uint32_t page=0, size=0;
    float x=0,y=0,z=0;
    for (uint32_t i=0;i<n;++i) {
        uint32_t tag=rd8(tags+i), obj=base+i*step;
        if ((tag&0x80) || (rd32(obj+0x28)&0x3c0)!=(dummy ? 0x140 : 0x100)) continue;
        if (dummy && rd32(obj)!=GVA(0x0183F554u)) continue;
        uint32_t id=rd16(obj+0x2e);
        if (id>=0x8000) continue;
        /* GET_OBJECT_MODEL, 013947F0. */
        uint32_t info=rd32(GVA(0x01C25CD8u)+4*id);
        if (!info || info>UINT32_MAX-0x40) continue;
        /* mem_query also scans neighbouring pages. Reuse its readable
         * range for adjacent model infos during this one walk. */
        if (info<page || size<0x40 || info-page>size-0x40) {
            int prot;
            if (gta4_mem_query(info,&page,&size,&prot)!=1 || !(prot&GTA4_PROT_READ) ||
                info<page || size<0x40 || info-page>size-0x40) {
                size=0;
                continue;
            }
        }
        if (rd32(info+0x3c)!=model) continue;
        uint32_t m=rd32(obj+0x20);
        if (m && !fold_trip_readable(m,0x40)) continue;
        uint32_t pos=m ? m+0x30 : obj+0x10;
        float px=rdf32(pos), py=rdf32(pos+4), pz=rdf32(pos+8);
        float dx=px-130.8008f, dy=py-895.4729f, dz=pz-13.711f;
        if (!(dx*dx+dy*dy+dz*dz<1.f)) continue;
        if (chosen) {
            PASS953_LOG("shelter_instance ms=%u state=ambiguous model=%08x",ms,model);
            return 1;
        }
        chosen=obj; handle=(i<<8)|tag; index=id; matrix=m;
        x=px; y=py; z=pz;
    }
    if (!chosen || pass953_object(pool,handle)!=chosen) return 0;
    float side=matrix ? rdf32(matrix+0x10) : 0.f;
    int valid=matrix && isfinite(side) && fabsf(side)<=1.001f;
    if (!dummy) {
        fold_shelter_seen.object=chosen;
        fold_shelter_seen.handle=handle;
    }
    float yaw=matrix ? 0.f : rdf32(chosen+0x1c);
    PASS953_LOG("shelter_instance ms=%u state=%s model=%08x index=%u handle=%u "
                "x=%.5f y=%.5f z=%.5f matrix=%d m10=%.6f touch=%d simple=%d yaw_rad=%.6f",
                ms,dummy ? "dummy" : "found",model,index,handle,x,y,z,valid,valid ? side : 0.f,
                dummy ? -1 : fold_shelter_touch(chosen),!matrix && isfinite(yaw),
                isfinite(yaw) ? yaw : 0.f);
    return 1;
}

static void fold_shelter_observe(struct fold_drive_call *d, uint32_t ms) {
    /* Prefer a live CObject. CE 014E89A0 walks the second pool with the
     * same tag rule. Its CDummyObject key is local to that pool and must
     * never reach any object native, contact probe or throw. */
    fold_shelter_seen.object=0;
    if (d && !d->failed &&
        (fold_shelter_pool(ms,rd32(GVA(0x01FC2C60u)),0) ||
         fold_shelter_pool(ms,rd32(GVA(0x01FFD9ECu)),1))) return;
    PASS953_LOG("shelter_instance ms=%u state=unavailable model=d52508a6",ms);
}
