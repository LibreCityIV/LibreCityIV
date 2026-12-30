#pragma once
/* Mac Visual, CE 1.2.0.59. Read-only samples on the street thread.
 * No script handle requests, model loads or promotion of dummies.
 * The optional glass check below is separate from the walking samples. */

struct fold_shelter_site {
    uint32_t model;
    float x,y,z,bay,probe_z;
};
static const struct fold_shelter_site fold_shelter_119={
    0xd52508a6u,130.8008f,895.4729f,13.711f,1.85f,15.10f /* bm_busstop7 */
};
static struct {
    struct fold_shelter_site site;
    uint32_t object, handle;
    int retried, last_list, last_ref, probed;
} fold_shelter_seen;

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
static int fold_shelter_touch(uint32_t object, int *reference) {
    *reference=-1;
    uint32_t h=fd_state.ped;
    if (!h || (h&0x80u)) return -1;
    uint32_t p=pass953_object(rd32(GVA(0x02246F1Cu)),h);
    if (!fold_trip_readable(p,0xab8) || (rd8(p+0x26c)&4)) return -1;
    *reference=rd32(p+0xab4)==object;
    return fold_shelter_contact(p,object);
}

/* CE 010F5910 rejects candidates before the narrow phase. Report the two
 * actual archetype masks so a rejected road query isn't taken for an opening. */
static void fold_shelter_filter(uint32_t obj, uint32_t ms) {
    if (!fold_trip_readable(obj,0x3c)) return;
    uint32_t body=rd32(obj+0x38);
    if (!fold_trip_readable(body,16) || rd32(body+12)!=obj) return;
    uint32_t a=rd32(body+4);
    if (!fold_trip_readable(a,0x18)) return;
    PASS953_LOG("shelter_filter ms=%u type=%08x accepts=%08x",
                ms,rd32(a+0x10),rd32(a+0x14));
}

static int fold_street_pool(uint32_t ms, uint32_t pool, int dummy, uint32_t watch) {
    const struct fold_shelter_site *site=&fold_shelter_seen.site;
    const uint32_t model=watch ? watch : site->model;
    if (!model || !fold_trip_readable(pool,16)) return 0;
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
        if (watch) {
            const float *ped=fd_state.pos;
            float dx=px-ped[0], dy=py-ped[1], dz=pz-ped[2];
            uint32_t key=(i<<8)|tag;
            if (dx*dx+dy*dy+dz*dz<32.f*32.f && pass953_object(pool,key)==obj)
                PASS953_LOG("street_prop ms=%u model=%08x index=%u dummy=%d handle=%u "
                            "x=%.5f y=%.5f z=%.5f",ms,watch,id,dummy,key,px,py,pz);
            continue;
        }
        float dx=px-site->x, dy=py-site->y, dz=pz-site->z;
        if (!(dx*dx+dy*dy+dz*dz<1.f)) continue;
        if (chosen) {
            PASS953_LOG("shelter_instance ms=%u state=ambiguous model=%08x",ms,model);
            return 1;
        }
        chosen=obj; handle=(i<<8)|tag; index=id; matrix=m;
        x=px; y=py; z=pz;
    }
    if (watch) return 1;
    if (!chosen || pass953_object(pool,handle)!=chosen) return 0;
    float side=matrix ? rdf32(matrix+0x10) : 0.f;
    int valid=matrix && isfinite(side) && fabsf(side)<=1.001f;
    if (!dummy) {
        fold_shelter_seen.object=chosen;
        fold_shelter_seen.handle=handle;
    }
    float yaw=matrix ? 0.f : rdf32(chosen+0x1c);
    int ref=-1, list=dummy ? -1 : fold_shelter_touch(chosen,&ref);
    PASS953_LOG("shelter_instance ms=%u state=%s model=%08x index=%u handle=%u "
                "x=%.5f y=%.5f z=%.5f matrix=%d m10=%.6f touch=%d simple=%d yaw_rad=%.6f",
                ms,dummy ? "dummy" : "found",model,index,handle,x,y,z,valid,valid ? side : 0.f,
                ref==1 ? 1 : list,!matrix && isfinite(yaw),
                isfinite(yaw) ? yaw : 0.f);
    if (!dummy) fold_shelter_filter(chosen,ms);
    return 1;
}

static int fold_shelter_pool(uint32_t ms, uint32_t pool, int dummy) {
    return fold_street_pool(ms,pool,dummy,0);
}

#ifdef GTA4_MAC_MODS
/* Only at the two ends of a walk with --watch-member. Looking up
 * the resource name alone cannot show where IV placed the prop. */
static void fold_street_watch(uint32_t ms) {
    const char *s=getenv("GTA4_MAC_WATCH_PROP");
    if (!s || strlen(s)!=8 || strspn(s,"0123456789abcdef")!=8) return;
    uint32_t model=(uint32_t)strtoul(s,NULL,16);
    if (!model) return;
    int objects=fold_street_pool(ms,rd32(GVA(0x01FC2C60u)),0,model);
    int dummies=fold_street_pool(ms,rd32(GVA(0x01FFD9ECu)),1,model);
    PASS953_LOG("street_scan ms=%u model=%08x objects=%d dummies=%d",ms,model,objects,dummies);
}
#endif

static void fold_shelter_observe_at(struct fold_drive_call *d, uint32_t ms,
                                    const struct fold_shelter_site *site) {
    /* Prefer a live CObject. CE 014E89A0 walks the second pool with the
     * same tag rule. Its CDummyObject key is local to that pool and must
     * never reach any object native, contact probe or throw. */
    fold_shelter_seen.site=*site;
    fold_shelter_seen.object=0;
    fold_shelter_seen.retried=0;
    fold_shelter_seen.probed=0;
    fold_shelter_seen.last_list=-2;
    if (d && !d->failed &&
        (fold_shelter_pool(ms,rd32(GVA(0x01FC2C60u)),0) ||
         fold_shelter_pool(ms,rd32(GVA(0x01FFD9ECu)),1))) return;
    PASS953_LOG("shelter_instance ms=%u state=unavailable model=%08x",ms,site->model);
}

static void fold_shelter_observe(struct fold_drive_call *d, uint32_t ms) {
    fold_shelter_observe_at(d,ms,&fold_shelter_119);
}

/* Optional between the two observations, just after shelter_walk. Sample
 * only around the footprint. A dummy may become physical during approach.
 * The collision list and the extra CE reference are separate evidence. */
static inline void fold_shelter_step(struct fold_drive_call *d, uint32_t ms) {
    const float *p=fd_state.pos;
    const struct fold_shelter_site *site=&fold_shelter_seen.site;
    if (!d || d->failed) return;
    if (!(fabsf(p[0]-site->x)<1.8f && fabsf(p[1]-site->y)<4.6f &&
          fabsf(p[2]-(site->z+1.f))<1.5f)) {
        fold_shelter_seen.last_list=-2;
        return;
    }
    uint32_t pool=rd32(GVA(0x01FC2C60u));
    if (!fold_shelter_seen.object && !fold_shelter_seen.retried) {
        fold_shelter_seen.retried=1;
        if (!fold_shelter_pool(ms,pool,0))
            PASS953_LOG("shelter_contact ms=%u state=unavailable",ms);
    }
    uint32_t obj=fold_shelter_seen.object;
    if (!obj) return;
    if (pass953_object(pool,fold_shelter_seen.handle)!=obj) {
        PASS953_LOG("shelter_contact ms=%u state=lost",ms);
        fold_shelter_seen.object=0;
        fold_shelter_seen.retried=1;
        return;
    }
    int ref, list=fold_shelter_touch(obj,&ref);
    if (list==fold_shelter_seen.last_list && ref==fold_shelter_seen.last_ref) return;
    fold_shelter_seen.last_list=list;
    fold_shelter_seen.last_ref=ref;
    PASS953_LOG("shelter_contact ms=%u handle=%u list=%d ref=%d x=%.4f y=%.4f z=%.4f",
                ms,fold_shelter_seen.handle,list,ref,p[0],p[1],p[2]);
}

#ifdef GTA4_MAC_VISUAL
/* CE 016579F2, 01657BDF. A hit supplies a collision child index. Use
 * the current fragment's child and skeleton to identify its IDE tag.
 * Keep the raw part even if the binding is absent or has changed. */
static int fold_shelter_tag(uint32_t body, unsigned part, int *group, int *bone,
                            uint32_t *fragment) {
    *group=*bone=-1;
    if (!fold_trip_readable(body,0x70) || !(rd8(body+10)&0x40)) return -1;
    uint32_t type=rd32(body+0x6c), shared=rd32(body+0x5c);
    if (shared) {
        if (!fold_trip_readable(shared,12) || (rd32(shared+8)&0x30000000)!=0x30000000)
            return -1;
        type=rd32(shared);
    }
    if (!fold_trip_readable(type,0x1f4) || part>=rd8(type+0x1f3)) return -1;
    uint32_t parts=rd32(type+0xd4);
    if (!fold_trip_readable(parts,4*(part+1))) return -1;
    uint32_t child=rd32(parts+4*part);
    if (!fold_trip_readable(child,16)) return -1;
    *group=rd8(child+12);
    *bone=(int16_t)rd16(child+14);
    if (*bone<0) return -1;
    uint32_t cache=rd32(body+0x64), skin=rd32(type+0x1dc);
    if (cache) {
        if (!fold_trip_readable(cache,0x164)) return -1;
        skin=rd32(cache+0x160);
    }
    if (!fold_trip_readable(skin,8)) return -1;
    uint32_t skel=rd32(skin+4);
    if (!fold_trip_readable(skel,0x16) || *bone>=rd16(skel+0x14)) return -1;
    uint32_t bones=rd32(skel), offset=0xe0u*(unsigned)*bone+0x16;
    if (!fold_trip_readable(bones,offset+2)) return -1;
    *fragment=type;
    return rd16(bones+offset);
}

/* WFT group parameters minDamageForce and damageHealth are distinct
 * from the remaining strength of an instance. */
static uint32_t fold_shelter_tune(uint32_t type, unsigned group) {
    if (!group || !fold_trip_readable(type,0x1f4) || group>=rd8(type+0x1f2)) return 0;
    uint32_t groups=rd32(type+0xd0);
    if (!fold_trip_readable(groups,4*(group+1))) return 0;
    uint32_t def=rd32(groups+4*group);
    return fold_trip_readable(def,0x11c) ? def+0x114 : 0;
}

/* CE 01657A23 picks the definition by group, then 01657A60 reads the
 * instance's remaining health if a cache exists. A hit can weaken a pane
 * without opening it. Only a new ray can check the opening. */
static void fold_shelter_strength(uint32_t body, uint32_t type, unsigned group,
                                 char *text, size_t size) {
    uint32_t tune=fold_shelter_tune(type,group);
    if (!tune) return;
    float gate=rdf32(tune), base=rdf32(tune+4);
    if (!isfinite(gate) || !isfinite(base)) return;
    /* A missing cache gives only the initial setting. Do not label
     * that value as a reading of current health. */
    uint32_t cache=rd32(body+0x64);
    if (!cache) {
        snprintf(text,size," gate=%.7g base_hp=%.7g",gate,base);
        return;
    }
    uint32_t values=rd32(cache+0x104);
    if (!fold_trip_readable(values,4*(group+1))) return;
    float hp=rdf32(values+4*group);
    if (isfinite(hp)) snprintf(text,size," gate=%.7g base_hp=%.7g hp=%.7g",gate,base,hp);
}

struct fold_shelter_hit {
    float x,y,z;
    unsigned part,material;
    uint32_t body;
};

/* Same CE call frame as survey_ray. Its road mask 6 rejects this body
 * and its result omits the body and part, both required here.
 * 1 = this shelter, 0 = miss, -2 = other body, -1 = no valid sample.
 * Only 1 supplies a result. Call after observing a live instance. */
static int fold_shelter_ray(struct fold_drive_call *d,
                            float x,float y,float z,float x2,float y2,float z2,
                            struct fold_shelter_hit *out) {
    uint32_t obj=fold_shelter_seen.object;
    if (!d || d->failed || !obj || !out ||
        !isfinite(x) || !isfinite(y) || !isfinite(z) ||
        !isfinite(x2) || !isfinite(y2) || !isfinite(z2) ||
        (x==x2 && y==y2 && z==z2)) return -1;
    uint32_t pool=rd32(GVA(0x01FC2C60u));
    if (pass953_object(pool,fold_shelter_seen.handle)!=obj ||
        !fold_trip_readable(obj,0x3c)) return -1;
    uint32_t body=rd32(obj+0x38);
    if (!fold_trip_readable(body,16) || rd32(body+12)!=obj) return -1;
    uint32_t arch=rd32(body+4);
    if (!fold_trip_readable(arch,0x18) || !(rd32(arch+16)&0x80) || !rd32(arch+20))
        return -1;
    uint32_t world=rd32(GVA(0x01C49C78u));
    if (!world) return -1;
    CPU *c=d->cpu;
    uint32_t line=(d->ctx-128u)&~15u, hit=line+32;
    const float ends[8]={x,y,z,0,x2,y2,z2,0};
    c->esp=line;
    c->ecx=hit;
    push32(c,0x0165DB4Du);
    L_00E57C10(c);
    if (c->esp!=line) goto failed;
    memcpy(GTA4_PTR(line),ends,sizeof ends);
    c->ecx=world;
    push32(c,0); push32(c,1); push32(c,7); push32(c,UINT32_MAX);
    push32(c,0x80); push32(c,0); push32(c,hit); push32(c,line);
    push32(c,0x013E458Fu);
    L_010C8880(c);
    if (c->esp!=line) goto failed;
    if (!c->eax) return 0;
    if (rd32(hit)!=body) return -2;
    float f=rdf32(hit+64), hx=rdf32(hit+16), hy=rdf32(hit+20), hz=rdf32(hit+24);
    if (!(f>=0 && f<=1 && fabsf(hx-(x+f*(x2-x)))<.03f &&
          fabsf(hy-(y+f*(y2-y)))<.03f && fabsf(hz-(z+f*(z2-z)))<.03f)) return -1;
    *out=(struct fold_shelter_hit){hx,hy,hz,rd16(hit+0x52),rd8(hit+72),body};
    return 1;
failed:
    d->failed=1;
    fold_drive_fail("shelter-stack");
    return -1;
}

/* CE phMaterialMgrGta 01682DD1 caches these names at load time.
 * Match the hit byte against live IDs, even with a reordered materials.dat.
 * Missing, default or ambiguous names leave the numeric observation alone. */
static void fold_shelter_materials(uint32_t ms) {
    uint32_t m=rd32(GVA(0x02248968u));
    if (!fold_trip_readable(m,0x6c) || rd32(m)!=GVA(0x0186E9C4u)) return;
    unsigned n=rd16(m+0x18), id[4];
    if (!n || n>256 || !fold_trip_readable(rd32(m+0x14),60*n)) return;
    for (unsigned i=0;i<4;i++) {
        id[i]=rd32(m+0x5c+4*i);
        if (!id[i] || id[i]>=n) return;
        for (unsigned j=0;j<i;j++) if (id[j]==id[i]) return;
    }
    PASS953_LOG("shelter_materials ms=%u weak=%u medium=%u strong=%u strong_shoot_thru=%u",
                ms,id[0],id[1],id[2],id[3]);
}

/* Once per observation, test the centre and two flanking positions.
 * Ending at the middle plane avoids hitting the far wall through an
 * open entrance. */
static inline void fold_shelter_glass(struct fold_drive_call *d, uint32_t ms) {
    if (!d || d->failed || !fold_shelter_seen.object || fold_shelter_seen.probed) return;
    fold_shelter_seen.probed=1;
    fold_shelter_materials(ms);
    uint32_t handle=fold_shelter_seen.handle;
    const struct fold_shelter_site *site=&fold_shelter_seen.site;
    for (int bay=-1;bay<=1;bay++) for (int east=0;east<=1;east++) {
        float x=site->x, y=site->y+bay*site->bay, z=site->probe_z;
        struct fold_shelter_hit hit;
        int result=fold_shelter_ray(d,x+(east ? 1.5f : -1.5f),y,z,x,y,z,&hit);
        if (result!=1) {
            PASS953_LOG("shelter_pane ms=%u handle=%u bay=%d east=%d state=%s",ms,handle,bay,east,
                        result==0 ? "miss" : result==-2 ? "other" : "unavailable");
            if (result==-1) return;
            continue;
        }
        int group, bone;
        char strength[96]="";
        uint32_t fragment=0;
        int tag=fold_shelter_tag(hit.body,hit.part,&group,&bone,&fragment);
        if (tag>0) fold_shelter_strength(hit.body,fragment,group,strength,sizeof strength);
        PASS953_LOG("shelter_pane ms=%u handle=%u bay=%d east=%d state=hit x=%.4f y=%.4f "
                    "z=%.4f mat=%u part=%u group=%d bone=%d tag=%d%s",
                    ms,handle,bay,east,hit.x,hit.y,hit.z,hit.material,hit.part,group,bone,tag,strength);
    }
}
#endif
