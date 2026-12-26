#pragma once
#include "fold8_batch.h"
#include <atomic>
#include <cstdio>
#include <fcntl.h>
#include <mutex>
#include <string>
#include <string_view>
#include <thread>
#include <unistd.h>

// Included after d3d9.h and fold8_trace.h. Sampling never changes or skips
// an application call. Getter references live only until the sample is read.
namespace fold_batch {
template<class T> struct Ref {
    T *p = nullptr;
    ~Ref() { if (p) p->Release(); }
};

template<typename Shader>
inline bool matches(Shader *shader, UINT length, uint64_t expected) {
    uint8_t bytes[448];
    UINT size = 0;
    // DXVK only returns the length on a null-output query. A short copy
    // succeeds without updating the supplied capacity.
    if (!shader || !length || length > sizeof bytes ||
        FAILED(shader->GetFunction(nullptr, &size)) || size != length ||
        FAILED(shader->GetFunction(bytes, &size)) || size != length) return false;
    uint64_t digest = 14695981039346656037ull;
    for (UINT n = 0; n < size; ++n) digest = (digest ^ bytes[n]) * 1099511628211ull;
    return digest == expected;
}

struct Binding {
    const void *layout = nullptr, *vb = nullptr, *ib = nullptr;
};

inline bool shadowShaders(IDirect3DDevice9 *dev) {
    Ref<IDirect3DVertexShader9> vs;
    Ref<IDirect3DPixelShader9> ps;
    return SUCCEEDED(dev->GetVertexShader(&vs.p)) && matches(vs.p, 448, 0xc9880dc0d7d68030ull) &&
           SUCCEEDED(dev->GetPixelShader(&ps.p)) && matches(ps.p, 156, 0x3b27af987d770fcaull);
}

inline bool singleStream(IDirect3DDevice9 *dev) {
    UINT offset, stride, freq;
    if (FAILED(dev->GetStreamSourceFreq(0, &freq)) || freq != 1) return false;
    for (UINT n = 1; n < 16; ++n) {
        Ref<IDirect3DVertexBuffer9> extra;
        if (FAILED(dev->GetStreamSource(n, &extra.p, &offset, &stride)) || extra.p) return false;
    }
    return true;
}

inline Binding target(IDirect3DDevice9 *dev) {
    Ref<IDirect3DSurface9> rt;
    D3DSURFACE_DESC d{};
    if (!dev || FAILED(dev->GetRenderTarget(0, &rt.p)) || !rt.p || FAILED(rt.p->GetDesc(&d)) ||
        d.Width != 1024 || d.Height != 1024 || d.Format != D3DFMT_R32F || !shadowShaders(dev)) return {};
    Ref<IDirect3DVertexDeclaration9> decl;
    Ref<IDirect3DIndexBuffer9> ib;
    Ref<IDirect3DVertexBuffer9> vb;
    UINT offset, stride;
    if (FAILED(dev->GetVertexDeclaration(&decl.p)) || !decl.p ||
        FAILED(dev->GetIndices(&ib.p)) || !ib.p ||
        FAILED(dev->GetStreamSource(0, &vb.p, &offset, &stride)) || !vb.p ||
        offset || stride != 36 || !singleStream(dev)) return {};
    return {decl.p, vb.p, ib.p};
}

class Recorder {
    std::mutex mutex;
    Cache cache;
    FILE *out = nullptr;
    std::thread::id thread;
    uint64_t epoch = 0, ns = 0;
    uint32_t device = 0, phase = 0, inFlight = 0, overlaps = 0;
    void barrier() {
        cache.finish();
        phase = 0;
    }
    void closeLocked() {
        active = sampling = false;
        ++epoch;
        if (out) std::fclose(out);
        out = nullptr;
        cache.reset();
        phase = overlaps = 0;
        ns = 0;
    }
public:
    std::atomic<bool> active{false}, sampling{false};
    void close() {
        std::lock_guard hold(mutex);
        closeLocked();
    }
    void start(const char *files) {
        std::lock_guard hold(mutex);
        closeLocked();
        if (!files || !*files || access((std::string(files) + "/fold-batch").c_str(), F_OK)) return;
        auto path = std::string(files) + "/fold-batch-" + std::to_string(fold_trace::now()) + ".csv";
        int fd = open(path.c_str(), O_WRONLY | O_CLOEXEC | O_CREAT | O_EXCL, 0600);
        if (fd < 0) return;
        out = fdopen(fd, "w");
        if (!out) { ::close(fd); return; }
        std::fputs("frame,hr,draws,focused,missing,invalid,limit,overlaps,group_draws,groups,hits,"
                   "repeat_savings,source_bytes,packed_bytes,reused_bytes,observer_ns,"
                   "missing_vb,missing_ib,missing_layout,resets,carried,carry_bytes,resident_bytes,pack_ns\n", out);
        active = true;
    }
    template<class F> void update(F f) {
        if (__builtin_expect(!active.load(std::memory_order_relaxed), 1)) return;
        std::lock_guard hold(mutex);
        if (!out) return;
        ++epoch;
        barrier();
        f(cache);
    }
    void present(uint32_t frame, uint32_t hr, uint32_t draws) {
        if (!active.load(std::memory_order_relaxed)) return;
        std::lock_guard hold(mutex);
        if (!out) return;
        ++epoch;
        if (sampling) {
            barrier();
            const auto &s = cache.stats;
            std::fprintf(out, "%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%llu,%llu,%llu,%u,%u,%u,%u,"
                         "%u,%llu,%u,%llu\n",
                         frame, hr, draws, s.focused, s.missing, s.invalid, s.limit, overlaps,
                         s.draws, s.groups, s.hits, s.repeatDraws, cache.sourceBytes(),
                         (unsigned long long)s.packed, (unsigned long long)s.reused,
                         (unsigned long long)ns, s.missingVB, s.missingIB, s.missingLayout, s.resets,
                         s.carried, (unsigned long long)s.carryBytes, cache.packedBytes(),
                         (unsigned long long)s.packNs);
            if (std::fflush(out) || std::ferror(out)) { closeLocked(); return; }
            cache.nextFrame();
            ns = overlaps = 0;
        }
        if (frame >= 108000) { closeLocked(); return; }
        sampling = (frame + 1) % 30 == 0;
    }
    // A run consists solely of successful DIP, SetIndices, SetStreamSource,
    // DIP ... on one device and thread. Even a redundant state setter, query
    // or unknown call ends it. Never hold the cache lock while calling COM.
    uint64_t enter() {
        std::lock_guard hold(mutex);
        auto nowThread = std::this_thread::get_id();
        if (thread != nowThread || inFlight) barrier();
        thread = nowThread;
        if (++inFlight > 1) { ++overlaps; ++epoch; return 0; }
        return ++epoch;
    }
    bool current(uint64_t ticket) {
        std::lock_guard hold(mutex);
        return ticket && ticket == epoch && sampling;
    }
    void leave(uint64_t ticket, std::string_view op, uint32_t hr, const uint32_t *args,
               Binding bound, uint64_t start) {
        std::lock_guard hold(mutex);
        --inFlight;
        if (!ticket || ticket != epoch || hr || !sampling) {
            barrier();
        } else if (op == "dev_draw_indexed_primitive" && bound.layout) {
            if (phase != 3 || device != args[0]) barrier();
            cache.draw(bound.layout, bound.vb, bound.ib, args[4], args[6]);
            device = args[0];
            phase = 1;
        } else if (op == "dev_set_indices" && phase == 1 && args[0] == device && args[1]) {
            phase = 2;
        } else if (op == "dev_set_stream_source" && phase == 2 && args[0] == device &&
                   !args[1] && args[2] && !args[3] && args[4] == 36) {
            phase = 3;
        } else {
            barrier();
        }
        ns += fold_trace::now() - start;
    }
};
inline Recorder recorder;
} // namespace fold_batch
