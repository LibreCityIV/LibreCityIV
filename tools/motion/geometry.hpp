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
}
