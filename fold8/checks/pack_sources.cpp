#include "../../runtime/d3d9_bridge/fold8_pack_sources.h"
#include <cassert>
#include <cstdio>
#include <random>
using namespace fold_batch;
using U = uint32_t;
int main() {
    PackSources<> src;
    int a, b;
    uint8_t ib[]{0,0,1,0,2,0,0,0,2,0,3,0,255,255,0,0,1,0,0};
    uint8_t vb[4*36+4];
    for (U i=0;i<sizeof(vb);++i) vb[i] = uint8_t(i*123);
    const auto init = [&] {
        src.create(1,&a,Kind::Vertex,sizeof(vb));
        src.lock(1,true);
        src.upload(1,vb,sizeof(vb));
        src.unlock(1,true);
        src.create(2,&b,Kind::Index,sizeof(ib));
        src.lock(2,true);
        src.upload(2,ib,sizeof(ib));
        assert(!src.resolve(&a,&b,3,1).bytes);
        src.unlock(2,true);
    };
    init();
    assert(src.held()==54 && src.peak==54 && !src.refused);
    auto first = src.resolve(&a,&b,4,2);
    assert(first.bytes && first.vertices==4 && first.generation);
    for (U i=0;i<4;++i) assert(!std::memcmp(first.bytes.get()+i*12,vb+i*36,12));
    assert(src.resolve(&a,&b,3,1).bytes);
    assert(!src.resolve(&b,&a,4,2).bytes && !src.resolve(&a,nullptr,4,2).bytes);
    assert(!src.resolve(&a,&b,0,1).bytes && !src.resolve(&a,&b,4,0).bytes);
    assert(!src.resolve(&a,&b,3,2).bytes && !src.resolve(&a,&b,5,2).bytes);
    assert(!src.resolve(&a,&b,4,3).bytes && !src.resolve(&a,&b,4,UINT32_MAX).bytes);
    src.fresh(1);
    assert(!src.resolve(&a,&b,4,2).bytes && src.held()==6);
    init();
    assert(src.resolve(&a,&b,4,2).generation!=first.generation);
    for (U n : {1u,2u}) {
        src.lock(n,true);
        assert(!src.resolve(&a,&b,4,2).bytes);
        src.upload(n,n==1?vb:ib,n==1?sizeof(vb):sizeof(ib));
        src.unlock(n,true);
        assert(!src.resolve(&a,&b,4,2).bytes);
        init();
    }
    for (U k=0;k<8;++k) {
        src.create(1,&a,Kind::Vertex,sizeof(vb));
        if (k!=0) src.lock(1,k!=1);
        if (k==2) src.lock(1,true);
        if (k==3) src.upload(1,vb,sizeof(vb));
        if (k!=4) src.upload(1,k==5?nullptr:vb,sizeof(vb)-(k==6));
        src.unlock(1,k!=7);
        assert(!src.resolve(&a,&b,4,2).bytes && src.held()==6);
    }
    init();
    src.create(3,&a,Kind::Vertex,sizeof(vb));
    assert(!src.held() && !src.resolve(&a,&b,4,2).bytes);
    PackSources<47> tiny;
    tiny.create(1,&a,Kind::Vertex,sizeof(vb));
    tiny.lock(1,true); tiny.upload(1,vb,sizeof(vb)); tiny.unlock(1,true);
    assert(!tiny.held() && tiny.refused==1);
    std::vector<uint8_t> large(65537*36,255);
    init();
    src.create(1,&a,Kind::Vertex,U(large.size()));
    src.lock(1,true); src.upload(1,large.data(),U(large.size())); src.unlock(1,true);
    assert(src.resolve(&a,&b,65536,3).bytes);
    assert(!src.resolve(&a,&b,65535,3).bytes && !src.resolve(&a,&b,65537,3).bytes);
    assert(src.held()==65536*12+6);
    src.invalidate();
    assert(!src.held() && !std::memcmp(first.bytes.get(),vb,12));

    std::mt19937 rng(20261230);
    for (U t=0;t<2000;++t) {
        const U verts=1+rng()%300, tris=1+rng()%200;
        std::vector<uint8_t> vs(verts*36+rng()%36+1), is(tris*6+rng()%6+1);
        for (auto &x:vs) x=uint8_t(rng());
        for (U i=0;i<tris*3;++i) {
            U index=rng()%verts;
            is[i*2+1]=uint8_t(index); is[i*2+2]=uint8_t(index>>8);
        }
        auto put = [&](U id,int *p,Kind k,const std::vector<uint8_t> &v) {
            src.create(id,p,k,U(v.size()-1));
            src.lock(id,true); src.upload(id,v.data()+1,U(v.size()-1)); src.unlock(id,true);
        };
        put(1,&a,Kind::Vertex,vs); put(2,&b,Kind::Index,is);
        const U n=1+rng()%tris; U high=0;
        for (U i=0;i<n*3;++i) high=std::max(high,U(is[2*i+1])+256u*is[2*i+2]);
        auto s=src.resolve(&a,&b,high+1,n);
        assert(s.bytes && !src.resolve(&a,&b,high,n).bytes);
        for (U i=0;i<=high;++i) assert(!std::memcmp(s.bytes.get()+12*i,vs.data()+1+36*i,12));
    }
    std::puts("PASS: packed XYZ, index bounds, versions, allocation cap and 2000 unaligned prefixes");
}
