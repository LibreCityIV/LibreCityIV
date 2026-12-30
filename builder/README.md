# LibreCity IV Builder

Open **LibreCity IV Builder** on Apple Silicon or Windows x64. Choose the folder containing `GTAIV.exe`, or its parent if the game is in `GTAIV`. Click **Show APK in folder** after verification.

- Use the original **PC Complete Edition 1.2.0.59** with both episodes and at least 3 GB of free work space. The source folder stays read-only. The installed Builder works offline.
- The APK targets Android ARM64, API 29 or later. This configuration uses a recent ARM CPU and Turnip for Adreno A8xx. Compatibility with other devices is unverified.
- Game data stays outside the APK. For the base game, place the verified `GTAIV.exe`, `common`, `pc` and `movies` in the application's external `files/game` folder. Place the original CE Social Club DLL in `files/support` with its original name. The release app checks the library and imports it into private storage on launch. No device transfer is performed by this version.

The package ID is `org.librecityiv.android`. The app uses separate storage from development builds. Keep the **identity** folder private. Back up the entire folder before moving computers. The local signing key and its password share your user account's filesystem protection.

| Desktop | Private output folder |
| --- | --- |
| macOS | `~/Library/Application Support/LibreCity IV Builder` |
| Windows | `%LOCALAPPDATA%\LibreCity IV Builder` |

## Prepare a private build

Use the [Mac developer environment](../docs/build.md) and Python 3.11+. Keep all output outside Git. Set `WORK`, `DEPS`, `ANDROID_HOME`, `ANDROID_NDK_HOME`, `JAVA_HOME` and `FOLD8_TURNIP_SO` as in the build notes. The NDK must be r28c. Use the pinned pcrecomp helper under `$WORK/pcrecomp`. No personal game files are needed to prepare the common kit.

```sh
python3 -B builder/test_builder.py
python3 -B builder/prepare.py --dest "$WORK/kit" --deps "$DEPS" \
  --turnip "$FOLD8_TURNIP_SO" --pcrecomp "$WORK/pcrecomp" --version 2
python3 -B builder/python_dist.py "$WORK/python-mac" mac
python3 -B builder/bundle.py --target mac --out "$WORK/LibreCity IV Builder.app" \
  --kit "$WORK/kit" --python "$WORK/python-mac" --java "$JAVA_HOME" \
  --ndk "$ANDROID_NDK_HOME" --tools "$ANDROID_HOME/build-tools/35.0.0"
```

Use a new kit directory and increase `--version` for updates. Supply `--kotlin "$WORK/app/kotlin"` to reuse verified compiler JARs offline. The common kit holds the Android frontend and the unlinked native inputs selected by CMake. The desktop app validates the installation, generates and compiles the private portion with precise ordered accesses, checks all 47,333 functions, links, signs and verifies the APK. A successful build replaces the prior result only after those checks.

For Windows, prepare an x64 JRE 17 with keytool, the [Windows NDK r28c](https://dl.google.com/android/repository/android-ndk-r28c-windows.zip) and [Build Tools 35.0.0](https://dl.google.com/android/repository/build-tools_r35_windows.zip). Point the variables below at their extracted roots. Create both bundles on the Mac. The native Windows launcher is cross-compiled with the Mac NDK.

```sh
python3 -B builder/python_dist.py "$WORK/python-win" windows
python3 -B builder/bundle.py --target windows --out "$WORK/LibreCity IV Builder" \
  --kit "$WORK/kit" --python "$WORK/python-win" --java "$WIN_JRE" \
  --ndk "$WIN_NDK" --tools "$WIN_BUILD_TOOLS"
```

For a headless check run the bundled Python with `-I -B -X utf8 app/main.py GAME_FOLDER` from the bundle root on Windows or `Contents/Resources` on macOS. An optional `--home` selects a disposable output and signing directory. Repeat the run to verify reuse. Test a wrong EXE and cancellation with synthetic inputs.

Compare two verified APKs from the same kit with `python3 -B builder/compare.py MAC_APK WINDOWS_APK`. It compares the Android payload and allocated native sections. It ignores ZIP compression, signatures, compiler comments and the ELF build ID.

These are private, unsigned desktop bundles. The generated APK is signed locally. Review [component permissions](../notices/README.md) before publishing any desktop distribution. Keep the APK, signing identity, working files and local logs private.
