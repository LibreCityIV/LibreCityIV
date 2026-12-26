#pragma once
// Private diagnostic clone only. Require fold-watch + fold-phase.
// Capture validated six-vertex sprites on ordinary (no .bin/.ppm) frames.
namespace fold_trace::phase {
inline std::atomic<bool> streaming{false};
inline FILE *stream = nullptr;

inline void close_stream() {
    std::lock_guard<std::mutex> hold(writer.mutex);
    streaming.store(false);
    if (stream) std::fclose(stream);
    stream = nullptr;
}

inline void open_stream() {
    close_stream();
    std::lock_guard<std::mutex> hold(writer.mutex);
    if (!writer.enabled.load() || ::access((writer.root + "/fold-phase").c_str(), F_OK)) return;
    stream = std::fopen((writer.directory + "/sprites.dat").c_str(), "wbx");
    streaming.store(stream != nullptr);
}

struct Sample {
    Word position[3], weight, uv[3][4];
};
struct Packet {
    Word frame, count, lo, hi;
    float values[14];
    Sample items[limit/6];
};
static_assert(offsetof(Packet, items) == 72 && sizeof(Sample) == 64);

inline bool collect(Packet &packet, const unsigned char *src, Word count) {
    if (!count || count > limit || count % 6) return false;
    packet.count = count/6;
    for (Word i = 0; i < packet.count; ++i, src += stride*6) {
        auto &item = packet.items[i];
        std::memcpy(item.position, src, 12);
        std::memcpy(&item.weight, src+68, 4);
        for (int j = 0; j < 6; ++j) {
            const auto *v = src + j*stride;
            if (std::memcmp(v, item.position, 12) || std::memcmp(v+68, &item.weight, 4))
                return false;
            if (j < 3) std::memcpy(item.uv[j], v+28, 16);
        }
    }
    return true;
}

inline void observe(IDirect3DDevice9 *dev, Word count) {
    auto &s = pending;
    if (!dev || !count || s.count != count || count % 6 || !streaming.load() || active()) return;
    UINT offset=0, step=0;
    IDirect3DVertexBuffer9 *vb = nullptr;
    if (FAILED(dev->GetStreamSource(0, &vb, &offset, &step)) || !vb) return;
    const bool match = s.token == id(vb) && s.offset == offset && step == stride;
    vb->Release();
    if (!match) return;
    auto &r = writer;
    std::lock_guard<std::mutex> hold(r.mutex);
    if (!stream || !r.enabled.load() || active()) return;
    draw_detail::Snapshot snap{dev, r.next};
    IDirect3DVertexShader9 *vs = nullptr;
    if (FAILED(dev->GetVertexShader(&vs))) return;
    const auto v = snap.shader(vs);
    if (v.bytes != 6728 || v.lo != 0x44f2aa5bu || v.hi != 0x8f93c185u) return;
    IDirect3DPixelShader9 *ps = nullptr;
    if (FAILED(dev->GetPixelShader(&ps))) return;
    const auto p = snap.shader(ps);
    if (!p.bytes || snap.error) return;
    IDirect3DVertexDeclaration9 *decl = nullptr;
    if (FAILED(dev->GetVertexDeclaration(&decl)) || !decl) return;
    D3DVERTEXELEMENT9 elements[MAXD3DDECLLENGTH+1]{};
    UINT size = MAXD3DDECLLENGTH+1;
    HRESULT hr = decl->GetDeclaration(elements, &size);
    decl->Release();
    if (FAILED(hr) || size != 9 || elements[8].Stream != 0xff) return;
    for (UINT i : {0u, 3u, 5u}) {
        const auto &e = elements[i];
        if (e.Stream || e.Method || e.Offset != (i == 0 ? 0 : i == 3 ? 28 : 60) ||
            e.Type != (i ? D3DDECLTYPE_FLOAT4 : D3DDECLTYPE_FLOAT3) ||
            e.Usage != (i ? D3DDECLUSAGE_TEXCOORD : D3DDECLUSAGE_POSITION) ||
            e.UsageIndex != (i == 5 ? 2 : 0)) return;
    }
    Packet packet;
    if (!collect(packet, s.bytes.get(), count)) return;
    float vertex[48]{}, pixel[28]{};
    if (FAILED(dev->GetVertexShaderConstantF(64, vertex, 12)) ||
        FAILED(dev->GetPixelShaderConstantF(66, pixel, 7))) return;
    packet.frame = r.next;
    packet.lo = p.lo;
    packet.hi = p.hi;
    for (int i = 0; i < 12; ++i) packet.values[i] = vertex[4*i];
    packet.values[12] = pixel[0];
    packet.values[13] = pixel[24];
    if (std::fwrite(&packet, 72 + 64*packet.count, 1, stream) != 1) {
        streaming.store(false);
        std::fprintf(stderr, "[FoldPhase] incomplete write\n");
    }
}
} // namespace fold_trace::phase
