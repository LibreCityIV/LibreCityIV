# LibreCity IV Builder

This repository contains the Builder source. To prepare the desktop app for Apple Silicon or Windows x64, see [Prepare a private build](#prepare).

Open **LibreCity IV Builder**. Keep the defaults or open **Mods** to select a set. Choose the game folder, then **Show APK in folder** when verification finishes. The source folder stays read-only. Once the selected data is cached, builds work offline.

- **PC input** · Complete Edition 1.2.0.59, 17,425,752 bytes, SHA-256 starting `9432ec0c4cf0`. Builder checks the executable and its PE layout. It can find an original copy under a Steam or Rockstar installation, including a renamed backup. The same version number can identify different binaries.
- **Space** · Allow 9 GB free for a first build with defaults or 12 GB with the full catalog, plus any manually downloaded archives.
- **Android** · ARM64, API 29 or later. This configuration uses a recent ARM CPU and Turnip for Adreno A8xx. Compatibility with other devices is unverified.
- **Device files** · Place the verified executable as `GTAIV.exe`, plus `common`, `pc` and `movies` under the app’s external `files/game` folder. Place the original CE Social Club DLL in `files/support` with its original name. Game files stay separate from the APK. No device transfer is performed.

The package ID is `org.librecityiv.android`. The app uses separate storage from development builds. Keep the **identity** folder private. Back up the entire folder before moving computers. The local signing key and its password share your user account's filesystem protection.

| Desktop | Private output folder |
| --- | --- |
| macOS | `~/Library/Application Support/LibreCity IV Builder` |
| Windows | `%LOCALAPPDATA%\LibreCity IV Builder` |

## Mods for GTA IV

The private catalog contains 19 third-party mods. Defaults include the shared model, texture and animation archive from FusionFix 5.1.2, Various Fixes 2.5, Clothing Props Fix, Ray’s Shirt, Statue LOD and Better Tree LODs. FusionFix’s ASI, shaders and mission scripts are excluded. Various Fixes keeps IV’s original pedestrian reaction distances by omitting `ShockingEvents.dat`. Roads, vegetation, higher-resolution textures, console variants and interiors are optional. The three shared interior files have separate versions for each combination of Various Fixes and More Visible Interiors.

The [source and credit list](MODS.md) separates bundled files, direct downloads and browser downloads. Builder checks the local cache, the game’s `update` folder and matching archives in Downloads. Missing FusionFix and Various Fixes files come directly from the authors’ GitHub releases. The first download is about 2.5 GB. For Nexus Mods, open the listed pages and save the archives to Downloads. Builder checks them automatically. You can also select files or an extracted folder, or continue without the missing mods. Archives from other versions may fail the checksum check.

The APK includes only the selected data. On first launch the app verifies and installs it into private storage. Allow about 1.61 GB extra on the device for the defaults or 2.68 GB for all mods. To change the set, rebuild and install the new APK over the existing one. **Clear all** removes the previous collection on the next launch. Episodes use their original assets. The desktop app can reuse the verified ARM64 library when only the selection changes.

<a id="prepare"></a>
## Prepare a private build

Use the [Mac developer environment](../docs/build.md) and Python 3.11+. Keep all output outside Git. Set `WORK`, `DEPS`, `ANDROID_HOME`, `ANDROID_NDK_HOME`, `JAVA_HOME` and `FOLD8_TURNIP_SO` as in the build notes. The NDK must be r28c. Use the pinned pcrecomp helper under `$WORK/pcrecomp`. No personal game files are needed to prepare the common kit.

```sh
python3 -B -m unittest discover -s builder -p 'test_*.py'
python3 -B builder/prepare.py --dest "$WORK/kit" --deps "$DEPS" \
  --turnip "$FOLD8_TURNIP_SO" --pcrecomp "$WORK/pcrecomp" --version 3
python3 -B builder/python_dist.py "$WORK/python-mac" mac
python3 -B builder/bundle.py --target mac --out "$WORK/LibreCity IV Builder.app" \
  --kit "$WORK/kit" --python "$WORK/python-mac" --java "$JAVA_HOME" \
  --ndk "$ANDROID_NDK_HOME" --tools "$ANDROID_HOME/build-tools/35.0.0"
```

Use a new kit directory and increase `--version` for updates. Supply `--kotlin "$WORK/app/kotlin"` to reuse verified compiler JARs offline. The common kit holds the Android frontend and the unlinked native inputs selected by CMake. The desktop app validates the executable, generates and compiles the private portion with precise ordered accesses, checks all 47,333 functions, links, signs and verifies the APK. A successful build replaces the prior result only after those checks.

For Windows, prepare an x64 JRE 17 with keytool, the [Windows NDK r28c](https://dl.google.com/android/repository/android-ndk-r28c-windows.zip) and [Build Tools 35.0.0](https://dl.google.com/android/repository/build-tools_r35_windows.zip). Point the variables below at their extracted roots. Create both bundles on the Mac. The native Windows launcher is cross-compiled with the Mac NDK.

```sh
python3 -B builder/python_dist.py "$WORK/python-win" windows
python3 -B builder/bundle.py --target windows --out "$WORK/LibreCity IV Builder" \
  --kit "$WORK/kit" --python "$WORK/python-win" --java "$WIN_JRE" \
  --ndk "$WIN_NDK" --tools "$WIN_BUILD_TOOLS"
```

For the private 19-mod edition add `--modpack "$SDK6/pack/modpack"` to `bundle.py`. The producer copies only the seven sets in `sources.BUNDLED` and verifies every SHA-256. All other data comes from the user's computer or the authors after selection. No mod payloads are stored in Git. Omitting `--modpack` creates the base build without a picker.

For a headless check run the bundled Python with `-I -B -X utf8 app/main.py GAME_FOLDER` from the bundle root on Windows or `Contents/Resources` on macOS. An optional `--home` selects a disposable output and signing directory. Use `--list-mods` to view IDs, `--mods various,interiors` for a custom set, `--mods all` for the entire catalog, or `--no-mods` to remove all overrides. Add `--offline` to disable network transfers and repeat `--import-mods PATH` to supply local archives or directories. Repeat the run to verify reuse. Test a wrong EXE and cancellation with synthetic inputs.

Compare two verified APKs from the same kit with `python3 -B builder/compare.py MAC_APK WINDOWS_APK`. It compares the Android payload and allocated native sections. It ignores ZIP compression, signatures, compiler comments and the ELF build ID.

These are private, unsigned desktop bundles. The generated APK is signed locally. Review [component permissions](../notices/README.md) before publishing any desktop distribution. Keep the APK, signing identity, working files and local logs private.
