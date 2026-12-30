# Android build notes

**Developer workflow on Apple Silicon.** The [quick checks](../CONTRIBUTING.md) work without these tools. This recipe describes the local build path. The current public tree still needs an independent end-to-end build and play test. Use paths without spaces, outside the clone, and keep the output private.

## Test the toolchain without GTA IV

Start in the root of a fresh clone. The reference setup used Python 3.10+, Apple Clang, JDK 17, Android SDK Platform 34, Build Tools 35.0.0, NDK r28c and SDK CMake 3.22.1. Install Ninja, Meson, pkg-config, glslangValidator, make, patch, curl, tar and shasum. Use the SDK directory below or set `ANDROID_HOME` explicitly.

```sh
set -eu
umask 077
python3 -B tools/check.py
python3 -B fold8/checks/verify.py
export JAVA_HOME="$(/usr/libexec/java_home -v 17)"
export ANDROID_HOME="${ANDROID_HOME:-$HOME/Library/Android/sdk}"
export ANDROID_NDK_HOME="$ANDROID_HOME/ndk/28.2.13676358"
export PATH="$ANDROID_HOME/cmake/3.22.1/bin:$PATH"
python3 -B fold8/checks/android.py
WORK="$(mktemp -d)"
bash fold8/checks/android_deps.sh "$WORK/android"
DEPS="$WORK/android/deps"
python3 -B fold8/checks/android.py --deps "$DEPS"
python3 -B fold8/checks/apk.py --fixture --deps "$DEPS" --out "$WORK/app"
```

Use a new build directory for this revision. Native library recipes and the trial verification report have changed. The first build downloads [native inputs](../fold8/checks/android_sources.txt) and [Kotlin JARs](../fold8/checks/apk_jars.txt). Keep this shell open for the next steps. The expected artifact is `$WORK/app/fold8-fixture.apk`. Its dispatch table is empty. Do **not** install it. A useful report gives the first failed command, tool versions and the first sanitized error.

To reproduce the empty build, repeat it in another fresh checkout at the same commit with a new `WORK`. Keep both output directories. Use the two JSON paths printed after `Build record` with `python3 -B fold8/checks/fixture_match.py FIRST.json SECOND.json`. This compares the recorded inputs, native libraries and uncompressed package contents. Independent debug keys can change the signing files and whole APK hash. The comparison does not install or run either package.

## Check your own input

Only the [pinned PC Complete Edition 1.2.0.59 layout](../fold8/ce.json) is targeted. The same displayed version can have a different EXE. Check the file locally before making a full copy. If the hash differs, stop and report just the version, size and digest. Never upload the EXE.

```sh
# Set GTA4_GAME_DIR to your own PC installation, including both episodes.
python3 -B - "${GTA4_GAME_DIR:?}/GTAIV.exe" <<'PY'
import hashlib, json, pathlib, sys
expected = json.loads(pathlib.Path("fold8/ce.json").read_text())
path = pathlib.Path(sys.argv[1])
digest = hashlib.sha256(path.read_bytes()).hexdigest()
print(path.stat().st_size, digest)
if digest != expected["sha256"]:
    sys.exit("Unsupported EXE")
PY
python3 -B fold8/checks/assets.py --game-dir "$GTA4_GAME_DIR" --stage "$WORK/trial"
python3 -B fold8/checks/assets.py --check "$WORK/trial"
PE="$WORK/trial/game/GTAIV.exe"
python3 -B fold8/checks/ce.py --loader "$PE"
```

## Private build

Generate the control-flow graph and function tables from your own EXE. The diagnostics read them from `GTA4_CE_CFG`. The lifter uses a [pinned pcrecomp helper](https://github.com/sp00nznet/pcrecomp/tree/e3a44f078d57ca2b62117ee62b17a9532501186a). All generated sources and the archive contain material derived from your copy. Do not put them in a repository or release.

```sh
python3 -m venv "$WORK/venv"
PY="$WORK/venv/bin/python"
"$PY" -m pip install pefile==2024.8.26 capstone==5.0.7
"$PY" -B fold8/checks/ce_cfg.py "$PE" "$WORK/cfg"
export GTA4_CE_CFG="$WORK/cfg"
export DW8_PCRECOMP_DIR="$WORK/pcrecomp/tools/lift"
mkdir -p "$DW8_PCRECOMP_DIR"
curl -fsSL "https://raw.githubusercontent.com/sp00nznet/pcrecomp/e3a44f078d57ca2b62117ee62b17a9532501186a/tools/lift/lift32_cpu.py" \
  -o "$DW8_PCRECOMP_DIR/lift32_cpu.py"
echo "b38afcbc103ed088564865915dc0efada9ad0076b5906d00d1d3a33adb7b4bce  $DW8_PCRECOMP_DIR/lift32_cpu.py" | shasum -a 256 -c -
"$PY" -B fold8/checks/lift.py --pe "$PE" --cfg "$WORK/cfg" --pcrecomp "$WORK/pcrecomp" --out "$WORK/lift"
python3 -B fold8/checks/archive.py --lift "$WORK/lift" --out "$WORK/arm64" --jobs 6
```

For a local comparison, pass `--promote-registers=precise-chain` or `--promote-registers=precise-separate` to `fold8/checks/lift.py` and use a fresh output directory for each lift and archive. Both keep guest accesses ordered. The second mode tells [Clang](https://clang.llvm.org/docs/LanguageExtensions.html#builtin-assume-separate-storage) that every host CPU object lives outside the guest allocation. Use it only with that guarantee on every entry, including guest callbacks and worker threads. Train each mode separately when using profile guidance. The command above keeps the default.

The Fold8 configuration requires the extracted `libvulkan_freedreno.so` from the [pinned Turnip A8xx build](https://github.com/The412Banner/Banners-Turnip/releases/tag/v27.0.0-20261222). Set `FOLD8_TURNIP_SO` to its absolute path. The packager checks the library hash, including the copy inside the APK.

```sh
python3 -B fold8/checks/apk.py --offline --deps "$DEPS" --out "$WORK/app" \
  --archive "$WORK/arm64/libgta4lifted.a" --turnip "${FOLD8_TURNIP_SO:?}"
```

For a private device comparison, add `--lab` to the archive command. This creates `fold8-ce-lab.apk` with package `com.gta4recomp.fold8.lab`, label **LibreCity IV · Lab**, and its own app storage. Confirm this ID in the record and on the device. Use only copied profiles and point every tool at the correct package. The default tools target `com.gta4recomp.fold8`. Use the same package and signing identity for both arms. Never install an empty fixture.

To try the [drawable cleanup fix](../fold8/STATUS.md#lab-link-pool), add `--entity-links` to a current Lab archive build. It adds `-links` before `-lab`. The build checks that both pool functions are external to their callers before linking and that both wrappers survived. Omit the option for the original locking behaviour.

Keep the signing key, APK, game folder and build records private. This is the end of the build check. Setting up game storage and testing on a device are separate work. Review [the device safeguards](../fold8/STATUS.md) before any installation. The existing Winlator installer cannot prepare this version.

**First launch.** The IV content inventory and a verified executable alone did not reach gameplay on a fresh Lab profile. A Social Club startup message with code 1 can coexist with a steady 30 Present calls per second. Check the original PC runtime supplied with your installation, including the private `files/gta4_docs/Rockstar Games/Social Club/` folder. The [Mac staging check](../tools/macos/bench.py) records the fingerprint used for the successful [offline trial](../fold8/STATUS.md#lab-initial-control). Keep that input outside the APK and repository. Confirm an actual menu, load, controllable scene and orderly exit before timing the game.
