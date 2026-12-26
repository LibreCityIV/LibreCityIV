<img src="site/mark.svg" width="100%" alt="LibreCity IV">

# GTA IV on Android ARM64

LibreCity IV is an experimental native port of Grand Theft Auto IV for **Android phones and tablets**. Our goal is to play the original campaign offline, keep your progress and sustain 30 FPS without losing the weight of the cars or the rhythm of the streets.

[Explore the results](https://librecityiv.github.io/LibreCityIV/) · [По-русски](docs/ru.md) · [Roadmap](RECOMP-PLAN.md#first) · [Build guide](docs/build.md) · [Contribute](CONTRIBUTING.md)

**No public APK yet.** You need your own PC Complete Edition 1.2.0.59. The [current build](docs/build.md#android-target) uses Turnip for Adreno A8xx. The results below cover one test device. Other GPUs and drivers still need testing.

## Can you pick up where you left off?

[![Three launches on one build. Roman reached home. With only the autosave, the apartment appeared after 62 seconds. With only the manual save, it appeared after 69 seconds.](site/saves.svg)](fold8/STATUS.md#lab-first-save)

We kept the apartment and $25 across both restarts. After returning from the home screen we could still walk. A test program supplied input for the first mission. [What we tested and what remains open](fold8/evidence/README.md#lab)

## How long can the game hold 30 FPS?

[![Measured display time. The car got stuck at 8 min 50 s. Two heat stops left 9 min 21 s and 13 min 41 s of measurements. The complete drive recorded 20 min 41 s.](site/drives.svg)](fold8/evidence/README.md#lab)

**One full drive covered 8.27 km in 21 minutes.** The average was 29.999 FPS. Of 37,229 display intervals, 33 exceeded 49.9 ms. The longest lasted 149.68 ms. Surface temperature reached 44.8 °C and audio underruns increased. [Full record](fold8/STATUS.md#lab-21)

**Now testing · M2.** That drive used Low textures and two experimental settings. [High restored nearby road detail](fold8/STATUS.md#lab-visual) and held 30 FPS on [one short drive](fold8/STATUS.md#lab-high). Next we need repeat runs on High with audio and input checks.

## Inside the port

- [Engine](ARCHITECTURE.md) · Static recompilation targets ARM64. DXVK translates Direct3D 9 to Vulkan.
- [Motion & Physics](fold8/evidence/motion.md) · Separate Mac experiments explore missed inputs, foot placement and breakable objects. The campaign keeps the original gameplay.
- [Weather](fold8/mods/README.md) · Wind gusts and footstep ripples remain optional and off by default.

## Get involved

[Report a device test](https://github.com/LibreCityIV/LibreCityIV/issues/new?template=result.yml) with the model, GPU, Android version and active Vulkan driver. Include the first failure if startup stops.

Without the game, you can reproduce the short-drive tables and test save handling. Run this from the repository root with Git and Python 3.10+ on macOS or Linux.

```sh
python3 -B tools/check.py
```

[Choose a first test](CONTRIBUTING.md) · [Developer log](fold8/STATUS.md) · [Credits and permissions](notices/README.md)

Inspired by [haha2345/gta4-recomp](https://github.com/haha2345/gta4-recomp). Unofficial and independent of Rockstar Games and Take-Two.
