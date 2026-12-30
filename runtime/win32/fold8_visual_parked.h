#pragma once
/* Only for the Mac street visit. IV owns the choice of door, engine
 * start, gear, steering, braking, animations and camera throughout. */
static struct parked_route {
    float car[3];
    uint32_t since, sample, release, key_release, station;
    int step, button, block;
} parked;

/* Keyboard X in IV for Windows is a separate command from the
 * controller's X (headlights). Same DIK as SDL_SCANCODE_X. */
enum { PARKED_RADIO_KEY=0x2d };

static void parked_release_pad(void) {
    if (!city.play && city.began) {
        city_input(0,0,0);
        if (parked.release) gta4_input_inject_pad_button(0,parked.button,0);
        if (parked.key_release) gta4_input_inject_key(PARKED_RADIO_KEY,0);
        if (parked.block) gta4_input_inject_pad_button(0,5,0);
        gta4_input_inject_pad_axis(0,5,0);
        gta4_input_inject_pad_axis(0,4,0);
    }
    parked=(struct parked_route){0};
}

static void parked_press(uint32_t ms,int button,uint32_t duration) {
    parked.button=button ^ !!gta4_input_get_effective_swap();
    parked.release=ms+duration;
    gta4_input_inject_pad_button(0,parked.button,1);
    ++city.commands;
}

static int parked_visit(struct fold_drive_call *d,uint32_t ms,uint32_t t,int foot) {
    struct fold_drive_state *s=&fd_state;
    int driver=fold_drive_out(d,FD_GET_DRIVER_OF_CAR,s->car)==s->ped;
    int seated=driver && FD(IS_CHAR_SITTING_IN_CAR,s->ped,s->car) &&
               FD(IS_CHAR_IN_CAR,s->ped,s->car);
    int wheels=!!FD(IS_VEHICLE_ON_ALL_WHEELS,s->car);
    if (d->failed) return 0;
    float gap=fold_drive_distance(s->pos,parked.car);
    if (!parked.sample || ms-parked.sample>=100) {
        PASS953_LOG("parked_car ms=%u x=%.3f y=%.3f z=%.3f speed=%.3f driver=%d seated=%d wheels=%d",
                    ms,parked.car[0],parked.car[1],parked.car[2],s->speed,driver,seated,wheels);
        parked.sample=ms;
    }
    if (city.play) return 1;

    /* Cabin take only. Observe the actual radio selection and track text,
     * never write the station, game options or shared mixer. */
    if (parked.block==3 && parked.step>=1 && parked.step<=10) {
        if (parked.key_release && (int32_t)(ms-parked.key_release)>=0) {
            gta4_input_inject_key(PARKED_RADIO_KEY,0);
            parked.key_release=0;
            PASS953_LOG("parked_key ms=%u x=0",ms);
        }
        uint32_t station=fold_drive_native(d,0x0135BC30,NULL,0); /* 4E493AAF */
        uint32_t track=fold_drive_native(d,0x0135BBC0,NULL,0);   /* 18246AC8 */
        if (d->failed) return 0;
        /* Try the PC radio-off key on the same station edge as the pad
         * experiment. The resulting station is an observation, not a given. */
        if (parked.step==1 && !seated) parked.station=station;
        if (parked.step==3 && seated && station!=parked.station && parked.station!=UINT32_MAX) {
            gta4_input_inject_key(PARKED_RADIO_KEY,1);
            parked.station=UINT32_MAX;
            parked.key_release=ms+1650;
            ++city.commands;
            PASS953_LOG("parked_key ms=%u x=1",ms);
        }
        PASS953_LOG("parked_radio ms=%u station=%u track=%08x seated=%d",ms,station,track,seated);
    }

    /* A recording uses the ordinary pad, never a warp, velocity setter,
     * AI drive task or an override of a human-controlled visit. */
    if (parked.release && (int32_t)(ms-parked.release)>=0) {
        gta4_input_inject_pad_button(0,parked.button,0);
        parked.release=0;
    }
    const uint32_t elapsed=ms-parked.since;
    const char *event=NULL;
    /* The short visit leaves at the first stop. The optional block drive
     * stays seated, holds RB, waits for cross traffic and drives on. */
    int leg=parked.step;
    if (leg>=4 && !parked.block) leg+=5;
    if (leg>=2 && leg<=9 && (!seated || foot)) return 0;
    switch (leg) {
    case 0:
        if (t<850) break;
        if (!foot || driver || s->speed>.4f || t>9000) return 0;
        if (gap>3.9f) {city_input(-.14f,-1,1); break;}
        city_input(0,0,0);
        parked_press(ms,3,120);
        event="enter"; break;
    case 1:
        if (elapsed>10000) return 0;
        if (!seated || foot || !wheels || s->speed>.4f) break;
        event="seated"; break;
    case 2:
        if (elapsed<650 || !wheels || !FD(IS_PLAYER_CONTROL_ON,s->id)) break;
        gta4_input_inject_pad_axis(0,5,.80f);
        ++city.commands;
        event="gas"; break;
    case 3:
        if (elapsed<2800 && s->speed<8.f) break;
        gta4_input_inject_pad_axis(0,5,0);
        gta4_input_inject_pad_axis(0,4,.85f);
        ++city.commands;
        event="brake"; break;
    case 4:
        if (elapsed>4500) return 0;
        if (s->speed>.32f || !wheels) break;
        gta4_input_inject_pad_button(0,5,1);
        gta4_input_inject_pad_axis(0,4,0);
        ++city.commands;
        event="wait"; break;
    case 5:
    case 6:
        if (!wheels || s->speed>.6f) return 0;
        if (elapsed<(leg==5 ? 500u : 1850u)) break;
        /* Standard X hold, once each way. Never write vehicle lights. */
        if (parked.block>=2) parked_press(ms,2,900);
        event=leg==5 ? "first" : "second"; break;
    case 7:
        if (!wheels || s->speed>.6f) return 0;
        if (t<19200 || elapsed<1350 || !FD(IS_PLAYER_CONTROL_ON,s->id)) break;
        gta4_input_inject_pad_button(0,5,0);
        gta4_input_inject_pad_axis(0,5,.89f);
        ++city.commands;
        event="resume"; break;
    case 8:
        if (elapsed<6250 && s->speed<16.f && parked.car[1]<123.f) break;
        gta4_input_inject_pad_axis(0,5,0);
        gta4_input_inject_pad_axis(0,4,.85f);
        ++city.commands;
        event="slow"; break;
    case 9:
        if (elapsed>4500) return 0;
        if (s->speed>.32f || !wheels) break;
        gta4_input_inject_pad_axis(0,4,0);
        parked_press(ms,3,120);
        event="leave"; break;
    case 10:
        if (elapsed>5500) return 0;
        if (!foot || driver) break;
        event="out"; break;
    }
    if (event) {
        PASS953_LOG("parked_trip ms=%u event=%s foot=%d driver=%d seated=%d wheels=%d speed=%.3f gap=%.3f",
                    ms,event,foot,driver,seated,wheels,s->speed,gap);
        parked.step++;
        parked.since=ms;
    }
    return !d->failed;
}
