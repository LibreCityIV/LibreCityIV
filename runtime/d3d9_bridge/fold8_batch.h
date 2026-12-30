#pragma once

// The CPU cache never retains source COM references, guest addresses or
// mapped pointers. Only the optional upload owns independent native buffers.
#include <cstdint>
#include <chrono>
#include <cstring>
#include <memory>
#include <new>
#include <unordered_map>
#include <vector>

namespace fold_batch {
enum class Kind { Vertex, Index, Layout };
struct Resource {
    Kind kind;
    uint32_t length;
    uint64_t creation, version = 0;
    bool valid = false;
    std::unique_ptr<uint8_t[]> bytes;
};
struct Part {
    uint64_t vb, vbVersion, ib, ibVersion;
    uint32_t vertices, triangles;
    bool operator==(const Part &) const = default;
};
struct Group {
    uint64_t layout;
    std::vector<Part> parts;
    bool operator==(const Group &) const = default;
};
struct Hash {
    size_t operator()(const Group &key) const {
        size_t h = key.layout;
        for (auto &p : key.parts)
            h = ((h * 31 + p.vb) * 31 + p.ib) * 31 + p.triangles;
        return h; // equality includes lengths, order and both generations
    }
};
struct Upload;
struct Packed {
    std::unique_ptr<uint8_t[]> vertices;
    std::unique_ptr<uint16_t[]> indices;
    uint32_t vertexCount, indexCount;
    bool used = true;
    mutable std::shared_ptr<Upload> upload{};
    uint32_t size() const { return vertexCount * 36 + indexCount * 2; }
};
struct Stats {
    uint32_t focused = 0, missing = 0, invalid = 0, limit = 0;
    uint32_t missingVB = 0, missingIB = 0, missingLayout = 0, resets = 0;
    uint32_t draws = 0, groups = 0, hits = 0, repeatDraws = 0;
    uint64_t packed = 0, reused = 0;
    uint32_t carried = 0, layoutLookups = 0;
    uint64_t carryBytes = 0, packNs = 0;
};

class Cache {
    static constexpr uint32_t SourceLimit = 96u << 20, PackedLimit = 16u << 20;
    static constexpr uint32_t MaxIndices = PackedLimit / 2;
    uint64_t nextId = 0;
    uint32_t retained = 0, resident = 0;
    std::unordered_map<const void *, Resource> resources;
    std::unordered_map<uint32_t, const void *> handles;
    std::unordered_map<Group, Packed, Hash> groups;
    Group current{};
    struct Buffers {
        const Resource *vertex, *index;
    };
    Buffers sources[64]{};
    uint32_t vertices = 0, indices = 0;

    Resource *find(const void *p) {
        auto i = resources.find(p);
        return i == resources.end() ? nullptr : &i->second;
    }
    Resource *lookup(uint32_t va) {
        auto h = handles.find(va);
        return h == handles.end() ? nullptr : find(h->second);
    }
    void discard(Resource &r) {
        if (r.bytes) retained -= r.length;
        r.bytes.reset();
        r.valid = false;
    }
    // Keep at most one previous sample. Under pressure, evict its unused
    // entries first. No packed value ever owns the source resources.
    void prune() {
        for (auto i = groups.begin(); i != groups.end();) {
            if (i->second.used) {
                ++i;
            } else {
                resident -= i->second.size();
                i = groups.erase(i);
            }
        }
    }
    const Packed *pack() {
        const uint32_t bytes = vertices * 36 + indices * 2;
        auto found = groups.find(current);
        if (found != groups.end()) {
            if (!found->second.used) {
                // Both source identities, versions and ranges were checked
                // again in validate(). No stale or unbound group can reach here.
                found->second.used = true;
                ++stats.carried;
                stats.carryBytes += bytes;
            } else {
                ++stats.hits;
                stats.reused += bytes;
                stats.repeatDraws += current.parts.size() - 1;
            }
            return &found->second;
        }
        if (resident + bytes > PackedLimit || groups.size() >= 512) prune();
        if (resident + bytes > PackedLimit || groups.size() >= 512) {
            ++stats.limit;
            return nullptr;
        }
        Packed result{std::unique_ptr<uint8_t[]>(new (std::nothrow) uint8_t[vertices * 36]),
                      std::unique_ptr<uint16_t[]>(new (std::nothrow) uint16_t[indices]),
                      vertices, indices};
        if (!result.vertices || !result.indices) {
            ++stats.limit;
            return nullptr;
        }
        uint32_t base = 0, out = 0;
        for (size_t n = 0; n < current.parts.size(); ++n) {
            const Part &p = current.parts[n];
            std::memcpy(result.vertices.get() + base * 36, sources[n].vertex->bytes.get(), p.vertices * 36);
            for (uint32_t j = 0; j < p.triangles * 3; ++j) {
                uint16_t index;
                std::memcpy(&index, sources[n].index->bytes.get() + j * 2, 2);
                if (index >= p.vertices || index + base > UINT16_MAX) {
                    ++stats.invalid;
                    return nullptr;
                }
                result.indices[out++] = uint16_t(index + base);
            }
            base += p.vertices;
        }
        stats.packed += bytes;
        resident += bytes;
        return &groups.emplace(current, std::move(result)).first->second;
    }

public:
    Stats stats;
#ifdef GTA4_FOLD_ALPHA
    // Borrow for one observation under the caller's cache lock.
    const Resource *observation(const void *p) { return find(p); }
#endif
    uint32_t sourceBytes() const { return retained; }
    uint32_t packedBytes() const { return resident; }
    const Packed *finish(bool measure = true) {
        const Packed *result = nullptr;
        if (current.parts.size() >= 2) {
            using namespace std::chrono;
            const auto start = measure ? steady_clock::now() : steady_clock::time_point{};
            result = pack();
            if (measure)
                stats.packNs += duration_cast<nanoseconds>(steady_clock::now() - start).count();
        }
        if (result) {
            ++stats.groups;
            stats.draws += current.parts.size();
        }
        current.parts.clear();
        vertices = indices = 0;
        return result;
    }
    void nextFrame() {
        finish();
        prune();
        for (auto &item : groups) item.second.used = false;
        stats = {};
    }
    void reset() {
        invalidate();
        stats = {};
    }
    void invalidate() {
        finish();
        groups.clear();
        resources.clear();
        handles.clear();
        retained = resident = 0;
        ++stats.resets;
    }
    void retire(uint32_t va) {
        finish(); // before freeing sources referenced by this run
        auto h = handles.find(va);
        if (h == handles.end()) return;
        if (auto *r = find(h->second)) discard(*r);
        resources.erase(h->second);
        handles.erase(h);
    }
    void create(uint32_t va, const void *ptr, Kind kind, uint32_t size) {
        retire(va);
        if (!ptr || handles.size() >= 16384) return;
        if (find(ptr)) { invalidate(); return; } // ambiguous alias
        handles.emplace(va, ptr);
        resources.emplace(ptr, Resource{kind, size, ++nextId, 0, false, {}});
    }
    // Only the first full, ordinary upload is eligible. ANY later Lock,
    // including failed, nested, READONLY and DISCARD, retires that version.
    void lock(uint32_t va, bool ordinary) {
        finish();
        if (auto *r = lookup(va)) {
            discard(*r);
            ++r->version;
            if (!ordinary) ++r->version;
        }
    }
    void upload(uint32_t va, const void *src, uint32_t size) {
        auto *r = lookup(va);
        if (!r || r->version != 1 || r->bytes || !src || !size || size != r->length) return;
        if (size > SourceLimit - retained) { ++stats.limit; return; }
        r->bytes.reset(new (std::nothrow) uint8_t[size]);
        if (!r->bytes) { ++stats.limit; return; }
        std::memcpy(r->bytes.get(), src, size);
        retained += size;
    }
    void unlock(uint32_t va, bool success) {
        finish();
        if (auto *r = lookup(va)) {
            if (success && r->bytes && !r->valid) r->valid = true;
            else discard(*r);
        }
    }
    void draw(const void *decl, const void *vb, const void *ib, uint32_t count, uint32_t tris) {
        // The recorder can close one valid run and start another after a gap.
        const auto layout = layoutId(decl);
        Buffers input;
        if (!validate(layout, vb, ib, count, tris, input)) {
            finish();
            return;
        }
        if (current.layout != layout || current.parts.size() == 64 ||
            count + vertices > 65536 || tris * 3 + indices > MaxIndices)
            finish();
        sources[current.parts.size()] = input;
        append(layout, count, tris);
    }

private:
    friend struct DrawQueue;
    uint64_t layoutId(const void *decl) {
        ++stats.layoutLookups;
        const auto *d = find(decl);
        return d && d->kind == Kind::Layout ? d->creation : 0;
    }
    bool validate(uint64_t layout, const void *vb, const void *ib, uint32_t count, uint32_t tris,
                  Buffers &input) {
        ++stats.focused;
        auto *v = find(vb), *i = find(ib);
        if (!layout || !v || !i || !v->valid || !i->valid ||
            v->kind != Kind::Vertex || i->kind != Kind::Index) {
            ++stats.missing;
            stats.missingVB += !v || !v->valid || v->kind != Kind::Vertex;
            stats.missingIB += !i || !i->valid || i->kind != Kind::Index;
            stats.missingLayout += !layout;
            return false;
        }
        if (!count || count > 65536 || !tris || tris > MaxIndices / 3 ||
            v->length < count * 36 || i->length < tris * 6) {
            ++stats.invalid;
            return false;
        }
        input = {v, i};
        return true;
    }
    void append(uint64_t layout, uint32_t count, uint32_t tris) {
        current.layout = layout;
        const auto [v, i] = sources[current.parts.size()];
        current.parts.push_back({v->creation, v->version, i->creation, i->version, count, tris});
        vertices += count;
        indices += tris * 3;
    }
};
} // namespace fold_batch
