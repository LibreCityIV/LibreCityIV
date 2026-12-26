<img src="site/mark.svg" width="100%" alt="LibreCity IV">

# GTA IV on Android ARM64

LibreCity IV is an experimental native port of Grand Theft Auto IV. We want to keep the weight of the cars, the muted light and the way a busy street reacts to the player. The first goal is to **play the original campaign offline, keep your progress and hold 30 FPS after warm-up** on a Galaxy Z Fold8.

**No public ARM64 APK.** You need your own PC Complete Edition 1.2.0.59. [Earlier releases](https://github.com/LibreCityIV/LibreCityIV/releases) are for Winlator. The [native port](ARCHITECTURE.md) uses static recompilation and translates Direct3D 9 to Vulkan through DXVK.

[По-русски](docs/ru.md) · [Project plan](RECOMP-PLAN.md#first) · [Fold8 results](fold8/evidence/README.md#lab) · [Build guide](docs/build.md) · [Contribute](CONTRIBUTING.md)

## What works on the Fold8?

**The first mission and both cold loads passed on one build.** On [the M1 control](fold8/STATUS.md#lab-first-save), we drove Roman home from a new game, restarted with only the new autosave, saved at the bed and restarted with only that manual slot. We could still walk after returning from the home screen. Two [repeat drives](fold8/STATUS.md#lab-control) each had one 50 ms gap in 5,100 display intervals.

**A separate build completed a 21-minute drive.** It covered 8.27 km. We measured 29.999 displayed FPS over 1,240.99 seconds, with 33 gaps over 49.9 ms in 37,229 intervals. The worst gap was 149.68 ms. Surface temperature reached 44.8 °C, just 0.2 °C below the stop limit. The audio underrun counter rose during the drive. [Settings, earlier failures and limits](fold8/STATUS.md#lab-21).

## What comes next?

[Milestone M2](RECOMP-PLAN.md#first) asks which changes improve sustained play at the same quality. The long drive used **Low textures** and two experimental switches. [High textures restored nearby road detail](fold8/STATUS.md#lab-visual) in a separate check. The [first short drive on High](fold8/STATUS.md#lab-high) held 30 FPS. We still need repeat sessions at that quality and checks of audio and input response. The test profile keeps Clip Capture off. Full campaign coverage, the episodes and other devices are still ahead.

[Motion & Physics](fold8/evidence/motion.md) studies what IV already does when a foot reaches a curb, a punch is dodged or part of a prop breaks away. These are separate Mac experiments. The control build keeps the original gameplay. [Rain gusts and footstep ripples](fold8/mods/README.md) remain optional and off by default.

## Try a check without the game

With Git and Python 3.10+ on macOS or Linux, run this from the repository root.

```sh
python3 -B tools/check.py
```

[Choose a first test](CONTRIBUTING.md) · [Developer log](fold8/STATUS.md) · [Project site](https://librecityiv.github.io/LibreCityIV/) · [Credits and permissions](notices/README.md)

Inspired by [haha2345/gta4-recomp](https://github.com/haha2345/gta4-recomp). Unofficial and independent of Rockstar Games and Take-Two.
