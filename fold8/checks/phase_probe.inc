// Compiled into a temporary copy of dxvk_lifetime.cpp.
struct TestConstants {
    HRESULT GetVertexShaderConstantF(UINT start, float *values, UINT count) {
        assert(start == 64 && count == 12);
        for (UINT i = 0; i < count; ++i) values[4*i] = float(start+i);
        return D3D_OK;
    }
    HRESULT GetPixelShaderConstantF(UINT start, float *values, UINT count) {
        assert(start == 66 && count == 7);
        values[0] = 4;
        values[24] = 0;
        return D3D_OK;
    }
};

struct TestDecl {
    HRESULT GetDeclaration(D3DVERTEXELEMENT9 *e, UINT *n) {
        assert(*n >= 4);
        e[0] = {0, 0, D3DDECLTYPE_FLOAT3, 0, D3DDECLUSAGE_POSITION, 0};
        e[1] = {0, 28, D3DDECLTYPE_FLOAT4, 0, D3DDECLUSAGE_TEXCOORD, 0};
        e[2] = {0, 60, D3DDECLTYPE_FLOAT4, 0, D3DDECLUSAGE_TEXCOORD, 2};
        e[3] = D3DDECL_END();
        *n = 4;
        return D3D_OK;
    }
};

static void phase_probe() {
    using namespace fold_trace;
    DynamicBuffer<IDirect3DVertexBuffer9, D3DVERTEXBUFFER_DESC> vb;
    const auto va = wrap_new_obj(&vb, GTA4_D3D9_KIND_VBUFFER, 648, 1, 0, 648, 0, D3DUSAGE_DYNAMIC);
    note_render_thread(true);
    assert(gta4_dxvk_buf_lock(va, 0, 648, 4096, D3DLOCK_NOOVERWRITE) == D3D_OK);
    float vertices[6][27]{};
    for (unsigned i = 0; i < 6; ++i) {
        vertices[i][0] = float(i);
        vertices[i][9] = 0.5f;
        vertices[i][17] = 0.25f;
    }
    std::memcpy(GTA4_PTR(rd32(4096)), vertices, sizeof(vertices));
    assert(gta4_dxvk_buf_unlock(va) == D3D_OK && !vb.calls);
    phase::stage(1, 0, 648, vertices);
    assert(!phase::pending.count); // not capturing
    writer.commands = std::fopen("7.bin", "wb");
    assert(writer.commands);
    writer.detail = 7;
    writer.draws = 1;
    event("frame.begin", 0, {1});
    phase::stage(1, 0, 647, vertices);
    assert(!phase::pending.count);
    gta4_dxvk_flush_dynamic_buffers();
    assert(vb.calls == 1 && !vb.locked && !std::memcmp(vb.bytes, vertices, sizeof(vertices)));
    assert(phase::pending.count == 6);
    event("dev_draw_primitive", 0, {1, 4, 0, 2});
    const auto zero = [](const char *name) {
        event(name, 0, {0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0});
    };
    for (const char *name : {"state.rt01", "state.rt23", "state.depth", "state.test", "state.viewport"})
        zero(name);
    TestDecl decl;
    draw_detail::Signature v{1, 6728, 0x44f2aa5bu, 0x8f93c185u};
    draw_detail::Signature p{2, 948, 0x3d1378b0u, 0x994dfbadu};
    TestConstants constants;
    phase::constants(&constants, v);
    phase::finish(&decl, v, p);
    assert(!phase::pending.count);
    event("state.shader", 0, {1,v.bytes,v.lo,v.hi,2,p.bytes,p.lo,p.hi,3,0,0,0,0,0,0,0});
    zero("state.tex");
    event("state.vb0", 0, {id(&vb),0,108,1,0,0,0,1,0,0,0,1,0,0,0,1});
    const auto seq = writer.seq;
    phase::stage(id(&vb), 0, 648, vertices);
    ++v.bytes;
    phase::constants(&constants, v);
    phase::finish(&decl, v, p);
    assert(!phase::pending.count && writer.seq == seq);
    event("frame.end", 0, {1, writer.dropped});
    writer.detail = 0;
    assert(!std::fclose(writer.commands));
    writer.commands = nullptr;
#if __has_include("phase_stream.h")
    phase::Packet packet{};
    const auto *raw = reinterpret_cast<const unsigned char *>(vertices);
    // Position must be shared by all six vertices. No partial sprites.
    assert(!phase::collect(packet, raw, 6));
    for (auto &row : vertices) row[0] = 1.0f;
    assert(!phase::collect(packet, raw, 5));
    assert(phase::collect(packet, raw, 6));
    assert(packet.count == 1 && packet.items[0].weight == draw_detail::bits(.25f));
    vertices[5][17] = .125f;
    assert(!phase::collect(packet, raw, 6));
#endif
    gta4_dxvk_shutdown();
    assert(vb.releases == 1 && allocations.empty());
}
