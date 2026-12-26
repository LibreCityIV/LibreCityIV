"""Build and validate a private Android microbenchmark of three CE translations.

From a clean checkout use --baseline/--ordered/--precise pointing to the three
chunks folders described in ce-precise.md, --exe, --out and optionally --jobs.
The output must be outside the repository. Run the resulting ce-fold-micro
with the number of an available CPU, or no argument to allow migration.
Keep the binary private. It contains original translations and data constants.
Use --summarize followed by one or more complete stdout CSVs from the same
fixed CPU. Report medians over all paired rounds. Positive change is slower.
No device access by this script.
"""
import argparse
import csv
import hashlib
from pathlib import Path
from statistics import median
import struct
import subprocess
import sys
import tempfile

import archive
import ce_aot
import ce_cases as ce
import ce_compare
import ce_jit
import ce_local
import ce_precise
import ce_promoted


VARIANTS = ('base', 'ordered', 'precise')
CASES = ('gjk_search', 'support_extra', 'overlap', 'adpcm', 'gjk', 'support', 'plane', 'unpack')
STACK = ce.ESP & ~4095
ARENA = 0x100000
HERE = Path(__file__).resolve().parent


def spans(addresses, gap=0):
    """Join close writes into the same reset copy. No gap for original constants."""
    result = []
    for address in sorted(addresses):
        if not result or address > result[-1][1] + gap:
            result.append([address, address + 1])
        else:
            result[-1][1] = address + 1
    return result


def code_names(variant, va):
    # Disjoint ELF symbol names only. Guest PCs embedded in code never change.
    if not 0 <= va < 1 << 28:
        raise ValueError('unexpected CE address')
    return va | ((VARIANTS.index(variant) + 1) << 28)


def namespace(tools, variant, work, objects, roots):
    merged = work / (variant + '-input.o')
    renamed = work / (variant + '.o')
    mapping = work / (variant + '.txt')
    subprocess.run([tools / 'ld.lld', '-r', '--gc-sections', '-o', merged,
                    *[f'--undefined=L_{v:08X}' for v in roots], *objects], check=True)
    symbols = subprocess.check_output([tools / 'llvm-nm', '-g', '--defined-only', merged], text=True)
    lines = []
    for line in symbols.splitlines():
        _, kind, name = line.split()
        if kind != 'T' or name[2:] not in ce_promoted.REFERENCE or not name.startswith('L_'):
            raise ValueError('unexpected code pulled into probe: ' + name)
        lines.append(f'{name} L_{code_names(variant, int(name[2:], 16)):08X}\n')
    mapping.write_text(''.join(lines))
    subprocess.run([tools / 'llvm-objcopy', '--redefine-syms', mapping, merged, renamed], check=True)
    return renamed


def hex_data(data):
    return '{' + ','.join(str(v) for v in data) + '}'


def fields(patches):
    return '(const struct patch[]){' + ''.join(
        f'{{{a}u,{len(data)}u,(const unsigned char[]){hex_data(data)}}},'
        for a, data in patches) + '{0}}'


def read_case(tc, image, libs, constants):
    ref = ce.reference(tc, image)
    calls = ce_compare.x86_calls(image, ref['path'])
    writes, counts = set(), []
    control = None
    for variant, lib in zip(VARIANTS, libs, strict=True):
        result = ce_aot.run(tc, image, lib, probe=True)
        ce_compare.validate(tc['name'], ref, result)
        ce_promoted.verify_writes(tc['name'], result['trace'])
        info = ce_aot._read_elf(lib, lib.stat().st_mtime_ns, lib.stat().st_size, True)[1]
        syms = {info['L_' + v][0]: int(v, 16) for v in ce_promoted.REFERENCE}
        ce_compare.check_calls(result['trace'], calls, syms)
        counts.append(result['count'])
        snapshot = result['state'], result['scratch']
        if control is not None and snapshot != control:
            raise ValueError(f"{tc['name']} {variant}: unexpected state change")
        control = snapshot
        for _, _, accesses in result['trace']:
            for kind, a, n in accesses:
                addr = a - ce_aot.MEM
                if not 0 <= addr < 1 << 32:
                    continue
                if ce.BASE <= addr and addr + n <= ce.BASE + len(image) and kind == 'r':
                    constants.update(range(addr, addr + n))
                elif (ce.DATA <= addr and addr + n <= ce.DATA + ARENA or
                      STACK <= addr and addr + n <= STACK + 4096):
                    if kind == 'w':
                        writes.update(range(addr, addr + n))
                else:
                    raise ValueError('unsupported guest access')
    state, scratch = control
    inputs = list(tc['mem'].items()) + [(ce.ESP, ce._words(ce.RETURN, *tc['args']))]
    outputs = [(a, data) for (a, _), data in zip(tc['out'], ref['out'], strict=True)]
    if any(not (ce.DATA <= a and a + len(data) <= ce.DATA + ARENA)
           for a, data in inputs[:-1] + outputs) or len(inputs[-1][1]) > 4096 - (ce.ESP - STACK):
        raise ValueError("unsupported input or output range")
    arena = bytearray(ARENA)
    for a, data in inputs + outputs:
        if ce.DATA <= a < ce.DATA + ARENA:
            arena[a-ce.DATA:a-ce.DATA+len(data)] = data
    # Prove that the output ranges reconstruct *all* arena writes.
    if hashlib.sha256(arena + scratch[ce.ESP-STACK:]).digest() != ref['memory']:
        raise ValueError("unaccounted output")
    resets = ','.join(f'{{{a}u,{b-a}u}}' for a, b in spans(writes, 128))
    fns = ','.join(f"L_{code_names(v, tc['va']):08X}" for v in VARIANTS)
    return (f'{{"{tc["name"]}", {tc["ecx"]}u, {tc["edx"]}u, {{{fns}}}, '
            f'{fields(inputs)}, {fields(outputs)}, (const struct interval[]){{{resets},{{0}}}}, '
            f'{hex_data(state)}, {hex_data(scratch)}}}'), counts, control


def validate_elf(exe, cases, image, sparse, anchors):
    """Replay the actual linked PIE in Unicorn, with only the observed constants."""
    symbols = ce_aot._read_elf(exe, exe.stat().st_mtime_ns, exe.stat().st_size, True)[1]
    result = []
    for tc, (counts, control) in zip(cases, anchors, strict=True):
        ref = ce.reference(tc, image)
        calls = ce_compare.x86_calls(image, ref['path'])
        for variant, count in zip(VARIANTS, counts, strict=True):
            mapping = {symbols[f'L_{code_names(variant, int(v, 16)):08X}'][0]: int(v, 16)
                       for v in ce_promoted.REFERENCE
                       if f'L_{code_names(variant, int(v, 16)):08X}' in symbols}
            translated = dict(tc, va=code_names(variant, tc['va']))
            answer = ce_aot.run(translated, sparse, exe, probe=True)
            ce_compare.validate(tc['name'], ref, answer)
            ce_compare.check_calls(answer['trace'], calls, mapping)
            ce_promoted.verify_writes(tc['name'], answer['trace'])
            if (answer['state'], answer['scratch']) != control or answer['count'] != count:
                raise ValueError(f"{tc['name']} {variant}: linked path differs")
            result.append(dict(case=tc['name'], variant=variant, instructions=count, calls=len(calls)))
    return result


def build(exe, libs, objsets, out, work, *, reverse_link=False):
    image = ce_jit.read_image(exe)
    cases = {tc['name']: tc for tc in ce.cases()}
    cases = [cases[k] for k in CASES]
    roots = sorted({tc['va'] for tc in cases})
    tools = archive.toolchain()
    objects = [namespace(tools, v, work, o, roots) for v, o in zip(VARIANTS, objsets, strict=True)]
    if reverse_link:
        # Vary code layout only. The order of timed calls and calibration
        # stays fixed and the linked program must pass all path checks.
        objects.reverse()
    constants, samples, anchors = set(), [], []
    for tc in cases:
        row, counts, control = read_case(tc, image, libs, constants)
        samples.append(row)
        anchors.append((counts, control))
    if len(constants) > 1024:
        raise ValueError("unexpected constant set")
    sparse = bytearray(len(image))
    patches = []
    for a, b in spans(constants):
        data = image[a-ce.BASE:b-ce.BASE]
        sparse[a-ce.BASE:b-ce.BASE] = data
        patches.append((a, data))
    generated = work / 'ce_fold_inputs.h'
    generated.write_text(ce_local.TRAPS + '\n' +
                         ''.join(f'void L_{code_names(v, va):08X}(CPU *);\n' for v in VARIANTS for va in roots) +
                         f'#define DATA {ce.DATA}u\n#define STACK {STACK}u\n#define ESP {ce.ESP}u\n'
                         f'#define ARENA {ARENA}u\n'
                         f'static const struct patch *constants = {fields(patches)};\n'
                         'static const struct sample cases[] = {\n' + ',\n'.join(samples) + '\n};\n')
    target = work / 'ce-fold-micro'
    subprocess.run([tools / 'aarch64-linux-android29-clang', *archive.compile_flags(work, '2'),
                    '-Wl,--gc-sections,-z,max-page-size=16384', '-fPIE', '-pie',
                    HERE / 'ce_fold_micro.c', *objects, '-o', target], check=True)
    rows = validate_elf(target, cases, image, bytes(sparse), anchors)
    with (out / 'validated.csv').open('x') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    target.rename(out / target.name)
    print(f'{len(rows)} x86/AArch64 path checks, {len(constants)} guest data bytes')
    print(hashlib.sha256((out / target.name).read_bytes()).hexdigest(), out / target.name)


def summarize(files):
    """Keep all 12 rounds including interruptions, against the same CPU."""
    modes = (*VARIANTS, 'empty')
    columns = 'case,round,position,variant,iterations,cpu_start,cpu_end,cpu_ns,wall_ns'
    orders = ('012', '210', '120', '021', '201', '102')
    grouped = {case: [] for case in CASES}
    cores = set()
    if len(set(f.resolve() for f in files)) != len(files):
        raise ValueError('repeated input file')
    for path in files:
        with path.open(newline='') as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames != columns.split(','):
                raise ValueError(f'{path}: wrong header')
            rows = list(reader)
        if len(rows) != len(CASES) * 12 * 4:
            raise ValueError(f'{path}: incomplete sample')
        data = iter(rows)
        for j, case in enumerate(CASES):
            batch = None
            for i in range(12):
                samples = {}
                for pos, k in enumerate(orders[(j + i) % len(orders)] + '3'):
                    row = next(data)
                    mode = modes[int(k)]
                    if (None in row or None in row.values() or row['case'] != case or int(row['round']) != i or
                            int(row['position']) != pos or row['variant'] != mode):
                        raise ValueError(f'{path}: unexpected order at {case}/{i}/{pos}')
                    cores.update((int(row['cpu_start']), int(row['cpu_end'])))
                    n, cpu, wall = (int(row[key]) for key in ('iterations', 'cpu_ns', 'wall_ns'))
                    if (n < 64 or n > 1 << 17 or n & (n-1) or batch not in (None, n)
                            or min(cpu, wall) <= 0):
                        raise ValueError(f'{path}: invalid batch for {case}')
                    batch = n
                    samples[mode] = (cpu / n, wall / n)
                grouped[case].append(samples)
    if len(cores) != 1 or min(cores) < 0:
        raise ValueError(f'expected one CPU, observed {sorted(cores)}')
    for case, pairs in grouped.items():
        row = dict(case=case, cpu=min(cores), rounds=len(pairs))
        for i, key in enumerate(('cpu', 'wall')):
            for mode in modes:
                row[f'{mode}_{key}_ns'] = round(median(p[mode][i] for p in pairs), 3)
            for before, after in (('base', 'ordered'), ('base', 'precise'), ('ordered', 'precise')):
                delta = [100 * (p[after][i] / p[before][i] - 1) for p in pairs]
                row[f'{before}_to_{after}_{key}_pct'] = round(median(delta), 2)
            row[f'precise_faster_than_base_{key}'] = sum(p['precise'][i] < p['base'][i] for p in pairs)
        yield row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--summarize', type=Path, nargs='+', help='analyze complete stdout CSVs')
    paths = ('exe', 'baseline', 'ordered', 'precise', 'out')
    for key in paths:
        parser.add_argument('--' + key, type=Path)
    parser.add_argument('--jobs', type=int, default=4)
    parser.add_argument('--reverse-link', action='store_true', help='reverse object layout to test alignment effects')
    args = parser.parse_args()
    if args.summarize:
        if args.reverse_link or any(getattr(args, k) for k in paths):
            parser.error('specify --summarize without build arguments')
        rows = list(summarize(args.summarize))
        writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
        return
    if not all(getattr(args, k) for k in paths) or args.jobs < 1:
        parser.error('build needs --exe --baseline --ordered --precise --out and positive --jobs')
    out = args.out.resolve()
    if out.is_relative_to(HERE.parents[1]):
        parser.error('choose a new output directory outside the clone')
    out.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(dir=out) as td:
        work = Path(td)
        libs, objects = [], []
        for name in ('baseline', 'ordered', 'precise'):
            chunks = getattr(args, name)
            ce_precise.check_mode(chunks, name)
            lib, _, _ = ce_promoted.build(chunks, work / name, '2', args.jobs, name == 'baseline')
            libs.append(lib)
            objects.append(sorted(lib.parent.glob('gta4_chunk*.o')))
        build(args.exe, libs, objects, out, work, reverse_link=args.reverse_link)


if __name__ == '__main__':
    main()
