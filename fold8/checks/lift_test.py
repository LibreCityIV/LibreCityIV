"""Synthetic lift -> archive -> training -> use, without CE, Android or a device."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import py_compile
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

import archive
import build_record as records
import ce
import ce_cfg
import ce_toolchain
import hot_stage
import lift
import pgo
import port_codegen
from tools.lift import lift_inputs


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data)
    return path


def profraw(path, data):
    path.write_bytes(pgo.RAW_MAGIC + data.encode())
    return path


@contextlib.contextmanager
def replaced(path, data):
    before, stat = path.read_bytes(), path.stat()
    path.write_bytes(data)
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    try:
        yield
    finally:
        path.write_bytes(before)


class LifterSelection(unittest.TestCase):
    X86 = SimpleNamespace(X86_OP_IMM=1, X86_OP_MEM=2, X86_OP_REG=3, X86_REG_ESP=4, X86_REG_SP=5)
    CPU = "Lifter = object\nR8H=R8L=R16=R32=REP_PREFIXES=STRING_OPS=load_bounds=reg_read=reg_write=None\n"

    def test_explicit_path_beats_env_imports_and_cached_bytecode(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            cpu = put(root / "A" / lift_inputs.PCRECOMP, 'raise AssertionError("stale .pyc")\n')
            py_compile.compile(str(cpu), doraise=True, invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
            cpu.write_text(self.CPU)
            bad = put(root / "B/pcrecomp" / lift_inputs.PCRECOMP, 'raise AssertionError("wrong module")')
            modules = {"lift32_cpu": object(), "tools.lift.gta4_lift": object(),
                       "capstone.x86": self.X86}
            env = {"DW8_PCRECOMP_DIR": str(bad.parent), "GTA4_BUILD_ROOT": str(root / "B")}
            with patch.dict(sys.modules, modules), patch.dict(os.environ, env), \
                    patch.object(sys, "path", [str(bad.parent), *sys.path]):
                driver = lift_inputs.driver(root / "A", records.digest(cpu))
                self.assertEqual(Path(driver.lift32_cpu.__file__), cpu.resolve())
                self.assertIs(driver.GTA4Lifter.__base__, driver.lift32_cpu.Lifter)
                self.assertIs(sys.modules["lift32_cpu"], modules["lift32_cpu"])
                with patch.object(sys, "argv", ["gta4_lift.py", "--pcrecomp", str(root / "A")]), \
                        patch.object(lift_inputs, "PCRECOMP_SHA256", records.digest(cpu)):
                    standalone = lift_inputs.standalone_cpu(required=True)
                    self.assertEqual(Path(standalone.__file__), cpu.resolve())
                with self.assertRaisesRegex(ValueError, "expected pcrecomp"):
                    lift_inputs.driver(root / "B/pcrecomp", records.digest(cpu))

    def test_helpers_ignore_module_and_timestamp_caches(self):
        helpers = {"jump_tables": "scan_limit", "registers": "leaf_clobbers",
                   "ordered_sse": "lower_sse", "guest_address": "lower_addresses"}
        with tempfile.TemporaryDirectory() as work, contextlib.ExitStack() as stack:
            cpu = put(Path(work) / lift_inputs.PCRECOMP, self.CPU)
            folder = cpu.parent
            shutil.copyfile(ce.ROOT / "tools/lift/gta4_lift.py", folder / "gta4_lift.py")
            cached = {"capstone.x86": self.X86}
            for name in helpers:
                path = folder / f"{name}.py"
                source = (ce.ROOT / "tools/lift" / path.name).read_bytes()
                path.write_bytes(b'raise AssertionError("stale helper bytecode")\n'.ljust(len(source)))
                py_compile.compile(str(path), doraise=True, invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)
                stack.enter_context(replaced(path, source))
                cached[f"tools.lift.{name}"] = object()
            with patch.dict(sys.modules, cached), patch.object(lift_inputs, "__file__", str(folder / "lift_inputs.py")):
                driver = lift_inputs.driver(Path(work), records.digest(cpu))
                for name, symbol in helpers.items():
                    self.assertEqual(Path(getattr(driver, symbol).__code__.co_filename), folder / f"{name}.py")
                    self.assertIs(sys.modules[f"tools.lift.{name}"], cached[f"tools.lift.{name}"])

    def test_standalone_generation_rejects_implicit_pcrecomp(self):
        with tempfile.TemporaryDirectory() as work:
            put(Path(work) / "lift32_cpu.py", 'raise AssertionError("implicit lifter executed")\n')
            result = subprocess.run([sys.executable, "-B", ce.ROOT / "tools/lift/gta4_lift.py", "--num-chunks", "1"],
                                    env=dict(os.environ, DW8_PCRECOMP_DIR=work), capture_output=True, text=True)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("--pcrecomp", result.stderr)

    def test_hash_precedes_execution_even_on_the_explicit_path(self):
        with tempfile.TemporaryDirectory() as work:
            put(Path(work) / lift_inputs.PCRECOMP, 'raise AssertionError("unverified source executed")')
            with self.assertRaisesRegex(ValueError, "expected pcrecomp"):
                lift_inputs.driver(Path(work))


class Build(unittest.TestCase):
    addresses = ("0178922B", "0178922C", "0178922D", "0178922E")

    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        stack.enter_context(patch.dict(os.environ, ANDROID_NDK_HOME=str(self.root / "ndk"),
                                      CPATH="/unrelated", CCC_OVERRIDE_OPTIONS="bad"))
        self.tools = ce_toolchain.toolchain()
        for name in ce_toolchain.TOOLS:
            put(self.tools / name, name)
        self.clone = self.root / "clone"
        for name in (*lift.SOURCES, "fold8/checks/archive.py", "fold8/checks/pgo.py", "fold8/checks/ce_toolchain.py",
                     "fold8/checks/port_codegen.py", "fold8/checks/port_leaves.c", "fold8/checks/hot_stage.py",
                     "tools/lift/hot_registers.py", "runtime/core/cpu.h", "runtime/core/cpu_fpu_ext.h",
                     "runtime/core/lifted_registers.h", "runtime/core/lifted_sse.h", "runtime/core/lifted_flags.h"):
            put(self.clone / name, name)
        self.ndk_header = put(self.tools.parent / "sysroot/usr/include/test.h", "header")
        self.cpu = put(self.root / "pin" / lift_inputs.PCRECOMP, "test lifter")
        self.pe = put(self.root / "game/input", "test image")
        self.cfg = self.root / "cfg"
        for name in lift.EXPORT:
            put(self.cfg / name, "{}")
        put(self.cfg / "GTAIV_funcs.txt", "0x00DF922B  1  FUN_00DF922B\n")
        spec = dict(sha256=records.digest(self.pe), disk_base="0x00400000", image_base="0x00D90000",
                    dispatch_count=len(self.addresses),
                    dispatch_sha256=hashlib.sha256("\n".join(self.addresses).encode()).hexdigest())
        deps = dict(python="3", capstone="5", pefile="1", sha256=dict.fromkeys(lift.LIBRARIES, "a" * 64))
        stack.enter_context(patch.multiple(ce, ROOT=self.clone, CE_SHA256=spec["sha256"], check_contract=lambda: spec))
        stack.enter_context(patch.object(ce_cfg, "DIGESTS", records.hashes(self.cfg, lift.EXPORT)))
        stack.enter_context(patch.multiple(lift, CHUNKS=lift.CHUNKS[:2], PCRECOMP_SHA256=records.digest(self.cpu),
                                           dependencies=lambda: deps, relocate=lambda data: (None, lift.BASE - 0x400000)))
        stack.enter_context(patch.object(pgo, "check_dispatch", lambda values: self.assertEqual(tuple(values), self.addresses)))
        stack.enter_context(patch.object(subprocess, "check_output", self.query))
        stack.enter_context(patch.object(subprocess, "run", self.run_tool))
        self.build_id = "123abc"
        self.after_emit = self.after_archive = self.after_merge = lambda: None

    def emit(self, args, pe):
        mode = lift_inputs.lowering(args.promote_registers, args.ordered_sse)
        chunks = Path(args.out_dir)
        for i in range(args.num_chunks):
            put(chunks / f"gta4_chunk_{i:03}.c", lift_inputs.chunk_header(**mode) + "\n/* synthetic unit */\n")
        put(chunks / lift.DECLS, "".join(f"extern void L_{va}(CPU *c);\n" for va in self.addresses))
        put(chunks / lift.TABLE, "".join(f"    {{ 0x{va}u, L_{va} }},\n" for va in self.addresses))
        self.after_emit()

    def generate(self, name="lift", *flags):
        dest = self.root / name
        driver = SimpleNamespace(lift32_cpu=SimpleNamespace(__file__=self.cpu), lift=self.emit,
                                 CRT_DIRECT_OVERRIDES={1: "gta4_crt"},
                                 NATIVE_DIRECT_OVERRIDES={2: "gta4_native"})
        argv = ["lift.py", "--out", str(dest), "--pe", str(self.pe), "--cfg", str(self.cfg),
                "--pcrecomp", str(self.root / "pin"), *flags]
        with patch.object(sys, "argv", argv), patch.object(lift_inputs, "driver", return_value=driver):
            lift.main()
        return dest

    def query(self, cmd, **kwargs):
        tool = cmd[0].name
        if tool == ce_toolchain.CC and "-M" in cmd:
            units = cmd[cmd.index("unit")+1:]
            src = [Path(p) for p in cmd if Path(p).name == "chunks"][0]
            headers = [src / lift.DECLS, self.ndk_header, self.clone / "runtime/core/cpu.h",
                       self.clone / "runtime/core/cpu_fpu_ext.h"]
            for path in (self.clone / "runtime/core").glob("lifted*.h"):
                if path.name in (src / lift.CHUNKS[0]).read_text():
                    headers.append(path)
            return "".join("unit: " + " ".join(f'"{p}"' for p in [unit, *headers]) + "\n" for unit in units)
        if tool in ("llvm-ar", "llvm-nm"):
            objects = json.loads(cmd[-1].read_bytes())
            if tool == "llvm-ar":
                return "\n".join(objects) + "\n"
            names = "0 R g_gta4_lifted_count\n0 R g_gta4_lifted_funcs\n"
            names += "".join(f"0 T L_{va}\n" for va in self.addresses)
            return names + "0 D __llvm_profile_raw_version\n" * list(objects.values()).count("GEN")
        if tool == "llvm-readelf":
            return b" __llvm_prf_cnts PROGBITS\n Build ID: 123abc\n"
        if tool == "llvm-profdata":
            return f"  L_0178922B:\n    Block counts: [1]\nInstrumentation level: IR\nBinary IDs:\n{self.build_id}\n"
        self.fail(f"unexpected tool: {cmd}")

    def run_tool(self, cmd, **kwargs):
        tool = cmd[0].name
        if tool == ce_toolchain.CC:
            self.assertFalse({"CPATH", "CCC_OVERRIDE_OPTIONS"} & kwargs["env"].keys())
            if "cwd" in kwargs:
                self.assertEqual(cmd[-3], Path(cmd[-3]).name)
                self.assertTrue((kwargs["cwd"] / cmd[-3]).is_file())
            cmd[-1].write_text("GEN" if "-fprofile-generate" in cmd else "object")
        elif tool == "llvm-ar":
            cmd[2].write_text(json.dumps({p.name: p.read_text() for p in cmd[3:]}))
            self.after_archive()
        elif tool == "llvm-profdata":
            index = cmd.index("-o")
            cmd[index+1].write_bytes(b"".join(p.read_bytes().removeprefix(pgo.RAW_MAGIC) for p in cmd[index+2:]))
            self.after_merge()
        else:
            self.fail(f"unexpected tool: {cmd}")

    def compile(self, folder, name="archive", opt="2", **options):
        archive.build(folder, self.root / name, 1, opt, **options)
        return self.root / name / archive.LIB

    def train(self, folder, **options):
        gen = self.compile(folder, "gen", pgo_generate=True, **options)
        key = pgo.config(gen)[1]
        apk, profile = self.root / "train.apk", self.root / "test.profdata"
        with zipfile.ZipFile(apk, "w") as z:
            z.writestr("lib/arm64-v8a/libgta4recomp.so", key)
        runs = [profraw(self.root / f"ce-{key}-7-{n}.profraw", str(n)) for n in (2, 1)]
        pgo.merge(self.tools / "llvm-profdata", gen, profile, runs, apk=apk)
        return profile

    def test_repeatable_generation_and_last_marker(self):
        a, b = [self.generate(name, "--promote-registers=precise") for name in ("a", "b")]
        data = (a / "lift.json").read_bytes()
        self.assertEqual(data, (b / "lift.json").read_bytes())
        self.assertNotIn(str(self.root).encode(), data)
        info, _ = lift.checked(a)
        self.assertTrue(info["lowering"]["ordered_sse"])
        self.assertEqual(info["project"]["ce"]["sha256"], records.digest(self.pe))
        self.assertEqual(len(info["outputs"]), len(lift.CHUNKS) + 5)
        self.after_emit = lambda: self.cpu.write_text("changed")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.generate("failed")
        self.assertFalse((self.root / "failed/complete").exists())

    def test_changed_ce_export_rejected_before_lift(self):
        for i, name in enumerate(lift.EXPORT):
            path = self.cfg / name
            with self.subTest(name=name), replaced(path, path.read_bytes() + b" "), \
                    self.assertRaisesRegex(ValueError, "hash mismatch"):
                self.generate(f"changed-{i}")
            self.assertFalse((self.root / f"changed-{i}/complete").exists())

    def test_changed_partial_extra_and_mixed_lift_rejected_before_compilation(self):
        folder = self.generate()
        for path in [folder / "complete", folder / "lift.json", self.clone / "tools/lift/ordered_sse.py",
                     *folder.glob("cfg/*"), *folder.glob("chunks/*")]:
            with self.subTest(path=path), replaced(path, path.read_bytes() + b" "), self.assertRaises(ValueError):
                self.compile(folder)
        with replaced(folder / "chunks" / lift.CHUNKS[1], b'#include "lifted_sse.h"\n'):
            with self.assertRaisesRegex(ValueError, "inconsistent lowering"):
                self.compile(folder)
        extra = put(folder / "chunks/cpu.h", "unexpected header")
        with self.assertRaisesRegex(ValueError, "unexpected"):
            self.compile(folder)
        extra.unlink()
        (folder / "complete").unlink()
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.compile(folder)
        self.assertFalse((self.root / "archive").exists())

    def test_diagnostic_gate_and_incompatible_transforms(self):
        folder = self.generate("fp", "--promote-registers=experimental-fp")
        with self.assertRaisesRegex(ValueError, "--diagnostic"):
            self.compile(folder)
        lib = self.compile(folder, diagnostic=True)
        with self.assertRaisesRegex(ValueError, "diagnostic"):
            pgo.archive_info(lib)
        self.assertTrue(pgo.archive_info(lib, diagnostic=True)["recipe"]["diagnostic"])
        with self.assertRaises(ValueError):
            pgo.archive_info(lib, legacy=True)
        for mode in ("--promote-registers", "--ordered-sse", "--promote-registers=precise",
                     "--promote-registers=precise-ordered", "--promote-registers=precise-chain"):
            folder = self.generate(mode[2:], mode)
            with self.assertRaisesRegex(ValueError, "--local-registers"):
                self.compile(folder, "local", local_registers=True, hot_registers=True)

    def test_ordered_memory_is_a_separate_archive_mode(self):
        for name in ("precise-ordered", "precise-chain"):
            folder = self.generate(name, "--promote-registers=" + name)
            mode = pgo.archive_info(self.compile(folder, name + "-archive"))["lift"]["lowering"]
            self.assertEqual(mode, {"promote_registers": name, "ordered_sse": True})

    def test_inputs_checked_after_archiver_before_publish(self):
        folder = self.generate()
        for i, path in enumerate((folder / "cfg/GTAIV_cfg.json", self.ndk_header, self.tools / "clang",
                                  folder / "complete", folder / "chunks" / lift.CHUNKS[-1])):
            saved = path.read_bytes()
            self.after_archive = lambda: path.write_bytes(saved + b" ")
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.compile(folder, str(i))
            path.write_bytes(saved)
            self.assertFalse((self.root / str(i) / archive.LIB).exists())

    def test_gen_use_provenance_and_same_mtime_substitutions(self):
        folder = self.generate("lift", "--promote-registers=precise")
        profile = self.train(folder, thinlto=True)
        self.assertEqual(profile.read_bytes(), b"12")
        lib = self.compile(folder, thinlto=True, pgo_use=profile)
        info = pgo.archive_info(lib)
        self.assertEqual(info, json.loads(json.dumps(info)))
        self.assertNotIn(str(self.root), json.dumps(info))
        self.assertEqual(info["manifest_sha256"], records.digest(pgo.metadata(lib)))
        self.assertEqual(info["recipe"]["lift_sha256"], records.digest(folder / "lift.json"))
        self.assertEqual(info["recipe"]["table_sha256"], records.digest(folder / "chunks" / lift.TABLE))
        self.assertIn("-flto=thin", info["recipe"]["flags"])
        self.assertEqual(info["training"]["build_id"], self.build_id)
        self.assertEqual(info["training"]["archive"], records.digest(self.root / "gen" / archive.LIB))
        self.assertEqual(info["training"]["archive_manifest_sha256"],
                         records.digest(pgo.metadata(self.root / "gen" / archive.LIB)))
        self.assertEqual(info["training"]["apk_sha256"], records.digest(self.root / "train.apk"))
        self.assertEqual(info["profile_sha256"], records.digest(profile))
        for path in (self.ndk_header, self.tools / "clang", lib, pgo.metadata(lib), lib.parent / "game.profdata",
                     self.clone / "runtime/core/cpu.h", self.clone / "runtime/core/lifted_flags.h",
                     self.clone / "tools/lift/guest_address.py"):
            data = path.read_bytes()
            with self.subTest(path=path), replaced(path, data[:-1] + b"!"), self.assertRaises(ValueError):
                pgo.archive_info(lib)
        self.build_id = "456def"
        with self.assertRaisesRegex(ValueError, "build ID mismatch"):
            pgo.archive_info(lib)

    def test_training_rejects_different_recipe(self):
        folder = self.generate()
        profile = self.train(folder)
        for i, options in enumerate(({"thinlto": True}, {"opt": "1"})):
            with self.subTest(options=options), self.assertRaisesRegex(ValueError, "unrelated training"):
                self.compile(folder, str(i), pgo_use=profile, **options)
        with self.assertRaisesRegex(ValueError, "unrelated training"):
            self.compile(self.generate("new", "--ordered-sse"), "new-archive", pgo_use=profile)
        with replaced(self.ndk_header, b"other"), self.assertRaisesRegex(ValueError, "unrelated training"):
            self.compile(folder, "different", pgo_use=profile)

    def test_resealed_inconsistent_metadata_rejected(self):
        folder = self.generate()
        profile = self.train(folder)
        lib = self.compile(folder, pgo_use=profile)
        for field, replacement in (("thinlto", True), ("opt", "1"), ("pgo_flags", []), ("training", None),
                                   ("mode", "OFF"), ("signature", "2" * 64), ("profile_sha256", "2" * 64)):
            info = pgo.read(lib)
            info.pop("record_sha256")
            info[field] = replacement
            with self.subTest(field=field), replaced(pgo.metadata(lib), records.encode(records.seal(**info))), \
                    self.assertRaises(ValueError):
                pgo.archive_info(lib)
        # Even a consistent sidecar must identify the actual table member.
        info = pgo.read(lib)
        info.pop("record_sha256")
        info["recipe"]["flags"].append("-flto=thin")
        info["thinlto"] = True
        info["signature"] = records.identity(info["recipe"])
        info["training"].pop("record_sha256")
        info["training"]["signature"] = info["signature"]
        info["training"]["runs"] = {name.replace(pgo.config(lib)[1], info["signature"]): value
                                    for name, value in info["training"]["runs"].items()}
        info["training"] = records.seal(**info["training"])
        with replaced(pgo.metadata(lib), records.encode(records.seal(**info))), \
                self.assertRaisesRegex(ValueError, "members"):
            pgo.archive_info(lib)

    @staticmethod
    def stage(src, out, addresses):
        return {src / lift.CHUNKS[0]: put(out / lift.CHUNKS[0], "rewritten")}

    def test_hot_option_is_part_of_identity_even_for_same_staged_bytes(self):
        folder = self.generate()
        with patch.object(port_codegen, "prepare", self.stage), patch.object(hot_stage, "prepare"):
            local = self.compile(folder, "local", local_registers=True)
            hot = self.compile(folder, "hot", local_registers=True, hot_registers=True)
            self.assertNotEqual(pgo.config(local)[1], pgo.config(hot)[1])
            with replaced(self.clone / "tools/lift/hot_registers.py", b"other"):
                pgo.archive_info(local)
                with self.assertRaisesRegex(ValueError, "inputs"):
                    pgo.archive_info(hot)

    def test_unchanged_baseline_objects_copied_only_after_validation(self):
        folder = self.generate()
        base = self.compile(folder, "base").parent
        with patch.object(port_codegen, "prepare", self.stage), patch.object(port_codegen, "compare"):
            lib = self.compile(folder, "local", local_registers=True, reuse=base)
            self.assertTrue(pgo.archive_info(lib)["recipe"]["local_registers"])
            self.assertFalse((lib.parent / "gta4_chunk_001.log").exists())
            for i, path in enumerate((base / "gta4_chunk_001.o", base / "baseline.json", base / archive.LIB)):
                with self.subTest(path=path), replaced(path, b"{}"), self.assertRaises(ValueError):
                    self.compile(folder, str(i), local_registers=True, reuse=base)
                self.assertFalse((self.root / str(i) / archive.LIB).exists())

    def test_standalone_probe_round_trip_cannot_be_used_as_game(self):
        folder = self.generate()
        src = folder / "chunks"
        self.addresses = self.addresses[:1]

        def compile_probe(name, profile):
            out = self.root / name
            archive.compile_units(src, [src / lift.CHUNKS[0]], list(self.addresses), out, 1, "2",
                                  local_registers=False, reuse=None, thinlto=True, pgo_generate=not profile,
                                  pgo_use=profile, host_probe=True)
            return out / archive.LIB

        gen = compile_probe("gen", None)
        _, key, _ = pgo.config(gen)
        profile = self.root / "probe.profdata"
        raw = profraw(self.root / f"ce-{key}-1-1.profraw", "synthetic")
        pgo.merge(self.tools / "llvm-profdata", gen, profile, [raw], apk=None)
        self.assertIsNone(pgo.read(profile)["build_id"])
        lib = compile_probe("use", profile)
        self.assertEqual(pgo.config(lib), ("USE", key, str(lib.parent / "game.profdata")))
        for legacy in (False, True):
            with self.subTest(legacy=legacy), self.assertRaises(ValueError):
                pgo.archive_info(lib, legacy=legacy)

    def test_training_apk_race(self):
        self.after_merge = lambda: (self.root / "train.apk").write_bytes(b"other")
        with self.assertRaisesRegex(ValueError, "changed during merge"):
            self.train(self.generate())
        self.assertFalse((self.root / "test.profdata").exists())


class AlternativeBuild(unittest.TestCase):
    def test_fresh_private_export_preserves_analysis(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            folder, analysis, temp = root / "tools/lift", root / "analysis", root / "private tmp"
            folder.mkdir(parents=True)
            temp.mkdir()
            shutil.copyfile(ce.ROOT / "tools/lift/build_lifted.sh", folder / "build_lifted.sh")
            for name in ("GTAIV_cfg.json", "rtti_seeds.json"):
                put(analysis / name, "reference")
            common = """import os, sys
from pathlib import Path
def arg(name): return Path(sys.argv[sys.argv.index(name) + 1])
pe = arg("--pe")
"""
            put(folder / "export_gta4_cfg.py", common + """
out = arg("--out-dir")
assert out.parent == Path(os.environ["TMPDIR"]) and not out.stat().st_mode & 0o077
for name in ("GTAIV_cfg.json", "GTAIV_funcs.txt", "rtti_seeds.json"):
    (out / name).write_bytes(pe.read_bytes())
""")
            put(folder / "gta4_lift.py", common + """
for option in ("--funcs", "--cfg", "--rtti-seeds"):
    assert arg(option).read_bytes() == pe.read_bytes()
sys.exit(42)  # Stop before compilation and exercise failure cleanup.
""")
            for text in ("first", "second"):
                if text == "second":
                    put(analysis / "GTAIV_funcs.txt", "old export")
                before = {p.name: p.read_bytes() for p in analysis.iterdir()}
                pe = put(root / "input", text)
                env = dict(os.environ, TMPDIR=str(temp), GTA4_PYTHON=sys.executable,
                           GTA4_PE_PATH=str(pe), GTA4_SKIP_RELIFT="0")
                result = subprocess.run(["bash", folder / "build_lifted.sh", "--pcrecomp", root, "--x64-only"],
                                        env=env, capture_output=True, text=True)
                self.assertEqual(result.returncode, 42, result.stderr)
                self.assertEqual(before, {p.name: p.read_bytes() for p in analysis.iterdir()})
                self.assertFalse(list(temp.iterdir()))

    def test_child_and_archiver_failures_keep_last_good_result(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            folder = root / "tools/lift"
            folder.mkdir(parents=True)
            for name in ("build_lifted.sh", "lift_inputs.py"):
                shutil.copyfile(ce.ROOT / "tools/lift" / name, folder / name)
            put(root / "runtime/core/cpu.h", "header")
            chunks = root / "generated/chunks"
            src = put(chunks / lift.CHUNKS[0], lift_inputs.chunk_header(None, False) + "\nfirst")
            put(chunks / lift.TABLE, "table")
            put(chunks / lift.DECLS, "decls")
            cc = put(root / "cc", '#!/bin/sh\nwhile [ "$1" != -c ]; do shift; done\n'
                     'cat "$2" > "$4"\nexit "${FAIL_CC:-0}"\n')
            ar = put(root / "ar", '#!/bin/sh\nout=$2\nshift 2\ncat "$@" > "$out"\n'
                     'if [ -n "$CHANGE_HEADER" ]; then echo changed >> "$CHANGE_HEADER"; fi\nexit "${FAIL_AR:-0}"\n')
            cc.chmod(0o700)
            ar.chmod(0o700)

            def build(**env):
                options = dict(os.environ, GTA4_NUM_CHUNKS="1", GTA4_JOBS="1", GTA4_X64_CLANG=str(cc),
                               GTA4_X64_AR=str(ar), GTA4_PE_PATH="unused", GTA4_PYTHON=sys.executable, **env)
                return subprocess.run(["bash", folder / "build_lifted.sh", "--x64-only", "--skip-relift"],
                                      capture_output=True, text=True, env=options)

            result = build()
            self.assertEqual(result.returncode, 0, result.stderr)
            out = root / "build/lifted"
            lib = out / "libgta4_lifted_x64.a"
            previous = {p: p.read_bytes() for p in [lib, *(out / "objects").glob("gta4_chunk_000.*")]}
            self.assertEqual(len(previous), 3)
            src.write_text(src.read_text().replace("first", "second"))
            self.assertNotEqual(build(FAIL_CC="42").returncode, 0)
            self.assertEqual(previous, {p: p.read_bytes() for p in previous})
            self.assertEqual((out / "objects/.recompiled_list").read_bytes(), b"")
            self.assertNotEqual(build(FAIL_AR="43").returncode, 0)
            self.assertEqual(lib.read_bytes(), previous[lib])
            self.assertNotEqual(build(CHANGE_HEADER=str(root / "runtime/core/cpu.h")).returncode, 0)
            self.assertEqual(lib.read_bytes(), previous[lib])
            result = build()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(b"second", lib.read_bytes())
