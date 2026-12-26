"""Fold8 CE transfer-only register promotion for a small allowlist of lifted C functions."""
import re

# Hot worker and main-thread functions in the Fold8 CE a6 profile. Only
# straight-line transfers are eligible. Unknown syntax ends a region.
HOT_FUNCTIONS = (
    "01153270", "01199040", "0123DB80", "0101FE90", "0123F600",
    "011FD0A0", "0147E600", "010F5C80", "01459EE0", "010D98E0",
)
_HOT_FUNCTION = re.compile(
    r"^void L_(" + "|".join(HOT_FUNCTIONS) + r")\(CPU \* __restrict c\)\n\{.*?^\}", re.M | re.S)
_HOT_LINE = re.compile(r"    (.*?) +/\* [0-9A-F]{8}: (?:mov|movzx|movaps|movups|movss|lea) .*? \*/")
_HOT_REGISTER = re.compile(r"c->(e(?:ax|bx|cx|dx|si|di|bp|sp)\b|xmm\[[0-7]\])")
_HOT_ADDRESS = r"\((?:GVA\(K\)|R(?: \+ R\*[1248])?(?: \+ K)?)\)"
_HOT_MOVE = re.compile("|".join((
    rf"R = \(uint32_t\)\((?:R|K|GVA\(K\)|{_HOT_ADDRESS}|rd32\({_HOT_ADDRESS}\)|\(rd(?:8|16)\({_HOT_ADDRESS}\)\))\);",
    rf"wr32\({_HOT_ADDRESS}, (?:R|K|GVA\(K\))\);",
    rf"X = (?:X|rdxm\({_HOT_ADDRESS}\));",
    rf"wrxm\({_HOT_ADDRESS}, X\);",
    rf"sse_load_ss\(&X, rdss\({_HOT_ADDRESS}\)\);",
    rf"wrss\({_HOT_ADDRESS}, X\.f32\[0\]\);",
    r"X\.f32\[0\] = X\.f32\[0\];",
)))


def hot_regions(body):
    """Yield half-open line intervals. Calls, branch targets and flags are barriers."""
    first = None
    lines = body.splitlines()
    for i, line in enumerate(lines + [""]):
        match = _HOT_LINE.fullmatch(line)
        if match and not re.search(r"\b[RXK]\b", match[1]):
            shape = _HOT_REGISTER.sub(lambda m: "X" if m[1][0] == "x" else "R", match[1])
            shape = re.sub(r"0x[0-9A-F]+u?", "K", shape)
            if _HOT_MOVE.fullmatch(shape):
                if first is None:
                    first = i
                continue
        if first is not None:
            if i - first >= 3:
                yield first, i
            first = None


def localize_hot_moves(lines):
    # The guest address window and CPU are disjoint. Keep every guest
    # access in its original order, and commit all changed registers
    # before leaving this single-entry region. Preserve all XMM lanes.
    registers = {}
    written = set()

    def reg(m):
        key = m[1]
        return registers.setdefault(key, "_hr_" + key.replace("[", "").replace("]", ""))

    statements = []
    for line in lines:
        dst = re.match(r"    (?:sse_load_ss\(&)?c->(xmm\[[0-7]\]|e[a-z]{2})", line)
        if dst:
            written.add(dst[1])
        statements.append("    " + _HOT_REGISTER.sub(reg, line))
    loads = [f"        {'XMM' if k.startswith('x') else 'uint32_t'} {v} = c->{k};"
             for k, v in registers.items()]
    stores = [f"        c->{k} = {v};" for k, v in registers.items() if k in written]
    return ["    { /* Fold8 local transfers */", *loads, *statements, *stores, "    }"]


def localize_hot_chunk(text: str) -> str:
    """Transform a generated translation unit. Idempotent on its own output."""
    def local(match):
        body = match[0]
        lines = body.splitlines()
        for first, last in reversed(list(hot_regions(body))):
            lines[first:last] = localize_hot_moves(lines[first:last])
        return "\n".join(lines)

    return _HOT_FUNCTION.sub(local, text)
