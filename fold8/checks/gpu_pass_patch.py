"""Instrument the pinned Fold8 DXVK in a private build, before ninja."""
import argparse
from hashlib import sha256
from pathlib import Path
import re

PIN = "6b2894669edb672372a6871b44e89366d1ea35a8f251529cfc9bcaa0100de7e3"
HEADER = Path(__file__).with_name("gpu_pass_counts.h")


def patch(source):
    if sha256(source).hexdigest() != PIN:
        raise ValueError("use a clean DXVK 19ed75f context from the Fold8 build")
    result = source.decode()

    def insert(before, after):
        nonlocal result
        if result.count(before) != 1:
            raise ValueError("DXVK source mismatch")
        result = result.replace(before, after)

    insert('namespace dxvk {', HEADER.read_text()+'\nnamespace dxvk {')
    insert('    m_frameCount += 1u;', '    m_frameCount += 1u;\n    fold8Passes.finish();')
    insert('    if (this->copyImageClear(dstImage,',
           '    if (fold8Passes.enabled) ++fold8Passes.copies;\n    if (this->copyImageClear(dstImage,')
    begin = result.index('  bool DxvkContext::copyImageInline(')
    end = result.index('\n  }', begin)
    part = result[begin:end]
    part = part.replace('    if (!m_flags.test(DxvkContextFlag::GpRenderPassActive))',
                        '    if (fold8Passes.enabled) ++fold8Passes.inlineTries;\n'
                        '    if (!m_flags.test(DxvkContextFlag::GpRenderPassActive))', 1)
    part = part.replace('    // Ignore non-2D', '    if (fold8Passes.enabled) ++fold8Passes.active;\n    // Ignore non-2D')
    part = part.replace('    // Make sure we can actually hit all the fast paths', '''    if (fold8Passes.enabled) {
      ++fold8Passes.eligible;
      if (!m_device->features().khrMaintenance10.maintenance10) ++fold8Passes.noM10;
      if (!srcImage.hasUnifiedLayout() || !dstImage.hasUnifiedLayout()) ++fold8Passes.layout;
    }''')
    if part.count('return true;') != 1:
        raise ValueError("unexpected inline return")
    part = part.replace('    return true;', '    if (fold8Passes.enabled) ++fold8Passes.inlined;\n    return true;')
    result = result[:begin]+part+result[end:]
    # Count the actual VkRenderingInfo, after DXVK has adjusted secondary loads and stores.
    result, count = re.subn(r'^( +)(m_cmd->cmdBeginRendering\([^\n]*&renderingInfo\);)$',
                           r'\1if (fold8Passes.enabled) fold8Passes.begin(renderingInfo);\n\1\2',
                           result, flags=re.M)
    if count != 10 or result.count("++fold8Passes.") != 7:
        raise ValueError("unexpected rendering or copy sites")
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("dxvk", type=Path)
    path = cli.parse_args().dxvk.resolve() / "src/dxvk/dxvk_context.cpp"
    if (path.resolve().is_relative_to(Path(__file__).resolve().parents[2]) or path.is_symlink()
            or not path.resolve().is_relative_to(path.parents[2]) or path.stat().st_nlink != 1):
        cli.error("use an external build tree")
    text = patch(path.read_bytes())
    path.write_text(text)
