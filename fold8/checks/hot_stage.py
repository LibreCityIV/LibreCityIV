"""Pin hot Fold8 CE functions before staging them for both PGO passes."""
import hashlib
import re

import port_codegen
from tools.lift.hot_registers import HOT_FUNCTIONS, localize_hot_chunk

# Complete original definitions, including instruction comments. Addresses alone
# must never authorize the optimization on a different game or changed lift.
REVIEWED = {
    "01153270": "f1fe8ba7f7d76ba10a57a4f82a3377b563275c1078ae2bd62ad71d553ccd38d5",
    "01199040": "8d4657a0ba66970baf1535babba931d303fe686e50a9aef5a06a48fa5d9748cf",
    "0123DB80": "90a74bc6220673e616d91b825ce4821cb80c5ed43c45ff117dc89d91addee1a0",
    "0101FE90": "993a5cd384a6fa8f29660c54a9913aeed21d9321eed36520b4957f4e95b93e6f",
    "0123F600": "2d8cda53b032ae49bc6ae4181aa9aa87e9984decc644788dec6bd3e8bab92e39",
    "011FD0A0": "a06e8ee1f8210fb5cf56c23f0bb87407360a58451b26c44d54c8eea4bd4e50a4",
    "0147E600": "c510c941eace1d8bf8b87d82d345b30bcaf064a7e657356bca2a4bf6f4d3652d",
    "010F5C80": "d8ce8312ff4c0bee5c8e26ce95d6624d374700e12d00d6b33c8268b4fc63cc78",
    "01459EE0": "d06019a501d3075c0dbfaa95b6998a5068ebf1f7b7f5709fc58598a296c0ee4a",
    "010D98E0": "5beaf1622bf3872a251a9f947ea1129b5eb47ffbf0dfd65195856b7112ba2e0c",
}


def stage_chunk(text, addresses):
    def rewrite(match):
        address = match[1]
        if address not in addresses or address in seen:
            raise ValueError(f"{address}: unexpected or duplicate hot definition")
        original = match[0]
        if hashlib.sha256(original.encode()).hexdigest() != REVIEWED[address]:
            raise ValueError(f"{address}: unreviewed hot definition")
        updated = localize_hot_chunk(original)
        if updated == original or localize_hot_chunk(updated) != updated:
            raise ValueError(f"{address}: missing or unstable register promotion")
        seen.add(address)
        return updated

    seen = set()
    pattern = r"^void L_(" + "|".join(HOT_FUNCTIONS) + r")\(CPU \* __restrict c\)\n\{.*?^\}"
    result = re.sub(pattern, rewrite, text, flags=re.M | re.S)
    if addresses != seen:
        raise ValueError("missing hot definitions")
    return result


def prepare(src, out, addresses, replacements):
    if set(HOT_FUNCTIONS) != REVIEWED.keys() or not REVIEWED.keys() <= addresses:
        raise ValueError("hot functions differ from the reviewed dispatch set")
    locations = port_codegen.locate_leaves(src.glob("gta4_chunk_*.c"), REVIEWED)
    for path in sorted(set(locations.values())):
        # A weighted chunk can also hold one of the original twelve leaves.
        previous = replacements.get(path, path)
        expected = {va for va, unit in locations.items() if unit == path}
        edited = stage_chunk(previous.read_text(), expected)
        dest = out / path.name
        dest.write_text(edited)
        replacements[path] = dest
    print(f"Fold8 hot transfers: {len(locations)} functions in {len(set(locations.values()))} units")
