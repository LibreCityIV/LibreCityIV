# Mods and optional effects

The [current IV campaign tests](../../RECOMP-PLAN.md#first) leave these switches off. Mod compatibility and new effects are deferred. [Motion & Physics](../evidence/motion.md) is a separate study on Mac.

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

## Choosing the default set

- **Default candidates** fix a specific defect, such as a missing collision or flickering seam. Show the original problem and check nearby scenes and missions.
- **Optional mods** change the lighting, vegetation, controls or handling. Give each a switch and document conflicts, performance cost and removal.
- **Engine work** changes how the game schedules frames, renders shadows, streams assets or saves progress. Show a repeatable improvement and preserve a safe fallback.

The [selector for third-party mods](../../RECOMP-PLAN.md#city) is planned. Work on FusionFix compatibility is experimental and separate from this build. The TSV files here describe the [Reference 150](../evidence/README.md#reference) setup used for earlier comparisons.

[Propose one change](https://github.com/LibreCityIV/LibreCityIV/issues/new?template=scene.yml) with the location, time, weather, action and expected result. For an existing mod, include the author, version and a link to its terms. Leave game files and mod archives out of the report.
