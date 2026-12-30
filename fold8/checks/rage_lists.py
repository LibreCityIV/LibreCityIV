"""Exercise CE list identity and future demand on a synthetic world, off device.

Pass --exe to the same pinned CE loader used by ce_compare. Requires pefile
and Unicorn. No game bytes are exported. The two workers are stepped serially.
The event boundaries are CPU calls, not successful GPU writes or samples.
"""
import argparse
import gc
from pathlib import Path

import ce_cases
import ce_jit

# Guest VA after relocation. The two rings contain 128 records apiece.
QUEUE, CONTEXT, WORKER = 0x01B64EC8, 0x01B05C58, 0x01B037D0
WRITER, READER = WORKER + 0xFC0, WORKER + 0xFC4
SLOTS, COUNT, STRIDE = 0x01B76BC0, 0x01B7A720, 0x3B64
POST = 0x01B328F4
BEGIN, END = 0x0126BEC0, 0x0126BBD0
SCENE, SPRITES = 0x0146E5F0, 0x012D9D70
DRAW_SCENE, SCRIPT_2D = 0x01836FF4, 0x01836FB4
GBUFFER, LIGHTS = 0x0187A144, 0x0187A184
# Synthetic addresses, never exposed by the result.
OBJ, STREAM, TLS, DEVICE = 0x3000000, 0x3010000, 0x3040000, 0x3050000
STACK, EXIT = 0x30F0000, 0x30F8000
OWNER, TEXTURE = OBJ + 0x2000, OBJ + 0x2200


def require(ok, name):
    if not ok:
        raise ValueError(name)


class Engine:
    """Run real constructors, queue operations, command dispatch and sprite filter."""

    def __init__(self, image, bank):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE, x86_const
        # A previous Unicorn callback cycle retains a full CE image until GC.
        gc.collect()
        self.x = x86_const
        self.cpu = Uc(UC_ARCH_X86, UC_MODE_32)
        self.cpu.mem_map(ce_cases.BASE, (len(image) + 4095) & ~4095)
        self.cpu.mem_write(ce_cases.BASE, image)
        self.cpu.mem_map(OBJ, 0x100000)
        self.cpu.mem_map(0, 4096)  # FS base zero in this 32-bit test
        self.put(0x2C, TLS + 0x1000)
        self.put(TLS + 0x1000, TLS)
        self.put(0x0213BA14, 0)
        self.put(POST, OWNER)
        self.put(OWNER + 16, TEXTURE)
        self.put(0x01C8B1B8, 0)
        self.put(0x019C27A0, 1)
        self.put(QUEUE + 0x2048, bank)
        self.put(QUEUE + 0x203C, 0xFFFFFFFE)
        self.put(CONTEXT, STREAM)
        self.put(CONTEXT + 4, STREAM + 0x10000)
        self.put(CONTEXT + 16, bank ^ 1)
        self.put(CONTEXT + 20, bank)
        self.put(WRITER, bank)
        self.put(READER, bank)
        self.put(0x01AF09F6, 0, 1)
        self.put(0x01B1E908, 1, 1)
        self.put(0x01B1E909, 0, 1)
        self.put(0x01AFC250, 106, 1)
        self.put(0x01AFC253, 0, 1)
        self.events = []
        self.visits = []
        self.accepted = []
        self.cpu.hook_add(UC_HOOK_CODE, self.observe)

    def put(self, at, value, size=4):
        self.cpu.mem_write(at, value.to_bytes(size, "little"))

    def get(self, at, size=4):
        return int.from_bytes(self.cpu.mem_read(at, size), "little")

    def arg(self, n):
        return self.get(self.cpu.reg_read(self.x.UC_X86_REG_ESP) + 4 * (n + 1))

    def leave(self, pop=0):
        sp = self.cpu.reg_read(self.x.UC_X86_REG_ESP)
        self.cpu.reg_write(self.x.UC_X86_REG_EIP, self.get(sp))
        self.cpu.reg_write(self.x.UC_X86_REG_ESP, sp + 4 + 4 * pop)
        self.cpu.reg_write(self.x.UC_X86_REG_EAX, 0)

    def run(self, start, *args, this=OBJ, stop=EXIT, stack=STACK):
        self.cpu.reg_write(self.x.UC_X86_REG_ESP, stack)
        self.cpu.reg_write(self.x.UC_X86_REG_ECX, this)
        for i, value in enumerate((EXIT, *args)):
            self.put(stack + 4 * i, value)
        return self.resume(start, stop)

    def resume(self, start, stop):
        self.cpu.emu_start(start, stop, count=50000)
        require(self.cpu.reg_read(self.x.UC_X86_REG_EIP) == stop, "incomplete CE call")
        return self.cpu.reg_read(self.x.UC_X86_REG_EAX)

    def record(self, p):
        return tuple(self.get(p + i) for i in range(0, 20, 4))

    def observe(self, cpu, pc, size, data):
        x = self.x
        if pc == 0x0126E0D9:
            # Keep CE's command stepping. Model unrelated slot-1 bodies as
            # void returns, including geometry, state changes and other passes.
            cmd = cpu.reg_read(x.UC_X86_REG_ECX)
            vt = self.get(cmd)
            if (vt not in (0x01811824, 0x01811840) and
                    (vt, self.get(cmd + 8)) not in ((0x01814C94, SCENE), (0x0181909C, SPRITES))):
                cpu.reg_write(x.UC_X86_REG_EIP, pc + size)
        elif pc == 0x012D23E5:  # actual result of 012D2440, before the caller ignores it
            self.accepted.append(cpu.reg_read(x.UC_X86_REG_EAX) & 255)
        elif pc == 0x012BF570:
            # Skip preceding post effects. Execute only the actual final call site.
            self.edi = cpu.reg_read(x.UC_X86_REG_EDI)
            cpu.reg_write(x.UC_X86_REG_EDI, cpu.reg_read(x.UC_X86_REG_ECX))
            cpu.reg_write(x.UC_X86_REG_EIP, 0x012C03AE)
        elif pc == 0x012BE7C0:
            require(self.arg(-1) == 0x012C03C0 and self.arg(2) == 10, "wrong pass")
            self.events.append(("write", self.arg(0)))
            p = self.get(TLS + 0x8C8)
            offset, last, kind, state, sequence = self.record(p)
            base = self.get(CONTEXT + self.get(CONTEXT + 16) * 4)
            require(self.get(base + offset) == 0x01811824, "not a start marker")
            require(self.get(base + offset + 12) == kind and state == 3, "record")
            require(sequence == self.get(CONTEXT + 32), "list serial")
            self.visits.append((kind, self.get(CONTEXT + 24) - offset, last))
            self.leave(3)
        elif pc == 0x012C03C0:
            cpu.reg_write(x.UC_X86_REG_EDI, self.edi)
            self.leave()
        elif pc == 0x00DC2B70:
            require(self.arg(-1) in (0x012DA607, 0x012DAB0F, 0x0146E444), "bind caller")
            self.events.append(("bind", self.arg(0)))
            self.leave()
        elif pc in (0x012641D0, 0x01264040):
            self.events.append(("quad", self.get(TLS + 0x8C8) != 0))
            self.leave()
        elif pc in (0x01218980, 0x01789CC0, 0x01263C20,  # worker bookkeeping
                    0x012BE6F0, 0x012BEFB0, 0x00DC2BE0, 0x00DC2C20, 0x0128C260,
                    0x012D8320, 0x012B4440, 0x012B3950, 0x01246C80, 0x012B45F0,
                    0x012F5330, 0x01290170, 0x01357100, 0x00E0C610, 0x00D921B0,
                    0x01346660, 0x01346610, 0x01416B50, 0x0128E950, 0x012895C0,
                    0x01445440, 0x0124B7A0,  # non-sprite viewport and HUD work
                    0x01268F10, 0x012D9240, 0x012D95B0, 0x01268EF0, 0x01495CC0,
                    0x01265E90, 0x00DC09D0, 0x00DC0BF0, 0x01287C00):
            self.leave()
        elif pc in (0x01491D20, 0x00F6C220):
            self.leave(1)
        elif pc == DEVICE + 0x2000:
            self.leave(7)

    def command(self, size, ctor, *args):
        p = self.run(0x0126C3A0, size, 0)
        require(p != 0, "command allocation")
        self.run(ctor, *args, this=p)
        self.run(0x00E29E30, p)
        require(((self.get(p + 4) >> 14) & 2047) == (size + 15) // 16, "command size")

    def short_list(self, kind, scene=False):
        # Minimal command counts make the ring overflow witness deterministic.
        self.command(16, BEGIN, kind)
        p = self.get(TLS + 0x8CC)
        if scene:
            self.put(OBJ + 4, 1)
            self.command(16, 0x00F71CF0, SCENE, OBJ + 4)
        self.command(16, END)
        require(self.get(TLS + 0x8CC) == 0, "unclosed list")
        return p

    def request(self, layer=1):
        self.put(0x01B6B26B, layer, 1)
        self.put(0x01B6B234, 1)
        ctx = OBJ + 0x1000
        self.put(ctx + 8, ctx + 32)
        for i, value in enumerate([0x3F000000] * 4 + [0] + [255] * 4):
            self.put(ctx + 32 + 4 * i, value)
        self.run(0x00F77260, ctx, stack=STACK - 0x10000)

    def reset(self, tick):
        self.put(0x01B03604, tick)
        self.put(0x01B761C0, 4)
        self.put(0x01B1D804, OBJ + 0x5000)
        self.run(0x012D92B0)

    def publish(self, alternate=False):
        # Enter after the wait, at the producer's bank handoff.
        self.cpu.reg_write(self.x.UC_X86_REG_EDI, 1)
        self.cpu.reg_write(self.x.UC_X86_REG_ESI, WORKER)
        if alternate:
            self.run(0x0126A7ED, stop=0x0126A820)
        else:
            self.run(0x01268DC8, stop=0x01268E01)

    def drain(self, discard=False, late_layer=None):
        # Two worker continuations. Stop before signalling the producer.
        if discard:
            self.cpu.reg_write(self.x.UC_X86_REG_EDI, WORKER)
            self.run(0x0126A2D9, stop=0x0126A2FE)
        else:
            self.cpu.reg_write(self.x.UC_X86_REG_ESI, WORKER)
            if late_layer is not None:
                # As in 1303, the request arrives inside copy.queue after the
                # write. Step the producer on separate TLS and a separate stack.
                self.run(0x01268C2C, stop=0x012D21DE)
                require(self.events == [WRITE], "request must follow the first write")
                saved = self.cpu.context_save()
                self.put(TLS + 0x1000, TLS + 0x2000)
                self.request(late_layer)
                self.put(TLS + 0x1000, TLS)
                self.cpu.context_restore(saved)
                self.resume(0x012D21DE, 0x01268C56)
            else:
                self.run(0x01268C2C, stop=0x01268C56)
        require(not self.get(TLS + 0x8C8), "execution leaked its record")

    def viewport(self):
        # PostRenderViewport, both layer calls, stop before later HUD work.
        phase, view = OBJ + 0x3000, OBJ + 0x5000
        self.put(phase + 0x940, view)
        self.put(view + 0x540, 1)
        self.put(0x01B1D804, view)
        self.run(0x0146DC00, this=phase, stop=0x01491980)

    def phase(self, vtable, flags=0x1000, scene=1, mode=1):
        # Slot 7 constructs the list, slot 8 emits its contents. The synthetic
        # viewport, flags and scene number are inputs, not measured game state.
        b = self.get(CONTEXT + 20)
        base = self.get(CONTEXT + 4 * b)
        offset = self.get(CONTEXT + 28)
        first = offset
        self.put(OBJ, vtable)
        self.put(0x019CE488, 1, 1)
        self.put(OBJ + 0x8E8, flags)
        self.put(OBJ + 0x938, scene)
        self.put(OBJ + 0x940, mode)  # target for Script2d, branch for DrawScene
        self.put(OBJ + 0x960, OBJ + 0x6000)
        self.run(self.get(vtable + 28))
        end = self.get(CONTEXT + 28)
        ring = QUEUE + 0x24 + b * 0x100C
        p = ring + 32 * self.get(ring + 0x1000)
        kind = {DRAW_SCENE: 15, SCRIPT_2D: 13, GBUFFER: 31, LIGHTS: 1}[vtable]
        require(self.accepted[-1] == 1 and self.get(p) == first and
                self.get(p + 8) == kind and self.get(p + 12) == 2 and
                self.get(p + 20) == flags and not self.get(TLS + 0x8CC), "closed list")
        commands = []
        while offset < end:
            cmd = base + offset
            size = ((self.get(cmd + 4) >> 14) & 2047) * 16
            require(0 < size <= end - offset, "command span")
            commands.append((self.get(cmd), self.get(cmd + 8), self.get(cmd + 12)))
            offset += size
        require(commands[0][0] == 0x01811824 and commands[0][2] == kind and
                commands[-1][0] == 0x01811840 and
                self.get(p + 4) == (self.get(base + end - 12) & 0x3FFF), "markers")
        return commands


WRITE = ("write", TEXTURE)
BIND = ("bind", TEXTURE)
QUAD = ("quad", True)


def futures(image, b, mode):
    """Same initial write and empty banks, then different continuations."""
    cases = {
        "withheld": [WRITE, WRITE],
        "fresh": [WRITE, WRITE, BIND, QUAD],
        "no-scene": [WRITE, BIND, QUAD],
        "invalid-scene": [WRITE, BIND, QUAD],
        "no-effect": [WRITE, BIND, QUAD],
        "replaced": [WRITE, ("write", TEXTURE + 4), BIND, QUAD],
        "masked": [WRITE],
        "early": [WRITE, BIND, QUAD, WRITE],
        "other-layer": [WRITE],
        "other-target": [WRITE],
        "discard": [WRITE],
        "viewport": [WRITE, BIND, ("quad", False)],
        "viewport-1": [WRITE, BIND, ("quad", False)],
    }
    for case, want in cases.items():
        g = Engine(image, b)
        generated = g.phase(DRAW_SCENE, mode=mode)
        require(sum(cmd[1] == SCENE for cmd in generated) == 1, "scene callback")
        g.publish()
        require(g.get(READER) == b and g.get(WRITER) == b ^ 1, "handoff")
        require(g.get(COUNT) == g.get(COUNT + STRIDE) == 0, "pending sprite")
        layer = int(case in ("other-layer", "viewport-1"))
        g.drain(late_layer=None if case == "withheld" else layer)
        require(g.events == [WRITE] and g.visits[0][0] == 15, "initial write")
        if case != "withheld":
            slot = (b ^ 1) * STRIDE
            require(g.get(COUNT + slot) == 1 and g.get(SLOTS + slot) == TEXTURE, "slot")
        if case == "replaced":
            g.put(OWNER + 16, TEXTURE + 4)
        if case in ("fresh", "withheld", "replaced", "invalid-scene", "no-effect"):
            commands = g.phase(DRAW_SCENE, flags=0 if case == "no-effect" else 0x1000,
                               scene=0xFFFFFFFF if case == "invalid-scene" else 1, mode=mode)
            if case == "invalid-scene":
                require(len(commands) == 2, "empty scene list")
        direct = case in ("viewport", "viewport-1", "masked")
        if not direct:
            g.phase(SCRIPT_2D, mode=2 if case == "other-target" else 1)
        if case == "early":
            g.phase(DRAW_SCENE, mode=mode)
        g.publish(alternate=True)
        if direct:
            g.put(0x01AF09F6, int(case == "masked"), 1)
            g.viewport()
        else:
            g.drain(discard=case == "discard")
        require(g.events == want, case)
    return len(cases)


def ring(image, b):
    # The 129th marker loses its enqueue. Its END can still extend the old tail.
    for overflow in (False, True):
        g = Engine(image, b)
        for i in range(127 + overflow):
            g.short_list(31)
        tail = g.short_list(15, scene=True)
        require(g.accepted == [1] * 128 + [0] * overflow, "ring capacity")
        require(g.get(QUEUE + 0x203C) == 126 + overflow, "sequence wrap")
        require(g.get(tail + 16) == 125, "last admitted serial")
        g.publish()
        g.drain()
        require(g.events == [WRITE], "last callback")
        want = (31, 64, 3) if overflow else (15, 32, 3)
        require(g.visits == [want], "misattribution counterexample")


def slots(image, b):
    g = Engine(image, b)
    count, slot = COUNT + b * STRIDE, SLOTS + b * STRIDE
    g.put(count, 199)
    g.request()
    require(g.get(count) == 200 and g.get(slot + 199 * 76) == TEXTURE, "last slot")
    g.put(OWNER + 16, TEXTURE + 4)
    g.request()
    require(g.get(count) == 200 and g.get(slot + 199 * 76) == TEXTURE, "full bank")
    g.reset(4)
    require(g.get(count) == 200, "repeat tick")
    g.reset(5)
    require(g.get(count) == 0 and g.get(slot + 199 * 76) == TEXTURE, "stale storage")
    g.request()
    require(g.get(count) == 1 and g.get(slot) == TEXTURE + 4, "new generation")


def reuse(image, b):
    # Neither a bind nor copy.end clears the slots. Return to this bank
    # through an empty intervening queue, with no second script request.
    for tick in (4, 5):
        g = Engine(image, b)
        g.request(layer=0)
        g.phase(DRAW_SCENE)
        g.phase(SCRIPT_2D)
        g.publish()
        g.drain()
        g.publish()
        g.drain()
        g.reset(tick)
        g.phase(SCRIPT_2D)
        g.publish()
        g.drain()
        want = [WRITE, BIND, QUAD] + ([BIND, QUAD] if tick == 4 else [])
        require(g.events == want, "same slot after bank rotation")


def camera(image, b):
    g = Engine(image, b)
    g.run(0x0146D1E0, 1, 0)
    g.phase(SCRIPT_2D)
    cmd = g.get(CONTEXT + 4 * b) + 16
    require(g.get(cmd) == 0x01811D10 and g.get(cmd + 0x41D, 1) == 1, "camera")
    g.run(0x0146D1E0, 0, 0)
    g.put(OWNER + 16, TEXTURE + 4)
    g.put(0x02185630, DEVICE)
    g.put(DEVICE, DEVICE + 0x1000)
    g.put(DEVICE + 0x103C, DEVICE + 0x2000)
    g.run(0x0126D170, this=cmd, stop=0x0146E444)
    require(g.get(OBJ + 0xD51, 1) == 0 and g.events == [("bind", TEXTURE + 4)], "late bind")


def lighting(image, b):
    g = Engine(image, b)
    geometry = g.phase(GBUFFER)
    lights = g.phase(LIGHTS)
    require([arg for vt, fn, arg in lights if (vt, fn) == (0x0187A1E0, 0x01463040)]
            == list(range(5)), "lighting selectors")
    require(lights.count((0x01835B5C, 0x01456EF0, 0x3F800000)) == 2, "same command twice")
    require(sum(fn == 0x01456EF0 for vt, fn, arg in geometry) == 12, "shared handler")
    empty = Engine(image, b).phase(GBUFFER, scene=0xFFFFFFFF)
    require(len(empty) == 4 and len(geometry) == 130, "same kind, different work")


def check(image):
    for bank in (0, 1):
        lighting(image, bank)
        slots(image, bank)
        reuse(image, bank)
        camera(image, bank)
        ring(image, bank)
        n = sum(futures(image, bank, mode) for mode in (0, 1))
        print(f"bank {bank} passed 4 phases, slot lifetime, camera, 128/129 lists, {n} futures")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, required=True)
    check(ce_jit.read_image(parser.parse_args().exe))
