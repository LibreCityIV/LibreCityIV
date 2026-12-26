#pragma once

// Metres, seconds, right-handed, Z up. Private to the offline motion tests.
#include <algorithm>
#include <cmath>

namespace motion {
constexpr double pi = 3.14159265358979323846;

struct Vec {
    double x = 0, y = 0, z = 0;
    Vec operator+(Vec r) const { return {x+r.x, y+r.y, z+r.z}; }
    Vec operator-(Vec r) const { return {x-r.x, y-r.y, z-r.z}; }
    Vec operator*(double k) const { return {x*k, y*k, z*k}; }
    Vec xy() const { return {x, y, 0}; }
    bool finite() const { return std::isfinite(x) && std::isfinite(y) && std::isfinite(z); }
};
inline double dot(Vec a, Vec b) { return a.x*b.x + a.y*b.y + a.z*b.z; }
inline double length(Vec a) { return std::sqrt(dot(a,a)); }
inline Vec cross(Vec a, Vec b) {
    return {a.y*b.z - a.z*b.y, a.z*b.x - a.x*b.z, a.x*b.y - a.y*b.x};
}
inline Vec unit(Vec a) { return a * (1 / length(a)); } // caller verifies nonzero length
inline Vec yaw(Vec p, double a) {
    const double s = std::sin(a), c = std::cos(a);
    return {p.x*c - p.y*s, p.x*s + p.y*c, p.z};
}

struct Rotation {
    Vec v;
    double w = 1;

    bool normalize() {
        const double n = std::sqrt(dot(v,v) + w*w);
        if (!std::isfinite(n) || std::abs(n-1) > 1e-4) return false;
        v = v*(1/n);
        w /= n;
        return true;
    }
    Vec rotate(Vec p) const {
        const Vec a = cross(v,p);
        return p + (a*w + cross(v,a))*2;
    }
    Vec inverse(Vec p) const { return Rotation{v*(-1),w}.rotate(p); }
};

struct Frame {
    Vec origin;
    Rotation rotation;
    Vec local(Vec p) const { return rotation.inverse(p-origin); }
    Vec world(Vec p) const { return origin + rotation.rotate(p); }
};

inline double smooth(double u) {
    u = std::clamp(u,0.,1.);
    return u*u*(3-2*u);
}
inline Vec mix(Vec a, Vec b, double u) { return a+(b-a)*u; }

// Transport the original bend plane instead of using a fixed world "forward".
// Keep the base joint and both lengths. Reduce the correction if the requested end
// would require a sudden change in flexion. Never stretch or move the root.
inline double solve_joint(Vec base, Vec mid_joint, Vec end, Vec delta, Vec& joint) {
    joint = mid_joint;
    const Vec axis = end - base;
    const double d = length(axis);
    if (d < 1e-5) return 0;
    const Vec u = axis*(1/d);
    const Vec k = mid_joint - base;
    const Vec pole = k - u*dot(k,u);
    if (length(pole) < 1e-5) return 0;
    const double a = length(k), b = length(mid_joint-end);
    const double flex = std::acos(std::clamp((d*d-a*a-b*b)/(2*a*b), -1., 1.));
    const auto reach2 = [a,b](double angle) {
        return a*a + b*b + 2*a*b*std::cos(angle);
    };
    constexpr double max_bend_change = 8*pi/180;
    const double far2 = reach2(std::max(.5*flex, flex-max_bend_change));
    const double near2 = reach2(std::min(.5*(pi+flex), flex+max_bend_change));
    // Intersect the actual correction segment with the reachable annulus.
    // The projected length may go down and back up between the endpoints.
    const double q = dot(delta,delta), p = dot(axis,delta);
    double t = 1;
    if (q < 1e-24) return 1;
    const double r = dot(axis,axis);
    const double closest = std::clamp(-p/q, 0., 1.);
    const Vec mid = axis + delta*closest;
    if (dot(mid,mid) < near2) {
        const double root = std::sqrt(std::max(0., p*p - q*(r-near2)));
        t = (r-near2)/(-p+root);
    } else if (dot(axis+delta,axis+delta) > far2) {
        const double root = std::sqrt(std::max(0., p*p + q*(far2-r)));
        t = p > 0 ? (far2-r)/(root+p) : (root-p)/q;
    }
    t = std::clamp(t, 0., 1.);
    const Vec target = axis + delta*t;
    const double distance = length(target);
    if (distance < 1e-5) return 0;
    const Vec v = target*(1/distance);
    if (dot(u,v) < -.9999) return 0;
    const Vec c = cross(u,v);
    const Vec transported = pole + cross(c,pole) + cross(c,cross(c,pole))*(1/(1+dot(u,v)));
    const double x = (distance*distance+a*a-b*b)/(2*distance);
    const double h = std::sqrt(std::max(0., a*a-x*x));
    joint = base + v*x + unit(transported)*h;
    return t;
}

// Only for authored fixtures. Invalid dimensions deliberately fail the
// finite/length checks in the scene tests, rather than stretching a limb.
inline Vec hinge(Vec base, Vec end, Vec pole, double a, double b) {
    const Vec d=end-base;
    const double r=length(d), along=(r*r+a*a-b*b)/(2*r);
    const Vec axis=d*(1/r);
    return base+axis*along+unit(pole-axis*dot(pole,axis))*std::sqrt(a*a-along*along);
}
}
