"""Install the Fold8 shader hook in a private checkout of the pinned DXVK."""
import argparse
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
VERSION = "e9fadd8f7276c929077fc4bc168c68a85f905e8b41d8d5ae0eb1809fefdc5a4c"
HOOK = '#include "fold8_shader.h"\n'
RETURN = "    return SpirvCodeBuffer(spirvBuilder.getSpirvBinary());"
BODY = """    auto code = spirvBuilder.getSpirvBinary();
    if (m_metadata.stage == VK_SHADER_STAGE_FRAGMENT_BIT || m_metadata.stage == VK_SHADER_STAGE_VERTEX_BIT)
      fold8_shader::process(code);
    return SpirvCodeBuffer(std::move(code));"""
EMPTY = "static constexpr Entry table[] = { {} };\n"


def install(root):
    root = root.resolve()
    folder = (root / "src/dxvk").resolve()
    src = folder / "dxvk_shader_ir.cpp"
    if (root.is_relative_to(HERE.parents[1]) or not folder.is_relative_to(root)
            or src.is_symlink() or src.stat().st_nlink != 1):
        raise ValueError("use a private DXVK source tree outside the clone")
    original = src.read_bytes()
    if sha256(original).hexdigest() != VERSION or original.count(RETURN.encode()) != 1:
        raise ValueError("expected unmodified dxvk_shader_ir.cpp from DXVK 19ed75f")
    if any((folder / f).exists() for f in ("fold8_shader.h", "fold8_shader_table.h")):
        raise ValueError("shader hook already present")
    with (folder / "fold8_shader.h").open("xb") as out:
        out.write((HERE / "gpu_shader.h").read_bytes())
    with (folder / "fold8_shader_table.h").open("x") as out:
        out.write(EMPTY)
    src.write_text(HOOK + original.decode().replace(RETURN, BODY))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dxvk", type=Path)
    try:
        install(parser.parse_args().dxvk)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
