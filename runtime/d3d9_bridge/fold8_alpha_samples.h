#pragma once

// FoldInputs only. One precise occlusion query around each original High
// geometry draw. Join with the captured state by frame and one-based ordinal.
// Count surviving samples including overdraw, not unique pixels or FS calls.
#include <cstdint>
#include <cstdio>

namespace fold_alpha {
class Samples {
    struct Pending {
        IDirect3DQuery9 *query;
        uint32_t frame, ordinal, age;
    };
    static constexpr unsigned limit=2048;
    Pending pending[limit]{};
    unsigned count=0;
    FILE *out=nullptr;
    bool dirty=false;

    static bool matches(IDirect3DDevice9 *dev, unsigned slot, unsigned format) {
        IDirect3DSurface9 *s=nullptr;
        if (dev->GetRenderTarget(slot,&s)!=D3D_OK || !s) return false;
        D3DSURFACE_DESC d{};
        const auto hr=s->GetDesc(&d);
        s->Release();
        return hr==D3D_OK && d.Width==2040 && d.Height==1540 &&
               unsigned(d.Format)==format && !d.MultiSampleType;
    }
    void emit(uint32_t frame, uint32_t ordinal, const char *status, uint32_t samples=0) {
        std::fprintf(out,"%u,%u,%s,%u\n",frame,ordinal,status,samples);
        dirty=true;
    }
public:
    // Called with the Submitter gate held. The caller owns exclusive dispatch
    // through both the actual call and the FoldInputs state snapshot.
    bool start(const char *path) {
        close();
        out=std::fopen(path,"wx");
        if (!out) return false;
        std::fputs("frame,ordinal,status,samples\n",out);
        dirty=true;
        return true;
    }
    template<class F>
    uint32_t draw(IDirect3DDevice9 *dev,uint32_t frame,uint32_t ordinal,F original) {
        if (!out || !dev || !frame || !ordinal || !matches(dev,3,111) || !matches(dev,0,35))
            return original();
        if (count==limit) {
            emit(frame,ordinal,"limit");
            return original();
        }
        IDirect3DQuery9 *q=nullptr;
        if (dev->CreateQuery(D3DQUERYTYPE_OCCLUSION,&q)!=D3D_OK || !q) {
            emit(frame,ordinal,"create");
            return original();
        }
        if (q->Issue(D3DISSUE_BEGIN)!=D3D_OK) {
            q->Release();
            emit(frame,ordinal,"begin");
            return original();
        }
        const uint32_t hr=original();
        const auto end=q->Issue(D3DISSUE_END);
        if (hr || end!=D3D_OK) {
            q->Release();
            emit(frame,ordinal,hr?"draw":"end");
        } else pending[count++]={q,frame,ordinal,0};
        return hr;
    }
    void poll(bool cancel=false) {
        if (!count && !dirty) return;
        unsigned kept=0;
        for (unsigned i=0;i<count;++i) {
            auto p=pending[i];
            uint32_t n=0;
            // No D3DGETDATA_FLUSH, spin or cached guest query fallback.
            const auto hr=cancel ? S_FALSE : p.query->GetData(&n,sizeof(n),0);
            if (!cancel && hr==S_FALSE && ++p.age<16) {
                pending[kept++]=p;
                continue;
            }
            p.query->Release();
            emit(p.frame,p.ordinal,cancel?"cancel":hr==S_FALSE?"timeout":
                 hr==D3D_OK?"ok":"data",hr==D3D_OK?n:0);
        }
        if (dirty) { std::fflush(out); dirty=false; }
        count=kept;
    }
    void close() {
        poll(true);
        if (out) std::fclose(out);
        out=nullptr;
    }
};
} // namespace fold_alpha
