#define GTA4_FOLD_ALPHA 1
#include "../../runtime/d3d9_bridge/fold8_alpha_track.h"
#include <cassert>
#include <cstdio>
#include <thread>
#include <vector>
#include <set>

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
static void transfers() {
    Catalog a;
    int x,y,z;
    constexpr U dxt=0x31545844;
    auto create=[&](U va,void *p,U pool,U w=4,U levels=2,U fmt=0x31545844) {
        a.create(va,p,w,4,fmt);
        a.describe(va,p,pool,levels);
    };
    auto start=[&] {
        a.clear();
        create(1,&x,2);create(2,&y,0);create(3,&z,0);
    };
    auto upload=[&](U n,bool clear=true) {
        uint8_t bytes[8]{};
        if (!clear) bytes[4]=3;
        a.lock(1,n,true);
        a.copy(1,n,bytes,8,1,8,true);
        a.unlock(1,&x,n,true);
    };
    auto read=[&](int *p=nullptr) {
        Output v;
        a.image(v,p?p:&y,4,4,dxt,2);
        return v;
    };
    auto first=[&] { return a.begin(1,2,&x,&y); };
    auto prepare=[&] { start(); upload(0); upload(1); };
    prepare();
    auto q=first();
    assert(q.dst==2 && (read().texture&Updating) && read().texel==256);
    a.finish(q,true);
    assert(!read().texture && read().texel==255 && read().source &&
           read().sourceSeen==3 && read().sourceDone==3 && read().moves==1);
    // No new dirty region. Even native success must not propagate prior data.
    a.finish(a.begin(1,3,&x,&z),true);
    assert(read(&z).texture&SourcePartial);
    assert(read().texel==255);
    prepare();a.finish(first(),true);
    upload(0,false);upload(1);
    a.finish(a.begin(1,3,&x,&z),true);
    assert(read(&z).texel==0 && read().texel==255);
    a.finish(first(),true);
    assert(read().texture&OtherWriter);
    prepare();q=first();a.finish(q,false);
    assert(read().texture&CopyFailed);
    prepare();q=first();a.invalidate(2);a.finish(q,true);
    assert(read().texture&Overlap);
    prepare();q=first();upload(0);a.finish(q,true);
    assert(read().texture&Overlap);
    // The first UpdateTexture can consume the *next* complete upload and
    // clear its dirty box before the second call. D3D_OK need not copy.
    for (U j=0;j<4;++j) {
        prepare();
        q=j==0 ? a.begin(1,4,&x,nullptr) : first();
        upload(0);upload(1);
        if (j==1) a.finish(q,true);
        if (j==2) { create(2,&y,0);a.finish(q,true); }
        a.finish(a.begin(1,3,&x,&z),true);
        if (j==3) a.finish(q,true);
        assert(read(&z).texture && read(&z).texel==256);
    }
    prepare();q=first();create(1,&x,2);a.finish(q,true);
    assert(read().texture&Overlap);
    prepare();q=first();create(2,&y,0);a.finish(q,true);
    assert(read().texture==Incomplete);
    prepare();q=first();a.begin(1,2,&x,&y);a.finish(q,true);
    assert(read().texture&Overlap);
    prepare();a.invalidate(1);a.finish(first(),true);
    assert(read().texture&SourcePartial);
    prepare();a.retire(1);a.finish(first(),true);
    assert(read().texture&NoSource);
    for (U j=0;j<2;++j) {
        start();upload(j);a.finish(first(),true);
        assert(read().texture&SourcePartial);
    }
    for (U i=0;i<5;++i) {
        prepare();
        if (i==0) create(2,&y,0,2);
        if (i==1) create(2,&y,0,4,1);
        if (i==2) create(2,&y,2);
        if (i==3) create(2,&y,0,4,2,21);
        a.finish(a.begin(1,2,i==4?&z:&x,&y),true);
        assert(read().texture&WrongShape);
    }
}

static void compact() {
    // Every confirmed prefix is a lower bound on the indexed minimum.
    using K=fold_batch::Kind;
    uint32_t rnd=1;
    auto rand8=[&] {rnd=rnd*1664525u+1013904223u;return uint8_t(rnd>>24);};
    for (U stride : {36u,52u}) {
        for (U j=1;j<=256;++j) {
            uint8_t v[52*256+3],i[64*6+5];
            const U size=j*stride+j%4;
            for (U k=0;k<size;++k) v[k]=rand8();
            for (U k=0;k<64*3;++k) {
                i[k*2]=rand8()%j;i[k*2+1]=0;
            }
            Prefix vb{K::Vertex,size,1},ib{K::Index,64*6+5,2};
            assert(vb.summarize(v) && ib.summarize(i));
            assert(vb.size<=size/20 && ib.size<=sizeof(i)/3);
            for (U t=1;t<=64;++t) {
                const auto ref=indexed(v,size,i,sizeof i,stride,24,j,t);
                const auto res=vb.minimum(ib,stride,24,j,t);
                assert(res<=ref && ref<=255);
                if (res==255) assert(ref==255);
                assert(vb.minimum(ib,stride,25,j,t)==256);
                assert(vb.minimum(ib,stride,24,j+1,t)==256);
            }
            assert(vb.minimum(ib,stride,24,j,65)==256);
            assert(vb.minimum(ib,stride,24,j,0)==256);
            assert(vb.minimum(ib,stride,24,0,1)==256);
            i[1]=0xff;
            assert(ib.summarize(i));
            assert(vb.minimum(ib,stride,24,j,64)==256);
        }
    }
}

static void references() {
    using K=fold_batch::Kind;
    Columns c;
    int a,b;
    constexpr U count=65536, n=(count+2)/3;
    std::vector<uint8_t> v(count*36,0), i(n*6+5,255);
    for (U j=0;j<count;++j) {
        i[2*j]=uint8_t(j);
        i[2*j+1]=uint8_t(j>>8);
    }
    auto upload=[&](U id,void *p,K k,const auto &buf) {
        c.create(id,p,k,U(buf.size())); c.lock(id,true);
        c.upload(id,buf.data(),U(buf.size())); c.unlock(id,true);
    };
    upload(1,&a,K::Vertex,v);
    upload(2,&b,K::Index,i);
    assert(!c.references(&a,&b,36,count,n).distinct);
    c.positions=true;
    upload(2,&b,K::Index,i);
    const auto full=c.references(&a,&b,36,count,n);
    assert(full.extent==count && full.distinct==count && full.vg==1 && full.ig==3);
    assert(c.references(&a,&b,36,3,1).distinct==3);
    assert(!c.references(&a,&b,36,2,1).distinct);
    assert(!c.references(&a,&b,36,count,n+1).distinct);
    assert(!c.references(&a,&b,36,count+1,n).distinct);
    assert(!c.references(&a,&b,36,count,0).distinct);
    assert(!c.references(&a,&b,0,count,1).distinct);
    assert(!c.references(&a,&b,52,count,1).distinct);
    assert(!c.references(&b,&a,36,count,1).distinct);
    // Unused index data, holes, repeated triangles and unaligned source.
    uint32_t rnd=1;
    for (U t=0;t<4096;++t) {
        rnd=rnd*1664525u+1013904223u;
        i[1+2*t]=uint8_t(rnd>>24); i[2+2*t]=uint8_t((rnd>>16)&3);
    }
    c.create(2,&b,K::Index,8192); c.lock(2,true);
    c.upload(2,i.data()+1,8192);
    assert(!c.references(&a,&b,36,count,1).distinct);
    c.unlock(2,true);
    std::set<U> distinct;
    for (U t=0;t<4096/3;++t) {
        for (U k=0;k<6;k+=2) distinct.insert(U(i[t*6+k+1])|(U(i[t*6+k+2])<<8));
        auto r=c.references(&a,&b,36,1024,t+1);
        assert(r.distinct==distinct.size() && r.extent==*distinct.rbegin()+1 && r.ig!=full.ig);
    }
    c.lock(2,true);
    assert(!c.references(&a,&b,36,count,1).distinct);
    c.upload(2,i.data()+1,8192); c.unlock(2,true);
    assert(!c.references(&a,&b,36,count,1).distinct);
    c.retire(1); c.retire(2);
    assert(!c.references(&a,&b,36,count,1).vg && !c.sourceBytes());
}

int main() {
    references();
    transfers();
    compact();
    image();
    geometry();
    Session s;
    s.start(false,true);
    assert(!s.measurePositions());
    s.start(true,true);
    assert(s.measurePositions());
    s.update([](auto &d){assert(d.meshes.positions);});
    s.start(false);
    assert(!s.measurePositions());
    s.update([](auto &){assert(false);});
    s.start(true);
    s.update([](auto &d){assert(!d.meshes.positions);});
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
