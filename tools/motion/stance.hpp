#pragma once
#include "exchange.hpp"
#include "walk.hpp"
#include <array>

namespace motion {
constexpr unsigned hz=120;
constexpr double upper=.313, fore=.353, glove=.063;
struct Body {
    std::array<Leg,2> legs;
    std::array<Arm,2> arms;
    Vec hips, collar, head;
    Vec chest() const { return mix(hips,collar,.84); }
};
inline double pulse(double elapsed, double peak) {
    const double u=std::max(0.,elapsed/peak);
    return u*std::exp(1-u);
}
inline double envelope(double time, double start, double up, double down, double end) {
    return smooth((time-start)/(up-start))*(1-smooth((time-down)/(end-down)));
}
inline double side_sign(int i) { return i==0 ? -1 : 1; }

inline Arm arm(Vec shoulder, Vec aim, Vec pole) {
    const Vec direction=aim-shoulder;
    const Vec fist=shoulder+direction*std::min(1.,(upper+fore-.007)/length(direction));
    return {shoulder,hinge(shoulder,fist,pole,upper,fore),fist};
}

// The same rigid landmarks drive both the headless checks and the renderer.
inline Body walking(double t, const std::array<Leg,2>& feet) {
    Body p{};
    p.legs=feet;
    p.hips=pelvis(t);
    const double stride=(t-.125)*2*pi/1.25, fade=1-smooth((t-.72)/.83);
    const double twist=.15*std::cos(stride)*fade;
    const Vec spine=unit({.05+.048*fade+.09*pulse(t-control_release,.088),
                          -.025*std::sin(stride)*fade,1});
    const Vec lateral=unit(cross(spine,yaw({1,0,0},twist)));
    p.collar=p.hips+spine*.49;
    p.head=p.collar+spine*.203+Vec{.045,0,0};
    for (int i=0;i<2;++i) {
        const double s=side_sign(i);
        const Vec a=p.collar+lateral*(s*.19);
        const double angle=-s*.39*std::cos(stride-.36)*fade+.075+.12*pulse(t-1.11,.13);
        p.arms[i]=arm(a,a+Vec{std::sin(angle),s*.095,-std::cos(angle)}*.639,
                      {-1,s*.22,-.1});
    }
    return p;
}
}
