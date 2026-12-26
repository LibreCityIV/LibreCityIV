# Where to work

Read the [roadmap](RECOMP-PLAN.md) and [current status](fold8/STATUS.md) first. Most paths below are relative to the repository root. [Prepare](upstream/README.md) fills in the upstream sources for local inspection.

| Question | Start here | Check |
| --- | --- | --- |
| Is the input supported? | [CE contract](fold8/ce.json), [input validation](fold8/checks/ce.py) | Compare the hash and image layout before attempting a build |
| How does PC code become ARM64? | [Lifter additions](tools/lift/), [lift manifest](fold8/checks/lift.py), [archive](fold8/checks/archive.py) | Preserve x86 registers, flags and call targets. Keep generated files outside Git |
| What owns launch and shutdown? | [Session](runtime/composition/session.cpp), [Android changes](upstream/edits/android/app/src/main/), [runtime targets](cmake/Runtime.cmake) | Exercise cancellation, repeated starts and orderly shutdown |
| Why did the display miss a frame? | [Display intervals](fold8/checks/cadence.py), [Present](runtime/d3d9_bridge/fold8_present.h), [draws](fold8/checks/frame_diff.py) | Separate display timestamps from CPU submission, GPU work and input events |
| What happens in a shadow pass? | [Draw grouping](runtime/d3d9_bridge/fold8_submit.h), [scene classifier](fold8/checks/scene_passes.py) | Check identical output and fallback before comparing time |
| Did the save survive? | [Slot reader](fold8/checks/iv_save.py), [profiles](fold8/checks/profiles.py) | Parsing a header is useful. Loading after a cold start is the decisive test |
| What belongs in the APK? | [Packaging](fold8/checks/apk.py), [native inputs](fold8/checks/native_inputs.py) | Keep the empty fixture, private CE archive and diagnostic builds distinct |

The Android path runs recompiled functions with an x86 state model, Win32 service shims and a D3D9 bridge through DXVK to Vulkan. The Mac harness supports controlled experiments. A host test cannot confirm the Android driver, sound, touch input, temperature or display pacing.

New modules belong in ordinary source files. Keep the CPU core independent of platform and graphics headers. Use [the boundary check](tools/audit/boundaries.py) after moving includes. The [upstream directory](upstream/README.md) explains how to contribute edits to existing imported files.
