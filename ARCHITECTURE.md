# Where to work

Read the [current decision](RECOMP-PLAN.md#first) and follow its evidence links into the [log](fold8/STATUS.md). Use `python3 -B tools/team.py brief <anchor>` to read one section.

| Question | Start here | Check |
| --- | --- | --- |
| Which game phase issued a draw? | [CE inputs](fold8/checks/ce_cfg.py), [RTTI](fold8/checks/visual_targets.py), [attachment groups](fold8/checks/scene_passes.py), [consumers](fold8/checks/render_graph.py) | Check [list kind and generation](RECOMP-PLAN.md#rage) at execution. Keep ambiguous draws |
| Where does recurring GPU work come from? | [Frame inputs](runtime/d3d9_bridge/fold8_inputs.h), [submission](runtime/d3d9_bridge/fold8_submit.h), [shader variants](fold8/checks/gpu_shader.py) | Separate output parity from uninstrumented timing, then check the [full route](RECOMP-PLAN.md#sustained) |
| Are the two scenes comparable? | [Route](fold8/checks/lab_laps.md), [impact](fold8/checks/lab_impact.md), [display mapping](fold8/checks/sf_frames.py) | Compare event, position, camera, light, traffic, clock limits and actual displays |
| How can I change the rain? | [Gusts](runtime/weather/rain_gusts.h), [footsteps](runtime/weather/ripple_contacts.c), [controls](android/app/src/main/java/com/gta4recomp/MainActivity.kt) | Check wet and dry ground in the [same scene](RECOMP-PLAN.md#wet-street) |
| What happens after a fall? | [Motion probes](runtime/motion/), [recovery logic](runtime/motion/iv_getup.c) | Keep the original animation and timing as the control |
| Is the input supported? | [CE contract](fold8/ce.json), [input validation](fold8/checks/ce.py) | Compare the hash and image layout before attempting a build |
| How does PC code become ARM64? | [Lifter](tools/lift/gta4_lift.py), [lift manifest](fold8/checks/lift.py), [archive](fold8/checks/archive.py) | Preserve x86 registers, flags and call targets. Keep generated files outside Git |
| What can a native module own? | [zlib-ng bridge](runtime/native_overrides/zlib_ng_bridge.c), [NEON overrides](runtime/native_overrides/rage_hotspots_neon.cpp), [comparison harness](fold8/checks/ce_compare.py) | Check [state, lifetime and fallback](RECOMP-PLAN.md#native) across direct and indirect calls |
| Where can loading stall? | [Files and mappings](runtime/win32/kernel32_shim.c), [guest allocator](runtime/core/mem.c), [loader waits](fold8/checks/stream_wait.c) | Trace [a request to its first use](RECOMP-PLAN.md#streaming) and measure time spent waiting by thread |
| What owns launch and shutdown? | [Session](runtime/composition/session.cpp), [Android entry point](android/app/src/main/cpp/jni_bridge.cpp), [runtime targets](cmake/Runtime.cmake) | Exercise cancellation, repeated starts and orderly shutdown |
| Why did the display miss a frame? | [Display intervals](fold8/checks/cadence.py), [Present](runtime/d3d9_bridge/fold8_present.h), [draws](fold8/checks/frame_diff.py) | Separate display timestamps from CPU submission, GPU work and input events |
| What happens in a shadow pass? | [Draw grouping](runtime/d3d9_bridge/fold8_submit.h), [scene classifier](fold8/checks/scene_passes.py) | Check identical output and fallback before comparing time |
| Did the save survive? | [Slot reader](fold8/checks/iv_save.py), [profiles](fold8/checks/profiles.py) | Parsing a header is useful. Loading after a cold start is the decisive test |
| What belongs in the APK? | [Packaging](fold8/checks/apk.py), [native inputs](fold8/checks/native_inputs.py) | Keep the empty fixture, private CE archive and diagnostic builds distinct |

The Android path runs recompiled functions with an x86 state model, Win32 service shims and a D3D9 bridge through DXVK to Vulkan. The Mac harness supports controlled experiments. A host test cannot confirm the Android driver, sound, touch input, temperature or display pacing.

New modules belong in ordinary source files. Keep the CPU core independent of platform and graphics headers. Use [the boundary check](tools/audit/boundaries.py) after moving includes.
