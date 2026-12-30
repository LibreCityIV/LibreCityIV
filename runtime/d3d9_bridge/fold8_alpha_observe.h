#pragma once

// FoldInputs only. Bindings are sampled after the draw, and the callback keeps
// no borrowed reference. A coverage estimate must never authorize a GPU path.
#include "fold8_alpha_track.h"
#include "fold8_alpha_draw.h"
#include "fold8_xyz.h"
#include <string_view>

namespace fold_alpha {
inline bool requested(const char *files, const char *marker="/fold-alpha") {
    if (!files || !fold_trace::writer.enabled.load() ||
        !std::string_view(files).ends_with("/com.gta4recomp.fold8.lab3/files")) return false;
    struct stat s{};
    return ::lstat((std::string(files)+marker).c_str(), &s)==0 &&
           S_ISREG(s.st_mode) && s.st_uid==::getuid() && s.st_nlink==1 && s.st_size==0;
}
inline bool material(U bytes, uint64_t hash) {
    return (bytes==600  && hash==0x7f3b36e1ecb1bbd5ULL) ||
           (bytes==916  && hash==0x97e6b0d10df53ce8ULL) ||
           (bytes==1068 && hash==0xe2c4dae9867aeb32ULL) ||
           (bytes==1232 && hash==0x5a13efeb1ee357b0ULL);
}
inline void shadowPositions(IDirect3DDevice9 *dev,const U *args) {
    const U ordinal=fold_trace::writer.draws.load(std::memory_order_relaxed);
    const bool list=args[1]==D3DPT_TRIANGLELIST && !args[2] && !args[3] && !args[5];
    positions(dev,[&](const Position &s) {
        References r;
        U bytes=0, limit=0;
        session.update([&](Catalog &a) {
            r=a.meshes.references(s.vb,s.ib,s.stride,args[4],list && !s.reasons ? args[6] : 0);
            bytes=a.meshes.sourceBytes();
            limit=a.meshes.stats.limit;
        });
        using fold_trace::id;
        fold_trace::event("xyz.range",0,{ordinal,s.reasons,id(s.vb),id(s.ib),id(s.decl),
            s.stride,s.offset,s.type,r.vg,r.ig,r.vl,r.il,r.extent,r.distinct,bytes,limit});
    });
}
inline void capture(IDirect3DDevice9 *dev, const U *args) {
    const U ordinal=fold_trace::writer.draws.load(std::memory_order_relaxed);
    const bool indexedList=args[1]==D3DPT_TRIANGLELIST && !args[2] && !args[3] && !args[5];
    observe(dev,[&](const Sample &s) {
        Output y;
        session.update([&](Catalog &a) {
            a.image(y,s.s0,s.width,s.height,s.format,s.levels);
            if (!indexedList || s.reasons & (NoDevice|NoVertexBuffer|BadOffset|BadStride|BadFrequency|
                    NoIndexBuffer|BadIndexFormat|BadDeclaration|BadColor)) y.mesh|=32;
            else a.geometry(y,s.vb,s.ib,s.stride,s.color_offset,args[4],args[6]);
        });
        using fold_trace::id;
        fold_trace::event("alpha.draw",0,{ordinal,s.reasons,id(s.vb),id(s.ib),id(s.s0),
            s.stride,s.color_offset,s.color_type,s.format,s.width,s.height,s.levels,s.usage,
            s.address,s.filters,std::bit_cast<U>(s.fade)});
        fold_trace::event("alpha.cover",0,{ordinal,y.mesh,y.vertex,y.texture,y.texel,y.seen,
            y.done,y.opaque,y.vg,y.ig,y.tg,y.retained,y.limited,y.lowest});
        fold_trace::event("alpha.move",0,{ordinal,y.source,y.moves,y.sourceSeen,y.sourceDone,
            y.origin.flags,y.origin.format,y.origin.w,y.origin.h,y.origin.pool,y.origin.levels});
    });
}
} // namespace fold_alpha
