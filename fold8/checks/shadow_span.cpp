// Host-only checks for the private shadow differential. No game data.
#define GTA4_FOLD_SPAN_PROOF 1
#include "../../runtime/d3d9_bridge/fold8_shadow_span.h"
#include "../../runtime/d3d9_bridge/fold8_pack_sources.h"
#include <cassert>
#include <cmath>
#include <cstdio>
#include <random>

using namespace fold_batch;
using namespace fold_batch::span;
struct Point { float v[3]; };
static_assert(sizeof(Point)==12 && std::endian::native==std::endian::little);
static Point map(Point p, const float m[4][4], bool fma) {
    Point out{};
    for (U j=0;j<3;++j) {
        float y = p.v[1]*m[1][j];
        float x = fma ? std::fma(p.v[0],m[0][j],y) : p.v[0]*m[0][j]+y;
        float z = fma ? std::fma(p.v[2],m[2][j],x) : p.v[2]*m[2][j]+x;
        out.v[j] = z + m[3][j];
    }
    return out;
}
static U sides(Point p, const Transform &m, bool fma) {
    Point q = map(map(p,m.world,fma),m.light,fma);
    U mask=0;
    for (U j=0;j<2;++j) {
        float v=q.v[j];
        if (v>1.001f) mask |= 1u<<(2*j);
        if (v< -1.001f) mask |= 2u<<(2*j);
    }
    return mask;
}
int main() {
    Transform unit{};
    for (U k=0;k<4;++k) unit.world[k][k] = unit.light[k][k] = 1;
    auto run=[](const Transform &m, const auto &p, const auto &i) {
        return measure(m,reinterpret_cast<const uint8_t*>(p.data()),U(p.size()),
                       reinterpret_cast<const uint8_t*>(i.data()),U(i.size()/3));
    };
    std::vector<Point> p{{-2,0,0},{0,0,0},{2,0,0}};
    std::vector<uint16_t> i(96*3+3,0);
    std::fill(i.begin()+96,i.begin()+192,1);
    std::fill(i.begin()+192,i.end(),2);
    auto r=run(unit,p,i);
    assert(r.valid && r.first==32 && r.count==32 && !r.box && r.outside==65);
    std::fill(i.begin()+96,i.begin()+192,0);
    r=run(unit,p,i);
    assert(r.valid && !r.count && !r.box && r.outside==97);
    // Opposite clip sides do not rule out a triangle spanning the viewport.
    i[191]=2;
    r=run(unit,p,i);
    assert(r.valid && r.first==32 && r.count==32);
    i.back()=3;
    assert(!run(unit,p,i).valid);
    i.assign(3,0);
    assert(run(unit,p,i).box==2);
    p[0]={1.015625f,0,-1e6f};
    assert(run(unit,p,i).count==1); // pixel margin, no rejection on Z
    p[0]={0,-2,-1e6f};
    assert(run(unit,p,i).box==8);
    Transform cancel=unit;
    cancel.world[3][1]=900000;
    cancel.light[3][1]=-900000;
    assert(run(cancel,p,i).count==1); // cancellation inflates the allowance
    cancel.light[2][1]=std::bit_cast<float>(0x7fc00001u);
    assert(!run(cancel,p,i).valid);
    p[0].v[1]=std::bit_cast<float>(0x7f800000u);
    assert(!run(unit,p,i).valid);
    assert(!measure(unit,nullptr,0,nullptr,1).valid);
    assert(!measure(unit,(const uint8_t*)p.data(),3,(const uint8_t*)i.data(),UINT32_MAX).valid);

    int vb,ib;
    PackSources<256> source;
    uint8_t xyz[3*36]{};
    uint16_t indices[]{0,2,1,1,5,0,17}; // trailing bytes aren't a triangle
    auto data=[&](U id,void *handle,Kind kind,void *ptr,U size) {
        source.create(id,handle,kind,size);
        source.lock(id,true);
        source.upload(id,ptr,size);
        assert(!source.resolve(&vb,&ib,3,1).bytes);
        source.unlock(id,true);
    };
    data(1,&vb,Kind::Vertex,xyz,sizeof xyz);
    data(2,&ib,Kind::Index,indices,sizeof indices);
    auto snap=source.resolve(&vb,&ib,3,1);
    assert(snap.indices && snap.bytes && source.held()==36+16);
    assert(!std::memcmp(snap.indices.get(),indices,6));
    assert(!source.resolve(&vb,&ib,3,2).indices);
    source.lock(2,true);
    assert(!source.resolve(&vb,&ib,3,1).indices);
    source.invalidate();
    assert(!std::memcmp(snap.indices.get(),indices,6) && source.held()==0);
    data(1,&vb,Kind::Vertex,xyz,sizeof xyz);
    data(2,&ib,Kind::Index,indices,sizeof indices);
    source.retire(1);
    assert(!source.resolve(&vb,&ib,3,1).indices);
    std::vector<uint8_t> large(192);
    data(1,&vb,Kind::Vertex,xyz,sizeof xyz);
    data(2,&ib,Kind::Index,large.data(),U(large.size()));
    assert(source.refused==1 && !source.resolve(&vb,&ib,3,1).indices);

    std::mt19937 rng(17011);
    std::uniform_real_distribution<float> f(-1,1);
    U removed=0, shorter=0, tested=0;
    for (U n=0;n<8192;++n) {
        Transform m{};
        for (auto &row:m.world) for (auto &x:row) x=f(rng);
        for (auto &row:m.light) for (auto &x:row) x=f(rng);
        for (U j=0;j<3;++j) m.light[3][j]*=5;
        p.resize(60);
        for (U k=0;k<p.size();++k) for (float &v:p[k].v) v=f(rng)/8 + float(k/12)-2;
        U tris=1+rng()%160;
        i.resize(tris*3);
        for (U k=0;k<i.size();++k) i[k]=uint16_t((k/96)*12+rng()%12);
        r=run(m,p,i);
        assert(r.valid && r.first+r.count<=tris && r.outside<=tris && r.outside>=tris-r.count);
        removed+=!r.count;
        shorter+=r.count && r.count<tris;
        for (U k=0;k<tris;++k) if (k<r.first || k>=r.first+r.count) {
            for (bool useFma:{false,true}) {
                U mask=15;
                for (U v=0;v<3;++v) mask &= sides(p[i[3*k+v]],m,useFma);
                assert(mask);
            }
            ++tested;
        }
    }
    assert(removed && shorter && tested);
    std::printf("synthetic 8192 draws, %u skipped, %u trimmed, %u omitted triangles checked twice\n",
                removed,shorter,tested);
}
