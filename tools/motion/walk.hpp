#pragma once
#include "plant.hpp"

// A staged decelerating step, in the coordinates of the support plane.
// Contact labels are authored independently of the visible correction.
namespace motion {
constexpr double landing = .75;
constexpr double roll_end = .875;
constexpr double control_release = .875;
constexpr double walk_duration = 2.4;

struct Shoe {
    Vec heel;
    double pitch, twist;
    unsigned contact;

    Vec local(double x, double z) const {
        return heel+yaw({x*std::cos(pitch)-z*std::sin(pitch),0,
                         x*std::sin(pitch)+z*std::cos(pitch)},twist);
    }
    Vec toe() const { return local(.2,0); }
    Vec ankle() const { return local(.06,.08); }
};

inline Shoe roll(Vec base, double twist, double pitch, unsigned contact) {
    Shoe p = {base,pitch,twist,contact};
    if (pitch < 0) p.heel = base + (base+yaw({.2,0,0},twist)-p.toe());
    return p;
}

inline Shoe swing(Vec from, Vec to, double twist, double u, double lift) {
    const double a = smooth(u);
    const double pitch = -.52-.18*std::pow(std::sin(pi*u),2)*(1-a)+.74*smooth((u-.17)/.74);
    Vec base = from+(to-from)*a;
    base.z += lift*std::pow(std::sin(pi*u),2);
    return roll(base,twist,pitch,air);
}

inline Shoe shoe(double t, int side, double slip) {
    if (side==0) { // Near foot. Introduce translation only after the wet contact.
        Vec from{-1.34,-.105,0}, to{-.06,-.105,0};
        if (t <= .25) return roll(from,-.058,-.52*smooth((t-.05)/.2),t<=.05?both:ball);
        if (t < landing) return swing(from,to,-.058,(t-.25)/.50,.086);
        to.x += slip*smooth((t-landing)/.65);
        return roll(to,-.058,.22*(1-smooth((t-landing)/(roll_end-landing))),t<roll_end?heel:both);
    }
    Vec from{-.70,.105,0}, to{.025,.105,0};
    if (t < .125) return swing({-1.96,.105,0},from,.063,(t+.375)/.5,.086);
    if (t < .25) return roll(from,.063,.22*(1-smooth((t-.125)/.125)),heel);
    if (t < .60) return roll(from,.063,0,both);
    if (t <= .85) return roll(from,.063,-.52*smooth((t-.60)/.25),ball);
    if (t < 1.30) return swing(from,to,.063,(t-.85)/.45,.052);
    return roll(to,.063,.22*(1-smooth((t-1.30)/.125)),t<1.425?heel:both);
}

// Analytic root travel shared by both variants. A half-cosine velocity
// ramp goes to zero, with a small visual weight shift after control release.
inline Vec pelvis(double t) {
    constexpr double v=1.024, start=.75, stop=1.45;
    const double u=std::clamp((t-start)/(stop-start),0.,1.);
    const double x=-1.108+v*(std::min(t,start)+(stop-start)*.5*(u+std::sin(pi*u)/pi));
    const double stride=2*pi*(t-.125)/1.25;
    const double settle=smooth((t-.84)/.7);
    const double weight=.032*std::sin(stride)*(1-settle);
    const double height=.963-.015*std::cos(2*stride)*(1-settle)
                         +.019*smooth((t-1.08)/.54)-.012*std::exp(-std::pow((t-.93)/.135,2));
    return {x,weight,height};
}

constexpr double thigh=.46, shin=.45;
inline Leg authored_leg(double t, int side, const Shoe& p) {
    const double s=side ? 1 : -1;
    const Vec hip=pelvis(t)+Vec{.033*s*std::cos((t-.125)*2*pi/1.25)*(1-smooth((t-.75)/.72)),
                                .094*s, .004*s*std::sin((t-.125)*2*pi/1.25)*(1-smooth((t-.75)/.72))};
    const Vec knee=hinge(hip,p.ankle(),{1,.081*s,0},thigh,shin);
    return {hip,knee,p.ankle(),p.heel,p.toe()};
}
}
