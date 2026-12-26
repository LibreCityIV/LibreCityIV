<img src="site/mark.svg" width="100%" alt="LibreCity IV">

# GTA IV on Android ARM64

**An experimental remaster of the PC Complete Edition, built through static recompilation.** We want to keep the weight of the cars, the muted light and the way a quiet street can turn into a mess in seconds. The first job is to make the original game run reliably on a phone.

**For developers and testers.** There is no public ARM64 APK. [Downloads through v0.5.0](https://github.com/LibreCityIV/LibreCityIV/releases) belong to the retired Winlator installer. Playing requires your own compatible copy of GTA IV.

[Start contributing](CONTRIBUTING.md) · [Roadmap](RECOMP-PLAN.md) · [Measurements](fold8/evidence/README.md) · [По-русски](docs/ru.md)

## A drive home with Roman

On a Galaxy Z Fold8, an early build completed *The Cousins Bellic* with a controller, dialogue and radio. After two cold starts, the game loaded the new autosave and then the manual save on its own. [See the 31 checkpoints](fold8/evidence/iv-mission.csv). We still need an independent repeat on the current code.

**Why work on frame pacing first?** Two short drives on earlier builds looked similar by average FPS. The gaps between frames told a different story.

| Fold8 · 30 FPS cap | Average FPS | Display intervals over 49.9 ms |
| --- | ---: | ---: |
| Android ARM64 | 29.56 | 69 of 2,013 · 3.43% |
| Winlator 150 | 29.99 | 25 of 2,047 · 1.22% |

One drive per build, with different traffic and speed. [How we matched 40 windows and where the comparison falls short](fold8/evidence/README.md). We have yet to demonstrate an advantage over Winlator.

## Try it without the game

With Git and Python 3.10+ you can reproduce the table and test the tools on synthetic inputs. No phone, Android SDK or extra Python packages required. [See the latest automated checks](https://github.com/LibreCityIV/LibreCityIV/actions/workflows/checks.yml).

```sh
git clone https://github.com/LibreCityIV/LibreCityIV.git
cd LibreCityIV
python3 -B tools/check.py
```

- **First contribution** · [Pick a small issue](https://github.com/LibreCityIV/LibreCityIV/contribute) or [report your result](https://github.com/LibreCityIV/LibreCityIV/issues/new/choose). A failed check with the first error is useful.
- **Port developers** · [Prepare the sources](upstream/README.md), [follow the Android build](docs/build.md) or reuse the [frame and save checks](fold8/checks/README.md).
- **Modders and artists** · [Describe one scene](fold8/mods/README.md) where a detail breaks the illusion. What should happen there, and what must stay the same?

The plan is a restrained default set of fixes, individually selectable extras and engine improvements tested against the original. [The first design test is a wet street](ENGINE-PLAN.md).

## Credits

[ln-sergey](https://github.com/ln-sergey) started LibreCity IV and directs the project. OpenAI Codex helped implement it. The foundation is [haha2345/gta4-recomp](https://github.com/haha2345/gta4-recomp) and its [contributors](https://github.com/haha2345/gta4-recomp/pulls).

Unofficial and independent of Rockstar Games and Take-Two. [MIT](LICENSE) covers original LibreCity IV contributions. [Upstream and third-party terms](upstream/README.md) apply separately. No game files, generated game code, saves or mods are included.
