"""Run a serial CE visibility job with synthetic objects. Requires Unicorn and pefile.

An opt-in differential check of a possible reuse boundary, not a game hook.
Keep each actual phase, plane set, mask update and publication. Only replay
the private transform inside 014934E0, and compare with unmodified execution.
"""
import argparse
from collections import Counter
import gc
from pathlib import Path
import struct

import ce_cases
import ce_jit


# Relocated CE addresses. The main and auxiliary queues have different lifetimes.
JOB, SMALL, LARGE = 0x01476CA0, 0x01479400, 0x01479260
CELLS, LOD, AABB = 0x01475E40, 0x01477990, 0x013C0CA0
FIRST, OFFER, SECOND = 0x014777F0, 0x014767A0, 0x01478680
TEST, SPHERE, BOX = 0x01493B40, 0x01493D30, 0x014934E0
PREP, PLANES = BOX + 0x39, BOX + 0x55F
SUBMIT, CONSUME = 0x01472520, 0x01476080
TABLE, COUNT, STAMP = 0x01B1D760, 0x01B1D7E0, 0x01B38908
QUEUE, NEXT, READY, HEAD = 0x01F2B768, 0x01F23BC4, 0x01F42B78, 0x01F42B7C
VISITS = (SMALL, LARGE, CELLS, LOD, AABB, FIRST, OFFER, SECOND, TEST,
          SPHERE, BOX, PLANES, SUBMIT)
# Synthetic inputs only.
OBJ, MODEL, PHASE, BANK = 0x3000000, 0x3001000, 0x3010000, 0x3020000
TASK, NODE, AUX, TLS = 0x3050000, 0x3051000, 0x3052000, 0x3060000
STACK, EXIT, API = 0x30F0000, 0x30F8000, 0x30F9000


def require(ok, name):
    if not ok:
        raise ValueError(name)


def bits(x):
    return int.from_bytes(struct.pack("<f", x), "little")


class Worker:
    def __init__(self, image, mode, replay=False):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE, x86_const
        gc.collect()
        self.x = x86_const
        self.cpu = Uc(UC_ARCH_X86, UC_MODE_32)
        self.cpu.mem_map(ce_cases.BASE, (len(image) + 4095) & ~4095)
        self.cpu.mem_write(ce_cases.BASE, image)
        self.cpu.mem_map(OBJ, 0x100000)
        self.cpu.mem_map(0, 4096)
        self.mode = mode
        self.replay = replay
        self.count = Counter()
        self.hits = self.generation = self.work = 0
        self.slot = self.active = self.pending = self.owner = None
        self.ends = []
        self.put(0x2C, TLS + 0x1000)
        self.put(TLS + 0x1000, TLS)
        self.put(0x0213BA14, 0)
        for i in range(3):
            self.put(0x018031EC + i * 4, API + i * 4)
        self.put(TASK + 0x4C, 1024)
        self.put(TASK + 0x54, 1024 << 16 | 1024)
        self.put(STAMP, 1, 2)
        self.put(0x01B64028, NODE)
        self.put(0x01B38918, NODE)
        self.put(NODE, OBJ)
        self.put(OBJ, 0x0182A56C)
        self.put(OBJ + 0x20, OBJ + 0x100)
        for offset in (0, 20, 40):
            self.put(OBJ + 0x100 + offset, bits(1))
        self.put(OBJ + 0x130, bits(10))
        self.put(OBJ + 0x24, 0x20)
        self.put(OBJ + 0x2E, 1, 2)
        self.put(OBJ + 0x50, bits(300))
        self.put(0x01C25CD8 + 4, MODEL)
        self.put(MODEL, 0x01827B9C)
        self.put(MODEL + 0x1C, bits(2 if mode == "sphere" else 100))
        self.put(0x01F51618, 0 if mode == "none" else 7)
        self.put(0x01F91098, BANK - 16)
        self.put(BANK - 16, BANK)
        self.put(COUNT, 3)
        for i in range(3):
            self.put(MODEL + 0x20 + 4*i, bits(-1-i))
            self.put(MODEL + 0x30 + 4*i, bits(1+i))
            phase = PHASE + 4096*i
            self.put(TABLE + 4*i, phase)
            self.put(phase, 0x01836FF4)
            self.put(phase + 0x938, i)
            self.put(phase + 0x930, bits(1))
            self.put(phase + 0x934, bits(1))
            self.put(phase + 0x8E8, 0 if mode == "sphere" else 0x400)
            self.put(phase + 0x8F8, i)
            self.put(phase + 0x8FC, i)
            self.put(0x01F910AC + i*4, i)
            bank = BANK + 0x5580*i
            self.put(bank + 0x4000, int(mode != "empty" or i != 1))
            self.put(bank + 0xEC, 1)
            self.put(bank, bits(1))
            self.put(bank + 12, bits((11 if mode == "sphere" else 8) + (i == 1)))
        for at in (NEXT, READY, HEAD):
            self.put(at, QUEUE)
        self.put(0x01F42B91, 1, 1)
        self.put(0x01F2AF1C, AUX)
        self.cpu.hook_add(UC_HOOK_CODE, self.observe)

    def put(self, at, value, size=4):
        self.cpu.mem_write(at, (value & ((1 << (size*8)) - 1)).to_bytes(size, "little"))

    def get(self, at, size=4):
        return int.from_bytes(self.cpu.mem_read(at, size), "little")

    def regs(self, names):
        return tuple(self.cpu.reg_read(getattr(self.x, "UC_X86_REG_" + k)) for k in names)

    def stub(self, pc, sp):
        # Serial Win32 interlocked operations. The consumer stops just after
        # reading the two masks, with only its local allocator stubbed.
        n = old = 0
        if pc != 0x0141AFE0:
            addr, value = self.get(sp + 4), self.get(sp + 8)
            old = self.get(addr)
            n = 3 if pc == API else 2
            if pc != API or old == self.get(sp + 12):
                self.put(addr, value + old if pc == API + 8 else value)
        self.cpu.reg_write(self.x.UC_X86_REG_EAX, old)
        self.cpu.reg_write(self.x.UC_X86_REG_ESP, sp + 4*(n + 1))
        self.cpu.reg_write(self.x.UC_X86_REG_EIP, self.get(sp))

    # Full private writes of the matrix path, including spills and corner padding.
    scratch = (16, 32, 44, 48, *range(76, 108, 4), *range(128, 256, 4))
    changed = ("EAX", "ECX", "EDI", "EFLAGS", "MXCSR", *(f"XMM{i}" for i in range(8)))

    def prepare(self, sp):
        if self.mode == "padding" and self.count[BOX] == 2:
            self.put(sp + 124, bits(42))
        bp, mxcsr = self.regs(("EBP", "MXCSR"))
        args = tuple(self.get(bp + i) for i in (16, 20, 24))
        # Only the observed by-value copies on this worker's stack are eligible.
        if not self.active or args != (sp + 352, sp + 336, sp + 368):
            self.slot = None
            return
        xyz = tuple(bytes(self.cpu.mem_read(sp + i, 12)) for i in range(336, 432, 16))
        key = (self.generation, self.owner, self.get(self.owner + 0x3C),
               sp, args, mxcsr, xyz, self.get(sp + 124))
        if self.replay and self.slot and key == self.slot[0]:
            _, data, state = self.slot
            for offset, word in zip(self.scratch, data):
                self.put(sp + offset, word)
            for name, value in zip(self.changed, state):
                self.cpu.reg_write(getattr(self.x, "UC_X86_REG_" + name), value)
            self.hits += 1
            self.work -= 1  # the hook at PREP ran before executing its instruction
            self.cpu.reg_write(self.x.UC_X86_REG_EIP, PLANES)
        else:
            self.pending = key

    def snapshot(self):
        return (self.regs((*self.changed, "EBX", "ESI", "EDX", "EBP", "ESP")),
                bytes(self.cpu.mem_read(STACK - 1024, 1024)),
                bytes(self.cpu.mem_read(OBJ, 0x200)),
                self.get(QUEUE, 8), self.get(NEXT), self.get(READY))

    def observe(self, cpu, pc, size, data):
        if PREP <= pc < PLANES:
            self.work += 1
        if pc not in VISITS and pc not in (PREP, self.active, API, API+4, API+8, 0x0141AFE0):
            return
        sp, = self.regs(("ESP",))
        if pc in (API, API+4, API+8, 0x0141AFE0):
            self.stub(pc, sp)
            return
        if pc == self.active:
            self.slot = self.active = self.owner = None
            return
        if pc in VISITS:
            self.count[pc] += 1
        if pc == SECOND:
            self.owner = self.get(sp + 4)
            require(self.active is None and self.owner in (OBJ, OBJ + 0x200), "unexpected owner")
            self.generation += 1
            self.active = self.get(sp)
        if pc == TEST and self.count[TEST] == 2:
            if self.mode == "matrix":
                self.put(OBJ + 0x130, bits(13))
            if self.mode == "bounds":
                self.put(MODEL + 0x20, bits(0.5))
            if self.mode == "cancel":
                self.generation += 1  # injected invalidation, even with identical bytes
            if self.mode == "stamp":
                self.put(OBJ + 0x3C, 2)
            if self.mode == "bank":
                self.put(0x01F910AC + 4, 0)
        if pc == PREP:
            self.prepare(sp)
        if pc == PLANES:
            self.ends.append(self.snapshot())
            if self.pending:
                self.slot = (self.pending, tuple(self.get(sp + i) for i in self.scratch),
                             self.regs(self.changed))
                self.pending = None

    def run(self, large=True):
        self.put(TASK + 0x5C, int(large))
        self.put(STACK, EXIT)
        self.put(STACK + 4, TASK)
        self.cpu.reg_write(self.x.UC_X86_REG_ESP, STACK)
        self.cpu.emu_start(JOB, EXIT, count=20000)
        require(self.regs(("EIP",)) == (EXIT,) and not self.active and not self.pending,
                "incomplete job")
        return self.count, self.ends, self.snapshot()

    def remaining(self):
        self.cpu.reg_write(self.x.UC_X86_REG_ESP, STACK)
        self.cpu.emu_start(CONSUME, CONSUME + 0xD8, count=1000)
        require(self.regs(("EIP",)) == (CONSUME + 0xD8,), "consumer missed")
        return self.regs(("EBX",))[0]


def check(image):
    for mode, hits, mask in (("normal", 2, 5), ("matrix", 1, 7), ("bounds", 1, 7),
                             ("bank", 2, 7), ("cancel", 1, 5), ("stamp", 1, 5),
                             ("padding", 1, 5), ("empty", 1, 7),
                             ("sphere", 0, 2), ("none", 0, 7)):
        for large in (True, False):
            reference = Worker(image, mode)
            baseline = reference.run(large)
            w = Worker(image, mode, True)
            require(w.run(large) == baseline, mode + " differential")
            require(reference.work == 221 * w.count[PLANES]
                    and reference.work - w.work == 221 * hits, "transform count")
            require(w.hits == hits and w.get(OBJ + 12) & 7 == mask, mode + " expectation")
            calls = 0 if mode == "none" else 3
            require(all(w.count[t] == 1 for t in (CELLS, LOD, AABB, FIRST, SECOND, SUBMIT))
                    and w.count[OFFER] == w.count[TEST] == calls
                    and w.count[BOX] + w.count[SPHERE] == calls, "phase counts")
            require(w.get(QUEUE) == OBJ and w.get(QUEUE+4) == bits(10)
                    and w.get(NEXT) == w.get(READY) == QUEUE + 8, "queue")
        print(mode, "hits", hits, "low mask", mask, "both grids match")
    # Identical local transform and model. The LOD parent changes admission
    # even though the submitted distance still belongs to the child.
    w = Worker(image, "normal", True)
    parent = OBJ + 0x3000
    w.cpu.mem_write(parent, bytes(w.cpu.mem_read(OBJ, 0x100)))
    w.put(parent + 0x20, 0)
    w.put(OBJ + 0x4C, parent)
    for stamp, distance, submitted in ((1, 150, 1), (2, 250, 1), (3, 10, 2)):
        w.put(parent + 0x10, bits(distance))
        w.put(STAMP, stamp, 2)
        w.run()
        require(w.count[LOD] == stamp and w.count[SUBMIT] == submitted
                and w.get(QUEUE + 8*submitted - 4) == bits(10), "parent admission")
    print("parent 150/250/10 produced submit/skip/submit with child distance 10")
    w = Worker(image, "normal", True)
    w.run()
    w.run(False)
    require(w.count[CELLS] == w.count[SUBMIT] == 1, "duplicate claim")
    require(w.remaining() == 2, "consumer original")
    w.put(OBJ + 12, 0xFFFFFFFF)
    require(w.remaining() == 0, "consumer must reread")
    w.put(STAMP, 2, 2)
    w.run(False)
    require(w.count[SUBMIT] == 2 and w.hits == 4, "new stamp reused old state")
    w.put(STAMP, 3, 2)
    w.put(OBJ + 0x28, 1 << 15)
    w.run()
    require(w.count[CELLS] == 3 and w.count[LOD] == 2 and w.get(AUX) == OBJ
            and w.get(0x01F2AF1C) == AUX + 8, "auxiliary path")
    w.put(NEXT, QUEUE + 0x10000)
    w.put(STAMP, 4, 2)
    w.run()
    w.run(False)
    require(w.count[CELLS] == 3 and w.get(OBJ + 0x3C) == 3, "full queue")
    # Admission is tested once per cell, not a per-record reservation.
    for large in (True, False):
        w = Worker(image, "normal", True)
        w.put(0x01F42B91, 0, 1)
        w.put(NEXT, QUEUE + 0x10000 - 8)
        w.put(NODE + 4, NODE + 8)
        w.put(NODE + 8, OBJ + 0x200)
        w.cpu.mem_write(OBJ + 0x200, bytes(w.cpu.mem_read(OBJ, 0x100)))
        w.run(large)
        require(w.get(NEXT) == QUEUE + 0x10000 + 8 and w.get(READY) == QUEUE
                and w.count[SUBMIT] == 2 and w.hits == 4, "cell admission boundary")
    print("duplicate, consumer reread, new job, auxiliary and queue boundaries matched")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, required=True)
    check(ce_jit.read_image(parser.parse_args().exe))
