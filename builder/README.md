# LibreCity IV Builder

Download the [Builder archive for your platform](https://github.com/LibreCityIV/LibreCityIV/releases/tag/builder-v0.1.0) and extract it completely. The build tools are included.

- **macOS 13+ · Apple silicon** — open `LibreCity IV Builder.app`. It has an ad hoc signature and is not notarized by Apple.
- **Windows x64** — open `LibreCity IV Builder.exe` inside the extracted folder. Keep the other files beside it. The launcher is unsigned.
- **Linux x64 · glibc** — extract the tar.gz on a filesystem that allows programs to run. Open the executable named `LibreCity IV Builder` in the extracted folder. The mod picker uses X11 or XWayland.

Your system may warn about an unknown publisher. The release includes SHA-256 checksums for each archive.

On Linux, you can also start Builder from your download directory.

```sh
tar -xzf LibreCity-IV-Builder-Linux-x64.tar.gz
"./LibreCity IV Builder/LibreCity IV Builder"
```

Open **LibreCity IV Builder**. Keep the defaults or open **Mods** to select a set. Choose the game folder, then **Show APK in folder** when verification finishes. The source folder stays read-only. Once the selected data is cached, builds work offline.

- **PC input** · Complete Edition 1.2.0.59, 17,425,752 bytes, SHA-256 starting `9432ec0c4cf0`. Builder checks the executable and its PE layout. It can find an original copy under a Steam or Rockstar installation, including a renamed backup. The same version number can identify different binaries.
- **Space** · Allow 9 GB free for a first build with defaults or 12 GB with the full catalog, plus any manually downloaded archives.
- **Android** · ARM64, API 29 or later. This configuration uses a recent ARM CPU and Turnip for Adreno A8xx. Compatibility with other devices is unverified.

Keep the **identity** folder private. Back it up before moving computers so you can sign updates with the same key.

| Desktop | Private output folder |
| --- | --- |
| macOS | `~/Library/Application Support/LibreCity IV Builder` |
| Windows | `%LOCALAPPDATA%\LibreCity IV Builder` |
| Linux | `~/.local/share/librecity-iv-builder` or `$XDG_DATA_HOME/librecity-iv-builder` |

<a id="android-files"></a>
## Copy the game to Android

Install `LibreCityIV.apk` and open it once to create the app folder. Copy your PC files to the following locations in device storage. Keep the original folder structure inside `common`, `pc` and `movies`.

```text
Android/data/org.librecityiv.android/files/
├── game/
│   ├── GTAIV.exe
│   ├── common/
│   ├── pc/
│   └── movies/
└── support/
    └── <original Social Club DLL>
```

Use the same executable verified by Builder. For the Social Club DLL, keep its original filename. The [startup check](../android/app/src/main/java/com/gta4recomp/Fold8Ce.kt) requires the 1,586,152-byte file with SHA-256 starting `b0d37c9cc7b5`. Builder does not transfer these files.

## Mods for GTA IV

The catalog contains 19 third-party mods. Defaults include the shared model, texture and animation archive from FusionFix 5.1.2, Various Fixes 2.5, Clothing Props Fix, Ray’s Shirt, Statue LOD and Better Tree LODs. FusionFix’s ASI, shaders and mission scripts are excluded. Various Fixes keeps IV’s original pedestrian reaction distances by omitting `ShockingEvents.dat`. Roads, vegetation, higher-resolution textures, console variants and interiors are optional. The three shared interior files have separate versions for each combination of Various Fixes and More Visible Interiors.

Builder searches the local cache, the game’s `update` folder and matching files in Downloads. The [mod catalog](MODS.md) lists the authors and required versions.

- FusionFix and Various Fixes come directly from the authors’ GitHub releases (about 2.5 GB on first use). The four optional Console Visuals packs also download automatically.
- For other mods, open the links in Builder and save the archives to Downloads. Better Tree LODs uses Discord. The others use Nexus Mods. Builder detects matching files automatically. You can also select files or an extracted folder, or choose **Continue without these**.
- Builder checks sizes and SHA-256 hashes. Newer versions and alternative variants may differ from the tested files.

The APK includes only the selected data. On first launch the app verifies and installs it into private storage. Allow about 1.61 GB extra on the device for the defaults or 2.68 GB for all mods. To change the set, rebuild and install the new APK over the existing one. **Clear all** removes the previous collection on the next launch. Episodes use their original assets. The desktop app can reuse the verified ARM64 library when only the selection changes.

<a id="prepare"></a>
## Prepare a private build

Use the [Mac developer environment](../docs/build.md) and Python 3.11+. Keep all output outside Git. Set `WORK`, `DEPS`, `ANDROID_HOME`, `ANDROID_NDK_HOME`, `JAVA_HOME` and `FOLD8_TURNIP_SO` as in the build notes. The NDK must be r28c. Use the pinned pcrecomp helper under `$WORK/pcrecomp`. No personal game files are needed to prepare the common kit.

```sh
python3 -B -m unittest discover -s builder -p 'test_*.py'
python3 -B builder/prepare.py --dest "$WORK/kit" --deps "$DEPS" \
  --turnip "$FOLD8_TURNIP_SO" --pcrecomp "$WORK/pcrecomp" --version 4
python3 -B builder/python_dist.py "$WORK/python-mac" mac
python3 -B builder/bundle.py --catalog --target mac --out "$WORK/LibreCity IV Builder.app" \
  --kit "$WORK/kit" --python "$WORK/python-mac" --java "$JAVA_HOME" \
  --ndk "$ANDROID_NDK_HOME" --tools "$ANDROID_HOME/build-tools/35.0.0"
```

Use a new kit directory and increase `--version` for updates. Supply `--kotlin "$WORK/app/kotlin"` to reuse verified compiler JARs offline. The common kit holds the Android frontend and the unlinked native inputs selected by CMake. The desktop app validates the executable, generates and compiles the private portion with precise ordered accesses, checks all 47,333 functions, links, signs and verifies the APK. A successful build replaces the prior result only after those checks.

For Windows, prepare an x64 JRE 17 with keytool, the [Windows NDK r28c](https://dl.google.com/android/repository/android-ndk-r28c-windows.zip) and [Build Tools 35.0.0](https://dl.google.com/android/repository/build-tools_r35_windows.zip). Point the variables below at their extracted roots. The native Windows launcher is cross-compiled with the Mac NDK.

```sh
python3 -B builder/python_dist.py "$WORK/python-win" windows
python3 -B builder/bundle.py --catalog --target windows --out "$WORK/LibreCity IV Builder" \
  --kit "$WORK/kit" --python "$WORK/python-win" --java "$WIN_JRE" \
  --ndk "$WIN_NDK" --tools "$WIN_BUILD_TOOLS"
```

For Linux x86-64, use a standalone [Temurin 17 JRE](https://github.com/adoptium/temurin17-binaries/releases/tag/jdk-17.0.21.1%2B2) with keytool, [NDK r28c](https://dl.google.com/android/repository/android-ndk-r28c-linux.zip) and [Build Tools 35.0.0](https://dl.google.com/android/repository/build-tools_r35_linux.zip) for Linux. Put Zig 0.15.2 on PATH to compile the native launcher. The Linux release contains an `archive-tools/` directory with static bsdtar and its notices. Reuse that directory or follow the source hashes and build recipe in `archive-tools/Notices/Sources.txt` to rebuild the reader. Keep the executable permissions when packing the result.

```sh
python3 -B builder/python_dist.py "$WORK/python-linux" linux
python3 -B builder/bundle.py --catalog --target linux --out "$WORK/LibreCity IV Builder" \
  --kit "$WORK/kit" --python "$WORK/python-linux" --java "$LINUX_JRE" \
  --ndk "$LINUX_NDK" --tools "$LINUX_BUILD_TOOLS" --archive-tools "$ARCHIVE_TOOLS"
```

Use `--catalog` for the public 19-mod picker. It ships only the catalog, checksums and credits. Omit it for a base build without a picker. For personal offline builds, `--modpack "$SDK6/pack/modpack"` can preload the seven sets in `sources.BUNDLED` after verification. Keep those builds private.

On Linux run `"./LibreCity IV Builder" GAME_FOLDER` inside the extracted folder for a headless build. For a headless check on other platforms run the bundled Python with `-I -B -X utf8 app/main.py GAME_FOLDER` from the bundle root on Windows or `Contents/Resources` on macOS. An optional `--home` selects a disposable output and signing directory. Use `--list-mods` to view IDs, `--mods various,interiors` for a custom set, `--mods all` for the entire catalog, or `--no-mods` to remove all overrides. Add `--offline` to disable network transfers and repeat `--import-mods PATH` to supply local archives or directories. Repeat the run to verify reuse. Test a wrong EXE and cancellation with synthetic inputs.

Compare two verified APKs from the same kit with `python3 -B builder/compare.py FIRST_APK SECOND_APK`. It compares the Android payload and allocated native sections. It ignores ZIP compression, signatures, compiler comments and the ELF build ID.

The generated APK is signed locally. For distribution, include the [component notices](../notices/README.md) and corresponding dependency sources. On macOS sign the finished app after adding the notices. Keep the APK, signing identity, working files and local logs private.
