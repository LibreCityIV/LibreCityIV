# Where to work

Read the [project plan](RECOMP-PLAN.md) and [project log](fold8/STATUS.md) first.

| Question | Start here | Check |
| --- | --- | --- |
| Which Android devices can run the build? | [APK target](fold8/checks/apk.py), [manifest](android/app/src/main/AndroidManifest.xml), [Vulkan loader](android/app/src/main/cpp/adreno_driver.cpp) | Check the [driver requirements](docs/build.md#android-target) and [tested configuration](fold8/evidence/README.md#lab) |
| Can the last good save survive an interrupted overwrite? | [Slot classification](runtime/win32/iv_slot.h), [writer and recovery](runtime/win32/kernel32_shim.c), [Android import](android/app/src/main/java/com/gta4recomp/FoldSlots.kt) | [Synthetic faults](fold8/checks/save_commit_test.py), then [cold load and retry](fold8/STATUS.md#lab-save-retry) |
| Do input and packet number agree? | [XInput reader](runtime/input/sdl_rp6_input.c), [concurrent test](fold8/checks/xinput_packet.c) | [Separate a host race from a gameplay observation](fold8/STATUS.md#input-snapshot) |
| Did two drives see the same scene? | [Native series](fold8/checks/native_series.py), [matching](fold8/checks/drive_pairs.py), [FrameTracer](fold8/checks/sf_frames.py) | [Read both full and matched results](fold8/STATUS.md#lab-m1-repeat) |
| Is the PC executable supported? | [CE contract](fold8/ce.json), [input validation](fold8/checks/ce.py) | Compare the hash and image layout before attempting a build |
| How does PC code become ARM64? | [Lifter](tools/lift/gta4_lift.py), [lift manifest](fold8/checks/lift.py), [archive](fold8/checks/archive.py) | Preserve x86 registers, flags and call targets. Keep generated files outside Git |
| What can a native module own? | [zlib-ng bridge](runtime/native_overrides/zlib_ng_bridge.c), [NEON overrides](runtime/native_overrides/rage_hotspots_neon.cpp), [comparison harness](fold8/checks/ce_compare.py) | Check [state, lifetime and fallback](RECOMP-PLAN.md#native) across direct and indirect calls |
| Where can loading stall? | [Files and mappings](runtime/win32/kernel32_shim.c), [guest allocator](runtime/core/mem.c), [loader waits](fold8/checks/stream_wait.c) | Trace [a request to its first use](RECOMP-PLAN.md#streaming) and measure time spent waiting by thread |
| What owns launch and shutdown? | [Session](runtime/composition/session.cpp), [Android entry point](android/app/src/main/cpp/jni_bridge.cpp), [runtime targets](cmake/Runtime.cmake) | Exercise cancellation, repeated starts and orderly shutdown |
| Why did the display miss a frame? | [Display intervals](fold8/checks/cadence.py), [Present](runtime/d3d9_bridge/fold8_present.h), [draws](fold8/checks/frame_diff.py) | Separate display timestamps from CPU submission, GPU work and input events |
| What happens in a shadow pass? | [Draw grouping](runtime/d3d9_bridge/fold8_submit.h), [scene classifier](fold8/checks/scene_passes.py) | Check identical output and fallback before comparing time |
| Did the save survive? | [Slot reader](fold8/checks/iv_save.py), [profiles](fold8/checks/profiles.py) | Parsing a header is useful. Loading after a cold start is the decisive test |
| What belongs in the APK? | [Packaging](fold8/checks/apk.py), [native inputs](fold8/checks/native_inputs.py) | Keep the empty fixture, private CE archive and diagnostic builds distinct |
| How can I change the rain? | [Gusts](runtime/weather/rain_gusts.h), [footsteps](runtime/weather/ripple_contacts.c), [controls](android/app/src/main/java/com/gta4recomp/MainActivity.kt) | Check wet and dry ground in the [same scene](RECOMP-PLAN.md#wet-street) |
| What happens after a fall? | [Motion probes](runtime/motion/), [recovery logic](runtime/motion/iv_getup.c) | Keep the original animation and timing as the control |

The Android path runs recompiled functions with an x86 state model, Win32 service shims and a D3D9 bridge through DXVK to Vulkan. The Mac harness supports controlled experiments. A host test cannot confirm the Android driver, sound, touch input, temperature or display pacing.

New modules belong in ordinary source files. Keep the CPU core independent of platform and graphics headers. Use [the boundary check](tools/audit/boundaries.py) after moving includes.
