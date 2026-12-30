#define GTA4_FOLD_ALPHA 1
#include "../../runtime/d3d9_bridge/fold8_alpha_track.h"
#include <cassert>
#include <cstdio>
#include <thread>

using namespace fold_alpha;
static void image() {
    Catalog c;
    int a, b;
    constexpr U dxt=0x31545844;
    uint8_t bytes[8]={};
    auto get=[&](U levels=2) {
        Output y;
        c.image(y,&a,4,4,dxt,levels);
        return y;
    };
    auto write=[&](U level,bool ok=true,bool normal=true,bool full=true,U cap=8) {
        c.lock(41,level,normal);
        c.copy(41,level,bytes,8,1,cap,full);
        assert(get().texel==256);
        c.unlock(41,&a,level,ok);
    };
    auto fresh=[&] {c.create(41,&a,4,4,dxt);};
    assert(get().texture==Unknown);
    fresh();
    write(1);
    assert(get().texture==Incomplete);
    write(0);
    const auto first=get();
    assert(first.done==3 && !first.texture && first.texel==255);
    assert(get(1).texel==256 && get(0).texel==256 && get(17).texel==256);
    c.invalidate(41);
    assert((get().texture&OtherWriter) && get().texel==256);
    fresh();
    bytes[4]=3;
    write(0);
    bytes[4]=0;
    write(1);
    assert(get().texel==0 && get().tg!=first.tg);
    c.lock(41,0,true);
    assert(get().texture&MultipleLocks);
    fresh();
    write(0,false);
    assert(get(1).texture&FailedUnlock);
    fresh();
    write(0,true,false);
    assert(get(1).texture&Nonstandard);
    fresh();
    write(0,true,true,false);
    assert(get(1).texture&Nonstandard);
    fresh();
    write(0,true,true,true,7);
    assert(get(1).texel==256);
    fresh();
    c.lock(41,0,true);
    c.copy(41,0,bytes,8,1,8,true);
    c.unlock(41,&b,0,true);
    assert(get(1).texel==256);
    fresh();write(0);
    c.create(42,&a,4,4,dxt);
    assert(get(1).texture==Unknown);
    fresh();write(0);
    c.retire(41);
    fresh();
    c.unlock(41,&a,0,true);
    assert(get(1).texel==256);
    fresh();write(0);
    c.clear();
    assert(get(1).texture==Unknown);
    for (U k: {16u,31u,32u,UINT32_MAX}) {
        fresh();write(k);assert(get(1).texel==256);
    }
}
static void geometry() {
    using fold_batch::Kind;
    Catalog db;
    auto &m=db.meshes;
    uint8_t verts[3*36]{},indices[]={0,0,1,0,2,0};
    for (int i=0;i<3;++i) verts[i*36+27]=255;
    auto get=[&] {
        Output y;
        db.geometry(y,verts,indices,36,24,3,1);
        return y;
    };
    auto vb=[&] {
        m.create(1,verts,Kind::Vertex,sizeof verts);
        m.lock(1,true);
        m.upload(1,verts,sizeof verts);
    };
    assert(get().mesh==3);
    m.create(2,indices,Kind::Index,sizeof indices);
    m.lock(2,true);
    m.upload(2,indices,sizeof indices);
    m.unlock(2,true);
    vb();
    assert(get().mesh==4);
    m.unlock(1,true);
    assert(get().mesh==0 && get().vertex==255);
    verts[27]=0; // the observed upload remains immutable
    assert(get().vertex==255);
    m.lock(1,false);
    assert(get().mesh==4 && get().vertex==256);
    vb(); m.unlock(1,false);
    assert(get().vertex==256);
    vb(); m.unlock(1,true);
    assert(get().vertex==0);
    m.retire(2);
    assert(get().mesh==2);
    indices[2]=3;
    m.create(2,indices,Kind::Index,sizeof indices);
    m.lock(2,true);m.upload(2,indices,sizeof indices);m.unlock(2,true);
    assert(get().mesh==16);
    m.lock(2,true);
    assert(get().mesh==8);
    db.clear();
    assert(get().mesh==3 && !get().retained);
}
int main() {
    image();
    geometry();
    Session s;
    s.update([](auto &){assert(false);});
    s.start(true);
    int tag;
    auto attach=[&]{for (U i=0;i<1000;++i) s.update([&](auto &d){d.create(1,&tag,1,1,21);});};
    std::thread a(attach),b(attach);
    a.join(); b.join();
    s.update([](auto &d){assert(d.textures.size()==1 && d.next==2000);});
    s.start(false);
    s.update([](auto &){assert(false);});
    s.start(true);
    s.update([](auto &d){assert(d.textures.empty() && d.reverse.empty());});
    puts("PASS: resource generations, checked mip and geometry coverage, rejection and reset");
}
