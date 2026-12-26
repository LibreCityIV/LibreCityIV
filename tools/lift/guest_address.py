"""Use one checked host base for a run of guest field accesses.

The caller supplies instructions from one basic block after register binding.
Only exact, single-statement forms with no change of the address register
qualify. No access is reordered, merged or widened by the lifter.
"""
import re


_GPR = r"_r_e(?:[abcd]x|[sb]p|[sd]i)"
_XMM = r"_r_xmm[0-7]"
_ADDRESS = re.compile(r"\((?P<base>" + _GPR + r")(?: \+ (0x[0-9A-F]{8}u))?\)")
_VALUE = rf"(?:{_GPR}|0x[0-9A-F]+u|R(?:8[HL]|16)\({_GPR}\))"
_STORE = re.compile(rf"(?:wr(?:8|16|32)\(@, {_VALUE}\)|wrss\(@, {_XMM}\.f32\[0\]\)"
                    rf"|wrsd\(@, {_XMM}\.f64\[0\]\)|wrxm\(@, {_XMM}\));")
_LOAD = re.compile(rf"(?:({_GPR}) = \(uint32_t\)\(rd32\(@\)\)"
                   rf"|sse_load_ss\(&{_XMM}, rdss\(@\)\)"
                   rf"|sse_load_sd\(&{_XMM}, rdsd\(@\)\)|{_XMM} = rdxm\(@\));")
_ACCESS = re.compile(r"\b((?:rd|wr)(?:8|16|32|ss|sd|xm))\(@")


def _field(lines):
    if len(lines) != 1 or "_r_e" not in lines[0]:
        return None
    line = lines[0]
    match = _ADDRESS.search(line)
    if not match:
        return None
    base = match["base"]
    form = line[:match.start()] + "@" + line[match.end():]
    if not _STORE.fullmatch(form):
        load = _LOAD.fullmatch(form)
        if not load or load[1] == base:
            return None
    offset = int(match[2][:-1], 16) if match[2] else 0
    if offset >= 0x80000000:
        offset -= 1 << 32
    if abs(offset) > 65535:
        return None
    return base, offset, form


def lower_addresses(instructions):
    """Keep the original instruction indices for annotations and labels."""
    out = list(instructions)
    fields = [_field(lines) for lines in instructions]
    i = 0
    while i < len(fields):
        if fields[i] is None:
            i += 1
            continue
        start = i
        base = fields[i][0]
        while i < len(fields) and fields[i] and fields[i][0] == base:
            i += 1
        offsets = {f[1] for f in fields[start:i]}
        if len(offsets) < 6:
            continue
        # Normalize negative offsets in unsigned 32-bit arithmetic first.
        # The largest displacement bounds all additions from that anchor.
        low = min(0, min(offsets))
        span = max(offsets) - low
        anchor = base if low == 0 else f"{base} - {-low}u"
        for j in range(start, i):
            _, offset, form = fields[j]
            fast = _ACCESS.sub(rf"_gta4_\1(_field_base, {offset - low}u", form)
            out[j] = [fast]
        out[start][:0] = ["{", f"uint32_t _anchor = {anchor};",
                         f"if (__builtin_expect(_anchor <= UINT32_MAX - {span}u, 1)) {{",
                         "uint8_t *const _field_base = _gta4_m + _anchor;"]
        out[i - 1].extend(["} else {", *(p[0] for p in instructions[start:i]), "}", "}"])
    return out
