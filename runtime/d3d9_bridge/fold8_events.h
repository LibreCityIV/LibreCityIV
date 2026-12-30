#pragma once

// Included inside dxvk_backend.cpp's private namespace. The original backend
// functions remain the only path to D3D9, including during a capture.
#ifdef GTA4_FOLD8_CE
template<typename T> static inline T *lookup_as(uint32_t guest_va);

namespace fold_events {

inline void registered(uint32_t va, const ObjEntry &e) {
#ifdef GTA4_FOLD_ALPHA
    fold_alpha::session.update([&](auto &a) {
        using fold_batch::Kind;
        a.retire(va);
        if (e.usage & D3DUSAGE_DYNAMIC) return;
        if (e.kind == GTA4_D3D9_KIND_TEXTURE && e.allow_first_upload &&
            !(e.usage & (D3DUSAGE_AUTOGENMIPMAP | D3DUSAGE_RENDERTARGET | D3DUSAGE_DEPTHSTENCIL)))
            a.create(va, e.ptr, e.width, e.height, e.format);
        if (!e.length_bytes) return;
        if (e.kind == GTA4_D3D9_KIND_VBUFFER)
            a.meshes.create(va, e.ptr, Kind::Vertex, e.length_bytes);
        if (e.kind == GTA4_D3D9_KIND_IBUFFER && e.format == D3DFMT_INDEX16)
            a.meshes.create(va, e.ptr, Kind::Index, e.length_bytes);
    });
#endif
    fold_batch::resource([&](auto &cache) {
        using fold_batch::Kind;
#ifdef GTA4_FOLD_PACK_PROOF
        if constexpr (requires { cache.fresh(va); }) cache.fresh(va);
#endif
        if (e.kind == GTA4_D3D9_KIND_VDECL)
            cache.create(va, e.ptr, Kind::Layout, 0);
        if (!e.length_bytes || e.usage & D3DUSAGE_DYNAMIC) return;
        // The CE rounds allocations to pages. Stride and draw bounds
        // constrain the used prefix, not the allocation's trailing padding.
        if (e.kind == GTA4_D3D9_KIND_VBUFFER)
            cache.create(va, e.ptr, Kind::Vertex, e.length_bytes);
        if (e.kind == GTA4_D3D9_KIND_IBUFFER && e.format == D3DFMT_INDEX16)
            cache.create(va, e.ptr, Kind::Index, e.length_bytes);
    });
    if (!fold_trace::active()) return;
    fold_trace::event("register", 0, {va, fold_trace::id(e.ptr), uint32_t(e.kind),
        e.width, e.height, e.depth, e.format, e.usage, e.length_bytes, e.parent_va});
}

inline void retired(uint32_t va, const ObjEntry &e) {
#ifdef GTA4_FOLD_ALPHA
    fold_alpha::session.update([&](auto &a) { a.retire(va); });
#endif
    fold_batch::resource([&](auto &cache) { cache.retire(va); });
    // Release may have destroyed the native object. Only use its opaque identity.
    if (fold_trace::active())
        fold_trace::event("retire", 0, {va, fold_trace::id(e.ptr), uint32_t(e.kind)});
}

template<typename Shader>
static void shader_digest(Shader *shader, uint32_t va) {
    fold_trace::draw_detail::shader_generation.fetch_add(1, std::memory_order_relaxed);
    // Ask the new object for its validated length. Never search guest memory
    // for an END token or save the bytecode in the trace.
    UINT bytes = 0;
    if (FAILED(shader->GetFunction(nullptr, &bytes)) || !bytes || bytes > 128u * 1024u)
        return;
    auto *data = static_cast<uint8_t *>(std::malloc(bytes));
    if (!data) return;
    UINT size = bytes;
    if (SUCCEEDED(shader->GetFunction(data, &size)) && size == bytes) {
        uint32_t hash = 2166136261u;
        for (UINT i = 0; i < bytes; ++i) hash = (hash ^ data[i]) * 16777619u;
        fold_trace::event("shader_fnv1a", 0, {va, fold_trace::id(shader), bytes, hash});
    }
    std::free(data);
}

inline uint32_t word(uint32_t v) { return v; }
inline uint32_t word(int32_t v) { return uint32_t(v); }
inline uint32_t word(float v) {
    uint32_t bits;
    std::memcpy(&bits, &v, sizeof(bits));
    return bits;
}
template<typename T> inline uint32_t word(T *p) { return p != nullptr; }

// Only object-returning methods use the out_va overload. Host input pointers
// (constants, transforms and image data) are reduced to a presence bit.
template<typename T> inline uint32_t result_arg(uint32_t, T v) { return word(v); }
inline uint32_t result_arg(uint32_t hr, uint32_t *out_va) {
    return !(hr & 0x80000000u) && out_va ? *out_va : 0u;
}

enum Mode { Ordinary, Resource, Draw, Bind1, Bind2 };

template<Mode mode, typename... Args>
static void observed(uint64_t ticket, const char *op, uint32_t hr, Args... args) {
    const uint64_t start = fold_trace::now();
    fold_batch::Binding binding;
    const uint32_t fields[] = {word(args)..., 0};
    if constexpr (mode == Draw && sizeof...(args) == 7) {
        if (ticket && !hr && !std::strcmp(op, "dev_draw_indexed_primitive") &&
            fields[1] == D3DPT_TRIANGLELIST && !fields[2] && !fields[3] && !fields[5]) {
            fold_batch::Ref<IDirect3DDevice9> pinned;
            {
                std::lock_guard hold(g_mtx);
                auto it = g_guest_to_obj.find(fields[0]);
                if (it != g_guest_to_obj.end() && it->second.kind == GTA4_D3D9_KIND_DEVICE &&
                    it->second.ptr && fold_batch::recorder.current(ticket)) {
                    pinned.p = static_cast<IDirect3DDevice9 *>(it->second.ptr);
                    pinned.p->AddRef();
                }
            }
            if (pinned.p) binding = fold_batch::target(pinned.p);
        }
    }
    fold_batch::recorder.leave(ticket, op, hr, fields, binding, start);
}

template<Mode mode, auto fn, typename... Args>
inline auto invoke(const char *op, Args... args) {
    fold_batch::Submitter::Dispatch gpuGuard(fold_batch::gpu, op);
    const bool sample = __builtin_expect(fold_batch::recorder.sampling.load(std::memory_order_relaxed), 0);
    const uint64_t ticket = sample ? fold_batch::recorder.enter() : 0;
    if constexpr (std::is_void_v<decltype(fn(args...))>) {
        fn(args...);
        if (sample) observed<mode>(ticket, op, 0, args...);
        if (fold_trace::active()) fold_trace::event(op, 0, {word(args)...});
    } else {
        if constexpr (mode == Draw) {
#ifdef GTA4_FOLD_ALPHA
            // Hold exclusive dispatch from before the query through the
            // snapshot. A competing call leaves a hole, never a fake zero.
            if (!sample && fold_trace::active()) {
                uint32_t hr=0;
                if (fold_batch::gpu.observeDraw([&](auto &samples) {
                    const uint32_t fields[]={word(args)...};
                    const uint32_t ordinal=fold_trace::writer.draws.fetch_add(1,std::memory_order_relaxed)+1;
                    auto *dev=lookup_as<IDirect3DDevice9>(fields[0]);
                    hr=samples.draw(dev,fold_trace::frame(),ordinal,[&]{return fn(args...);});
                    fold_trace::draw(dev,op,hr,{word(args)...});
                })) return hr;
            }
#endif
            if (fold_trace::active()) fold_trace::writer.draws.fetch_add(1, std::memory_order_relaxed);
        }
        auto result = fn(args...);
        if constexpr (mode == Ordinary && sizeof...(args) == 1) {
            if (!std::strcmp(op, "buf_unlock")) {
                fold_batch::resource([&](auto &cache) { cache.unlock(word(args)..., result == 0); });
#ifdef GTA4_FOLD_ALPHA
                fold_alpha::session.update([&](auto &a) { a.meshes.unlock(word(args)..., result == 0); });
#endif
            }
        }
        if (sample) observed<mode>(ticket, op, uint32_t(result), args...);
        if (__builtin_expect(fold_trace::active(), 0)) {
            const uint32_t hr = uint32_t(result);
            if constexpr (mode == Draw) {
                uint32_t fields[] = {word(args)...};
                fold_trace::draw(lookup_as<IDirect3DDevice9>(fields[0]), op, hr, {word(args)...});
            } else if constexpr (mode == Bind1 || mode == Bind2) {
                uint32_t fields[] = {word(args)...};
                uint32_t va = fields[mode == Bind1 ? 1 : 2];
                IUnknown *p = va ? lookup_as<IUnknown>(va) : nullptr;
                fold_trace::event(op, hr, {word(args)..., p ? fold_trace::id(p) : 0u});
            } else if constexpr (mode == Resource) {
                fold_trace::event(op, hr, {result_arg(hr, args)...});
            } else {
                fold_trace::event(op, hr, {word(args)...});
            }
        }
        return result;
    }
}

// The shim normally calls the host variants. Record numeric viewport/scissor
// coordinates here since their pointer arguments carry no useful identity.
template<bool viewport, auto fn>
inline uint32_t rect(const char *op, uint32_t dev, const void *value) {
    fold_batch::Submitter::Dispatch gpuGuard(fold_batch::gpu, op);
    const bool sample = fold_batch::recorder.sampling.load(std::memory_order_relaxed);
    const uint64_t ticket = sample ? fold_batch::recorder.enter() : 0;
    uint32_t hr = fn(dev, value);
    if (sample) observed<Ordinary>(ticket, op, hr, dev, value);
    if (fold_trace::active()) {
        uint32_t v[6]{};
        if (value && !(hr & 0x80000000u))
            std::memcpy(v, value, viewport ? sizeof(D3DVIEWPORT9) : sizeof(RECT));
        if constexpr (viewport)
            fold_trace::event(op, hr, {dev, v[0], v[1], v[2], v[3], v[4], v[5]});
        else
            fold_trace::event(op, hr, {dev, v[0], v[1], v[2], v[3]});
    }
    return hr;
}

} // namespace fold_events

#define FOLD8_OP(mode, name) [](auto... args) { \
    return fold_events::invoke<fold_events::mode, gta4_dxvk_##name>(#name, args...); \
}
#define FOLD8_RECT(vp, name) [](uint32_t dev, const void *value) { \
    return fold_events::rect<vp, gta4_dxvk_##name>(#name, dev, value); \
}
#else
#define FOLD8_OP(mode, name) gta4_dxvk_##name
#define FOLD8_RECT(vp, name) gta4_dxvk_##name
#endif
