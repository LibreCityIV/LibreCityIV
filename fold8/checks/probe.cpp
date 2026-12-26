#include <cassert>
#include <cstring>
#include <cstdio>
#include <atomic>
#include <cstdint>
#include <random>
#include <mutex>
constexpr unsigned kSlotStripes=2,kDynMaxSpansPerBuf=16;
std::recursive_mutex g_slot_stripes[kSlotStripes];
using DWORD=uint32_t;
using HRESULT=int32_t;
constexpr HRESULT D3DERR_INVALIDCALL=-1;
constexpr HRESULT D3D_OK=0;
constexpr int kObjSlotCap=2, GTA4_D3D9_KIND_VBUFFER=1,GTA4_D3D9_KIND_IBUFFER=2;
constexpr DWORD D3DLOCK_NOOVERWRITE=0x1000,D3DLOCK_DISCARD=0x2000;
#define SUCCEEDED(x) ((x)>=0)
#define FAILED(x) ((x)<0)
uint8_t data[16]{},src[512]{};
#define GTA4_PTR(a) (src+(a))
struct IUnknown {
    int refs = 1;
    void AddRef(){++refs;}
    void Release(){assert(--refs==1);}
};
struct Buffer:IUnknown {
    unsigned calls=0, fail=0, discards=0;
    bool null_data=false, fail_unlock=false, locked=false;
    DWORD last_flags=0;
    HRESULT Lock(DWORD off,DWORD len,void **p,DWORD flags) {
        assert(!locked && off+len<=16);
        if(++calls==fail)return -2;
        last_flags=flags;
        locked=true;
        if(null_data){*p=nullptr;return 0;}
        if(flags & D3DLOCK_DISCARD) {++discards; memset(data,0,sizeof data);}
        *p=data+off; return 0;
    }
    HRESULT Unlock(){assert(locked);locked=false;return fail_unlock ? -3 : 0;}
};
using IDirect3DVertexBuffer9=Buffer;
using IDirect3DIndexBuffer9=Buffer;
struct DynSpan { uint32_t offset,size,staging_va,flags; };
struct DynBufState { uint8_t deferred_locked,span_count; bool flushing; DynSpan spans[16]; };
struct ObjSlot {
    std::atomic<uint32_t> tag,va;
    std::atomic<IUnknown*> ptr;
    int kind,buf_ever_unlocked;
};
ObjSlot g_obj_slots[2]{};
DynBufState g_dyn_states[2]{};
bool g_dyn_queued[2]{};
uint32_t g_dirty_dyn_slots[2]{},g_dirty_dyn_count;
uint32_t g_dyn_arena_va=1,g_dyn_arena_half=0,g_dyn_arena_bump=48;
std::atomic<uint64_t> g_stat_dyn_flushes{0};
#include "flush_dyn_slot_spans.inc"
#include "flush_pending_dynamic_buffers.inc"
#include "dyn_arena_flip.inc"
unsigned g_stat_const_flushes;
int bank;
uint32_t maxr;
uint64_t known[4],pending[4];
bool changed[256];
uint32_t cursor;
float old[256][4],guest[256][4],expected[256][4];
void upload(int ps,uint32_t start,const float *p,uint32_t n) {
    assert(bank==ps && n && (start+n<=maxr));
    // Independent scalar reference: exact order, span and skipped valid gaps.
    while(cursor<maxr && !changed[cursor]) ++cursor;
    assert(start==cursor && p==guest[start]);
    for(unsigned i=start;i<maxr && i-cursor<12;++i) {
        if(!(known[i/64]&(1ull<<(i%64)))) break;
        if(changed[i]) cursor=i+1;
    }
    assert(start+n==cursor);
    memcpy(&old[start],p,16*n);
}
struct gta4_d3d9_backend_ops_t {decltype(&upload) set_shader_const_f; void (*sync_hud_ortho)(const float*);};
static const gta4_d3d9_backend_ops_t be{upload,nullptr};
static auto gta4_be_active_fast(){return &be;}
#include "flush_dirty_float_bank.inc"
int main() {
    Buffer b;
    g_obj_slots[1].ptr=&b; g_obj_slots[1].tag=1; g_obj_slots[1].kind=1;
    memset(src+8,'A',8); memset(src+24,'B',8);
    auto &s=g_dyn_states[1];
    // Two ordinary writes, no intervening draw, neither claims NOOVERWRITE.
    s.spans[0]={4,8,8,0}; s.spans[1]={0,8,24,0}; s.span_count=2;
    assert(flush_dyn_slot_spans(1)==0 && !b.last_flags && !memcmp(data,"BBBBBBBBAAAA",12));
    // Fail after a committed DISCARD. A retry must use the original remaining flags.
    s.spans[0]={8,4,8,D3DLOCK_DISCARD}; s.spans[1]={0,4,24,D3DLOCK_NOOVERWRITE};
    s.span_count=2; g_dirty_dyn_slots[0]=1; g_dirty_dyn_count=1; g_dyn_queued[1]=true;
    b.fail=b.calls+2;
    assert(flush_pending_dynamic_buffers()==-2 && b.discards==1 && g_dirty_dyn_count==1);
    assert(s.span_count==1 && s.spans[0].offset==0 && g_dyn_queued[1]);
    dyn_arena_flip(1); dyn_arena_flip(2);
    assert(g_dyn_arena_bump==48);
    b.null_data=true;
    assert(flush_pending_dynamic_buffers()==D3DERR_INVALIDCALL && s.span_count==1 && !b.locked);
    b.null_data=false; b.fail_unlock=true;
    assert(flush_pending_dynamic_buffers()==-3 && s.span_count==1);
    b.fail_unlock=false;
    assert(flush_pending_dynamic_buffers()==0 && b.discards==1 && b.last_flags==D3DLOCK_NOOVERWRITE);
    assert(!s.span_count && !g_dyn_queued[1] && !g_dirty_dyn_count);
    assert(!memcmp(data,"BBBB\0\0\0\0AAAA",12));
    dyn_arena_flip(1);
    assert(g_dyn_arena_bump==0 && g_dyn_arena_half==1);
    std::mt19937 ranges(117);
    for(unsigned pass=0;pass<10000;pass++) {
        g_obj_slots[1].kind=1+(pass%2);
        uint8_t reference[16]{};
        memset(data,0,sizeof(data));
        s.span_count=1+ranges()%16;
        for(unsigned i=0;i<s.span_count;i++){
            uint32_t off=ranges()%16;
            uint32_t len=1+ranges()%(16-off);
            uint32_t source=16+16*i;
            uint32_t flags=ranges()%2 ? D3DLOCK_NOOVERWRITE : 0;
            s.spans[i]={off,len,source,flags};
            memset(src+source,i+1,len);
            memcpy(reference+off,src+source,len);
        }
        // Count actual coalesced groups, then fail one real Lock at random.
        auto original=s;
        auto first=b.calls;
        assert(flush_dyn_slot_spans(1)==0 && !memcmp(data,reference,sizeof(data)));
        assert(b.calls>first);
        b.fail=b.calls+1+ranges()%(b.calls-first);
        s=original;
        memset(data,0,sizeof data);
        assert(flush_dyn_slot_spans(1)==-2 && s.span_count && flush_dyn_slot_spans(1)==0);
        assert(!s.span_count && !memcmp(data,reference,sizeof(data)));
    }
    puts("PASS: VB/IB ordered and retried=10000, partial DISCARD, Lock and Unlock failures");
    std::mt19937 rng(87240);
    for(bank=0;bank<2;++bank) {
        maxr=bank?224:256;
        for(unsigned pass=0;pass<10000;++pass) {
            memset(known,0,sizeof known); memset(pending,0,sizeof pending);
            cursor=0;
            for(unsigned i=0;i<maxr;i++) {
                bool update=pass==0 ? (i==63 || i==64 || i==maxr-1) : rng()%7==0;
                bool valid=update || rng()%4;
                if(pass==1) update=valid=true;
                if(pass==2) {valid=true; update=i==60 || i==72 || i==85;}
                changed[i]=update;
                if(update) pending[i/64]|=1ull<<(i%64);
                if(valid) known[i/64]|=1ull<<(i%64);
                for(unsigned j=0;j<4;++j) {
                    uint32_t x=rng(), y=update?rng():x;
                    memcpy(&old[i][j],&x,4); memcpy(&guest[i][j],&y,4); memcpy(&expected[i][j],&y,4);
                }
            }
            flush_dirty_float_bank(bank,guest,pending,known,maxr);
            for(;cursor<maxr;++cursor) assert(!changed[cursor]);
            for(auto x:pending) assert(!x);
            assert(!memcmp(old,expected,16*maxr));
        }
    }
    printf("float mirrors: 10000 VS + 10000 PS, uploads=%u, matches=20000, no invalid gaps\n",g_stat_const_flushes);
}
