// Isolated CPU cache. The byte addresses below only serve as stable object IDs.
#include "fold8_batch.h"
#include <array>
#include <cassert>
#include <cstdio>
#include <utility>

using UINT = uint32_t;
constexpr bool FAILED(int hr) { return hr < 0; }
namespace fold_trace {
static uint64_t now() { static uint64_t t = 0; return ++t; }
}
#include "recorder.inc"

using namespace fold_batch;
enum : uint32_t { L = 1, Other, VA, IA, VB, IB };
static uint8_t object[16386];

// DXVK only publishes the size on the null-buffer query.
struct Shader {
    UINT length, queries = 0, copies = 0;
    int queryResult = 0, copyResult = 0;
    int GetFunction(void *dst, UINT *size) {
        if (!dst) {
            ++queries;
            *size = length;
            return queryResult;
        }
        ++copies;
        if (*size < length || length > 448 || copyResult) return -1;
        for (UINT i = 0; i < length; ++i) static_cast<uint8_t *>(dst)[i] = uint8_t(i*37 + 11);
        return 0;
    }
};

static void shaders() {
    constexpr uint64_t pixel = 0xf4dc528a267bcc81ull, vertex = 0xefc30dca79631865ull;
    Shader ps{156}, vs{448};
    assert(matches(&ps, 156, pixel) && ps.queries == 1 && ps.copies == 1);
    assert(matches(&vs, 448, vertex) && vs.queries == 1 && vs.copies == 1);
    assert(!matches(&ps, 156, vertex));
    for (UINT n : {0, 155, 157, 448, 449}) {
        Shader mismatch{n};
        assert(!matches(&mismatch, 156, pixel) && mismatch.queries == 1 && !mismatch.copies);
    }
    Shader failed{156};
    failed.queryResult = -1;
    assert(!matches(&failed, 156, pixel) && !failed.copies);
    failed.queryResult = 0;
    failed.copyResult = -1;
    assert(!matches(&failed, 156, pixel) && failed.copies == 1);
    Shader oversized{449};
    assert(!matches(&oversized, 449, pixel) && !oversized.copies);
    assert(!matches<Shader>(nullptr, 156, pixel));
}

struct Scene {
    Cache c;
    std::array<uint8_t, 4*36> a{}, b{};
    uint16_t ia[3] = {2, 0, 1}, ib[6] = {3, 2, 0, 3, 1, 2};

    void load(uint32_t id, Kind kind, const void *data, uint32_t size) {
        c.create(id, object + id, kind, size);
        c.lock(id, true);
        c.upload(id, data, size);
        c.unlock(id, true);
    }
    Scene() {
        for (size_t j = 0; j < a.size(); ++j) {
            a[j] = uint8_t(j);
            b[j] = uint8_t(255-j);
        }
        c.create(L, object+L, Kind::Layout, 0);
        c.create(Other, object+Other, Kind::Layout, 0);
        load(VA, Kind::Vertex, a.data(), a.size());
        load(VB, Kind::Vertex, b.data(), b.size());
        load(IA, Kind::Index, ia, sizeof(ia));
        load(IB, Kind::Index, ib, sizeof(ib));
    }
    void first(uint32_t n=3, uint32_t tris=1, uint32_t layout=L) {
        c.draw(object+layout, object+VA, object+IA, n, tris);
    }
    void second(uint32_t n=4, uint32_t tris=2, uint32_t layout=L) {
        c.draw(object+layout, object+VB, object+IB, n, tris);
    }
    const Packed *pair() { first(); second(); return c.finish(); }
};

static void order_and_identity() {
    Scene s;
    auto &c = s.c;
    auto &stats = c.stats;
    auto retained = c.sourceBytes();
    assert(retained == 8*36 + 9*2);
    auto original = s.a;
    s.a.fill(77); // Source storage can change after Unlock.
    const Packed *p = s.pair();
    const uint16_t expected[] = {2,0,1, 6,5,3,6,4,5};
    assert(p && p->vertexCount == 7 && p->indexCount == 9);
    assert(!std::memcmp(p->vertices.get(), original.data(), 3*36));
    assert(!std::memcmp(p->vertices.get()+3*36, s.b.data(), 4*36));
    assert(!std::memcmp(p->indices.get(), expected, sizeof(expected)));
    assert(s.pair() == p && stats.hits == 1 && stats.repeatDraws == 1);
    assert(stats.packed == 270 && stats.reused == 270 && stats.groups == 2 && stats.draws == 4);
    s.second(); s.first();
    const Packed *reverse = c.finish();
    assert(reverse && reverse != p && reverse->indices[6] == 6);
    s.first(4); s.second();
    const Packed *longer = c.finish(); // Same hash, different length.
    assert(longer && longer != p && longer->indices[3] == 7);
    s.first(); s.second(4, 1);
    assert(c.finish()->indexCount == 6 && stats.hits == 1);
    c.retire(VA);
    assert(c.sourceBytes() == retained - 4*36 && !s.pair());
    s.load(VA, Kind::Vertex, s.a.data(), s.a.size());
    const Packed *fresh = s.pair();
    assert(fresh && fresh != p && fresh->vertices[0] == 77 && p->vertices[0] == 0);
    s.ia[0] = 0;
    s.load(IA, Kind::Index, s.ia, sizeof(s.ia));
    assert(s.pair()->indices[0] == 0 && stats.hits == 1);
    c.create(L, object+L, Kind::Layout, 0);
    assert(s.pair() && stats.hits == 1);
    c.nextFrame();
    assert(!stats.focused && !stats.packed && c.sourceBytes() == retained);
    assert(s.pair() && !stats.hits && stats.carried == 1 && stats.carryBytes == 270 && !stats.packed);
    assert(s.pair() && stats.hits == 1);
    c.nextFrame();
    assert(c.packedBytes() == 270);
    s.a.fill(11);
    s.load(VA, Kind::Vertex, s.a.data(), s.a.size());
    assert(s.pair()->vertices[0] == 11 && !stats.carried && stats.packed == 270);
    c.nextFrame();
    c.nextFrame();
    assert(!c.packedBytes());
    c.create(7, object+VA, Kind::Vertex, 1); // Ambiguous alias invalidates all sources.
    assert(!c.sourceBytes() && !s.pair() && c.stats.missing == 2);
}

static void boundaries() {
    Scene s;
    auto &c = s.c;
    s.first(); s.second(4, 2, Other);
    assert(!c.finish() && !c.stats.groups);
    s.first(); s.second(); s.first(3, 1, Other); s.second(4, 2, Other);
    assert(c.finish() && c.stats.groups == 2 && !c.stats.hits);
    s.first(); c.draw(nullptr, object+VA, object+IA, 3, 1); s.second();
    assert(!c.finish() && c.stats.missing == 1);
    c.draw(object+L, object+IA, object+VA, 3, 1);
    assert(c.stats.missing == 2);
    s.first(); s.first(0); s.second();
    assert(!c.finish()); // Invalid draw is a barrier.
    s.first(5); s.first(3, 0); s.first(3, 2);
    s.first(65537); s.first(UINT32_MAX); s.first(3, UINT32_MAX);
    assert(c.stats.invalid == 7);
    s.first(); s.second(3); // Index 3 is outside the second part.
    assert(!c.finish() && c.stats.invalid == 8);
    c.nextFrame();
    for (unsigned j = 0; j < 66; ++j) s.first();
    assert(c.stats.groups == 1 && c.stats.draws == 64);
    assert(c.finish()->vertexCount == 6 && c.stats.groups == 2 && c.stats.draws == 66);
    std::vector<uint8_t> large(65536*36);
    s.load(VA, Kind::Vertex, large.data(), large.size());
    s.first(65532); s.second();
    auto edge = c.finish();
    assert(edge && edge->vertexCount == 65536 && edge->indices[3] == UINT16_MAX);
    s.first(65533); s.second();
    assert(!c.finish()); // Neither singleton can be merged across the split.
}

static void locks() {
    Scene s;
    auto &c = s.c;
    for (int mode = 0; mode < 7; ++mode) {
        c.create(VA, object+VA, Kind::Vertex, s.a.size());
        if (mode != 0) c.lock(VA, mode != 1);
        if (mode == 2) c.lock(VA, true);
        c.upload(VA, mode == 3 ? nullptr : s.a.data(),
                 mode == 4 ? 0 : s.a.size() - (mode == 5));
        c.unlock(VA, mode != 6);
        assert(!s.pair());
    }
    c.create(VA, object+VA, Kind::Vertex, s.a.size());
    c.lock(VA, true);
    c.upload(VA, s.a.data(), s.a.size());
    assert(!s.pair()); // Not published until a successful Unlock.
    c.unlock(VA, true);
    s.first(); s.second();
    c.unlock(VA, true); // Finish consumers before a duplicate Unlock drops the copy.
    assert(c.stats.groups == 1 && !s.pair());
    s.load(VA, Kind::Vertex, s.a.data(), s.a.size());
    s.first(); s.second();
    c.lock(IB, true);
    assert(c.stats.groups == 2);
    c.upload(IB, s.ib, sizeof(s.ib));
    c.unlock(IB, true);
    assert(!s.pair()); // A later Lock permanently retires the eligible generation.
}

static void limits() {
    Scene s;
    auto &c = s.c;
    std::vector<uint8_t> chunk(4u<<20);
    s.load(VA, Kind::Vertex, chunk.data(), chunk.size());
    for (uint32_t count = 3; count < 515; ++count) {
        s.first(count); s.second();
        assert(c.finish()->vertexCount == count + 4);
    }
    s.first(515); s.second();
    assert(!c.finish() && c.stats.groups == 512 && c.stats.limit == 1);
    assert(s.pair() && c.stats.hits == 1);
    c.nextFrame();
    constexpr uint32_t maxTris = (16u<<20)/6;
    std::vector<uint16_t> large(maxTris*3);
    s.load(IA, Kind::Index, large.data(), large.size()*2);
    s.first(3, maxTris); s.first();
    assert(!c.finish() && !c.stats.limit); // Split at the index count limit.
    s.first(3, maxTris-1); s.first();
    assert(!c.finish() && c.stats.limit == 1); // Vertices no longer fit.
    s.first(3, maxTris-37); s.first();
    assert(c.finish() && c.stats.packed == (16u<<20)-4);
    assert(!s.pair() && c.stats.limit == 2);
    c.reset();
    for (uint32_t id = 1; id <= 24; ++id)
        s.load(id, Kind::Vertex, chunk.data(), chunk.size());
    assert(c.sourceBytes() == (96u<<20));
    s.load(25, Kind::Vertex, chunk.data(), 1);
    assert(c.stats.limit == 1 && c.sourceBytes() == (96u<<20));
    c.retire(1);
    s.load(25, Kind::Vertex, chunk.data(), 1);
    assert(c.sourceBytes() == (92u<<20)+1);
    c.reset();
    for (uint32_t id = 1; id <= 16384; ++id)
        c.create(id, object+id, Kind::Layout, 0);
    s.load(16385, Kind::Vertex, chunk.data(), 1);
    assert(!c.sourceBytes());
    c.retire(1);
    s.load(16385, Kind::Vertex, chunk.data(), 1);
    assert(c.sourceBytes() == 1);
}

static void record() {
    Recorder r;
    r.start(".");
    assert(!r.active);
    FILE *marker = std::fopen("fold-batch", "wx");
    assert(marker && !std::fclose(marker));
    r.start(".");
    assert(r.active);
    Scene scene;
    r.update([&](Cache &cache) { cache = std::move(scene.c); });
    const Binding a{object+L, object+VA, object+IA}, b{object+L, object+VB, object+IB};
    uint32_t first[] = {7, 4, 0, 0, 3, 0, 1}, second[] = {7, 4, 0, 0, 4, 0, 2};
    uint32_t indices[] = {7, IB}, stream[] = {7, 0, VB, 0, 36};
    const char *draw = "dev_draw_indexed_primitive", *setIB = "dev_set_indices";
    const char *setVB = "dev_set_stream_source";
    auto call = [&](const char *op, uint32_t *args, Binding bound = {}, uint32_t hr = 0) {
        r.leave(r.enter(), op, hr, args, bound, fold_trace::now());
    };
    r.present(28, 0, 0);
    assert(!r.sampling);
    r.present(29, 0, 0);
    assert(r.sampling);
    for (int j = 0; j < 2; ++j) {
        call(draw, first, a);
        call(setIB, indices);
        call(setVB, stream);
        call(draw, second, b);
    }
    r.present(30, 0, 4);
    assert(!r.sampling);
    r.present(59, 0, 0);
    for (int j = 0; j < 9; ++j) {
        call(draw, first, a);
        if (j == 0) call("query", nullptr);
        if (j == 1) call(setVB, stream);
        if (j == 2) r.update([](Cache &) {});
        if (j == 3) {
            uint64_t ticket = r.enter();
            call("query", nullptr); // Nested call invalidates the outer ticket.
            r.leave(ticket, "query", 0, nullptr, {}, fold_trace::now());
        }
        if (j == 4) {
            uint64_t ticket = r.enter();
            r.update([](Cache &) {});
            r.leave(ticket, setIB, 0, indices, {}, fold_trace::now());
        } else if (j == 5) {
            std::thread([&] { call(setIB, indices); }).join();
        } else {
            call(setIB, indices, {}, j == 6 ? 0x8876086cu : 0);
        }
        stream[4] = j == 7 ? 32 : 36;
        call(setVB, stream);
        second[0] = j == 8 ? 8 : 7;
        call(draw, second, b);
    }
    r.present(60, 0x8876086cu, 18);
    r.present(107999, 0, 0);
    r.present(108000, 0, 0);
    assert(!r.active && !r.sampling);
}

int main() {
    shaders();
    std::puts("PASS: FoldBatch shader size query, 156/448-byte copies, mismatches and failures");
    order_and_identity();
    boundaries();
    locks();
    limits();
    record();
    std::puts("PASS: FoldBatch bytes, INDEX16, order, identity, barriers, locks, 64 parts, "
              "512 groups, 16384 handles, 16/96 MiB budgets");
}
