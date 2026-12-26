// DXVK query model. Assert nonblocking reads, matching BEGIN / END, exact
// sizes and no reuse before completion. ASan checks native query ownership.
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>

using BOOL = int32_t;
using HRESULT = int;
constexpr HRESULT D3D_OK = 0, S_FALSE = 1;
enum D3DQUERYTYPE { D3DQUERYTYPE_TIMESTAMP, D3DQUERYTYPE_TIMESTAMPFREQ, D3DQUERYTYPE_TIMESTAMPDISJOINT };
enum { D3DISSUE_BEGIN = 2, D3DISSUE_END = 1 };
struct IDirect3DQuery9;
struct IDirect3DDevice9 {
    uint64_t ticks = 0, hz = 19'200'000;
    unsigned live = 0, refs = 0, generation = 0, reads = 0;
    unsigned failCreate = 0, failIssue = 0, failRead = 0, delay = 0;
    D3DQUERYTYPE pending = D3DQUERYTYPE_TIMESTAMPDISJOINT;
    bool jump = false;
    std::string issued;
    void AddRef() { ++refs; }
    void Release() { assert(refs); --refs; }
    HRESULT CreateQuery(D3DQUERYTYPE type, IDirect3DQuery9 **out);
    ~IDirect3DDevice9() { assert(!live && !refs); }
};
struct IDirect3DQuery9 {
    IDirect3DDevice9 &d;
    D3DQUERYTYPE type;
    uint64_t value = 0;
    unsigned delayed = 0, lastRead = 0;
    bool begun = false, inFlight = false;
    void Release() { assert(d.live); --d.live; delete this; }
    HRESULT Issue(unsigned flag) {
        assert(!inFlight);
        if (d.failIssue && !--d.failIssue) return -1;
        if (type == D3DQUERYTYPE_TIMESTAMPDISJOINT) {
            assert((flag == D3DISSUE_BEGIN) == !begun);
            if (flag == D3DISSUE_BEGIN) {
                d.issued += 'B';
                begun = true;
                value = d.ticks;
                return D3D_OK;
            }
            d.issued += 'E';
            begun = false;
            value = d.jump || d.ticks < value;
        } else if (type == D3DQUERYTYPE_TIMESTAMPFREQ) {
            d.issued += 'F';
            value = d.hz;
        } else {
            d.issued += 'T';
            value = d.ticks;
        }
        assert(flag == D3DISSUE_END);
        delayed = d.pending == type ? d.delay : 0;
        inFlight = true;
        return D3D_OK;
    }
    HRESULT GetData(void *out, unsigned size, unsigned flags) {
        assert(!flags && !begun && d.generation && d.generation != lastRead);
        assert(size == (type == D3DQUERYTYPE_TIMESTAMPDISJOINT ? sizeof(BOOL) : sizeof(uint64_t)));
        lastRead = d.generation;
        ++d.reads;
        if (d.failRead && !--d.failRead) return -1;
        if (delayed) { --delayed; return S_FALSE; }
        inFlight = false; // a second read of a cached result is legal
        std::memcpy(out, &value, size);
        return D3D_OK;
    }
};
HRESULT IDirect3DDevice9::CreateQuery(D3DQUERYTYPE type, IDirect3DQuery9 **out) {
    assert(!*out);
    if (failCreate && !--failCreate) return -1;
    *out = new IDirect3DQuery9{*this, type};
    ++live;
    assert(live <= 24 * 10);
    return D3D_OK;
}

#include "fold8_shadow_timer.h"

static void phaseTests() {
    IDirect3DDevice9 dev;
    fold_batch::ShadowTimer timer;
    FILE *gpu = std::tmpfile(), *extra = std::tmpfile();
    assert(gpu && extra);
    auto poll = [&] {
        ++dev.generation;
        timer.poll(gpu, extra);
    };
    auto frame = [&](unsigned n, bool backbuffer, bool reversed = false) {
        dev.ticks = n * 100;
        timer.begin(&dev, n, true);
        for (unsigned i = 1; i <= 5 + unsigned(backbuffer); ++i) {
            dev.ticks = n * 100 + (reversed && i == 2 ? 1 : i);
            timer.mark(i);
        }
        dev.ticks = n * 100 + 7;
        timer.end();
    };
    dev.delay = 1;
    frame(1, true);
    assert(dev.issued == "FBTTTTTTTTE");
    poll();
    dev.delay = 0;
    frame(2, false);
    assert(dev.live == 20);
    poll();
    assert(dev.reads == 20); // one pending, ten values, nine without backbuffer
    frame(3, false, true);
    poll();
    timer.reset();
    assert(!dev.live && !dev.refs);
    for (unsigned i = 1; i <= 10; ++i) {
        dev.failCreate = i;
        frame(4, true);
        poll();
        assert(!dev.live);
        dev.failRead = i;
        frame(5, true);
        poll();
        assert(!dev.live);
    }
    for (unsigned i = 1; i <= 11; ++i) {
        dev.failIssue = i;
        frame(6, true);
        poll();
        assert(!dev.live);
    }
    timer.begin(&dev, 7, true);
    timer.mark(2); // skipped cascade start
    timer.end();
    poll();
    timer.begin(&dev, 8, true);
    timer.mark(1);
    timer.end(); // missing cascade exits
    poll();
    assert(!dev.live);
    std::rewind(extra);
    char line[256];
    for (const char *expected : {
        "1,100,101,102,103,104,105,106,107,19200000,0,1,1\n",
        "2,200,201,202,203,204,205,0,207,19200000,0,0,1\n",
        "3,300,301,301,303,304,305,0,307,19200000,0,0,0\n"}) {
        assert(std::fgets(line, sizeof line, extra) && !std::strcmp(line, expected));
    }
    assert(!std::fgets(line, sizeof line, extra));
    std::fclose(extra);
    std::fclose(gpu);
}

int main() {
    phaseTests();
    IDirect3DDevice9 d, other;
    fold_batch::ShadowTimer timer;
    auto poll = [&] {
        ++d.generation;
        ++other.generation;
        timer.poll(stdout);
    };
    auto send = [&](unsigned frame, uint64_t start, uint64_t stop) {
        d.ticks = start;
        timer.begin(&d, frame);
        d.ticks = stop;
        timer.end();
    };
    timer.begin(nullptr, 1);
    timer.end();
    timer.begin(&d, 2);
    poll(); // missing fourth pass
    timer.begin(&d, 3);
    timer.begin(&d, 3);
    timer.end();
    poll();
    assert(!d.live && !d.reads);
    d.issued.clear();
    d.delay = 2;
    send(4, 100, 19'300);
    assert(d.issued == "FBTTE" && !d.reads);
    poll();
    d.delay = 0;
    send(5, 200, 201);
    poll();
    poll(); // frame 4 ready after frame 5
    assert(d.live == 8);
    d.jump = true;
    send(6, 100, 120);
    d.jump = false;
    send(7, 100, 99);
    send(8, 100, 100);
    d.hz = 0;
    send(9, 100, 120);
    d.hz = 1;
    send(10, 0, UINT64_MAX);
    d.hz = 1'000'000'000;
    send(11, 0, UINT64_MAX); // intermediate product exceeds 64 bits
    poll();
    d.pending = D3DQUERYTYPE_TIMESTAMPFREQ;
    d.delay = 1;
    send(12, 4, 50);
    poll();
    poll();
    timer.reset();
    assert(!d.live && !d.refs);
    d.delay = 0;
    for (unsigned i = 1; i <= 4; ++i) {
        d.failCreate = i;
        send(100 + i, 50, 100);
        poll();
        assert(!d.live);
        d.failRead = i;
        send(200 + i, 50, 100);
        poll();
        assert(!d.live);
    }
    for (unsigned i = 1; i <= 5; ++i) {
        d.failIssue = i;
        send(300 + i, 50, 100);
        poll();
        assert(!d.live);
    }
    d.pending = D3DQUERYTYPE_TIMESTAMPDISJOINT;
    d.delay = 1;
    for (unsigned i = 20; i < 45; ++i) send(i, i, 2 * i); // 25th omitted
    assert(d.live == 96);
    poll();
    poll();
    send(45, 50, 100);
    timer.begin(&other, 46); // drop outstanding results on device change
    assert(!d.live && !d.refs);
    other.ticks = 19'200;
    timer.end();
    poll();
    timer.reset();
    assert(!other.live && !other.refs);
}
