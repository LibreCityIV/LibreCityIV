#include "batch_draw_mock.h"
#include <algorithm>
#include <chrono>
#include <iostream>
#include <string_view>

using D3DPRIMITIVETYPE = UINT;
using D3DRENDERSTATETYPE = UINT;
using DWORD = UINT;
using INT = int;
constexpr DWORD MAKEFOURCC(char a, char b, char c, char d) {
    return DWORD(a) | DWORD(b) << 8 | DWORD(c) << 16 | DWORD(d) << 24;
}
constexpr HRESULT D3DERR_NOTFOUND = -3, E_FAIL = -4;
constexpr UINT D3DMULTISAMPLE_NONE = 0, D3DISSUE_BEGIN = 2, D3DISSUE_END = 1;
constexpr UINT D3DBACKBUFFER_TYPE_MONO = 0;
HRESULT IDirect3DDevice9::GetBackBuffer(UINT, UINT, UINT, IDirect3DSurface9 **out) {
    ++rt.refs;
    *out = &rt;
    return D3D_OK;
}
constexpr UINT D3DZB_TRUE = 1, TRUE = 1, FALSE = 0, D3DFILL_SOLID = 3, D3DCULL_CW = 2;
constexpr UINT D3DCMP_LESSEQUAL = 4;
enum { D3DRS_ZENABLE, D3DRS_ZWRITEENABLE, D3DRS_ZFUNC, D3DRS_STENCILENABLE,
       D3DRS_ALPHABLENDENABLE, D3DRS_ALPHATESTENABLE, D3DRS_SCISSORTESTENABLE,
       D3DRS_CLIPPLANEENABLE, D3DRS_SRGBWRITEENABLE, D3DRS_FILLMODE, D3DRS_CULLMODE };

HRESULT IDirect3DDevice9::GetRenderTarget(UINT slot, IDirect3DSurface9 **out) {
    if (slot && !extraRT) return D3DERR_NOTFOUND;
    ++rt.refs;
    *out = &rt;
    return D3D_OK;
}
HRESULT IDirect3DDevice9::GetDepthStencilSurface(IDirect3DSurface9 **out) {
    ++ds.refs;
    *out = &ds;
    return D3D_OK;
}
HRESULT IDirect3DDevice9::GetRenderState(UINT name, UINT *out) {
    if (probe.hit(GetState)) return fault;
    assert(name < sizeof(states)/sizeof(*states));
    *out = states[name];
    return D3D_OK;
}
HRESULT IDirect3DDevice9::DrawPrimitive(UINT, UINT, UINT) { return D3D_OK; }

namespace fold_batch {
struct ShadowTimer {
    static inline UINT starts = 0, stops = 0, index = 0;
    void begin(IDirect3DDevice9 *, uint32_t frame, bool phases = false) {
        assert(starts == stops && frame == 9 + starts);
        index = phases ? 1 : 0;
        ++starts;
    }
    void mark(UINT n) { assert(index && n == index); ++index; }
    void end() { assert(stops + 1 == starts && (!index || index == 7)); ++stops; }
    void poll(FILE *out, FILE *extra) {
        assert(out && starts == stops);
        if (starts) assert(bool(extra) == bool(index));
    }
    void reset() {}
};
struct ShadowCheck {
    IDirect3DDevice9 *device = nullptr;
    static inline UINT passes = 0;
    bool begin(IDirect3DDevice9 *dev) { device = dev; return true; }
    bool bind() { assert(device && !device->clone); device->clone = true; return true; }
    bool restore() { assert(device && device->clone); device->clone = false; return true; }
    void reset() { assert(!device || !device->clone); device = nullptr; }
    bool finish(FILE *, UINT frame, UINT pass, UINT draws, UINT groups, UINT saved) {
        ++passes;
        assert(device && !device->clone && frame == 9 && pass == passes);
        assert(draws == 3 && groups == 1 && saved == 2);
        return true;
    }
};
}
#include "fold8_submit.h"

static void marker(const char *name, const char *value = "") {
    FILE *f = std::fopen(name, "w");
    assert(f && std::fputs(value, f) >= 0 && !std::fclose(f));
}

// Drive the same before / defer / D3D9 / bound sequence as the bridge. The original
// fixture's queue holds the test inputs alive like the game object registry.
struct Pass : Scene {
    Submitter submit;
    UINT skippedI = 0, skippedV = 0;
    size_t beforeI = 0, beforeV = 0;
    Pass(const char *mode = "on\n") {
        marker("fold-gpu", mode);
        submit.start(".");
        assert(submit.active && !submit.inside);
        populate();
        submit.update([&](Cache &c) { c = std::move(cache); });
    }
    ~Pass() { submit.close(); }
    void clearPass(IDirect3DDevice9 *target) {
        Submitter::Dispatch guard(submit, "dev_clear");
        submit.begin(target);
    }
    void begin() {
        clearPass(&dev);
        assert(submit.inside && dev.refs == 2);
    }
    bool indices(IDirect3DIndexBuffer9 *ib) {
        Submitter::Dispatch guard(submit, "dev_set_indices");
        if (submit.deferIndices(&dev, ib)) { ++skippedI; return true; }
        beforeI = dev.draws.size();
        HRESULT hr = dev.SetIndices(ib);
        submit.bound(&dev, SUCCEEDED(hr) && ib, nullptr, ib);
        assert(SUCCEEDED(hr));
        return false;
    }
    bool stream(IDirect3DVertexBuffer9 *vb, UINT slot = 0, UINT off = 0, UINT stride = 36) {
        Submitter::Dispatch guard(submit, "dev_set_stream_source");
        if (submit.deferStream(&dev, slot, vb, off, stride)) { ++skippedV; return true; }
        beforeV = dev.draws.size();
        HRESULT hr = dev.SetStreamSource(slot, vb, off, stride);
        submit.bound(&dev, SUCCEEDED(hr) && !slot && vb && !off && stride == 36, vb);
        assert(SUCCEEDED(hr));
        return false;
    }
    void bind(UINT n) {
        const auto &src = queue.items[n].src;
        indices(src.ib.p);
        stream(src.vb.p);
    }
    void draw(UINT n, INT base = 0) {
        bind(n);
        Submitter::Dispatch guard(submit, "dev_draw_indexed_primitive");
        const auto &item = queue.items[n];
        assert(!submit.indexed(&dev, D3DPT_TRIANGLELIST, base, 0, item.vertices, 0, item.triangles));
    }
    void barrier(const char *op) {
        Submitter::Dispatch guard(submit, op);
        // No operation after before() is needed to trigger submission.
    }
};

static void off() {
    Submitter s;
    IDirect3DDevice9 d;
    auto inactive = [&] {
        s.start(".");
        s.begin(&d);
        s.update([](Cache &) { assert(false); });
        s.present(8, 0, 0);
        assert(!s.active && !s.inside && d.refs == 1 && !d.probe.live && d.draws.empty());
    };
    inactive();
    marker("fold-gpu", "on-extra");
    inactive();
    marker("fold-gpu", "on");
    marker("fold-watch");
    inactive();
    assert(!unlink("fold-watch"));
    recorder.active = true;
    inactive();
    recorder.active = false;
    assert(!unlink("fold-gpu"));
}

static void post_only() {
    Submitter s;
    marker("fold-gpu", "post");
    s.start(".");
    marker("fold-measure");
    s.present(8, 0, 0, false);
    assert(!s.postCheckFrame && s.active);
    for (UINT n : {16u, 24u}) {
        s.present(n, 0, 0);
        assert(!s.inside && s.postCheckFrame == n + 1);
        {
            Submitter::Dispatch draw(s, "dev_draw_primitive");
            auto blocked = [&] { assert(!s.comparePost(n + 1, [] { assert(false); return true; })); };
            s.query(42, D3DISSUE_BEGIN);
            blocked();
            s.query(42, D3DISSUE_END);
            s.stateBlock(true);
            blocked();
            s.stateBlock(false);
            { Submitter::Dispatch other(s, "query_issue"); blocked(); }
            assert(!s.comparePost(n + 1, [] { return false; }));
            assert(s.comparePost(n + 1, [] { return true; }));
        }
        s.present(n + 1, 0, 0);
        assert(!s.postCheckFrame);
        if (n == 16) marker("fold-measure");
    }
    s.close();
    assert(unlink("fold-measure") && errno == ENOENT);
    assert(!unlink("fold-gpu"));
}

static void barriers() {
    Pass p;
    p.begin();
    p.draw(0); p.draw(1); p.draw(2);
    assert(p.dev.draws.empty() && p.skippedI == 2 && p.skippedV == 2);
    assert(p.dev.probe.calls[BindV] == 1 && p.dev.probe.calls[BindI] == 1);
    p.barrier("set_shader_const_f");
    assert(p.dev.draws == combined && p.submit.inside);
    assert(p.dev.vb->id == 3 && p.dev.ib->id == 3);
    for (auto op : {"set_shader_const_i", "set_shader_const_b", "sync_shader_consts", "unknown"}) {
        p.dev.draws.clear();
        p.draw(0);
        p.barrier(op);
        assert(p.dev.draws.size() == 1 && p.dev.draws.front() == originals.front());
    }
    p.dev.draws.clear();
    p.draw(0); p.draw(1); p.draw(2, 1);
    const std::vector<Call> expected{{packedID,packedID,7,3}, {3,3,3,1,1}};
    assert(p.dev.draws == expected);
    assert(p.dev.vb->id == 3 && p.dev.ib->id == 3);
    p.dev.draws.clear();
    p.draw(0); p.draw(1); p.draw(2);
    assert(p.dev.draws.empty());
    p.barrier("dev_set_render_target");
    assert(!p.submit.inside && p.dev.draws == combined);
    p.begin();
    p.dev.states[D3DRS_ALPHABLENDENABLE] = TRUE;
    p.draw(0);
    assert(p.dev.draws.size() == 2 && p.dev.draws.back() == originals[0]);
    p.barrier("dev_set_depth_stencil_surface");
    assert(!p.submit.inside);
}

static void validation() {
    Pass p;
    p.begin();
    auto &d = p.dev;
    const auto &calls = d.probe.calls;
    auto admitted = [&](bool yes) {
        d.draws.clear();
        p.draw(0);
        assert(d.draws.empty() == yes);
        p.barrier("set_shader_const_f");
        assert(d.draws == std::vector<Call>{originals[0]});
    };
    for (auto op : {"dev_set_texture", "dev_set_sampler_state", "dev_set_texture_stage_state",
                    "dev_set_vertex_declaration", "dev_set_fvf"}) {
        d.draws.clear();
        p.draw(0); p.draw(1);
        assert(d.draws.empty());
        p.barrier(op);
        assert(d.draws.size() == 1 && d.draws.front().vb == packedID);
    }
    admitted(true);
    assert(calls[GetVS] == 1 && calls[GetPS] == 1 && calls[GetDecl] == 3);
    assert(calls[GetState] == 11 && calls[GetExtra] == 15 && calls[GetFreq] == 1);
    assert(!calls[GetV] && !calls[GetI]);
    // An interrupted physical pair must go back through the device.
    p.bind(0);
    p.barrier("set_shader_const_i");
    {
        Submitter::Dispatch guard(p.submit, "dev_draw_indexed_primitive");
        assert(!p.submit.indexed(&d, D3DPT_TRIANGLELIST, 0, 0, 3, 0, 1));
    }
    assert(calls[GetV] == 1 && calls[GetI] == 1);
    p.barrier("set_shader_const_i");
    for (UINT &state : d.states) {
        p.barrier("dev_set_render_state");
        state ^= 1;
        admitted(false); admitted(false);
        p.barrier("dev_set_render_state");
        state ^= 1;
        admitted(true);
    }
    assert(calls[GetVS] == 1 && calls[GetExtra] == 15 && calls[GetDecl] == 3);
    for (auto *shader : {&d.vs, &d.ps}) {
        const auto op = shader == &d.vs ? "dev_set_vertex_shader" : "dev_set_pixel_shader";
        p.barrier(op);
        shader->digest ^= 1;
        admitted(false);
        p.barrier("dev_set_vertex_declaration");
        admitted(false);
        p.barrier(op);
        shader->digest ^= 1;
        admitted(true);
    }
    p.barrier("dev_set_fvf");
    d.layout = nullptr;
    admitted(false);
    p.barrier("dev_set_vertex_declaration");
    d.layout = &d.declaration;
    admitted(true);
    p.barrier("dev_set_stream_source_freq");
    d.frequency = 2;
    admitted(false);
    p.barrier("dev_set_stream_source_freq");
    d.frequency = 1;
    admitted(true);
    p.stream(p.queue.items[0].src.vb.p, 1);
    admitted(false);
    p.stream(nullptr, 1);
    admitted(true);
    for (Op fail : {GetVS, GetPS, GetDecl, GetFreq, GetExtra, GetState}) {
        p.barrier("unknown");
        d.probe.fail = fail;
        d.probe.occurrence = calls[fail] + 1;
        admitted(false);
        assert(calls[fail] == d.probe.occurrence);
        p.barrier("unknown");
        admitted(true);
    }
}

static void partial_bindings() {
    const std::vector<Call> pair{{packedID,packedID,7,3}};
    for (bool both : {false, true}) {
        Pass p;
        p.begin();
        p.draw(0); p.draw(1);
        const auto &next = p.queue.items[2].src;
        assert(p.indices(next.ib.p));
        if (both) assert(p.stream(next.vb.p));
        assert(p.dev.draws.empty());
        p.barrier("dev_get_indices");
        assert(p.dev.draws == pair && p.dev.ib->id == 3 && p.dev.vb->id == (both ? 3u : 2u));
        p.barrier("dev_get_stream_source");
        assert(p.dev.draws == pair);
    }
    // The device must see the previous group before a null binding or a
    // change to a different stream. A flush in bound() would be too late.
    for (int kind = 0; kind < 5; ++kind) {
        Pass p;
        p.begin();
        p.draw(0); p.draw(1);
        const auto &next = p.queue.items[2].src;
        if (kind == 0) {
            assert(!p.indices(nullptr) && p.beforeI == 1);
            assert(!p.dev.ib && p.dev.vb->id == 2);
        } else {
            assert(p.indices(next.ib.p));
            if (kind == 1) {
                assert(!p.stream(nullptr, 0, 0, 0) && !p.dev.vb);
            } else if (kind == 2) {
                assert(!p.stream(next.vb.p, 1));
                assert(p.dev.extraVB == next.vb.p && p.dev.vb->id == 2);
            } else {
                UINT offset = kind == 3 ? 4 : 0, stride = kind == 4 ? 52 : 36;
                assert(!p.stream(next.vb.p, 0, offset, stride));
                assert(p.dev.vb == next.vb.p && p.dev.offset == offset && p.dev.stride == stride);
            }
            assert(p.beforeV == 1 && p.dev.ib->id == 3);
        }
        p.barrier("dev_set_render_target");
        assert(p.dev.draws == pair);
    }
}

static void deferred_failures_and_limits() {
    std::fputs("Injecting one failed Draw and one failed deferred SetIndices (expected diagnostics)\n", stderr);
    for (Op fail : {BindV, BindI, Draw}) {
        Pass p;
        p.begin();
        p.draw(0); p.draw(1); p.draw(2);
        p.dev.probe.fail = fail;
        p.dev.probe.occurrence = p.dev.probe.calls[fail] + 1;
        p.barrier("dev_set_render_target");
        assert(p.dev.draws == (fail == Draw ? combined : originals));
        assert(p.dev.vb->id == 3 && p.dev.ib->id == 3);
    }
    {
        Pass p;
        p.begin();
        p.draw(0);
        p.bind(1);
        p.dev.probe.fail = BindI;
        p.dev.probe.occurrence = p.dev.probe.calls[BindI] + 1;
        p.barrier("dev_get_indices");
        assert(p.dev.draws.size() == 1 && p.dev.draws.front() == originals[0]);
        assert(p.dev.ib->id == 1 && p.dev.vb->id == 2);
        p.draw(2); // Broken submissions must pass through immediately.
        assert(p.dev.draws.size() == 2 && p.dev.draws.back() == originals[2]);
    }
    Pass p;
    p.begin();
    for (UINT n = 0; n < 64; ++n) p.draw(0);
    p.draw(1); // The next pair must survive flushing the full queue.
    p.barrier("set_shader_const_f");
    const std::vector<Call> expected{{packedID,packedID,192,64}, originals[1]};
    assert(p.dev.draws == expected && p.dev.vb->id == 2 && p.dev.ib->id == 2);
}

static void gates() {
    Pass p;
    auto rejected = [&] { p.clearPass(&p.dev); assert(!p.submit.inside); };
    // A worker is between the bridge's outer guard and the actual setter.
    // The Clear must decline batching, without blocking on the other call.
    {
        Submitter::Dispatch overlap(p.submit, "dev_set_indices");
        std::thread([&] { rejected(); }).join();
    }
    p.dev.extraRT = true;
    rejected();
    p.dev.extraRT = false;
    p.dev.ds.desc.Width = 512;
    rejected();
    p.dev.ds.desc.Width = 1024;
    p.dev.rt.desc.MultiSampleType = 1;
    rejected();
    p.dev.rt.desc.MultiSampleType = 0;
    p.begin();
    p.draw(0); p.draw(1); p.draw(2);
    p.barrier("query_issue");
    assert(!p.submit.inside && p.dev.draws == combined);
    p.submit.query(17, D3DISSUE_BEGIN);
    p.submit.query(18, D3DISSUE_BEGIN);
    p.submit.query(17, D3DISSUE_END);
    rejected();
    p.submit.query(18, D3DISSUE_END);
    p.begin();
    p.draw(0);
    p.barrier("dev_begin_state_block");
    assert(!p.submit.inside && p.dev.draws.back() == originals[0]);
    p.submit.stateBlock(true);
    rejected();
    p.submit.stateBlock(false);
    p.begin();
    p.draw(1);
    std::thread([&] { p.barrier("dev_set_indices"); }).join();
    assert(!p.submit.inside && p.dev.draws.back() == originals[1]);
}

static void device_change() {
    Scene other;
    other.select(4);
    Pass p;
    p.begin();
    p.draw(0); p.draw(1); p.draw(2);
    {
        Submitter::Dispatch guard(p.submit, "dev_set_indices");
        assert(!p.submit.deferIndices(&other.dev, other.dev.ib));
        assert(!other.dev.SetIndices(other.dev.ib));
        p.submit.bound(&other.dev, true, nullptr, other.dev.ib);
        assert(p.dev.draws == combined && other.dev.draws.empty());
        assert(p.dev.vb->id == 3 && p.dev.ib->id == 3);
    }
    p.draw(1);
    p.bind(2);
    {
        Submitter::Dispatch guard(p.submit, "dev_draw_indexed_primitive");
        assert(!p.submit.indexed(&other.dev, D3DPT_TRIANGLELIST, 0, 0, 3, 0, 1));
        assert(p.dev.draws.size() == 2 && p.dev.draws.back() == originals[1]);
        assert(p.dev.vb->id == 3 && p.dev.ib->id == 3);
        assert(other.dev.draws.size() == 1 && other.dev.draws[0].vb == 4);
    }
    p.barrier("dev_set_render_target");
    p.clearPass(&other.dev);
    assert(p.submit.inside && p.dev.refs == 1 && other.dev.refs == 2);
    p.submit.update([](Cache &c) { assert(!c.sourceBytes() && !c.packedBytes()); });
    p.submit.reset();
    assert(!p.submit.inside && other.dev.refs == 1);
}

static void check_mode(bool called = true) {
    Pass p("check");
    marker("fold-measure");
    p.submit.present(8, 0, 0);
    for (UINT n = 0; n < 4; ++n) {
        p.dev.draws.clear();
        p.begin();
        p.draw(0); p.draw(1); p.draw(2);
        assert(p.dev.draws == originals && !p.skippedV && !p.skippedI);
        p.barrier("dev_set_render_target");
        Call clone = combined[0];
        clone.clone = true;
        assert(p.dev.draws.size() == 4 && p.dev.draws.back() == clone && !p.dev.clone);
    }
    assert(ShadowCheck::passes == 4);
    p.submit.present(9, 0, 12, called);
    p.clearPass(&p.dev);
    assert(!p.submit.inside);
}

static void abba(bool benchCpu = false) {
    const bool timed = !access("fold-timestamps", F_OK);
    const bool phases = timed && !access("fold-phases", F_OK);
    Pass p("abba");
    assert(!p.submit.phaseActive);
    p.submit.changingTarget(&p.dev, &p.dev.rt);
    marker("fold-measure");
    p.submit.present(8, 0, 0);
    uint64_t durations[1200]{};
    BatchCpu clock;
    const UINT repeats = benchCpu ? 42 : 1;
    for (UINT n = 0; n < 1200; ++n) {
        const auto start = benchCpu ? clock.now() : 0;
        const UINT block = (n / 150) % 4;
        assert(p.submit.phaseActive == phases);
        p.submit.changingTarget(&p.dev, &p.dev.rt);
        bool enabled = block == 1 || block == 2;
        for (UINT cascade = 0; cascade < 4; ++cascade) {
            p.clearPass(&p.dev);
            assert(p.submit.inside == enabled);
            assert(ShadowTimer::starts == (timed ? n + 1 : 0));
            for (UINT group = 0; group < repeats; ++group) {
                p.dev.draws.clear();
                UINT skippedV = p.skippedV, skippedI = p.skippedI;
                for (UINT i = 0; i < 3; ++i) {
                    if (enabled) p.draw(i);
                    else {
                        p.bind(i);
                        Submitter::Dispatch guard(p.submit, "dev_draw_indexed_primitive");
                        assert(!p.dev.DrawIndexedPrimitive(D3DPT_TRIANGLELIST, 0, 0,
                                                           originals[i].vertices, 0, originals[i].triangles));
                    }
                }
                assert(p.skippedV == skippedV + 2*enabled && p.skippedI == skippedI + 2*enabled);
                p.barrier(group+1 == repeats ? "dev_set_render_target" : "set_shader_const_f");
                assert(p.dev.draws == (enabled ? combined : originals));
            }
            assert(ShadowTimer::stops == (timed ? n : 0));
            p.submit.changingTarget(&p.dev, &p.dev.rt);
            assert(ShadowTimer::stops == (timed ? n + (cascade == 3 && !phases) : 0));
        }
        if (phases) p.submit.beforePresent(&p.dev, 9 + n);
        if (benchCpu) durations[n] = clock.now() - start;
        p.submit.present(9 + n, 0, 12*repeats);
    }
    if (benchCpu) {
        assert(!clock.invalid);
        for (auto ns : durations) std::printf("%llu\n", (unsigned long long)ns);
    }
    assert(!p.submit.phaseActive);
    p.clearPass(&p.dev);
    assert(!p.submit.inside);
}

// Single-threaded guard cost outside a shadow pass. Both paths use today's
// Submitter. The reference reproduces just the former atomic predicate in
// isolation, with no overlapping Clear, driver call or live D3D9 resources.
static void guard_bench() {
    using namespace std::chrono;
    constexpr int calls = 2000000, rounds = 8;
    auto median = [](double (&values)[rounds]) {
        std::sort(values, values + rounds);
        return (values[rounds / 2 - 1] + values[rounds / 2]) * 0.5;
    };
    std::puts("active,rounds,calls_per_round,reference_ns,dispatch_ns,paired_delta_ns");
    for (bool active : {false, true}) {
        Submitter submit;
        submit.active.store(active);
        double times[2][rounds], delta[rounds];
        for (int i = 0; i < rounds; ++i) {
            for (int j = 0; j < 2; ++j) {
                const int current = (j + i) % 2; // alternate AB and BA
                auto start = steady_clock::now();
                if (current) {
                    for (int k = 0; k < calls; ++k) {
                        Submitter::Dispatch guard(submit, "dev_set_indices");
                        __asm__ volatile("" ::: "memory");
                    }
                } else {
                    for (int k = 0; k < calls; ++k) {
                        std::unique_lock<std::recursive_mutex> guard;
                        if (submit.inside.load(std::memory_order_acquire))
                            guard = submit.before("dev_set_indices");
                        __asm__ volatile("" ::: "memory");
                    }
                }
                times[current][i] = duration<double, std::nano>(steady_clock::now() - start).count() / calls;
            }
            delta[i] = times[1][i] - times[0][i];
        }
        std::printf("%d,%d,%d,%.3f,%.3f,%.3f\n", active, rounds, calls,
                    median(times[0]), median(times[1]), median(delta));
        assert(submit.active == active && !submit.inside);
    }
}

// The v1 trace contains signatures and state, never the source geometry.
// Empty the geometry cache so a flush always emits the original calls.
// An indexed call is pending iff the pass validator actually admitted it.
static void replay() {
    Pass p;
    p.dev.replay = true;
    p.submit.update([](Cache &c) { c.reset(); });
    Scene snapshot;
    snapshot.select(1);
    auto &ref = snapshot.dev;
    std::optional<bool> previous;
    UINT old[None]{}, total = 0, accepted = 0, passes = 0;
    std::string op;
    while (std::cin >> op) {
        if (op == "begin") {
            assert(!p.submit.inside);
            p.begin();
            ++passes;
            previous.reset();
        } else if (op == "end") {
            p.barrier("dev_set_render_target");
            assert(!p.submit.inside && p.dev.draws.size() == total);
        } else if (op == "dev_set_indices") {
            p.indices(p.queue.items[0].src.ib.p);
        } else if (op == "dev_set_stream_source") {
            UINT bound, offset, stride;
            std::cin >> bound >> offset >> stride;
            p.stream(bound ? p.queue.items[0].src.vb.p : nullptr, 0, offset, stride);
            if (!bound || offset || stride != 36) previous.reset();
        } else if (op == "dev_draw_indexed_primitive") {
            UINT vertices, triangles;
            std::cin >> vertices >> triangles >> ref.offset >> ref.stride
                     >> ref.vs.length >> ref.vs.digest >> ref.ps.length >> ref.ps.digest;
            for (auto &v : ref.states) std::cin >> v;
            assert(std::cin && p.submit.inside);
            // Full query after every draw is the oracle. Also count its
            // getters under the former all-or-nothing invalidation rule.
            const auto &calls = ref.probe.calls;
            UINT before[None];
            std::copy_n(calls, None, before);
            const bool fresh = target(&ref).layout && ShadowState::states(&ref);
            if (!previous) {
                for (int i = 0; i < None; ++i) old[i] += calls[i] - before[i];
                previous = fresh;
            }
            assert(*previous == fresh);
            p.dev.vs = ref.vs;
            p.dev.ps = ref.ps;
            std::copy_n(ref.states, 11, p.dev.states);
            Submitter::Dispatch guard(p.submit, op);
            assert(!p.submit.indexed(&p.dev, D3DPT_TRIANGLELIST, 0, 0, vertices, 0, triangles));
            ++total;
            assert((p.dev.draws.size() < total) == fresh);
            accepted += fresh;
        } else {
            p.barrier(op.c_str());
            if (op != "set_shader_const_f" && op != "set_shader_const_i" &&
                op != "set_shader_const_b" && op != "sync_shader_consts") previous.reset();
        }
    }
    assert(std::cin.eof() && passes == 4 && total && accepted && !p.submit.inside);
    std::cout << total << ',' << accepted;
    for (Op k : {GetVS, GetPS, GetDecl, GetFreq, GetExtra, GetState})
        std::cout << ',' << old[k] << ',' << p.dev.probe.calls[k];
    std::cout << '\n';
}

int main(int argc, char **argv) {
    if (argc == 2 && std::string_view(argv[1]) == "--bench-cpu") {
        abba(true);
        return 0;
    }
    if (argc == 2 && std::string_view(argv[1]) == "--replay") {
        replay();
        return 0;
    }
    if (argc == 2 && std::string_view(argv[1]) == "--skip") {
        check_mode(false);
        Pass p("abba");
        marker("fold-measure");
        p.submit.present(8, 0, 0);
        p.submit.present(9, 0, 12, false);
        return 0;
    }
    if (argc == 2 && std::string_view(argv[1]) == "--bench") {
        guard_bench();
        return 0;
    }
    off();
    post_only();
    validation();
    barriers();
    partial_bindings();
    deferred_failures_and_limits();
    gates();
    device_change();
    check_mode();
    abba();
    std::puts("PASS: FoldBatch deferred bindings, barriers, errors, RT, query, thread, device, check and ABBA");
}
