// Compile as C++20 and run in an empty temporary directory.
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <string>

constexpr int D3D_OK=0, S_FALSE=1, D3DQUERYTYPE_OCCLUSION=9, D3DISSUE_BEGIN=2, D3DISSUE_END=1;
enum Fault { Good, Missing, Desc, Create, Null, Begin, End, Data, Stale };
static Fault fault;
static int live=0, issued=0, reads=0;
struct D3DSURFACE_DESC { uint32_t Width,Height,Format,MultiSampleType; };
struct IDirect3DSurface9 {
    D3DSURFACE_DESC d;
    int GetDesc(D3DSURFACE_DESC *out) { *out=d;return fault==Desc?-1:0; }
    void Release() { --live; }
};
struct IDirect3DQuery9 {
    Fault mode=fault;
    unsigned polls=0;
    uint32_t samples=0;
    bool begun=false, ended=false;
    int Issue(unsigned op) {
        if (op==D3DISSUE_BEGIN) {
            assert(!begun && !ended);
            if (mode==Begin) return -1;
            begun=true; ++issued;
            return 0;
        }
        assert(op==D3DISSUE_END && begun && !ended);
        ended=true;
        return mode==End?-1:0;
    }
    int GetData(void *out,unsigned size,unsigned flags) {
        assert(ended && size==4 && !flags);
        ++reads;
        if (mode==Data) return -1;
        if (mode==Stale || polls++==0) return S_FALSE;
        *static_cast<uint32_t *>(out)=samples;
        return 0;
    }
    void Release() { assert(!begun || ended);--live;delete this; }
};
struct IDirect3DDevice9 {
    IDirect3DSurface9 a{{2040,1540,35,0}},b{{2040,1540,111,0}};
    uint32_t samples=0;
    int GetRenderTarget(unsigned slot,IDirect3DSurface9 **out) {
        assert(slot==0 || slot==3);
        if (fault==Missing) return -1;
        *out=slot?&b:&a;++live;
        return 0;
    }
    int CreateQuery(int type,IDirect3DQuery9 **out) {
        assert(type==D3DQUERYTYPE_OCCLUSION);
        if (fault==Create) return -1;
        if (fault!=Null) { *out=new IDirect3DQuery9; (*out)->samples=samples; ++live; }
        return 0;
    }
};
#include "../../runtime/d3d9_bridge/fold8_alpha_samples.h"

int main() {
    fold_alpha::Samples s;
    IDirect3DDevice9 d;
    auto draw=[&](uint32_t n,Fault f=Good,uint32_t hr=0) {
        fault=f;
        unsigned calls=0;
        auto result=s.draw(&d,17,n,[&]{++calls;return hr;});
        assert(result==hr && calls==1);
    };
    draw(1);
    const char *path="alpha-samples.csv";
    assert(s.start(path));
    draw(2,Missing);draw(3,Desc);
    d.b.d.MultiSampleType=2;draw(4);d.b.d.MultiSampleType=0;
    d.a.d.Format=114;draw(5);d.a.d.Format=35;
    draw(6,Create);draw(7,Null);draw(8,Begin);
    assert(!issued && !live);
    draw(9,End);draw(10,Good,0x8876086cu);
    assert(issued==2 && !live);
    draw(11,Data);draw(12,Stale);draw(13);
    d.samples=777;draw(14);
    s.poll();
    assert(live==3 && reads==4);
    s.poll();
    assert(live==1 && reads==7);
    for (int i=2;i<16;++i) s.poll();
    assert(!live && reads==21);
    draw(15);
    s.poll(true);
    assert(!live && reads==21);
    for (unsigned i=16;i<=2064;++i) draw(i);
    assert(live==2048);
    s.close();
    assert(!live && !s.start(path));
    draw(2065);
    assert(!live);
    std::ifstream in(path);
    std::string line;
    for (auto expected : {"frame,ordinal,status,samples","17,6,create,0","17,7,create,0",
             "17,8,begin,0","17,9,end,0","17,10,draw,0","17,11,data,0",
             "17,13,ok,0","17,14,ok,777","17,12,timeout,0","17,15,cancel,0","17,2064,limit,0"}) {
        assert(std::getline(in,line) && line==expected);
    }
    for (int i=16;i<2064;++i)
        assert(std::getline(in,line) && line=="17,"+std::to_string(i)+",cancel,0");
    assert(!std::getline(in,line));
    std::puts("PASS: one original draw, valid zero, delayed samples, errors, capacity and cancellation");
}
