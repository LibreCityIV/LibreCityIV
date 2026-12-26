#include "batch_draw_mock.h"

static void layout_lookups() {
    Scene s;
    s.populate();
    auto &c = s.cache;
    auto &q = s.queue;
    const auto *decl = &s.dev.declaration;
    const auto &src = q.items[0].src;
    DrawQueue run;
    UINT perDraw = 0, perGroup = 0;
    for (UINT n = 1; n <= 64; ++n) {
        assert(run.add(&s.dev, decl, 3, 1, src.vb.p, src.ib.p));
        if (n == 1) {
            assert(!run.resolve(c) && !c.stats.layoutLookups);
            continue;
        }
        // The recorder still validates the layout separately for each draw.
        // Both paths must reuse exactly the same geometry in the same cache.
        const auto start = c.stats.layoutLookups;
        for (UINT j = 0; j < n; ++j) c.draw(decl, src.vb.p, src.ib.p, 3, 1);
        const auto *expected = c.finish();
        const auto middle = c.stats.layoutLookups;
        assert(expected && run.resolve(c) == expected);
        perDraw += middle - start;
        perGroup += c.stats.layoutLookups - middle;
        assert(middle - start == n && c.stats.layoutLookups == middle + 1);
    }
    assert(perDraw == 2079 && perGroup == 63);
    std::printf("PASS: FoldBatch layout lookups %u -> %u in groups of 2..64\n", perDraw, perGroup);

    const auto *old = q.resolve(c);
    assert(old);
    c.retire(s.declaration);
    assert(!q.resolve(c) && c.stats.missingLayout == 3);
    c.create(s.declaration, decl, Kind::Vertex, 36);
    assert(!q.resolve(c) && c.stats.missingLayout == 6);
    assert(!q.send(&s.dev, nullptr, s.merged) && !s.merged && s.dev.draws == originals);
    s.restored();
    c.create(s.declaration, decl, Kind::Layout, 0);
    const auto *fresh = q.resolve(c);
    assert(fresh && fresh != old);
    c.lock(5, true); // Retire the middle index buffer despite a warm packed hit.
    assert(!q.resolve(c) && c.stats.missingIB == 1);
}

static void upload_and_reuse() {
    Scene s;
    s.populate();
    auto &d = s.dev;
    const Packed *p = s.queue.resolve(s.cache);
    assert(!s.cache.stats.packNs); // Ordinary submission has no per-group timer.
    assert(p && !p->upload && !s.queue.send(&d, p, s.merged) && s.merged);
    assert(d.draws == combined && p->upload);
    s.restored();
    std::vector<uint8_t> vertices;
    for (auto call : originals) vertices.insert(vertices.end(), call.vertices * 36, uint8_t(call.vb));
    const uint16_t indices[] = {2,0,1, 5,3,4,6,4,5, 9,7,8};
    assert(p->upload->vb.p->bytes == vertices && p->upload->ib.p->bytes.size() == sizeof(indices));
    assert(!std::memcmp(p->upload->ib.p->bytes.data(), indices, sizeof(indices)));
    s.cache.nextFrame();
    assert(s.queue.resolve(s.cache) == p && s.cache.stats.carried == 1);
    d.draws.clear();
    assert(!s.queue.send(&d, p, s.merged) && s.merged && d.draws == combined);
    for (Op op : {CreateV, CreateI, LockV, LockI, UnlockV, UnlockI}) assert(d.probe.calls[op] == 1);
    s.restored();
    s.queue.clear();
    assert(!s.queue.count && !s.queue.layout && !s.queue.vertices && !s.queue.triangles);
    assert(d.probe.live == 4);
    s.cache.reset();
    assert(d.probe.live == 2);
}

static void fallback() {
    for (Op op : {CreateV, CreateI, LockV, LockI, NullV, NullI, UnlockV, UnlockI, BindV, BindI}) {
        Scene s;
        s.populate();
        auto &d = s.dev;
        BatchCpu cpu;
        const Packed *p = s.queue.resolve(s.cache, false, &cpu);
        d.probe.fail = op;
        assert(p && !s.queue.send(&d, p, s.merged, false, &cpu) && !s.merged && d.draws == originals);
        s.restored();
        const bool uploaded = op == BindV || op == BindI;
        assert(!cpu.invalid && cpu.reads == 7 && !cpu.unpacked && !cpu.rejected);
        assert(cpu.noBind == uploaded && cpu.noUpload == !uploaded);
        assert(bool(p->upload) == uploaded && d.probe.live == (uploaded ? 10u : 8u));
        d.draws.clear();
        assert(!s.queue.send(&d, p, s.merged) && s.merged && d.draws == combined);
        s.restored();
    }
}

static void rejected_queues() {
    // Both sides of the bad item can form independent runs in the recorder.
    // Submission must neither pack those runs nor keep them warm on fallback.
    for (UINT bad : {0, 2, 4}) for (bool warm : {false, true}) for (bool missing : {true, false}) {
        Scene s;
        s.populate();
        Cache &c = s.cache;
        DrawQueue q;
        std::vector<Call> expected;
        const auto *decl = &s.dev.declaration;
        if (missing) c.lock(3, true);
        else {
            uint8_t shortVB[36]{};
            s.publish(3, Kind::Vertex, s.queue.items[2].src.vb.p, shortVB, sizeof(shortVB));
        }
        for (UINT n = 0; n < 5; ++n) {
            const UINT i = n == bad ? 2 : n % 2;
            const auto &item = s.queue.items[i];
            const auto &src = item.src;
            expected.push_back(originals[i]);
            assert(q.add(&s.dev, decl, item.vertices, item.triangles, src.vb.p, src.ib.p));
            if (warm) c.draw(decl, src.vb.p, src.ib.p, item.vertices, item.triangles);
        }
        const auto reject = [&] {
            const auto before = c.packedBytes();
            const auto old = c.stats;
            BatchCpu cpu;
            const auto *p = q.resolve(c, false, &cpu);
            assert(!cpu.invalid && cpu.reads == 2 && cpu.rejected == 1 && !cpu.unpacked);
            assert(!cpu.pack && !cpu.send && !cpu.upload);
            assert(!p);
            const auto &now = c.stats;
            assert(now.focused == old.focused + 5 && now.layoutLookups == old.layoutLookups + 1);
            assert(now.missing == old.missing + missing && now.missingVB == old.missingVB + missing);
            assert(now.invalid == old.invalid + !missing && c.packedBytes() == before);
            assert(now.groups == old.groups && now.draws == old.draws && now.packNs == old.packNs);
            assert(now.packed == old.packed && now.hits == old.hits && now.reused == old.reused);
            assert(!now.carried && !now.carryBytes && !now.repeatDraws && !now.limit);
            return p;
        };
        if (warm) {
            c.finish();
            assert(c.stats.groups == (bad == 2 ? 2u : 1u) && c.stats.draws == 4);
            reject(); // An in-frame hit would inflate repeat savings.
            c.nextFrame();
        }
        assert(!q.send(&s.dev, reject(), s.merged) && !s.merged && s.dev.draws == expected);
        s.restored();
        c.nextFrame();
        assert(!c.packedBytes());
    }
}

static void failures() {
    for (Op op : {GetV, GetI, Draw, BindV, BindI}) {
        Scene s;
        s.populate();
        auto &d = s.dev;
        d.probe.fail = op;
        const bool restoreFailure = op == BindV || op == BindI;
        d.probe.occurrence = restoreFailure ? 2 : 1;
        HRESULT hr = s.queue.send(&d, s.queue.resolve(s.cache), s.merged);
        if (op == GetV || op == GetI) {
            assert(FAILED(hr) && !s.merged && d.draws.empty());
        } else {
            assert(hr == fault && s.merged == restoreFailure && d.draws == combined);
            assert(d.probe.calls[BindV] == 2 && d.probe.calls[BindI] == 2);
        }
        if (!restoreFailure) s.restored();
        else if (op == BindV) assert(d.ib->id == savedID);
        else assert(d.vb->id == savedID && d.offset == 12 && d.stride == 52);
    }
    for (Op op : {BindV, BindI, Draw}) {
        Scene s;
        s.populate();
        s.dev.probe.fail = op;
        s.dev.probe.occurrence = 2;
        assert(s.queue.send(&s.dev, nullptr, s.merged) == fault && !s.merged);
        const auto stop = originals.begin() + (op == Draw ? 2 : 1);
        assert(s.dev.draws == std::vector<Call>(originals.begin(), stop));
        s.restored();
    }
}

static void admission() {
    Scene s;
    auto &d = s.dev;
    auto &q = s.queue;
    auto *layout = &s.dev.declaration;
    assert(!q.send(&d, nullptr, s.merged) && !s.merged && d.draws.empty() && !d.probe.calls[GetV]);
    assert(!q.add(&d, layout, 3, 1));
    s.select(1, 4);
    assert(!q.add(&d, layout, 3, 1));
    s.select(1, 0, 52);
    assert(!q.add(&d, layout, 3, 1));
    s.select(1);
    assert(!q.add(&d, nullptr, 3, 1) && !q.fits(0,1) && !q.fits(1,0) && !q.fits(65537,1));
    assert(q.fits(65536, (16u<<20)/6) && !q.fits(1, (16u<<20)/6 + 1));
    assert(q.add(&d, layout, 3, 1) && !q.add(&d, &s, 3, 1) && !q.fits(65534, 1));
    assert(!q.resolve(s.cache));
    UINT binds = d.probe.calls[BindV] + d.probe.calls[BindI];
    assert(!q.send(&d, nullptr, s.merged) && !s.merged && d.draws.size() == 1 && d.draws[0] == originals[0]);
    assert(binds == d.probe.calls[BindV] + d.probe.calls[BindI]);
    for (UINT n = 1; n < 64; ++n) assert(q.add(&d, layout, 3, 1));
    assert(!q.add(&d, layout, 3, 1) && q.count == 64);
    q.clear();
    assert(d.vb->refs == 1 && d.ib->refs == 1);
}

int main() {
    admission();
    layout_lookups();
    upload_and_reuse();
    fallback();
    rejected_queues();
    failures();
    std::puts("PASS: FoldBatch mock D3D9 upload, rebind, ordered fallback, failure handling and reuse");
}
