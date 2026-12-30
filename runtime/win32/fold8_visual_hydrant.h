#pragma once
/* Private Mac, Broker. Only the car and driver belong to this take.
 * Stream the actual curb object in IV or Various Fixes. Its contact,
 * detached pieces, water, avoidance and loss of balance all belong to IV. */
static const struct fold_shelter_site broker_hydrant={
    0x57f336cau,934.64178f,-562.13879f,13.04f,0.f,13.49f /* bm_ny_fire_h */
};
enum { FD_HYDRANT_ACTIVE=0x01562330 }; /* 47A77D2E IS_EXPLOSION_IN_SPHERE */
static struct hydrant_take {
    int ready, touched, after, end, source;
    unsigned samples, unknown, single, vehicle_hits;
} hydrant;

static int hydrant_live(void) {
    uint32_t obj=fold_shelter_seen.object;
    return obj && fold_sign_object(fold_shelter_seen.handle)==obj &&
           fold_trip_readable(obj,0x3c) && rd16(obj+0x2e)==1031;
}

static void hydrant_probe(struct fold_drive_call *d,uint32_t ms,const char *event) {
    const struct fold_shelter_site *p=&broker_hydrant;
    struct fold_shelter_hit hit={0};
    /* Across the original barrel. An unavailable object or a different
     * body in front is inconclusive, including after a visible impact. */
    int ray=hydrant_live() ? fold_shelter_ray(d,p->x,p->y-.55f,p->probe_z,
                                              p->x,p->y+.55f,p->probe_z,&hit) : -1;
    PASS953_LOG("hydrant_probe ms=%u event=%s ray=%d part=%u mat=%u",ms,event,ray,hit.part,hit.material);
    fold_shelter_parts(ms,event);
}

static int hydrant_scene(struct fold_drive_call *d,uint32_t ms) {
    struct fold_drive_state *s=&fd_state;
    const struct fold_shelter_site *p=&broker_hydrant;
    if (!duel.model) {
        const uint32_t handlers[]={FD_CREATE_CHAR_INSIDE_CAR,FD_GET_CAR_MODEL,FD_FORCE_CAR_LIGHTS,
            FD_SET_CAR_FORWARD_SPEED,FD_TASK_CAR_TEMP_ACTION,FD_HYDRANT_ACTIVE};
        for (unsigned i=0;i<sizeof(handlers)/sizeof(handlers[0]);++i)
            if (!gta4_dispatch_lookup(handlers[i])) {fold_drive_fail("hydrant-handler");return 0;}
        duel.model=0xDA0E92D1u;
        FD(REQUEST_MODEL,duel.model);
        return 0;
    }
    if (!s->car) {
        if (!FD(HAS_MODEL_LOADED,duel.model) || !FD(HAS_MODEL_LOADED,s->model)) return 0;
        /* Aim just inside the easy miss. A straight heading of 270
         * grazed the kerb early, leaving the car 1.37 m off target.
         * Set only the start pose. The two lanes stay 2.10 m apart. */
        float gap=duel.across ? 2.90f : .80f;
        float v[]={p->x-11.934f,p->y-gap-1.254f,0};
        struct fold_survey_site floor;
        if (!survey_ray(d,v[0],v[1],15.f,v[0],v[1],11.f,&floor) ||
            !(fabsf(floor.z-p->z)<1.f) || !fold_drive_vacant(d,v[0],v[1],floor.z,2.85f,2.25f)) {
            fold_drive_fail("hydrant-lane");return 0;
        }
        v[2]=floor.z;
        if (!street_driver(d,v,276.f)) return 0;
        PASS953_LOG("hydrant_site ms=%u x=%.3f y=%.3f z=%.3f mat=%u gap=%.2f heading=276",ms,
                    v[0],v[1],v[2],floor.material,gap);
        return 0;
    }
    if (!street_driver_valid(d)) {fold_drive_fail("hydrant-driver");return 0;}
    if (!city.began)
        return !FD(IS_CAR_WAITING_FOR_WORLD_COLLISION,s->car) && FD(IS_VEHICLE_ON_ALL_WHEELS,s->car);

    uint32_t t=ms-city.began;
    if (!hydrant.ready && t>=1500) {
        fold_shelter_observe_at(d,ms,p);
        if (!hydrant_live()) {fold_drive_fail("hydrant-missing");return 0;}
        hydrant_probe(d,ms,"before");
        hydrant.ready=1;
        hydrant.source=-1;
    }
    /* DIR_WATER_HYDRANT in IV. Distinguish an active source from the
     * first visible spray. This says nothing about a particular ped. */
    if (hydrant.ready && !hydrant.end) {
        int active=!!FD(HYDRANT_ACTIVE,10,FD_F(p->x),FD_F(p->y),FD_F(p->z),FD_F(1.f));
        if (d->failed) return 0;
        if (hydrant.source!=active || t>=13400)
            PASS953_LOG("hydrant_source ms=%u active=%d",ms,active);
        hydrant.source=active;
    }
    if (!rain_take.driving && t>=3200) {
        if (!hydrant_live()) {fold_drive_fail("hydrant-replaced");return 0;}
        FD(SET_CAR_FORWARD_SPEED,s->car,FD_F(7.f));
        FD(TASK_CAR_TEMP_ACTION,rain_take.driver,s->car,9,1800);
        rain_take.driving=1;
        PASS953_LOG("hydrant_drive ms=%u",ms);
    }
    if (rain_take.driving && !hydrant.touched && t<7000 && hydrant_live() &&
        fold_trip_readable(pass953.vehicle,0x16c) &&
        fold_shelter_contact(pass953.vehicle,fold_shelter_seen.object)==1) {
        hydrant.touched=1;
        PASS953_LOG("hydrant_touch ms=%u handle=%u",ms,fold_shelter_seen.handle);
        hydrant_probe(d,ms,"contact");
    }
    if (!hydrant.after && t>=6100) {
        hydrant_probe(d,ms,"after");
        hydrant.after=1;
    }
    if (!hydrant.end && t>=13400) {
        hydrant_probe(d,ms,"late");
        hydrant.end=1;
    }
    if (city.task || city.play) {
        /* A driver can stay nearby after the hit. Record whether either
         * body actually lists the other during the approach. */
        uint32_t ped=duel_object(s->ped),car=pass953.vehicle;
        if (ped && car) {
            int on_ped=fold_trip_readable(ped,0x16c) ? fold_shelter_contact(ped,car) : -1;
            int on_car=fold_trip_readable(car,0x16c) ? fold_shelter_contact(car,ped) : -1;
            hydrant.vehicle_hits+=(on_ped==1 || on_car==1);
            hydrant.unknown+=(on_ped<0 && on_car<0);
            hydrant.single+=((on_ped<0)!=(on_car<0));
        } else ++hydrant.unknown;
        ++hydrant.samples;
    }
    if (!city.previous || ms-city.previous>=100) {
        uint32_t out=d->ctx+96;
        FD(GET_CAR_COORDINATES,s->car,out,out+4,out+8);
        float x=rdf32(out), y=rdf32(out+4), z=rdf32(out+8);
        float speed=fold_drive_scalar(d,FD_GET_CAR_SPEED);
        float heading=fold_drive_scalar(d,FD_GET_CAR_HEADING);
        int fall=!!FD(IS_PED_RAGDOLL,s->ped), rise=!!FD(IS_CHAR_GETTING_UP,s->ped);
        PASS953_LOG("hydrant_car ms=%u x=%.3f y=%.3f z=%.3f speed=%.3f heading=%.2f fall=%d rise=%d "
                    "checked=%u unknown=%u single=%u body_hits=%u",ms,x,y,z,speed,heading,fall,rise,
                    hydrant.samples,hydrant.unknown,hydrant.single,hydrant.vehicle_hits);
        if (!city.play && !city.task && t>=7200) {
            /* The rectangular area query can reject the entire kerb.
             * Allow an ordinary approach to a car stopped to the side.
             * Leave actual obstruction and balance to IV. */
            int parked=hypotf(x-p->x,y-p->y)<=4.f;
            if (parked && !(speed<.1f && fabsf(x-p->x)>2.7f)) return !d->failed;
            FD(TASK_GO_STRAIGHT_TO_COORD,s->ped,FD_F(p->x+.1f),FD_F(p->y+1.1f),FD_F(p->z+1.f),2,15000);
            city.task=1;
            ++city.commands;
            PASS953_LOG("hydrant_walk ms=%u parked=%d",ms,parked);
        }
    }
    return !d->failed;
}
