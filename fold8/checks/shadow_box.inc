// Included in the pinned DXVK DrawIndexedPrimitive after PrepareDraw.
// The real state and both current allocations are protected by LockDevice.
if (boxCounts) {
  auto& stats = *boxCounts;
  auto outside = [&] {
    if (!fold8Match.load(std::memory_order_relaxed) || fold8R32.load() || fold8Z24.load() ||
        !UseProgrammableVS() || !UseProgrammablePS() ||
        !m_state.vertexShader->fold8Box || !m_state.pixelShader->fold8Box ||
        dynamicSysmemVBOs || dynamicSysmemIBO || StartIndex || BaseVertexIndex ||
        indexCount != PrimitiveCount*3u || GetInstanceCount() != 1 ||
        ShouldRecord() || IsDeviceLost() || m_atocEnabled || m_nvdbEnabled ||
        m_textureSlotTracking.unresolvableHazardRT || m_textureSlotTracking.unresolvableHazardDS ||
        m_fold8Queries != uint32_t(boxClock != nullptr) || m_boxClock != boxClock)
      return false;
    ++stats.program;

    const auto& rs = m_state.renderStates;
    const auto& vp = m_state.viewport;
    if (vp.X || vp.Y || vp.Width != 2048 || vp.Height != 2048 ||
        rs[D3DRS_CLIPPLANEENABLE] || !rs[D3DRS_CLIPPING] || rs[D3DRS_STENCILENABLE] ||
        rs[D3DRS_FILLMODE] != D3DFILL_SOLID) return false;
    // The gated bridge verified RT0, depth, sample counts and absence of MRT.
    // The shadow pair is held until the next render-target/depth setter.
    const auto& s = m_state.vertexBuffers[0];
    auto* vb = GetCommonBuffer(s.vertexBuffer);
    auto* ib = GetCommonBuffer(m_state.indices);
    if (!vb || !ib || m_vbSlotTracking.bound != 1 || m_state.streamFreq[0] != 1 ||
        s.stride != 36 || s.offset || s.length != vb->Desc()->Size ||
        m_state.vertexDecl->GetStreamMask() != 1 || m_state.vertexDecl->GetSize(0) > 36 ||
        ib->Desc()->Format != D3D9Format::INDEX16 ||
        vb->NeedsUpload() || ib->NeedsUpload() || vb->GetLockCount() || ib->GetLockCount() ||
        vb->NeedsReadback() || ib->NeedsReadback()) return false;
    bool position = false;
    for (const auto& e : m_state.vertexDecl->GetElements()) {
      if (e.Usage != D3DDECLUSAGE_POSITION || e.UsageIndex) continue;
      if (position || e.Stream || e.Offset || e.Method != D3DDECLMETHOD_DEFAULT ||
          e.Type != D3DDECLTYPE_FLOAT3) return false;
      position = true;
    }
    if (!position || NumVertices > 65536) return false;
    ++stats.layout;

    // Static BUFFER mappings are persistent and CPU-owned. FlushBuffer
    // copies from this very slice. No mapping, synchronization or readback.
    auto data = [](D3D9CommonBuffer* b) -> const uint8_t* {
      auto slice = b->GetMappedSlice();
      return slice ? static_cast<const uint8_t*>(slice->mapPtr()) : nullptr;
    };
#ifdef FOLD_BOX_GEN_DRIVER
    if (!boxAudit)
#endif
    if (!ib->fold8Box.indices(stats,ib->Desc()->Size,PrimitiveCount,NumVertices,[&]{return data(ib);}) ||
        !vb->fold8Box.positions(stats,s.length,NumVertices,[&]{return data(vb);})) return false;
    fold_batch::span::Transform m;
    const auto* reg = m_state.vsConsts->fConsts;
    static_assert(sizeof(reg[0]) == 16);
    std::memcpy(m.world,reg,sizeof(m.world));
    std::memcpy(m.light,reg+60,sizeof(m.light));
#ifdef FOLD_BOX_GEN_DRIVER
    if (boxAudit)
      return boxAudit->compare(stats,ib,vb,PrimitiveCount,NumVertices,m,data);
#endif
    return vb->fold8Box.outside(stats,PrimitiveCount,m);
  };
  if (outside() && boxApply) {
    draw.indexCount = 0;
    draw.firstInstance = UINT32_MAX;
    ++stats.sentEmpty;
  }
}
