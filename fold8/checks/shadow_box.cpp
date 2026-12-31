// Exercise the actual DXVK selector with no game data, device or SDK.
#include "../../runtime/d3d9_bridge/fold8_shadow_box.h"
#ifdef FOLD_BOX_GEN_DRIVER
#include "../../runtime/d3d9_bridge/fold8_shadow_gen.h"
#endif
#include <atomic>
#include <cassert>
#include <cstdio>
#include <random>
#include <vector>

using namespace fold_batch;
using namespace fold_batch::box;
enum { D3DRS_CLIPPLANEENABLE, D3DRS_CLIPPING, D3DRS_STENCILENABLE, D3DRS_FILLMODE,
       D3DFILL_SOLID, D3DDECLUSAGE_POSITION, D3DDECLMETHOD_DEFAULT, D3DDECLTYPE_FLOAT3 };
enum class D3D9Format { INDEX16, INDEX32 };
struct D3D9CommonBuffer {
    Cache fold8Box;
#ifdef FOLD_BOX_GEN_DRIVER
    Generation fold8Gen;
#endif
    U Size = 0, maps = 0;
    D3D9Format Format = D3D9Format::INDEX16;
    const void* data = nullptr;
    bool pending = false, gpu = false, locked = false;
    bool NeedsUpload() const { return pending; }
    bool NeedsReadback() const { return gpu; }
    bool GetLockCount() const { return locked; }
    auto Desc() { return this; }
    auto GetMappedSlice() { ++maps; return this; }
    auto mapPtr() { return data; }
    void upload(const void* p, U bytes, bool complete=true) {
        Size = bytes;
        data = p;
        fold8Box.written(fold8Box.begin() && complete);
        fold8Box.unlock(1,0,bytes,bytes);
    }
};
static auto GetCommonBuffer(D3D9CommonBuffer* p) { return p; }
struct Decl {
    struct Element {
        U Usage = D3DDECLUSAGE_POSITION, UsageIndex = 0, Stream = 0, Offset = 0;
        U Method = D3DDECLMETHOD_DEFAULT, Type = D3DDECLTYPE_FLOAT3;
    };
    std::vector<Element> elems{{}};
    U GetStreamMask() const { return 1; }
    U GetSize(U) const { return 36; }
    const auto& GetElements() const { return elems; }
};
struct Draw { U indexCount = 3, firstInstance = 0, id = 0; };
struct Fixture {
    std::atomic<bool> fold8Match{true}, fold8R32{false}, fold8Z24{false};
    D3D9CommonBuffer vb, ib;
    Decl decl;
    struct Shader { bool fold8Box = true; } vs, ps;
    struct Const { float fConsts[64][4]{}; } c;
    struct State {
        Shader *vertexShader, *pixelShader;
        Const *vsConsts;
        D3D9CommonBuffer *indices;
        Decl *vertexDecl;
        struct Stream { D3D9CommonBuffer* vertexBuffer; U offset = 0, stride = 36, length = 144; };
        Stream vertexBuffers[1];
        U streamFreq[1]{1};
        U renderStates[4]{0,1,0,D3DFILL_SOLID};
        struct { U X=0,Y=0,Width=2048,Height=2048; } viewport{};
    } m_state{&vs,&ps,&c,&ib,&decl,{{&vb}}};
    struct { U bound = 1; } m_vbSlotTracking;
    struct { bool unresolvableHazardRT = false, unresolvableHazardDS = false; } m_textureSlotTracking;
    U StartIndex=0, BaseVertexIndex=0, NumVertices=3, PrimitiveCount=1, indexCount=3;
    U m_fold8Queries=0; const void *m_boxClock=nullptr, *boxClock=nullptr;
    bool dynamicSysmemVBOs=false, dynamicSysmemIBO=false, m_atocEnabled=false, m_nvdbEnabled=false;
    bool recording=false, lost=false, boxApply=true;
    U GetInstanceCount() { return 1; }
    bool IsDeviceLost() { return lost; }
    bool ShouldRecord() { return recording; }
    bool UseProgrammableVS() { return true; }
    bool UseProgrammablePS() { return true; }
    float vertices[4][9]{{2,0,0},{2,1,0},{2,0,1},{0,0,0}};
    uint16_t indices[6]{0,1,2,1,2,3};
    Counts cts;
#ifdef FOLD_BOX_GEN_DRIVER
    Audit *boxAudit=nullptr;
#endif
    Fixture() {
        for (U j=0;j<4;++j) c.fConsts[j][j]=c.fConsts[j+60][j]=1;
        vb.upload(vertices,sizeof vertices);
        ib.upload(indices,sizeof indices);
    }
    bool removes(Counts* boxCounts) {
        Draw draw;
#include "shadow_box.inc"
        return !box::compact(&draw,1);
    }
    bool removes() { return removes(&cts); }
};
int main() {
    Fixture f;
    assert(!f.removes(nullptr) && !f.vb.maps && !f.ib.maps);
    f.boxApply=false;
    assert(!f.removes() && f.cts.outside==1 && !f.cts.sentEmpty);
    f.boxApply=true;
    assert(f.removes() && f.vb.maps==1 && f.ib.maps==1 && f.cts.scanned==114);
    f.c.fConsts[3][0]=-2;
    assert(!f.removes());
    f.c.fConsts[3][0]=0;
    f.c.fConsts[63][0]=-2;
    assert(!f.removes());
    f.c.fConsts[63][0]=0;
    f.m_fold8Queries=1;
    assert(!f.removes());
    f.m_boxClock=f.boxClock=&f.vb;
    assert(f.removes());
    f.m_fold8Queries=2;
    assert(!f.removes());
    f.m_fold8Queries=1;
    f.boxClock=&f.ib;
    assert(!f.removes());
    assert(f.vb.maps==1 && f.ib.maps==1);
    auto reject=[](auto mutate) { Fixture x; mutate(x); assert(!x.removes()); };
    reject([](auto &x){ x.m_state.viewport.Width=1024; });
    reject([](auto &x){ x.m_state.renderStates[D3DRS_STENCILENABLE]=1; });
    reject([](auto &x){ x.lost=true; });
    reject([](auto &x){ x.recording=true; });
    reject([](auto &x){ x.vs.fold8Box=false; });
    reject([](auto &x){ x.ps.fold8Box=false; });
    reject([](auto &x){ x.fold8R32=true; });
    reject([](auto &x){ x.fold8Match=false; });
    reject([](auto &x){ x.m_textureSlotTracking.unresolvableHazardRT=true; });
    reject([](auto &x){ x.m_vbSlotTracking.bound=3; });
    reject([](auto &x){ x.m_state.vertexBuffers[0].stride=52; });
    reject([](auto &x){ x.m_state.streamFreq[0]=2; });
    reject([](auto &x){ x.decl.elems.emplace_back(); });
    reject([](auto &x){ x.decl.elems[0].Offset=4; });
    reject([](auto &x){ x.ib.Format=D3D9Format::INDEX32; });
    reject([](auto &x){ x.ib.Size=5; });
    reject([](auto &x){ x.vb.locked=true; });
    reject([](auto &x){ x.vb.pending=true; });
    reject([](auto &x){ x.vb.gpu=true; });
    reject([](auto &x){ x.vb.data=nullptr; });
    reject([](auto &x){ U nan=0x7fc00000; std::memcpy(&x.vertices[1][1],&nan,4); });
    reject([](auto &x){ U inf=0x7f800000; std::memcpy(&x.c.fConsts[0][0],&inf,4); });
    reject([](auto &x){ x.c.fConsts[3][0]=-0.984375f; });
    reject([](auto &x){ x.NumVertices=4; }); // fourth vertex is visible, even though unused
    reject([](auto &x){ assert(x.removes()); x.NumVertices=4; });
    reject([](auto &x){ assert(x.removes()); x.PrimitiveCount=2; x.indexCount=6; });
    reject([](auto &x){ assert(x.removes()); x.vb.fold8Box.begin(); });
    reject([](auto &x){ assert(x.removes()); x.ib.upload(x.indices,sizeof x.indices); });
    reject([](auto &x){ x.cts.scanned=16<<20; });
    Fixture replacement;
    assert(replacement.removes());
    D3D9CommonBuffer other;
    other.upload(replacement.indices+3,6);
    replacement.m_state.indices=&other;
    assert(!replacement.removes()); // same VB and DIP, different index maximum
    Cache partial;
    partial.written(partial.begin() && false);
    partial.unlock(1,0,36,36);
    assert(partial.phase==Cache::Rejected);
    Cache nested;
    nested.written(nested.begin());
    nested.written(nested.begin());
    nested.unlock(2,0,36,36);
    nested.unlock(1,0,36,36);
    assert(nested.phase==Cache::Rejected);
    Cache flushed;
    flushed.written(flushed.begin());
    flushed.unlock(1,0,0,36);
    assert(flushed.phase==Cache::Rejected);

    // The box covers *all* declared vertices. Its rejections must be a
    // subset of the original indexed oracle, even with unused vertices.
    std::mt19937 rng(388);
    auto coord=[&] { return (int(rng()%2049)-1024)/512.f; };
    U subset=0, extra=0;
    for (U i=0;i<4096;++i) {
        Fixture x;
        x.NumVertices=4;
        span::Transform m{};
        float dense[4][3];
        for (U j=0;j<4;++j) {
            for (U k=0;k<3;++k) dense[j][k]=x.vertices[j][k]=coord();
            for (U k=0;k<4;++k) {
                m.world[j][k]=x.c.fConsts[j][k]=coord();
                m.light[j][k]=x.c.fConsts[60+j][k]=coord();
            }
        }
        const auto ref=span::measure(m,reinterpret_cast<uint8_t*>(dense),4,
                                        reinterpret_cast<uint8_t*>(x.indices),1);
        assert(ref.valid);
        if (x.removes()) { assert(!ref.count && ref.box); ++subset; }
        else if (!ref.count) ++extra;
    }
    assert(subset && extra);
    std::printf("4096 transforms, %u box rejections, %u indexed-only, zero false removals\n",subset,extra);

    for (U mask=0; mask<256; ++mask) {
        Draw draws[8];
        U expected[8], n=0;
        for (U i=0;i<8;++i) {
            draws[i].id=i;
            if (mask & (1u<<i)) draws[i]={0,UINT32_MAX,i};
            else expected[n++]=i;
        }
        assert(compact(draws,8)==n);
        for (U i=0;i<n;++i) assert(draws[i].id==expected[i] && draws[i].indexCount==3);
    }
    U counts[3][36]{}, sums[3]{};
    for (U n=Trial::warm;n<Trial::total;++n) {
        ++counts[Trial::arm(n)][n%36];
        sums[Trial::arm(n)]+=n;
    }
    for (const auto& arm:counts) for (U n:arm) assert(n==30);
    assert(sums[0]==sums[1] && sums[1]==sums[2]);
    std::puts("PASS box36: state, clock identity, lifetime, ranges, 256 batches, 36 phases");
    return 0;
}
