"""Prepare the Builder's Python runtime on the packaging host, outside the checkout."""
import argparse
import hashlib
import io
from pathlib import Path, PurePosixPath
import platform
import shutil
import subprocess
import tarfile
import tempfile
from urllib.request import urlopen
import zipfile


# SHA-256 values from the Astral release assets and the two PyPI releases.
PYTHON = "https://github.com/astral-sh/python-build-standalone/releases/download/20261026/"
PYPI = "https://files.pythonhosted.org/packages/"
RUNTIMES = {
    "mac": ("aarch64-apple-darwin", "95eb8c87d16af37c54e9765e31d8c56c0d8ffa9968ea0f704f73a9b83f84e9f9"),
    "windows": ("x86_64-pc-windows-msvc", "c1876a9795d3a94ee49a1499a69cd91e26ca3e2829593f93fa6e4db90d05402b"),
}
PEFILE = (PYPI + "54/16/12b82f791c7f50ddec566873d5bdd245baa1491bac11d15ffb98aecc8f8b/"
          "pefile-2024.8.26-py3-none-any.whl",
          "76f8b485dcd3b1bb8166f1128d395fa3d87af26360c2358fb75b80019b957c6f")
CAPSTONE = {
    "mac": (PYPI + "8f/43/29cd1dbdb2b55bf339bca36444809503b8311dcc04898726a7e35b47ac86/"
            "capstone-5.0.7-py3-none-macosx_11_0_arm64.whl",
            "acb89f5bf6f625745a104a3a44819d3acea173228055c1eadc60d2282ae490bb"),
    "windows": (PYPI + "70/39/2138d890a8e827636b9de9924fbc8527fe83e38b6d26605b30ac55e30ebe/"
                "capstone-5.0.7-py3-none-win_amd64.whl",
                "4ab8bcb7da8f221ff45926ca168ca33e76f7237d06fbf3c10780002faa2670e1"),
}


def download(url, digest):
    print("Downloading", url.rsplit("/", 1)[1], flush=True)
    with urlopen(url, timeout=90) as response:
        data = response.read(32 << 20)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected SHA-256 for {url}")
    return io.BytesIO(data)


def unpack(runtime, target):
    # Regular files only. Copy the real macOS executable as python3 so the
    # finished application still works with ZIP extractors that drop symlinks.
    with tarfile.open(fileobj=runtime, mode="r:gz") as archive:
        for member in archive:
            if not member.isfile():
                continue
            name = PurePosixPath(member.name).relative_to("python")
            if ".." in name.parts or "\\" in str(name) or ":" in str(name):
                raise ValueError(f"Invalid runtime path {name}")
            if name == PurePosixPath("bin/python3.14"):
                name = PurePosixPath("bin/python3")
            elif name.parts[0] in ("bin", "include", "libs", "Scripts", "share"):
                continue
            if set(name.parts) & {"site-packages", "ensurepip", "pkgconfig", "__pycache__"}:
                continue
            path = target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(member) as src, path.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            path.chmod(0o755 if member.mode & 0o111 else 0o644)


def check(root, host, packages):
    if host == "mac":
        executable = root / "bin/python3"
        required = ("lib/tcl9.0/init.tcl", "lib/tk9.0/tk.tcl",
                    "lib/python3.14/lib-dynload/_tkinter.cpython-314-darwin.so")
        library = "libcapstone.dylib"
        native = platform.system() == "Darwin" and platform.machine() == "arm64"
    else:
        executable = root / "python.exe"
        required = ("pythonw.exe", "python314.dll", "DLLs/_tkinter.pyd")
        library = "capstone.dll"
        native = platform.system() == "Windows"
        # Tcl/Tk 9 on Windows embeds its startup scripts in the DLLs.
        for dll, script in (("tcl90", "tcl_library/init.tcl"), ("tcl9tk90", "tk_library/tk.tcl")):
            with zipfile.ZipFile(root / "DLLs" / (dll + ".dll")) as archive:
                archive.getinfo(script)
    paths = [executable, packages / "pefile.py", packages / "capstone/lib" / library]
    for path in [*paths, *(root / name for name in required)]:
        if not path.is_file():
            raise ValueError(f"Missing runtime file {path.name}")
    if native:
        subprocess.run([executable, "-I", "-B", "-X", "utf8", "-c",
                        "import tkinter, pefile, capstone.x86; tkinter.Tcl(); "
                        "assert (pefile.__version__, capstone.__version__) == ('2024.8.26', '5.0.7')"],
                       check=True)


def prepare(destination, host):
    if not destination.is_absolute() or destination.exists() or destination.is_symlink():
        raise ValueError("Choose a new absolute destination")
    if destination.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Keep the runtime outside the checkout")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        root = Path(temp) / "python"
        triple, digest = RUNTIMES[host]
        url = PYTHON + f"cpython-3.14.10%2B20261026-{triple}-install_only_stripped.tar.gz"
        unpack(download(url, digest), root)
        packages = root / ("lib/python3.14" if host == "mac" else "Lib") / "site-packages"
        for wheel in (PEFILE, CAPSTONE[host]):
            # Both pinned wheels install entirely at site-packages, including licenses.
            with zipfile.ZipFile(download(*wheel)) as archive:
                archive.extractall(packages)
        check(root, host, packages)
        root.rename(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("host", choices=RUNTIMES)
    args = parser.parse_args()
    prepare(args.destination, args.host)
    print("Ready", args.destination)
