<img src="site/mark.svg" width="100%" alt="LibreCity IV">

# GTA IV on Android

LibreCity IV is a native port of GTA IV for Android phones and tablets. We recompile the PC game's x86 code for ARM64 and translate Direct3D 9 to Vulkan through DXVK.

You need your own copy of **GTA IV PC Complete Edition 1.2.0.59**. We test on Adreno A8xx with Turnip.

[По-русски](docs/ru.md) · [Website](https://librecityiv.github.io/LibreCityIV/) · [What's new](CHANGELOG.md) · [Compatibility and build guide](docs/build.md#android-target)

<a id="builder"></a>
## LibreCity IV Builder

**Download** &nbsp; [**↓ macOS 13+ · Apple silicon**](https://github.com/LibreCityIV/LibreCityIV/releases/download/builder-v0.1.0/LibreCity-IV-Builder-macOS-arm64.zip) &nbsp; [**↓ Windows x64**](https://github.com/LibreCityIV/LibreCityIV/releases/download/builder-v0.1.0/LibreCity-IV-Builder-Windows-x64.zip) &nbsp; [**↓ Linux x64**](https://github.com/LibreCityIV/LibreCityIV/releases/download/builder-v0.1.0/LibreCity-IV-Builder-Linux-x64.tar.gz) &nbsp; [Release 0.1.0 · SHA-256](https://github.com/LibreCityIV/LibreCityIV/releases/tag/builder-v0.1.0)

- **Mods** — extract the archive and open Builder. Six of 19 mods are selected by default. Change the selection or clear it.
- **Game folder** — select your GTA IV folder. Builder checks GTAIV.exe and downloads the selected mods. Some require a visit to the author’s page.
- **APK** — Builder compiles and signs the app on your computer. Transfer your game files to Android separately.

[Setup and file locations](builder/README.md) · [Mod catalog and credits](builder/MODS.md)

<a id="progress"></a>
## Engine changes

- **Vulkan** — bundled Turnip and enabled persistent Mesa and DXVK shader caches. The final pass handles screen rotation.
- **ARM64 NEON** — NEON compares four shader registers at a time. D3D9 tracks the changed ranges to skip redundant work.
- **Materials** — fixed depth writes carrying over between materials.
- **World streaming** — replaced a 10 ms polling loop with a data-ready signal. Fixed a deadlock between overlapping world queries.
- **Text** — extended character table handling from 512 to all 2,344 entries, including Cyrillic.
- **Fullscreen resume** — moved audio restart to a background thread so the first fullscreen frame appears sooner after leaving the menu.

<a id="lab"></a>
## Android benchmarks

<img src="site/arm64.svg" width="49%" alt="CPU time per displayed frame in two pairs of drives, down from 73.55 to 65.81 ms and from 72.81 to 66.57 ms"> <img src="site/ps12.svg" width="49%" alt="One post-processing pass went from 25 texture samples to 3">

- **ARM64 code** — reduced memory traffic for x86 registers. CPU time per displayed frame fell by 10.5% and 8.6% in two pairs of drives.
- **Post-processing** — cut texture samples from 25 to 3 in one pass. Its output matched pixel for pixel in six frames across daylight and rainy night scenes.

[Test conditions](CHANGELOG.md#lab) · [Fullscreen resume timings](https://librecityiv.github.io/LibreCityIV/results.html#resume)

<a id="weather"></a>
## Optional weather effects

<img src="site/gusts.svg" width="49%" alt="A gust bends rain across part of a street"> <img src="site/ripples.svg" width="49%" alt="Ripples spread from a footstep in a puddle beside a curb">

- **Local gusts** — wind changes the direction of rain in one part of a street at a time.
- **Footstep ripples** — ripple placement accounts for foot contact, the slope of the ground and the edge of the puddle.

<a id="mods"></a>
## Community mods

Builder verifies the selected mod files and packages them in the APK. On first launch the app installs them separately from the original GTA IV files.

- **FusionFix 5.1.2** — includes the shared archive of models, textures and animations. Builder leaves out the ASI plugin and shaders.
- **Various Fixes 2.5** — fixes map geometry, collisions and object placement while keeping the original pedestrian reaction distances.
- **City details** — select Project Glass for storefronts, More Visible Interiors for rooms behind windows and Better Tree LODs for distant trees.

Earlier Android builds also ran FusionFix’s CHSS soft shadows, SMAA, volumetric fog, sun shafts and ambient occlusion. We fixed night shadows, a dark stripe on car bodies and blotches on Lombank windows.

[Mod credits and Android tests](fold8/mods/README.md#community)

<a id="roadmap"></a>
## Roadmap

| Stage | Goal |
| --- | --- |
| **Now** | Reduce CPU load and heat on long drives. |
| **Next** | Reduce stalls while streaming the city with High textures. |
| **Later** | Support more mobile GPUs and Vulkan drivers. |

[Full plan](RECOMP-PLAN.md#milestones) · [Test results](fold8/evidence/README.md) · [Weather effects](fold8/mods/README.md) · [Architecture](ARCHITECTURE.md) · [Contribute](CONTRIBUTING.md)

Inspired by [haha2345/gta4-recomp](https://github.com/haha2345/gta4-recomp). Unofficial and independent of Rockstar Games and Take-Two. [Credits and permissions](notices/README.md)
