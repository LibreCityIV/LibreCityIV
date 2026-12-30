"""Cross-build the native Windows launcher using the release host's NDK."""
from pathlib import Path
import subprocess
import tempfile


def windows(ndk: Path, dest: Path):
    tools = ndk / "toolchains/llvm/prebuilt/darwin-x86_64/bin"
    source = Path(__file__).with_suffix(".c")
    imports = {
        "kernel32": ("GetModuleFileNameW", "GetFileAttributesW", "SetEnvironmentVariableW",
                     "GetLastError", "CreateProcessW", "WaitForSingleObject", "GetExitCodeProcess",
                     "CloseHandle", "ExitProcess"),
        "user32": ("MessageBoxW",),
    }
    with tempfile.TemporaryDirectory() as work:
        obj = Path(work) / "launcher.obj"
        subprocess.run([tools / "clang", "--target=x86_64-pc-windows-msvc", "-ffreestanding",
                        "-Oz", "-Wall", "-Wextra", "-Werror", "-c", source, "-o", obj], check=True)
        libs = []
        for dll, names in imports.items():
            definition = Path(work) / (dll + ".def")
            definition.write_text(f"LIBRARY {dll}.dll\nEXPORTS\n" + "\n".join(names) + "\n", "ascii")
            lib = definition.with_suffix(".lib")
            subprocess.run([tools / "llvm-dlltool", "-m", "i386:x86-64", "-d", definition,
                            "-l", lib], check=True)
            libs.append(lib)
        target = dest / "LibreCity IV Builder.exe"
        subprocess.run([tools / "lld-link", "/entry:start", "/subsystem:windows", "/nodefaultlib",
                        "/machine:x64", "/timestamp:0", f"/out:{target}", obj, *libs], check=True)
