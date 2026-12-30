# Mods and optional effects

The [Android launcher](#weather) offers two optional weather effects. The [desktop Builder](../../builder/README.md) can package selected data mods for the base game. The [earlier Android tests](#community) also used modified shaders. [Motion and physics](../evidence/motion.md) run in a separate Mac test build.

<a id="weather"></a>
## Two experiments in the Android launcher

Select **GTA IV** in a private build. Under **Engine features**, enable one effect and launch the game. Both start off and require the original weather shaders. The episodes keep their original weather. Clear the switch and relaunch to return to stock.

| Switch | Where to look | What could go wrong |
| --- | --- | --- |
| [Local rain gusts](../../runtime/weather/rain_gusts.h) | Watch rain as wind changes along a street | The entire scene moves at once or rain jumps when the camera turns |
| [Footstep ripples in puddles](../../runtime/weather/iv_ripples.c) | Step into shallow water, then onto dry concrete | The ripple leads the foot, crosses the curb or appears on dry ground |

These are built into the [launcher](../../android/app/src/main/java/com/gta4recomp/MainActivity.kt) and [runtime](../../android/app/src/main/cpp/jni_bridge.cpp). They still need a [matched scene on a phone](../../RECOMP-PLAN.md#wet-street). Without the game, you can test the trace readers with synthetic frames.

```sh
python3 -B fold8/checks/rain_paths_test.py
python3 -B fold8/checks/iv_ripple_draw_test.py
```

<a id="community"></a>
## Community mods in earlier Android builds

The ARM64 builds before LibreCity IV used native adapters for selected mod functions and mounted data archives in a defined order. The original authors created the effects and fixes. Our work covered the ARM64 integration, resource loading, conflicts between packs and rendering fixes on Android. The current source tree does not ship these packages.

| Community project | What we verified in the base game |
| --- | --- |
| [FusionFix 5.1.2](https://github.com/ThirteenAG/GTAIV.EFLC.FusionFix/releases/tag/v5.1.2) · ThirteenAG, Fusion Team and contributors | Ran CHSS soft shadows, SMAA, fog, sun shafts and ambient occlusion. Tested scene depth for ambient occlusion separately. Only selected functions were ported. |
| [Various Fixes 2.5](https://github.com/valentyn-l/GTAIV.EFLC.Various.Fixes/releases/tag/verified_2.5) · Attramet and contributors | The game opened all 30 shared and IV-specific files. We verified all 11 original edits in three merged object definitions alongside 23 interior edits. |

In two Android runs the game also opened these community archives. The checks covered loading and archive order. Individual replacements still need a scene-by-scene check.

| Project | Contribution |
| --- | --- |
| [Project Glass](https://www.nexusmods.com/gta4/mods/845) · DayL | Reflections in shopfronts and glass doors |
| [More Visible Interiors](https://www.nexusmods.com/gta4/mods/910) · Attramet | Interior details visible through windows |
| [Better Tree LODs](https://gillian-guide.github.io/drag-and-drop-archive/) · nidzo | Closer match between trees and distant silhouettes |
| [Restored Graffiti](https://gtaforums.com/topic/1005785-restored-graffiti/) and [Restored Vegetation](https://gtaforums.com/topic/984591-restored-trees-position/) · Attramet | Missing wall art and plant placements |

The game also opened archives labelled `ClothingPropsFix`, `RayShirt` and `StatueLOD`. See the [Builder catalog](../../builder/MODS.md) for sources and credits. The exact releases in those older runs have not been established.

[Community credits](https://gillian-guide.github.io/drag-and-drop-archive/) · [Our rendering changes](../../CHANGELOG.md#early)

The footstep ripples above use IV’s original lighting shader. The earlier FusionFix shader pack replaces that shader, so these results come from different configurations.

## Choosing the default set

- **Default candidates** fix a specific defect, such as a missing collision or flickering seam. Show the original problem and check nearby scenes and missions.
- **Optional mods** change the lighting, vegetation, controls or handling. Give each a switch and document conflicts, performance cost and removal.
- **Engine work** changes how the game schedules frames, renders shadows, streams assets or saves progress. Show a repeatable improvement and preserve a safe fallback.

The Builder supports the shared FusionFix data archive. Its ASI plugin and shaders are excluded. The TSV files here describe the [Reference 150](../evidence/README.md#reference) setup used for earlier comparisons.

[Propose one change](https://github.com/LibreCityIV/LibreCityIV/issues/new?template=scene.yml) with the location, time, weather, action and expected result. For an existing mod, include the author, version and a link to its terms. Leave game files and mod archives out of the report.
