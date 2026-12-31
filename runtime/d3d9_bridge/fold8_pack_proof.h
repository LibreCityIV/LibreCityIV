#pragma once
#include <android/log.h>

#include "fold8_pack_stream.h"
#ifdef GTA4_FOLD_BOX
#ifdef GTA4_FOLD_SPAN_PROOF
#error Choose one shadow experiment
#endif
#include "fold8_shadow_box.h"
extern "C" __attribute__((weak)) HRESULT fold8_box_v1(IDirect3DDevice9*, UINT, UINT,
    IDirect3DQuery9*, UINT, fold_batch::box::Counts*);
extern "C" __attribute__((weak)) uint64_t fold8_box_removed_v1();
#ifdef GTA4_FOLD_BOX_GEN
#include "fold8_shadow_gen.h"
extern "C" __attribute__((weak)) HRESULT fold8_box_gen_v1(IDirect3DDevice9*, UINT, UINT,
    fold_batch::box::Counts*, fold_batch::box::Audit*);
#endif
#endif
#ifdef GTA4_FOLD_SPAN_PROOF
#include "fold8_shadow_span.h"
#endif

namespace fold_batch {
// Lab-only differential. All real calls, including the first caster, reach
// the game targets before we rebind or read anything. Keep snapshots only
// to the next write or chunk boundary. In DXVK 19ed75f CreateStateBlock(ALL)
// captures offsets; a subsequent Capture() on a reused block would not.
class PackProof {
    using Pair = ShadowPair<2048>;
    using Surface = Ref<IDirect3DSurface9>;
    struct Draw {
        Ref<IDirect3DStateBlock9> block;
        D3DPRIMITIVETYPE type;
        INT base;
        UINT min, vertices, start, count;
        bool indexed;
    };
    Draw list[256];
    Pair pair;
    Ref<IDirect3DTexture9> texture;
    Surface atlas, replica;
    UINT size = 0, draws = 0, chunks = 0;
    PackStream &stream;
    PackStream::Counts beforePass{};
    std::mutex &resources;
    bool convert = false;
#ifdef GTA4_FOLD_BOX
    box::Counts boxes;
#ifdef GTA4_FOLD_BOX_GEN
    box::Audit generations;
    void reportGenerations(UINT frame, UINT pass) const {
        const auto &a = generations;
        const auto &b = a.prior;
        UINT bins = 0;
        for (UINT i=0; i<box::reasons; ++i) for (UINT j=0; j<box::reasons; ++j) {
            const auto &p = a.miss[i][j], &q = a.denied[i][j];
            if (!p.n && !q.n) continue;
            ++bins;
            __android_log_print(ANDROID_LOG_INFO, "FoldBoxWhy",
                "frame=%u pass=%u ib=%u vb=%u old=%u oldT=%u now=%u nowT=%u",
                frame,pass,i,j,p.n,p.t,q.n,q.t);
        }
        for (UINT k=1; k<=3; ++k)
            __android_log_print(ANDROID_LOG_INFO, "FoldBoxGain",
                "frame=%u pass=%u mask=%u ready=%u readyT=%u out=%u outT=%u",
                frame,pass,k,a.gain[k].n,a.gain[k].t,a.removed[k].n,a.removed[k].t);
        __android_log_print(ANDROID_LOG_INFO, "FoldBoxGen",
            "frame=%u pass=%u layoutT=%u oldReady=%u oldReadyT=%u oldOut=%u oldOutT=%u"
            " oldBytes=%u oldCold=%u oldCap=%u small=%u smallT=%u smallOut=%u smallOutT=%u"
            " bins=%u mismatch=%u valid=%u",
            frame,pass,a.layout.t,b.ready,b.triangles,b.outside,b.culled,b.scanned,b.cold,b.capped,
            a.small.n,a.small.t,a.smallOut.n,a.smallOut.t,bins,a.mismatch,UINT(a.valid(boxes)));
    }
#endif
    uint64_t beforeCS = 0;
    UINT frameChanges = 0;
#endif
#ifdef GTA4_FOLD_SPAN_PROOF
    // Compiled only for a dedicated Lab3 pack36 replay. No timing path.
    struct Work {
        uint64_t all = 0, eligible = 0, boxTris = 0, skipped = 0, trimmed = 0, outside = 0;
        UINT known = 0, boxDraws = 0, removed = 0, shorter = 0;
    } work;
    UINT frameChanges = 0;

    span::Result spanFor(IDirect3DDevice9 *d, const Draw &q) {
        if (!q.indexed || q.type != D3DPT_TRIANGLELIST) return {};
        work.all += q.count;
        if (q.base || q.min || q.start || !q.vertices || !q.count ||
            !shadowShaders(d) || !singleStream(d)) return {};
        D3DVIEWPORT9 vp{};
        DWORD clip = 0, planes = 0, fill = 0;
        span::Transform m{};
        if (FAILED(d->GetViewport(&vp)) || vp.X || vp.Y || vp.Width != 2048 || vp.Height != 2048 ||
            FAILED(d->GetRenderState(D3DRS_CLIPPING,&clip)) || !clip ||
            FAILED(d->GetRenderState(D3DRS_CLIPPLANEENABLE,&planes)) || planes ||
            FAILED(d->GetRenderState(D3DRS_FILLMODE,&fill)) || fill != D3DFILL_SOLID ||
            FAILED(d->GetVertexShaderConstantF(0,&m.world[0][0],4)) ||
            FAILED(d->GetVertexShaderConstantF(60,&m.light[0][0],4))) return {};
        PackSources<>::Stream copy;
        fold_alpha::positions(d, [&](const fold_alpha::Position &p) {
            if (p.reasons || p.offset || p.stride != 36 || p.type != D3DDECLTYPE_FLOAT3) return;
            std::lock_guard lock(resources);
            copy = stream.sources.resolve(p.vb,p.ib,q.vertices,q.count);
        });
        auto r = span::measure(m,copy.bytes.get(),q.vertices,copy.indices.get(),q.count);
        if (!r.valid) return {};
        ++work.known;
        work.eligible += q.count;
        work.outside += r.outside;
        if (r.box) {
            ++work.boxDraws;
            work.boxTris += q.count;
        }
        if (!r.count) {
            ++work.removed;
            work.skipped += q.count;
        } else if (r.count < q.count) {
            ++work.shorter;
            work.trimmed += q.count-r.count;
        }
        return r;
    }
#endif

    void discard() {
        while (size) Pair::release(list[--size].block);
    }

    struct Geometry {
        Ref<IDirect3DVertexBuffer9> vb;
        Ref<IDirect3DIndexBuffer9> ib;
        Ref<IDirect3DVertexDeclaration9> decl;
        UINT offset = 0, stride = 0;
        bool read(IDirect3DDevice9 *d) {
            return SUCCEEDED(d->GetStreamSource(0, &vb.p, &offset, &stride)) &&
                   SUCCEEDED(d->GetIndices(&ib.p)) && SUCCEEDED(d->GetVertexDeclaration(&decl.p));
        }
        bool restored(IDirect3DDevice9 *d) {
            Geometry current;
            if (current.read(d) && vb.p == current.vb.p && ib.p == current.ib.p &&
                decl.p == current.decl.p && (!vb.p ||
                 (offset == current.offset && stride == current.stride))) return true;
            d->SetVertexDeclaration(decl.p);
            d->SetIndices(ib.p);
            d->SetStreamSource(0, vb.p, offset, stride);
            return false;
        }
    };

    bool replay() {
        if (!size) return true;
        IDirect3DDevice9 *d = pair.dev.p;
        Ref<IDirect3DStateBlock9> saved;
        Geometry game;
        if (draws < 2 || !game.read(d) || FAILED(d->CreateStateBlock(D3DSBT_ALL, &saved.p)) || !saved.p ||
            !pair.bind()) return false;
        bool ok = true;
        for (UINT i = 0; ok && i < size; ++i) {
            const Draw &q = list[i];
            if (FAILED(q.block.p->Apply())) { ok = false; break; }
            const bool init = !chunks && !i;
            if (init) {
                // Poison the private color and give it the game's Z clear.
                if (FAILED(d->Clear(0, nullptr, D3DCLEAR_TARGET | D3DCLEAR_ZBUFFER, 0, 1.f, 7))) {
                    ok = false;
                    break;
                }
            }
#ifdef GTA4_FOLD_BOX
            // Only the replica invokes the same selector as the timed B arm.
            if (q.indexed) {
                ++boxes.indexed;
                boxes.total += q.count;
            }
            const auto hr = !q.indexed ? d->DrawPrimitive(q.type, q.start, q.count) :
                q.type == D3DPT_TRIANGLELIST && !q.base && !q.min && !q.start && q.vertices && q.count ?
#ifdef GTA4_FOLD_BOX_GEN
                fold8_box_gen_v1(d,q.vertices,q.count,&boxes,&generations) :
#else
                fold8_box_v1(d,q.vertices,q.count,nullptr,1,&boxes) :
#endif
                d->DrawIndexedPrimitive(q.type,q.base,q.min,q.vertices,q.start,q.count);
#elif defined(GTA4_FOLD_SPAN_PROOF)
            const auto part = spanFor(d,q);
            if (part.valid && !part.count) continue;
            const auto hr = q.indexed ?
                d->DrawIndexedPrimitive(q.type, q.base, q.min, q.vertices,
                    part.valid ? part.first * 3 : q.start, part.valid ? part.count : q.count) :
                d->DrawPrimitive(q.type, q.start, q.count);
#else
            if (q.indexed && q.type == D3DPT_TRIANGLELIST && !q.base && !q.min && !q.start &&
                !stream.bind(d, q.vertices, q.count)) {
                ok = false;
                break;
            }
            const auto hr = q.indexed ?
                d->DrawIndexedPrimitive(q.type, q.base, q.min, q.vertices, q.start, q.count) :
                d->DrawPrimitive(q.type, q.start, q.count);
#endif
            ok = SUCCEEDED(hr);
        }
        const bool restored = pair.restore();
        const auto hr = saved.p->Apply();
        if (FAILED(hr)) saved.p->Apply();
        discard();
        ++chunks;
        return game.restored(d) && ok && restored && SUCCEEDED(hr);
    }

    static bool compareAtlas(IDirect3DDevice9 *d, IDirect3DSurface9 *a, IDirect3DSurface9 *b,
                             UINT &diff, UINT &varied) {
        Surface x, y;
        auto read = [&](IDirect3DSurface9 *src, Surface &dst) {
            return SUCCEEDED(d->CreateOffscreenPlainSurface(4096, 1024, D3DFMT_R16F, D3DPOOL_SYSTEMMEM,
                   &dst.p, nullptr)) && dst.p && SUCCEEDED(d->GetRenderTargetData(src, dst.p));
        };
        D3DLOCKED_RECT l{}, r{};
        if (!read(a, x) || !read(b, y) || FAILED(x.p->LockRect(&l, nullptr, D3DLOCK_READONLY))) return false;
        if (FAILED(y.p->LockRect(&r, nullptr, D3DLOCK_READONLY))) {
            x.p->UnlockRect();
            return false;
        }
        const bool valid = l.pBits && r.pBits && l.Pitch >= 8192 && r.Pitch >= 8192;
        uint16_t first[4]{};
        for (unsigned j = 0; valid && j < 1024; ++j) {
            const auto row = [j](D3DLOCKED_RECT &rect) {
                return reinterpret_cast<const uint16_t *>(static_cast<uint8_t *>(rect.pBits) + j*rect.Pitch);
            };
            auto *p = row(l), *q = row(r);
            for (unsigned i = 0; i < 4096; ++i) {
                if (!j && !(i % 1024)) first[i/1024] = p[i];
                if (p[i] != first[i/1024]) varied |= 1u << (i/1024);
                diff += p[i] != q[i];
            }
        }
        const auto ub = y.p->UnlockRect(), ua = x.p->UnlockRect();
        return valid && SUCCEEDED(ub) && SUCCEEDED(ua);
    }

    // Repeat the actual four-tap reduction, replacing only its source
    // and destination. Compare all four stripes together after the last.
    bool reduce(IDirect3DDevice9 *d, UINT pass, UINT &diff, UINT &varied) {
        Surface target, ds, level;
        Ref<IDirect3DBaseTexture9> src;
        D3DSURFACE_DESC info{};
        D3DVIEWPORT9 vp{};
        RECT sc{};
        DWORD mask = 0, blend = 0;
        if (FAILED(d->GetRenderTarget(0, &target.p)) || !target.p || FAILED(target.p->GetDesc(&info)) ||
            info.Format != D3DFMT_R16F || info.Width != 4096 || info.Height != 1024 || info.MultiSampleType ||
            d->GetDepthStencilSurface(&ds.p) != D3DERR_NOTFOUND ||
            FAILED(d->GetViewport(&vp)) || FAILED(d->GetScissorRect(&sc)) ||
            FAILED(d->GetRenderState(D3DRS_ALPHABLENDENABLE, &blend)) || blend ||
            FAILED(d->GetRenderState(D3DRS_COLORWRITEENABLE, &mask)) || !(mask & 1) ||
            FAILED(d->GetTexture(0, &src.p)) || !src.p || src.p->GetType() != D3DRTYPE_TEXTURE ||
            FAILED(static_cast<IDirect3DTexture9 *>(src.p)->GetSurfaceLevel(0, &level.p)) ||
            level.p != pair.color.p) return false;
        for (UINT i = 1; i < 4; ++i) {
            Surface extra;
            if (d->GetRenderTarget(i, &extra.p) != D3DERR_NOTFOUND) return false;
        }
        if (pass == 1) {
            atlas.p = target.p;
            atlas.p->AddRef();
            if (FAILED(d->CreateRenderTarget(4096, 1024, D3DFMT_R16F, D3DMULTISAMPLE_NONE, 0, FALSE,
                                              &replica.p, nullptr)) || !replica.p ||
                FAILED(d->ColorFill(replica.p, nullptr, 0xffffffffu))) return false;
        }
        if (target.p != atlas.p || !replica.p || FAILED(d->SetRenderTarget(0, replica.p))) return false;
        const bool ok = SUCCEEDED(d->SetViewport(&vp)) && SUCCEEDED(d->SetScissorRect(&sc)) &&
                        SUCCEEDED(d->SetTexture(0, texture.p)) &&
                        SUCCEEDED(d->DrawPrimitive(D3DPT_TRIANGLELIST, 0, 2));
        auto restore = [&] {
            const auto tex = d->SetTexture(0, src.p), rt = d->SetRenderTarget(0, target.p);
            const auto v = d->SetViewport(&vp), s = d->SetScissorRect(&sc);
            return SUCCEEDED(tex) && SUCCEEDED(rt) && SUCCEEDED(v) && SUCCEEDED(s);
        };
        if (!restore()) { restore(); return false; }
        return ok && (pass != 4 || compareAtlas(d, target.p, replica.p, diff, varied));
    }

public:
    PackProof(PackStream &s, std::mutex &lock): stream(s), resources(lock) {}
    bool pending() const { return convert; }
    void reset(bool frame) {
        discard();
        pair.reset();
        Pair::release(texture);
        if (frame) { Pair::release(atlas); Pair::release(replica); stream.reset(); }
#ifdef GTA4_FOLD_BOX
        boxes = {};
        if (frame) frameChanges = 0;
#elif defined(GTA4_FOLD_SPAN_PROOF)
        work = {};
        if (frame) frameChanges = 0;
#endif
        draws = chunks = 0;
        convert = false;
    }

    bool begin(IDirect3DDevice9 *d) {
#if defined(GTA4_FOLD_BOX) && defined(GTA4_FOLD_BOX_GEN)
        if (!fold8_box_gen_v1) return false;
#endif
        pair.dev.p = d;
        d->AddRef();
#ifdef GTA4_FOLD_BOX
        boxes = {};
#ifdef GTA4_FOLD_BOX_GEN
        generations = {};
#endif
        beforeCS = fold8_box_removed_v1();
#elif defined(GTA4_FOLD_SPAN_PROOF)
        work = {};
#endif
        beforePass = stream.stats;
        if (pair.acquire()) return true;
        reset(false);
        return false;
    }

    bool before(std::string_view op) {
        if (op == "dev_set_render_target" && !convert) {
            convert = true;
            return replay() && chunks;
        }
        if (op == "buf_lock" || op == "buf_unlock") return replay();
        return op == "dev_draw_primitive" || op == "dev_draw_indexed_primitive" ||
               op == "dev_set_indices" || op == "dev_set_stream_source" ||
               op == "dev_set_render_state" || op == "dev_set_sampler_state" ||
               op == "dev_set_pixel_shader" || op == "dev_set_vertex_shader" ||
               op == "dev_set_vertex_declaration" || op == "dev_set_texture" ||
               op == "set_shader_const_f" || op == "set_shader_const_i" || op == "set_shader_const_b" ||
               op == "sync_shader_consts" || op == "dev_set_viewport_host" || op == "dev_set_scissor_rect" ||
               (convert && (op == "dev_set_depth_stencil_surface" || op == "dev_set_render_target" ||
                op.starts_with("dev_get_") || op == "surf_get_desc" || op == "tex_get_surface_level" ||
                op == "release" || op == "addref"));
    }

    bool draw(IDirect3DDevice9 *d, D3DPRIMITIVETYPE type, UINT start, UINT n, bool indexed = false,
              INT base = 0, UINT min = 0, UINT vertices = 0) {
        DWORD stencil = 0;
        if (convert || d != pair.dev.p ||
            FAILED(d->GetRenderState(D3DRS_STENCILENABLE, &stencil)) || stencil) return false;
        if (!draws && (indexed || type != D3DPT_TRIANGLELIST || start || n != 2)) return false;
        if (draws == 1 && (!indexed ||
            FAILED(d->CreateTexture(2048, 2048, 1, D3DUSAGE_RENDERTARGET, D3DFMT_R32F, D3DPOOL_DEFAULT,
                                     &texture.p, nullptr)) || !texture.p ||
            FAILED(texture.p->GetSurfaceLevel(0, &pair.cloneColor.p)) || !pair.cloneColor.p ||
            !pair.create(pair.cloneDepth, Pair::intz, D3DUSAGE_DEPTHSTENCIL))) return false;
        auto &q = list[size];
        q.type = type; q.start = start; q.count = n; q.indexed = indexed;
        q.base = base; q.min = min; q.vertices = vertices;
        ++size;
        ++draws;
        return SUCCEEDED(d->CreateStateBlock(D3DSBT_ALL, &q.block.p)) && q.block.p &&
               (size < 256 || replay());
    }

    bool finish(IDirect3DDevice9 *d, UINT frame, UINT pass) {
        Pair::Counts r{}, z{};
        UINT diff = 0, varied = 0;
        const bool read = d == pair.dev.p && convert && pass <= 4 &&
            reduce(d, pass, diff, varied) && pair.readColor(r) && Pair::compare(pair.depth.p, pair.cloneDepth.p, true, z);
#ifdef GTA4_FOLD_BOX
        if (pass == 1) frameChanges = 0;
        frameChanges += boxes.sentEmpty;
        const bool same = read && r.varied && z.varied && !r.diff && !r.invalidA && !r.invalidB &&
                          !z.diff && !z.stencilDiff && !diff && (pass != 4 || varied == 15);
        const auto removed = fold8_box_removed_v1() - beforeCS;
#ifdef GTA4_FOLD_BOX_GEN
        reportGenerations(frame,pass);
        __android_log_print(ANDROID_LOG_INFO, "FoldBoxMaps",
            "frame=%u pass=%u rVar=%u zVar=%u invalidA=%u invalidB=%u rA=%u rB=%u zA=%u zB=%u",
            frame,pass,unsigned(r.varied),unsigned(z.varied),r.invalidA,r.invalidB,r.a,r.b,z.a,z.b);
#endif
        const bool match = same &&
#ifdef GTA4_FOLD_BOX_GEN
                           generations.valid(boxes) &&
#endif
                           !boxes.capped && removed == boxes.sentEmpty && boxes.sentEmpty == boxes.outside &&
                           (pass != 4 || frameChanges);
        __android_log_print(ANDROID_LOG_INFO, "FoldBoxProof",
            "frame=%u pass=%u indexed=%u program=%u layout=%u ready=%u skipped=%u cs=%llu"
            " tris=%u readyTris=%u skipTris=%u scanned=%u cold=%u capped=%u"
            " read=%d r32=%u z24=%u stencil=%u atlas=%u stripes=%u same=%d changes=%u match=%d",
            frame,pass,boxes.indexed,boxes.program,boxes.layout,boxes.ready,boxes.sentEmpty,(unsigned long long)removed,
            boxes.total,boxes.triangles,boxes.culled,boxes.scanned,boxes.cold,boxes.capped,
            int(read),r.diff,z.diff,z.stencilDiff,diff,varied,int(same),frameChanges,int(match));
#elif defined(GTA4_FOLD_SPAN_PROOF)
        if (pass == 1) frameChanges = 0;
        frameChanges += work.removed + work.shorter;
        const bool same = read && r.varied && z.varied && !r.diff && !r.invalidA && !r.invalidB &&
                          !z.diff && !z.stencilDiff && !diff && (pass != 4 || varied == 15);
        const bool match = same && (pass != 4 || frameChanges);
        std::lock_guard lock(resources);
        __android_log_print(ANDROID_LOG_INFO, "FoldSpanProof",
            "frame=%u pass=%u draws=%u known=%u box=%u skip=%u trim=%u"
            " tris=%llu knownTris=%llu boxTris=%llu skipTris=%llu trimTris=%llu outside=%llu"
            " read=%d r32=%u z24=%u stencil=%u atlas=%u stripes=%u same=%d changes=%u retained=%u refused=%u",
            frame,pass,draws,work.known,work.boxDraws,work.removed,work.shorter,
            (unsigned long long)work.all,(unsigned long long)work.eligible,
            (unsigned long long)work.boxTris,(unsigned long long)work.skipped,
            (unsigned long long)work.trimmed,(unsigned long long)work.outside,
            int(read),r.diff,z.diff,z.stencilDiff,diff,varied,int(same),frameChanges,
            stream.sources.held(),stream.sources.refused);
#else
        const auto &a = stream.stats;
        const auto &b = beforePass;
        const bool match = read && a.bound > b.bound && r.varied && z.varied && !r.diff && !r.invalidA && !r.invalidB &&
                           !z.diff && !z.stencilDiff && !diff && (pass != 4 || varied == 15);
        __android_log_print(ANDROID_LOG_INFO, "FoldPackProof",
            "frame=%u pass=%u draws=%u chunks=%u read=%d r32=%u z24=%u stencil=%u atlas=%u stripes=%u match=%d",
            frame, pass, draws, chunks, int(read), r.diff, z.diff, z.stencilDiff, diff, varied, int(match));
        std::lock_guard lock(resources);
        __android_log_print(ANDROID_LOG_INFO, "FoldPackProof",
            "frame=%u pass=%u selected=%u layout=%u packed=%u vertices=%u triangles=%u"
            " uploads=%u bytes=%u grown=%u retained=%u peak=%u refused=%u",
            frame, pass, a.candidates-b.candidates, a.stride36-b.stride36, a.bound-b.bound,
            a.vertices-b.vertices, a.triangles-b.triangles, a.made-b.made, a.bytes-b.bytes,
            a.grown-b.grown, stream.sources.held(), stream.sources.peak, stream.sources.refused);
#endif
        return match;
    }
};
} // namespace fold_batch
