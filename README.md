<img src="site/mark.svg" width="100%" alt="LibreCity IV">

# GTA IV remaster for Android ARM64

LibreCity IV is an experimental native Android port of Grand Theft Auto IV (GTA 4). We’re improving the engine while keeping Liberty City’s muted light, heavy cars and unpredictable streets.

## Mods

- **Default** · Only fixes that preserve the original look, handling and mission logic. The curated set is still in development.
- **Optional** · Local rain gusts and footstep ripples in puddles have separate switches. Both are experimental and off by default. [Try a scene or propose a mod](fold8/mods/README.md).

## Engine

We use [static recompilation](ARCHITECTURE.md) to run the PC Complete Edition on ARM64, with DXVK translating Direct3D 9 to Vulkan. Our first performance target is a steady 30 FPS on a warm Fold8. The [current milestone](RECOMP-PLAN.md#first) covers save recovery, reproducible builds and reliable measurement of display gaps and energy use. An [early Fold8 build](fold8/evidence/README.md) completed the first mission and reloaded both save types after restarts.

**No public ARM64 APK.** Playing requires your own compatible PC copy. [Older releases](https://github.com/LibreCityIV/LibreCityIV/releases) are for Winlator.

[Project site](https://librecityiv.github.io/LibreCityIV/) · [Contribute](CONTRIBUTING.md) · [Project plan](RECOMP-PLAN.md) · [Build](docs/build.md) · [По-русски](docs/ru.md)

Inspired by [haha2345/gta4-recomp](https://github.com/haha2345/gta4-recomp). [Credits and permissions](notices/README.md)
