"""Private, offline build from a checked release kit. The game folder stays read-only."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import zipfile

import inputs
import mods

WINDOWS = sys.platform == "win32"
SUFFIX = ".exe" if WINDOWS else ""
PACKAGE = "org.librecityiv.android"
LIB = "libgta4recomp.so"
NAME = "LibreCityIV.apk"
ALIAS = "librecity"
TARGET = "--target=aarch64-none-linux-android29"
UNITS = [f"gta4_chunk_{n:03}.c" for n in range(256)] + ["gta4_lifted_table.c"]
RUNTIME = Path(__file__).resolve().parents[1]


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def require(value, message):
    if not value:
        raise ValueError(message)


def forwarded(path):
    """Also reject junctions on Windows, where is_symlink alone is insufficient."""
    return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())


def data_home():
    if sys.platform.startswith("linux"):
        data = Path(os.environ.get("XDG_DATA_HOME", ""))
        if not data.is_absolute():
            data = Path.home() / ".local/share"
        return data / "librecity-iv-builder"
    home = Path(os.environ["LOCALAPPDATA"]) if WINDOWS else Path.home() / "Library/Application Support"
    return home / "LibreCity IV Builder"


@contextmanager
def lock(folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (folder / "builder.lock").open("a+b") as handle:
        try:
            if WINDOWS:
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("Another build is running.") from exc
        yield


def inventory(folder, kit):
    """Only the PC executable feeds the translator. External data stays on the device."""
    exe = inputs.locate(folder)
    checks = str(kit / "source/fold8/checks")
    if checks not in sys.path:
        sys.path.insert(0, checks)
    import ce
    require(ce.check_exe(exe)["ok"], "Unsupported GTAIV.exe. Use PC Complete Edition 1.2.0.59.")
    return exe


def validate_kit(kit, expected, stop):
    manifest = kit / "kit.json"
    require(digest(manifest) == expected, "Wrong Builder kit.")
    info = json.loads(manifest.read_bytes())
    require(info["schema"] == 1 and info["app"] == PACKAGE and info["version"] > 0,
            "Unsupported Builder kit.")
    for name, value in info["files"].items():
        stop()
        path = kit / name
        require(path.resolve().is_relative_to(kit.resolve()) and not forwarded(path)
                and digest(path) == value, f"Corrupt kit file: {name}")
    return info


def check_functions(text, spec):
    names = sorted(re.findall(r"^L_([0-9A-F]{8})$", text, re.M))
    actual = hashlib.sha256("\n".join(names).encode()).hexdigest()
    require(len(names) == spec["dispatch_count"] and actual == spec["dispatch_sha256"],
            "Incomplete ARM64 dispatch table.")


class Build:
    def __init__(self, base, home, report, cancel, selected=()):
        self.mods = mods.select(selected)
        self.base, self.home, self.report, self.cancel = base, home, report, cancel
        self.kit, self.bin = base / "kit", base / "ndk/bin"
        self.output = home / NAME
        self.spec = json.loads((self.kit / "source/fold8/ce.json").read_bytes())
        self.java = base / "java/bin"
        self.bt = base / "android"
        self.env = {k: v for k, v in os.environ.items() if k.upper() in {
            "HOME", "USERPROFILE", "TEMP", "TMP", "TMPDIR", "SYSTEMROOT", "WINDIR",
            "LOCALAPPDATA", "APPDATA", "SYSTEMDRIVE", "COMSPEC", "NUMBER_OF_PROCESSORS"}}
        # Many Linux systems do not generate en_US. Java 17 needs a UTF-8 locale for paths.
        locale = "C.UTF-8" if sys.platform.startswith("linux") else "en_US.UTF-8"
        self.env.update(LANG=locale, LC_ALL=locale,
                        PATH=os.pathsep.join(map(str, [self.bin, self.java, self.bt,
                            Path(os.environ["SystemRoot"]) / "System32" if WINDOWS else "/usr/bin"])))
        self.log = home / "build.log"
        self.log_lock = threading.Lock()
        self.abort = threading.Event()

    def stop(self):
        if self.cancel.is_set() or self.abort.is_set():
            raise InterruptedError("Cancelled.")

    def run(self, tool, *args, secret=None, progress=None):
        self.stop()
        env = self.env if secret is None else dict(self.env, LC_KEY=secret)
        cmd = [tool, *args]
        with tempfile.TemporaryFile(dir=self.work) as out:
            with subprocess.Popen(cmd, cwd=self.work, env=env, stdin=subprocess.DEVNULL,
                                  stdout=out, stderr=subprocess.STDOUT,
                                  creationflags=subprocess.CREATE_NO_WINDOW if WINDOWS else 0) as proc:
                try:
                    while proc.poll() is None:
                        self.stop()
                        if progress is not None:
                            progress()
                        try:
                            proc.wait(timeout=.25)
                        except subprocess.TimeoutExpired:
                            continue
                except BaseException:
                    if proc.poll() is None:
                        proc.kill()
                    proc.wait()
                    raise
            out.seek(0)
            result = out.read().decode("utf-8", "replace").replace("\r\n", "\n")
        if proc.returncode:
            with self.log_lock, self.log.open("a", encoding="utf-8") as log:
                log.write(f"{Path(tool).name} ({proc.returncode})\n{result[-8000:]}\n")
            raise RuntimeError(f"{Path(tool).name} failed. See {self.log}")
        return result

    def generate(self, exe):
        self.report("analyze")
        py = self.base / ("python/python.exe" if WINDOWS else "python/bin/python3")
        worker = [py, "-I", "-B", "-X", "utf8", self.base / "app/worker.py", self.kit]
        cfg, lift = self.work / "cfg", self.work / "lift"
        self.run(*worker, "ce_cfg", exe, cfg)
        self.report("prepare")
        count = 0

        def emitted():
            nonlocal count
            previous = count
            # The worker emits chunks in order. Never scan the full folder on a timer.
            while count < len(UNITS) and (lift / "chunks" / UNITS[count]).is_file():
                count += 1
            if count != previous:
                self.report("prepare", count, len(UNITS))
        self.run(*worker, "lift", "--pe", exe, "--cfg", cfg, "--out", lift,
                 "--pcrecomp", self.kit / "pcrecomp", "--promote-registers", "precise-ordered", progress=emitted)
        require((lift / "complete").read_text().strip() == self.spec["sha256"], "Incomplete translation.")
        return lift / "chunks"

    def compile(self, src):
        self.report("compile", 0, len(UNITS))
        clang = self.bin / ("clang" + SUFFIX)
        flags = [TARGET, "-O2", "-std=c11", "-DGTA4_FOLD8_CE=1", "-fPIC", "-fvisibility=hidden",
                 "-ffunction-sections", "-fdata-sections", "-fno-omit-frame-pointer",
                 "-I", self.kit / "source/runtime/core", "-I", src,
                 "-Wno-unused-label", "-Wno-unused-variable", "-Wno-parentheses-equality"]
        objects = [name[:-2] + ".o" for name in UNITS]
        jobs = max(1, min(6, (os.cpu_count() or 2) - 1))
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            tasks = [pool.submit(self.run, clang, *flags, "-c", src / name, "-o", obj)
                     for name, obj in zip(UNITS, objects)]
            try:
                for n, task in enumerate(as_completed(tasks), 1):
                    task.result()
                    self.report("compile", n, len(tasks))
            except BaseException:
                self.abort.set()
                for task in tasks:
                    task.cancel()
                raise
        archive = self.work / "private.a"
        # Short relative member names keep this under Windows' command-line limit.
        self.run(self.bin / ("llvm-ar" + SUFFIX), "rcsD", archive, *objects)
        return archive

    def link(self, archive, info):
        self.report("link")
        nm = self.bin / ("llvm-nm" + SUFFIX)
        symbols = self.run(nm, "-g", "-j", "--defined-only", archive)
        check_functions(symbols, self.spec)
        require({"g_gta4_lifted_count", "g_gta4_lifted_funcs"} <= set(symbols.splitlines()),
                "Missing ARM64 function table.")
        source = self.work / "linked.so"
        args = [{"{archive}": archive, "{output}": source}.get(arg, self.kit / arg if
                arg.startswith("link/") else arg) for arg in info["link"]]
        self.run(self.bin / ("clang" + SUFFIX), "--driver-mode=g++", TARGET, *args)
        linked = self.run(nm, "-j", "--defined-only", source)
        check_functions(linked, self.spec)
        require(set(re.findall(r"^__wrap_L_(\w+)$", linked, re.M)) ==
                {"01366080", "0144F670", "015B5D20", "015DDBC0"}, "Unexpected diagnostic hooks.")
        require("APerformanceHint_" not in self.run(nm, "-j", "-D", "--undefined-only", source),
                "Unsupported Android import.")
        lib = self.work / LIB
        self.run(self.bin / ("llvm-strip" + SUFFIX), "--strip-unneeded", "-o", lib, source)
        elf = self.run(self.bin / ("llvm-readelf" + SUFFIX), "-hlW", lib)
        align = [int(l.split()[-1], 16) for l in elf.splitlines() if l.strip().startswith("LOAD ")]
        require("AArch64" in elf and align and min(align) >= 16384, "Invalid Android library.")
        return lib

    def relative(self, path):
        # JDK 17 tools on Windows decode argv using the local code page.
        # Always pass ASCII paths relative to the private working directory.
        return os.path.relpath(path, self.work)

    def signing_key(self):
        # Keep the identity outside all disposable build directories and never on argv.
        identity = self.home / "identity"
        keytool = self.java / ("keytool" + SUFFIX)
        if not identity.exists():
            require(not self.output.exists() and not (self.home / "last.json").exists(),
                    "Restore the original signing identity before updating.")
            stage = self.work / "identity"
            stage.mkdir(mode=0o700)
            password = secrets.token_hex(32)
            (stage / "secret").write_text(password, encoding="ascii")
            self.run(keytool, "-genkeypair", "-storetype", "PKCS12", "-keystore", self.relative(stage / "signing.p12"),
                     "-storepass:env", "LC_KEY", "-alias", ALIAS, "-keyalg", "RSA", "-keysize", "3072",
                     "-validity", "10000", "-dname", "CN=LibreCity IV", secret=password)
            stage.rename(identity)
        key = identity / "signing.p12"
        require(key.is_file() and (identity / "secret").is_file(), "Restore the original signing identity.")
        password = (identity / "secret").read_text(encoding="ascii")
        cert = self.work / "cert.der"
        self.run(keytool, "-exportcert", "-keystore", self.relative(key), "-storepass:env", "LC_KEY",
                 "-alias", ALIAS, "-file", self.relative(cert), secret=password)
        return key, password, digest(cert)

    def signer(self, *args, **kwargs):
        if not (self.work / "apksigner.jar").is_file():
            shutil.copyfile(self.bt / "lib/apksigner.jar", self.work / "apksigner.jar")
        return self.run(self.java / ("java" + SUFFIX), "-Duser.language=en", "-Duser.country=US",
                        "-jar", "apksigner.jar", *args, **kwargs)

    def sign(self, lib, info, key, password):
        unsigned, signed = self.work / "base.apk", self.work / NAME
        shutil.copyfile(self.kit / "base.apk", unsigned)
        with mods.apk_writer(unsigned) as z:
            payload = {"classes.dex": self.kit / "classes.dex", "lib/arm64-v8a/" + LIB: lib}
            for rel in info["files"]:
                if rel.startswith("libs/"):
                    payload["lib/arm64-v8a/" + Path(rel).name] = self.kit / rel
            for name, path in payload.items():
                self.stop()
                entry = zipfile.ZipInfo(name)
                entry.compress_type = zipfile.ZIP_DEFLATED
                with path.open("rb") as src, z.open(entry, "w") as dst:
                    shutil.copyfileobj(src, dst, 1024 * 1024)
            mods.append(z, self.base / "mods", self.mods, self.report, self.stop,
                        cache=self.home / "mod-cache")
        self.report("sign")
        self.signer("sign", "--ks", self.relative(key), "--ks-key-alias", ALIAS, "--ks-pass", "env:LC_KEY",
                    "--v4-signing-enabled", "false", "--out", self.relative(signed), self.relative(unsigned), secret=password)
        return signed

    def verify_signature(self, apk, cert):
        result = self.signer("verify", "--verbose", "--print-certs", self.relative(apk))
        signers = re.findall(r"^Signer #\d+ certificate SHA-256 digest: ([0-9a-f]{64})$", result, re.M)
        require(signers == [cert], "Unexpected APK signing certificate.")

    def verify(self, apk, info, cert, native):
        self.report("verify")
        self.verify_signature(apk, cert)
        self.run(self.bt / ("zipalign" + SUFFIX), "-c", "4", self.relative(apk))
        badge = self.run(self.bt / ("aapt2" + SUFFIX), "dump", "badging", self.relative(apk))
        require(f"package: name='{PACKAGE}' versionCode='{info['version']}'" in badge and
                "launchable-activity: name='com.gta4recomp.MainActivity'" in badge and
                "testOnly=" not in badge and "application-debuggable" not in badge and
                set(re.findall(r"uses-permission[^:]*: name='([^']+)'", badge)) == {"android.permission.VIBRATE"},
                "Invalid Android release manifest.")
        expected = {"lib/arm64-v8a/" + Path(k).name: v for k, v in info["files"].items() if k.startswith("libs/")}
        expected.update({"lib/arm64-v8a/" + LIB: native, "classes.dex": info["files"]["classes.dex"]})
        expected.update(mods.expected(self.mods))
        with zipfile.ZipFile(self.kit / "base.apk") as base, zipfile.ZipFile(apk) as z:
            require(z.getinfo("resources.arsc").compress_type == zipfile.ZIP_STORED,
                    "Compressed Android resource table.")
            names = z.namelist()
            require(len(names) == len(set(names)) and
                    {n for n in names if not n.startswith("META-INF/")} == set(base.namelist()) | set(expected),
                    "Unexpected APK contents.")
            for name in base.namelist():
                require(base.read(name) == z.read(name), f"Incorrect resource: {name}")
            for name, value in expected.items():
                self.stop()
                if name.startswith(mods.PREFIX):
                    require(z.getinfo(name).compress_type == zipfile.ZIP_STORED, "Compressed mod payload.")
                with z.open(name) as stream:
                    require(hashlib.file_digest(stream, "sha256").hexdigest() == value, f"Corrupt APK file: {name}")

    def execute(self, folder):
        self.stop()
        self.report("check")
        require(not self.home.resolve().is_relative_to(folder.resolve()), "Choose a separate game folder.")
        with lock(self.home), tempfile.TemporaryDirectory(dir=self.home, prefix="build-") as work:
            self.work = Path(work)
            require(not self.log.is_symlink() and not (self.home / "identity").is_symlink(),
                    "Redirected Builder data directory.")
            self.log.write_text("", encoding="utf-8")
            kit_id = (self.base / "app/kit.sha256").read_text().strip()
            info = validate_kit(self.kit, kit_id, self.stop)
            exe = inventory(folder, self.kit)
            relative = exe.relative_to(folder.resolve())
            if exe.name != "GTAIV.exe" or any(part.lower() in inputs.BACKUPS for part in relative.parts[:-1]):
                self.report("backup", str(relative))
            self.stop()
            state = self.home / "last.json"
            last = json.loads(state.read_bytes()) if state.exists() else {}
            self.report("prepare")
            key, password, cert = self.signing_key()
            require(last.get("certificate", cert) == cert, "Restore the original signing identity.")
            require(last.get("version", 0) <= info["version"], "Use a newer Builder.")
            profile = mods.expected(self.mods).get(mods.INDEX)
            reuse = (last.get("kit") == kit_id and last.get("exe") == self.spec["sha256"]
                     and self.output.is_file() and digest(self.output) == last["apk"])
            if reuse and last.get("mods") == profile:
                self.verify(self.output, info, cert, last["native"])
                self.stop()
                require(digest(exe) == self.spec["sha256"], "GTAIV.exe changed during the build.")
                return self.output

            space = (1024**3 if reuse else 3 * 1024**3) + 2 * sum(a.size for a in self.mods)
            require(shutil.disk_usage(self.home).free >= space, f"Free {(space + 10**9 - 1) // 10**9} GB for the build.")
            if reuse:
                # A data-only change never feeds the translator. Reuse the signed binary
                # only after checking the exact last output, signer, kit and EXE.
                self.verify_signature(self.output, cert)
                lib = self.work / LIB
                with zipfile.ZipFile(self.output) as z:
                    with z.open("lib/arm64-v8a/" + LIB) as src, lib.open("wb") as dst:
                        shutil.copyfileobj(src, dst, 1024 * 1024)
                require(digest(lib) == last["native"], "Unexpected previous Android library.")
            else:
                lib = self.link(self.compile(self.generate(exe)), info)
            self.stop()
            signed = self.sign(lib, info, key, password)
            native = digest(lib)
            self.verify(signed, info, cert, native)
            require(digest(exe) == self.spec["sha256"], "GTAIV.exe changed during the build.")
            verified = dict(kit=kit_id, version=info["version"], apk=digest(signed), certificate=cert,
                            exe=self.spec["sha256"], native=native, mods=profile)
            meta = self.work / "last.json"
            meta.write_text(json.dumps(verified, sort_keys=True) + "\n")
            self.stop()
            signed.replace(self.output)
            meta.replace(state)
            return self.output
