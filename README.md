<img src="site/mark.svg" width="100%" alt="LibreCity IV">

# GTA IV on Android ARM64

LibreCity IV is an experimental native port of Grand Theft Auto IV for Android phones and tablets. It [recompiles the PC game’s x86 code for ARM64](ARCHITECTURE.md) and translates Direct3D 9 to Vulkan through DXVK.

**No public APK.** The current build requires your own PC Complete Edition 1.2.0.59 and uses Turnip for Adreno A8xx. [Device and driver requirements](docs/build.md#android-target)

[По-русски](docs/ru.md) · [Interactive results](https://librecityiv.github.io/LibreCityIV/) · [Roadmap](RECOMP-PLAN.md#first) · [Build guide](docs/build.md) · [Contribute](CONTRIBUTING.md)

## What the FPS counter misses

[![One drive averaged 29.999 FPS. The median display interval was 33.33 ms and the longest was 149.68 ms.](site/pacing.svg)](fold8/STATUS.md#lab-21)

On a 21-minute drive through Liberty City, the longest pause lasted **4.5 times the usual frame interval**. Only 33 of 37,229 intervals exceeded 49.9 ms, so even the 99th percentile stayed at 33.33 ms.

The build used Low textures and experimental frame timing and shader settings. Surface temperature peaked at 44.8 °C. Two earlier builds hit the 45 °C stop limit. [Compare all four drives on the same device](https://librecityiv.github.io/LibreCityIV/#drives)

<details>
<summary>Measured time and stop reasons for each build</summary>

![The car got stuck after 8 min 50 s of measurements. Two heat stops left 9 min 21 s and 13 min 41 s of measurements. The full drive recorded 20 min 41 s.](site/drives.svg)

[Builds, conditions and measurements](fold8/evidence/README.md#lab)

</details>

## What changes on High textures?

At [Hove Beach](fold8/STATUS.md#lab-visual), switching from Low to High brought back the grain of the asphalt, worn paint and lettering. Filtering stayed at 2×. Both settings averaged 30 FPS in [separate 170-second runs](fold8/STATUS.md#lab-high). The full route on High is still untested.

## 3 texture samples instead of 25

When the game selects the centre pixel, an experimental [post-processing shader](fold8/STATUS.md#lab-post) skips 22 redundant samples. The pass matched the original pixel for pixel in three daylight frames and [three rainy night frames](fold8/STATUS.md#lab-wet) with the car parked.

In [two drives](fold8/STATUS.md#lab-blocks), estimated GPU cycles per displayed frame fell 8.2–8.7%. The GPU ran at a lower clock for almost the same time. Battery savings remain unmeasured. The change is off by default.

[Motion & Physics](fold8/evidence/motion.md) covers a separate set of Mac experiments on missed inputs, foot placement and how the engine chooses which part of an object a punch hits.

## Reproduce a measurement

With Git and Python 3.10+ on macOS or Linux, compare short drives from the published data. No game files or device required.

```sh
python3 -B fold8/evidence/report.py --lab
```

[Run all source checks](CONTRIBUTING.md) · [Report a device test](https://github.com/LibreCityIV/LibreCityIV/issues/new?template=result.yml) · [Test log](fold8/STATUS.md) · [Credits and permissions](notices/README.md)

Inspired by [haha2345/gta4-recomp](https://github.com/haha2345/gta4-recomp). Unofficial and independent of Rockstar Games and Take-Two.
