"""Check the real Fold8 cache setup with a mock driver load in each new process."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from mesa_probe import DEBUG, NAME, VENDOR, probe, read_driver

HERE = Path(__file__).resolve().parent
JNI = HERE.parents[1] / "android/app/src/main/cpp"
DIR = "MESA_SHADER_CACHE_DIR"
STATS = "MESA_SHADER_CACHE_SHOW_STATS"


def build(tmp, thread):
    headers = {
        "adrenotools/driver.h": """
            #define ADRENOTOOLS_DRIVER_CUSTOM 1
            void *adrenotools_open_libvulkan(int, int, const char *, const char *, const char *,
                                            const char *, const char *, void **);
        """,
        "android/log.h": """
            #include <cstdio>
            #define __android_log_print(level, tag, ...) std::fprintf(stderr, __VA_ARGS__)
        """,
        "sys/system_properties.h": """
            #define PROP_VALUE_MAX 92
            int __system_property_get(const char *, char *);
        """,
    }
    for path, content in headers.items():
        dest = tmp / path
        dest.parent.mkdir()
        dest.write_text(content)
    exe = tmp / "loader"
    export = "-Wl,-export_dynamic" if sys.platform == "darwin" else "-rdynamic"
    sanitizer = "thread" if thread else "address,undefined"
    subprocess.run(["clang++", "-std=c++20", "-Wall", "-Wextra", "-Werror", "-O1", "-pthread",
                    f"-fsanitize={sanitizer}", "-fno-sanitize-recover=all",
                    "-DGTA4_HAVE_ADRENOTOOLS", "-DGTA4_FOLD8_CE", "-I", tmp, "-I", JNI,
                    JNI / "adreno_driver.cpp", HERE / "mesa_loader.cpp", export, "-ldl", "-o", exe],
                   check=True)
    return exe


def check(tmp, driver, thread=False):
    exe = build(tmp, thread)
    cases = [
        # marker, inherited options, disable variable on entry, log policy, permission
        (None, {}, "false", "app-on", 1),
        (None, {NAME: "true"}, "true", "environment", 0),
        (None, {DEBUG: "true"}, None, "debug-property", 0),
        (None, {VENDOR: "false"}, None, "vendor-property", 1),
        (None, {NAME: "0", DEBUG: "true"}, "0", "environment", 1),
        ("on", {DEBUG: "true", VENDOR: "false"}, None, "debug-property", 0),
        ("on", {STATS: "0"}, "false", "app-on", 1),
        ("off", {NAME: "false"}, "true", "control-off", 0),
        ("driver", {}, None, "driver-default", 0),
        ("on\0off", {}, None, "driver-default", 0),
        ("on" * 10, {}, None, "driver-default", 0),
        ("blocked", {}, "true", "unavailable-off", 0),
    ]
    clean = {k: v for k, v in os.environ.items() if not k.startswith(("MESA_", "DXVK_", "TU_", "FOLD8_"))
             and k not in (DEBUG, VENDOR)}
    for number, (marker, env, disable, source, permission) in enumerate(cases):
        root = tmp / str(number)
        files = root / "files"
        files.mkdir(parents=True)
        (root / "libvulkan_freedreno.so").touch()
        if marker == "blocked":
            (files / "mesa_shader_cache").symlink_to(tmp)
            mode = "default"
        elif marker is not None:
            (files / "fold-mesa").write_text(marker + "\n")
            mode = marker if marker in ("on", "off", "driver") else "invalid"
        else:
            mode = "default"
        isolated = mode in ("on", "off", "driver")
        suffix = "_" + mode if isolated else ""
        cache = "mesa_shader_cache" + suffix
        for _ in range(2):
            run = subprocess.run([exe], cwd=root, env=clean | env, text=True,
                                 capture_output=True, timeout=10)
            options = dict(line.split("=", 1) for line in run.stdout.splitlines())
            expected = {"DXVK_SHADER_CACHE_PATH": "files/dxvk_shader_cache"}
            if disable is not None:
                expected[NAME] = disable
            if isolated:
                expected[STATS] = env.get(STATS, "true")
            if marker != "blocked":
                expected[DIR] = "files/" + cache
                if not (files / cache).is_dir():
                    raise ValueError(f"{number}: missing cache directory")
            if (run.returncode or options != expected or
                    run.stderr != f"Mesa disk cache mode={mode} policy={source}"):
                raise ValueError(f"{number}: {run!r}")
            if driver:
                allowed, _ = probe(driver, env | options)
                if allowed != permission:
                    raise ValueError(f"{number}: expected permission {permission}, got {allowed}")
    gpu = tmp / "gpu"
    files = gpu / "files"
    files.mkdir(parents=True)
    (gpu / "libvulkan_freedreno.so").touch()
    for mode in ("bandwidth", "profiled", "profiled_imm", "prefer_gmem", "prefer_sysmem",
                 "bad", "prefer_gmem\0", "bandwidth\nextra", "blocked", "a" * 40):
        marker = files / "fold-autotune"
        if mode == "blocked":
            marker.symlink_to(files / "fold-gpu-trace")
        else:
            marker.write_text(mode+"\n")
        for action in ("startup", "passes", "capture", "both", "use", "invalid"):
            (files / "fold-gpu-trace").write_text(action+"\n")
            run = subprocess.run([exe], cwd=gpu, env=clean, text=True, capture_output=True,
                                 timeout=10, check=True)
            actual = dict(line.split("=", 1) for line in run.stdout.splitlines())
            expected = {"DXVK_SHADER_CACHE_PATH": "files/dxvk_shader_cache",
                        DIR: "files/mesa_shader_cache", NAME: "false"}
            if mode in ("bandwidth", "profiled", "profiled_imm", "prefer_gmem", "prefer_sysmem"):
                expected["TU_AUTOTUNE_ALGO"] = mode
            if action in ("startup", "passes", "capture", "both"):
                expected.update(TU_DEBUG="startup", MESA_LOG_LEVEL="debug", FOLD8_PASS_STATS="1")
            if action in ("passes", "both"):
                expected.update(MESA_GPU_TRACES="print", TU_GPU_TRACEPOINT="-all,render_pass",
                                MESA_GPU_TRACEFILE="files/fold-pass-traces/gpu-%p-%i.log")
            if action in ("capture", "both"):
                expected["FOLD8_SHADER_CAPTURE"] = "files/fold-shader-capture"
            if action == "use":
                expected["FOLD8_SHADER_USE"] = "1"
            if actual != expected:
                raise ValueError(f"{mode!r} {action}: {actual}")
        marker.unlink()
    print(f"PASS: Mesa loader, {len(cases)} policies x 2 starts + 60 GPU cases, ARM64 decision={bool(driver)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--driver", type=Path, help="also check the pinned A8xx .so with Unicorn")
    parser.add_argument("--thread", action="store_true", help="check concurrent loads with ThreadSanitizer")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="fold8-mesa-") as work:
        check(Path(work), read_driver(args.driver) if args.driver else None, args.thread)
