#pragma once
#include "fold8_batch_draw.h"
#include "fold8_shadow_check.h"
#if defined(__ANDROID__) && defined(GTA4_FOLD_ALPHA)
#define GTA4_FOLD_PACK_PROOF 1
#define GTA4_FOLD_BOX 1
#define GTA4_FOLD_BOX_GEN 1
#include "fold8_pack_proof.h"
#include "fold8_pace.h"
#include "fold8_shadow_meter.h"
#endif
#include "fold8_shadow_timer.h"
#include <optional>
#include <unordered_set>

namespace fold_batch {
// A pass is confined to one device and thread under Submitter::gate. The
// attachment pair was checked on entry. Only keep decisions about state,
// never ownership of shaders or geometry. Both a hit and a rejection expire
// when their inputs change. The queue checks the actual VB0/IB on every add.
class ShadowState {
    std::optional<bool> shaders, streams, fixed;
    std::optional<const void *> declaration;

public:
    struct Checks {
        uint32_t shaders = 0, streams = 0, fixed = 0, declarations = 0;
    };
    static bool states(IDirect3DDevice9 *dev) {
        const auto is = [&](D3DRENDERSTATETYPE name, DWORD expected) {
            DWORD v = 0;
            return SUCCEEDED(dev->GetRenderState(name, &v)) && v == expected;
        };
        return is(D3DRS_ZENABLE, D3DZB_TRUE) && is(D3DRS_ZWRITEENABLE, TRUE) &&
            is(D3DRS_ZFUNC, D3DCMP_LESSEQUAL) && is(D3DRS_STENCILENABLE, FALSE) &&
            is(D3DRS_ALPHABLENDENABLE, FALSE) && is(D3DRS_ALPHATESTENABLE, FALSE) &&
            is(D3DRS_SCISSORTESTENABLE, FALSE) && is(D3DRS_CLIPPLANEENABLE, 0) &&
            is(D3DRS_SRGBWRITEENABLE, FALSE) && is(D3DRS_FILLMODE, D3DFILL_SOLID) &&
            is(D3DRS_CULLMODE, D3DCULL_CW);
    }

    // This is independent of the command barrier. Even setters that cannot
    // change eligibility must split the geometry run.
    void changed(std::string_view op) {
        if (op == "dev_set_vertex_declaration" || op == "dev_set_fvf") declaration.reset();
        else if (op == "dev_set_vertex_shader" || op == "dev_set_pixel_shader") shaders.reset();
        else if (op == "dev_set_render_state") fixed.reset();
        else if (op == "dev_set_stream_source_freq") streams.reset();
        else if (op != "dev_set_texture" && op != "dev_set_sampler_state" &&
                 op != "dev_set_texture_stage_state") *this = {};
    }
    void streamsChanged() { streams.reset(); }

    bool program(IDirect3DDevice9 *dev, Checks *checks) {
        if (!shaders) {
            if (checks) ++checks->shaders;
            shaders = shadowShaders(dev);
        }
        if (!*shaders) return false;
        if (!streams) {
            if (checks) ++checks->streams;
            streams = singleStream(dev);
        }
        return *streams;
    }
    const void *layout(IDirect3DDevice9 *dev, Checks *checks) {
        if (!program(dev, checks)) return nullptr;
        if (!fixed) {
            if (checks) ++checks->fixed;
            fixed = states(dev);
        }
        if (!*fixed) return nullptr;
        if (!declaration) {
            if (checks) ++checks->declarations;
            Ref<IDirect3DVertexDeclaration9> decl;
            declaration = SUCCEEDED(dev->GetVertexDeclaration(&decl.p)) ? decl.p : nullptr;
        }
        // Cache::layoutId resolves this opaque identity again under the
        // resource lock. No pointer is dereferenced after Release.
        return *declaration;
    }
};

// "check" always sends the original draws to the game's attachments. Only
// the private pair sees the proposed submission. "abba" and "on" use the
// very same submitter on the game's pair, with no readback or duplication.
class Submitter {
    enum class Mode { Off, Check, Post, Abba, On, Pack, Pace36 };
    Mode mode = Mode::Off;
    static constexpr uint32_t block = 150, total = 8 * block;
    std::recursive_mutex gate;
#ifdef GTA4_FOLD_ALPHA
    fold_alpha::Samples samples;
    std::atomic<bool> watching{false};
#endif
    // Outside a pass, backend calls need not hold the gate. Publish the
    // transition together with the number of calls that bypassed it.
    static constexpr uint32_t Gated = 1u << 31;
    std::atomic<uint32_t> calls{0};
    std::mutex resources;
    Cache cache;
#ifdef GTA4_FOLD_PACK_PROOF
    uint32_t cut = 0, foreign = 0, notices = 0;
    PackStream stream{resources};
    PackProof proof{stream, resources};
#ifdef GTA4_FOLD_BOX
    box::Counts boxes;
    bool placebo = false;
    box::Meter::Mode meter = box::Meter::Mode::Invalid;
    box::Trial::Arm currentArm = box::Trial::Stock;
    uint64_t lastProcess = 0;
    uint64_t changed = 0, observed = 0, expectedCS = 0;
#endif
#endif
    DrawQueue queue;
    Sources pending;
    ShadowCheck check;
    ShadowTimer timer;
    FILE *timings = nullptr;
    FILE *phases = nullptr;
    IDirect3DDevice9 *phaseDevice = nullptr;
    std::thread::id phaseThread;
    uintptr_t backbuffer = 0;
    bool phaseEnded = false;
    uint32_t timedPass = 0;
    // In the private P/B mode a missing entry gate invalidates both clocks
    // for the whole frame. Keep the ordinal and the actual work in the log.
    uint32_t missed = 0;
    bool attached = false;
    std::string request;
    bool requested(uint32_t n) const {
        return n % 8 == 0 && !unlink(request.c_str());
    }
    FILE *log = nullptr;
    IDirect3DDevice9 *device = nullptr;
    IDirect3DDevice9 *owner = nullptr;
    ShadowState validation;
    ShadowState::Checks checks;
    bool profileCpu = false;
    BatchCpu cpu;
    BatchCpu *sample = nullptr;
    std::thread::id sampleThread;
    // On separate frames, bracket the same four passes in A and B. No
    // per-draw clocks and no deferred work or gate ownership added to A.
    struct Window {
        IDirect3DDevice9 *device = nullptr;
        uint32_t started = 0, ended = 0;
        uint64_t start = 0, ns = 0;
    };
    std::optional<Window> window;
    IDirect3DVertexBuffer9 *boundVB = nullptr;
    IDirect3DIndexBuffer9 *boundIB = nullptr;
    std::thread::id thread;
    std::unordered_set<uint32_t> queries;
    bool recording = false, measuring = false, enabled = false, broken = false;
    uint32_t frame = 1, elapsed = 0, pass = 0, phase = 0;
    uint32_t draws = 0, groups = 0, saved = 0, focused = 0, merged = 0, errors = 0;

    template<UINT side=1024> static bool pair(IDirect3DDevice9 *dev) {
        Ref<IDirect3DSurface9> rt, ds;
        D3DSURFACE_DESC a{}, b{};
        if (FAILED(dev->GetRenderTarget(0, &rt.p)) || !rt.p || FAILED(rt.p->GetDesc(&a)) ||
            a.Format != D3DFMT_R32F || a.Width != side || a.Height != side ||
            a.MultiSampleType != D3DMULTISAMPLE_NONE ||
            FAILED(dev->GetDepthStencilSurface(&ds.p)) || !ds.p || FAILED(ds.p->GetDesc(&b)) ||
            DWORD(b.Format) != MAKEFOURCC('I','N','T','Z') || b.Width != side || b.Height != side ||
            b.MultiSampleType != D3DMULTISAMPLE_NONE) return false;
        for (DWORD i = 1; i < 4; ++i) {
            Ref<IDirect3DSurface9> other;
            HRESULT hr = dev->GetRenderTarget(i, &other.p);
            if (other.p || (FAILED(hr) && hr != D3DERR_NOTFOUND)) return false;
        }
        return true;
    }
    void fail(const char *where) {
        if (!broken) std::fprintf(stderr, "[FoldBatch] failure frame=%u pass=%u stage=%s\n", frame, pass, where);
#ifdef GTA4_FOLD_PACK_PROOF
        if (mode == Mode::Pace36)
            __android_log_print(ANDROID_LOG_ERROR, "FoldPace", "failure frame=%u pass=%u stage=%s",
                                frame, pass, where);
        if (mode == Mode::Pack)
            __android_log_print(ANDROID_LOG_ERROR, "FoldPackProof", "failure frame=%u pass=%u stage=%s",
                                frame, pass, where);
#endif
        ++errors;
        broken = true;
        enabled = false;
    }
    template<class F> HRESULT submit(F call) {
        if (mode != Mode::Check) return call();
        if (!check.bind()) { check.reset(); return E_FAIL; }
        const HRESULT hr = call();
        if (check.restore()) return hr;
        check.reset();
        return E_FAIL;
    }
    void flush() {
        // The last queued pair is the logical binding before the pending
        // setters. A single queued draw always has real bindings.
        const bool lastBound = mode != Mode::Check || phase == 1;
        phase = 0;
        boundVB = nullptr;
        boundIB = nullptr;
        if (!queue.count) return;
        bool combined = false;
        const HRESULT hr = submit([&] {
            std::lock_guard lock(resources);
            if (sample && sampleThread != std::this_thread::get_id()) sample->invalid = true;
            const auto *packed = queue.resolve(cache, mode == Mode::Abba, sample);
            return queue.send(device, packed, combined, lastBound, sample);
        });
        if (combined) {
            ++groups;
            saved += queue.count - 1;
            ++merged;
            focused += queue.count;
        }
        queue.clear();
        if (FAILED(hr)) fail("submit");
        if (pending.ib.p) {
            // A barrier interrupted the next pair, or the next draw could
            // not join the run. Apply even a lone SetIndices before it.
            const HRESULT i = device->SetIndices(pending.ib.p);
            const HRESULT v = pending.vb.p ? device->SetStreamSource(0, pending.vb.p, 0, 36) : D3D_OK;
            pending.release();
            if (FAILED(i) || FAILED(v)) fail("binding");
        }
    }
    void end(bool complete, bool fallback = false) {
        if (!device) return;
        (void)fallback;
        flush();
        if (mode == Mode::Check) {
            if (!complete || broken || !check.finish(log, frame, pass, draws, groups, saved) || !groups)
                fail("compare");
            check.reset();
        }
#ifdef GTA4_FOLD_PACK_PROOF
        if (mode == Mode::Pack) {
            if (!complete) fail("proof");
            proof.reset(false);
        } else if (mode == Mode::Pace36 && !complete && !fallback) fail("interrupted");
#endif
        device = nullptr;
        validation = {};
        inside.store(false, std::memory_order_release);
        calls.fetch_and(~Gated, std::memory_order_release);
    }
#ifdef GTA4_FOLD_PACK_PROOF
    bool startPace(const char *root) {
        const auto id = std::to_string(fold_trace::now()) + ".csv";
        auto writer = [&](const char *name, const char *header) -> FILE * {
            const auto path = std::string(root) + "/fold-pace-" + name + "-" + id;
            int fd = open(path.c_str(), O_WRONLY | O_CLOEXEC | O_CREAT | O_EXCL, 0600);
            if (fd < 0) return nullptr;
            FILE *f = fdopen(fd, "w");
            if (!f) { ::close(fd); return nullptr; }
            if (std::fputs(header, f) < 0) { std::fclose(f); return nullptr; }
            return f;
        };
#ifdef GTA4_FOLD_BOX
        log = writer("draw", "frame,ordinal,arm,placebo,hr,errors,passes,draws,indexed,total,program,layout,"
                     "ready,triangles,outside,culled,skipped,scanned,cold,capped,cut,foreign,missed,cascades_cpu_ns,"
                     "mono_before_ns,boot_ns,process_ns,mono_after_ns\n");
#else
        log = writer("draw", "frame,ordinal,b,hr,errors,passes,draws,indexed,selected,stride36,ready,bound,"
                     "triangles,vertices,uploads,bytes,grown,capped,evicted,resident,peak,held,high,refused,"
                     "shader_checks,stream_checks,cut,foreign,missed,cascades_cpu_ns\n");
#endif
        timings = writer("time", "frame,begin_ticks,end_ticks,frequency_hz,disjoint,gpu_ns,valid\n");
        phases = writer("phase", "frame,rt_ticks,begin_ticks,c1_ticks,c2_ticks,c3_ticks,end_ticks,"
                        "backbuffer_ticks,present_ticks,frequency_hz,disjoint,backbuffer,valid\n");
        return log && timings && phases;
    }
    void presentPace(uint32_t n, uint32_t hr, uint32_t count, bool called) {
        if (measuring) {
#ifdef GTA4_FOLD_BOX
            using T = box::Meter;
            const auto arm = currentArm;
            T::Point point;
            if ((elapsed+1) % 3 == 0) {
                point = T::sample();
                if (!point.valid(lastProcess)) fail("box_process_clock");
                lastProcess = point.process;
            }
            const auto &a = boxes;
            expectedCS += a.sentEmpty;
            if (elapsed < T::warm && arm == T::Observe) observed += a.outside;
            if (elapsed >= T::warm) changed += a.sentEmpty;
            const bool validSpan = window && window->started == pass && window->ended == pass &&
                (missed ? pass < 4 : pass == 4 && cpu.reads == 2 && window->ns);
            if (!called || hr || n != frame || errors || cpu.invalid || !validSpan ||
                a.sentEmpty != (!placebo && arm == T::Remove ? a.outside : 0u) ||
                ((placebo || arm == T::Stock) && (a.ready || a.scanned)) ||
                sampleThread != std::this_thread::get_id() || cut > pass || foreign > cut ||
                (elapsed + 1 == T::total && !placebo && (!changed || !observed))) fail("box_frame");
            if (std::fprintf(log, "%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%llu,%llu,%llu,%llu,%llu\n",
                             n,elapsed,unsigned(arm),unsigned(placebo),hr,errors,pass,count,a.indexed,a.total,
                             a.program,a.layout,a.ready,a.triangles,a.outside,a.culled,a.sentEmpty,a.scanned,
                             a.cold,a.capped,cut,foreign,missed,
                             (unsigned long long)(!missed && window ? window->ns : 0),
                             (unsigned long long)point.before, (unsigned long long)point.boot,
                             (unsigned long long)point.process, (unsigned long long)point.after) < 0) fail("box_log");
            boxes = {};
            if (++elapsed == T::total || broken) {
                measuring = false;
                std::fflush(log);
                __android_log_print(ANDROID_LOG_INFO, "FoldBox", "finished frames=%u placebo=%u ok=%u",
                                    elapsed, unsigned(placebo), unsigned(!broken));
            }
#else
            auto &a = stream.stats;
            const bool packed = Pace::packed(elapsed);
            const bool validSpan = window && window->started == pass && window->ended == pass &&
                (missed ? pass < 4 : pass == 4 && cpu.reads == 2 && window->ns);
            if (!called || hr || n != frame || errors || cpu.invalid || !validSpan ||
                a.bound != (packed ? a.ready : 0u) || sampleThread != std::this_thread::get_id() ||
                cut > pass || foreign > cut) fail("frame");
            uint32_t held, high, refused;
            {
                std::lock_guard lock(resources);
                held = stream.sources.held();
                high = stream.sources.peak;
                refused = stream.sources.refused;
            }
            if (std::fprintf(log, "%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,"
                             "%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%llu\n",
                             n, elapsed, unsigned(packed), hr, errors, pass, count, focused,
                             a.candidates, a.stride36, a.ready, a.bound, a.triangles, a.vertices,
                             a.made, a.bytes, a.grown, a.capped, a.evicted, stream.resident,
                             stream.peak, held, high, refused, checks.shaders, checks.streams,
                             cut, foreign, missed, (unsigned long long)(!missed && window ? window->ns : 0)) < 0) fail("log");
            if (++elapsed == Pace::total || broken) {
                measuring = false;
                std::fflush(log);
                __android_log_print(ANDROID_LOG_INFO, "FoldPace", "finished frames=%u ok=%u",
                                    elapsed, unsigned(!broken));
                stream.reset();
            } else stream.advance();
#endif
        } else if (elapsed == 0 && !broken && called && !hr && requested(n)) {
            measuring = true;
#ifdef GTA4_FOLD_BOX
            expectedCS = fold8_box_removed_v1();
#endif
            __android_log_print(ANDROID_LOG_INFO, "FoldPace", "first frame=%u", n+1);
        }
#ifdef GTA4_FOLD_BOX
        currentArm = measuring ? box::Meter::arm(elapsed, meter) : box::Trial::Stock;
        // Never wait on the CS thread. A successful timing run also needs
        // this terminal receipt, which can arrive on a later Present.
        if (elapsed == box::Meter::total && !broken && expectedCS != UINT64_MAX &&
            fold8_box_removed_v1() == expectedCS) {
            __android_log_print(ANDROID_LOG_INFO, "FoldBox", "csComplete=1 postWarm=%llu",
                                (unsigned long long)changed);
            expectedCS = UINT64_MAX;
        }
#endif
        enabled = measuring;
        frame = n + 1;
        pass = focused = errors = missed = cut = foreign = 0;
        checks = {};
        window.reset();
        cpu = {};
        if (measuring) {
            window.emplace();
            sampleThread = std::this_thread::get_id();
        }
        phaseActive.store(measuring, std::memory_order_release);
    }
#endif
    void invalidate() {
        std::lock_guard lock(resources);
        cache.invalidate();
#ifdef GTA4_FOLD_PACK_PROOF
        stream.sources.invalidate();
#endif
        if (owner) owner->Release();
        owner = nullptr;
    }

public:
    std::atomic<bool> active{false}, inside{false}, phaseActive{false};
    std::atomic<uint32_t> postCheckFrame{0};
#ifdef GTA4_FOLD_ALPHA
    // The shim notifies Present after its Dispatch has already returned.
    // Do not allow the trace ordinal to reset during an in-flight sample.
    std::unique_lock<std::recursive_mutex> observeBoundary(bool resetDevice=false) {
#ifdef GTA4_FOLD_BOX
        if (resetDevice && active.load(std::memory_order_acquire)) {
            std::unique_lock lock(gate);
            if (mode == Mode::Pack || mode == Mode::Pace36) {
                reset();
                return lock;
            }
        }
#endif
        if (!watching.load(std::memory_order_acquire)) return {};
        std::unique_lock lock(gate);
        if (resetDevice) samples.poll(true);
        return lock;
    }
    template<class F> bool observeDraw(F draw) {
        if (!watching.load(std::memory_order_acquire)) return false;
        std::lock_guard lock(gate);
        if (!watching || recording || !queries.empty() || device) return false;
        uint32_t expected=1;
        if (!calls.compare_exchange_strong(expected,Gated|1,std::memory_order_acq_rel))
            return false;
        draw(samples);
        calls.fetch_and(~Gated,std::memory_order_release);
        return true;
    }
#endif
    template<class F> bool comparePost(uint32_t n, F compare) {
        std::lock_guard lock(gate);
        // A replay would change an open occlusion query. Hold the existing
        // dispatch gate across the temporary target and all state restoration.
        if (!n || n != postCheckFrame || recording || !queries.empty() || device) return false;
        uint32_t expected = 1;
        if (!calls.compare_exchange_strong(expected, Gated | 1, std::memory_order_acq_rel))
            return false;
        const bool ok = compare();
        calls.fetch_and(~Gated, std::memory_order_release);
        return ok;
    }
    class Dispatch {
        Submitter *owner;
        std::unique_lock<std::recursive_mutex> guard;
    public:
        Dispatch(Submitter &s, std::string_view op)
            : owner(s.active.load(std::memory_order_acquire) ? &s : nullptr) {
#ifdef GTA4_FOLD_ALPHA
            // Serialize individual calls only on requested capture frames.
            // A waiting upload must not masquerade as an in-flight setter.
            // Calls already running when capture starts still count below.
            if (owner && s.watching.load(std::memory_order_relaxed) && fold_trace::active()) {
                guard = std::unique_lock(s.gate);
                s.calls.fetch_add(1, std::memory_order_acq_rel);
                return;
            }
#endif
            if (owner && (s.calls.fetch_add(1, std::memory_order_acq_rel) & Gated))
                guard = s.before(op);
        }
        Dispatch(const Dispatch &) = delete;
        ~Dispatch() {
            if (owner) owner->calls.fetch_sub(1, std::memory_order_release);
        }
    };
    void start(const char *root) {
        std::lock_guard lock(gate);
        close();
        if (!root || !*root) return;
        const auto path = std::string(root) + "/fold-gpu";
#ifdef GTA4_FOLD_ALPHA
        // Reuse Dispatch and query tracking only. No queue, buffer cache,
        // deferred setter or additional draw in this FoldInputs mode.
        if (fold_alpha::session.active() && !recorder.active && !fold_trace::writer.probe &&
            fold_alpha::requested(root,"/fold-alpha-samples") &&
            access(path.c_str(),F_OK) && access((std::string(root)+"/fold-batch").c_str(),F_OK) &&
            samples.start((fold_trace::writer.directory+"/alpha-samples.csv").c_str())) {
            watching=true;
            active.store(true,std::memory_order_release);
            return;
        }
#endif
        FILE *config = std::fopen(path.c_str(), "r");
        if (!config) return;
        char buf[16]{};
        const size_t n = std::fread(buf, 1, sizeof buf, config);
        std::fclose(config);
        std::string_view value(buf, n);
        if (value.ends_with('\n')) value.remove_suffix(1);
#ifdef GTA4_FOLD_PACK_PROOF
#ifdef GTA4_FOLD_BOX
        if (value == "boxcheck" || box::Meter::parse(value) != box::Meter::Mode::Invalid) {
            if (!fold8_box_v1 || !fold8_box_removed_v1) return;
#else
        if (value == "pack36" || value == "pace36") {
#endif
            if (!std::string_view(root).ends_with("/com.gta4recomp.fold8.lab3/files") ||
                recorder.active || fold_alpha::session.active()) return;
            for (const char *name : {"/fold-watch", "/fold-batch", "/fold-r32", "/fold-z24",
                                      "/fold-alpha", "/fold-measure", "/fold-timestamps", "/fold-phases",
                                      "/fold-capture", "/fold-range"})
                if (!access((std::string(root) + name).c_str(), F_OK)) return;
            request = std::string(root) + "/fold-measure";
#ifdef GTA4_FOLD_BOX
            if (value != "boxcheck") {
                meter = box::Meter::parse(value);
                placebo = meter == box::Meter::Mode::Same;
#else
            if (value == "pace36") {
#endif
                if (!startPace(root)) { close(); return; }
                mode = Mode::Pace36;
                active.store(true, std::memory_order_release);
#ifdef GTA4_FOLD_BOX
                __android_log_print(ANDROID_LOG_INFO, "FoldBox", "armed placebo=%u reverse=%u span=%u",
                                    unsigned(placebo), unsigned(meter == box::Meter::Mode::Reverse), box::Meter::span);
#else
                __android_log_print(ANDROID_LOG_INFO, "FoldPace", "armed mode=pace36");
#endif
                return;
            }
            mode = Mode::Pack;
            active.store(true, std::memory_order_release);
#ifdef GTA4_FOLD_BOX
            __android_log_print(ANDROID_LOG_INFO, "FoldBoxProof", "armed");
#else
            __android_log_print(ANDROID_LOG_INFO, "FoldPackProof", "armed mode=pack36");
#endif
            return;
        }
#endif
        if (value == "check") mode = Mode::Check;
        else if (value == "abba") mode = Mode::Abba;
        else if (value == "on") mode = Mode::On;
        else if (value == "post") mode = Mode::Post;
        else return;
        if (recorder.active || !access((std::string(root) + "/fold-watch").c_str(), F_OK)) return;
        request = std::string(root) + "/fold-measure";
        // Post uses query tracking but never enables shadow batching.
        if (mode == Mode::Check || mode == Mode::Abba) {
            const auto pathOut = std::string(root) + (mode == Mode::Check ? "/fold-shadow-" : "/fold-perf-") +
                                 std::to_string(fold_trace::now()) + ".csv";
            int fd = open(pathOut.c_str(), O_WRONLY | O_CLOEXEC | O_CREAT | O_EXCL, 0600);
            if (fd < 0) return;
            log = fdopen(fd, "w");
            if (!log) { ::close(fd); return; }
            if (mode == Mode::Abba && !access((std::string(root) + "/fold-timestamps").c_str(), F_OK)) {
                const auto timingPath = std::string(root) + "/fold-gpu-time-" +
                                        std::to_string(fold_trace::now()) + ".csv";
                int tf = open(timingPath.c_str(), O_WRONLY | O_CLOEXEC | O_CREAT | O_EXCL, 0600);
                if (tf < 0 || !(timings = fdopen(tf, "w"))) {
                    if (tf >= 0) ::close(tf);
                    close();
                    return;
                }
                std::fputs("frame,begin_ticks,end_ticks,frequency_hz,disjoint,gpu_ns,valid\n", timings);
                if (!access((std::string(root) + "/fold-phases").c_str(), F_OK)) {
                    const auto name = std::string(root) + "/fold-gpu-phases-" +
                                      std::to_string(fold_trace::now()) + ".csv";
                    int pf = open(name.c_str(), O_WRONLY | O_CLOEXEC | O_CREAT | O_EXCL, 0600);
                    if (pf < 0 || !(phases = fdopen(pf, "w"))) {
                        if (pf >= 0) ::close(pf);
                        close();
                        return;
                    }
                    std::fputs("frame,rt_ticks,begin_ticks,c1_ticks,c2_ticks,c3_ticks,end_ticks,"
                               "backbuffer_ticks,present_ticks,frequency_hz,disjoint,backbuffer,valid\n", phases);
                }
            }
            profileCpu = mode == Mode::Abba && !access((std::string(root) + "/fold-batch-cpu").c_str(), F_OK);
            std::fputs(mode == Mode::Check ?
                "frame,pass,draws,groups,saved,read_ok,r32_nonempty_a,r32_nonempty_b,z24_nonempty_a,"
                "z24_nonempty_b,r32_diff,z24_diff,stencil_diff,r32_invalid_a,r32_invalid_b,match" :
                "frame,block,enabled,hr,draws,focused,groups,saved_draws,errors,"
                "shader_checks,stream_checks,state_checks,layout_checks,pack_ns", log);
            if (profileCpu)
                std::fputs(",cpu_sample,cpu_reads,clock64_ns,admit_cpu_ns,sources_cpu_ns,pack_cpu_ns,"
                           "upload_cpu_ns,send_cpu_ns,single,reject_sources,reject_pack,reject_upload,"
                           "reject_bind,cache_hits,cache_carried,packed_bytes,window_sample,cascades_cpu_ns", log);
            std::fputc('\n', log);
        }
        enabled = mode == Mode::On;
        active.store(true, std::memory_order_release);
    }
    void close() {
        std::lock_guard lock(gate);
        postCheckFrame.store(0, std::memory_order_release);
        // Keep Dispatch taking the gate through the last deferred draw.
        end(false);
        active.store(false, std::memory_order_release);
#ifdef GTA4_FOLD_ALPHA
        watching=false;
        samples.close();
#endif
        phaseActive.store(false, std::memory_order_release);
        if (phases) std::fclose(phases);
        phases = nullptr;
        phaseDevice = nullptr;
        phaseEnded = false;
        backbuffer = 0;
        timer.reset();
        if (timings) std::fclose(timings);
        timings = nullptr;
        timedPass = 0;
        attached = false;
        invalidate();
        check.reset();
#ifdef GTA4_FOLD_PACK_PROOF
        proof.reset(true);
        stream.sources.peak = stream.sources.refused = 0;
        cut = foreign = missed = notices = 0;
#ifdef GTA4_FOLD_BOX
        boxes = {};
        changed = observed = expectedCS = lastProcess = 0;
        meter = box::Meter::Mode::Invalid;
        currentArm = box::Trial::Stock;
        placebo = false;
#endif
#endif
        if (log) std::fclose(log);
        log = nullptr;
        queries.clear();
        recording = measuring = enabled = broken = false;
        checks = {};
        profileCpu = false;
        sample = nullptr;
        cpu = {};
        window.reset();
        frame = 1;
        elapsed = pass = phase = draws = groups = saved = focused = merged = errors = 0;
        mode = Mode::Off;
    }
    template<class F> void update(F f) {
#ifdef GTA4_FOLD_ALPHA
        if (watching.load(std::memory_order_relaxed)) return;
#endif
        std::lock_guard lock(resources);
        if (!active) return;
#ifdef GTA4_FOLD_BOX
        // The native object owns its validation and lifetime.
        if (mode == Mode::Pack || mode == Mode::Pace36) return;
#elif defined(GTA4_FOLD_PACK_PROOF)
        if (mode == Mode::Pack || mode == Mode::Pace36) { f(stream.sources); return; }
#endif
        f(cache);
    }
    void query(uint32_t va, uint32_t flags) {
        if (!active) return;
        std::lock_guard lock(gate);
        if (!active) return;
        if (flags & D3DISSUE_BEGIN) queries.insert(va);
        if (flags & D3DISSUE_END) queries.erase(va);
    }
    void stateBlock(bool begin) {
        if (!active) return;
        std::lock_guard lock(gate);
        if (!active) return;
        recording = begin;
    }
    void reset() {
        if (!active) return;
        std::lock_guard lock(gate);
        if (!active) return;
#ifdef GTA4_FOLD_ALPHA
        if (watching) samples.poll(true);
#endif
        end(false);
#ifdef GTA4_FOLD_PACK_PROOF
        if (mode == Mode::Pack || mode == Mode::Pace36) {
            proof.reset(true);
            if (enabled) fail("reset");
        }
#endif
        if (phases && measuring) ++errors;
        if (sample || window) ++errors;
        phaseDevice = nullptr;
        phaseEnded = false;
        backbuffer = 0;
        timer.reset();
        attached = false;
        timedPass = 0;
        invalidate();
        queries.clear();
        recording = false;
    }
    // Serialize the short pass only. Resource callbacks never take this
    // lock while holding the bridge's object registry lock.
    std::unique_lock<std::recursive_mutex> before(std::string_view op) {
        std::unique_lock lock(gate);
        if (!device) return lock;
#ifdef GTA4_FOLD_PACK_PROOF
        if (mode == Mode::Pace36) {
            // Every packed draw has already restored both bindings. An
            // unrelated call may retire or rewrite either input. Stop the
            // substitution before it runs, leave all remaining calls stock
            // and keep the original timestamp at the next RT0 change.
            const bool other = thread != std::this_thread::get_id();
            auto suspend = [&] {
                ++cut;
                foreign += unsigned(other);
                if (notices++ < 12)
                    __android_log_print(ANDROID_LOG_INFO, "FoldXYZCut",
                                        "frame=%u pass=%u foreign=%u op=%.*s",
                                        frame, pass, unsigned(other), int(op.size()), op.data());
                end(false, true);
            };
            if (other) suspend();
            else if (op == "dev_set_render_target") end(true);
            else if (op == "dev_draw_indexed_primitive" || op == "dev_set_indices" ||
                     op == "dev_set_stream_source" || op == "set_shader_const_f" ||
                     op == "set_shader_const_i" || op == "set_shader_const_b" ||
                     op == "sync_shader_consts") {
                // A stream other than zero is invalidated in deferStream.
            } else if (op == "dev_set_render_state" || op == "dev_set_sampler_state" ||
                       op == "dev_set_pixel_shader" || op == "dev_set_vertex_shader" ||
                       op == "dev_set_vertex_declaration" || op == "dev_set_texture" ||
                       op == "dev_set_viewport_host" || op == "dev_set_scissor_rect" ||
                       op == "dev_draw_primitive" || op == "buf_lock" || op == "buf_unlock")
                validation.changed(op);
            else if (op == "dev_reset" || op == "dev_end_scene" || op == "dev_clear" ||
                     op == "sc_present" || op == "dev_present" ||
                     op == "dev_set_depth_stencil_surface") end(false);
            else suspend();
            return lock;
        }
#endif
        if (thread != std::this_thread::get_id()) {
            end(false);
            return lock;
        }
#ifdef GTA4_FOLD_PACK_PROOF
        if (mode == Mode::Pack) {
            if (!proof.before(op)) {
                __android_log_print(ANDROID_LOG_ERROR, "FoldPackProof", "interrupted op=%.*s",
                                    int(op.size()), op.data());
                end(false);
            }
            return lock;
        }
#endif
        // Also remember the two successful *physical* setters starting a
        // run. Any interruption clears both pointers in flush(). Only the
        // subsequent pairs with a nonempty queue may be deferred.
        if (op == "dev_set_indices" && phase <= 1) phase = 2;
        else if (op == "dev_set_stream_source" && phase == 2) phase = 3;
        else if (op == "dev_draw_indexed_primitive" && phase == 3) return lock;
        else {
            flush();
            // Constants still split runs. They cannot change the shaders,
            // stream frequency, declaration, or the fixed render-state tests.
            if (op == "dev_set_indices" || op == "dev_set_stream_source" ||
                op == "dev_draw_indexed_primitive" || op == "set_shader_const_f" ||
                op == "set_shader_const_i" || op == "set_shader_const_b" ||
                op == "sync_shader_consts") return lock;
            validation.changed(op);
            if (op == "dev_set_render_target") end(true);
            else if (op == "dev_set_depth_stencil_surface" || op == "dev_clear" ||
                     op == "dev_reset" || op == "dev_end_scene" || op == "sc_present" ||
                     op == "dev_present" || op == "query_issue" || op == "sb_apply" ||
                     op == "dev_begin_state_block" || op == "dev_draw_primitive_up" ||
                     op == "dev_draw_indexed_primitive_up" || op == "dev_stretch_rect" ||
                     op == "dev_color_fill") end(false);
        }
        return lock;
    }
    // DXVK 19ed75f accepts these two setters for stream 0 outside state
    // block recording. Defer only a continuation, never the first draw.
    // Null setters can leave a physical buffer bound in DXVK, so flush
    // BEFORE unbinding. Other streams also have to see the old state.
    bool deferIndices(IDirect3DDevice9 *dev, IDirect3DIndexBuffer9 *ib) {
        if (!device) return false;
        if (dev != device || !ib) {
            validation = {};
            flush();
            return false;
        }
        if (phase != 2 || !queue.count || mode == Mode::Check || broken) return false;
        ib->AddRef();
        pending.ib.p = ib;
        return true;
    }
    bool deferStream(IDirect3DDevice9 *dev, UINT stream, IDirect3DVertexBuffer9 *vb,
                     UINT offset, UINT stride) {
        if (!device) return false;
        if (dev != device || stream || !vb || offset || stride != 36) {
            if (dev != device) validation = {};
            else if (stream) validation.streamsChanged();
            flush();
            return false;
        }
        if (phase != 3 || !pending.ib.p) return false;
        vb->AddRef();
        pending.vb.p = vb;
        return true;
    }
    void bound(IDirect3DDevice9 *dev, bool valid, IDirect3DVertexBuffer9 *vb = nullptr,
               IDirect3DIndexBuffer9 *ib = nullptr) {
        if (!device) return;
        if (device != dev || !valid) {
            // deferStream already invalidated any nonzero stream. A bad
            // VB0/IB or another stride only breaks the binding pair.
            // The next add must query it or see two successful setters.
            if (device != dev) validation = {};
            flush();
        } else if (phase == 2) boundIB = ib;
        else if (phase == 3) boundVB = vb;
    }
    void begin(IDirect3DDevice9 *dev) {
        if (!active) return;
        std::lock_guard lock(gate);
        const bool time = timings && measuring;
        if (!active || device || (!enabled && !time && !window) || broken || missed) return;
        if (recording || !queries.empty()) {
            if (mode == Mode::Pace36 && timedPass < 4) missed = 1;
            return;
        }
        // Only the Clear initiating this candidate may be in flight. Otherwise
        // an older setter could reach defer/bound without ever taking gate.
        uint32_t expected = 1;
        if (!calls.compare_exchange_strong(expected, Gated | 1, std::memory_order_acq_rel)) {
            if (mode == Mode::Pace36 && timedPass < 4) missed = 2;
            return;
        }
#ifdef GTA4_FOLD_PACK_PROOF
        if (mode == Mode::Pack) {
            if (owner && owner != dev) {
                fail("device");
                calls.fetch_and(~Gated, std::memory_order_release);
                return;
            }
            if (!proof.begin(dev)) { calls.fetch_and(~Gated, std::memory_order_release); return; }
        } else
#endif
        if (!(mode == Mode::Pace36 ? pair<2048>(dev) : pair(dev))) {
            calls.fetch_and(~Gated, std::memory_order_release);
            return;
        }
        if (mode == Mode::Pace36 && owner && owner != dev) {
            fail("device");
            calls.fetch_and(~Gated, std::memory_order_release);
            return;
        }
        if (window) {
            if (!window->started) {
                window->device = dev;
                window->start = cpu.now();
            }
            if (window->device != dev || sampleThread != std::this_thread::get_id() ||
                window->started != window->ended) ++errors;
            ++window->started;
        }
        if (time) {
            if (attached || ++timedPass > 4) {
                calls.fetch_and(~Gated, std::memory_order_release);
                fail("timing_begin");
                return;
            }
            if (phases && (phaseDevice != dev || phaseThread != std::this_thread::get_id()))
                ++errors;
            if (timedPass == 1) {
                if (phases) timer.mark(1);
                else timer.begin(dev, frame);
            }
            attached = true;
        }
        if (!enabled) { calls.fetch_and(~Gated, std::memory_order_release); return; }
        if (owner && owner != dev) invalidate();
        if (!owner) { owner = dev; owner->AddRef(); }
        device = dev;
        thread = std::this_thread::get_id();
        if (sample && thread != sampleThread) sample->invalid = true;
        ++pass;
        draws = groups = saved = phase = 0;
        if (mode == Mode::Check && !check.begin(dev)) {
            fail("clone");
            device = nullptr;
            calls.fetch_and(~Gated, std::memory_order_release);
            return;
        }
        inside.store(true, std::memory_order_release);
    }
    // Both arms use the same markers, after the first Z clear and before
    // switching RT0 away from cascade four (after any deferred submission).
    void changingTarget(IDirect3DDevice9 *dev, IDirect3DSurface9 *next) {
        if (!active) return;
        std::lock_guard lock(gate);
        if (!active) return;
        if (window && window->started != window->ended) {
            if (window->device != dev || !next || sampleThread != std::this_thread::get_id()) ++errors;
            if (++window->ended == 4) {
                const uint64_t end = cpu.now();
                if (end < window->start) ++errors;
                else window->ns = end - window->start;
            }
        }
        if (phases && measuring) {
            if (!phaseDevice) {
                phaseDevice = dev;
                phaseThread = std::this_thread::get_id();
                // Identify the implicit backbuffer once per measured frame.
                // Drop its COM reference here so a reset is never pinned.
                Ref<IDirect3DSurface9> bb;
                if (SUCCEEDED(dev->GetBackBuffer(0, 0, D3DBACKBUFFER_TYPE_MONO, &bb.p)))
                    backbuffer = reinterpret_cast<uintptr_t>(bb.p);
                timer.begin(dev, frame, true);
            }
            if (phaseDevice != dev || phaseThread != std::this_thread::get_id() ||
                !next || phaseEnded) ++errors;
            if (attached) timer.mark(timedPass + 1);
            if (timedPass == 4 && backbuffer && backbuffer == reinterpret_cast<uintptr_t>(next)) {
                timer.mark(6);
                backbuffer = 0;
            }
        } else if (attached && timedPass == 4) timer.end();
        attached = false;
    }
    // Called after the last dynamic upload and before the swap-chain Present.
    void beforePresent(IDirect3DDevice9 *dev, uint32_t n) {
        std::lock_guard lock(gate);
        if (!phases || !measuring) return;
        if (!dev || phaseDevice != dev || phaseThread != std::this_thread::get_id() ||
            phaseEnded || n != frame || attached || (!missed && timedPass != 4)) ++errors;
        if (!missed) timer.end();
        phaseEnded = true;
    }
    void primitive(IDirect3DDevice9 *dev, D3DPRIMITIVETYPE type, UINT start, UINT n, HRESULT hr) {
        if (!device || dev != device) return;
#ifdef GTA4_FOLD_PACK_PROOF
        if (mode == Mode::Pack) {
            if (proof.pending())
                end(SUCCEEDED(hr) && type == D3DPT_TRIANGLELIST && !start && n == 2 &&
                    proof.finish(dev, frame, pass));
            else if (FAILED(hr) || !proof.draw(dev, type, start, n)) end(false);
            return;
        }
#endif
        ++draws;
        if (FAILED(hr) || (mode == Mode::Check && FAILED(submit([&] {
                return dev->DrawPrimitive(type, start, n);
            })))) fail("primitive");
    }
    HRESULT indexed(IDirect3DDevice9 *dev, D3DPRIMITIVETYPE type, INT base, UINT min,
                    UINT v, UINT start, UINT t) {
        auto original = [&] { return dev->DrawIndexedPrimitive(type, base, min, v, start, t); };
        if (dev != device || broken) {
            flush();
            return original();
        }
#ifdef GTA4_FOLD_PACK_PROOF
        if (mode == Mode::Pace36) {
#ifdef GTA4_FOLD_BOX
            ++boxes.indexed;
            boxes.total += t;
            const auto arm = currentArm;
            auto *clock = timer.clockFor(frame);
            const bool eligible = !placebo && arm != box::Trial::Stock && clock &&
                type == D3DPT_TRIANGLELIST && !base && !min && !start && v && t;
            const HRESULT result = eligible ?
                fold8_box_v1(dev,v,t,clock,arm == box::Trial::Remove,&boxes) : original();
            if (FAILED(result)) fail("box_draw");
            return result;
#else
            ++focused;
            if (type != D3DPT_TRIANGLELIST || base || min || start || !v || !t ||
                !validation.program(dev, &checks)) return original();
            PackStream::Prepared now;
            if (!stream.prepare(dev, v, t, now, false)) {
                fail("prepare");
                return original();
            }
            if (!now.packed || !Pace::packed(elapsed)) return original();
            // The common P/B preparation above includes all source and
            // declaration checks. Only B binds, draws once and restores.
            const bool applied = stream.apply(dev, now);
            const HRESULT result = applied ? original() : D3DERR_INVALIDCALL;
            if (!stream.restore(dev, now)) {
                fail("restore");
                if (!stream.restore(dev, now)) return D3DERR_INVALIDCALL;
            }
            if (!applied) {
                fail("bind");
                return original();
            }
            if (FAILED(result)) fail("draw");
            else ++stream.stats.bound;
            return result;
#endif
        }
        if (mode == Mode::Pack) {
            const HRESULT result = original();
            if (FAILED(result) || !proof.draw(dev, type, start, t, true, base, min, v)) end(false);
            return result;
        }
#endif
        ++draws;
        bool candidate = type == D3DPT_TRIANGLELIST && !base && !min && !start;
        if (!candidate || !queue.fits(v, t)) flush();
        bool admitted;
        {
            BatchCpu::Span span(sample, &BatchCpu::admit);
            const void *layout = candidate ? validation.layout(dev, mode == Mode::Abba ? &checks : nullptr) : nullptr;
            admitted = layout && !broken && queue.add(dev, layout, v, t, boundVB, boundIB, &pending);
        }
        if (admitted) {
            boundVB = nullptr;
            boundIB = nullptr;
            phase = 1;
            if (mode != Mode::Check) return D3D_OK;
            const HRESULT result = original();
            if (FAILED(result)) fail("original");
            return result;
        }
        flush();
        const HRESULT hr = original();
        if (FAILED(hr) || (mode == Mode::Check && FAILED(submit(original)))) fail("indexed");
        return hr;
    }
    void present(uint32_t n, uint32_t hr, uint32_t count, bool called = true) {
        if (!active) return;
        std::lock_guard lock(gate);
        if (!active) return;
#ifdef GTA4_FOLD_ALPHA
        if (watching) { samples.poll(!called || hr!=D3D_OK); return; }
#endif
        if (mode == Mode::Post) {
            postCheckFrame.store(n && called && !hr && requested(n) ? n + 1 : 0,
                                 std::memory_order_release);
            return;
        }
        end(false);
#ifdef GTA4_FOLD_PACK_PROOF
        if (mode == Mode::Pack) {
            proof.reset(true);
            if (enabled || broken) {
                if (!broken && (!called || hr || pass != 4 || frame != n)) fail("incomplete");
                if (!broken)
                    __android_log_print(ANDROID_LOG_INFO, "FoldPackProof", "frame=%u passes=4 valid=1", n);
            }
            enabled = called && !hr && !broken && requested(n);
            pass = 0;
            frame = n + 1;
            return;
        }
#endif
        if (timings) {
            if (measuring && ((!missed && timedPass != 4) || attached)) fail("timing_end");
            if (phases && measuring && (!phaseEnded || frame != n)) ++errors;
            timer.poll(timings, phases);
            phaseDevice = nullptr;
            phaseEnded = false;
            backbuffer = 0;
            timedPass = 0;
            attached = false;
        }
#ifdef GTA4_FOLD_PACK_PROOF
        if (mode == Mode::Pace36) {
            presentPace(n, hr, count, called);
            return;
        }
#endif
        Stats stats;
        if (enabled) {
            std::lock_guard hold(resources);
            stats = cache.stats;
            cache.nextFrame();
        }
        if (measuring && mode == Mode::Abba) {
            if (!called) ++errors;
            if (window && (window->started != 4 || window->ended != 4 || cpu.invalid || n != frame ||
                           sampleThread != std::this_thread::get_id())) ++errors;
            uint64_t clock64 = 0;
            if (sample) {
                BatchCpu control;
                const auto start = control.now();
                for (int i = 0; i < 64; ++i) clock64 = control.now();
                if (control.invalid || clock64 < start || cpu.invalid || pass != 4 ||
                    n != frame || sampleThread != std::this_thread::get_id()) ++errors;
                else clock64 -= start;
            }
            std::fprintf(log, "%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%llu", n, elapsed/block,
                         unsigned(enabled), hr, count, focused, merged, focused-merged, errors,
                         checks.shaders, checks.streams, checks.fixed, checks.declarations,
                         (unsigned long long)stats.packNs);
            if (profileCpu) {
                std::fprintf(log, ",%u,%u,%llu,%llu,%llu,%llu,%llu,%llu,%u,%u,%u,%u,%u,%u,%u,%llu",
                             unsigned(sample != nullptr), sample ? cpu.reads : 0u, (unsigned long long)clock64,
                             (unsigned long long)cpu.admit, (unsigned long long)cpu.sources,
                             (unsigned long long)cpu.pack, (unsigned long long)cpu.upload,
                             (unsigned long long)cpu.send, cpu.single, cpu.rejected, cpu.unpacked,
                             cpu.noUpload, cpu.noBind, stats.hits, stats.carried,
                             (unsigned long long)stats.packed);
                std::fprintf(log, ",%u,%llu", unsigned(window.has_value()),
                             (unsigned long long)(window ? window->ns : 0));
                cpu = {};
            }
            std::fputc('\n', log);
            checks = {};
            if (++elapsed == total) { measuring = false; std::fflush(log); }
        }
        if (measuring && mode == Mode::Check) {
            if (!called || hr || pass != 4 || frame != n || broken) {
                std::fprintf(log, "# incomplete frame=%u passes=%u errors=%u\n", n, pass, errors);
                std::fflush(log);
                fail("frame");
            }
            measuring = false;
        }
        frame = n + 1;
        pass = focused = merged = errors = 0;
        if (!measuring && !broken && mode != Mode::On && elapsed < total && requested(n))
            measuring = true;
        if (mode == Mode::Check) postCheckFrame.store(measuring ? frame : 0, std::memory_order_release);
        if (phases) phaseActive.store(measuring, std::memory_order_release);
        const unsigned step = elapsed / block % 4;
        enabled = !broken && (mode == Mode::On ||
                  (measuring && (mode == Mode::Check || step == 1 || step == 2)));
        sample = profileCpu && enabled && elapsed % 10 == 0 ? &cpu : nullptr;
        window.reset();
        if (profileCpu && measuring && elapsed % 10 == 5) window.emplace();
        if (sample || window) sampleThread = std::this_thread::get_id();
    }
};
inline Submitter gpu;
template<class F> inline void resource(F f) {
    if (gpu.active.load(std::memory_order_relaxed)) gpu.update(f);
    else recorder.update(f);
}
} // namespace fold_batch
