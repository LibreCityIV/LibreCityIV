#pragma once
#include <algorithm>
#include <bit>
#include <cstdint>
#include <cstring>

// Private differential only. VS448 uses POSITION0.xyz, c0..3, c60..63 and
// constant clip W=1. Never reject on Z, camera visibility or a previous view.
namespace fold_batch::span {
using U = uint32_t;
struct Transform {
    float world[4][4], light[4][4];
};
struct Result {
    U first = 0, count = 0, outside = 0, box = 0;
    bool valid = false;
};
struct Box {
    double lo[3]{1e6,1e6,1e6}, hi[3]{-1e6,-1e6,-1e6};
    void add(U j, double v) {
        lo[j] = std::min(lo[j], v);
        hi[j] = std::max(hi[j], v);
    }
};

inline bool bounded(float x) {
    // Reject even with fast-math. All products below stay in FP32 range.
#if __cplusplus >= 202002L
    return (std::bit_cast<U>(x) & 0x7fffffffu) <= std::bit_cast<U>(1e6f);
#else
    // The pinned DXVK is built as C++17.
    U bits, limit;
    constexpr float maxValue = 1e6f;
    std::memcpy(&bits,&x,sizeof bits);
    std::memcpy(&limit,&maxValue,sizeof limit);
    return (bits & 0x7fffffffu) <= limit;
#endif
}

struct Projection {
    double a[2][4]{}, magnitude[2][4]{};
    bool init(const Transform &m) {
        for (U j=0; j<4; ++j) for (U k=0; k<4; ++k)
            if (!bounded(m.world[j][k]) || !bounded(m.light[j][k])) return false;
        for (U i=0; i<2; ++i) for (U j=0; j<4; ++j) {
            double b = j==3 ? m.light[3][i] : 0.;
            a[i][j] = b;
            magnitude[i][j] = b < 0 ? -b : b;
            for (U k=0; k<3; ++k) {
                double x = double(m.world[j][k]) * m.light[k][i];
                a[i][j] += x;
                magnitude[i][j] += x < 0 ? -x : x;
            }
        }
        return true;
    }
    U mask(const Box &box) const {
        U sides = 0;
        for (U i=0; i<2; ++i) {
            double low = a[i][3], high = low, mag = magnitude[i][3];
            for (U j=0; j<3; ++j) {
                double x = a[i][j] * box.lo[j], y = a[i][j] * box.hi[j];
                low += std::min(x,y);
                high += std::max(x,y);
                mag += magnitude[i][j] * std::max(-box.lo[j],box.hi[j]);
            }
            // Sum absolute path products before cancellation. Two affine
            // FP32 chains, including FMA and separate steps, then 16 pixels
            // of guard at 2048 for viewport offsets and edge precision.
            double edge = 1.0 + 16./1024. + 64.*0x1p-23*mag + 1e-6;
            if (low > edge) sides |= 1u << (2*i);
            if (high < -edge) sides |= 2u << (2*i);
        }
        return sides;
    }
};

// Both byte ranges have been validated by PackSources. This deliberately
// scans in the isolated replay only. A timing path would cache local boxes
// per immutable VB+IB generation. Retain every hole in the middle.
inline Result measure(const Transform &m, const uint8_t *xyz, U vertices,
                      const uint8_t *indices, U triangles) {
    Projection p;
    if (!xyz || !indices || !vertices || vertices > 65536 || !triangles ||
        triangles > UINT32_MAX/6 || !p.init(m)) return {};
    constexpr U group = 32;
    Box all;
    U first = triangles, end = 0, outside = 0;
    for (U t=0; t<triangles; t+=group) {
        Box local;
        U stop = std::min(t+group,triangles);
        for (U i=t*6; i<stop*6; i+=2) {
            U index = indices[i] | U(indices[i+1]) << 8;
            if (index >= vertices) return {};
            float pos[3];
            std::memcpy(pos, xyz + index*12, sizeof pos);
            for (U j=0; j<3; ++j) {
                if (!bounded(pos[j])) return {};
                local.add(j,pos[j]);
            }
        }
        for (U j=0; j<3; ++j) {
            all.add(j,local.lo[j]);
            all.add(j,local.hi[j]);
        }
        if (p.mask(local)) outside += stop-t;
        else {
            first = std::min(first,t);
            end = stop;
        }
    }
    if (!end) first = 0;
    U box = p.mask(all);
    if (box && end) return {};
    return {first,end-first,outside,box,true};
}
} // namespace fold_batch::span
