<img src="site/mark.svg" width="100%" alt="LibreCity IV">

# GTA IV on Android

LibreCity IV is a native port of GTA IV for Android phones and tablets. We recompile the PC game's x86 code for ARM64 and translate Direct3D 9 to Vulkan through DXVK.

**No public APK yet.** The test build targets Adreno A8xx and requires your own copy of PC Complete Edition 1.2.0.59.

[По-русски](docs/ru.md) · [Website](https://librecityiv.github.io/LibreCityIV/) · [What's new](CHANGELOG.md) · [Compatibility and build guide](docs/build.md#android-target)

<a id="weather"></a>
## Optional weather effects

<img src="site/gusts.svg" width="49%" alt="A gust bends rain across part of a street"> <img src="site/ripples.svg" width="49%" alt="Ripples spread from a footstep in a puddle beside a curb">

- **Local gusts** — Wind changes the direction of rain in one part of a street at a time.
- **Footstep ripples** — Rings start where a foot touches water and follow the slope and edge of the puddle.

<a id="progress"></a>
## Engine changes

- **Vulkan** — Bundled Turnip and enabled persistent Mesa and DXVK shader caches.
- **Frame delivery** — Moved screen rotation into the final Vulkan pass and added a fresh 60 Hz request when the game resumes.
- **Materials** — Fixed depth writes carrying over between materials.
- **World streaming** — Replaced a 10 ms polling loop with a data-ready signal. Fixed a deadlock between overlapping world queries.
- **Text** — Extended character table handling from 512 to all 2,344 entries, including Cyrillic.
- **Audio** — Fixed a rewind when the game requests playback of a sound already playing.

<a id="lab"></a>
## Optimizations in Android test builds

<img src="site/arm64.svg" width="49%" alt="CPU time per displayed frame in two pairs of drives, down from 73.55 to 65.81 ms and from 72.81 to 66.57 ms"> <img src="site/ps12.svg" width="49%" alt="One post-processing pass went from 25 texture samples to 3">

- **ARM64 code** — Reduced memory traffic for x86 registers. CPU time per displayed frame fell by 10.5% and 8.6% in two pairs of drives.
- **Post-processing** — Cut texture samples from 25 to 3 in one pass. Its output matched pixel for pixel in six frames across daylight and rainy night scenes.

[All changes and test conditions](CHANGELOG.md)

<a id="mods"></a>
## Community mods on Android

We adapted third-party mods for ARM64 in earlier test builds. We fixed night shadows, a dark stripe across the car body and blotches on Lombank windows.

- **FusionFix 5.1.2** — Ran CHSS soft shadows, SMAA, volumetric fog, sun shafts and ambient occlusion.
- **Various Fixes 2.5** — The game loaded all 30 files for the base game. We merged map and interior fixes in three shared files.
- **City details** — Loaded Project Glass and More Visible Interiors for storefronts and interiors, and Better Tree LODs for distant trees.

[Mod credits and in-game checks](fold8/mods/README.md#community)

<a id="roadmap"></a>
## Roadmap

| Stage | Goal |
| --- | --- |
| **Now** | Reduce rendering stalls and heat during long sessions. |
| **Next** | Keep High textures running smoothly on longer drives. |
| **Later** | Support more mobile GPUs and Vulkan drivers. |

[Full plan](RECOMP-PLAN.md#milestones) · [Test results](fold8/evidence/README.md) · [Weather effects](fold8/mods/README.md) · [Architecture](ARCHITECTURE.md) · [Contribute](CONTRIBUTING.md)

Inspired by [haha2345/gta4-recomp](https://github.com/haha2345/gta4-recomp). Unofficial and independent of Rockstar Games and Take-Two. [Credits and permissions](notices/README.md)
