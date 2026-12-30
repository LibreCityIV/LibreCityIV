#pragma once

#include <cstdint>
#include <cstdio>

namespace fold_batch {
// ABBA diagnostics only. The caller serializes marks and polls once after
// Present. Results can arrive out of order. Never wait for a query.
class ShadowTimer {
    // Shadow-only runs use indices 1 and 5. Extended runs use the same
    // endpoints, plus RT0, cascade exits, optional backbuffer and Present.
    struct Slot {
        IDirect3DQuery9 *marks[8]{}, *frequency = nullptr, *disjoint = nullptr;
        uint32_t frame = 0, next = 0;
        bool pending = false, phases = false, backbuffer = false;

        void clear() {
            for (auto *q : marks) if (q) q->Release();
            if (frequency) frequency->Release();
            if (disjoint) disjoint->Release();
            *this = {};
        }
        bool create(IDirect3DDevice9 *dev, bool extended) {
            if (frequency && phases != extended) clear();
            if (frequency) return true;
            phases = extended;
            for (unsigned i = 0; i < 8; ++i) {
                if (!phases && i != 1 && i != 5) continue;
                if (dev->CreateQuery(D3DQUERYTYPE_TIMESTAMP, &marks[i]) != D3D_OK || !marks[i])
                    return false;
            }
            return dev->CreateQuery(D3DQUERYTYPE_TIMESTAMPFREQ, &frequency) == D3D_OK && frequency &&
                   dev->CreateQuery(D3DQUERYTYPE_TIMESTAMPDISJOINT, &disjoint) == D3D_OK && disjoint;
        }
        void poll(FILE *out, FILE *extra) {
            uint64_t ticks[8]{}, hz = 0;
            BOOL jump = 0;
            // Completed DXVK values are cached. Check the last command
            // first. S_FALSE stays pending, with no D3DGETDATA_FLUSH.
            const auto read = [&](IDirect3DQuery9 *query, auto &value) {
                const HRESULT hr = query->GetData(&value, sizeof(value), 0);
                if (hr != D3D_OK && hr != S_FALSE) clear();
                return hr == D3D_OK;
            };
            if (!read(disjoint, jump)) return;
            for (int i = 7; i >= 0; --i) {
                if (!marks[i] || (i == 6 && !backbuffer)) continue;
                if (!read(marks[i], ticks[i])) return;
            }
            if (!read(frequency, hz)) return;
            pending = false;
            const auto first = ticks[1], last = ticks[5];
            uint64_t ns = 0;
            if (!jump && hz && last > first) {
                const auto scaled = (static_cast<unsigned __int128>(last-first) *
                                     1'000'000'000u + hz/2) / hz;
                if (scaled <= UINT64_MAX) ns = uint64_t(scaled);
            }
            std::fprintf(out, "%u,%llu,%llu,%llu,%u,%llu,%u\n", frame,
                         (unsigned long long)first, (unsigned long long)last,
                         (unsigned long long)hz, unsigned(jump != 0),
                         (unsigned long long)ns, unsigned(ns != 0));
            if (phases && extra) {
                bool valid = ns && ticks[0] <= first && last <= ticks[7] &&
                    (!backbuffer || (last <= ticks[6] && ticks[6] <= ticks[7]));
                for (unsigned i = 1; i < 5; ++i) valid &= ticks[i] < ticks[i+1];
                std::fprintf(extra, "%u", frame);
                for (auto t : ticks) std::fprintf(extra, ",%llu", (unsigned long long)t);
                std::fprintf(extra, ",%llu,%u,%u,%u\n", (unsigned long long)hz,
                             unsigned(jump != 0), unsigned(backbuffer), unsigned(valid));
            }
        }
    };

    Slot slots[24]{};
    Slot *recording = nullptr;
    IDirect3DDevice9 *device = nullptr;

    void abandon() {
        if (!recording) return;
        recording->disjoint->Issue(D3DISSUE_END);
        recording->clear();
        recording = nullptr;
    }

public:
    ShadowTimer() = default;
    ShadowTimer(const ShadowTimer &) = delete;
    ShadowTimer &operator=(const ShadowTimer &) = delete;
    ~ShadowTimer() { reset(); }

#ifdef GTA4_FOLD_BOX
    IDirect3DQuery9 *clockFor(uint32_t frame) const {
        return recording && recording->frame == frame && recording->phases ? recording->disjoint : nullptr;
    }
#endif
    void reset() {
        abandon();
        for (auto &s : slots) s.clear();
        if (device) device->Release();
        device = nullptr;
    }
    void begin(IDirect3DDevice9 *dev, uint32_t frame, bool phases = false) {
        if (recording) {
            const bool duplicate = recording->frame == frame;
            abandon();
            if (duplicate) return;
        }
        if (dev != device) {
            reset();
            if (dev) dev->AddRef();
            device = dev;
        }
        if (!device) return;
        Slot *free = nullptr;
        for (auto &s : slots) {
            if (s.pending && s.frame == frame) return;
            if (!s.pending && !free) free = &s;
        }
        if (!free) return;
        if (!free->create(device, phases) ||
            free->frequency->Issue(D3DISSUE_END) != D3D_OK ||
            free->disjoint->Issue(D3DISSUE_BEGIN) != D3D_OK) {
            free->clear();
            return;
        }
        recording = free;
        free->frame = frame;
        free->backbuffer = false;
        free->next = 1;
        if (free->marks[phases ? 0 : 1]->Issue(D3DISSUE_END) != D3D_OK) abandon();
    }
    void mark(unsigned i) {
        if (!recording) return;
        if (!recording->phases || !i || i > 6 || recording->next != i ||
            recording->marks[i]->Issue(D3DISSUE_END) != D3D_OK) {
            abandon();
            return;
        }
        recording->backbuffer = i == 6;
        ++recording->next;
    }
    void end() {
        if (!recording) return;
        Slot &s = *recording;
        if (s.phases && s.next < 6) { abandon(); return; }
        recording = nullptr;
        const HRESULT stop = s.marks[s.phases ? 7 : 5]->Issue(D3DISSUE_END);
        const HRESULT disjoint = s.disjoint->Issue(D3DISSUE_END);
        if (stop == D3D_OK && disjoint == D3D_OK) s.pending = true;
        else s.clear();
    }
    void poll(FILE *out, FILE *extra = nullptr) {
        abandon();
        if (!out) return;
        for (auto &s : slots) if (s.pending) s.poll(out, extra);
    }
};
} // namespace fold_batch
