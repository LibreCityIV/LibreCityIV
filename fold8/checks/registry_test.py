"""Standalone dispatch and registration. Run with --thread for a separate TSan pass."""
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

import android

HERE = Path(__file__).resolve().parent
RUNTIME = HERE.parents[1] / "runtime"
CORE = RUNTIME / "core"
FLAGS = ["-DGTA4_FOLD8_CE=1", "-DGTA4_ENABLE_DXVK_NATIVE=1", '-DGTA4_FOLD8_PGO_ID="probe"',
         "-fvisibility=hidden", "-I", CORE, "-I", RUNTIME]
SANITIZE = ["-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
if __name__ == "__main__" and "--thread" in sys.argv:
    sys.argv.remove("--thread")
    SANITIZE = ["-fsanitize=thread", "-g"]
CC = ["clang", "-std=c11", "-O1", *FLAGS, *SANITIZE]


@unittest.skipUnless(shutil.which("clang") and shutil.which("nm"), "requires host clang and nm")
class RegistryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.work = Path(temp.name)
        cls.core = []
        for name in ("mem", "tls_seh", "pe_loader", "dispatch"):
            obj = cls.work / f"{name}.o"
            flags = ["-Dcalloc=probe_calloc"] if name == "dispatch" else []
            subprocess.run([*CC, *flags, "-MMD", "-c", CORE / f"{name}.c", "-o", obj], check=True)
            cls.core.append(obj)
        cls.dispatch = cls.work / "dispatch"
        cls.link_core = [*CC, "-pthread", HERE / "dispatch_probe.c", *cls.core, "-lm"]
        subprocess.run([*cls.link_core, HERE / "android/table.c", "-o", cls.dispatch], check=True)

    def probe(self, *cmd, status=0):
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, status, result.stderr)
        return result.stderr

    def test_core_dependencies(self):
        defined, used = set(), set()
        # Apple Clang 21 emits the selected SDK's settings even for an
        # empty translation unit under -MMD. Still check every header.
        settings = None
        if sys.platform == "darwin" and shutil.which("xcrun"):
            sdk = subprocess.check_output(["xcrun", "--show-sdk-path"], text=True).strip()
            settings = (Path(sdk) / "SDKSettings.json").resolve()
        for obj in self.core:
            rule = obj.with_suffix(".d").read_text().replace("\\\n", " ")
            for dep in shlex.split(rule.split(":", 1)[1]):
                path = Path(dep).resolve()
                self.assertTrue(path == settings or path.is_relative_to(CORE), dep)
            for line in subprocess.check_output(["nm", "-g", obj], text=True).splitlines():
                kind, symbol = line.split()[-2:]
                if sys.platform == "darwin":
                    symbol = symbol.removeprefix("_")
                if symbol.startswith(("gta4_", "g_gta4_", "__llvm_profile_")):
                    (used if kind in ("U", "w") else defined).add(symbol)
        self.assertEqual(used - defined, {"g_gta4_lifted_funcs", "g_gta4_lifted_count"})
        self.assertFalse(any(name.startswith(("gta4_register_all_", "gta4_pgo_", "gta4_crt_"))
                             for name in defined))

    def test_saturation_and_misses(self):
        self.assertIn("lookup table full", self.probe(self.dispatch))
        for mode in ("direct", "ic", "zero"):
            with self.subTest(mode=mode):
                self.assertIn("Unknown dispatch target VA", self.probe(self.dispatch, mode, status=1))

    def test_parallel_registration(self):
        self.probe(self.dispatch, "parallel")

    def test_rejected_lifted_tables(self):
        for count, entries in [(1, "{0, f}"), (1, "{1, 0}"), (2, "{1, f}, {1, f}"),
                               (0x2AAAAAAB, "{0}"), (0xFFFFFFFF, "{0}")]:
            with self.subTest(count=count, entries=entries):
                table = f"""#include "dispatch.h"
static void f(CPU *cpu) {{ ++cpu->eax; }}
const gta4_func_entry_t g_gta4_lifted_funcs[] = {{{entries}}};
const uint32_t g_gta4_lifted_count = {count}u;
"""
                exe = self.work / "invalid"
                subprocess.run([*self.link_core, "-x", "c", "-", "-o", exe],
                               input=table, text=True, check=True)
                self.assertIn("too large" if count > 2 else "invalid or duplicate", self.probe(exe))

    @unittest.skipUnless(shutil.which("clang++"), "native overrides require clang++")
    def test_registration_and_wiring(self):
        native = RUNTIME / "native_overrides"
        composition = RUNTIME / "composition"
        objects = []
        for src in (native / "rage_hash_math.cpp", native / "rage_hotspots_neon.cpp",
                    native / "zlib_ng_bridge.c", native / "crt_overrides.c",
                    composition / "registry.c", composition / "wiring.c"):
            obj = self.work / (src.name + ".o")
            compile_cmd = ["clang++", "-std=c++20", *FLAGS] if src.suffix == ".cpp" else CC
            if src.name == "crt_overrides.c":
                compile_cmd = [*CC, "-Dgta4_register_native_overrides=real_native_overrides"]
            subprocess.run([*compile_cmd, "-c", src, "-o", obj], check=True)
            objects.append(obj)

        link = ["clang++", *SANITIZE, "-pthread", *self.core]
        if sys.platform == "darwin":
            # Mach-O still requests definitions for optional weak lifted and
            # D3D fast paths. Waive only those references from the two C++ units.
            nm = subprocess.check_output(["nm", "-m", "-u", *objects[:2]], text=True)
            weak = re.findall(r"weak external (_(?:L_\w+|gta4_d3d9_\w+))$", nm, re.M)
            link.extend(f"-Wl,-U,{symbol}" for symbol in weak)
        for empty in (False, True):
            exe = self.work / "registry"
            probe = self.work / "probe.o"
            flags = ["-DEMPTY_TABLE"] if empty else []
            subprocess.run([*CC, *flags, "-c", HERE / "registry_probe.c", "-o", probe], check=True)
            if empty:
                table = self.work / "table.o"
                subprocess.run([*CC, "-c", HERE / "android/table.c", "-o", table], check=True)
                link.append(table)
            else:
                no_wire = subprocess.run([*link, probe, *objects[:-1], "-lz", "-lm", "-o", exe],
                                         capture_output=True, text=True)
                self.assertNotEqual(no_wire.returncode, 0)
                self.assertIn("gta4_wire_subsystem_hooks", no_wire.stderr)
            subprocess.run([*link, probe, *objects, "-lz", "-lm", "-o", exe], check=True)
            errors = self.probe(exe)
            if empty:
                self.assertIn("missing CE entry point", errors)
            else:
                self.assertIn("lookup table full", errors)
                self.assertIn("cannot register media COM factories", errors)


class AndroidRegistrationTest(unittest.TestCase):
    def test_reject_weak_empty_or_duplicate_wiring(self):
        # Model the mixed bitcode and ELF output of NDK llvm-nm and llvm-objdump.
        rows = ["dispatch.c.o: T gta4_dispatch_init",
                "crt_overrides.c.o: T gta4_crt_native_memmove",
                "crt_overrides.c.o: T gta4_crt_native_memset",
                "crt_overrides.c.o: U gta4_dispatch_register_override",
                "registry.c.o: ---------------- T gta4_register_all_shims",
                "registry.c.o: U gta4_wire_subsystem_hooks",
                "wiring.c.o: ---------------- T gta4_wire_subsystem_hooks"]
        for member, names in android.REGISTRARS.items():
            for name in names:
                rows += [f"{member}: T gta4_register_{name}", f"registry.c.o: U gta4_register_{name}"]
        rows += [f"wiring.c.o: U {name}" for name in android.HOOKS]
        rows += [f"training.c.o: T gta4_pgo_{a}" for a in ("begin", "finish", "cancel", "flush_profile")]
        archive = "\n".join("runtime.a:" + row for row in rows)
        members = android.CORE | {row.split(":")[0] for row in rows}
        elf = "9aa0 035c t gta4_register_all_shims\n9dfc 018c t gta4_wire_subsystem_hooks"
        call = "9cfc: bl 0x9dfc <gta4_wire_subsystem_hooks>\n"
        android.check_registration(members, archive, True, elf, call)
        for symbols, library, asm in (
                (archive.replace("U gta4_wire", "w gta4_wire"), elf, call),
                (archive.replace("T gta4_wire", "W gta4_wire"), elf, call),
                (archive.replace("wiring.c.o: U", "other.o: U"), elf, call),
                (archive.replace("kernel32_shim.c.o", "stub.c.o"), elf, call),
                (archive, elf.replace("018c", "0008"), call),
                (archive, elf, ""),
                (archive, elf, call * 2)):
            with self.assertRaises(SystemExit):
                android.check_registration(members, symbols, True, library, asm)


if __name__ == "__main__":
    unittest.main()
