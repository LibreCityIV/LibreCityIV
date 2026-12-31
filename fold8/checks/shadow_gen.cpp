// selector, first-use cache and generation tracker with synthetic storage only
#define FOLD_BOX_GEN_DRIVER 1
#define main box_fixture_main
#include "shadow_box.cpp"
#undef main

static void complete(Generation& g, U size=144, bool flush=true) {
    g.begin(0,0,0,0,size,false,false,true);
    g.written();
    g.unlock(1,0,size,size);
    if (flush) g.flush(0,0,size,size,false,true);
}
struct TrialFixture : Fixture {
    Audit observed{};
    TrialFixture() {
        boxAudit=&observed;
        complete(ib.fold8Gen,ib.Size);
        complete(vb.fold8Gen,vb.Size);
    }
    void rewrite(U which) {
        if (which&1) {
            ib.upload(indices,sizeof indices);
            complete(ib.fold8Gen,ib.Size);
        }
        if (which&2) {
            vb.upload(vertices,sizeof vertices);
            complete(vb.fold8Gen,vb.Size);
        }
    }
    void reset() { observed={}; cts={}; }
    void expect(U i,U v) {
        assert(!removes() && observed.miss[i][v].n==1 && observed.denied[i][v].n==1);
        assert(observed.valid(cts));
    }
};

int main() {
    // All unsupported writes invalidate before touching the cached prefix.
    auto reject=[](auto disturb, Why why){
        Generation g;
        complete(g);
        g.cache.count=91;
        disturb(g);
        assert(g.state==why && !g.cache.count);
        complete(g);
        assert(g.state==why && g.cache.phase==Cache::Rejected);
    };
    reject([](auto& g){g.begin(0,0,0,0,144,false,false,true);},Why::Failed);
    reject([](auto& g){g.begin(0,1,0,0,144,false,false,true);},Why::Flags);
    reject([](auto& g){g.begin(0,0,1,0,144,false,false,true);},Why::Range);
    reject([](auto& g){g.begin(0,0,0,108,144,false,false,true);},Why::Range);
    reject([](auto& g){g.begin(0,0,0,0,144,true,false,true);},Why::Dynamic);
    reject([](auto& g){g.begin(0,0,0,0,144,false,true,true);},Why::Readback);
    reject([](auto& g){g.begin(0,0,0,0,144,false,false,false);},Why::Map);
    reject([](auto& g){g.stop(Why::Readback);},Why::Readback);
    reject([](auto& g){
        g.begin(0,0,0,144,144,false,false,true);g.written();
        g.begin(1,0,0,0,144,false,false,true);g.written();g.unlock(2,0,144,144);g.unlock(1,0,144,144);
    },Why::Nested);
    reject([](auto& g){
        g.begin(0,0,0,144,144,false,false,true);g.written();
        g.flush(1,0,144,144,false,true);g.unlock(1,0,0,144);
    },Why::Dirty);
    reject([](auto& g){complete(g,144,false);g.flush(0,0,108,144,false,true);},Why::Dirty);
    reject([](auto& g){complete(g,144,false);g.flush(0,0,144,144,true,true);},Why::Dirty);

    for (U mask=1;mask<4;++mask) {
        TrialFixture f;
        assert(f.removes() && f.observed.prior.outside==1 && f.observed.valid(f.cts));
        f.reset();
        f.rewrite(mask);
        assert(f.removes() && f.observed.gain[mask].is(1,1) && f.observed.removed[mask].is(1,1));
        assert(f.cts.scanned==6*(mask&1)+108*(mask>>1) && !f.observed.prior.ready);
        assert(f.observed.valid(f.cts));
        ++f.observed.removed[mask].t;
        assert(!f.observed.valid(f.cts));
        f.reset();
        f.rewrite(mask);
        f.m_fold8Queries=1;
        assert(!f.removes() && !f.cts.layout && f.observed.valid(f.cts));
        f.m_fold8Queries=0;
        f.fold8R32=true; assert(!f.removes()); f.fold8R32=false;
        f.vb.pending=true; assert(!f.removes()); f.vb.pending=false;
        f.vb.gpu=true; assert(!f.removes()); f.vb.gpu=false;
        f.vb.locked=true; assert(!f.removes()); f.vb.locked=false;
        assert(f.removes() && f.observed.valid(f.cts));
    }
    // A logical upload can be shorter than its physical buffer. Never
    // scan the rounded tail. When the prefix changes after another full
    // flush, include every newly referenced element in the fresh proof.
    TrialFixture tail;
    U poison=0x7fc00000;
    std::memcpy(&tail.vertices[3][0],&poison,4);
    tail.indices[5]=65535;
    tail.rewrite(3);
    assert(tail.removes() && tail.cts.scanned==114 && tail.observed.valid(tail.cts));
    tail.NumVertices=4;tail.reset();
    assert(!tail.removes() && tail.observed.denied[0][U(Why::Prefix)].n==1);
    tail.rewrite(2);tail.reset();
    assert(!tail.removes() && tail.observed.denied[0][U(Why::Numeric)].n==1);
    TrialFixture shorter;
    shorter.NumVertices=4;
    assert(!shorter.removes());
    shorter.NumVertices=3;shorter.rewrite(3);shorter.reset();
    assert(shorter.removes() && shorter.observed.valid(shorter.cts));
    shorter.PrimitiveCount=2;shorter.indexCount=6;shorter.rewrite(1);shorter.reset();
    assert(!shorter.removes() && shorter.observed.denied[U(Why::Maximum)][0].n==1);

    TrialFixture v;
    assert(v.removes());
    v.vertices[0][0]=0.f;
    v.rewrite(2); v.reset();
    assert(!v.removes() && v.cts.ready==1 && v.observed.gain[2].is(1,1) && v.observed.valid(v.cts));
    TrialFixture i;
    assert(i.removes());
    i.indices[2]=3;
    i.rewrite(1);i.reset();
    assert(!i.removes() && i.observed.denied[U(Why::Maximum)][0].is(1,1) && i.observed.valid(i.cts));
    TrialFixture p;
    assert(p.removes()); p.NumVertices=4;p.reset();
    p.expect(0,U(Why::Prefix));
    TrialFixture q;
    q.ib.data=nullptr;q.expect(U(Why::Null),U(Why::Untested));
    TrialFixture w;
    w.ib.Size=5;w.expect(U(Why::Size),U(Why::Untested));
    TrialFixture x;
    U nan=0x7fc00000;std::memcpy(&x.vertices[1][1],&nan,4);
    x.expect(0,U(Why::Numeric));
    TrialFixture m;
    std::memcpy(&m.c.fConsts[60][0],&nan,4);
    m.expect(0,U(Why::Matrix));
    TrialFixture y;
    assert(y.removes()); y.reset(); y.vb.fold8Box.begin();
    complete(y.vb.fold8Gen,y.vb.Size,false);
    y.expect(0,U(Why::Pending));
    TrialFixture cap;
    cap.cts.scanned=16<<20;
    assert(!cap.removes() && cap.cts.capped && !cap.observed.valid(cap.cts));
    TrialFixture corrupt;
    assert(corrupt.removes());corrupt.reset();
    corrupt.vb.fold8Gen.cache.low[0]=0;
    assert(!corrupt.removes() && corrupt.observed.mismatch && !corrupt.observed.valid(corrupt.cts));

    // Re-run the stock v1 path in parallel across changes of both buffers.
    TrialFixture a;
    Fixture stock;
    std::mt19937 rng(9562);
    U newly=0;
    for (U j=0;j<32768;++j) {
        U key=rng()%16;
        if (key<4) {
            if (key&1) a.indices[2]=stock.indices[2]=uint16_t(rng()%4);
            if (key&2) a.vertices[0][0]=stock.vertices[0][0]=float(int(rng()%9)-4);
            a.rewrite(key);
            if (key&1) stock.ib.upload(stock.indices,sizeof stock.indices);
            if (key&2) stock.vb.upload(stock.vertices,sizeof stock.vertices);
        }
        if (!(j%128)) {a.reset();stock.cts={};}
        a.NumVertices=stock.NumVertices=3+rng()%2;
        a.c.fConsts[3][0]=stock.c.fConsts[3][0]=float(int(rng()%9)-4);
        bool original=stock.removes(), actual=a.removes();
        auto& ref=a.observed.prior;
        stock.cts.program=stock.cts.layout=stock.cts.sentEmpty=0;
        assert(!std::memcmp(&stock.cts,&ref,sizeof(Counts)) && a.observed.valid(a.cts));
        assert(!original || actual);
        if (actual) {
            ++newly;
            Fixture oracle;
            std::memcpy(oracle.vertices,a.vertices,sizeof a.vertices);
            std::memcpy(oracle.indices,a.indices,sizeof a.indices);
            oracle.NumVertices=a.NumVertices; oracle.c=a.c;
            assert(oracle.removes());
        }
    }
    assert(newly>100);
    std::printf("PASS box generations 32768 calls, %u certified removals, generation=%zu audit=%zu\n",
                newly,sizeof(Generation),sizeof(Audit));
}
