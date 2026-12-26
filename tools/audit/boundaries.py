"""Report local runtime includes and imports in the flat Fold8 checks directory.

This is a source inventory, independent of the compiler, build flags and Git.
It neither imports the modules under review nor follows the linker symbol graph.
"""
import argparse
import ast
from collections import defaultdict
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[2]
INCLUDE = re.compile(r'^[ \t]*#[ \t]*include[ \t]*(?:"([^"\n]+)"|<([^>\n]+)>)', re.M)
CE = re.compile(r"^[ \t]*#[ \t]*(?:if|ifdef|ifndef|elif)\b.*\bGTA4_FOLD8_CE\b", re.M)


def cycles(edges):
    """Non-trivial strongly connected components of these small source graphs."""
    graph = defaultdict(set)
    for a, b in edges:
        graph[a].add(b)

    def reachable(start):
        seen = set()
        pending = [start]
        while pending:
            node = pending.pop()
            if node not in seen:
                seen.add(node)
                pending.extend(graph.get(node, ()))
        return seen

    reach = {a: reachable(a) for a in graph}
    groups = {tuple(sorted(b for b in targets if a in reach.get(b, ())))
              for a, targets in reach.items()}
    return sorted(group for group in groups if len(group) > 1)


def runtime(root):
    sources = {p.relative_to(root) for p in root.rglob("*") if p.is_file()
               and p.suffix in {".c", ".cc", ".cpp", ".h", ".hpp"}}
    headers = defaultdict(list)
    for path in sources:
        if path.suffix in {".h", ".hpp"}:
            headers[path.name].append(path)
    guards = {}
    includes = []
    for path in sorted(sources):
        text = (root / path).read_text(encoding="utf-8")
        if count := len(CE.findall(text)):
            guards[path] = count
        for quoted, angled in INCLUDE.findall(text):
            if quoted:
                target = (root / path.parent / quoted).resolve()
                if target.is_relative_to(root) and target.relative_to(root) in sources:
                    includes.append((path, target.relative_to(root)))
                    continue
            # CMake exposes sibling directories through -I. Only infer a
            # destination when a bare header name has one local candidate.
            matches = headers.get(quoted or angled, ())
            if len(matches) == 1:
                includes.append((path, matches[0]))
    return guards, includes


def layers(includes):
    return {(a.parts[0], b.parts[0]) for a, b in includes if a.parts[0] != b.parts[0]}


def imports(folder):
    files = {p.stem: p for p in folder.glob("*.py")}
    direct, all_edges = set(), set()
    for name, path in files.items():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [item.name for item in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level:
                names = [node.module]
            else:
                continue
            for target in names:
                module = target.partition(".")[0]
                if module in files:
                    all_edges.add((name, module))
                    if node in tree.body:
                        direct.add((name, module))
    return len(files), direct, all_edges


def report(label, edges):
    groups = cycles(edges)
    names = "; ".join(", ".join(group) for group in groups) or "none"
    print(f"{label}: {len(edges)} edges; cyclic groups: {names}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ROOT, help="Source tree or export")
    parser.add_argument("--check-core", action="store_true",
                        help="Fail on any cross-directory runtime include from core")
    args = parser.parse_args()
    root = args.root.resolve()
    if not (root / "runtime/core/dispatch.c").is_file():
        parser.error("Missing runtime/core/dispatch.c")
    guards, includes = runtime(root / "runtime")
    print(f"runtime: {sum(guards.values())} CE conditionals in {len(guards)} files")
    report("runtime", layers(includes))
    violations = []
    for source, target in includes:
        if source.parts[0] == "core" and target.parts[0] != "core":
            print(f"  {source} -> {target}")
            violations.append(source)
    count, direct, all_edges = imports(root / "fold8/checks")
    if count:
        report(f"checks ({count} modules), module body", direct)
        report("checks, all scopes", all_edges)
    if args.check_core and violations:
        raise SystemExit("Unexpected runtime dependencies from core (see includes above)")


if __name__ == "__main__":
    main()
