"""Conservative MSVC x86 switch recovery shared by CFG discovery and lifting."""
import warnings

SCAN_LIMIT = 512


def scan_limit(read_va, jump_va, table_va):
    # Relocations alone cannot distinguish adjacent tables. Only extend a scan
    # for the contiguous cmp r32, imm32 / ja rel32 / jmp [r32*4 + table] form.
    if jump_va is None:
        return SCAN_LIMIT
    raw = read_va(jump_va - 12, 19)
    if (len(raw) != 19 or raw[6:8] != b"\x0f\x87" or raw[12:14] != b"\xff\x24"
            or raw[14] & 0xC7 != 0x85 or int.from_bytes(raw[15:], "little") != table_va):
        return SCAN_LIMIT
    index = (raw[14] >> 3) & 7
    if index == 4 or not ((index == 0 and raw[1] == 0x3D)
                          or (raw[0] == 0x81 and raw[1] == 0xF8 + index)):
        return SCAN_LIMIT
    count = int.from_bytes(raw[2:6], "little") + 1
    if not SCAN_LIMIT < count <= 65536:
        return SCAN_LIMIT
    # The long CE switch has dense mov eax, imm32 / ret leaves up to the
    # default arm. Verify instruction boundaries before treating data as code.
    first = jump_va + 7
    default = jump_va + int.from_bytes(raw[8:12], "little", signed=True)
    if default != first + 6 * count:
        return SCAN_LIMIT
    leaves = read_va(first, count * 6)
    if (len(leaves) != 6 * count or leaves[::6] != b"\xb8" * count
            or leaves[5::6] != b"\xc3" * count):
        raise ValueError(f"unverified case boundaries at {jump_va:#x}")
    return count


def resolve_jumptable(table_va, text_lo, text_hi, reloc_vas, read_va, jump_va=None):
    """Read table entries. Only the legacy fallback allows absent relocations."""
    limit = scan_limit(read_va, jump_va, table_va) if reloc_vas else SCAN_LIMIT
    targets = []
    for i in range(limit):
        slot = table_va + 4 * i
        if reloc_vas is not None and slot not in reloc_vas:
            break
        raw = read_va(slot, 4)
        if len(raw) != 4:
            break
        dest = int.from_bytes(raw, "little")
        if not text_lo <= dest < text_hi or (reloc_vas and dest in reloc_vas):
            break
        if limit > SCAN_LIMIT and dest != jump_va + 7 + 6 * i:
            raise ValueError(f"unexpected case {i} at {jump_va:#x}")
        targets.append(dest)
    if limit > SCAN_LIMIT and len(targets) != limit:
        raise ValueError(f"incomplete guarded jump table at {jump_va:#x}: {len(targets)}/{limit}")
    if len(targets) == SCAN_LIMIT and reloc_vas and table_va + 4 * limit in reloc_vas:
        warnings.warn(f"switch at table {table_va:#x} reached {limit} entries, "
                      "possible adjacent tables, keeping the original limit", stacklevel=2)
    return targets
