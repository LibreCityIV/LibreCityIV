"""Refresh the license text included with the offline desktop and Android UI."""
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[1]
goroot = Path(subprocess.check_output(["go", "env", "GOROOT"], text=True).strip())
text = ["Go · " + subprocess.check_output(["go", "env", "GOVERSION"], text=True).strip(),
        (goroot / "LICENSE").read_text()]
rows = subprocess.check_output(["go", "list", "-deps", "-f",
    "{{with .Module}}{{.Path}} {{.Version}} {{.Dir}}{{end}}", "."], cwd=root, text=True)
for row in sorted(set(rows.splitlines())):
    if not row or row.startswith("github.com/LibreCityIV/"):
        continue
    name, version, directory = row.split(" ", 2)
    texts = sorted(p for p in Path(directory).glob("LICENSE*") if p.is_file())
    if not texts:
        raise ValueError(name)
    text.append(name + " · " + version)
    text.extend(p.read_text() for p in texts)
content = "\n\n".join(s.strip() for s in text)
(root / "docs/dependencies.txt").write_text("\n".join(line.rstrip() for line in content.splitlines()) + "\n")
