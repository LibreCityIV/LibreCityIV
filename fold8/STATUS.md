# Project log

[Project plan](../RECOMP-PLAN.md) · [Device evidence](evidence/README.md) · [Tests](checks/README.md) · [Active issues](https://github.com/LibreCityIV/LibreCityIV/issues)

This log records observations and [device rules](#device-rules). See the [current milestone and next decisions](../RECOMP-PLAN.md#first) for priorities.

<a id="lab-wave-accum"></a>
## 31 December 2026 · Wave gain on the integrated High road

Fold8 USB Lab3 High 2040×1540. Private `0138668`, APK SHA-256 `e94fe7a7af29bf56cb6414f01496863d95e12b54173e249a9923e6558a0a90d1`. Runtime diagnostic `0f38d25` on [C](#lab-integrated-road) with its contact training, WVP and mixer. Same Turnip, PS12, R32, Z24, navigation wake, reserve, absolute sleep and profiler. `r4gate57` armed one wave trial. Stock path outside sampled quartets. The alternative keeps eight-sample block and store order, reuses a proven constant gain and retains the original ramp for other rows. A fifth call witnesses gain separately.

* 19,426 groups through call 5,038,412 at 190.109 s. All 77,704 timed calls had 512 × 2 shape. No FPCR change. Fixed gain in 29,743/38,852 audited rows. Across 14,558 mixed quartets the means were 587.52/487.96 ns. B/A 0.831 by totals, 0.8145/0.8163 by order. Median of 24 chronological blocks 0.808, ordered positions 7 and 18 at 0.789/0.841. Identical paths within 2,430 AAAA and 2,438 BBBB quartets gave 1.006/1.011. Timer estimate 63.46 ns. At that call rate the difference scales to **2.64 ms/s** of local elapsed time or 0.088 ms per 30 Hz interval. No measured whole-process, power or fidelity gain.
* 100 road windows at 39–855 m. 5,099 displays at 30.000 FPS with no replacements or intervals over 49.9 ms, max 33.334 ms. GPU 7.347 million cycles, process/Render 47.35/9.94 ms per display. All 122 DMA reports had depth 7–10, startup underruns 7→7, no new ordering errors, deadlocks or AL errors. This build lacks [separate stale and refill counters](#lab-dma-observed). SKIN 31.6→38.4 °C peak, status 0. Both guards, clean F10 and guest exit, settings, slot set, prior profiles and reference 150 verified.
* Host ARM64 replay matched in 3,341 cases under two modes. Preserve row dependencies on overlapping inputs. Only the standalone change `5df62a6` merits the next integrated comparison with fresh DMA checks. Keep this instrumented APK out of timing baselines. Revert that one change for the stock loop.

<a id="r4-foot-two"></a>
## 31 December 2026 · Cold walk from the second mission save on Mac

Core used an isolated copy of the [verified new slot](#lab-return-west) from Lab3 only. Discarded the first read after a release check failed. A fresh guarded read passed all checks with the original settings, saves and reference 150 unchanged. Three exclusive cold Mac Visual sessions with Scenarios helper `88c53fa`, separate copies, physical input off, no actor task or teleport. The route follows the live pose and camera with the ordinary left stick through nine waypoints.

| Input | Guest time | Path | Outside | Guest P1 reads | Active packets seen |
| --- | ---: | ---: | ---: | ---: | ---: |
| Neutral | 44.984 s | 0.017 m drift | Timeout | 5,404 | 0 |
| Walk | 21.566 s | 33.623 m | 13.765 m | 2,564 | 285/285 |
| Repeat | 22.880 s | 34.483 m | 13.723 m | 2,748 | 292/292 |

Both walks descended about 4.12 m and stopped within 0.29/0.11 m of the target. All 124/120 sampled guest reads in the final second were neutral. Counters remained two passed and zero failed, slot bytes unchanged. Restored all six bench sources and the stock binary. This establishes repeatable control in these Mac scenes only. For Android require a cold neutral control and a walk on the same slot with verified guest input and unchanged progress.

<a id="lab-shadow-counters"></a>
## 30–31 December 2026 · Long shadow switches resolve the counter windows

Fold8 USB Lab3 High 2040×1540. Private `95fd62e`, APK SHA-256 `fdc2dcfc2524581d7c1f0ea80f9d4c7256c4ad847058e7f7af10b353a4f4d19d`. Same DXVK, training and settings as [the short switches](#lab-shadow-timing). Turnip, PS12, absolute sleep, reserve, navigation wake and profiler. No special R32/Z24, watch, batch or readback. A sends all draws. B pays for testing and drops confirmed commands after state preparation. Every B frame in both real runs dropped at least one. Keep all misses and first uses.

After 108 warm-up Presents, 10 AB then 10 BA pairs, 102 Presents per letter. Reverse all measured labels for `boxba102`. With `boxaa102` both labels preserve A. All three recordings had 4,188 aligned rows each. Added bracketed process CPU and boot clocks after every third Present. Use windows 12, 14, …, 90 without shifting or fitting. The combined actual-display and meter spans, including clock uncertainty, left at least 17 Presents before and 27 after in every letter, passing both the six and twelve checks. Queue depth and hardware counter update delay remain unknown.

| B minus A | 54 same | 55 forward | 56 reversed |
| --- | ---: | ---: | ---: |
| Displays on fixed grid, A/B | 1,016/1,019 | 1,021/1,021 | 1,024/1,019 |
| GPU Mcycles per display, raw totals | +0.023 | −0.264 | −0.052 |
| First / second half | +0.057/−0.009 | −0.281/−0.246 | +0.026/−0.126 |
| Equal duration at 30 Hz | +0.049 | −0.261 | −0.086 |
| Active GPU ms per display | −0.124 | +0.019 | +0.217 |
| Active MHz | +2.53 | −10.58 | −4.82 |
| Cascade time per Present, ms | +0.056 | −0.321 | −0.169 |
| RT0 to Present, ms | −0.062 | +0.035 | +0.018 |
| Cascade CPU, ms | +0.123 | +0.094 | +0.113 |
| Render CPU, ms | +0.182 | +0.092 | −0.009 |
| Process CPU, ms | +0.564 | −0.470 | −0.508 |

**Coverage.** Over 2,040 measured B Presents each, `r4gate55/56` dropped 562,691/595,309 commands confirmed on the command stream, 19.75/19.97% of submitted shadow triangles. At goal 2 only 17.14/14.92%. Scanned 35,873,862/36,497,274 bytes, no cap. GPU counters use the interior grid, CPU and pass times use all letters. Excluding six Presents at both ends of each letter still gave +0.083/+0.097 ms cascade CPU. Pass times include waits.

**Smaller effect after inversion.** Equal weight across the two runs gives −0.158 GPU Mcycles per display. Initial draws on the grid varied by −3.33/+0.09% before removal. Three pairs supplied 58% of the forward difference. Performance flagged a risk of scene imbalance before inversion. At the same grid indices the median distance along the route differed by 12.2 m, maximum 86.4. Six moving window pairs matched the same visit within 10 m, 3 m/s and 10° throughout. Five also matched draws, states and constants within 5%, windows 14, 16, 66, 68 and 70. All five favored B on cycles, 8.159 → 8.034 per display in millions, with +0.274 ms active and −7.90 MHz. At 2.5% load tolerance only three remained, −0.078 Mcycles. No independent proof of lower process cost, energy or heat. Keep original shadows. Reopen for cheaper testing or broader savings at the same fidelity. Restore both original clears on a separate integrated build before testing sustained play.

**Where eligibility falls.** Performance identified and Core verified 989,827 of 990,702 losses between layout and ready at goal 2 across both measured B arms. There the test covered 33.55% of triangles and removed 16.10%. At 700 m and beyond, 1,093 B Presents covered 17.26% and removed 7.17%. The counters combine many causes. Check [reused allocations](#lab-alpha-samples), dirty ranges, locks, prefix changes and transformations separately. Retain every unproven draw.

**Full recordings.** `r4gate54/55/56`, 5,099/5,099/5,100 intervals. Gaps over 49.9 ms 3/0/1, maxima 116.46/33.57/54.17 ms. All three same-path gaps were in window 57 with one replaced buffer at the longest gap. No replacements in 55 or 56. The gap in 56 was in A at window 42. Each of 123 DMA reports per run kept the starting underrun and stale counts (2/1/7 per run), depth 7–10. Live start → peak SKIN 29.6→38.0, 30.4→38.5 and 30.7→38.4 °C. Status zero. F10 closed all three, slots unchanged, profiles and settings restored, leases released.

<a id="r4-stream-cost"></a>
## 30 December 2026 · Decompression work during motion

Rechecked the [six 251 Hz High profiles](#r4-role-cost) on their original builds. Of 4,316 retained samples with nearest visible guest function `00D99B60`, all had `00D99EB0` above it. The decompressor leaves were `inflate_fast_neon` (3,905), `zng_inflate_table` (168) and `inflate` (93). This estimates 0.542 ms of CPU per display over 30,597 display intervals. Sampling and stack coverage limit attribution.

Grouped starts of Present by actual display window. Both surrounding drive polls had to reach 0.65 m/s to count as moving. In 333 windows with every start moving, 3,823 decompressor samples in 16,986 display intervals give about 0.897 ms per display. In 172 windows with no moving starts, 102 in 8,774 give 0.046 ms. All other windows kept in the total, including the drive that lost motion. Only one of six display gaps over 49.9 ms contained such a sample. Check repeated inputs, lifecycle, memory and first use before changing the [streaming path](../RECOMP-PLAN.md#streaming). No evidence of a blocking dependency here.

RAGE checked two Mac transitions. In the second, 1,773 streams ended in 22,843 calls. 1,709 reached the observed loader and consumer. Of 760 reused destination addresses, 759 had changed contents. A simulated 128 MiB cache could cover 0.187/0.214% of decompressor CPU in the two runs. An unbounded cache reached 3.93% at 952/954 MiB. Keep zlib-ng and current allocation. Revisit for close repeats on the road or a faster decoder.

<a id="r4-query"></a>
## 30 December 2026 · The observed EVENT results retire a ring entry

RAGE on the [Mac technical bench](#r4-mac-sessions), one transition. 3,445 Issue calls, all EVENT, no OCCLUSION created. All 3,443 reads went through `00DB5A20 → 00DB6330` two Presents later, none through `01268E40`. Independent native EVENT probes were already ready without FLUSH in 1,148/1,148 checks. CE tests showed that S_FALSE, an error and S_OK with TRUE all released the bit. Only S_OK with FALSE slept and retried.

Keep the original bridge for this test. Replacing the result alone would leave the CE handling of S_FALSE intact. Reopen for a live delayed result, resource hazard or visibility consumer. The transition cannot certify completion on Fold8 or other scenes.

<a id="lab-shadow-timing"></a>
## 30 December 2026 · Shorter cascades, longer work after them

Fold8 Lab3 High 2040×1540. Same signed `44070b2`, training, Turnip and controls as [the two replicas](#lab-shadow-box), without readback or either special clear. The profiler, four cascade clocks and RT0 to Present phases stayed active. `r4gate52` (`boxaa36`) sent all original draws. `r4gate53` (`box36`) used A original, P prepare and test, B also suppress commands after state preparation. Bounds persist across arms. After 108 warm-up Presents, 15 pairs of 216, alternating ABBPPA and APPBBA with 18 Presents per letter. All 3,240 timed rows matched independently by frame, 1,080 per arm. Unknown buffers kept their original draws.

| Mean per Present, ms | Same path B−A | Real A | P | B | B−A | B−P | P−A |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Cascades | −0.068 | 8.768 | 8.758 | 8.536 | −0.232 | −0.222 | −0.010 |
| RT0 to Present | −0.050 | 24.667 | 24.722 | 24.688 | +0.021 | −0.034 | +0.055 |
| Previous Present to RT0 | +0.054 | 8.673 | 8.613 | 8.637 | −0.036 | +0.023 | −0.059 |
| Consecutive GPU Present markers | +0.004 | 33.339 | 33.335 | 33.325 | −0.015 | −0.010 | −0.004 |
| Cascade CPU | +0.006 | 3.737 | 3.903 | 3.908 | +0.170 | +0.005 | +0.166 |
| Render CPU | +0.091 | 11.407 | 11.535 | 11.525 | +0.118 | −0.010 | +0.128 |

B removed 355,753 of 1,643,041 indexed commands, all confirmed on the command stream, and 185,297,810 of 770,698,529 triangles (24.04%). Every B frame had a removal. On 524 B Presents at goal 2, 18.35% of commands and 22.45% of triangles. P found 352,873 eligible commands and sent all originals. Cold scans charged 23,223,276 bytes in P and 13,085,922 in B. No cap or missing pass.

**Local change only.** Cascades B−A improved in 13/15 pairs. Outside the cascades RT0 to Present grew by 0.253 ms. Whole RT0 to Present changed by −0.106 and +0.148 ms by order. Excluding three Presents after each switch gave +0.050 ms overall and excluding three on both sides gave +0.108 ms. Cascade CPU increased in 13/15 pairs. These GPU times include waits. All 63 interior meter windows mix paths. The estimate for replacing 25 percentage points of A with B moved from −0.051 to −0.012 GPU Mcycles per display when accounting for the previous window. The same change on identical paths moved +0.008 to −0.079. No clean GPU, heat or player benefit established.

**Outcome and recovery.** Both drove 100 windows. Timed sections covered 73.36–746.87 and 74.42–712.62 m. 5,099/5,098 display intervals, 2/0 gaps over 49.9 ms, maxima 108.15/33.34 ms. Launch to peak 34.9→40.1 and 34.6→40.2 °C, status ≤1. DMA queue 8–10 with underruns and stale pulls both fixed at two in all 123 reports each. Clean F10 and unchanged slots on both. The first restored and released normally. The second stopped at the idle check after clean exit, before returning the original settings directory. The first validation failed. A fresh idle lease checked the protected baselines and all four settings against the previous copy. It restored the original directory with its identity intact, confirmed the profile and slots, then recovered all three verified tables. Prior installs and reference 150 unchanged. Diagnostic use only. The next preflight stopped before installation.

**Next test.** Private `95fd62e`, same DXVK and archive, only the game library changed inside the payload. Pin windows 12, 14, …, 90 after the same request and 108 warm-up. Ten AB pairs then ten BA, 102 Presents per letter. Require counter intervals to lie inside one mode with at least six Presents on each side. Check twelve separately. Include CPU, active time and clocks. Virtual labels on 14 historical drives with seven offsets gave apparent changes up to 0.198 Mcycles per display. These 98 placements overlap. Preserve both orders and invert the labels across repetitions. Drop the probe and keep the original paths if the result cannot be distinguished. Restore the unpatched bridge and DXVK outside diagnostics.

<a id="lab-shadow-box"></a>
## 30 December 2026 · Native bounds removed complete shadow draws on both views

Fold8 Lab3 High `r4gate51`, private `44070b2` with Graphics `2cf5e07`, APK SHA-256 `d407a9ecd9ee3120e624765cddb6726f36d05ae6970c0fcaa076019023259dde`. Same trained archive and two road ranges as [the indexed comparison](#lab-shadow-span). Turnip, PS12, navigation, reserve, absolute timing, profiler and `boxcheck`. Both special clears off. Original game draws unchanged. In a separate replay DXVK retained state preparation and removed flagged indexed commands before submission. One local box per native vertex buffer for the first verified prefix, with a matching index range. Any further lock invalidates it. Unknown state keeps the original.

| Present and distance | Indexed | Program / layout / ready | Triangles ready / total | Commands removed / CS confirmation | Triangles removed | Cold scans / bytes charged |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 3433 · 324.74 m | 1,668 | 1,479 / 1,147 / 1,145 | 560,649 / 769,942 | 371 / 371 | 218,550 (28.39%) | 798 / 12,617,058 |
| 3729 · 406.95 m | 1,669 | 1,364 / 1,096 / 1,096 | 492,695 / 752,720 | 298 / 298 | 153,749 (20.43%) | 352 / 5,400,402 |

No scan cap hit. R32F, depth, stencil and reduced atlas matched in all eight cascades. Coverage was smallest in the fourth cascade (12.04/6.22% of its triangles). Readback coincided with the two longest display intervals, 454.01 and 398.86 ms. Adjacent Present starts at those probes were 440.69 and 397.96 ms apart. Across the 100 measured windows, 5,080 displays, nine gaps over 49.9 ms and three replacements. Keep the readback trial out of timing.

`r4gate50` stopped after installation at 35.3 °C before starting IV. The settings copy was restored. The next preflight verified the installation, protected copies, profile, slots and both sets of settings. `r4gate51` started at 34.0 °C, peaked at 40.0 °C and status 1. DMA queue 8–10 with the same five stale pulls in all 122 reports. Clean F10, unchanged slots, isolated settings restored and lease released. This qualifies a timed experiment only. Restore the unpatched bridge and DXVK for the original cost.

<a id="r4-effect-cost"></a>
## 30 December 2026 · Separate effect binding from constant writes

Revisited the same [six 251 Hz High profiles](#r4-role-cost). Demangled ARM64 C++ symbols with the LLVM tool's `--no-strip-underscore` option on Mac, matching the Android libraries by build ID. Reconciled all 56,188 native game-library leaves with a visible guest frame by profile, role and nearest guest. This includes the D3D9 bridge. Of these leaves 2,553 landed in `grc_effect_bind_common`, 1,881 in `gta4_native_grc_effect_apply_pass` and 1,778 in `grc_set_texture_and_samplers_impl`. Together they represent about 0.809 CPU ms per display over 30,597 display intervals. The separate float setter and dirty-bank flush had 4,062 and 1,800. These are disjoint sampled locations on earlier builds. RAGE is testing whether entire binding operations can be avoided while preserving texture calls, state and publication.

**Host result.** On Mac Visual wheel and transition, at least one tracked input differed on 89.18% and 76.26% of adjacent pass repeats. After texture calls and epoch handling all twelve sampler words matched on 90.70% and 96.66%. Single-register writes accounted for 98.89% and 99.80% of float updates. RAGE `feb0e7a` retained guest writes and the ordered loop on a miss. Median saving inside apply-pass was 7.59 µs per Mac interval with a −2.67 µs same-path contrast, favorable in 47/70. Core reproduced the aggregate. Keep the original calls. No dedicated Fold8 run for that scale.

<a id="lab-high-combined"></a>
## 30 December 2026 · The combined CPU package reached 44 °C at 17:17

Fold8 Lab3 `r4gate49`, IV CE High 2040×1540. Same [C as the short roads](#lab-integrated-road) `a9c835d`, APK SHA-256 `445fbf310acdbefe978f4fa82c0e73c873f71268188c8c1227ef8060dd9fa5a2`. Trained K, mixer and WVP, Turnip, PS12, R32, Z24, navigation, reserve, absolute timing, profiler and `lap21`. Both fast clear counters reached 122,880. No draw or CPU trace. The first cooling check at 30.4 °C preceded staging. Launch guard 30.6, motion 33.4, then 39.1/40.7/42.5 °C at 5/10/15 minutes. All 102 sparse supply samples gave USB alone and status 4. They establish neither continuous supply nor energy.

**Prediction first.** Compared with both [third turns](#r4-late-turn), the same 10/12 locations matched through window 513 (+877.109 s). Missed 568–569, longest common stretch seven. With 5% work tolerance the two matches covered different sets of six windows each. Core and Performance independently recorded no comparable forecast before analyzing the exit. The early input reproduced exactly in the full record. Comparing first moving windows at goals 4 and 5, earlier peak rises including stops were +0.77/+0.65/+0.60 °C against the preceding six windows. The fourth approach had already risen 1.18 °C by the stop. This last value is partial.

| Actual displays | Seconds | Intervals | FPS | Gaps over 49.9 ms | GPU Mcycles / display | Render CPU ms / display |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| All 608 windows | 1,033.57 | 31,007 | 30.00 | 2 | 7.665 | 11.913 |
| Full windows from 300 s | 737.80 | 22,134 | 30.00 | 1 | 7.839 | 12.610 |
| From +841.4 s to stop | 197.20 | 5,916 | 30.00 | 0 | 8.630 | 13.883 |

Both long intervals were on goal 2, 50.000 and 66.621 ms. Both request and reported readiness followed the nominal slot. No replacement. The 101 complete process blocks through window 606 covered 30,906 intervals, 159,064 ticks and 51.467 ms per display. No process estimate for the remaining 101 intervals. Windows 595–600 on the fourth approach to goal 4 averaged 4,673 draws per Present, 11.06 GPU Mcycles, 16.53 Render and 68.59 process CPU ms per display. Both CPU ceilings were low on the last 99 windows. Peak RSS 2,088 MiB, swap ≤14.64 MiB. All 547 DMA reports had queue depth 7–10, underruns stayed at seven, no out-of-order, deadlock or AL error. The longest drive poll gap was 269 ms.

**Where the work accumulates.** Of 43.365 billion GPU cycles in windows 510–608, 26.107 billion (60.2%) were on goal 2 and 8.904 billion (20.5%) on goal 4. In full blocks of visits 3 and 4 to goal 2, both 2,754 displays, 7.460→8.232 Mcycles per display at 292→323 active MHz with 25.554→25.525 active ms. Reducing the excess in 589–600 to the level of 583–588 and 601–606 would equal 0.234 Mcycles and 0.964 process CPU ms per display spread across 511–606. This scale estimate assumes identical cost elsewhere. Scene and clocks differ. Check the long section and heavy entry separately.

**Failed sustained test.** Live SKIN first reached 44.0 °C at +1,037.15 s, status 2. The stricter host guard ended the trial. F10 closed the guest cleanly, slots unchanged, isolated settings restored and lease released. After cooling to 34.9 °C the separate preflight confirmed the APK, four settings, profile and slots, previous installations, system configuration and reference 150. No completed route or temperature plateau. No matched A/C thermal claim. Keep corrected RET as control. Change the workload before another long C attempt.

<a id="r4-warm-display"></a>
## 30 December 2026 · Compare the first and last complete warm visits

On the [first long High](#lab-repeat-high), `r3low02`, the first complete approach to goals 4–6 started at 231 s. Keep the original route test (55 moving pairs). For [display comparisons](checks/lab_laps.md) use the first and last visits starting after the 300 s warm-up, here visits two and three. No filtering by frame time. Match 57 of 71 and 72 disjoint windows, 18/22/17 by goal. The allowed drive origin spans 9.323 ms. No selection changed across that range.

Both sides gave 2,907 distinct displays in 96.9 s, no replacements, no interval over 49.9 ms, maximum 41.667 ms. The reported ready-to-display p95 was 18.322 and 18.074 ms. The third field can reflect queue time. Input delay remains open. Five long intervals elsewhere in the warm section still count. A halted drive cannot qualify through a selected subset.

<a id="r4-gbuffer-instances"></a>
## 30 December 2026 · Different instances behind the late PS3 draws

Core and RAGE matched earlier PS3 draws in the same four-target pass on four [High captures](#lab-alpha-samples) from `r4gate11/12`. Require the same VB, IB, offsets, stride, base, minimum, start, vertex and primitive counts and shader identities. Of 1,502 late draws, 361 matched. Of those, 199 passed samples and 162 had zero. The latter account for 22,757 of 397,222 zero-result triangles, at most 0.49% of frame primitives using only the MRT and cascades as denominator. Of the zero-result triangles, 360,390 had c39.x = 1 and no earlier PS3 mesh match. In that group 141 of 999 draws passed samples. All use depth tests and writes with LESS_EQUAL. The four live views lack VS c0–3.

RAGE identified the same 676-byte tree program in group 3 on Mac. In one native sequence all 860 later mesh matches belonged to groups 7/8 and differed in VS c0–3. Groups 4/6 accounted for 6,794 late draws with c39.x = 1 and no mesh match even across programs. The engine already issued no geometry for 4,214 entity commands, 3,698 without the selected material group and 516 after sphere checks. Synthetic CE showed state changes even with an empty packet. Keep the lists. RAGE is testing whether live indexed positions can independently exclude a meaningful share in groups 4/6. These scenes cannot identify a Fold8 clip or its cost.

**Clip test.** On two later Mac transition runs RAGE checked 21 and 22 sampled intervals respectively. Setting W = 1 in the projection falsely excluded 17,475 triangles per interval. With the actual XYZW projection, one box plus the behind-camera check agreed with individual vertices for groups 4 and 6 on the second view, 5 of 79 draws or 5,213 of 39,827 triangles. Across four PS3 programs one box covered 7.61% of all MRT triangles. Four sub-boxes with a common plane covered 13.74% versus a per-vertex check at 15.05%. Most of this opportunity preceded the first tree. Keep the original until the cost of the shadow test is known. A separate MRT trial needs exact outputs including depth and stencil. The Mac scene cannot establish High coverage.

<a id="r4-return-view"></a>
## 30 December 2026 · A junction during the return chase

Scenarios `b00dbcb` [selected the first crossings](checks/roman2_scene.py) by geometry on the recorded return. No filtering by outcome, separation or speed. The six previous return records never reached the descent. The outward stall had no return. One complete [west2](#lab-return-west) example with neither fast clear enabled.

| Section | Poll frame bounds | Path and elapsed time | Paired observations | Nearest sampled pursuers | Draws / Present | Render CPU ms / Present |
| --- | --- | --- | --- | --- | --- | --- |
| Descent | 14109–14315 | 110.42 m, 6.867 s | 7 | 44.6 m | 3231.8 | 11.199 |
| Junction | 14315–14862 | 58.58 m, 18.233 s | 25 | 3.8 m | 3552.1 | 11.481 |

Core checked the original profiler in half-open ranges. There were 206 and 547 successful Present calls on the same thread, with no pause. Shifting both boundaries forward one frame gave 3235.4 and 3551.8 draws, 11.210 and 11.493 ms. Maneuvers changed from 4 to 30, 29, 4, 31 and 4 at the junction. Sparse observations can miss up to 1.099 s there. Keep this as a separate campaign scene. No display timings or GPU cost from those frame numbers. A comparison needs another traversal, camera, light, route and workload checks.

<a id="lab-return-west"></a>
## 30 December 2026 · IV counted a second mission and wrote a fresh autosave

Fold8 USB Lab3 High 2040×1540. `0171f52`, Scenarios `7952542` on [the brake test](#lab-return-stop), APK SHA-256 `7297a41c6465577c4a563e22dbcff26e35b5f9677cdf1228ce42dcded20f342e`. One ordinary P1 reverse arc, now requiring the car's forward X component ≤ −0.80 before braking and after neutral. Same 15 m, 10 s, rear checks, brake limits and stock 24/2 task. No writes to mission state. The first attempt `r4save07` failed `cab-stalled` before reaching the changed step. The outward taxi traveled 12.76 m in 78.1 s with the last 72.6 s inside 0.1 m. Frames continued. No fresh save. Peak SKIN 39.2 °C, status 0. Kept the failure and repeated once from the same template to reach the new step.

In `r4save08` the arc took 5.233 s and 13.51 m over 57 observations. Peak speed 3.46 m/s. Of 45 rear checks, 39 were clear and six found only the same taxi. Eleven brake observations included one repeated pose with RT released and one waiting poll. Neutral handoff at 0.35 m/s facing (−0.862, −0.506). The sampled task stayed at type 4 for the first 20 m. Closing 5 m toward the depot took 8.100 s with minimum observed separation 6.4 m, compared with 10.667 s and 4.5 m previously. Across the next common street section the observed gap grew from 32.3 to 74.8 m. Maneuvers 29–31 occurred later. This single pursuit cannot establish reliability or attribute the difference solely to the turn.

In 946 return polls the taxi covered 746.34 m. The game reached the depot, showed a pass at cleanup and returned control. Stat 253 advanced from 1 to 2 with 254 unchanged at 0. A previously empty slot acquired a stable two-mission save and the copied one-mission save stayed identical. The initial host check incorrectly required zero steering throughout the mission after entry. Offline replay of all 4,584 rows required full left only on each matching approved probe, zero steering otherwise, neutral before handoff and every existing outcome and slot check. Fifteen negative controls failed as expected. Peak SKIN 41.0 °C, status 1. Both tests exited cleanly and restored the isolated template, settings and reference 150.

**Cold attempts.** Each launch copied only the new save into a separate Lab profile. In `r4save09` the apartment door and radar returned after both menu selections and loading. The bright arc fraction was 0.45 on all 30 subsequent screen samples. The original apartment detector required >0.80. This is a HUD measurement, not a health value. In `r4save10` the two menu selections and the same scene were present, but no loading screen was classified. Both reached the route deadline before the read-only request. No progression credit. Peak SKIN 38.0 and 38.7 °C, both status 0. Clean exits, identical slots and verified restoration.

**Cold confirmation.** For the same save only, require both IV selections, a recognized loading frame and three consecutive apartment views with partial arc, radar, scene, door and frame checks. Used the road reader's 250 ms post-selection wait with the original two-second waits after Enter. This accepted the archived view from 09 and rejected the missing transition in 10, eight other launches and 30 perturbed cases. No change to normal route entry. In `r4save11` loading was observed at 32.0 s and the third matching view at 43.3 s. The read-only `stat2` returned 11 samples over 1,033 ms with 253=2, 254=0, one live player in control, no mission, cut or waiting for collision. No steering or movement input. Identical cold profile and single slot before and after the clean exit. Peak live SKIN 35.6 °C, status 0. Restored settings, slots, profile and reference 150. This confirms one new save and independent load on the story build. Repeat on the intended build before promotion. It does not settle the earlier cab stall, sustained performance, player audio or later missions.

<a id="r4-water-history"></a>
## 30 December 2026 · Water reads the previous frame’s texture

Core regrouped all 10,199 [driver frames](#lab-road-passes) by consecutive attachment count and size. The two 1024² targets together exactly reproduce the earlier draw and duration totals for every frame. In 25 High and 35 smaller frames at least one of the three targets had split submissions. Average driver time times the mean busy clock of its window, in estimated Mcycles per Present, includes waits. Target identity across these separate recordings follows shape and order.

| Target | High draws | High / 1224 | Share of High pass estimate |
| --- | --- | --- | --- |
| 1024², two attachments | 22–152 | 0.246 / 0.249 | 3.36% |
| 1024², one attachment | 1 | 0.134 / 0.135 | 1.84% |
| 512², two attachments | 107–212 | 0.193 / 0.184 | 2.63% |

Eight complete [FoldInputs graphs](checks/render_graph.py) from High `r4gate08/10/11/12/16` agreed with a second resource-generation walk. Two more had an unmodelled texture lock and were excluded. All 273 linked consumers of pass 19 used `water.fxc` pixel sampler 1 in pass 28. Pass 20 used `waterTex.fxc` for two triangles each time with no confirmed same-frame reader. Pass 21 had 230 other links. Each frame had 611–964 unresolved sampler uses.

RAGE reproduced the missing history on the isolated Mac. Across three 154-frame wheel records and 1,273 transition intervals, list 16 wrote one texture while reading the previous texture at slot 0. List 15 used that previous texture alongside the fresh reflection of list 17. The two textures swapped on the next frame. List 37 also read the prior 512² result before its replacement. The 157 matched publications in one wheel recording included changes from 86 to 3 and from 3 to 77 in the counters around the camera transition. The queue alone did not determine the next geometry call in the CE checks. These are potential reads, with no pixel coverage guarantee. Keep all three targets. Reopen for proven demand across the swap or a cheaper equivalent producer.

<a id="lab-shadow-span"></a>
## 30 December 2026 · A third and a quarter of shadow triangles in two private replicas

Fold8 USB Lab3 High 2040×1540. `1192560`, Graphics `c3b28a9` on `63faa27`, APK SHA-256 `8a215d636f470061c79d00b1d704bfad1e26bf15ad5f95a80058a9da32e5a395`. Same trained archive and driver as [the previous replica](#lab-xyz-proof), PS12, Turnip, reserve, navigation, absolute sleep, profiler and original live draws. Both clear shortcuts off. In the first attempt `r4gate47` the activity check stopped preparation after installation and before staging settings. No launch or observation. The reservation ended. Confirmed the signed package, unchanged profile, slot, four settings, both protections and reference 150 before using the same installation.

In `r4gate48`, two requests by driving distance captured frames 4,345 and 4,745. The proof requires the referenced index and stride-36 position data. Unknown inputs use the original call. A conservative box over referenced vertices can exclude the entire call by a shared external XY halfspace. The replica uses groups of 32 triangles, skipping whole calls or trimming only leading and trailing groups. Interior gaps remain. Box is a subset of skipped, not an additional reduction.

| Distance | Eligible draws / all | Eligible triangles / all | Box calls / triangles | Skipped calls / triangles | Trimmed calls / triangles removed |
| --- | --- | --- | --- | --- | --- |
| 308.87 m | 1169 / 1888 | 538201 / 961740 | 467 / 265629 | 487 / 284333 | 83 / 38452 |
| 398.23 m | 1044 / 1739 | 398162 / 745000 | 348 / 150779 | 355 / 159454 | 92 / 23301 |

Two readers agreed. All eight passes matched R32F, depth, stencil and reduced atlas with variation checks and all four stripes. Box alone identifies 27.62% and 20.24% of all triangles. Actual removal in the replica was 33.56% and 24.53%. Retained data reached 61,161,508 and 67,584,400 bytes with no refusal. These are diagnostic copies. Check cheaper bounds over the full declared prefix in the real DXVK generation before considering timing. Live SKIN 29.6 → 38.4 °C, status 0. DMA queue 8–10 with no change in counters. Clean exit, settings, slots and 150 restored.

<a id="r4-cascade-lists"></a>
## 30 December 2026 · A model bound can exclude a caster with triangles inside

RAGE on the [Mac technical stand](#r4-mac-sessions), base `68970e7`, with synthetic CE checks from `7097de6`. Both intersection paths returned 15, 14, 12, 8 and 0 across nested rectangles. A zero result can leave an older mask at +62 while publication for other phases continues. Both direct and deferred paths can emit work. Keep [independent phase decisions](#r4-parents).

In six sampled wheel frames, 8,680 indexed draws and 2,420,566 triangles, the local model box would drop six draws in cascade 3 with 64 triangles fully inside XY. Using all recorded spheres at command creation suggested 202 whole commands. Of those, 65 had unknown draws, 49 more lacked containment and 88 passed the geometric checks for 163,202 triangles. Requiring the observed match of the separately rounded XY as well left four commands with 5,556 triangles. Fused reconstruction of XY agreed on 5,030 of 5,030 linked draws compared with 2,687 separately rounded. Neither result proves future generations or other command side effects. Using actual position bounds at the draw identified 895,333 triangles outside in this sample. Verify on the road in full attachments before testing any live omission.

<a id="lab-integrated-road"></a>
## 30 December 2026 · Contact, mixer and WVP together on the road

Fold8 USB Lab3 High 2040×1540. A is the [signed RET control](#lab-lift-use) `1c07e57`. C is `a9c835d`, APK SHA-256 `445fbf310acdbefe978f4fa82c0e73c873f71268188c8c1227ef8060dd9fa5a2`. C keeps the [contact K](#lab-contact-use) training archive of `41baab0` and adds the [mixer](#lab-mixer-live) `272d6f4` and [WVP](#lab-wvp-blocks) `2bec4f7`. Between K and C only the runtime library changed in the payload. On the signed code the two host replays passed 1,656 mixer cases and 254 WVP cases. The WVP replay also matched 171,164 ordered guest accesses. Core checked source transfer and reverse application on both Lab bases and isolated Builder `2224d58`. The latter has no device result.

Fixed order A C C A. Same natural clocks, PS12, R32, Z24, Turnip, reserve, navigation, absolute sleep, profiler and Clip Capture off. No stack sampling, event trace or changes of mode. Core checked the light [road observer](checks/README.md) at 101 boundaries around 100 windows. CPU ms and GPU Mcycles per actual display interval in those windows. Process ticks at 100 Hz, Render thread clock at Present. Temperatures in °C at app start, first motion and peak. Max gap in ms. Full counts cover all 190 s including both ends.

| r4gate | Distance m | SKIN | Process / Render | GPU | Intervals / over 49.9 / max | Full / FPS |
| --- | --- | --- | --- | --- | --- | --- |
| 43 A | 37–846 | 33.9 / 35.8 / 39.4 | 49.529 / 10.653 | 7.335 | 5098 / 2 / 95.69 | 5702 / 29.990 |
| 44 C | 37–861 | 33.9 / 35.7 / 39.4 | 49.284 / 10.504 | 7.370 | 5099 / 2 / 70.77 | 5704 / 30.000 |
| 45 C | 38–982 | 33.5 / 35.7 / 39.3 | 49.533 / 10.609 | 7.335 | 5099 / 2 / 50.00 | 5703 / 30.000 |
| 46 A | 38–887 | 34.0 / 35.7 / 39.3 | 50.449 / 10.956 | 7.408 | 5100 / 1 / 50.00 | 5704 / 30.000 |

Two replaced buffers in 43, one at each long interval. No additional long gaps at the ends. DMA underruns stayed at their initial 2, 2, 7 and 6. Status 0 throughout. The reversed pair missed the 0.3 °C app start target by 0.2 °C. All 18 readings per run showed USB, battery status 4, brightness setting 1 and automatic brightness off. Power draw unknown. All four exits preserved the settings, profile, slots and 150.

**A minus C.** Render and process ms per display respectively. In chronological order of pairs, all windows gave +0.149/+0.245 and +0.347/+0.916. Windows 13–96 gave +0.090/+0.201 and +0.246/+0.803. First twelve +0.472/+0.691 and +0.497/+1.506. Last four +0.409/−0.205 and +2.028/+1.497 with 623 extra draws per Present on A in the latter. The boundary after window 25 lagged by 680–750 ms. It cancels within a continuous block. Dropping 25 and 26 gave +0.150/+0.268 and +0.339/+0.870. Same-code differences on all windows were −0.303/−0.920 on A and −0.105/−0.249 on C.

**Motion.** Across whole windows of the same approach within 10 m, 3 m/s and 10°, 32 and 36 matched. Requiring draws, states and constants per Present within 5% left 18 and 31, giving +0.245/+1.036 and +0.475/+1.835. The process scale of one tick per contiguous block per side was 0.196 and 0.146 ms combined. Both goals 1 and 2 agreed in sign. At 2.5% only 9 and 17 pairs. An exploratory ordered match requiring all six comparisons across four drives left 26 windows for motion, eight at 5% and none at 2.5%. On the eight, the process difference was +0.272 and +2.208 with A/A −1.374. Keep A. The Render result agrees with the previous switch test. The complete process, energy, heat and player benefit remain open.

<a id="r4-mac-sessions"></a>
## 30 December 2026 · Independent Mac diagnostics

Local Mac Visual pilot on `dde84d5` with `447a0a4` and `68970e7`. The first pair with DXVK `1e6fac6222ce` had a Vulkan device loss and was discarded. This library also failed the logical addressing probe. Both libraries passed the simple color test. Reused the [existing Apple change](../tools/macos/apply_dxvk_macos_patch.py) from `0d7e098` and the checked `f197464e0988` library in the separate technical kits. Device loss had also occurred alone. Cause unknown.

All nine transition scenes passed on the updated kits. With two, three and four participants, common host overlap was 42.501, 32.149 and 24.677 s. Peak sampled total RSS was 2,445, 29,882 and 4,856 MiB respectively. During the triple run one participant briefly reported 29,335,008 KiB. Memory pressure stayed normal and swap zero. Retain the anomaly. These are functional checks only.

Use [separate working directories](../tools/macos/RAGE.md), binaries and profiles for six roles. Share at most four unattended diagnostics, with physical pad input disabled. Ordinary sessions retain the exclusive lock. Keep timing and reproduction exclusive. Core verified the three aggregate checksums, active slot limits across processes, isolated pad and visibility fixtures at O2 and under ASan/UBSan. To revert to exclusive operation, set the local capacity to one when idle. Fold8 acceptance remains separate.

<a id="lab-return-stop"></a>
## 30 December 2026 · The taxi completed the brake and lost the chase

Fold8 USB Lab3 High 2040×1540. `r4save06`, `5b5eb86` with Scenarios `6191ae7`, APK SHA-256 `48065bc0865f766e47d0cd0ab33f00c2e1a4438450ad8357d14ed8db06e66572`. Same archived inputs and short reverse arc as [self2](#lab-return-self). In `stop2` a repeated pose and speed under RT would select neutral until fresh reverse motion. Kept the 150 ms brake limit. Of 37 stock probes, 34 were clear and three confirmed exactly one hit on the same live taxi. The arc took 4.267 s and 10.48 m over 48 observations, peak 3.22 m/s. All ten brake observations were fresh. The repeated-step fix did not trigger here.

The original 24/2 task entered maneuvers 31 and 32. With the same live pursuers, separation fell from 25.2 to 4.5 m between 4.367 and 7.667 s after the first return poll. Closing the first 5 m toward the depot took 10.667 s. The taxi later lost separation again. Across 305 return polls it traveled 179.34 m in 30.668 s with 409.13 m left. Of 44 paired observations, cleanup then loss of both flag and count showed stat 253 still 1 and 254 rising from 0 to 1. `FAIL cab-script`. No new autosave, no cold load. Peak SKIN 39.9 °C, status 0. Clean shutdown and verified restoration of the isolated template, slots, settings and reference 150. Check the first street direction and subsequent pursuit separately before another attempt.

<a id="r4-parents"></a>
## 30 December 2026 · Repeated visibility inputs in the two grids

RAGE tested [Mac Visual](#r4-traversal) on `1c7227f` with a private job observer. A Vulkan device loss invalidated the first take. The same binary completed a 42 s transition with 1,272 Present intervals. Sampling whole jobs at nominal stride 16, exclude 118 of 643 small and 261 of 750 large jobs crossing a Present. Within each job compare the parent and view inputs for each LOD call to a FIFO of 16 parents. Only 390 of 19,996 calls on the small grid matched. On the large grid 17,064 of 24,273 matched, including 13,196 immediately preceding matches. Another 150 reused an address with different inputs.

In CE tests, child field +50h changed admission and publication with the same parent inputs. A flag can suppress the arithmetic entirely. Keep both phase decisions, mutations and publication. Reconsider reuse only for a larger proven immutable region. In a separate ARM64 model, inlining just `01268560` and `013C2530` into `01477990` reduced instructions by 1.28–2.98% across eight large jobs, adding 144 bytes of named code. Across 44 jobs the ordered guest accesses matched. Both [signed USE builds](#lab-lift-use) call the two targets directly.

**Trained check.** Recompiled the complete caller unit with each original profile and flags. Both controls reproduced the function bytes and relocations in their USE objects. Forced inlining changed the control flow hash, so discarded that build. Making just the two definitions visible let Clang inline both calls while preserving the original entry bodies. Caller size grew 7,144 → 7,448 and 7,136 → 7,436 bytes. Linked those three trained bodies into the otherwise unchanged synthetic traversal. Across the same 44 jobs in each profile, cold and warm outcomes matched, including ordered guest accesses (112,865 warm per arm), stack, object windows, queues and callback checkpoints. No instruction regression, eight ties. The eight larger jobs saved 1.15–2.63% of modeled instructions and 13.46–23.62% of native stack bytes. This partial model does not measure phone time. Defer a separate drive unless the scope expands.

<a id="lab-contact-use"></a>
## 30 December 2026 · Trained contact searches on the road

Fold8 USB Lab3 High 2040×1540. A and K use the [two signed USE packages](#lab-lift-use) with corrected return publication, A `1c07e57`, K `41baab0`. Separate training. Same Clip Capture off, PS12, R32, Z24, Turnip, navigation wake, reserve, absolute sleep and FoldProfiler. No WVP or mixer change. The only additional observer sampled guest stacks at 251 Hz with no scheduler trace.

**On the road.** 100 windows of 1.7 seconds inside each 190 s drive. Distance in m at either end of the observation. Initial live and peak SKIN in °C, highest thermal status. Count every displayed interval over 49.9 ms. Process ticks cover blocks of six windows and the last four. Render uses the thread clock between Present boundaries. Both CPU times and the GPU meter estimate are per display interval.

| r4gate | Distance | SKIN / status | Intervals / long / max ms | FPS | Process / Render ms | GPU Mcycles |
| --- | --- | --- | --- | --- | --- | --- |
| 38 A | 37.352–736.626 | 34.1 / 39.9 / 0 | 5100 / 0 / 41.67 | 30.000 | 49.972 / 10.915 | 7.551 |
| 39 K | 38.144–843.781 | 34.4 / 40.1 / 1 | 5099 / 2 / 50.00 | 30.000 | 49.914 / 10.797 | 7.400 |
| 40 K | 38.371–769.831 | 34.0 / 40.2 / 1 | 5099 / 3 / 58.31 | 30.000 | 49.337 / 10.617 | 7.528 |
| 42 A | 37.576–872.498 | 34.1 / 39.7 / 0 | 5099 / 4 / 74.93 | 29.994 | 50.308 / 10.803 | 7.393 |

**[Call scope](#r4-call-scope).** Process names were absent from this trace. The first host query required a name and rejected the result. Recovered from the same bytes. Every recorded stack had to match one observed guest process, with its game thread present and the mapped game library matching the sealed build ID. No lost trace packets reported. Excluded the initial display boundary from the denominator and retained all unwind errors in the table. CPU estimate in ms = samples × 1000 / (251 × intervals).

| Run | Samples / unwind errors | Parent | Support / simplex | Children % of parent | Children / remainder / parent ms |
| --- | --- | --- | --- | --- | --- |
| 38 | 64582 / 4249 | 2941 | 1256 / 543 | 61.17 | 1.405 / 0.892 / 2.297 |
| 39 | 64555 / 4256 | 2592 | 1158 / 316 | 56.87 | 1.152 / 0.874 / 2.025 |
| 40 | 63920 / 4356 | 2573 | 1157 / 334 | 57.95 | 1.165 / 0.845 / 2.010 |
| 42 | 65094 / 4376 | 2917 | 1199 / 613 | 62.12 | 1.416 / 0.863 / 2.279 |

Each child was inside `01199040`, never alongside the other. K inlines leaf work, so use inclusive costs for `01153270` and `011A8E40`. In 38 the children had 321 and 246 samples in deeper frames. In 39 and 40 none were deeper. No reported unwind error included these three functions. A lost ancestor is still possible. The samples cannot count actual calls.

**Incomplete control.** Attempt 41 stopped at 152.000 s on goal 2 when IS_CHAR_IN_CAR returned false. The last 18 driving polls had signal zero and speed below 0.4 m/s. The last position was 181 m from the [other goal 2 failure](#lab-wvp-blocks). No common cause established. Excluded the incomplete drive. Verified the clean exit, profile, settings, slot set and reference 150 before repeating A.

**Displayed gaps.** On [the preceding display plus one period proxy](../RECOMP-PLAN.md#measure), six of nine were on time for both requested and reported ready fields. Three were late on both. In 42 one zero-ready record preceded the completed display at +75.204 s, counted once with a 70.78 ms gap. The other three completed drives had zero replacements. Readiness in this table cannot establish fence completion. Audio reports had queue depth 7–10, no increment in the cumulative underrun count and no ordering error, deadlock or backend error. Clean shutdown and recovery on every attempt.

**Cost.** Subtract K from A in both orders. Child share fell by 4.30 and 4.17 percentage points. The combined children cost 0.254 and 0.251 ms less, with 0.019 and 0.018 ms less in the rest of the parent. Including the whole parent gives 0.272 and 0.269 ms less. Process CPU fell by 0.059 and 0.971 ms. Repeating A alone differed by 0.335 ms and K by 0.577 ms. Movement differs and power state was not freshly recorded during these windows.

Same approach, uninterrupted motion, full-window separation at most 10 m, 3 m/s and 10 degrees. Limit differences in draws, states and constants per Present to 5% of the smaller. Ordered one-to-one pairing left 25 and 26 windows. The simplex change was +0.172 and +0.173 ms, support −0.041 and +0.082, parent +0.020 and +0.291. Halving the workload tolerance left 13 and 18, with parent −0.433 and +0.045. No complete process tick block matched. Measure process ticks at each display window next time. Keep K as a local candidate. Whole-process benefit, energy, display tails and sustained heat remain unqualified.

**Other CPU work.** For visibility, reconstructed entry counts in the original [training drives](#lab-lift-use) after LLVM PGO use and at final IR. At the two grid callers combined, 31,338,600 and 32,754,117 calls of `01477990` produced 7,419,287 and 7,894,359 nonzero outputs. Each matched entries to both `014777F0` and `01478680`. Profile totals span startup to shutdown. Runtime found only 0.5–1.5% fewer instructions in the physics chain at `010169B0` for more native stack traffic. Changing channel masks removed the gain from normalization reuse. Keep this chain unchanged.

**Pilot 2 of 2.** Ready at 20:33:34 UTC. At 21:20:09, after 46 min 35 s including the preceding series, selected corrected RET as the control and K for a combined test only. One scripted loss of vehicle, no protective stop. One preventable host read failure on missing process names, resolved without a new drive. Performance reproduced both orders, including opposing results on goals 1 and 2. Core verified the trained builds on Fold8. The next uninstrumented comparison still needs the signed combined candidate. Scenarios supplied `6191ae7`, checked by Core on isolated Lab3 `5b5eb86` on the host.

Together with [the first series](#lab-wvp-blocks), host alternatives and gameplay preparation progressed during the device work. The series had different workloads and no control for organization. Keep independent ownership, first-use tests on actual inputs and one prepared next step. Retire the planning percentages and elapsed-time exercise.

<a id="r4-traversal"></a>
## 30 December 2026 · Bound two small candidates before changing the engine

**Visibility.** Repeated RAGE `7097de6` in [the host check](checks/rage_visibility.py) against the original CE on both grid paths. With the same child and distance 10, parent positions 150/250/10 produced submit, skip and submit. The consumer reread the object after publication. The 8192 limit applies at a cell boundary and admitted two records starting at 8191. Preserve the traversal stamp, consumer reads and phase decisions.

Inside one `01478680`, the synthetic phase sequence could reuse two corner transforms at `014934E0`. Matrix, bounds, bank and cancellation cases distinguish input reuse from the mask. Only serial outcomes were checked.

**[Mac Visual](../tools/macos/RAGE.md).** Integrated the optional visibility hooks and reader from `f10a93a` and `1c7227f`. The first transition selected approximately 1/16 of visits with a deterministic sequence per thread. Of 39,735 selected visits, 48 crossed a Present boundary. The rest had 27,983 zero, 11,704 single and no repeated nonempty preparations. The initial full wheel had 114,422 / 7,649 / 0 for nonempty preparations but eight empty calls prevent the same conclusion for all entries.

In the complete dual-counter takes both actual entries and nonempty preparations gave **448,279 / 187,718 / 0** on transition and **113,616 / 7,665 / 0** on wheel. Excluded 2,051 and 33 crossed boundaries respectively. All nonempty cases used grid A. The zero-stride controls confirm instrumentation and scene checks only. Excluded an early take missing its CSV and a separate Vulkan device loss. The harness now flushes before exit and rejects device loss both live and on replay. Core verified the four local aggregate digests, counts, native mock under O2 and sanitizers and host tests. No Fold8 timing inference. Keep the original path and seek repeated work over the full traversal.

**Lighting.** Repartitioned [the full High driver trace](#lab-road-passes) from `r3low11`. All 5,099 starts had a separate 2040×1540 two-attachment single draw after the last five-attachment part. Geometry, total draws and time through reduction reconciled. Even eliminating the entire first interval would account for 0.11023 estimated Mcycles per Present (1.505% of grouped elapsed time including waits). The trace alone cannot identify PS34, surfaces or fusion eligibility. Graphics matched synthetic HDR, depth and stencil on software Vulkan, but a Fetch4 counterexample preserved HDR and changed depth at 3,140,060 pixels. Keep this pair separate on device. Reopen for proven wider savings with exact depth, stencil and consumer order.

<a id="lab-wvp-blocks"></a>
## 30 December 2026 · WVP cost across the entire render interval

Fold8 USB Lab3 High 2040×1540. Private `b6c7fbe`, APK SHA-256 `4ef1e623a10f2057711effc11f3a2872d57d64e7b81458c10d076aa2572e6071`. Runtime `2bec4f7` on [the integrated mixer](#lab-mixer-live), same PGO, Turnip, R32, Z24, PS12, navigation, reserve, absolute sleep and FoldProfiler. Kept the [whole-drive display count](#lab-wvp-road). Removed the call-level timers and checks from that test.

**Design.** A uses the original two updates, B the paired update. After 144 warm-up intervals, 54 ABBA and 54 BAAB cycles of 12 Present intervals per letter. Flip exchanges A and B. Same keeps A throughout. All 36 phases occur 72 times on each side. Compare A minus B in ms per Present interval. Positive means lower CPU for B. Columns give all 2,592 intervals per side, 2,265 after skipping the initial triple and one after each nominal change, then 1,944 after skipping the first triple of each letter instead. No dropped records or fallbacks. Process CPU was read every third Present. Its boundaries differ slightly from the render-thread reads.

| r4gate | Calls A / B | Render CPU ms | Process CPU ms | Largest workload imbalance |
| --- | ---: | ---: | ---: | ---: |
| 34 same | 12,604,328 / 0 | −0.022 / +0.010 / −0.022 | +0.097 / +0.248 / +0.120 | 0.119% |
| 35 pair | 6,335,168 / 6,346,441 | +0.234 / +0.216 / +0.219 | +0.360 / +0.238 / +0.255 | 0.183% |
| 37 flip | 6,132,642 / 6,130,896 | +0.275 / +0.282 / +0.311 | +0.356 / +0.274 / +0.375 | 0.140% |

The workload check includes calls, draws, states, hits and constants. In the two real orders the mean Render difference is +0.255 ms, with +0.249 and +0.265 in the two exclusions. The process differences are +0.358, +0.256 and +0.315 ms. Average backend elapsed difference −0.230 ms vs −0.002 ms CPU. The mean gap between Present starts changed by +0.040 ms. Earlier same-code schedule shifts reached 0.13211 ms Render. The same-path process sensitivity estimate was about 0.41 ms for the mean of two orders. Neither bound is a confidence interval. During 34 an unrelated host archive check imported an ADB serial lookup. Separated the checker from device modules and repeated it offline. No background correction was subtracted.

**Display and route.** Whole drives, counting intervals above 49.9 ms. Initial live SKIN for 34, 35, 37 was 34.5, 33.2 and 33.2 °C. 34 had 5,704 displays, 1 gaps and a 50.00 ms maximum. 35 had 5,701 displays, 4 gaps and a 120.62 ms maximum. 37 had 5,703 displays, 2 gaps and a 91.55 ms maximum. In 35 a 65.25 ms gap between submissions with 55.65 ms backend elapsed time occurred near the longest display gap. Another pair of display misses shared a nearby 55.28 ms submission gap with 35.38 ms Render CPU. Display and submission are asynchronous. Preserve these tails without assigning them to a particular letter.

Attempt 36 stopped at goal 2 after 176.399 s with `road-blocked`. The last 298 observations all reported signal 0 and spanned less than 0.025 m per axis. The route ended before the 5,328th interval. No completed report. Restored, verified and repeated the same flip schedule. Peak live SKIN across all four attempts 39.8 °C, peak status 0. Clean F10, isolated settings, profile and slots restored, reference 150 protected.

**Decision.** Render CPU improved by 2.08% and 2.52%, with the same sign after both exclusions. The process estimate stays inside the sensitivity band. Keep the paired path for an uninstrumented comparison on corrected returns. Do not infer more displayed frames, process efficiency or thermal margin. Revert to the ordinary setters independently of the mixer.

**Target check.** Core applied the [LUT mixer](#lab-mixer-proof) and paired setter together to isolated indexes at `1c07e57`, `41baab0` and the local Builder trial `2224d58` on `92f57e8`. All three passed the Apple Silicon mixer and WVP sanitizer tests. Reversing both patches recovered each exact tree. This tests source compatibility only. The installed owner build and main are unchanged.

**Pilot 1 of 2.** The signed comparison and checked reader were ready at 20:21:35 UTC. Core decided at 20:47:31, 25 min 56 s later. One scripted standstill, no temperature or owner stop. The preventable issue was an automatic device lookup in an archive check. It was isolated and the check repeated offline. The next comparison was ready on the host at 20:33:34, with the two USE inputs separately verified. No organizational conclusion from one series.

<a id="r4-mask-use"></a>
## 30 December 2026 · A strict mask matched the two trained ARM64 bodies

Host only. Used the [two signed USE builds](#lab-lift-use), verified library build IDs and text sections and substituted the 736-byte ordered candidate in emulation. For each, the 218 direct cases, 16 worker paths and four already stamped objects matched. 19,263 ordered guest accesses included 18,003 inside the mask and 10,281 grid reads. Checked registers, stack, ESP during accesses, clearing and publication. All six expected direct branches in the [two parent paths](#r4-call-scope) remained present. These inputs are constructed.

One-cell near / far instruction counts changed from 215 / 215 to 177 / 176. At 32×32 they changed from 5,581 / 5,576 to 5,447 / 5,446. Real extent frequencies and time are unknown. Even scaling the whole earlier mask share by the one-cell instruction difference suggests about 0.09 ms per display. Leave the mask unchanged until a broader visibility result or measured demand justifies a switch.

<a id="r4-list-future"></a>
## 30 December 2026 · Empty sprite banks do not close a texture lifetime

**Host decision.** Preserve PS11. In the [CE list test](checks/rage_lists.py) from RAGE `7070ef3`, two banks × two DrawScene modes × 13 continuations start with empty banks and the same write. A subsequent request can bind a new version after a scene, or the prior version without that scene, with an invalid scene, before the next write or via a direct viewport call. Reusing the same tick can leave an earlier request active. Camera selection happens at execution. The CPU examples use synthetic state and stubbed GPU operations. [One observed reader](#r4-front-replay) confirms the frame crossing only.

Both banks rejected admission 129 into a ring of 128, yet END extended the prior tail. The scene callback appeared under a G-buffer marker with the expected state and serial. Verify successful admission, publication epoch and command bounds before assigning cost to a phase.

**Coverage.** With the actual program signatures, shifting the synthetic full quad one pixel left 256 of 65,536 pixels unchanged despite the expected primitive count. Rechecked Graphics `f514575` in `09c03c6` on ten archived High frames from r4gate08–12 and 16. Eight resolved two additional full-size depth views each, two remained unsupported at a texture lock. In frame 2582 after draw 2960, the [lifetime reader](checks/render_graph.py) counted 37 later draws, 14 active slots with another known parent and 12 active slots of unknown identity. Reacquisition proves a parent through its actual getter. A native token alone cannot do so. Last use, complete coverage and the next frame remain open.

<a id="r4-call-scope"></a>
## 30 December 2026 · Separate the whole contact search from visibility preparation

Recounted the [six 251 Hz High profiles](#lab-surface-data) against matching libraries, excluding reported unwind errors. Of 17,059 samples in `01199040`, 7,011 included `01153270`, 3,629 included `011A8E40` and 6,419 included neither. No overlap or child outside this parent. The two children represented 60.2–63.8% of the parent across runs and an estimated 1.24–1.52 ms per display. Compare their joint share and absolute cost, the remaining parent and the whole process on the [two trained USE builds](#lab-lift-use). Preserve display tails and check for changed stack coverage or inlining.

In the same profiles `01476CA0` had 27,642 samples. Only 3,705 included the mask `01475E40` (about 0.482 ms per display), 2,062 with `01475CB0`, 897 with `01475D70` and 746 with neither. Checked direct calls in both signed USE builds. The paths through `01479400` and `01479260` each reached the separate 320-byte mask body, with a call to each 644-byte helper. These stacks leave repetition and sharing between visibility phases unproven.

<a id="lab-return-self"></a>
## 30 December 2026 · The rear probe detected the taxi itself

Fold8 USB Lab3 High `r4save05`, `b918430` with `0feba72` and a marker receipt, APK SHA-256 `fe1ad530bef0f6a4a6393f63d0809ec83670c8b86e1ed874a9d7f59e8b0b2c5d`. Same archived campaign build inputs as [line2](#lab-return-line). `self2` returned to the [short arc](#lab-return-arc). The stock query ran once per rear check. It reported 33 clear and three occupied. On all three hits the observed callback and CE counter agreed on exactly one object, the current live taxi. Unknown identity or another object still stops the maneuver. This identifies the three hits in this run only.

39 decisions over 3.909 s, 10.05 m, peak 3.28 m/s. At the brake the nose pointed toward the destination. The last two decisions were 10 ms apart with identical reported direction (−0.364, −0.931), path and speed 2.80 m/s. `turn-motion` stopped the script before the return task. Seven observer pairs, no proof of a mission outcome or progress. Check motion between consecutive decisions while braking. Keep the input timeouts, an actual stop, neutral and the cold save test. Peak SKIN 40.1 °C, status 1. F10, isolated slots, profile and settings verified. Revert to `turn2` to block on every occupied probe.

<a id="lab-lift-use"></a>
## 30 December 2026 · Two independently trained builds corrected the inlined return

Fold8 USB Lab3 High 2040×1540. Trained [ordered returns](#lab-ret-esp) alone and together with [contact K](#lab-contact-chain), using the same offline Turnip, PS12, R32, Z24, navigation, reserve, absolute sleep, profiler and road. Each GEN kept its own training identity, one completed raw profile and its own USE archive at O2. Verified the manifest, dependencies, exact archive inputs and packaged libraries. Crossed training inputs were rejected.

| Attempt | Code | GEN APK SHA-256 | Outcome |
| --- | --- | --- | --- |
| r4gate30, 31 | `1c07e57` | `ad00cefb235b748d4a4493a0f8c7af0144159bc26578aea09931ca39d9a60ac8` | First launch withheld at 33.5 °C. Next initial observation 32.5 → peak 40.7 °C |
| r4gate32, 33 | `41baab0` | `b1d943bd7b0260be11dc3feeca87cbecbc08dd7eaf136249d0c0de1f5e75606d` | First launch withheld at 33.2 °C. Next initial observation 32.7 → peak 40.8 °C |

Both initial attempts stopped after installation at the 33 °C training start check. No guest or profile. Verified restoration before the fresh attempts. Both completed roads had peak status 1 and 124 DMA reports with stable underrun counts, clean F10 and matched profile, slots and configuration. Preserved reference 150.

| GEN · 100 central windows | Present / displays | FPS | p99 / max ms | >49.9 ms | Process / Render ms per display |
| --- | ---: | ---: | ---: | ---: | ---: |
| 31 | 5100 / 5100 | 30.000 | 37.5 / 41.67 | 0 | 67.47 / 12.64 |
| 33 | 5099 / 5097 | 29.988 | 37.5 / 108.16 | 3 | 67.21 / 12.42 |

In 33 the long gaps occurred in windows 54, 59 and 88 (91.56, 58.31 and 108.16 ms). Present starts around each gap stayed within 41.89 ms of one another. Keep the displayed misses in the record. The cause is unresolved. These instrumented runs trained the builds. Compare uninstrumented USE separately.

**Host replay of signed USE.** `1c07e57` APK SHA-256 `9ab3f446dddda817207191254ffedc2cafed20ba8e2e0d37f5e6021cb74474f1`, `41baab0` APK SHA-256 `c3420808407385832f9a216b4142dbe06f58d88b56220ddb49edb0284d351c7c`. Checked the actual packaged text. The [mixer control](#lab-mixer-live) still exposed the eight-byte error at three of 19 guest accesses. Both fresh USE builds fixed all three there and matched all 346 accesses in six longer cases. In the broader test, 254 inputs and 171,164 ordered guest accesses per build agreed on address, width and ESP. The [SSE reference](checks/ce_sse_reference.py) resolved 17 special-value differences per build. Both agreed across 131 geometry cases, including guest writes and final state. In emulation K reduced executed instructions from 184,048 to 133,928 for support and from 409,676 to 374,103 for the other geometry. No claim about time or heat from instruction counts. The corrected separate build is the fallback for K.

<a id="r4-prefix-heat"></a>
## 30 December 2026 · A flat temperature trace can hide a previous rise

On the two [matched late turns](#r4-late-turn), use only data through the next six moving windows of relief (about +984.21 s). Subtract their highest live SKIN from the 44 °C trial boundary. Then subtract the largest observed rise on the three approaches to goal 4. Each rise uses the mean of the six preceding windows as baseline and includes the stop up to goal 5.

| High | Available °C | Rises °C | Margin using 3 / 6 / 12 baseline windows °C | Both CPU caps low during turn and relief |
| --- | ---: | ---: | ---: | ---: |
| First | 2.2 | 0.50 / 0.47 / 2.15 | +0.10 / +0.05 / −0.02 | 0/12 |
| Second | 0.9 | 0.62 / 0.70 / 1.43 | −0.43 / −0.53 / −0.65 | 12/12 |

Independent recomputation from the 1,152 windows through this point agreed. Count both CPU ceilings at or below 1555.2 and 1497.6 MHz at both boundaries. This persisted for 101/101 windows from the third approach to goal 4 in High 2. Moving temperature changed by just −0.004 °C comparing the first and last minute of the preceding 180 s. Earlier visits alone would suggest +0.20 °C remaining. Neither run establishes reserve. No fresh power-source observation in the 12 windows of either run.

Retrospective check with known outcomes. On a new High, match the trajectory, workload, starting temperature and power state. Record this prediction before inspecting the next heavy entry and full exit. A nonpositive margin across all three baselines or continuous deep caps argues against reserve. A positive estimate leaves the question open. Keep the same guards, complete run and separate scene.

<a id="r4-front-replay"></a>
## 30 December 2026 · The queue witness survives the frame boundary

Replayed [both archived observations](#lab-front-order) with the [host reader](checks/README.md#front-order) at `2d066ce`. Matched all four exported file digests, 301 and 678 target writes, zero and one confirmed sprite submission. Retained 19 trailing queue boundaries in each solely for pairing. The request at frame 1303 preceded completion of the copy in queue 832 by 29.070313 ms and draw submission in frame 1304 by 29.218646 ms. A later request can also use an earlier version without another scene write in the synthetic control. A missing request in the current frame cannot establish that the copy is dead. Keep the write until a later full replacement before any possible reader can be proved.

<a id="lab-wvp-road"></a>
## 30 December 2026 · The paired WVP setter reduced local elapsed time in both orders

Fold8 USB Lab3 High 2040×1540 `r4gate29`. Private `d351978` with Runtime `72c6284` on [the integrated mixer](#lab-mixer-live), APK SHA-256 `2cd10d9ea99b0d8e3766bea6e57dbf0ce3d4950cecdca1ea61cce9887030cc9c`. Same PGO archive, Turnip, PS12, R32, Z24, navigation, reserve, absolute sleep and profiler. One `fold-wvp` interval. A used two [constant setters](#host-wvp-chain). B checked both banks together, preserving separate dirty and valid masks. Each call ran once. Both paths retained the two guest mirror copies on a wrapped device.

13,855,968 calls in 190.130 s. All 256 preflight and 3,356 road checks matched the scalar expectation. No refusal, ownership change or concurrent entry. All sampled states were wrapped, 1,117 repeats and zero split banks on the road. The remaining 6,926,577 A and 6,925,779 B calls also used wrapped devices. The live sample leaves the raw-device, divergent-bank and refusal cases to host tests. No group discarded. Median timer cost 52 ns.

| Four consecutive calls | Groups | Mean A / B ns per call | Median batch saving, ns | Lower quartile, ns |
| --- | ---: | ---: | ---: | ---: |
| ABBA | 2,448 | 272.39 / 165.31 | 121.16 | 117.74 |
| BAAB | 2,480 | 271.96 / 157.20 | 114.40 | 110.88 |
| Both orders | 4,928 | 272.17 / 161.23 | 118.13 | 113.71 |
| A only, randomized labels | 805 | 262.68 / 258.96 | 0.80 | −3.03 |
| B only, randomized labels | 885 | 145.43 / 169.52 | 1.66 | −0.11 |

The reader replays the seeded schedule and uses 24 chronological batches per comparison. In the two same-path controls the first label is randomized. Grouping by actual outer and inner positions instead gives 264.71 / 256.92 ns for A and 147.29 / 167.66 ns for B, with median differences of 4.71 and 3.97 ns. The B-only group includes one 45,052 ns call. Retain all tails.

Mean changed-register counts on mixed orders were 7.75 and 7.80. Projecting 118.13 ns over the eligible call count gives **0.287 ms elapsed per display**. Using raw sums gives 110.95 ns or 0.269 ms. Both pass the local screening target of 0.104 ms. Measure net thread and process CPU and thermal effects independently.

Added two histories before the central 100 windows and ten after them. All 113 histories overlapped by at least 12 distinct display times. The monotonic drive interval of 190,133 ms included 5,704 distinct completed displays and the same guest frame delta, unchanged under ±5 ms boundary shifts. 30.000 FPS, p99 33.333 ms and one 50 ms interval. The central 5,099 intervals contained 5,098 Present starts. GPU 7.2256 million cycles per display at 289.05 MHz. In 124 DMA reports queue depth 7–10, seven stale pulls at both ends, no other recovery. Clean F10, unchanged slots and restored profile and settings, peak 39.2 °C, status 0.

<a id="lab-return-line"></a>
## 30 December 2026 · A straight lead-in changed the position of the Roman2 stop

Fold8 USB Lab3 High `r4save04`, private `92479c5` (RAGE `a174f15` on [the reverse arc](#lab-return-arc) plus a marker receipt), APK SHA-256 `b762ada42cc12fffdb579db3ec40e27c66770c63e51a5a2f73dd38c7b3b66f26`. `line2` first backed 3.5 m west. The same occupancy probe blocked the arc after 7.72 m, 31 decisions in 3.067 s and a peak 3.23 m/s. Forward vector (0.755, −0.656), direction cosine −0.109. The 37 return polls covered 7.42 m before the rejected decision. Last observed pursuer gap 26.7 m.

No handoff to AI, mission verdict, new slot or cold load. Clean F10, profile, template, slots and settings restored. Peak 39.2 °C, status 0. A similar heading after a longer straight makes the taxi itself a possible hit. Check the original query against the game's object list. Continue only on a proven sole match to the same live player vehicle. Keep all other occupied or uncertain cases blocked.

<a id="lab-xyz-time"></a>
## 30 December 2026 · Binding the compact shadow stream cost render CPU

Fold8 USB Lab3 High 2040×1540. Same training as [r4gate22](#lab-xyz-proof), Turnip, PS12, reserve, navigation, absolute sleep and profiler. No watch or R32/Z24 shortcut. `fold-gpu` selected `pace36`. No duplicate draws, readback or per-draw clocks. Both arms maintained the same 96 MiB source budget and 16 MiB logical buffer cache by generation. P prepared XYZ and used the original stream. B also bound XYZ and restored the original immediately after each eligible draw.

- `r4gate26`, private `7af5520`, APK SHA-256 `9c827225d50ce169545e6b5c2557b182d530ec99ac8fcbe868bf58acfeef6a4a`. Stopped on an unexpected call in cascade two of frame 2,216. Only 15 complete measurements. No timing inference. Peak 37.9 °C.
- `r4gate28`, private `63faa27`, APK SHA-256 `b9a6bfba4f2bfa2960cfdafb3ee067ea4d24482cc53adf019c08280e2a26e6b7`. Unexpected calls returned the remainder of that cascade to stock. The first examples included texture creation, lock, index buffer creation and release on the same thread. All 3,492 timestamps usable from 74.46 to 797.91 m. Peak 39.4 °C. Both trials ended with clean F10, unchanged slots and restored profile and settings, status 0.

One 36-Present warm-up cycle, then 96 cycles of 9 P, 18 B, 9 P with no switch between adjacent P. Among 1,728 Presents per arm P prepared 1,473,418 draws and B used 1,474,904 packed draws. Early returns affected 71 and 64 Presents respectively, with no foreign calls or skipped ordinals. Ready triangle counts differed by 0.033%. Including warm-up, peak source storage 48,701,442 bytes, peak logical buffers 4,196,436 bytes and uploads 18,081,036 bytes. No capacity refusals.

| Span | P ms | B ms | Saving | Saving excluding first three after each switch |
| --- | ---: | ---: | ---: | ---: |
| First depth clear end through cascade exit | 8.7185 | 8.6458 | 0.83% | 0.91% |
| First RT0 change to pre-Present | 24.8299 | 24.7893 | 0.16% | 0.04% |
| Render thread CPU during cascades | 4.6675 | 4.8985 | −4.95% | −6.14% |
| Render thread CPU between Present starts | 12.5387 | 12.8218 | −2.26% | −3.79% |

The first two spans include waits. Frequency windows mix both arms. Excluding switch triples left 1,440 observations per arm. Dropping any one of twelve eight-cycle blocks left the full timestamp saving between −0.09% and +0.30%. Cascade CPU rose in all twelve blocks. Even the 35 complete cycles without early returns had a 0.83% longer full timestamp span. This test excludes the common cost of preparing XYZ and gives no energy estimate. Keep stock buffers. Reopen only for a mechanism that avoids the extra work per draw.

<a id="lab-mixer-live"></a>
## 30 December 2026 · Integrated mixer completed a cold High road

Fold8 USB Lab3 `r4gate27`, private `4bfe1cd` (Runtime `272d6f4` on `ea4706c`), APK SHA-256 `668bc3a9a5ed45074a72034448f10859aa9add943937fd99fa4b06794164aebc`. High 2040×1540, unchanged training, Turnip, PS12, R32, Z24, navigation, reserve, absolute sleep and profiler. Removed the [mixer comparison](#lab-mixer-proof) and timing probes. No frame capture.

The first 100 windows covered 38.05–867.57 m, 5,100 display intervals and 5,100 Presents at 30.000 FPS. P99 37.50 ms, nine over 49.9 ms, maximum 58.32 ms. GPU 7.3596 million cycles per display at 292.71 MHz. Across 124 DMA reports queue depth stayed at 7–10, stale pulls rose from one to two, with no source stops, AL errors or requested silence. Clean F10, profile and settings restored, peak live 38.7 °C, status 0. Retain for integrated tests. This run cannot establish audibility, process CPU savings or sustained play.

<a id="host-wvp-chain"></a>
## 30 December 2026 · Sampled constant setters shared one WVP parent

Rechecked six [High CPU profiles](#r4-role-cost) at 251 Hz, excluding reported unwind errors. All 2,711 shader constant setter leaves under `L_00DC0F00` passed through `try_fast_set_const_f` immediately below `gta4_native_grc_set_wvp_consts`. All 121 fast setter leaves shared that parent. Another 694 leaves fell inside the wrapper. The 3,526 disjoint leaves over 30,597 display intervals correspond to about 0.459 ms of sampled CPU per display. Inlining, skid and unwinding limit attribution.

Runtime `2bec4f7` proposes a paired update with independent constant and dirty masks. Check actual ownership, callbacks, state blocks, fallback frequency, changed registers and bitwise equality on live inputs. The profile cannot establish activation or a saving. Measure both orders and same-path controls before integrating.

<a id="lab-return-arc"></a>
## 30 December 2026 · The short Roman2 reverse arc ran out of clear space

Fold8 USB Lab3 `r4save03`, private `7e315ed` (RAGE `b0fa933` on [r4save02](#lab-return-cruise)), APK SHA-256 `74c492a3d0bddbc88a0cd1445de96830330256a1b2c7b8b424c4afa4aa07051f`. Same High and campaign controls. `turn2` tried a single P1 reverse arc before the return task. The held inputs expire on slot or packet change. The original task requires neutral and a stop below 0.5 m/s.

Across 17 decisions in 1.700 s the car reversed 3.67 m at up to 3.30 m/s. Its forward vector went from (1.000, 0.023) to (0.772, −0.636). The direction cosine toward the live destination rose from −0.756 to −0.141. The probe five metres behind the car rejected further reverse motion. `FAIL turn-blocked` preceded any return task, so this run cannot test the 24/2 handoff or the pursuit outcome. The 20 recorded return polls cover 3.34 m and end before the rejected decision. Keep the space check. No new save or cold load. Clean F10, profile, template, slots and settings restored. Peak 38.3 °C, status 0.

<a id="lab-xyz-proof"></a>
## 30 December 2026 · Eight High shadow cascades matched with packed positions

Fold8 USB Lab3 `r4gate22`, private `4fcbe87` from [the position recorder](#lab-shadow-positions), APK SHA-256 `0fc25fde4e75418921dbcdf83dc4848004c57760087ee20a1f373d2cac5aec20`. High 2040×1540, Turnip, PS12, reserve, navigation wake, absolute sleep, profiler and `fold-gpu` set to `pack36`. No watch, R32 or Z24 shortcut. The game used the original draws and attachments. A private replay applied every state block in order. Only VS448 / PS156 zero-based indexed triangle lists with one 36-byte stream, frequency one, FLOAT3 POSITION0 at offset zero, verified full static uploads and bounded 16-bit indices could use stride 12. Copied from the first upload, with no second lock of the game buffers. Preserved indices and draw arguments.

| Interpolated distance | Frame | All draws | Matching program and arguments | Matching layout | Packed | Packed triangles | Created buffers | Uploaded bytes |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 308.01 m | 3,417 | 1,859 | 1,485 | 1,211 | 1,137 | 537,080 | 306 | 3,144,540 |
| 398.21 m | 3,769 | 1,773 | 1,431 | 1,137 | 1,069 | 397,202 | 316 | 2,527,944 |

Zero mismatches across four 2048² R32F, depth and stencil comparisons per frame and each completed 4096×1024 R16F atlas. All four stripes varied in both atlases. The one-frame buffers never grew. Peak CPU storage for source data was 37,902,846 and 43,160,650 bytes respectively with no budget rejection. Two views establish local correctness only. The observer copies and reads back data. Measure separately with no replay or readback. The existing 1024 batch gate stays unchanged. Clean F10, profile and settings restored, peak 38.7 °C, status 0.

<a id="lab-fragment-grid"></a>
## 30 December 2026 · Nearby triangles change the High fragment count

Fold8 USB Lab3, offscreen launcher `271dc03`, Graphics `04fe78c`, APK SHA-256 `62ad13702a3166d1afc9d6693741e16fc21e9a0fba04f0f8b3175444c9e4aeda`. Same Turnip, depth 24, discard controls, separate occlusion queries and guards as [the large triangles](#lab-fragment-work). No guest. `r4gate23` stopped after install before configuration or launch on an activity marker change. The installed package, profile, settings, original and reference 150 were verified before proceeding. `r4gate24` repeated the small control exactly.

In `r4gate25` the indexed grid covered 2040×1540. A retains PS1232 discard and B removes it on opaque synthetic inputs. Both returned 3,427,200 fragment invocations for the front layer alone and when overlapping triangles were 3,571–7,140 positions apart in the list. At separation 11–20 the A–B–B–A counts were **5,140,452 / 3,427,200 / 3,427,200 / 5,140,800**. The A repeats differ by 348. At separation two both A counts were 5,140,800 and both B counts 3,427,200. Ordering refers to the submitted list. Hardware scheduling is unknown.

The four opaque comparisons matched in all six planes with 3,141,600 passing samples. Reversing the layers produced 4,712,400 passing samples and the same output. Fade detected differences on every plane. First establish how often excess invocations occur in the game's original commands. No evidence yet for speed, power or applicability to other shaders. Both runs closed normally with unchanged profiles, restored settings, peak guard 37.9 °C and status 0.

<a id="lab-mixer-proof"></a>
## 30 December 2026 · The mixer matched on 4,257,664 live samples

Fold8 USB Lab3 `r4gate21`, private `aa2e2d5`, APK SHA-256 `3ba1cea8cbf82e22007cc738d892ed9a53a4cc066b7745f4a40361ab1d08ab7b`. Same controls and training as [r4gate17](#lab-mixer-quarters). The original path alone wrote to the guest. The candidate checked the same input pairs without a second read. One worker made 1,228,910 calls. Checked 4,803 of the 1,222,106 length-512 calls and all 6,804 other calls. All positions, truncated indices, fractional terms and output bits matched. No overlap, clock failure or invalid input observed.

Over the first 1,228,800 calls the worker consumed 14.250 s of CPU in 190.077 s of wall time including observation. This total cannot isolate the cost of interpolation or establish a reduction in process CPU. All 123 DMA reports had queue depth 8–10. Two stale pulls were already present at the first report, with no further increase, source stops or requested silence. Clean F10, profile and settings restored, peak guard 37.9 °C, status 0.

The signed uninstrumented candidate and control passed 1,656 synthetic ARM64 cases including access order and widths. The reverse patch restored both files byte for byte and passed the overlap tests. Check a cold integrated run and continue to treat audible quality and session health separately.

<a id="lab-fragment-work"></a>
## 30 December 2026 · The PS1232 invocation saving disappears at High extent

Fold8 USB Lab3, supervised offscreen launcher. Original PS1232 and the same module without its material discard, supplied with opaque synthetic inputs on three depth layers. Generated geometry and textures, four color targets, LEQUAL and stencil replacement. Same pinned Turnip and existing native libraries as [r4gate14](#lab-ps3-isolated). No guest launch. A scene command was accepted only after both guards were active. The app acknowledged F10 after the native call returned.

* `r4gate18` launcher `de0167b`, Graphics `9660330`, APK SHA-256 `72081b3509918ae08d5b50cc3178bb58793b3e772c5a0f2a2b951c40c4f9fa36`. Direct driver loading could not resolve libhardware in the app namespace. Stopped before rendering. Verified the protected baseline after closure.
* `r4gate19/20` launcher `271dc03`, Graphics `f9b9cd3`, APK SHA-256 `b0d1852583b0889aacd0b971a2abb20700ffb39148776227bb2efec7f231c2e0`. Use the same loader as the game. Both runs verified Turnip, 24-bit depth, counters and the presence / absence of discard in Final NIR and IR3. Both orders in A–B–B–A returned identical repeats. Occlusion queries were separate. All opaque comparisons were exact across four colors, depth and stencil. The broken fade control produced mismatches on all six planes.

| Fragment invocations per draw sequence | 127×73 A / B | 2040×1540 A / B |
| --- | ---: | ---: |
| Visible | 28,416 / 28,416 | 9,424,800 / 9,424,800 |
| Tied depth | 28,416 / 28,416 | 9,424,800 / 9,424,800 |
| Blocked | 18,944 / 9,472 | 3,141,600 / 3,141,600 |
| Split | 15,188 / 9,768 | 3,141,600 / 3,141,600 |

At High extent the original already reached the passed sample count on both covered views. The small test alone would have given the wrong decision. Keep the game shader. A different depth distribution or another shader needs its own evidence. These counts cannot establish elapsed time, power or road equivalence. All three tests closed with profile intact, settings restored, peak guard 37.9 °C and status 0.

<a id="lab-return-cruise"></a>
## 30 December 2026 · Roman2 accepted the higher request but still failed

Fold8 USB Lab3 `r4save02`, private `a06b080` (RAGE `1528310` on [r4save01](#lab-return-failure)), APK SHA-256 `acee8ffb3a504a094b3b00212daba4ffcc0830566b124fd50b4aa467fc22f4cd`. Same High, training archive, PS12, Turnip and isolated campaign. `dash2` changed one return task request from 18 to 24 and recorded the actual vehicle controls. All 59 observations paired. Where readable, all 54 had cruise 24 and mode 2. Type varied among 4, 29, 30, 31 and 32. Cruise does not measure road speed.

Only 146.69 m of the return was covered, with 465.09 m left in a straight line. The pursuing crew remained linked at a gap of 10.3 m just 83 ms before cleanup. On entry the player death bit was set, stat 253 remained 1 and 254 rose from 0 to 1. Both mission flag and count fell 17 ms later in that frame. The controller rejected `FAIL cab-script`. No new slot or cold test. This rules out the higher request as a sufficient fix. Avoid tuning cruise by outcome. Clean F10, slot template, profile and settings restored. Peak 39.1 °C, status 0.

<a id="lab-mixer-quarters"></a>
## 30 December 2026 · Faster interpolation on live road audio

Fold8 USB Lab3 `r4gate17`, private `56a885a` from `ea4706c`, APK SHA-256 `2c4943e11206566bc3c46d697553f33a6c45d2bbbabbe449c151337c4de91774`. High 2040×1540, Turnip, PS12, R32, Z24, navigation wake, reserve, absolute sleep, profiler and `fold-lut`. No frame capture or GPU readback. Each guest call ran once. During the road segment a single worker used randomized four-call groups to compare native `gta4_native_lut_lerp4` (A) with the vectorized position calculation in Runtime `272d6f4` (B). This isolates a part of [mixer work](#r4-role-cost). Before and after the window all calls used A.

The seeded sequence matched all 9,387 complete groups through 1,238,344 calls in 190.02 s, with 512 samples in 37,348 of 37,548 measured calls. In 6,968 mixed groups the B/A ratio of wall time per padded sample had a median of **0.636** across 24 consecutive blocks, with ordered values 7 and 18 at 0.588 and 0.706. ABBA and BAAB medians were 0.627 and 0.645. The A/A and B/B checks gave 1.006 and 1.005. Pooled B/A was 0.628 with work ratio 0.99991. No zero durations. Estimated clock cost was 6.84% of the bracketed time. A second calculation agreed on all ratios.

At the observed rate, the raw difference of 1,445 versus 907 ns per measured call projects to roughly 3.5 ms per second, including scheduling and instrumentation effects. Verify indices, fractional terms, output bits and [sound continuity](#lab-dma-observed) before adopting B. No whole-frame, thermal or audible benefit established. Over 122 DMA reports five stale pulls were already present at the first and remained constant. Queue 7–10, no stopped source or inserted silence. Peak 38.1 °C, status 0. Clean F10, profile unchanged and settings restored.

<a id="lab-shadow-positions"></a>
## 30 December 2026 · Dense position spans in two High shadow lists

Fold8 USB Lab3, private `a79961b` from `ea4706c`, APK SHA-256 `935ddce6c5d93cd53cd2641da2f4d0aa0d6c0872904e1d18227255cecda8c0d9`. As in [r4gate12](#lab-peak-sections) with opt-in `fold-xyz` to count distinct indices in each submitted prefix and record buffer generations. Original draws, PS12, watch and alpha samples, both fast clears off. After installation `r4gate15` stopped before launch at 35.1 °C against the 35.0 gate. Settings restored. The same build started at 32.7 °C in `r4gate16`. Both 2040×1540 views had complete records and successful queries. There were no mesh capacity refusals.

| Approx. road m | Events | All four cascades, draws / triangles | VS448 and PS156 draws | Verified draws / triangles | Indices | Distinct vertices summed over draws |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 324 | 55,384 | 1,661 / 811,076 | 1,413 | 1,304 / 525,117 | 1,575,351 | 770,111 |
| 391 | 53,689 | 1,780 / 786,231 | 1,437 | 1,366 / 498,176 | 1,494,528 | 711,631 |

Each verified static first generation had FLOAT3 POSITION0 at byte zero, stride 36 or 52. Every declared vertex was referenced in the submitted prefix. Keep stock for the 109 and 71 unresolved calls and all other programs. Nominal spans fell from 28,799,740 and 26,919,276 bytes to 9,241,332 and 8,539,572 at 12 bytes per vertex. One allocation up to the largest referenced end per generation, stride and offset would require 3,532,728 and 3,139,992 bytes. Of 459 and 429 keys, 198 appeared in both views, covering 770 and 815 draws. This estimates storage only. Actual fetch traffic, updates and net frame benefit are unknown. Compare the same lists on private targets with exact R32F, depth, stencil and atlas output before any timing.

Before the first tree, [opaque candidates](#lab-alpha-samples) accounted for 2,422,986 of 3,572,230 and 2,813,695 of 3,766,556 passed samples. All 2,610 queries returned across the two full geometry passes. Seven stale pulls by first report, unchanged through 122 reports. Peak 39.7 °C, status 0. Clean F10, profile unchanged and settings restored.

<a id="lab-ps3-isolated"></a>
## 30 December 2026 · A fresh cache restores all eight Turnip controls

Fold8 USB Lab3 `r4gate14`, private `8905471` (Graphics `4eb1e3f` applied to `47b875d`), APK SHA-256 `0a47f887ed622e75333ec0379b909ea8ceace14d48433f092eb7abe61074db0f`. Same High route, markers and unmodified gameplay as [r4gate13](#lab-ps3-driver). Each unbound copy now uses its own empty pipeline cache. Host tests included occupied and empty cache paths on the pinned Turnip code, 11 mock scenarios and 29 reader checks.

All 32 copies compiled and returned three representations. All eight original instances matched indexed commands. For each of the four PS programs, counts of discard instructions in Final NIR and IR3 agreed for masks 0 through 3. **Specialized ALWAYS gave 1, 0, 1, 0. Dynamic libraries gave 2, 1, 1, 0.** Removing only the material demote leaves the dynamic alpha test. Pipeline statistics were enabled. No actual fragment invocation counts were collected here.

All 566 sampled indexed records formed continuous prefixes at 1 and every 8,192 in each observed bucket. Over the whole process, specialized paired calls reached at least 3,579,904, including 368,640 for PS1232. Other specialized instances reached at least 958,464. The four dynamic buckets each logged only the initial sample. These counters do not identify eligible opaque draws or prove earlier depth rejection. Check color, depth and stencil on identical inputs before testing invocation savings. Guard peak 39.2 °C, status 0. Six stale pulls by first report, unchanged through 122 reports, no stopped source or inserted silence. Clean F10, profile unchanged and settings restored.

<a id="r4-late-turn"></a>
## 30 December 2026 · Fix the late High comparison before changing code

Performance matched 101 moving window pairs on visits 3–4 of the [two High controls](#lab-repeat-high). Core reproduced the selection. Of 32 continuous six-window groups, the same six independently maximized estimated GPU work in both runs. Third visit to goal 6, windows 565–570 (+963.8–974.0 s). Within 2.54 m, 0.37 m/s and 4.17°. Fix this **trajectory** and the next six windows in advance. Keep the goal 4 stop separately. The longest moving matches there were just three and two windows.

| 306 display intervals per block | High 1 heavy | High 2 heavy | High 1 next | High 2 next |
| --- | ---: | ---: | ---: | ---: |
| Estimated GPU Mcycles / display | 10.861 | 10.556 | 8.087 | 8.156 |
| Process CPU ms / display | 59.25 | 66.73 | 47.68 | 54.44 |

With the same code, heavy-block GPU work fell 2.81% and process CPU rose 12.63%. Just two of the six pairs match active MHz within five. Removing one pair at a time gives a maximum difference of 3.82% for the six and 1.74% for all twelve. These are local noise checks for a future two-order experiment.

For thermal comparison retain stops from +841.4 to +1,147.4 s and follow both sessions through exit. Mean SKIN 41.889 / 43.176 °C, initial motion 32.4 / 33.5 °C. Policy 0 limited to ≤1,555.2 MHz at both boundaries in 49 / 180 and 180 / 180 windows. Only 0.187 °C of the mean difference remains after subtracting the initial difference, up to 0.371 °C with alternate spans and starting references. None of the 101 pairs confirmed fresh USB status on both sides. Match start, power, camera and sun before attributing heat. No acceptance or causal claim.

<a id="lab-return-failure"></a>
## 30 December 2026 · Roman2 records a failure before script teardown

Fold8 USB Lab3 `r4save01`, private `dea7a8f`, APK SHA-256 `8ee29948c03db0cb48cc445ca51e470e438a62b686247a178ae1fc77cf83cb98`. Reproduced the [earlier control](#lab-story-return) APK byte for byte. Added RAGE `8be9ba6` with the original Lab3 directory check. Only the main library changed. Same High IV, Turnip, PS12, profiler, reserve, separate training, absolute sleep, original traffic and `back2` controls. The observer calls the original handler. No change to the mission, health, driving task or acceptance.

The call and reboarding succeeded. 4,217 rows including 668 on return, 452.41 m traveled from the return task, 210.24 m left to the depot. Of 77 observer records, 67 confirmed both original pursuers in the Willard. At 437,200 ms the player and Roman were seated in the taxi, the task matched, the cars were 2.8 m apart and all six entities passed the survival checks.

* **88 ms later**, at the actual `01511B90` entry for the original owner, the flag and instance count were still one. Stat 253 remained one and 254 had risen from zero to one. The CE death predicate was true only for the player, with the brain present. No matching drive task remained.
* **12 ms later**, in the same frame, both flag and count were zero and the script was in state 2. The controller rejected `FAIL cab-script` as required. This resolves the [ambiguity](#lab-cab-outcome) for this run. Neither the source of damage nor the earlier run's outcome is known.

No new slot. No cold test. Clean F10, unchanged disposable campaign, original template and settings restored. Maximum SKIN 39.5 °C, status 0. Next change only the return driving strategy using ordinary game controls. Keep every failure check and require a fresh automatic save and independent cold load.

<a id="lab-ps3-driver"></a>
## 30 December 2026 · Turnip exposes only the modified PS3 copies

Fold8 USB Lab3 `r4gate13`, private `47b875d` over `ea4706c`, APK SHA-256 `847f216b352a90ccfd339f5c03cef14d87fe096a66ce5374b071bfe83a7a033c`. Same IV High 2040×1540 [control](#lab-alpha-samples) and libraries except for the main game library. Replaced the sample queries with `fold-ps3-driver`. Watch and alpha enabled, neither accelerated clear, no frame request. Verified pipeline tracking and executable capture. Created unbound copies of the four observed fragment programs in two forms. Never bound a modified program or repeated a draw.

Each shader module had both demotes. Mask 1 suppresses the first (material), 2 the second (DXVK alpha test), 3 both. All 32 pipeline creations succeeded. Final NIR and IR3 agreed with the discard metadata on all **24 modified copies**. Each cell below describes all four programs.

| Fragment pipeline | Unmodified | Mask 1 | Mask 2 | Mask 3 |
| --- | --- | --- | --- | --- |
| Specialized, alpha ALWAYS | unavailable | absent | present | absent |
| Library, dynamic alpha | unavailable | present | present | absent |

Observed indexed draws for all eight probed instances. **Zero complete comparisons.** The eight control copies returned neither representation. The independent reader rejected all pairs. Test whether a cache hit hides the control. Require a readable equivalent original before inferring a change in the driver. This test cannot establish early depth writes, image equivalence or savings. Maximum live SKIN 37.8 °C, guard 37.9 °C, status 0. Clean F10, unchanged profile, isolated settings restored. No change to the stock path.

<a id="lab-peak-sections"></a>
## 30 December 2026 · Separate the first road peak from the early geometry

Fold8 USB Lab3 `r4gate12`, [unchanged APK, settings and observers](#lab-alpha-samples) from `r4gate11`. Requested two frames by route distance on the first visit. Interpolated brackets were 266.36–266.75 and 319.63–321.97 m. Zero lost events out of 41,329 and 54,734. Matched all 2,307 original geometry draws to successful sample queries. Maximum live SKIN 36.2 °C, guard 37.9 °C, status 0. Seven stale pulls by the first of 122 reports, no further increments, reported stops or silence requests. Clean F10 and verified restoration, slots and reference 150 unchanged.

| High frame | 2,929 | 3,440 |
| --- | ---: | ---: |
| Draws in the frame | 2,708 | 3,680 |
| Four cascades, near to far | 177 / 251 / 333 / 565 | 176 / 230 / 534 / 786 |
| Cascade primitives | 710,689 | 817,895 |
| [VS448 + PS156 screen](#host-shadow-stream), draws / triangles | 1,077 / 577,058 | 1,502 / 681,362 |
| Geometry before first tree, selected / all draws | 356 / 600 | 489 / 636 |
| Selected / all passing samples before first tree | 2,242,228 / 3,457,229 | 2,365,326 / 3,516,368 |
| Selected draws passing zero samples | 124 | 158 |
| Tree program, draws / passing samples | 80 / 168,835 | 124 / 1,015,571 |
| Later PS3, draws / passing samples | 165 / 258,825 | 535 / 267,883 |
| Other draws from first tree, draws / passing samples | 81 / 32,200 | 86 / 17,151 |

419 of the 455 extra geometry draws were at or after the first tree. Of 535 later PS3 draws, 428 passed zero samples. The tree program alone added 846,736 passing samples. The earlier selection is large in both views (64.86% and 67.27% of passing samples before the tree). It cannot explain the peak by itself. Counts include overdraw. Zero survivors do not authorize a skip.

**Independent timing evidence.** The 300–330 m peak recurs in [both pass traces](#lab-road-passes) and four other High drives. Against the adjacent 30 m sections, elapsed time × mean active MHz per window divided by Present count rose by 1.545 / 1.011 estimated Mcycles per Present, including 0.741 / 0.599 in cascades and 0.509 / 0.252 in geometry. Active clocks also rose by 49–50 MHz. Substituting the neighboring mean for this peak changes the four High averages by just 0.26–1.03% over the sampled section. These are different views with possible waits. Count referenced vertices and verify generations before proposing a second stream.

**Meter correction.** Performance found a mixed time base in the private pass summary. The earlier active-ms column used the display span with a busy fraction measured over the meter span. Recomputed all 200 windows from 19 clock-state deltas per window divided by displayed intervals. Absolute corrections exceeded 0.01 ms in 60 / 41 windows and reached 0.632 / 0.526 ms. Verified every active MHz, estimated Mcycles per display and long interval count unchanged. The original measurements are preserved.

<a id="lab-alpha-samples"></a>
## 30 December 2026 · Count passing samples on the original High geometry

Fold8 USB Lab3 `r4gate11`, private `ea4706c`, APK SHA-256 `619306ce751e2d9b4609de0f11098559395dd395bda8c5e50b0318f5dec5752a`. Same High 2040×1540 drive and inputs as [the previous diagnostic](#lab-alpha). Added the SYSTEMMEM fix `43eb4b7`, original draw queries `622ac1c` and [DMA accounting](#lab-dma-observed) `4e41701`. Only the packaged game library changed. Turnip, PS12, absolute sleep, reserve, navigation wake, profiler, watch, alpha and alpha-samples active. No R32 or Z24 acceleration. No change to geometry, shaders, color masks or stencil. The host rejected conflicting controls before device access in all invalid cases across 64 marker combinations.

**Two captures.** 45,018 and 50,344 events, zero drops. Matched all 993 and 1,376 precise occlusion queries by frame and draw ordinal against the complete four-target passes. All returned OK. Two readers agreed on the interval from the first draw through the draw just before the first tree. No geometry memory limit hit. All 1,097 matched PS3 draws had `c39.x=1`. Every selected texture was DXT1.

| Frame | Goal | Selected / all draws | Selected / all triangles | Selected / all passing samples | Share | Selected draws passing zero samples |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2,582 | 0 | 393 / 612 | 166,582 / 299,868 | 2,189,612 / 4,315,570 | 50.74% | 182 |
| 5,545 | 2 | 348 / 637 | 68,948 / 197,746 | 1,304,818 / 3,111,997 | 41.93% | 210 |

The 600-byte PS led the first selection with 2,128,632 samples. The 1,232-byte PS led the second with 1,186,055. The selected totals amount to 0.697 and 0.415 screens, including overdraw. A zero can come from clipping, culling or failed tests. These counts establish neither shader invocation counts nor savings. Check the real shader pipeline and all outputs before a timing experiment. Disable the sample queries for timing. Removing `fold-alpha-samples` retains the corrected tracker. Return to `b36a9eb` for the exact prior control.

**Reused allocations.** The CE texture request at `00DB8940` can reuse a cached object through `00DB9240` and bypass `00DB9325`. RAGE exercised 27 classes, 108 transfers and 512 complete lock cycles on the host. A source could feed three live destinations. After one return, both source and destination were reused. The same cache accepted matching VB and IB sizes and rejected larger requests. Keep the [conservative input filter](#lab-alpha). Resetting texture knowledge alone cannot prove the associated vertex or index contents.

**Closure.** Live temperature 26.2 °C on final preflight, 27.8 → 36.6 during monitoring. Highest guard reading 37.9 °C, status 0. Clean F10, slots unchanged, isolated settings restored. Separate post-run verification passed for all protected copies and 150. No performance comparison with the observers active.

<a id="lab-dma-observed"></a>
## 30 December 2026 · Separate startup DMA events from source restart

In [the same run](#lab-alpha-samples) the first two-second report already had seven stale input pulls. No further increments across 123 reports spanning 244.121 s. Queue depth snapshots ranged from 7 to 10. Zero observed stopped sources, zero refill decisions, zero requested or confirmed recovery silence buffers, zero ordering errors, deadlocks or AL errors. Every report satisfied [the two-cause identity](#r4-dma). Initial Play priming is outside the refill counters. Device stream xruns were unavailable. Audibility and the two later increments in the earlier long drive remain open.

Runtime also checked a stopped source with a full queue, simultaneous causes and incomplete recovery. Its 6,144 loopback float samples matched the control bit for bit. Core reran the combined experiment under ASan/UBSan and TSan with pinned OpenAL Soft 1.24.3. Keep playback and scheduling unchanged.

<a id="lab-repeat-depth"></a>
## 30 December 2026 · Preserve the first depth clear

RAGE identified two sources for the same depth-only request. The viewport path reaches `014914EB` in mode zero. The scene command can return through `0126CB25`. The latter depends on flags, command presence and viewport state. Across 60 synthetic CE cases RAGE confirmed that the second operation can be absent. The live callers are unverified. Removing the first at its source would require a stronger guarantee.

Rechecked [the two full-size operations](#lab-empty-depth) across 22 High frames, including `r4gate10/11`. Both wrote depth 1 with flags 2, no rectangles, viewport 2040×1540 and the same tracked INTZ, without an intervening draw to it. Native full coverage also depends on scissor and attachment state. The second interval averaged 0.0684 of 7.4833 estimated Mcycles per High frame. Look for an existing lifetime rule that proves the value at the second clear. Never infer it from ordinal alone.

<a id="lab-cab-outcome"></a>
## 30 December 2026 · Distinguish mission teardown from a failed return

RAGE replayed the [403 observations after reboarding](#lab-story-return) and tested four synthetic continuations with stubs and lifted functions under ASan/UBSan. Clearing the mission flag, losing the single instance, losing both, or clearing the flag while incrementing stat 254 all produced the same 1,548-row output and `FAIL cab-script`. The current reporter returns before logging that row. Multiple instances have a separate guard. Inspect the owner and outcome before cleanup at `01511B90` and flag reset at `0139AEF9`. Preserve the existing depot, mission and save criteria.

<a id="r4-role-cost"></a>
## 30 December 2026 · Attribute the sampled leaf before selecting a CPU change

Reclassified [six earlier PGO profiles](#lab-surface-data) by leaf library and nearest visible guest calls. 369,140 of 396,137 samples had no reported unwind error. Verified the package and game library build IDs and reproduced the per-run [worker counts](#r4-worker). Of 20,346 valid samples with `00DB6180` as the nearest visible guest function, 9,594 landed in DXVK, 8,445 in the game library, 1,777 in libc and 530 elsewhere. The game library includes the bridge. Only 3,098 landed in the lifted function itself. A sampled guest ancestor can include extensive native work. Inclusive counts overlap and sampling has skid.

<a id="lab-alpha"></a>
## 30 December 2026 · Trace the actual inputs of opaque geometry

[Before the first tree](#host-default-kill), all 6,437 matched PS3 draws in 16 earlier High frames used LEQUAL depth writes and ALWAYS stencil with KEEP, KEEP, REPLACE and both masks 255. Reference values were 0 in 6,372 draws, 1 in 57 and 8 in eight. Preserve stencil. The two common VS signatures pass COLOR0.a through to the pixel shader. The PS3 predicate keeps a fragment when texture alpha × vertex alpha × `c39.x` is strictly greater than `0x3e34b4b5`. With normalized unit vertex and texture alpha, a fade of 45/255 fails and 46/255 passes. Keep all MRT calculations including alpha.

* **At the source.** RAGE followed CE `016F85F0 → 014ADEE0 → 01472B70`. A building path passes 255 through virtual slot 35. An alternative path through `01479200 → 014704E0` may inherit a prior constant. The 45,811-byte default and cutout-fence FXCs are identical. In four other [archived road views](evidence/post-frames.csv) all 1,457 matched pre-tree draws had `c39.x=1`. No material or fade alone proves opacity.
* **At the consumer.** Private Lab3 `570a479`, SHA-256 `84eaf719c8b6956ca726ade8c146676961d38e9217785f1e941abee9218e250c`. Integrated `cdc34f1`, `d66358e` and `483afb6` with the [surface correction](#lab-surface-data). Stock PS3 and shadows, IV High 2040×1540, natural clocks, Turnip, PS12, separate training, reserve, absolute sleep, navigation wake. This is diagnostic FoldInputs with ordinary fills. DXVK intentionally excludes R32 and Z24 clears with watch, batch or GPU capture. `r4gate07` requested incompatible markers and stopped cleanly at the first mode check, before either capture. `r4gate08` omitted both accelerated clears. Subsequent host preflight tests cover all 64 combinations including Z24's PS12 and R32 dependencies.
* **Two complete frames.** 2,579 and 5,538, goals 0 and 2, 44,565 and 42,837 events with zero loss. Of 1,126 draws before the tree, 980 used those PS3 programs. All 980 had `c39.x=1`. Bound textures comprised 964 DXT1, 13 DXT5 and three unbound. Observed COLOR0 at +24 in the common layouts. Of 539 checked referenced vertex sets, 531 had minimum alpha 255, seven 153 and one zero. The first mesh observer reached its 96 MiB cap in the second frame. None of the 977 actual textures had direct locks. All had a different writer. One captured 512² upload locked seven staging levels with NOSYSLOCK and called UpdateTexture. Treat missing data as unknown.

**Follow the copy.** CE's static 2D route reaches `00DCAE1B`. [The pinned driver](https://github.com/doitsujin/dxvk/blob/19ed75f/src/d3d9/d3d9_device.cpp#L1089-L1176) consumes the source dirty box. A clean source can return success without copying. A small dirty box can produce partial writes. Private `b36a9eb` consumes a complete set of first full, successfully unlocked levels from SYSTEMMEM at UpdateTexture, requiring the same size, format and level count in DEFAULT. Reject repeated destinations, missing data and alias writes. Store minimum alpha over each declared vertex prefix and the exact maximum index for each triangle prefix. Unused vertices can cause conservative rejection. Against the indexed minimum the bound was never higher in 32,768 host cases.

* **Preparation.** A changed Android activity timestamp during the final pre-install check ended `r4gate09` before installation or launch. The lease closed and the protected comparison passed. Rechecked idle and the original installation before the new trial. This timestamp does not identify a person.
* **Candidate draws.** `r4gate10`, APK SHA-256 `ecbdd7e9c0abe84b6a77dc8b09877feede8b79bf8d9987594a92ba3f6f0517ae`, same settings as `r4gate08`. Only the packaged game library changed. The 545 selected calls used DXT1, wrap, anisotropic minification and linear magnification and mip filtering. All 881 matching PS3 draws had `c39.x=1`. The two frames cover different traffic. Both lost zero events.

| Frame | Goal | PS3 / pre-tree draws | Selected | Selected / pre-tree triangles | Mesh summaries at sampled calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2,572 | 0 | 521 / 621 | 377 | 157,053 / 309,456 | 7.41 MiB |
| 5,533 | 2 | 360 / 427 | 168 | 29,624 / 187,165 | 11.96 MiB |

No mesh cap hit. Of 878 bound pre-tree textures, 764 had one confirmed transfer and 114 had two. All 114 had a matching complete last source and also lacked a confirmed mesh. Across all matching calls in both frames, 36 observed staging generations supplied 626 destinations. Twenty-five sources appeared with multiple destinations.

**Do not switch shaders on this result.** A competing upload could be consumed during a pending native transfer and mistaken for data available to a second call. Graphics' host regression failed on `b36a9eb`. Core reproduced it and verified `43eb4b7` with ASan and UBSan. Keep the source busy through completion. No evidence that this race occurred on the road. The 52.0% draw and 37.59% submitted triangle fractions are screening estimates. Screen coverage and saved GPU work remain open. No shader changed in these captures. All three launches closed cleanly with unchanged slots and restored settings. Protected comparisons included reference 150.

**Compiler question.** On the host, deleting only the two-word TEXKILL preserved the other instructions, four outputs and 2, 4, 4 and 6 sampling instructions. The original and modified modules passed Vulkan 1.3 validation. Demote instructions fell from two to one in each module. The remaining alpha-test helper reads a uniform in this tool configuration. Determine whether the real pipeline specializes it away and retains an early depth path before assigning any cost improvement. Preserve all fallback draws and both [clear controls](#lab-native-pair) for timing.

<a id="lab-empty-depth"></a>
## 30 December 2026 · Does the first full-size depth clear have a consumer?

**Driver cost.** Replayed every pass from [two road recordings](#lab-road-passes) against the profiler frame number, draw count and full pass durations. In all 5,099 High frames and all 5,100 reduced frames, two full-size single-attachment sysmem passes with zero draws preceded the four-target geometry. One opened the frame. The other immediately preceded geometry. At 2040×1540 their mean durations were 0.256 and 0.231 ms, approximately 0.0758 and 0.0684 Mcycles using mean active MHz in each window. At 1224×924 the means were 0.127 and 0.111 ms. The first interval is about 1.01% of the estimated work per High frame. These durations include waits. They do not measure a removable cost.

**Application evidence.** In 16 earlier High captures and the two from `r4gate08`, the first depth-only clear preceded a Get of the current depth surface. Tracked reissued handles by registration lifetime and native token. The result matched the full-size INTZ cleared before geometry, distinct from the MRT depth target. Each frame rebound it 18 times between clears without a draw to it. Its level-zero parent had one observed texture token and no retirement. Among 75,101 bound sampler positions before the second clear, all shader signatures matched and no active VS or PS instruction referenced that slot. After the second clear, 91 possible references provide a positive control. The driver recordings are separate. Unobserved scenes, inherited state and paths skipping the second clear still need protection. Look for an inexpensive rule at the source. Never skip a clear just because its pass has no draws.

<a id="r4-worker"></a>
## 30 December 2026 · Audio worker after PGO

In [six recorded profiles](#lab-surface-data), excluding all unwind errors left 24,624 samples on worker 2009. Of 10,876 under `0123F600`, 6,217 were outside `0123DB80`. No identified `pow` occurred below `0123F600`. There were 390 on this worker in total, approximately 0.051 CPU ms per display at 251 Hz across 30,597 display intervals. No distinct `01236EB0` frame was identified. Inlining remains possible. Drop its proposed special case.

Core matched all 8,024 leaf samples from those two hot functions to ARM64 instructions in the build-ID-checked libraries. Runtime counted 117 memory operations based on SP or x29, 119 one or two instructions earlier. Register traffic cannot be isolated from useful data by the other memory mnemonics. The 1,159 `fcmp` and `b.vs` observations can also be necessary guest comparisons. Sampled instruction locations have skid. No evidence that a call-boundary rewrite here would improve the delivered frame. Revisit with a distinct measured cause. This does not resolve [DMA](#r4-dma).

<a id="lab-r4-range"></a>
## 30 December 2026 · Does the shadow shortcut actually execute and preserve HDR?

Fold8 USB Lab3, isolated IV CE 1.2.0.59, High 2040×1540, Clip Capture off, native AI, stock shadows, Turnip Adreno 840 Legacy, separate training, navigation wake, reserve and absolute sleep. PS12, R32 and Z24 live. Natural clocks and cooling. The [first range model](#lab-shadow-range) measured possible coverage. To catch [a false positive](#r4-host), tag both branches in a private replay, check every 8×2 range cell and compare all eight bytes of each HDR pixel with the game draw. Require both branches, no invalid tags, no missing observations and a clean state restore. Readback runs have no timing value.

* **Rejected before timing.** `r4gate01`, private `f62e247` from Lab3 `a835cac`, [surface fix](#lab-surface-data) `5f7b5ee` and Graphics `7899eec`, APK SHA-256 `ddfb09203231f70e615376fda03c450ea8d4eb991ebdd518af004d618c86084b`. At frame 2,633 the GPU took 2,486,287 shortcuts and 655,313 fallbacks with zero invalid tags. All 262,144 cells matched, 260,100 usable. **790,127 of 3,141,600 HDR pixels differed.** Stopped at the first rejection. Live SKIN at launch / motion / peak 30.6 / 33.6 / 35.3 °C, guard peak 37.9 °C, status 0.
* **Cause before the branch.** A new `DEF c14` took precedence over the game's `gViewInverse` input to the cascade selector at word 388. Graphics reproduced wrong results on both paths. Core independently checked static register use on the pinned PS1 and compiled the tagged and untagged paths through the pinned DXVK. Both defective and corrected programs passed SPIR-V validation. Reject any overlap with live constants.
* **One change.** Graphics `3c29f7d` moved the literal to unused `c16`. Private `855c1e4`, APK SHA-256 `e85b992e9a92ae42e6661ce5329c50d1350ea0137aa2f0252f4399d4caf565d7`. The two packages used the same training, driver, control and guard inputs. On the fixed build 74 quick, 35 targeted, 764/767 extended tests and native checks passed. Three private trace tests skipped.

| `r4gate02` | Goal, elapsed, speed | Shortcut | Twelve samples | Invalid tags | Wrong cells / HDR pixels |
| --- | --- | ---: | ---: | ---: | ---: |
| 2,649 | 0, 31.77 s, 12.89 m/s | 2,259,448 | 882,152 | 0 | 0 / 0 |
| 5,609 | 2, 130.43 s, 4.20 m/s | 2,145,347 | 996,253 | 0 | 0 / 0 |

The shortcut ran for 70.10% of the two tagged draws. Both had 260,100 usable cells. These frames establish actual execution and bitwise agreement in this replay. The untagged path, movement between samples and other scenes remain separate checks. Two display gaps of 120.62 and 112.31 ms ended within 16 ms after those Present starts. A third, 58.32 ms, ended 370 ms after the first. Exclude the run from performance comparisons. Both clears reached 20,480. Live SKIN at launch / motion / peak 28.5 / 31.9 / 36.8 °C, guard peak 37.9 °C, status 0. Both attempts closed through F10. Verified the restored isolated configuration, unchanged profile and slots, protected installs and reference 150. Released the phone after each attempt.

<a id="lab-r4-range-cost"></a>
## 30 December 2026 · Cost of the full shadow shortcut on the road

Same [Lab3 package and controls](#lab-r4-range) `855c1e4` on Fold8, no readback. The stock path identifies the eligible draw and uses the game shader. The enabled path also builds the two 512² reductions, binds the new shader and restores state. A third launch omits the marker. Judge the full frame against the [5% target](#lab-control) on matched 100–600 m motion. Check the full drives, clock and observer costs. Require both orders before selection.

**Excluded startup.** `r4gate03` reached the initial display poll. The first parser rejected ten unexamined strips before the first eligible draw at frame 1,184. From frame 1,100 through 1,183 each Present reported at most five game draws. Loading completed at 1,335, motion started at 1,658 and sampling began at 1,813. No timing result. Normal exit, configuration restored and data verified. Live SKIN 32.8 → 35.2 °C, max status 0.

**Coverage rule set before repeating.** Permit a recorded prelude only before loading completes, with at most five draws per frame from its first bypass until the first eligible shader. Require zero rejections and a constant bypass count from that first eligible draw. Verify consecutive 512-draw increments against Present numbers. At most one eligible draw can consume each frame's request. Restrict moving comparisons to entire windows between uninterrupted counter reports. Unknown head and tail windows stay in the whole-run summaries.

| Run | Mode | Live °C launch / drive / peak | Road m / moving s | Displays · FPS | Over 49.9 / 66.5 ms | Worst ms | Process CPU ms / display | GPU Mcycles / display |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `r4gate04` | Stock | 31.4 / 34.0 / 38.3 | 1,133 / 154.8 | 5,098 · 29.988 | 4 / 2 | 91.56 | 47.36 | 7.256 |
| `r4gate05` | On | 33.0 / 35.3 / 38.8 | 927 / 151.5 | 5,100 · 30.000 | 2 / 1 | 66.62 | 50.03 | 7.399 |
| `r4gate06` | Absent | 33.2 / 35.1 / 38.9 | 1,139 / 154.0 | 5,099 · 30.000 | 2 / 0 | 58.33 | 49.99 | 7.291 |

Stock / on had 5 / 8 early bypasses and no subsequent increment. Both reached 5,632 draws, with exactly one per frame from 512 to 5,632. In both drives windows 5–100 were fully bracketed. At 60 Hz p99 was 33.333 ms. Two replaced buffers on stock, none on. The 91.56 and 66.62 ms stock gaps and the 66.62 ms enabled gap had a late requested display and late third latency field. No guest Present-start interval over 49.9 ms ended from 70 ms before through 20 ms after those gaps. [The third field can be Queue](#lab-road-clock). No fence attribution.

Moving samples use actual display times and the nearest drive frame's monotonic Present clock. Restrict the measured path to 100–600 m with the largest drive sample gap plus 100 ms and another 100 ms for meter skew. Match in order on goal, visit, 10 m, 3 m/s, 10° car heading and 5% each for draws, states and constants. No frequency or performance input to matching.

* The stock / on moving section matched 14 of 29 / 37 windows. GPU 7.666 → 7.684 estimated Mcycles per display (+0.24%). Active 25.89 → 25.73 ms, mean busy clock 296.1 → 298.7 MHz. Eight pairs within 5 MHz gave +0.34%. Performance required the motion tolerances throughout 1.7 s, leaving seven pairs, 7.661 → 7.757 (+1.25%). Core reproduced that result and checked all eight possible individual pairings under those constraints. Even the best saved only 0.69%.
* Against the absent marker the enabled path was +0.80% over 15 pairs, +0.78% over ten with continuous motion agreement. Seven triplets passed the primary checks between every pair. Stock / on / absent gave 7.679 / 7.677 / 7.605. Across all road goals, 12 such triplets gave 7.361 / 7.352 / 7.356. The 25 full-route stock / on moving pairs gave +0.73%. None support the target.
* The hotter launches had similar process CPU per display. Presenter CPU differed by +5.1% between stock and on over the initial 14 pairs and −0.34% between absent and on over 15 pairs. No causal CPU penalty established. With no marker, zero gate reports and two 58.3 ms display gaps, both requested late. The first coincided with a 64.7 ms guest interval, 40.2 ms of presenting thread CPU, 20.1 ms in the backend. Those durations can overlap.
* All three finished 190 s, each with 100 display windows, both clears through 20,480, no failed or missing Presents and unchanged DMA counts (7, 7, 6 in 123 reports each). No order, deadlock or OpenAL errors. Status 0 throughout. Verified normal exit, isolated settings, slots, profile, protected installs and reference 150, then release on each. Signed Lab3 remains installed without the optional marker.
* **Stop here.** Keep stock lighting. Actual shortcut execution and identical tagged HDR did not translate into a useful full-frame gain. One order, different traffic, unmatched light and camera, and incomplete power samples preclude claims about slowdown, joules or sustained performance. No evidence warrants a reverse-order or long run. If this comparison reopens, RAGE identified PS1 `c17.xyz` as a candidate world-space light axis. Check it against the negative third column of the cascade matrix on the **same** frame. A stale matrix can pass a 0.1° tolerance.

<a id="host-default-kill"></a>
## 30 December 2026 · The simpler discard test never ran before the first tree

Host only. Graphics found that 24 of 48 distinct MRT programs with a discard share the same screen-door test. In `gta_default` PS4 (FNV64 `aa3a13ada7ea2fb3`) it depends on `c39.x`, pixel position and the green channel of sampler 10. With the verified CE mask at LOD 0 and point filtering, 64 of 64 positions survive at 1 and 240/255. At 239/255 only 58 survive. PS3 also depends on texture and vertex alpha. The pinned DXVK keeps a dynamic demote. Actual Turnip compilation and screen coverage are unknown.

**No reach in the proposed window.** Core classified all 70 distinct four-output programs by the instruction sequence through the first and only discard, resolving swizzled inline definitions. Replayed the [16 High captures](#host-shadow-stream) against shader length and FNV64, with no collisions in the input set. Of 15,046 four-color draws, 317 used this prefix. All 317 came **after** the first tree. No reason to specialize it to improve earlier depth rejection.

**What actually runs.** Before the first tree, 7,146 draws had full color masks, depth writes, no alpha test or blend and a bound sampler 10 texture. Reproduced [6,604 with a discard](#lab-lrz-mask). Four PS3 programs accounted for 6,437 draws and 2,073,644 of 2,735,664 submitted primitives. Shared bytecode prevents inferring a unique material name. The `gta_default` / `gta_cutout_fence` pair accounted for 3,131 draws, `gta_normal` 1,218, `gta_spec` 1,189 and `gta_normal_spec` 899. Two VS signatures account for 4,259 and 2,117 draws with strides 36 and 52. The other 61 used stride 44. All 6,437 were indexed triangle lists with 16-bit indices and one unit-rate stream. Stride and draw count do not prove vertex opacity or screen coverage. These captures lack the full constant, vertex and texture inputs. Preserve unknowns.

<a id="r4-dma"></a>
## 30 December 2026 · A recovered audio queue hides two different faults

In the [full High control](#lab-cold-high), `r3low02`, 658 reports sampled queue depth 8–10. The cumulative DMA count started at 1 and advanced at reports 296 and 607 (counting from 1), both at depth 10. Ordering, deadlock and OpenAL error counts stayed at zero. In `r3low04`, `r3mid01`, `r3low03`, `r3held03` and `r4gate01` the first report already showed 1–7 and the number stayed fixed.

Runtime used the [same DMA code](../runtime/audio/dsound_openal_shim.c) with a synthetic OpenAL queue under ASan/UBSan. A stale input slice and a 117 ms DMA worker delay both produced a two-second report with depth 10, count 2, −10.3 dBFS and zero errors. Only the second had a stopped source. It added five silence buffers and recovered from six to ten queued on the next tick. Core confirmed two increment sites. Count silence refills on `AL_STOPPED` separately to distinguish them. A stopped source with at least six buffers will not increment this counter. To establish an output underrun check the actual stream's xrun count. Neither the cause on Fold8 nor audibility follows from the present logs.

<a id="lab-r4-held"></a>
## 30 December 2026 · Static DXT copies are a small part of live memory on the first drive

Fold8 USB Lab3, isolated main IV High 2040×1540, Clip Capture off, private `03c8aa1`, APK SHA-256 `f6122ae2bfd6579b6061196aff9d1c8b07b8962acb3d75c0aa0d0789df4b0eef`. [Surface fix and counters](#lab-surface-data), keep copies (A). Separate training, navigation wake, reserve, absolute sleep, Turnip Legacy, PS12, R32 and Z24. Natural clocks. Both clears reached 20,480. Independent guard armed. A changed owner activity marker before the series prompted a new idle check after 180 s and a protected comparison before installation.

* **Preparation failures.** `r3held01` installed the known APK. The old two-rename helper accepted the stage series but rejected held before the first move. No launch. A separate protected check found the original active, a matching unused copy and no pending move. Left that copy intact. Tested a separate held-only helper in both directions, including rollback on a failed second move, symlinks and invalid paths. `r3held02` reached the apartment without a verified loading screen and closed before driving. Both failures are excluded from road numbers. Shortened only the wait between unknown screens after the second menu selection. Replayed five successful and two rejected histories with identical decisions and inputs.
* **Reach.** `r3held03`, snapshots near +5.6 and +185.6 s of motion. All attached 2D copies grew 19.55 → 20.28 MiB, cumulative allocation 19.55 → 20.28 MiB. Of 15.95 MiB first DXT uploads, all NOSYSLOCK, 15.56 MiB in 72 levels qualified. 53 reopened, zero level alias locks observed. Eligible capacity still unopened fell 11.58 → 11.22 MiB, peak 11.84 MiB. Mapped bytes grew 134.61 → 445.31 MiB, committed 154.16 → 466.34 MiB. The heap advised 207.0 MiB in 41 calls by the last road sample. Neither cumulative traffic nor requested capacity gives resident savings.
* **Cost and closure.** RssAnon + VmSwap 1,185.9 → 1,533.8 MiB between the first and last meter samples, peak VmSwap 14.5 MiB, 150,605 minor and 217 major faults. In 190 s, 939.6 m, 119.2 s moving. 5,099 displayed intervals in 100 windows, 30.000 FPS, p99 33.33 ms, two over 49.9 ms, max 54.17 ms, no replacements. 47.05 process CPU ms and 7.264 estimated GPU Mcycles per display. No guest gaps, skips or failures. DMA 6 → 6 over 123 reports. Live SKIN at launch / motion 30.5 / 33.4 °C, peak 38.3, status 0. Both launches closed cleanly via F10. Four settings restored, slots unchanged, original, previous Lab and reference 150 checked, reservation released.
* **Decision.** Defer releasing copies (B). Peak qualifying capacity was under 0.8% of the sampled combined memory peak. Reopen on larger live retention during revisits or measured allocation stalls. The [direct upload](#r4-host) addresses transfer instead. Runtime reproduced corruption on the real bridge with mock COM when UnlockRect repeated the old copy, and on a first partial alias write without prior level history. Require a verified fresh full lock, preserve history and suppress only the matching second transfer. No evidence that this explains the heat limit.

<a id="r4-resolution"></a>
## 30 December 2026 · Three resolutions on common moving sections

Host reanalysis of complete recordings including the [interrupted High repeat](#lab-repeat-high). High 1, High 2 and [1224](#lab-low-match) used `1cfe80d`. [1632](#lab-mid-final) used `ff071a1`. Only the two requested dimensions differ in source. The 1,597-file checksum of the last recording matched the handoff. No new endurance run.

| Selection | High 1 | High 2 | 1632 | 1224 |
| --- | ---: | ---: | ---: | ---: |
| 39 common windows, estimated GPU Mcycles/display | 7.664 | 7.720 | 6.530 | 5.618 |
| Same windows, active ms/display | 25.28 | 25.32 | 24.79 | 25.16 |
| Excluding goal 4, 29 windows, Mcycles/display | 7.609 | 7.655 | 6.501 | 5.606 |
| +5…1,025 s, all motion and stops, Mcycles/display | 7.817 | 7.739 | 6.532 | 5.662 |
| Nearest memory samples, RssAnon + VmSwap growth in MiB | 408.2 | 407.7 | 459.6 | 457.8 |
| Major fault increments in the same span | 177 | 44 | 5,461 | 35 |

Core used actual display endpoints, Present starts for the drive frame clock, and moving windows with 100 ms margins on one goal and visit. [Ordered one-to-one pairing](checks/drive_pairs.py) against 1632 retained 84 common midpoints. Requiring every pair within 10 m, 10°, 3 m/s and 5% each for mean draws, states and constants retained 39. In all 39 both High estimates exceeded 1632, which exceeded 1224. Performance independently found the same order in 27 windows with stricter motion matching. Its 174 / 212 High to 1632 pairs gave −15.9 / −15.5%, with only 1 / 0 pairs within 5 MHz. These are overlapping subsets of four trips. No inference of constant-frequency savings or equilibrium.

Camera and sunlight were absent from these records. Car heading cannot verify either. In +5…1,025 s, valid battery samples were 240/1,019, 255/1,019, 180/1,020 and 180/1,020 respectively. All fresh reports indicated USB. A [stale broadcast](../android/app/src/main/cpp/battery_meter.h) explains every unknown plug flag. None of the 39 groups had valid reports across all four windows with half-second margins. USB power remains unknown. The four clustered late intervals at 1632 shared a roughly ten-second block with 155 major faults. The block with 639 had none. Keep the traffic, clock and memory differences in the record.

<a id="r4-host"></a>
## 30 December 2026 · R4 host checks that change the next comparison

Independent host review from `00e5e2d`. These checks do not qualify a phone build.

* **Lighting.** In the `f61444c` D3D9 mock, alternating atlas values 0 and 1 and receiver depth 0.5 forced all twelve comparisons. Map and HDR both matched and reported `verified=1` with 260,100 usable cells, yet zero of 3,141,600 pixels could use the shortcut. A busy comparison can also bypass the path without increasing the rejection count. Verify actual shortcut use separately from output equality. Exercise the second-stage failure and failed target restoration. Count invalid runs. Confirm the installed Lab variant actually activates PS12 and both clears. Time stock, on and absent-marker control without readback.
* **List identity.** On an earlier lift, all 42,780 RTTI slots and 73 direct edges for 19 functions were checked against CE. The generator revision differed. The output manifest matched, full lift qualification did not. The execution record is at guest TLS +0x8C8, distinct from producer +0x8CC. Check executing state 3, kind +8, sequence +0x10 against context +0x20, bank and start marker. Water reaches 0146C280 through 0126DBF0 and a general callback at 014699C0. A full ring of 128 records could reuse the previous tail if enqueue fails. Real reach is unknown. Sample [all Draw variants](../runtime/d3d9_bridge/fold8_events.h) before forwarding. Treat a missing or inconsistent record as unclassified and preserve the original operation.
* **Uploads.** A synthetic DXT5 pair of 256² and 128² levels avoided 81,920 bytes of repeated transfer with a synchronous copy at guest 00DCADA2 to a mock locked destination. Six comparisons covered repeat access, pitch, discard, incomplete fill and lock failure. Keep the game's source and [level alias behavior](#lab-surface-data). Require a matching live full lock, address, pitch and size. Test [real bridge lifetime](checks/dxvk_lifetime.cpp) before attributing savings to DXVK or the device.
* **Attribution.** (0.548 + 0.812) / (7.483 − 5.620) explains [73% of the difference](#lab-road-passes) in the twelve matched pairs. In a [prior comparison](#lab-lit) active time moved only 25.19 → 25.14 ms. Clock changes alone nearly reproduce the cycle estimate. Check active time at overlapping frequencies as a diagnostic alongside natural clocks, actual displays, heat and charging state. Keep unmatched windows in the session record.

<a id="host-constants"></a>
## 30 December 2026 · Cost ceiling on repeated shader constants

The [timed control](#lab-lit-cost) skipped 403,741,100 of 564,081,797 submitted constants in the game mirror. The pinned [DXVK fallback](https://github.com/doitsujin/dxvk/blob/19ed75f1c86109b3a4b9dddf1937d12fc32230e3/src/d3d9/d3d9_state.h#L694-L703) already compares contiguous updates. The bridge also tracks validity and exactly which registers changed. In the [profiled drive](#lab-mix-cpu) the float setter accounted for 664 of 66,832 leaf samples, with 442 in its multi-register loop. Even deleting that loop saves at most roughly 0.35 ms of the measured CPU time per display under proportional sampling.

Mac ARM64 only. Compared a range test and four-register NEON masks to the original mirror. State, valid and dirty bits and counters matched in 6,000 ASan/UBSan examples including aliases. With about 71% of registers unchanged, four-register calls with scattered changes took 5.40 ns for NEON and 5.31 ns for a range test against 4.25 ns for the original. Sixteen-register calls with whole-range repeats favored NEON at 8.98 vs 14.45 ns. Synthetic inputs do not establish the distribution on the phone. Keep the existing setter until the workload justifies bypassing an entire update or specializing long ranges.

<a id="host-shadow-depth"></a>
## 30 December 2026 · A shadow color value cannot be recovered from hardware depth alone

Host only. The dominant shader pair on the [two High frames](#lab-sun-axis) covered 2,277 of 2,576 post-initialization cascade draws. It clamps transformed Z for position and passes a different component to R32F. Reducing the color attachment to a depth sample would lose information even before the D24 conversion.

A synthetic sweep used the same vertex program and the 16 different cascade matrices in four earlier [road captures](evidence/scene-passes.csv). Along a light ray near a texel center, step height from 12 by 0.00001 in FP32, 10,000 positions. Every matrix gave neighboring points with the same FP32 depth and texel but different FP16-rounded color values, with separate and fused operations. Example, frame 1812 cascade 1, heights 12.0013304 and 12.0013399, depth 0.40952319, colors −3.8515625 and −3.849609375 after rounding. This rules out a lossless depth-only reconstruction. It does not show a visible regression on a rendered frame.

Turnip in `r3trace38` advertised [sample locations](https://docs.vulkan.org/refpages/latest/refpages/source/VK_EXT_sample_locations.html). A conventional [multisample resolve](https://docs.vulkan.org/refpages/latest/refpages/source/VkSubpassDescription.html) requires matching formats. High converts R32F to R16F after averaging. Keep the four values and reduction order in any tile-local experiment and require a working tile path first.

<a id="host-phase-reset"></a>
## 30 December 2026 · Keep the two-report display reset

In [A38](#lab-selected-cost), three 58.31 ms intervals followed two displaced displays, a 16.67 ms request step and then a 50 ms one. All three new requests plus 6.25 ms were exactly 199,999,993 ns after the display six frames earlier. The actual acquire fences led the old slots by 15.86, 15.51 and 12.13 ms. Reclaim was absent on those frames. For 3294 separately, Render spent 31.26 ms running and 10.72 ms runnable. Its acquire fence arrived 17.93 ms late. Do not equate SF's ready column with acquire in that case.

Only A38 had the 16.67 → 50 ms pair within ten requests (±0.1 ms) in 183,595 intervals of 36 short histories. None in 163,294 intervals across sz02, sz05, scene01, joint03 and lap01. These include unsuccessful drives for event detection only. Performance replayed the [clock](../tools/android/fold8_clock.h) on the host. A third off-phase report before reset prevented the three shifts in the reconstruction. A real −4.167 ms phase change and 7.5 ms preparation gave a counterexample, changing a 29.167 ms step to 16.667 → 45.833. Keep the existing behavior. Revisit only if the pattern recurs with internal decision timestamps. The inferred submissions preceded Queue by 125–270 µs.

<a id="host-r16-predicate"></a>
## 30 December 2026 · Keep the fourth target at half precision

Host replay of 14 High 2040×1540 frames. Following texture identity from MRT slot 3 reached deferred lighting variants 7, 8 and 11 on 1, 397 and 6 draws. The original PS12 also referenced it in all 14, while the [center path](#lab-post-road) leaves out that sampler. The three light variants multiply the value by 255, subtract 128 when the product reaches 128, then compare to 7.9.

A direct R8 UNORM substitution can change this predicate. Storing 128/255 in R16F gives a product of 127.998046875 and a true result. At byte precision it gives 128, then zero and false. This is the only such change for the 256 byte-derived test inputs. Nearest-byte conversion of all half values in [0,1] changed 111 decisions. Four earlier road buffers had no positive examples and no discrepancy. No game regression was measured. Like the [stencil mismatch](#lab-s8-mismatch), it rules out a blanket substitution. Internal full-size attachments already reported UBWC in both of the [two recent drives](#lab-gmem-clear). The flag does not measure memory traffic.

<a id="host-live-skin"></a>
## 30 December 2026 · Compare current temperatures and retain conservative peaks

[Android reports cached temperatures separately from current HAL values](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/services/core/java/com/android/server/power/ThermalManagerService.java#814). On the [two completed road controls](#lab-mini-road), the higher reading at launch was 37.9 °C in both. The current readings were 34.8 and 31.0, still 36.8 and 34.5 at the start of display measurement. Previously the offline comparison used the higher reading for both purposes, masking a 3.8 °C difference.

Host fix `a7c94aa` reads current endpoints when available. It keeps both readings for peak checks. Legacy input remains readable. Native matching and GPU policy selection reject mixed sources. No phone guard changes. Checked 7,136 samples across ten earlier drives with every peak unchanged. 40 targeted, 74 quick and 767/770 extended tests passed, three private skips. Native checks passed. The [road estimate](#lab-mini-road) used within-process switches. Do not treat the two launches as a matched heat comparison.

<a id="host-mini-filter"></a>
## 30 December 2026 · Keep the five HDR reads when the camera copy is needed

Host only. The measured [256² composite](#lab-mini-road) has nine texture operations, five on the same HDR source. In the 17 earlier frames PS11 requested clamp on both axes with linear minification and magnification on sampler 2. Unlike [PS12](../fold8/checks/gpu_shader_post.py), it has no repeated loop ending in the center-only selection on the blur constant.

Used the eight archived [register sets](evidence/post-frames.csv) from the apartment and road. In an analytical subcase of the original arithmetic, use equal RGB, zero depth, mask alpha 0.5, zero bloom, adapted luminance 1. At synthetic output texel (128, 127), each of the five bilinear footprints on 2040×1540 had a private texel. Set the background to 0.125 or 0.25, another tap's private texel to 0.75, and vary only the selected tap's texel between 0 and 8. For all 40 tap and constant combinations some change moved an 8-bit RGB channel by at least three codes. The coordinates and colors are constructed examples. No device pixel or timing claim. Reject simply omitting any one of these reads. The separate question remains whether [the entire write](#lab-front-order) is known to have no consumer.

<a id="host-light-radius"></a>
## 30 December 2026 · IV already shortens the local light volume

Host only. Tested the idea of reducing a PS8 light sphere to the distance where its RGB attenuation vanishes. The exact deferred lighting pair in the four archived road frames occurred 72 times. For all 72, the VS and PS centers agreed and squared input radius times the PS factor was within 0.00001 of one. The fourth-power cutoff gives 0.661558 of the input radius. The VS **already** uses 0.662, times a separate hull factor of 1.0449 for 56 draws at radius 11 and 1.07109 for 16 at radius 30. The same shader pair occurred in all 396 PS8 calls on eight more recent [dusk frames](#lab-dusk-edge). Those frames do not establish the per-draw constants.

A smaller volume also needs to account for the facets and alpha. At the two sides of the light transition in `r3dusk03`, all 27 and 72 PS8 draws last set the RGBA write mask to 15. The shader sets its intermediate alpha to one even outside the RGB cutoff, before later material scaling. No basis to shrink the volume again or discard all zero-RGB fragments.

<a id="host-ps-prefix"></a>
## 30 December 2026 · Shader layout can avoid a small PS upload

Host replay and existing samples. [DXVK](https://github.com/doitsujin/dxvk/blob/19ed75f1c86109b3a4b9dddf1937d12fc32230e3/src/d3d9/d3d9_device.cpp#L8065-L8091) tests the first register against the highest accessed float index plus one. Its [packed layout](https://github.com/doitsujin/dxvk/blob/19ed75f1c86109b3a4b9dddf1937d12fc32230e3/src/d3d9/d3d9_shader_analysis.cpp#L45-L78) knows the first external source index too. Replayed that analysis with the pinned SM3 parser (ASan/UBSan, 413 PS and 241 VS programs, no dynamic PS indexing). Eight hash-checked older command and register traces covered 13,878 draws. Counting a fresh upload on each nonempty PS change and otherwise only changes below the high bound, 1,658 of 4,286 modeled uploads changed only floats **below** the first external read. On the four roads 1,470 of 3,098, totaling 143,552 unpadded bytes. Draw snapshots miss intermediate changes, state blocks and integer updates.

Of those 1,470, 1,464 also changed statically read VS data and six switched VS. In a [merged layout](https://github.com/doitsujin/dxvk/blob/19ed75f1c86109b3a4b9dddf1937d12fc32230e3/src/dxvk/dxvk_pipelayout.cpp#L914-L935) both update the same buffer descriptor set. Independent layouts differ. In the archived High profile `r3corelive02`, 144 of 65,608 process samples hit the inlined PS update or calls from it (verified AArch64 `PrepareDraw` 0x181d84…0x181e3f), 472 hit VS. All PS uploads together account for about 0.11 CPU ms/display on Render under proportional sampling. No estimate of driver work avoided. Defer a separate APK. If a larger change reopens this path, keep the full API mirror and existing dirty bits, skip setting a new bit only for a proven unused prefix in a static layout. Deferral in the bridge lost an unrelated write on a partial state block Apply in Runtime's host test.

<a id="host-compositor"></a>
## 30 December 2026 · SurfaceFlinger did not report an extra GPU composition

[Existing analyzer](checks/composition.py) with the isolated package identifier and Trace Processor 60. In each of `r3corelive02` and `r3ready01` all 5,101 game display times including the initial point matched DisplayFrames. Largest skew 27,735 and 79 ns. No DisplayFrame in either measured set marked GPU composition. [AOSP](https://android.googlesource.com/platform/frameworks/native/+/refs/heads/main/services/surfaceflinger/FrameTimeline/FrameTimeline.cpp#1360) derives the display flag from the GPU fence. No positive control within either whole trace, per-layer SurfaceFrames, latch or HWC snapshot. This does not establish a specific composition mode for the app. Keep the final rotation and presentation path. Revisit gralloc or an extra compositor pass only with layer evidence.

<a id="host-shadow-stream"></a>
## 30 December 2026 · Which shadow geometry could use positions alone?

Mac reanalysis of sixteen private High snapshots, two each from r3sun01, r3mask01, r3caster01, r3capture01 and r3dusk02–05. The CE vertex program 448 (c9880dc0d7d68030) reads POSITION0.xyz and matrices c0–3 and c60–63. For the matching pixel program 156 (3b27af987d770fca), [DXVK](https://github.com/doitsujin/dxvk/blob/19ed75f1c86109b3a4b9dddf1937d12fc32230e3/src/d3d9/d3d9_device.cpp#L7635-L7715) filters unused attributes but retains the input stride. [Android](https://developer.android.com/agi/frame-trace/vertex-formats) suggests splitting streams. [meshoptimizer](https://github.com/zeux/meshoptimizer#shadow-indexing) also remaps equivalent vertices in shadow draws.

Across four cascades, 35,820 of 39,266 submissions and 11,966,721 of 14,318,319 triangles (83.6%) passed a first screen. Require a successful indexed triangle list, that shader pair, zero base, minimum index, start and byte offset, one unit-rate stream of stride 36, 52, 68 or 76, 1–65,536 vertices and room for the declared 16-bit indices. On the roads that covers 3,659,089 of 4,675,005 triangles. Stride 36 alone covers 2,394,401. At dusk the respective counts are 8,307,632 of 9,643,314 and 7,782,560.

Summing vertex count × stride per draw gives 19.4–32.4 MB on the roads and 54.7–58.6 MB at dusk, against 5.65–9.55 and 17.81–19.09 MB at 12 bytes per position. Counting each within-frame buffer pair, declaration, stride and size tuple once gives 1.83–2.59 and 5.47–5.77 MB of XYZ before remapping. These are nominal spans. Buffer generations, actual referenced positions, declaration types, fetch traffic and time saved are still unknown. Count exact bytes beside the existing conservative [shadow observations](#lab-mask-light) in two costly views. Reject misses and unknown layouts. A permanent second mesh cache needs evidence of reuse, bounded memory and a gain after setup and invalidation.

<a id="lab-mid-final"></a>
## 30 December 2026 · The intermediate resolution completes 21 minutes with a cooler finish

Fold8 USB Lab3 `r3mid01`, signed diagnostic revision `ff071a17502e57135436d6538cf01865314cfb87`, APK SHA-256 `d6a9ea95cab75ca9361ee4cf51765be659d6e76f68c9a6cfe88d3c476ae3146d`. Main IV, copied High profile, Clip Capture off, navigation, absolute sleep, reserve, separate training, standard Turnip, Legacy, PS12, R32 and Z24. Natural clocks. Confirmed both resets, 2040×1540 then 1632×1232, unchanged Android surface and 60 Hz layer. Both clear counters reported 151,552. **Diagnostic only.** This reduces guest pixels by 36%, including the HUD. The current Core changes were outside this APK.

* **Route and coverage.** FoldDrive completed 1,260 s and 7,312.57 m, including 1,005.47 s moving. The first and last complete 4–6 traversals failed the motion match. Only 43 windows matched out of 73 and 88, split 14/12/17 by goal. Keep the whole drive. Match common sections with [2040×1540](#lab-cold-high) and [1224×924](#lab-low-match) by motion, camera and sunlight, with and without goal 4. Check starting heat, charging and memory pressure before attributing differences to resolution.
* **Display and sound.** 730 consecutive windows from +5 to +1,246 s, 37,228 displayed intervals at 29.999 FPS. p99 33.333 ms, six over 49.9 ms, max 70.784 ms, one replacement record. Four long intervals clustered in polls starting near +637–639 s. From +301 s, 5/28,354 (0.176 per thousand). No guest failures, skips or gaps. In 658 audio reports the DMA counter stayed at six, with zero order, deadlock or OpenAL errors. Audibility and input latency unverified.
* **Thermal response.** Live SKIN at launch / motion 31.6 / 34.2 °C. At 5/10/15/17/20 minutes 38.3/39.4/41.0/41.1/41.0 °C. Peak 41.6 °C, max status 1. The first and last minute means over +930–1,230 s differed by +0.2 °C. Holding each sampled policy0 maximum to the next reading gives 216 s at ≤1,785.6 MHz over +5–1,025 s, zero at ≤1,555.2 MHz. The [full-size pair](#lab-repeat-high) had 223/610 and 80/214 s respectively. No claim of thermal equilibrium or full-size acceptance.
* **Work and memory.** Over +5–1,025 s, 1,493.5 process CPU ms/s and 195.96 estimated GPU Mcycles/s. Over the whole measured section, 50.18 process CPU ms and 6.564 GPU Mcycles per display, GPU 74.21% active. These are work estimates. Peak sampled RssAnon + VmSwap 1,601.0 MiB, peak VmSwap 64.0 MiB. From +5.5 to +1,246.6 s, +466.1 MiB combined, 218,739 minor and 5,936 major faults on one process lifetime. The largest increment of 639 major faults at +1,005–1,015 s had no long display interval. Faults alone cannot identify swap-ins or stalls. The static DXT copy control remains unrun.
* **Closure.** Normal F10 exit. Verified the restored isolated configuration, unchanged slot set, prior Lab, protected settings and reference 150. Controller exited successfully and released the reservation at 15:27:08 UTC. No game, trace, waiting user or pending handoff on the final read-only check. Lab3 stays installed. Raw evidence kept privately.

<a id="lab-lrz-mask"></a>
## 30 December 2026 · What stops hierarchical depth updates on the road?

**Archive analysis.** In [the two road traces](#lab-road-passes) every unsplit five-attachment pass reported `lrzWriteDisableReason=Depth write + blending`, 4,552/4,552 and 4,430/4,430. Median index divided by draw count 60.29% and 57.95%. Excluded 547 and 670 frames split across several passes from that statistic. This marker ends further LRZ **writes** for the pass. It does not show the number of early rejections or the time saved. The same [Turnip reason](https://gitlab.freedesktop.org/mesa/mesa/-/blob/f5b314d7e32c9c501700d54cb0204f39627680d0/src/freedreno/vulkan/tu_lrz.cc#L1502-1526) also covers a [partial channel mask](https://gitlab.freedesktop.org/mesa/mesa/-/blob/f5b314d7e32c9c501700d54cb0204f39627680d0/src/freedreno/vulkan/tu_pipeline.cc#L3285-3327).

* Matched 420/420 frame counts around the transition in each of `r3dusk03/04/05`, with one extra driver draw per frame. In the six captured frames the five-attachment counts matched exactly and the reported index was the first `gta_trees` PS1 draw in each, 424/421, 426/430, 425/419. Blending was off. The first three masks were RGB, keeping the previous alpha channels.
* Checked 16 High frames from eight captures. After the first tree, all 4,169 full-mask, non-blended depth-writing draws had a TEXKILL in the pixel program. [Turnip](https://gitlab.freedesktop.org/mesa/mesa/-/blob/f5b314d7e32c9c501700d54cb0204f39627680d0/src/freedreno/vulkan/tu_shader.cc#L3823-3826) also restricts LRZ writes if a kill survives compilation. Before the tree, 6,604 of 7,146 draws contained it. This is shader bytecode, not measured invocation counts or proof each compiled shader keeps the operation. Do not change alpha masks or override the driver. Look instead for a proof of opaque inputs before specializing a frequent material.

<a id="lab-contact-chain"></a>
## 30 December 2026 · Keep guest registers live over a complete support search

**Host only.** An opt-in private lift `afe0088` (`precise-contact`) shares registers across five direct helpers in `01153270` and 37 in `011A8E40`. It reuses solved flags, short straight-line leaf eligibility, ordered memory and [post-return ESP](#lab-ret-esp). Retain the standalone entry points, guest return slots, register spills and argument aliases. Compared with corrected `precise-separate` just these two functions changed out of 47,333. No new native replacement. A second eligible caller, saved registers, RET 4, callback invalidation, unwind, short exit and live carry passed at -O1 and -O2.

* NDK ARM64 -O2, no training. Across 254 cases, 171,164 ordered guest accesses matched x86 on address, width, direction and ESP. Excludes the assumed-valid return slot read. The usual exceptional SSE cases needed the existing reference correction. No remaining result differences. On 131 geometry cases all observed writes, scratch, terminal state and ESP also matched the corrected control. Dynamic instructions 597,083→509,135, guest accesses 146,199 both, native stack operations 15,181→45,429. Full contacts −8.03%, initialized searches −10.06%. Support stack frame 288→832 bytes.
* Runtime executed the ARM64 bodies natively on M5 Pro, 102 synthetic inputs at varied alignments and orders. Full search median −20.86% and −19.98% in two series, faster in 1,187/1,188 paired measurements. The earlier assembled prototype was within 0.15%, with 892 more bytes of code. The old 1.66–1.84% inclusive support share suggests a few tenths of one percent of process CPU if the gain transfers. No measured improvement on Fold8. Compare on the next lift retraining, including native stack traffic, a collision and unrelated work. Keep identical guest semantics or fall back to the corrected separate control.

<a id="lab-shadow-range"></a>
## 30 December 2026 · Can an exact depth range answer all twelve shadow comparisons?

Fold8 USB Lab3, diagnostic `a9d2094` from Graphics `fbc67ff`, APK SHA-256 `027fb631cca3446e8fd00838b7d0173b0913cddec7474e1f064318c910be7e83`. IV High 2040×1540, Clip Capture off, navigation, absolute sleep, reserve, separate training, Turnip Adreno 840 Legacy, PS12, no R32/Z24, watch or batch. Read back the live R16F atlas and a temporary output of the original comparison sequence at two points. No timing inference with readback.

| Frame | All twelve agree | Answered from bounds | Full 8×8 groups | Full 16×8 rectangles |
| --- | ---: | ---: | ---: | ---: |
| 2585 | 81.92% | 69.93% | 29,731/48,960 | 14,199/24,384 |
| 5537 | 93.89% | 78.19% | 33,938/48,960 | 16,276/24,384 |

Both used 8×2 cells. Neighbouring extrema, bias margin and fallback at the atlas edge settled 4,653,307 of 6,283,200 pixels with zero wrong answers and zero invalid records. These rectangles model coherence, not hardware subgroup assignments. At 12 point samples per pixel the full 16×8 cases alone cover 21.81/25.00 million taps. A two-stage model reads 4096×1024 half-depth once, writes 512² pairs of halves, reads four pairs and writes one per cell, then reads one pair per output pixel. Net 15.61/21.70 MiB fewer logical bytes at that coverage. Actual bandwidth, divergence, dependencies and new render passes could erase it. Four pairs **per pixel** would already cost more logical bytes than those avoided. Keep the current pass until an exact, bounded prototype beats it at full frame with both clears active.

`r3range01` opened the apartment after both menu selections. The detector missed the short loading transition and rejected the run before driving. Live SKIN 27.3→30.0 °C. Verified orderly close and exact High/off settings in a subsequent protected check. The unmodified repeat `r3range02` passed the loading sequence and completed the 190 s drive, 28.3→37.7 °C. Both status 0, natural cooling, copied slots unchanged, clean close, profile restored, reference 150 and protected packages rechecked. Host 74 quick, 764/767 with three private skips and native checks. The production shader is unchanged.

**Separate stop.** Graphics confirmed the second PS34 depth restore has the same source and destination as the first across 22 captures. High has 179–241 intervening depth-write-enabled commands. Water can change stencil 7 to 23, the radar tests depth immediately and its local clear misses later consumers. The entire group including HUD took 0.442–0.537 ms in four earlier views. Keep the restore.

<a id="lab-turn-replay"></a>
## 30 December 2026 · Compare the turn separately and retain the original lighting path

Replay of [three completed or stopped drives](#lab-repeat-high), [both road traces](#lab-road-passes) and earlier High captures. No new phone work.

* **Peak vs average.** Benchmarks found 12.51/12.50 GPU Mcycles per Present in the two High windows containing the third Y=124 crossing, 11.67/11.79 on the fourth. At reduced resolution the third came at +740.55 s, before the earlier scene's dusk transition. The two High crossings came after +820 s. Stops lasted 10.4/5.3/0 s for High/low/High. The fourth approaches differed by up to 44% in draws. Keep both visits for stress testing. Compare resolutions only on matched motion and light. The crossing alone cannot establish equal work.
* **Memory.** Performance confirmed +30.45 MiB swap near +291 s in `r3low21`, before charging. A further +17.99 MiB and 628 major faults near +332 s coincided with changing power and background load. Core reconstructed both 50 ms display intervals in polling windows starting at +137.6 and +474.2 s, outside that spike. Conversely the hot `r3low04` window near +811 s had 11.02 Mcycles and zero major faults. Check [upload copies](#lab-surface-data) for memory headroom and hitches. Do not expect this to explain the peak.
* **Daylight.** Graphics identified the expensive group as PS1 through the draw before PS20. Eight road frames contained 83–107 commands including local lights, sky and 20–21 water draws. Stencil belonged to a different target. In [four older road captures](evidence/post-frames.csv) the candidate black albedo and zero material red covered 10.45% of pixels, 9.94% in full 8×8 groups using the saved planes. 9.90% of the image already fit whole groups at depth 1. The red zero mask changed for 21,469 pixels in one frame between MRT and tone, none under black albedo. These snapshots cannot prove the intervening shader inputs or finite arithmetic. Do not add a branch for this footprint. Keep the range check separate.
* **Render.** Runtime found 1,965 of 4,844 sampled `00DB6180` stacks in `r3corelive02` already inside DXVK. Removing a repeated index binding with 14 free queue words changed when the draw was sent. A guarded alternative grew 1,648 → 3,136 bytes and changed 719 → 684 instructions on an empty queue but 738 → 768 at that boundary. Keep current submission semantics.

<a id="lab-ret-esp"></a>
## 30 December 2026 · Commit ESP before a caller can touch guest memory again

**Host reproducer.** Rebuilt all 47,333 functions and matched every hash in the trained `precise-separate` input. Tested the ARM64 text from `r3corelive`, `r3low` and `r3mid` against CE x86 in emulation, matching the packaged text and build IDs. In `00D998A0 → 00D99850`, Clang inlined a RET 4. At guest accesses `00D998B6/BA/BE`, ESP was eight bytes too low. The result at normal return still matched. Runtime found no callback in this gap and no route from a hardware fault to guest RaiseException. No demonstrated session failure. The lifter still assumes a valid return slot.

* [Fix](../tools/lift/gta4_lift.py) `bfafcac`, integrated in `4a3d6b6`. Publish the post-return ESP in ordered modes. [Short and promoted cases](../tools/lift/registers_test.py) caught the missing store. The first attempt missed one REPZ RET among 76,875 sites. Corrected and checked every output, including RET imm16. Two isolated functions accepted the original IR profile and both control bodies matched the original machine code. At one and three records, 105/131 instructions became 106/132 with zero discrepancies in ESP. The old profile **failed** full-unit compatibility. Retrain on the next new lift. Keep signed controls unchanged.
* Without PGO, 5,589 functions grew from 5,810,784 to 5,813,508 bytes. Across 254 cases, 171,164 guest accesses per build matched x86 order, width and ESP. Used the [existing SSE reference](checks/ce_sse_reference.py) for special-value differences in raw emulation. Core 74 quick, 767/770 host with three private skips and native checks passed. No device run of the fix.
* **Contact cost.** In [six road profiles](#lab-surface-data), `01199040` was on 17,059/396,137 CPU stacks. Giving Clang both leaves of `01153270` without the fix delayed ESP by four or twelve bytes. With ordered returns on those leaves and matching profile counters, total instructions fell 1.37% over 131 inputs, yet rose 1.44% on 30 contacts. Forcing early inlining invalidated the profile. A separate untrained test sharing guest registers as in private `a21be4b` saved 13.63% overall and 8.03% on those contacts. Its support body grew 9,004 → 11,268 bytes. Host stack accesses tripled. Guest values, writes and ESP matched the control including the [rounding counterexample](#lab-store-end). Check the wider chain before spending a run on this. No performance change enabled.

<a id="lab-surface-data"></a>
## 30 December 2026 · Preserve mapped texture data through level surfaces

Host defect, fixed in `5f7b5ee`, integrated in `df0a117`. On `a835cac` and all three private `035d12c` modes Runtime filled a 256² DXT5 texture. The first READONLY through GetSurfaceLevel(0) returned zeros. Updating one block through the surface also changed 65,265 unrelated bytes in the pattern. Core reproduced the failed first comparison on `189ea87`. Separate first-write flags missed the shared backing store.

* [The bridge](../runtime/d3d9_bridge/dxvk_backend.cpp) now follows the parent's face and mip through surface reissue. Read existing data for READONLY and partial updates. Skip the copy for a fresh full write or effective discard. A failed external copy can now cost a conservative extra read. [Tests](checks/dxvk_lifetime.cpp) caught the old implementation, a READONLY-only fix and a missing face key. First fresh upload also passed with source bytes inaccessible to ASan. Mac ASan/UBSan, TSan and Android ARM64 compilation passed. Core 74 quick, 767/770 host with three private skips and native checks passed.
* **Reach is open.** In 17 earlier frames, 833 surface acquisitions, zero corresponding LockRect calls. Six earlier road profiles (`r3corelive02`, `r3sz01`, `r3graph01/02`, `r3ready01/02`), each checked against the packaged build ID, had 396,137 CPU samples, 26,997 with unwind errors. Only 59 identifiable 2D lock/unlock stacks, all Render below `00DCAB50`, 48 in memmove. These are sample counts. No evidence yet connecting the defect to the road texture or a hitch.
* **Memory trial.** CE at `00DCACBB` selects [NOSYSLOCK or DISCARD](https://learn.microsoft.com/en-us/windows/win32/direct3d9/d3dlock). The original zero-flags-only probe would miss ordinary uploads. Both sides of private `03c8aa1` include the alias fix. Compare keeping a copy with releasing it after upload of a full, tightly packed static DXT level ≥16 KiB, flags zero or NOSYSLOCK. After both test levels and an alias were reopened, both variants held 147,456 bytes. Cumulative allocations rose from 147,456 to 230,400 in the release case. Copied bytes matched. Mac ASan/UBSan, TSan, 74 quick, 764/767 host with three private skips, native checks and packaged routes passed. No device run of either fix yet. Compare actual held bytes, reopens, allocator advice, faults and [anonymous plus swapped memory](#lab-repeat-high) through revisits before deciding.

<a id="lab-road-passes"></a>
## 30 December 2026 · Where the smaller image saves work on the road

Fold8 USB Lab `r3low11/13`, [same APK](#lab-cold-high) `1cfe80d`, SHA-256 `da9eb459492367773dfccb2224d3c89d03141cb5d1acc628f3f64ca7becba352`. Main IV, High, Clip Capture off, navigation, absolute sleep, reserve, separate training, standard Turnip, Legacy, PS12, R32 and Z24. Both clear counts reached 20,480. 60 Hz layer and fixed output, two full-size resets A and a 2040×1540 to 1224×924 reset B. **Diagnostic only.** Added Turnip pass tracing on both. No batch, watch or per-draw GPU queries. Natural clocks. Differing traffic, order and live SKIN at motion (35.9 vs 33.5 °C) preclude a thermal conclusion.

* **Whole recordings.** 822.83 and 938.78 m over the drives. Each measured 100 windows, 5,098 display intervals. A/B gave 29.994/29.988 FPS, p99 37.5/33.33 ms, 1/3 above 49.9 ms, 1/2 replaced buffers after matching repeated history, maxima 83.23/95.70 ms. 51.17/48.91 process CPU ms and 7.483/5.458 estimated GPU Mcycles per display. Max guard 39.9/37.9 °C, status 0. No new DMA counts in motion or guest failures. Both closed cleanly. Restored and verified the Lab profile, settings and protected installs including 150.
* **Interrupted preparation.** Between these runs `r3low12` detected a change to the activity marker while switching isolated settings, before game launch. Stopped. After confirming idle, a separate check found the expected original in the holding directory and no live slot. Verified hashes and restored that directory. The private controller now does the two same-filesystem renames in one checked call and rolls back a failed second move, with activity checks on either side. Tested both directions and forced second-move failure on host. A disconnect still requires inspection.
* **Matching.** Counted consecutive pieces of one full five-attachment MRT or one 2048² shadow pass together, preserving elapsed times and draws. Checked four cascades and the per-frame difference of exactly three draws between guest and driver across 5,099/5,100 Present starts. All windows included. Between 100 and 600 m, 20 moving pairs within 10 m, 10°, 3 m/s and the same goal saved 25.1%. Requiring draws, state and constant counts within 5% kept 12 pairs, 7.483 → 5.620 Mcycles per display, down in all 12. Excluding the late windows and three windows either side left 11 pairs, −24.89%. Active time 25.46 → 25.18 ms at 295 → 223 MHz in the 12.
* **Attribution.** Pass duration times mean active MHz in its window estimates work, including any waits. These are not per-pass counters. Sums 7.348 → 5.473. Geometry MRT saved 0.548 and the interval to the first half-size target saved 0.812, together about 73% of the counter difference. Its third group alone fell 0.843 → 0.318. Two empty full-size depth passes saved 0.093 and the fixed 256² composite saved 0.215. Final output cost **increased** by 0.104. Cascades, atlas and both square targets changed by ≤0.024 each. All were sysmem. Keep PS11 until [future reads](#lab-front-order) can be ruled out. Check actual depth ranges in the costly lighting group before considering a short path. Verify identity and intervening writes before attributing either empty clear to redundant work.
* **Independent controls.** Benchmarks found −25.3% in nine stricter pairs. In the long drives after 600 m, 51 pairs gave −28.5%, with a median time difference of 93.5 s. Camera and sun were not measured in those windows. Performance placed the largest difference after the MRT in all 27 pairs, 1.46 → 0.63 estimated Mcycles. The whole-frame gap was 1.94 without pass tracing and 1.90 with it. The traced drives used 75/58 extra process CPU ms/s over +5…168 s with differing traffic. Keep light collection for the final comparison.

<a id="lab-weight-compare"></a>
## 30 December 2026 · Restore the CE unordered weight comparison

Merged Runtime `6505561` in `0d1c348` after reproducing the original failure through the registered override. For [the issue identified upstream](https://github.com/haha2345/gta4-recomp/pull/9), a NaN sum or remaining budget sets the original COMISS flags for JBE. The native `<=` missed that case. Use `!(sum > remaining)` and leave ordinary arithmetic in its original order. The CE blend node allows 32 weights in total. The valid inputs checked do not justify another storage or dispatch mechanism.

Runtime compared the original CE path to a separate Release ARM64 build with profile use, four rounding modes and both output values and write order. Mismatches fell from 2,048 to zero in 9,724 synthetic cases and from 12 to zero in 24 checks through the caller chain. Core's new registry probe failed on the previous source and passed with the change, including TSan. 74 quick checks, 767/770 extended and the native suite passed. Three private cases skipped. No phone run contains this change yet. Occurrence during play is unknown. Defer [short-list specialization](https://github.com/haha2345/gta4-recomp/pull/10) given the fraction of total work and the caller's dependence on mutable data.

<a id="lab-power-channels"></a>
## 30 December 2026 · Direct power accounting on this Fold8

Two short checks on USB during natural cooling with IV closed, current owner and thermal checks, no change to power or network settings. The Android `powerstats` service was registered, the default `android.hardware.power.stats.IPowerStats` AIDL instance was not visible. The unfiltered text dump succeeded with zero non-newline bytes, without a permission or timeout message. [AOSP](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/services/core/java/com/android/server/powerstats/PowerStatsService.java#235) can return no text with no logger. This alone does not establish the vendor implementation. No history requested.

Used the power-only configuration in local `11f82b3` for 30 s. Requested [Perfetto](https://perfetto.dev/docs/data-sources/battery-counters) battery data at 500 ms, hardware rails and entity residency, plus statsd 10038 at 5 s. Import returned one `power_rail_empty_packet`, one `entity_state_residency_invalid`, zero measurement slices and only five battery tracks with 61 samples each. Charge stayed at 3,738,000 µAh. Current changed sign (33 positive, 27 negative, one zero). USB input and total device power remain unknown. Do not equate battery current, KGSL counts or SKIN with joules per display. No further power probe on this setup without a new source. Trace closed, no game launched, original files, Lab and reference checks unchanged.

<a id="lab-repeat-high"></a>
## 30 December 2026 · A repeat reaches the thermal stop on the last heavy turn

Fold8 USB Lab `r3low04`, [identical High A](#lab-cold-high) `1cfe80d`, SHA-256 `da9eb459492367773dfccb2224d3c89d03141cb5d1acc628f3f64ca7becba352`. Main IV, 2040×1540, Clip Capture off, PS12, R32, Z24, navigation, absolute sleep, reserve, separate training, standard Turnip, 60 Hz layer. Confirmed both full-size resets and 139,264 reported replacements of each clear. **Failed the 20-minute criterion.** The 44 °C early stop closed the session at +1,157.3 s of motion, goal 4. Peak SKIN 44.1 °C, max system status 2. No higher limit or restart.

* **Heat and headroom.** Launch 30.6, motion 33.5 °C, 1.1 °C above the first A at motion. At 5, 10, 15 and 17 minutes, 39.3, 41.0, 43.1 and 43.4 °C. For the common +5 to +1,025 s the two A runs used 1,538.3 vs 1,586.2 process CPU ms/s and 234.51 vs 232.17 estimated GPU Mcycles/s. Holding each sampled policy0 maximum to the next reading gives 223 vs 610 s at ≤1,785.6 MHz, including 80 vs 214 s at ≤1,555.2 MHz. The [smaller guest](#lab-low-match) had zero seconds that low. Caps do not give actual clocks, work or power. CPU demand, traffic and starting heat varied.
* **Timing.** 677 windows, 34,526 display intervals, 30.000 FPS, p99 33.536 ms. Nine exceeded 49.9 ms, max 54.167 ms, no replacement. From +301 s, nine of 25,653 (0.35 per thousand). At the heavy stoplight around +811 s the ten-second window reached 5,786 draws, 2,179 process CPU ms/s and 11.02 GPU Mcycles/display without a long interval. SKIN rose 41.8 → 43.1 °C across three windows. Whole measured section 53.22 CPU ms and 7.80 GPU Mcycles/display, 76.0% active. No guest failures or gaps, DMA 7 → 7 and zero order, deadlock or AL errors across 605 reports. Audibility and input latency unverified.
* **Replication.** Performance found 7.825 vs 7.802 Mcycles/display across 308 pairs of moving windows matched by place, course, speed, draws, states and constants. Peaks on the third visit to goal 4 were 12.505 vs 12.497 and on the fourth 11.665 vs 11.791. Benchmarks found 6,648 vs 6,611 m to the stop and 235.5 vs 259.5 s stationary. Only the first full segment 4–6 passed strict coverage. The +973 s descent stayed within 1.47 m, 0.23 m/s and 1.22°. Starting heat accounts numerically for most of the final gap (rise 10.4 vs 10.6 °C), with no causal isolation. Reuse the preselected turn trigger.
* **Resident memory is misleading alone.** Between +5.5 and +464.6 s in the [stock-clear C](#lab-native-pair) and the two A runs, RssAnon rose 361.1 / 404.7 / 401.8 MiB but VmSwap rose 49.0 / 0 / 0. Combined increases 410.1 / 404.7 / 401.8 MiB, major faults 2,131 / 38 / 4 and minor faults 196,603 / 195,339 / 190,070, same process start time throughout each drive. In C alone, 628 major faults between +322 and +332 s. They cannot establish the file or a cause for the later AI stop. Check actual live staging bytes, allocation churn and faults together. Peak RSS this A 2,087 MiB.

Clean F10 shutdown, verified stop sequence and restored copy, settings, slots, protected builds and reference 150. Keep the integrated clears and next check the cost of the same view at intermediate size. No M4 pass.

<a id="lab-native-pair"></a>
## 30 December 2026 · The paired shadow clears lower work at full size before a blocked return

Fold8 USB Lab `r3low21` C vs [`r3low02` A](#lab-cold-high), [same signed build](#lab-low-match), same 2040×1540 High, main IV, Clip Capture off, navigation wake and PS12. C alone returned both R32 and Z24 to the original commands. No GPU tracing or readback. Live SKIN A/C 29.8/29.7 °C at launch, 32.4/32.7 at movement.

* **FAIL no-travel** at +555.466 s, second visit to goal 4. After the last 23 m progress at +477.333 s the maximum displacement was 13.70 m in 78.133 s. From +482.666 s the car stayed within 0.65 m near (1389, 180). No light signal, even through the brief 0.927 m/s at +517 s. The first visit and all four A visits passed nearby. Simulation and presentation continued. Unknown obstacle or AI state. Keep the 23 m/78 s criterion. No late turn evidence from C.
* **Before the stop.** A/C +5…25.4 s, 2,966/2,957 draws, estimated GPU 7.50/8.22 Mcycles/display. At +300 s the cars had traveled 1,605/1,849 m. From +5 to +464 s, 7.45/8.11 Mcycles, active fraction 75.3/76.0%, active clock 297/320 MHz, CPU 1,449/1,472 ms/s. Benchmarks excluded the second approach. All 106 moving pairs up to the second arrival at goal 3 favored A, 7.35/8.16 Mcycles. Away from goal 4, 51 pairs within 5% on draws, state and constants gave 7.27/8.13. Performance's overlapping selection favored A in 108/108, including 14 pairs with equal CPU ceilings at both endpoints. These are windows in one comparison. No matching sunlight evidence.
* Live SKIN at 5 minutes 38.5/39.1 °C and near +464 s 39.2/40.2. First three consecutive policy0 ceilings ≤2227 MHz from +297/+194 s, first status 1 at +715/+368. C reached 41.5 °C after the long standstill. Different timing, traffic and truncation prevent a time-to-stop estimate. Keep the pair at full size. Repeat A to check run variation.
* **C including the failure.** 324 intact windows, 16,524 intervals, 30.000 FPS, p99 33.333 ms, two at 50 ms, none longer, no replacements. CPU 49.95 ms and GPU 8.22 Mcycles/display, peak RSS 2,023 MiB. One DMA increment between +137.35 and +139.35 s, zero order, deadlock or AL errors in 306 reports. F10 exit, restored test copy and unchanged slots, High/off, protected installations and reference 150 verified.

<a id="lab-low-match"></a>
## 30 December 2026 · A second pixel contrast separates skin temperature and CPU caps

Fold8 USB Lab `r3low03`, [same APK](#lab-cold-high) `1cfe80d`, SHA-256 `da9eb459492367773dfccb2224d3c89d03141cb5d1acc628f3f64ca7becba352`. Main IV, High, Clip Capture off, PS12, R32, known stencil, navigation, absolute sleep, reserve, separate training, standard Turnip, 60 Hz layer, same copied slot and collection. A is the [full-size run](#lab-cold-high). B changed 2040×1540 to 1224×924 after reset. The Android surface and layer stayed the same. B changes the image and is not an acceptance candidate.

* **Early heating.** A → B, live SKIN 29.8 → 30.0 °C at launch, 32.4 → 32.8 at first motion. Medians around 90 s (±5 s) 36.1 → 34.9, around 5/10/15/17/20 minutes (±10 s) 38.5/39.4/42.2/42.0/42.3 → 36.5/38.0/38.7/39.4/39.0. CPU0–5 ceiling first ≤2,227.2 MHz on three consecutive samples at +297 → +677 s. Minimum 1,555.2 → 2,112 MHz. Separate the cap from a thermal shutdown.
* **Same time range as the earlier comparisons.** +5 to +1,025 s from first motion, including stops. 30,598 → 30,599 displayed intervals. Process CPU 1,538.3 → 1,453.8 ms/s. Estimated GPU 234.51 → 169.86 Mcycles/s (−27.6%), active 75.71 → 75.92%, active mean 309.75 → 223.75 MHz. Over +5 to +97 s, 7.950 → 5.578 Mcycles/display, and to +301 s, 7.431 → 5.325. No validated joule measurement. This is the scale of a changed workload. It does not imply the same gain at full resolution.
* **B completion.** 8,221.71 m in 1,260 s, 1,074.67 moving, 136.80 at signals. Max sampling gap 281 ms. B passed its own progress and first vs last 4–6 check (65 windows of 71 and 76). 37,229 displayed intervals over +5…1,246 s, 30.000 FPS, p99 33.333 ms, three at 50 ms, none longer, no replacements. From +301 s, two of 28,356. Process CPU 48.46 ms/display, estimated GPU 5.65 Mcycles/display, peak RSS 2,062 MiB. Both clear counts reached 151,552. No new DMA count during the drive (7 on first and last of 657 reports). Peak SKIN 39.7 °C, highest status 0, vs 42.9 and 2. Clean F10, copy restored. Settings, slots, prior Lab and reference 150 unchanged.
* **Matched route.** The first goal was reached 31.5 s later in A. The 90 s snapshots already differed by about 195 m traveled. Between runs the three complete 4–6 traversals matched 59, 48, 47 moving windows. Only the first passed. At the third turn, speed differed by up to 3.10 m/s. At the fourth, motion passed but draws differed by 14.5% and time by 126 s. At +822 s A was still at goal 4 and B already on goal 5. Do not equate time-matched views. The preset [turn trigger](#lab-cold-high) selects visit four in B, around +1,005 and +1,019 s.
* **Cross-check.** Performance paired 168 moving 1.7 s windows by visit, goal, position within 10 m, speed within 3 m/s, heading within 10° and draws, states and constants within 5%. All 168 favored B, mean 7.69 → 5.58 Mcycles/display. Benchmarks independently excluded goal 4 and used 100 ms margins. All 85 remaining workload matches favored B, 7.73 → 5.56. These are overlapping selections from two trips, not independent replications. After +1,045 s in B the mean draw count fell from 3,690 to 2,784. Flat late temperature does not establish balance at sustained heavy load. Keep full resolution, isolate the existing clears at full size and rank recurring passes by measured cost.

<a id="lab-cold-high"></a>
## 30 December 2026 · A cooler start finishes the full-size drive with two DMA warnings

Fold8 USB Lab `r3low02`, [same private APK and setup](#lab-low-stop) `1cfe80d`, SHA-256 `da9eb459492367773dfccb2224d3c89d03141cb5d1acc628f3f64ca7becba352`. A, no pixel marker. Verified both 2040×1540 resets, full-size INTZ and the 60 Hz layer. Same profile, High, Clip Capture off, Turnip, 30 cap, PS12, R32, paired stencil, navigation, absolute sleep, reserve and separate training. Both clear counters reached 151,552. Natural cooling and USB. PowerStats returned no nonempty lines between tests. No joule estimate.

* **One completion.** 7,316.85 m in 1,260 s, 1,005.60 moving, 192.80 at signals, longest sampling gap 270 ms. Passed the 23 m progress check. First and last complete 4–6 traversals matched 55 windows of 74 and 72 (20/21/14 by goal). Peak sampled RSS 2,086 MiB, last 2,086. F10 closed normally. Restored and checked isolated settings, slot set, prior Lab and reference 150.
* 730 continuous windows from +5 to +1,246 s. 37,228 displayed intervals, 29.999 FPS, p99 33.334 ms. Seven over 49.9 ms, max 91.548 at about +194 s, one replacement record. From +301 s, 5/28,355 (0.176 per thousand). From the first 1,555 MHz limit at +852, 2/11,832. Both later slices 30.00 FPS, max 50 ms. DMA counter 1 → 2 between +535.84 and +537.84 and 2 → 3 between +1,158.15 and +1,160.15. No order, deadlock or OpenAL errors in the 658 reports. Both stale input and restart in [the mixer](../runtime/audio/dsound_openal_shim.c) can increment it. Cause and audibility unresolved.
* **Starting heat matters.** Live SKIN at launch / motion 29.8 / 32.4 °C vs [33.1 / 35.6](#lab-corelive-heat). At 5/10/15/17/20 minutes 38.5/39.4/42.2/42.0/42.3, peak 42.9, status 2. First three consecutive readings with the first CPU policy limited to 2,227 MHz or below at +297 vs +41 s. From +5 to +597 s, estimated GPU 7.389 vs 7.387 Mcycles per display. Full run 51.75 process CPU ms, 7.87 GPU Mcycles per display.
* **Repeat the signal and turn.** In successive 10.2 s windows starting at +821, +831 and +841 s around goal 4, draws averaged 5,703 / 5,658 / 4,550, GPU 10.70 / 11.08 / 12.07 Mcycles per display. Live SKIN 40.5 → 42.2 °C. At +1,127 and +1,137, 3,631 and 3,750 draws still reached 10.06 and 10.34 Mcycles. The five-minute slice (+930–1,230) gained 0.75 °C between its first and last minute means. No proven plateau. Compare from a similar start and recheck audio. Full size needs an independent repeat.

<a id="lab-low-stop"></a>
## 30 December 2026 · A large pixel contrast changes early heating before the route diverges

Fold8 USB Lab `r3low01`, private `1cfe80d`, SHA-256 `da9eb459492367773dfccb2224d3c89d03141cb5d1acc628f3f64ca7becba352`. The [integrated build](#lab-corelive-road) plus the [guest-size diagnostic](#lab-pixel-cost). Only the recompiled library payload changed. Main IV, High, Clip Capture off, 30 cap, 60 Hz layer, Turnip, Legacy, PS12, R32, paired stencil, navigation, absolute sleep, reserve, separate training and [light collection](#lab-observe-lite). B requested 1224×924. First reset 2040×1540, second 1224×924 on the same 2040×1540 surface. **Diagnostic only.** 64% fewer pixels including the HUD changes quality. 74 quick and 764/767 extended tests, three private skips, native passed. Checked packaged direct calls and dispatch targets.

* Interrupted by the activity guard at 1,006.8 s of driving. Last row moving to goal 6. 589 intact display windows, 30,038 intervals at 30 FPS, p99 33.33 ms, one 50 ms interval, no replacement. Live launch 33.5 °C, movement 35.0, peak 39.1, status 0. No F10, complete profiler footer or final depth-size check. After idle, verified the APK, copied save and both sets of four settings files. The first attempt to move the read-only copy left both directories in place. Restored write access to that temporary directory for the move, restored the exact settings, checked hashes and archived the ten verified trial files. Trial, older Lab and reference 150 checked.
* Against [earlier full size](#lab-corelive-heat), Benchmarks found 1,679 vs 1,671 m in 300 s with 1.07% fewer draws and 5.2 s more stopped. SKIN 35.0 → 37.3 vs 35.6 → 40.0 °C. At 900 s 39.0 vs 42.1, but 4,945 vs 5,485 m. Do not equate late workload. Through 994 s from +5 s estimated 5.64 vs 7.69 GPU Mcycles per display, 76.4 vs 75.8% active at 222 vs 305 MHz. Process 1,452 vs 1,610 CPU ms/s. Performance found no strict pairs matching CPU limits. On repeated full-size visits alone Render went from 12.27 to 13.29 ms as the ceiling fell from 1,786 to 1,555 MHz across 25 pairs. Shorter CPU time need not mean fewer instructions.
* [PowerStats](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/services/core/java/com/android/server/powerstats/PowerStatsService.java#259) did not return recognizable channel headers between launches. USB battery status cannot establish joules. Repeat both sizes on this APK from similar temperatures and compare actual early work, hot visits and the full session. Check which road passes scale at 30 FPS. Keep the full-size target.

<a id="lab-ready-256"></a>
## 30 December 2026 · A fresh Turnip buffer reaches the draw stream off the command thread

Fold8 USB Lab. Main IV High at 2040×1540, Clip Capture off, [integrated profile](#lab-corelive-road), 60 Hz layer, PS12, R32, known stencil, navigation, sleep, reserve, Legacy. No origin tracing. Only the packaged Turnip build differed. Same compiler, options, ABI, dependencies and 14 SPIR-V modules. Host sanitizer tests included 20,480 concurrent requests, failures and device shutdown. Each APK passed 74 quick, 764/767 extended tests with three private skips and native checks. [Design and limits of the replay](#lab-reclaim-demand).

* **B first** `r3ready01`, private `c9c8de6` APK `d21867ce6c2a3bdcd533f4e2d8ac2036802a7b65947dfb73a695d413b93c2472`, driver `bd3e5817e8de593e528712c92bfa51d2c08df0c2c4f509d4ee8ceab593e4dfc8`. One fresh read-only 256 KiB block ready or in preparation after the first eligible miss, never on a submit thread. No reuse. Draw 69/69 and draw substream 2/3 hits over the process lifetime, four IB1 requests excluded. 72 prepared, no failures, maximum 5.442 ms. During 5,100 display intervals, 62 exact +256 KiB steps on the worker, zero on dxvk-cs. Worker CPU 0.0058 ms per display, 15.97 ms total direct reclaim, maximum 1.38. Command thread 19.44 ms total, maximum 0.41. Peak sampled GPU allocation 1,547 MiB.
* **A** `r3ready02`, private `4b6b8da` APK `0330639c0d2bf1523c4533fecf265dc050b91a98778b39b5b830334d1a1288b6`, stock driver `85bb3b31c976cd62ea7a41e0169d1977b03396bbc7a06cfbef19d73b4cca53de`. 68 exact +256 KiB steps on dxvk-cs, 58.72 ms total reclaim, peak sampled GPU allocation 1,556 MiB. A 29.12 ms reclaim overlapped 28.32 ms of a 50 ms display interval. The next positive step 2.56 ms later was **128 KiB**, outside B's coverage. Another 50 ms interval had no direct reclaim.
* Both completed at 30.00 FPS. B then A live app start 31.8/32.8 °C and peak 38.9/39.3, status 0. Travel 1,131/940 m. 5,100/5,099 intervals, p99 33.33/37.50 ms, max 41.67/50.00, zero replacements. The two unmatched Queue events in A had real display fences. They were the two 50 ms intervals. At #3254 the first Queue after reclaim came 33.74 ms after the preceding display, 5.91 ms after reclaim, ready at 48.17. At #6793 Queue was +27.64, ready +37.09. Same associations at both clock bounds. Keep both in the display series.
* Process 49.95/50.08 tick ms and estimated 7.284/7.348 GPU Mcycles per display. Excluding ±2 s around the unmatched events for attribution gave 21 moving pairs of 31/33 windows at 100–600 m. Eight also fit 5% work and clock limits, 51.55/52.99 scheduled CPU ms and 7.32/7.35 Mcycles, unchanged across the one-frame choices. DMA underruns rose 1 → 4 during B, stayed at 7 in A. Cause and audibility unknown. Both clean F10 exits. Verified settings, copied slot, older Lab and reference 150.
* **Keep stock.** The worker served actual requests. No long 256 KiB reclaim in the control, different traffic and a separate 64 MiB increase on Render in B. No proof of smoother, cooler or more reliable play. Revisit 128 KiB growth if repeated stalls justify it. Check audio independently before any promotion.

<a id="lab-front-order"></a>
## 30 December 2026 · A scripted sprite used the fresh copy on the following frame

Fold8 USB Lab `r3front01/02`, private `a045d06`, SHA-256 `ac7e6cd98e93170f63b354d056aad9b9098dd3a2dc9e34b349a2ad0820f008f5`. Main IV, High, Clip Capture off, PS12, regular Turnip, 60 Hz layer, sleep, reserve, separate training, full PS11. No experimental R32/Z24 switches. Built Runtime `5a376c7` with Benchmarks `cf6c032`. Only the recompiled library payload changed from [integrated High](#lab-corelive-road). Verified ten dispatch entries and their direct callers in the packaged ARM64 binary. 74 quick, 764/767 extended tests with three private skips and native passed.

* Same apartment after a fresh load. Plain withheld one request at frame 1309. 301 observed writes, no matched reader. In the other launch, IV queued one front-buffer sprite at frame 1303. Frame 1304 entered queue 832 at +25.737 ms, wrote the same generation at +29.070, bound it at +29.215 and returned successfully after submitting the four-vertex quad at +29.219. Same bank and slot. The trace establishes demand through the draw call. It does not sample the output pixels.
* Two [Android gamepad START inputs](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/services/core/java/com/android/server/input/InputShellCommand.java) reached the app on frames 1419/1424 and 1591/1596. Median draws before, between and after were 593, 605, 593 outside transitions. 678 scene writes, no other sprite or camera use observed. No physical gamepad or visual menu confirmation. Starts 33.6/32.3 °C, both peak guard 37.9, status 0. Both F10 exits clean, copied slots, settings, older Lab and reference 150 checked.
* **Host counterexamples.** In both synthetic banks an earlier sprite can read an old copy if scene drawing is absent. The loading path through `0146DC00` also enters sprite code below the usual function entry. Actual stale use on loading remains unconfirmed. Deferring the draw until the next queue would lose the original depth. All 13 recent captures cleared the same INTZ before Present, and changing its value changed a synthetic PS11 output. Keep the [measured opportunity](#lab-mini-road) conditional on a proof at production time.

<a id="lab-mini-road"></a>
## 30 December 2026 · About four percent of road GPU cycles in the small composite

Fold8 USB Lab `r3rect01/02/03`, private `db1238d`, SHA-256 `ee8de2d01da24f23a863c317569c2a0a593661d59548a38eb9b83bc30fecabc3`. Main IV, High, 2040×1540, Clip Capture off, Turnip, 60 Hz layer, PS12, R32, known stencil, navigation, reserve, sleep and [profiled collection](#lab-observe-lite). Only the exact full scissor added to [the previous diagnostic](#lab-mini-layout). 74 quick, 764/767 extended tests with three private skips, native and 15 shader tests passed. ASan/UBSan covered 20,400 decisions, 83 refusals and nested and concurrent calls. **Cost ceiling only.** A keeps the 256² draw, B omits it after CPU preparation. A later unknown read could see stale output.

* **01 ABBA.** 34.4 → 39.6 °C, 1,133.79 m, 5,099 intervals at 30 FPS, p99 33.33 ms. Four 50.00 ms gaps, two on each side and none within six displays of a switch. Four complete groups, estimated GPU 7.307 → 6.899 Mcycles per display, active 25.09 → 24.27 ms, 291.2 → 284.3 MHz, draws −2.78%, CPU −0.84%.
* **02 BAAB interrupted.** Live start 34.3 °C, peak 39.5, max status 0. Guard detected activity at +134 s of driving. Last motion record +134.367 s (762.51 m from start along sampled positions). 76 intact display windows, 3,876 intervals at 30 FPS, p99 37.50 ms, max 41.67 ms, no replacements. No F10, complete profiler output or Perfetto trace. Exclude from paired results. After idle, verified the copies. One owner timestamp changed before cleanup. Checked again after a stable idle period and removed only the ten verified trial files.
* **03 BAAB.** 31.0 → 38.7 °C, 824.06 m, 5,100 intervals at 30 FPS, max 33.334 ms. Four complete groups, 7.453 → 7.228 Mcycles, active 25.54 → 25.24 ms, 291.8 → 286.4 MHz, draws +7.01%, CPU +2.12%. All three had status 0, no display substitutions and unchanged slots, settings, older Lab and reference 150. Clean F10 on 01 and 03.

Both full runs had 24 block starts, no detected consumption or fallback. Required 255 consecutive eligible Presents per measured block after warm-up, at least three whole meter windows and 150 ms away from switches. B took fewer estimated cycles in eight of eight groups. Equal weight across orders gives −0.316 Mcycles (4.3%) and −0.56 ms GPU active per display. Performance found −0.351 in six matched moving pairs and −0.283 in the four within 6 MHz. On eight unchanged controls the largest apparent paired saving was 0.199. Comparisons overlap. No CPU, thermal or energy claim. Seek a cheap proof of no demand. Extra copies, a wait or a missed first consumer could outweigh this saving.

<a id="lab-idle-shared"></a>
## 30 December 2026 · Short audio and dispatcher wakes frequently end a shared CPU idle interval

Replayed [integrated High](#lab-corelive-road) `r3corelive02` and [layout B](#lab-layout-use) `r3graph02` on the host. Used 5,040 consecutive display intervals (168 s) per recording, clipped with full scheduler coverage on CPU0–5. Intersected the [idle threads](https://perfetto.dev/docs/analysis/sql-tables) on the six CPUs. This is scheduler inactivity. Neither trace recorded hardware idle states.

* Workers 2009, 2016 and DMA were first to run after 51.16/50.85% of these shared intervals. For intervals ≥0.5 ms the shares were 73.42/73.75%. For ≥1 ms the counts were 173/179 and 159/160. Time alone between two shared idle intervals was only 0.131/0.123 ms per display. These threads barely ran on CPU6–7.
* Erasing their ≤50 µs slices in a model lifted total shared idle only from 7.875/7.578 to 8.031/7.724 ms per display. Time in shared idle spans ≥1 ms increased from 0.036/0.032 to 3.95/3.52 ms. Removing short DMA slices alone gave 0.098/0.094 ms in that class. This optimistic model drops work. Moving wakeups by 50 µs while retaining work had little effect on the separate twenty-thread sleep replay.
* Keep all three paths. The [dispatcher](#lab-m1-repeat) consumes signals, the [spatial worker](#lab-selected-cost) observes elapsed time and DMA owes the game notifications. Before redesigning a timer, include [hardware idle counters](https://perfetto.dev/docs/data-sources/cpu-freq) in a paired diagnostic. Check whether real sleep depth changes. No energy estimate.

<a id="lab-reclaim-demand"></a>
## 30 December 2026 · A returned buffer rarely fits the next expensive request

Host replay only, existing [command growth](#lab-pool-chunks), [road profiles](#lab-layout-use) and [interrupted drive](#lab-mini-stop) included. The GPU process counter records a size change. It cannot establish the kind of allocation or whether a buffer is safe to reuse.

* **64 MiB on Render.** In 42 traces the early [64 MiB fall on submit](#lab-block-return) preceded the matching Render rise on 15/15 trips, versus 0/27 without the fall. One rise coincided with a display over 49.9 ms. At frame 4152 in `r3graph02` Render used 39.07 ms of CPU before Present against a typical 12.38 ms. Eight direct reclaims totaled only 0.942 ms. The mapped DXVK pool fits the size. Leave its retention policy alone. In `r3graph01` the comparable rise at 3464 took place in a normal 33.3 ms interval, separate from the 22.81 ms command-thread reclaim.
* **Retired storage.** On 43 recordings the optimistic pool of naturally retired buffers covered 2/13 costly 128 KiB events and 0/8 at 256 KiB (78.4 of 727.6 ms). Four entries and unbounded capacity gave the same ceiling for immediate reuse under that policy. Only three 256 KiB returns for 2,395 increases. Reset keeps the last buffer. Lending it between slots moved growth back into a busy frame in a host example.
* **One fresh buffer.** Tested a different lifetime against 48 recordings with 9,256 exact 128/256 KiB increases. For 23 direct reclaims ≥10 ms on dxvk-cs the next same-thread growth came within 10 ms (13 within 1 ms). The next Queue led to a display gap >49.9 ms in 16 cases, accounting for replacements. Checked both clock bounds. Only one event had [origin metadata](#lab-origin). None identifies the internal stream. Starting with one unused 256 KiB block and modelling refill in 50 ms outside the critical path covered 8/8 of that size at **reclaim start**, including five long displays. Starting cold gave 7/8. In `r3mini01` the previous 256 KiB was 3,028 ms earlier, the 128 KiB only 0.22 ms. In all 22 cases with a previous matching growth, moving a stall of the same length there would overlap a real Queue.
* Try the [independent refill idea](https://android.googlesource.com/kernel/msm/+/b6410c3f75259c0ca2df45a01838d2e46272723e/drivers/staging/android/ion/ion_system_heap.c#668) only for a verified compatible request. Keep at most one ready or pending per device. No shared lock across allocation or work on submit. Check actual ownership, first demand, readiness, extra memory and delays across threads. No measured improvement yet.

<a id="lab-story-return"></a>
## 30 December 2026 · Roman got back in, mission evidence ended on the way home

Fold8 USB Lab `r3save39`, private `ba416e1` with Benchmarks `4314598` following [the unconfirmed approach](#lab-story-seat). SHA-256 `cbf01442e849b21abce505d3497e7e0bc4095f0fd02adb0be2bd03aefcb23f6e`. Same IV High, 2040×1540, Clip Capture off, PS12, Turnip, 60 Hz layer, sleep, reserve, separate training and isolated single-mission copy. 72 quick, 757/760 extended plus native passed. The two Lab-only boarding changes reached Core in `6398a0f` after 74 quick, 764/767 extended and native checks. Three private skips each. The combined Core APK was not used for this trip.

* 307.42 m on foot and 721.16 m by IV's driver outbound. Both phone calls, the parked Willard and the four alternating warning events repeated. No listening test. At +361.5 s the mission returned control. The original rider 8453 had a retired tag (5 → 139). A single eligible Roman 6680 under the original owner 135 approached and then occupied the same taxi 3589. The vehicle link remained compatible during the entry task. The new destination opened at +361.7 s with one mission passed and zero failed.
* **Failed return.** 401 return samples, 228.21 m. Last observed mission flag and instance count both 1 at +403.4 s, 372.56 m from the destination. The next check stopped with `cab-script` (mission flag clear or instance count no longer one). It did not record which. Do not infer the cause or count a pass. No new slot or two-mission cold load. Check the actual pursuit and mission termination before another attempt.
* Live start 34.0 °C, peak 39.5, maximum status 0. Clean F10, copied slot unchanged, template restored, settings, older Lab and reference 150 checked.

<a id="lab-mini-layout"></a>
## 30 December 2026 · The layout transition repeats, the road comparison lost coverage

Fold8 USB Lab `r3copy01`, private `cdb6144`, SHA-256 `487111f31e83b700a30e4d1e4783c6c47d2d525ef2feb521013cccf3bfca4000`. Main IV, High, Clip Capture off, [same profiling](#lab-observe-lite) and regular Turnip. 74 quick, 764/767 extended tests with three private skips, native and 15 shader tests passed. Host sanitizers covered 20,400 decisions and 75 refusals. Distinguished the [layout transition](#lab-mini-stop) without suppressing DXVK tracking. Diagnostic only. Later consumption could still expose a stale image.

* **Road.** Live start 32.1 °C, peak 39.2, status 0. 801.97 m, 5,100 display intervals, 30.00 FPS, p99 33.33 ms, max 41.67 ms. Mixed route averaged 49.49 process CPU ms and estimated 7.496 GPU Mcycles per display. The audio underrun counter rose from 1 to 2 about 11 s after the display window, after tracing ended. Cause and audibility unknown. Clean exit, slot, settings, older Lab and reference 150 checked.
* Restores logged through 3,072. No separate observed image read or D3D9 consumer. The comparison failed its coverage check after exit. Only 18 block starts. Block 4 took 1,784 Presents for 255 eligible composites. Two intact ABBA groups gave −8.81% and −0.91% estimated GPU cycles. Mean clock fell 305.7 → 287.7 MHz while GPU active time rose 0.82%, CPU 2.54%, draws 2.07% and states 4.03%. Exclude from selection.
* Four earlier road frames enabled scissor with the exact full 256² rectangle. Test this case only, retaining the rest of the guards. Require consecutive eligibility and reverse order before judging cost. Preserve both PHOTO and scripted front-buffer sprites.

<a id="lab-mini-stop"></a>
## 30 December 2026 · A layout dependency blocked the test, owner activity ended it

Fold8 USB Lab `r3mini01`, private `950ed3f`, SHA-256 `5e41d9c7b46a941e1e5b1dc5047c2c9398fea5ba4e5ff77bcf3e239e126d9e35`. Same IV High, Clip Capture off and [profiled controls](#lab-observe-lite) with stock indirect layout. 74 quick and 764/767 extended tests, three private skips and native passed. The first driver build stopped because the pinned header included the existing rotation member. Verified that exact diff before building. ASan/UBSan verified 20,400 decisions, access forwarding and 75 refusals.

* **Interrupted.** Owner activity at +184 s of the drive. The guard stopped the isolated app. No F10 or complete Present stream. After idle, rechecked the APK, copied slot, profile and High/off, saved the partial outputs and removed only the ten verified trial files. One check detected a different activity timestamp before cleanup. Rechecked quiet launcher and stable timestamps first. Trial, older Lab and reference 150 unchanged. Live start 35.2 °C, peak 42.5, maximum status 2. Exclude from paired performance results.
* No writes skipped. The [PS11 probe](#lab-tail-repeat) saw an image Read on the very first write and vetoed every block. [DXVK](https://github.com/doitsujin/dxvk/blob/19ed75f1c86109b3a4b9dddf1937d12fc32230e3/src/dxvk/dxvk_context.cpp#L9546-L9561) also records Read while restoring layout. Label that call separately without modifying dependency tracking.
* 5,099 intervals in the completed 170 s display trace, two above 49.9 ms. At +21.233 s, display 2427 → 2428 took 91.54 ms. On dxvk-cs the GPU memory counter rose 128 KiB at +2.11 ms, direct reclaim lasted +2.33…68.37 ms, then another 256 KiB appeared at +69.52 ms. Queue +70.90 ms, acquire +86.76 ms. Three duplicate rows across overlapping SurfaceFlinger dumps trace to a single replaced buffer in the following interval. Perfetto lost no events. Inspect whether previously retired storage could have served this demand. Keep this event separate from the 64 MiB increase on Render.

<a id="lab-layout-use"></a>
## 30 December 2026 · Better code locality did not establish a saving on the road

Fold8 USB Lab `r3graph01/02`, Runtime `40fe385`, SHA-256 `701dd5b60e5d665dcfe092782288c9c6c2ee126611fbc4bcbb06a92d85f510cd`. Same IV High, Clip Capture off, PS12, R32, known stencil, navigation, Turnip, 60 Hz layer and [separate USE with CPU sampling](#lab-observe-lite) as `r3corelive02`. Only the recompiled library payload changed. LLD with the indirect-call graph moved all 47,333 guest functions and kept every size. Host replay of independent samples predicted 21.24 → 13.71 distinct 16 KiB pages per second on Render. Host 74 quick, 764/767 extended, three private skips. Core checked the packaged direct and dispatch guards.

* 01 **failed** after 175.967 s, 539.7 m. Last motion at 96.767 s, traffic near (1195, −324) then `road-blocked`. Retain all 5,099 measured display intervals. 30.00 FPS, p99 37.50 ms, three over 49.9. The 58.32 ms interval at +59.33 s had 22.81 ms of direct reclaim on dxvk-cs. Queue came after Present returned. Reported ready +32.47 ms, acquire fence +48.66 ms. Live 34.1 → peak 40.7 °C.
* 02 completed 823.70 m at 30.00 FPS, 5,100 intervals, p99 37.50 ms. One 50.00 ms interval at +78.50 s with Render running for 49.1 ms, no direct reclaim. 50.74 CPU ms in ticks and 7.58 estimated GPU Mcycles per display. Live 34.1 → 40.4 °C. Both ran at most status 1 with no new audio underruns. All display timestamps verified against the two clock endpoints. Clean F10, copy and settings unchanged (separate check for 01), trial, older Lab and reference 150 protected.
* Exploratory moving windows at 100–600 m. Same goal, within 10 m, 10°, 3 m/s, draw/state/constant counts and CPU and GPU clocks within 5%. Omit ±2 s around the unmatched Queue in each run. Pairing stable for both frame offsets. Seven prefix pairs in 01, 85.93 → 85.32 estimated CPU Mcycles per display. Four in 02, 83.25 → 82.92. Without clock matching the six workload pairs in 02 went 82.32 → 85.30. Keep the existing layout. Reopen for measured instruction-fetch stalls or a larger independent effect.

<a id="lab-tail-repeat"></a>
## 30 December 2026 · A 256² postprocess draw costs about 1.14 ms in the parked scene

Fold8 USB Lab `r3tail01`, private `3e40fab`, SHA-256 `0a842e6c052e0d9b678d5226a73f614bfbbb87ac2919b13570fe33ad5a8f7381`. Same [integrated High configuration](#lab-corelive-road), IV with Clip Capture off, [regular Turnip](#lab-gmem-clear), pass tracing, no pixel readback. 74 quick, 764/767 extended and native passed, three private skips. Host ASan/UBSan verified 6,144 commands and 73 refusal paths. In 17 earlier frames across nine sets a single `rage_postfx` VS0/PS11 draw followed PS12. Five linked samplers and no observed same-frame sampler of the ARGB8 destination.

* Repeat the exact draw once or three times total in blocks of 48 eligible calls (1, 3, 3, 1). Keep the original write, state, inputs and output. Require exact shaders, viewport, format and a single target with no input alias, blend, depth, query or conditional draw. 20 blocks started, an ordinary fallback was observed. All 2,195 driver frames aligned to Present. 450 scripted samples, 28 outside meter coverage. Trim 30 at entry and 20 at exit, exclude two atypical MRT frames. Cross-check draw counts with the three net deletions from R32 plus the extra draws.
* Median single vs triple (206/192 frames), in ms. Preceding full size pass 0.575 → 0.571, 256² pass 1.182 → 3.464, following pass 0.533 → 0.530, swap 0.755 → 0.753. Whole driver sum 23.961 → 26.164. **1.141 ms per extra draw** with warm inputs. Cost is local even if some of the first draw includes a dependency. No bind, source copy, readback or lock caught on the marked texture. This does not cover every consumer, later use or another scene. Establish who needs the result and what overwrites it before removing any work.
* 511 displayed intervals at 30.00 FPS, max 37.50 ms, estimated 7.47 GPU Mcycles per display at 295 MHz across both modes. Live start 35.3 °C, peak 38.3, status 0. Clean F10, copy and settings unchanged, older Lab, trial and reference 150 verified. No baseline savings or heat claim.

<a id="lab-story-seat"></a>
## 30 December 2026 · A second actor reached the cab without an on-foot witness

Fold8 USB Lab `r3save38`, `b92aa79` with Benchmarks `2fb70c2` after the [warning call](#lab-story-rejoin). SHA-256 `c80598cb39c6af3637eec281d7b0eaffa24bb2884d521949d0245f056b16f9dc`. Same IV High, 2040×1540, Clip Capture off, PS12, Turnip, 60 Hz layer, sleep, reserve, separate training and disposable one-mission copy. 72 quick, 757/760 extended plus native passed. The verified GXT and phone page change alone reached Core in `6ad78e1` after 74 quick, 764/767 extended and native tests. Three private skips each.

307.56 m on foot and 723.13 m by IV's driver, neutral stick in 1,589 drive samples. Both calls, the parked Willard and four alternating outbound dialogue events repeated. At +382.933 s, 7.37 s after the warning, the old pool tag had changed (9 → 138). One eligible mission role, cab 2053, owner 134, passenger 11284 in place of 7689. The accumulated approach mask 31 reached the empty-cab, life and 1–20 m checks. No qualifying on-foot witness. The trace cannot establish that the approach actor and the seated one are identical. `FAIL cab-swap` after 3,629 rows. Keep this refusal. Check the same identity across approach and boarding using an independent vehicle-task or script witness. No manual steering, return, new slot or cold load.

Live start 34.4 °C, peak 40.1, status 1. Clean F10, copy unchanged. Restored the Lab template and checked trial, older Lab and reference 150.

<a id="lab-gmem-clear"></a>
## 30 December 2026 · Clear both attachments and keep the regular Turnip policy

Fold8 USB Lab `r3load01/02`, [same signed build and High settings](#lab-corelive-road), R32 and known stencil active, stock parked IV view at 14:49, Turnip pass tracing and no image readback. A default (PREFER_SYSMEM), B PREFER_GMEM. Four replacement fills remove four draws. The swap draw adds one. The best driver alignment was index + 1 and −3 draws relative to FoldProfiler (648/671 and 639/670 comparisons). Exclude four and one incomplete pass groups from the middle scene, retaining all display intervals.

* On 357 and 359 frames every 2048² shadow pass reported UBWC and **8/0/8 clear/load/store bytes per pixel** instead of the [earlier 4/8/8](#lab-gmem-sun). These are attachment operations. No physical bandwidth reading. All 1,428 A geometry passes used system memory and all 1,436 B passes tiled. Atlas reductions stayed in system memory.
* At the common 1,779 shadow draws (101 A, 69 B) median geometry cost 5.64 → 6.76 ms, including reduction 6.86 → 7.77 ms. Counts by cascade differed (256/333/534/656 vs 256/330/531/662). At natural clocks over both complete 17 s windows, GPU 285 → 358 MHz and estimated 7.12 → 9.42 Mcycles per display. This switch also tiled the main MRT. Camera yaw differed by 0.79° and traffic by about one vehicle. Keep the default. No isolated claim about an individual tile or energy.
* Each trial had 510 intervals at 30 FPS, max 37.50 and 41.67 ms. First live samples 35.7/34.6 °C, guard peaks 38.3/37.9, status 0. F10, slot set, exact High/off, protected installations and reference 150 verified.
* Graphics traced the [failed discard](#lab-store-end) to two guards. INTZ remained bound in s12 on 56 reductions that sampled only s0. Binding the framebuffer reset the pending data pointer before the test (0/256 on both host variants). With system memory, there is no separate tile store to save. Leave D24S8 intact.

<a id="lab-corelive-heat"></a>
## 30 December 2026 · The combined build still reaches the thermal stop near goal 4 on the fourth visit

Fold8 USB Lab `r3corelive03`, [unchanged APK and High controls](#lab-corelive-road), [host-driven checks](#lab-observe-lite), no scheduler trace or CPU sampling. **Incomplete at 17:57.** 6.647 km by 1,077.167 s. Live SKIN 33.1 °C in the first app sample, 35.6 at motion. Level 2 at +793.65 s. The first policy ceiling reached 1,555.2 MHz at +802.3 s. Triggered the early 44 °C stop on the approach to goal 4. Peak through shutdown 44.3 °C, status 2. Keep the guard.

* 630 continuous windows, 32,130 displayed intervals in 1,071 s, 30.000 FPS. p99 37.50 ms, seven over 49.9 ms, max 58.32 ms, no replacements. Warm section from the 1,785.6 MHz ceiling 22,695 intervals, seven over 49.9 (0.31/1,000). Three over 49.9 in the last 8,211 after reaching 1,555.2. All three navigation waits (0.09, 0.70, 4.52 ms) overlapped 33.33 ms displays. No failed Present or increase in audio underruns.
* Across the run 54.13 process CPU ms and an estimated 7.79 GPU Mcycles per display. In +750–903 and +903–1,076 s the mean draw counts were close (3,643 and 3,647). Render CPU 13.75 → 14.30 ms, process 56.67 → 59.29 ms. GPU 8.16 → 8.89 Mcycles, active for 25.49 → 25.85 ms at 320 → 344 MHz. These are different views and traffic. Both 10.2 s spans over 10 Mcycles were near the same signal and departure for goal 4, also expensive in [the previous attempt](#lab-sz-second). Compare the actual views and workload. Frequency-weighted activity cannot identify energy or a particular shader.
* Peak sampled process RSS 2,088 MiB, last 2,080. Both independent clears reached the 126,976 milestone. No completed route result. Verified orderly F10 and guest stop, original slot set, exact High/off settings in the copied profile, protected installations and reference 150. The lighter observer has not established a sustained pass.

<a id="lab-gmem-sun"></a>
## 30 December 2026 · Tile rendering alone made the sunset shadow pass more expensive

Fold8 USB Lab `r3dusk05`, [same signed build and scene as 03](#lab-dusk-edge), original shadow draws, PREFER_GMEM confirmed. 13,413 of 50,404 passes tiled. Aligned 420/420 nearby frames. The time threshold was frame 2,037. Of the same two 55-frame windows 55 and 47 frames matched the 3,205 shadow commands from 03. All 440 shadow-geometry passes used GMEM. All 440 atlas reductions still used system memory. The two large targets already reported UBWC. The geometry groups reported clear/load/store sizes of 4/8/8 bytes per pixel.

* On the matched frames median shadow geometry time 9.35 → 10.49 ms before the switch and 8.28 → 9.86 after it. Geometry plus reduction 10.41 → 11.42 and 9.24 → 10.79 ms. Both increases exceed the entire median tiled-run reduction time. Medians of the sum use each frame's own timings. Total 24.48 → 25.91 and 24.44 → 26.21 ms even with higher GPU frequencies. Keep the existing mode. Test the [integrated clears](#lab-shadow-merge) separately if they eliminate attachment loads.
* 711 display intervals, three over 49.9 ms, max 99.84 ms including two readbacks. Live start 34.9 °C, guard peak 38.3, status 0. No claim for gameplay cadence. F10, copy, settings and protected versions verified.
* Graphics tested a smaller multisampled target on the host. A synthetic edge changed coverage from two samples to one under narrower viewport quantization. Every one of 56 archived cascades also used implicit texture derivatives for cutouts. A separate [local read](https://docs.vulkan.org/samples/latest/samples/extensions/dynamic_rendering_local_read/README.html) shader model matched 4,194,304 inputs with aligned quads. Changing addition order produced 934 mismatches. Neither trial establishes a viable on-device replacement.

<a id="lab-observe-lite"></a>
## 30 December 2026 · Fewer helper processes under the same device guard

Fold8 USB Lab `r3corelive02`, [unchanged APK and High configuration](#lab-corelive-road). Integrated Core plus 251 Hz process sampling, scheduler, FrameTracer and memory counters. Performance found 654 CPU ms/s outside the game even during the [no-Present pause](#lab-sz-checks). The first playing interval failed total tick accounting. Keep the effect of the observer separate from game heat.

For this run the host reused two shell channels for the same health and atomic heartbeat checks. Each sample still required an explicit host request. The reservation, stop markers, checks for owner activity, focus, network, process and temperature, plus the independent app timeout stayed enabled. Host checks covered 30 health replies, nine rejection cases, 24 heartbeat updates and refusal to overwrite a staged file. Three successful on-device checks while idle.

* Compare scheduler Running time for shell, dumpsys, grep, ps, awk, date, cat, mv, pidof, cmd and adbd, excluding the profiler, platform servers and game. In [sz01](#lab-sz-road) vs this drive over about 170 s, the two runs had 172 checks each. Shell processes 1,219 → 880, cat 737 → 395, mv 171 → 172. Listed processes 320 → 270 CPU ms/s, including unrelated uses of the same tools. Control `r3trace42` with lighter tracing had 297. Mean poll intervals including startup were 0.991 and 0.989 s. Keep the lighter observer for long sessions. It still has a cost. No game CPU, lifetime or energy claim.
* 823.53 m. 5,101 displays matched, no loss, no replacements, 30.00 FPS. p99 37.50 ms, max 41.67 ms. 50.64 CPU ms and estimated 7.63 GPU Mcycles per display. No new audio underruns. 118 direct reclaim spans on dxvk-cs summed to 13.03 ms, longest 0.67 ms. One navigation conflict, 0.043 ms. Both clear counters reached 20,480. Of 65,608 process samples 4,444 had an unwind-info error. Worker `01477990` retained 869 inclusive samples.
* Live start 33.6 °C, guard peak 40.2, status 1. F10 exit and slot, profile, protected installations and reference 150 verified.

<a id="lab-s8-mismatch"></a>
## 30 December 2026 · A counterexample to replacing the lighting mask by stencil

Fold8 USB Lab `r3s802`. [Same signed build and High settings](#lab-s8-mask), fixed apartment instead of the drive. Frame 1,345 after loading. Both comparisons true on 3,141,597 pixels. Stencil bit 3 set on **three additional pixels** with zero R16F. Zero misses in the other direction, no invalid values or uncovered pixels. The extra `uniform` warning is correct for the full stencil mask. The host rejected the two-line result after exit. Even without a nonuniform stencil, this sample rules out exact replacement. It does not show that those three pixels affect final output.

Graphics checked 13,485 draws in 14 earlier High frames. 11,409 draw outputs for the fourth target depend on a constant. The same cutout program has used both 0 and 8/255. Do not select by shader ID alone. Color and Z clears need not reset stencil. Keep R16F. Revisit only with a proof covering the consumers, previous contents and mixing. Live start 35.1 °C, guard peak 37.8, status 0. Clean F10, High/off, slots, trial, older Lab and reference 150 unchanged.

<a id="lab-story-rejoin"></a>
## 30 December 2026 · The warning call worked, the returning passenger failed the identity check

Fold8 USB Lab `r3save37`, `c5eb825` with Benchmarks `c37a55b`, SHA-256 `5865ad3ea125b87a49958f3cb56c0dfbd9eda7791ff46f103153afe4bf095b96`. Main IV, 2040×1540 High, Clip Capture off, PS12, Turnip, 60 Hz layer, sleep, reserve, separate training and original shadow draws. 72 quick, 757/760 extended plus native tests passed, three private skips. Host checked 15 English and Russian source label cases. A disposable copy of one slot with one completed mission, no manual steering.

* 317.30 m walk before the approach, confirmed cutscene skip, 725.01 m driven by IV with neutral stick in 1,569 samples. The cab stopped, Roman left and the incoming call started after 57.67 s. Answered after 0.50 s. Both speakers and both line indices. A moving mission Willard carried two people and stopped 20.33 m away.
* **Outbound call.** The [previous attempt](#lab-story-surface) stopped before the menu. This time the live page and recognized label mask advanced through 1002/1, 1011/6 and 1012/24. Confirmed the single contact, dial tone and participants. All four dialogue indices in order with alternating speaker IDs. These are game events. Audio output was not evaluated by ear.
* **Stop.** `FAIL cab-swap` on rejoining 7.07 s after the last call, while control was unavailable. 3,674 rows through +387.133 s. A passenger handle differed from the first ride. Determine whether the script replaces the actor, and how to identify that role independently. Do not start a return on an unknown passenger. New slot and cold load outstanding.
* Live start 34.4 °C, guard peak 40.2, status 1. Clean F10, copy unchanged and no new slot. Verified template restoration, trial, older Lab and reference 150.

<a id="lab-s8-mask"></a>
## 30 December 2026 · The first light mask comparison was uniform

Fold8 USB Lab `r3s801`, Graphics `6d07d69`, APK SHA-256 `b15189c13e90820289a2d00146454613ac09602a2768799302dab5eb73d9142d`. Main IV, 2040×1540 High, PS12, Turnip, 60 Hz layer, sleep, reserve and Clip Capture off on a copied slot. Stock shadows and the earlier matching lift. The host rejected an incompatible newer archive before linking. 72 quick, 746/749 extended with three private skips and native checks passed.

Frame 2,569 during the day. The fourth color target contained 563,504 nonzero values out of 3,141,600. Its lighting predicate was false on every pixel. Stencil bit 3 was clear on all pixels too. Zero missing or invalid pixels. Two private draws checked the stencil without locking the original depth image. The probe correctly reported `unverified=uniform` as a second line. The controller expected a single verified record and stopped the route before the second comparison. No cost or equivalence claim. Require a view containing positive values before another comparison. Preserve the existing targets.

Live start 33.9 °C, guard peak 39.3, status 0. Clean F10, unchanged slots, exact High/off, protected installs and reference 150.

<a id="lab-corelive-road"></a>
## 30 December 2026 · Road check on the merged Core sources

Fold8 USB Lab `r3corelive01`, Core `303d50f` with private package, monitor and label `a835cac`. SHA-256 `02e7e36489358edbee68520671bf202676d06dfc2a6f1eac3167b9ca580341b9`. Main IV, 2040×1540 High, Clip Capture off, PS12, Turnip, 60 Hz layer, sleep, reserve, separate training and copied slot. The signed build includes both direct and dispatch link guards, the navigation change and both [High clears](#lab-shadow-merge). Host 74 quick, 764/767 extended with three private skips plus native checks. An earlier private package `2572170` had a label conflict, never installed.

* Stock AI covered 939.1 m and reached two goals. 5,100 measured intervals at 30.00 FPS. p99 37.50 ms, max 41.67 ms, no duplicates or intervals over 49.9 ms. 49.68 ms process CPU in ticks and estimated 7.44 GPU Mcycles per display. No new audio underruns. Live start 32.8 °C, guard peak 39.2, status 0.
* Both clear counters reached 20,480 independently. One navigation conflict in 88 delays. The 0.358 ms wait overlapped a 33.33 ms display interval. No evidence it delayed delivery. Clean F10, exact High/off, slots, trial, older Lab and reference 150 unchanged. Short control only. Keep the integrated build for a continuous drive under natural clocks.

<a id="lab-dusk-edge"></a>
## 30 December 2026 · A parked car crosses the light threshold in 14 seconds

Fold8 USB Lab `r3dusk02`, `59fdfec` with Benchmarks `77022db` and caster observations. SHA-256 `9a45f6030a1be504b71f5197064a4431573db6cef36e9f703a92f1941a43f747`. Main IV, 2040×1540 High, Clip Capture off, PS12, Turnip, 60 Hz layer, sleep, reserve, copied slot. Stock shadows and the earlier trained build. Host 72 quick, 753/756 extended with three private skips and native checks passed. Verified 6 wrapper entries and 19 calls. Attempt 01 stopped on the host before acquiring a lease due to an unsupported reservation length. Used the normal short-test lease for 02.

One stock time setter moved the real clock from 12:49:58 to 19:08. Script minute remained 889. Same camera (952.58, −637.13, 14.94), orientation, 45° FOV, stationary, weather 0. The light fraction passed 0.25 at 19:15:01 after 14,056 game ms, frame 2,082. The next frame gained 49 draws, 711 states, 293 mirror hits and 2,012 constants. The [long drive](#lab-sz-second) showed a similar change at +781 s. The frequency ceiling had already started falling before that point.

* Captured frames 1,980 and 2,160 at 19:13:21 and 19:16:18. 4,636 → 4,693 draws with zero dropped events. Other vehicle slots 9 → 8. Four shadow groups net +3, MRT −2, #27 +2 PS30 and #28 +54. The latter includes 27 → 72 local PS8 draws and 0 → 4 PS6. Check the changed shader variants elsewhere before attributing cost to the 49 lighting draws alone.
* Readback and the full observation path invalidate speed comparisons. Of 712 intervals, three exceeded 49.9 ms, max 104.00 ms, six replacements. Live start 33.9 °C, peak guard 37.9, status 0. Clean F10, unchanged slots and settings. Trial, older Lab and reference 150 unchanged.

**Driver times.** On the same build and time step, `r3dusk03/04` crossed at 2,081/2,082 and both gained 49 draws on the next frame. Matched driver and game by total draws on 420/420 nearby frames in each run, allowing one terminal driver draw. Excluded readbacks. Compare relative frames −60 through −6 and +5 through +59, using complete groups only. GPU times are medians, shares are means of per-frame fractions.

* 03, PREFER_SYSMEM, all 49,907 groups in system memory. 55 frames each side. The first HDR group of #28 went from 101 to 150 draws and 2.57 to 4.71 ms (10.3% to 20.6% of measured pass time). The four caster groups held at 3,205 draws, 9.35 to 8.28 ms together. Total 24.48 to 24.44 ms as GPU clocks rose. Further from the switch the HDR group still took 2.57 vs 4.83 ms. Other shader variants change too. This localizes work without pricing individual lights.
* 04, PROFILED_IMM, 6,153 of 49,826 groups tiled, including this HDR group. 55 and 54 frames, one rejected. 103 to 152 draws and 3.10 to 4.51 ms. Total 26.70 to 25.91 ms. More caster draws than 03, different traffic. Keep the existing policy. No whole-frame advantage demonstrated.
* 03/04 live starts 33.8/33.6 °C, both peak 37.9 guard, status 0. 4/713 and 3/712 display intervals over 49.9 ms, max 83.23/91.56 ms. Reject CPU accounting at 106.28% on 03. Both clean F10 with unchanged slots, settings and protected installs.
* **Scale.** Summed estimated GPU cycles per display times interval count in groups of three samples (about 5.1 s), including the last partial group. On `r3sz05`, 19/209 groups above 9 Mcycles contained 11.82% of cycles. Removing all excess over 9 in those groups would save 1.54% over the route. Same calculation 0.61%, 0.99%, 1.79%, 2.11% on `r3sz02/joint03/scene01/lap01`. This is a hypothetical cut to peaks, neither a bound on all lighting work nor an energy measurement. Target recurring work across ordinary scenes. Check the original goal 4 camera before attributing the full parked burst to sunset.

<a id="lab-zlight-stop"></a>
## 30 December 2026 · Daylight depth substitution stopped at the first check

Fold8 USB Lab `r3zlight01`, Graphics `b0841f3`, SHA-256 `3dd0343d158dcb7139e984a73bc5f3fb1d42f6d3c8c2418bd4c9fca406ad7ae9`. Main IV, 2040×1540 High, Clip Capture off, PS12, Turnip, 60 Hz layer, sleep, reserve and copied slot. Stock shadows and the earlier training profile. The host mock needed `672ce82` for its template and buffer size. 72 quick, 746/749 extended with three private skips and native checks passed on that test fix.

At frame 2,545 the first verification stopped at `depth_history` before the private replay. An INTZ read after the copy and another after the intervening local lights disagreed on depth or stencil. The current code conflates these counters. Preserve the existing passes and check if the surface really changed or if the read path explains it. No equivalence, cost or image claim. The controller ended the route before the second comparison, 74.9 s sampled, live start 33.9 °C, peak guard 39.0, status 0. F10 closed cleanly. Verified exact High/off, original slot, trial, older Lab and reference 150.

<a id="lab-cs-blocks"></a>
## 30 December 2026 · Larger DXVK command blocks on High

Fold8 USB Lab. A [separate USE](#lab-sz-road) `91426cd` (16 KiB). B `d131011` (32 KiB), APK SHA-256 `d0837af931cba25a3c2d244b675ab7ad99573a3213e5a74abc518d9a8e713695`. Same Main IV, 2040×1540 High, Clip Capture off, PS12, R32, paired Z24, Turnip, 60 Hz layer, sleep, reserve, targeted wake and copied slot. 72 quick, 759/762 extended with three private skips and native checks passed. Only `DxvkCsChunkSize` differs in the built DXVK sources. It governs CPU command recording. The [flush thresholds](https://github.com/doitsujin/dxvk/blob/19ed75f1c86109b3a4b9dddf1937d12fc32230e3/src/util/util_flush.cpp) still count chunks. A [desktop precedent](https://github.com/Digger1955/dxvk-all/commit/f089c5f) motivated the trial.

190 s stock AI, scheduler, clocks and FrameTracer with thin SF. Compare 170 s. Wakes are runnable transitions of dxvk-cs attributed to Render in the same process, per display. GPU and CPU cycles estimated.

| Run | Live launch / peak °C | m | Intervals / >49.9 ms / max ms | Wakes | dxvk-cs ms / Mcycles | App ms / Mcycles | GPU Mcycles | Queue → display p99 ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 40 A | 33.1 / 39.7 | 755 | 5,100 / 0 / 41.67 | 27.94 | 6.52 / 10.68 | 52.06 / 85.94 | 7.665 | 34.01 |
| 41 B | 33.4 / 39.7 | 925 | 5,101 / 0 / 41.67 | 16.59 | 6.34 / 10.41 | 50.77 / 83.77 | 7.438 | 33.91 |
| 42 B | 33.9 / 39.7 | 973 | 5,099 / 1 / 50.00 | 17.02 | 6.42 / 10.41 | 52.22 / 85.32 | 7.377 | 33.95 |
| 43 A | 34.2 / 39.8 | 978 | 5,099 / 0 / 41.67 | 28.16 | 6.51 / 10.79 | 51.94 / 86.60 | 7.399 | 33.78 |

**First pass.** Rejected 41 for the strict motion clock. Logcat elapsed 190,128 ms vs FoldDrive 190,132. No loss or drift in the separate SF clock pair. At 100–600 m via Present identity, 11 pairs within 5% for draws, states, constants and mean CPU/GPU clocks gave 88.05 → 85.45 estimated Mcycles per display. Only 0.38 came from DXVK and 1.24 from 2004–2006. Whole-window Render to cs runnable transitions fell from 142,506 to 84,645. The cs thread woke submit 8.22 → 6.36 times per display. Queue to acquire p99 23.07 → 23.37 ms. Positive command-thread GPU allocations 45.86 → 62.01 MiB and direct reclaim 18.49 → 27.81 ms in the display range. Sampled resident peak 500,707 → 501,733 pages.

**One late display on 42.** Queue for frame 3372 arrived 1.30 ms after Present returned. Exclude its unmatched bracket. Raw FrameTracer still placed all 5,100 buffers. Without 3372 the Queue to display p99 is 33.99 ms. Between the preceding return and the next Present, Render spent at least 27.5 of 32.67 ms executing. No overlapping reclaim. The separate navigation wait took 0.163 ms over a minute later.

**Reverse order.** On 28 matched moving windows at 100–600 m, 43 → 42 gave 53.12 → 53.74 ms and 88.34 → 86.85 Mcycles, with mean CPU 1,663 → 1,616 MHz. With close CPU/GPU clocks (9 pairs), 53.92 → 54.70 ms and 89.45 → 89.73 Mcycles. Whole-range Queue to acquire p99 22.11 → 23.08 ms. Acquire to display p5 fell 9.76 → 8.81 ms, late relative to latch 115 → 178 of 5,100 buffers. Across the first 34 s, positive dxvk-cs GPU memory changes (A40/B41/B42/A43) totaled 18.19/29.73/31.92/19.26 MiB. Over 170 s, the 128 and 256 KiB steps numbered 184/259/263/229. A single additional Render step of 64 MiB appeared on both 41 and 43. Peak GPU readings 1,563/1,545/1,560/1,544 MiB. Keep CPU chunk size separate from GPU memory allocations. Reclaim in 43 → 42 totaled 31.72 → 59.73 ms on dxvk-cs with maxima 2.08 → 1.24 ms.

**Keep 16 KiB.** The 39–41% reduction in command wakeups reproduced. The gain on the command thread was small and did not consistently reach process CPU time. Whole-history acquire lead p5 also fell 9.11 → 8.64 ms in the first pair. Revisit only with a way to maintain early GPU work and keep submission cost low. No energy measurement. All four reached 30 FPS, max status 0, stable per-run audio counts, no skipped Presents and orderly exits with verified slots, settings, trial, older Lab and reference 150.

**Compiler follow-up on the host.** Runtime also checked 14 hot translation units, 2,603 functions and 25.9% of estimated lifted instructions. With identical ISA the weighted instruction change vs generic was +0.013% for cortex-x3 and +0.777% for neoverse-v2 in NDK 28.2. LLVM 21 oryon-1 vs its own generic was +3.095%. All 46 synthetic audio paths agreed on guest values and access order. Leave tuning unchanged. These are compiler indicators only.

<a id="lab-selected-cost"></a>
## 30 December 2026 · Compiler groups under load in both orders

Fold8 USB Lab. [Separate USE](#lab-sz-road) A and [selected USE](#lab-selected-training) B, same `91426cd`, previous APK hashes and settings. The training drives also differ. Main IV, 2040×1540 High, Clip Capture off, PS12, R32, paired Z24, Turnip, 60 Hz layer, sleep, reserve, targeted wake and copied slot. 190 s stock AI, thin SF and Perfetto scheduler with clocks, no CPU sampling. Compare the contiguous 170 s range. Cycles are estimates.

| Trial | Live launch / peak °C | m | Intervals / >49.9 ms / max ms | Scheduler ms / Mcycles per display | GPU Mcycles |
| --- | --- | --- | --- | --- | --- |
| 35 A | 32.9 / 39.3 | 939 | 5,100 / 0 / 41.67 | 51.36 / 84.59 | 7.390 |
| 36 B | 33.4 / 39.6 | 940 | 5,099 / 0 / 41.67 | 50.69 / 83.07 | 7.412 |
| 37 B | 33.9 / 39.9 | 752 | 5,100 / 0 / 41.67 | 50.70 / 83.13 | 7.598 |
| 38 A rejected | 34.1 / 39.7 | 1,092 | 5,099 / 3 / 58.31 | 51.69 / 84.66 | 7.316 |
| 40 A | 33.1 / 39.7 | 755 | 5,100 / 0 / 41.67 | 52.06 / 85.94 | 7.665 |

**Failures.** A34 (34.1 °C) left selection without the required loading evidence. No motion comparison. A38 failed aggregate CPU accounting (107.34%), a drive clock endpoint and the Queue bracket for 3294. Preserve all three failures. That Queue followed a 0.023 ms Present by 0.754 ms. Its display interval was 45.83 ms. The three 58.31 ms gaps were separate. For 2632, 4934 and 5896 the new buffer was ready at +34.14/+34.49/+37.89 ms after the preceding display. All three requested +43.75 ms and latched at +42.22 to +42.36 ms. Check the preceding missed deadline before changing the limiter. A39 (30.8 → 38.2 °C) traveled 58 m and stopped at a turn. Both AI retries failed. Road blocked at 98.366 s. The 5,099 intervals at 30 FPS include a long standstill and time after failure. Exclude from comparisons. All six closed cleanly. Settings, slots, trial, older Lab and reference 150 verified.

**Keep separate compilation for now.** Across both orders B used fewer estimated cycles. On matched motion at 100–600 m the drive clock gave 85.03 → 82.62 Mcycles (25 pairs) and 86.20 → 85.56 (20). The second pair spent 52.45 → 52.81 ms on CPU. Joining motion via Present and requiring draws, states, constants, mean CPU and GPU MHz within 5% leaves 12 and 3 matched pairs. B saved 2.55 and 2.44 Mcycles but 2.36 and 0.00 ms respectively. A/A on the same filters varied by 2.66 Mcycles over 11 pairs, 1.88 from workers 2004–2006 alone. B/B varied by 0.45 over four. The signal does not separate grouping from the scenes and training. Revisit with a common training input or a larger, repeatable workload gain. No energy claim.

**Host results from Runtime.** [The CE visibility map](https://github.com/xoxor4d/gta4-rtx/blob/08e228fd69f9a53f2b0ba39049767ae092393e76/docs/rage_visibility_culling.md#per-entity-pipeline) fits `01477990` better than the [sector name](https://github.com/haha2345/gta4-recomp/blob/f8f64a1695ad2cebecfe876c8eede07deea95e8a/runtime/native_overrides/rage_vis_neon.cpp#L814-L900). All 33.17 M profiled calls selected distance and LOD before phase traversal. An atomic stamp already suppresses repeated cells. A one-ULP occluder change between phases changed mask 1 to 2 on swapping them. Reusing the first result gave 3. Preserve phase-specific tests.

In the training profile 197,087 short sleeps accompanied 19,284 audio updates. Extending the sleep changed a guest time step from 6 to 15 ms in a host example. Leave worker 2009 unchanged. Removing register transfers across direct calls on 13 translation units moved estimated instructions by +0.23% separate and −0.14% grouped, grew text in both and added spills. Leave this version out.

<a id="lab-store-end"></a>
## 30 December 2026 · Keep the depth stores and retire the old support shortcut

Fold8 USB Lab `r3dskip01`, `f1bacde`, APK SHA-256 `bbade4b287513591099571aed457c8de271c513aa405ddf15912704ec132247d`. Same parked High/off run and driver as [the first attempt](#lab-store-inactive). Four road captures showed a separate screen depth image still bound during reduction. Allowed one provably distinct private INTZ image, keeping the same overwrite requirement. 72 quick, 760/763 extended with three private skips, native, 16 targeted and 2,756,082 sanitized combinations passed on host. **Zero issued, zero discarded.** One recorded reduction no longer had the last draw command when the next clear arrived. A separate rejection reported slot 17 at 2040×1540. Neither proves which command intervened or which resource was read. End the retrospective D3D9 probe. Revisit only with a proven attachment lifetime or a way to remove the pass itself. 450 parked polls, 511 intervals at 30.00 FPS, max 41.67 ms. No speed claim. Live startup 34.5 °C, peak guard 37.9 °C, status 0. Clean F10, copied slot, settings and protected originals verified.

**Independent host result.** Runtime's audit of the [old GJK paths](#host-probes) in `722269c` found a finite counterexample. With direction (1, 6, 0) and vertices (0, 0, 0), (6, −1, 0), dividing by length selects 1 in all four variants. CE and both tested ARM64 lifts multiply by a rounded reciprocal and select 0. The guard would also decline the extension branch on essentially all 8.12 million estimated calls in the separate training profile. Extra records account for 56.7% of the estimated decodes. Keep the original including tie order and writes. No phone run of the shortcut.

<a id="lab-sz-second"></a>
## 30 December 2026 · Smooth deliveries still reached the early thermal stop

Fold8 USB Lab `r3sz05`, [same binary](#lab-sz-road) `91426cd`, SHA-256 `e3d84b353286b52906bf30397485fb06d5a9b8113c16a91a8095705ee60c9dd0`. Main IV, 2040×1540 High, Clip Capture off, PS12, Turnip, 60 Hz layer, sleep, reserve, separate training, copied slot. Natural clocks. Lighter SF polling with the same safety guard. **Failed** the 20-minute test after 1,070.3 s (6.60 km) on approach to goal 4. Live SKIN at startup 33.6 °C, at motion 35.9 °C, peak 44.1 °C, status 2. Stopped at the first guard observation over 44 °C. F10 closed cleanly. After idle, verified exit order, exact High/off settings, unchanged slots, original trial, old Lab and reference 150.

* 626 contiguous comparisons, 31,926 intervals in 1,064.2 s, 30.000 FPS. p99 37.50 ms, 10 over 49.9 ms (0.31/1,000), max 58.31 ms, zero replacements. Including the initial ring gives 32,006 intervals with the same ten long ones. Four contested navigation waits up to 1.96 ms, all during 33.33 ms displays. R32/Z24 counters matched through 126,976.
* Policy 0 ceiling first ≤1,785.6 MHz at +299 s and ≤1,555.2 at +707 s, compared with +274/+818 in [the previous drive](#lab-sz-heat). A lighter observer alone did not secure thermal margin. GPU work peaked near a **stationary** car at (1,369, 124) before goal 4. Three adjacent 10.2 s windows gave 10.45 → 13.30 → 11.06 estimated GPU Mcycles/display, with 86.6% active at 460 MHz in the middle. Another 10.48 near the same approach on the next visit. Compare actual lights, traffic and passes here before assigning a cost to motion or streaming. Keep the current thresholds and reduce sustained work before repeating for acceptance.

<a id="lab-store-inactive"></a>
## 30 December 2026 · No depth-store discard activated in the parked trial

Fold8 USB Lab `r3discard01`, `6b03e1f`, APK SHA-256 `818c7415617061d94d0ab79074531d0a87995b68a1bc44604232d44127a90f1a`. Main IV, isolated copied save, 2040×1540 High, PS12, Turnip, 60 Hz layer, reserve, absolute sleep, R32, known stencil, navigation wake and Clip Capture off. The candidate requests DXVK's [native discard](https://github.com/doitsujin/dxvk/blob/19ed75f1c86109b3a4b9dddf1937d12fc32230e3/src/dxvk/dxvk_context.cpp#L2345-L2379) before reducing the shadow tile only if a later full depth and stencil clear is confirmed in the same unpublished command chunk with no intervening consumer. Host checks passed including 72 quick, 760/763 extended, three private skips, native, 16 targeted and 1,376,256 synthetic binding cases with sanitizers.

**Activation failed.** 450 parked polls completed, both clear counters active, zero confirmed discard requests, zero confirmed store changes. 511 display intervals at 30.00 FPS, max 41.67 ms. No cost comparison. Live startup 35.3 °C, peak guard 38.0 °C, status 0. Clean F10, slot, settings and protected originals verified. Inspect the first rejected prerequisite and the actual command sequence. Keep the existing stores whenever reuse or intervening access is uncertain.

<a id="lab-gather-cost"></a>
## 30 December 2026 · Single gather does not beat the route control

Fold8 USB Lab `r3trace33`, `b8cb6cb`, APK SHA-256 `c3327c1cdb779434b0105732b78872024f4a394abb1d42efd1711b00803f61c9`. Main IV, 2040×1540 High, 60 Hz layer, PS12, Turnip, R32, known stencil, navigation wake, reserve, absolute sleep, Clip Capture off, copied slot. Use [the validated gather](#lab-gather-proof) only in B, without readback. Host 72 quick, 760/763 extended with three private skips, native and 16 targeted checks passed.

* **Failed startup assertion.** Both shader initializations reported ready. At the first R32 clear the state check rejected a zero scale and used the original. This was 8.93 s before block 0 in A. The post-run validator required only ready messages and failed. Keep the failure. The first-warning log is rate limited. Independently counted all 23 subsequent 255-frame blocks. All 5,865 frames had four eligible reductions. Each B block used 1,020 gathers, each A block zero. The measurement below is limited to complete, validated interior intervals.
* **Cost.** Four full A–B–B–A groups, 1,632 display intervals per arm, 150 ms minimum margin. Estimated GPU Mcycles per display 7.501 → 7.370 (−1.75%), active ms 25.309 → 25.353, mean draws 3,132 → 3,048. Individual changes −6.32%, −3.19%, −0.34%, +3.26%. Placing the same boundaries on the four earlier fixed-mode drives gave −2.85%, −1.55%, −3.81%, −1.58%. Even CPU ms fell 1.87% with the different scene mix. Keep the original four samples. Revisit only with evidence of a bottleneck in the reduction or a different way to remove the pass.
* **Whole visit.** 939.54 m, 5,100 intervals at 30.00 FPS. p99 37.5 ms, maximum 41.67 ms, zero repeats, no interval over 49.9 ms. SKIN live start 35.5 °C, peak guard 40.6 °C, max status 1. Clean F10, slot and settings unchanged. Trial, prior Lab and reference 150 verified.

<a id="lab-sun-match"></a>
## 30 December 2026 · Reused pool identities and matching shadow submissions

Independent host cross-check on [r3sun01](#lab-sun-axis). Matching by model, position signature, cascade and triangle count pairs 985 of the 1,030 → 989 linked draws, with 4 arrivals and 45 departures. Matching the first triple of query coordinates in place of the position signature also gives 985. Requiring all six query words gives 935. These are multiset matches, not proof of persistent identity or bit-identical meshes. Requiring an unchanged pool key and command position instead gives 730. Treat slot churn separately from visual changes. The linked triangle count fell by 6,171 while the unattributed part rose by 23,454. Their sum recovers +17,283. Graphics found model 19503 contributed −16 draws here, vs +176 with [changing light](#lab-mask-light).

<a id="lab-sun-axis"></a>
## 30 December 2026 · Matched sunlight removes the large increase on the descent

Fold8 USB Lab `r3sun01`, `5b72b4f` including Benchmarks `380e020`, APK SHA-256 `9d55330d2432100b210ac472ff7c08184c5f01846a82edeff6ee6e5a0cc83160`. Same main IV High 2040×1540, PS12, Turnip, 60 Hz layer, sleep, reserve, Clip Capture off, copied slot, stock shadow geometry and AI as [the moving sun](#lab-mask-light). For two brief windows only, supplied the first descent's 15:42:39 direction to lighting. World time, object movement, streaming, cascade refit and camera continued. Verified 7 dispatch and 21 direct edges in the APK. Host 72 quick, 753/756 extended and native checks passed, three private skips.

| Camera → capture | Draws | Near → far shadow geometry | Linked | Selection rows / queries |
| --- | --- | --- | --- | --- |
| 12132 → 12134 | 2830 | 155 / 161 / 298 / 693 | 1030 | 4233 / 354 |
| 21635 → 21637 | 2806 | 153 / 176 / 288 / 652 | 989 | 4220 / 347 |

At 350.04 and 666.80 s the camera differed by 1.08 m and 0.03°. All 14 scene rows report weather 0 and minute 889. Both light updates passed 3/3, both matrix banks agree on the axis within 0.00001° across and within visits. 46,550 and 46,412 trace events, zero drops or inconsistent bounds. All 21,771 draw totals agree with the profiler. Out-of-pool queries remain unassigned.

* **Effect.** Natural rotation +26.85° previously coincided with +940 shadow draws. This pair gives **−38**, including −51 in the far two, despite +17,283 triangles. Among 134 common linked keys only one changes its mask (8 → 12). 258 incoming vs 300 outgoing linked draws and +1 on common keys give −41. Just one incoming draw had reached the earlier geometry test and failed it. The prior pair had 479 unambiguous incoming draws previously rejected before that test.
* **Decision.** Light direction explains most of the large selection swing in this view. Streaming alone does not reproduce it. Traffic and individual models still change. Keep the naturally expensive light angles in endurance runs. Test exclusion of whole submissions on those views. Do not extrapolate this result to another corner, GPU time or energy. This was a heavy capture with startup SKIN 33.8 °C, peak 42.5 °C and status 2. Clean F10, settings, protected packages and profiles verified.

<a id="lab-shadow-merge"></a>
## 30 December 2026 · Two opt-in High clears on the Core branch

Local merge `c76d963` of `b1d7a40` extends the Lab recipe only. Count R32 and Z24S8 independently. No pending pair survives an intervening operation. A possible stencil write or interop retires the known zero even if a diagnostic flag changes. The counters alone cannot prove paired execution. Leave the defaults unchanged. Disable the two markers or revert the merge to remove the path.

Host only. 74 quick, 764/767 extended and native checks passed with three private skips. 15 targeted shader checks. Offline Lab build with the separately trained lift and entity-link probe, APK SHA-256 `af082538dd38ec2fd04221943ca058d4eb3bc53ff7a52a6978d587d73ff0f182`. This package was not installed. [R32 readback](#lab-clear-proof), [depth and stencil readback](#lab-z-proof) and [the long drive](#lab-sz-heat) belong to earlier isolated builds. Recheck the combined recipe and actual counts on the isolated device before promotion.

<a id="lab-selected-training"></a>
## 30 December 2026 · Training the selected compiler groups

Fold8 USB Lab `r3group01`, `91426cd` with Runtime's `25730ad` grouping on the private lift. 73 functions across 20 groups, all 47,333 dispatch entries. GEN APK SHA-256 `166abcf73d3ae4f006200b664394d11907bb073d08535bec3a756aad7fc3d1b6`. Same training conditions as [separate compilation](#lab-separate-train). Main IV, 2040×1540 High, Clip Capture off, PS12, Turnip, 60 Hz layer, sleep, reserve, native traffic AI, copied slot. Neither shadow replacement was enabled for training. Completed 190 s, 941 m, 132 moving seconds, 5,099 measured display intervals, one 83.23 ms gap. Live startup SKIN 33.2 °C, guard peak 40.7 °C, status 1. Profiling changes cost. Do not compare GEN performance. Clean F10, one new 10,082,824-byte profile with the exact installed build ID. Unchanged settings, slot, original trial, old Lab and reference 150.

The 257-object USE build, SHA-256 `bb5e6add62470b72c7a84fc716cded7d32529c77288a4ccf4c11670ca202eaf3`, passed both dispatch and all six direct caller checks in the linked image. Only the game library changed inside the package relative to [separate USE](#lab-sz-road). Rebuilding that control after switching archives reproduced its full signed APK hash. Compare these two on the same road, R32 and Z24 enabled for both, then check an independent scene if warranted.

Core integrated navigation observation and [targeted wake](#lab-nav-witness) in `e005b9b` only for current Lab archives. 74 quick, 762/765 extended with three private skips and native checks passed, including the contention probe with ASan and UBSan. NDK ARM64 without LTO, navigation off vs before the merge, all 290 text sections identical. Only a compiler-local symbol suffix and associated tables changed. No phone run of the integration commit.

<a id="lab-sz-checks"></a>
## 30 December 2026 · Pause and impact on the integrated High build

Same [Fold8 USB Lab build](#lab-sz-road) `91426cd`, `e3d84b353286b52906bf30397485fb06d5a9b8113c16a91a8095705ee60c9dd0`. Main IV, 2040×1540 High, Clip Capture off, PS12, R32, known stencil, navigation wake, Turnip, 60 Hz layer, sleep, reserve, separate training, copied save. No readback. Original trial, old Lab and reference 150 unchanged. Both runs ended cleanly with unchanged settings and slots.

* **Paused in the apartment.** `r3sz03`, live startup 35.0 °C, peak guard 37.9 °C, max status 0. One pause and one resume, complete Present series. 307 layer updates in 10.26 s before, zero in 30.63 s paused, 307 in 10.25 s after. Process CPU 748→76→735 ms/s. GPU activity 71.13→0.02→71.21%. First recorded display 55.30 ms after the resume edge, worst subsequent gap 50 ms including transition. DMA reported six underruns before pause and still six after. No subjective audio verdict.
* **Impact.** `r3sz04`, 33.3 °C at startup, peak guard 37.9 °C, max status 0. The [paired contact check](#lab-joint-hit) accepted one touch in 450 polls. Contact at 262 vs 263 game ms, 4.45 m, approach 20.96 m/s, speed loss 20.72 m/s, both cars lost 64 health. Nine other vehicles vs seven. 510 intervals, 30 FPS, max 37.50 ms, 7.149 GPU Mcycles per display. This is a functional check.
* **Follow-up on [the lost car](#lab-sz-heat).** Benchmarks found a stop at 1,170.4 s before occupancy failed at 1,176.0 s. The AI retry needs 26 seconds. All 601 Presents in the last 20 s succeeded. The CE flag and vehicle pointer can disagree with the driver slot. Preserve the failure and the original route. If it recurs, distinguish loss of control from a real exit before cleanup.

<a id="lab-gather-proof"></a>
## 30 December 2026 · A single gather reproduced the four shadow samples in the parked check

Fold8 USB Lab `r3gather01`, `cd6b6c9`, APK SHA-256 `392bf172b861426612aa62fa3a5fe709b59782b5b8e9e8befa5965ba19005bd3`. Main IV, copied save, 2040×1540 High, Clip Capture off, PS12, Turnip, R32F, known stencil, reserve and absolute sleep. The original reduced each 2048² shadow into its 1024² tile. Only the private [paired replica](#lab-z-proof) used DXVK's Fetch4 lowering to [gather](https://docs.vulkan.org/glsl/latest/chapters/builtinfunctions.html#texture-functions). Compensate for the original texel offset and DXVK lane remap before the unchanged sum. Preserve 32-bit samples. Early 16-bit rounding changed 1,440 of 6,561 constructed outputs. Host checks covered 4,384 input mutations, SPIR-V validation, 72 quick, 755/758 extended (three private skips) and native tests.

* **Device proof.** All eight reduction draws activated on parked frames 1,801–1,802. Each frame drew 242/309/539/657 commands per cascade. Zero differing R32F, depth or stencil samples, zero differing final R16F atlas samples across all four tiles. Two adjacent views at one location only. No timing inference with readback. Test real cost without duplication before any adoption.
* **Exit.** 36.6→38.8 °C, max status 0. Clean F10, unchanged slots and settings. Original trial, old Lab and reference 150 unchanged.

<a id="lab-sz-heat"></a>
## 30 December 2026 · The High drive lost the car 24 seconds short of 20 minutes

Fold8 USB Lab `r3sz02`, [same integrated binary](#lab-sz-road) `91426cd`, SHA-256 `e3d84b353286b52906bf30397485fb06d5a9b8113c16a91a8095705ee60c9dd0`. Main IV, 2040×1540 High, Clip Capture off, PS12, Turnip, 60 Hz layer, sleep, reserve, separate training, copied slot. Lightweight SF and counters, no Perfetto or readback. **Failed** `not-in-car` on goal 6 after 1,176.0 s, 7.36 km. Last recorded speed 0.002. This proves loss of the occupancy condition, not why. Neither extend the last sample nor count the menu or launch. F10 closed the guest cleanly. Verified stop order, unchanged slots, original trial, old Lab and reference 150. The early exception skipped the final config export. The next preflight verified the exact High/off settings before launch.

* **Delivery.** 690 contiguous comparisons, 35,188 intervals, 29.999 FPS. p99 37.50 ms. 20 over 49.9 ms (0.57/1,000). One over 66.5 ms, 91.54 ms near +76 s. Including the first SF ring adds 80 intervals and no further long ones. Navigation recorded 3 contested waits at +117/+177/+369 s, 2.69/3.08/1.97 ms, seven worker delays bypassed. All overlapped ordinary 33.33 ms displays. Paired R32/Z24 counters matched through 139,264.
* **Heat.** Start 32.9 °C, motion 35.6 °C, peak 43.8 °C, max status 2. CPU ceilings 1,785.6 and 1,555.2 MHz at +274/+818 s. RSS peak 2,100 MiB. The [previous hot stop](#lab-joint-heat) was earlier at similar motion temperature. Different traffic, startup and observer cost limit attribution. Process CPU and GPU cycles per display rose from 50.04 ms and 7.40 million in the first 180 comparisons to 56.52 ms and 8.32 million in the last 150. No direct energy reading. Check the car loss before another independent full trial. Keep the 44 °C early stop.
* **Matched work.** Performance paired 165 moving intervals with the [combined control](#lab-joint-heat) on lap, goal, CPU ceiling, nearby position, heading and speed and within 5% on draws, states and constants. GPU 8.027→7.691 Mcycles per display (−4.2%, 145/165 lower, 18/20 lower within 2 MHz). Render CPU 12.714→12.493 ms, 0.194 ms of that in backend Present. At the 1,555.2 MHz CPU ceiling, lower GPU cycles coincided with 0.05 ms **more** active GPU time. Seven long intervals in 34 moving windows above 3,800 draws vs two in 132 lighter windows. Check the late return near (1,553, 421) on goal 2. Three late displays there in 1.2 s warrant a short scheduler and FrameTracer capture. The overall heat difference is unresolved.

<a id="lab-sz-road"></a>
## 30 December 2026 · Integrated High on the road and a new CPU profile

Fold8 USB Lab `r3sz01`, `91426cd` (APK SHA-256 `e3d84b353286b52906bf30397485fb06d5a9b8113c16a91a8095705ee60c9dd0`). Separate trained code, link guard, [navigation wake](#lab-nav-witness), [cached lookup](#lab-size-lookup), [R32](#lab-clear-abba) and [known zero](#lab-z-abba) together. No readback. Main IV, 2040×1540 High, Clip Capture off, PS12, Turnip, 60 Hz layer, sleep, reserve and copied slot. 72 quick, 759/762 extended and native checks passed, three private skips. Verified both wrapped dispatch entries and all six direct link callers in the signed build. The DXVK recipe changed only the shader patch vs the callback candidate.

* Stock AI covered 978.6 m. 5,099 intervals at 30.00 FPS. p99 37.50 ms, max 41.67 ms, no duplicates or intervals over 49.9 ms. 5,100 presentations matched to FrameTracer. CPU ticks 53.12 ms and estimated GPU 7.33 Mcycles per display. SKIN 35.8 °C at launch, 37.8 at first measured display, peak 40.8, status 1. No new audio underruns. Clean F10, profile, settings, slots, trial, older Lab and reference 150 unchanged.
* The R32 and Z24 markers agreed through pair 20,480. Of 116 navigation delays none saw contention. Command thread GPU growth 50.16 MiB, 203 increments of 128–256 KiB. Its 58 direct reclaim spans totaled 9.11 ms, at most 1.25 ms within one display interval. No claim that either intermittent stall has gone away.
* **Window lookup.** Zero Render samples in linker lookup via `dlsym` vs [224 in the earlier profile](#lab-size-lookup). Verified the packaged DXVK text and symbols. Of 69,024 CPU samples 14,989 were Render, 274 in dynamic TLS resolution. On workers `01477990` retained 1,104 inclusive samples, `01153270` 1,272 and `0123F600` 1,897. Stacks overlap. 4,397 unwind errors and 19 invalid maps limit attribution. Use these to choose experiments.
* **Observer.** Reused one shell exclusively for the same host-requested display and meter reads. Unchanged reserve, ownership, focus, network, thermal checks, stop and heartbeat. Performance counted all 99 internal SF calls. This group cost 9.42 vs 23.54–24.10 CPU ms/s in 30–32. Its change is small relative to all short-lived helpers (296.5 ms/s here). Keep it for longer tests. Avoid converting these diagnostic temperatures to ordinary play time.
* Against 30, 31 and 32, 40/30/20 moving pairs close in draws and constants suggest 5.0/4.6/3.1% fewer GPU cycles. Active time differed by only 0.15–0.18 ms. The CPU ceiling fell to 1,785.6 MHz at +75.68 s vs +136/+160/later than the window with colder starts. Compare long runs at similar starting temperatures. No direct energy estimate.

<a id="lab-mask-cross"></a>
## 30 December 2026 · Changing the cascade bounds changes the selected geometry

Host replay on [the two selection captures](#lab-mask-light). Graphics replayed both CE intersection kernels against 352 and 435 queries. All masks match. Of 254 keys with bit-identical geometry, 78 changed their mask. Within the linked geometry, 705 submissions preserved arguments and order per object. B added 479 after early rejection, 54 after zero intersection, 81 extra cascades, 320 in free or changed slots and one ambiguous query. A lost 284 submissions including lost cascades on shared objects. The +81 and −12 on existing keys account for the earlier net +69.

Applying A's bounds to B's geometry drops 418 of 1,639 linked main-list submissions including 221 of 479 early rejections. Adding newly accepted cascades on known objects gives a model delta of −406 draws and −122,176 triangles. The reverse gives +123 draws. This omits unknown geometry and changes the camera fit along with the sun. Using each frame's submitted bank instead of its selection bank changed two previously empty masks in A, none on the main path in B. All observed submitted cascades pass their own final fit. No evidence that stale masks explain the increase.

Keep the game lists. Before a tighter bound can save a draw, verify the live mesh, effective transform and shader, including deformation and side effects. A sphere around a nominal center is insufficient proof.

<a id="lab-mask-light"></a>
## 30 December 2026 · The forced clock does not hold the sun still

Fold8 USB Lab `r3mask01`, `75a1727` with Graphics `d4a59e3`, APK SHA-256 `fee9524c6f588b071d6e533624080e1926990045692e46cbd9219590f94be9bf`. Main IV, 2040×1540 High, Clip Capture off, PS12, Turnip, stock shadow draws, 60 Hz layer, sleep, reserve, copied slot and native AI. The first build correctly rejected six unlisted hooks. Corrected the Lab inventory and verified all six dispatch entries and 19 direct edges in the packaged ARM64 code. 72 quick and 753/756 extended checks plus native checks passed, three private skips.

| Goal 6 camera → captured frame | All draws | Shadow geometry, near → far | Attributed | Selection rows / queries |
| --- | --- | --- | --- | --- |
| 12170 → 12172 | 2806 | 142 / 155 / 297 / 686 | 989 | 4202 / 352 |
| 21703 → 21705 | 3784 | 219 / 289 / 612 / 1100 | 1640 | 5337 / 435 |

Both captures complete. No event or in-pool selection loss. 22,086 frame counts agree with the profiler. **940 of 978 additional draws** were shadow geometry (+319,469 triangles), 729 in the last two cascades. The two camera observations differ by 1.28 m and 0.43°, speed by 4.50 m/s. A is not a lighting control for B.

* **Hidden input.** All 36 scene rows report weather 0 and minute 889. CE `0135B270` sets the override returned by `01567440`. At `0147F38E` the sun calculation reads the running hour, minute and second instead. Normalized third columns of the selection matrices turned **26.845693°** in 9,533 frames. The changes from selection to submission were 0.002842° and 0.002865°. Benchmarks independently matched the CE solar curve to 15:42:39 and 18:19:15, then one second later in each submitted bank. On a level surface the corresponding ratios of horizontal travel to vertical drop are 0.67 and 1.55. This identifies a confounder, not its cost.
* **Where lists diverged.** Matching pool, generation, model and position gave 122 arrivals (+854 draws), 32 departures (−272) and 130 persistent keys (+69 from changed masks). None changed the count within a shared cascade. The remaining +289 are unattributed. Of the 854 arrivals, 320 had a previously free or different slot. Of 534 with a prior drawable, 480 had no intersection query on A. One of these had different bounds on B and is ambiguous. 479 had the same phase and cell result, then reached the main sphere test and drew on B. Inspect `012BD680`, `012BD6F0` (planes) and `012BD770` (radius over distance) before blaming residency. The other 54 already reached geometry on A and supplied identical inputs on B.
* **Observation cost.** 4.01 km in 681 s. 20,196 display intervals, 29.9985 FPS, p99 37.50 ms, six over 49.9 ms. Both over 66.5 ms (104.01, 95.70) aligned with the two heavy captures. Exclude this instrumentation from speed comparisons. SKIN 34.4 → 36.7 at motion → 42.1 °C peak, status 2. Stopped as planned. F10 clean, original profile, settings, slots, trial, older Lab and reference 150 verified.

Repeat with a common solar direction and independent camera fits. Keep time, simulation and traffic advancing. Revisit [the earlier increase](#lab-shadow-objects) only after matching illumination. Do not remove casters from these data.

<a id="lab-story-surface"></a>
## 30 December 2026 · Phone surface identified at the warning prompt

Fold8 USB Lab `r3save36`, [joint build](#lab-joint-hit) `c095c94`, SHA-256 `8614499de7702c95880a3123e5143348c59d2d7a7acada3846d7a72959684e6c`, Benchmarks `4e27757`. Main IV, High, Clip Capture off, PS12, Turnip, 60 Hz layer, sleep, reserve, original R32 draw. Only a disposable copy of slot 411 after the first mission. One scripted `back2` attempt, no manual steering.

* 307.94 m walk before the short approach, acknowledged cutscene skip, driver and passenger in the same cab. IV drove 721.22 m with neutral stick in 1,390 motion samples. Stopped within 2.02 m. Roman left. Incoming call after 57.78 s, answer after 0.50 s. Both speakers, two lines. Same cab remained stationary. Saw the occupied Willard, its stop and both exits.
* **Failed `warn-no-menu` again**. After Up the phone surface had six fresh labels. The aggregate source mask was 17, main text bank plus unsupported format. No confirmed menu, contact selection, outbound call or mission completion. Last sample 340.950 s of 3,250 rows. No further input. No new slot or cold load.

Live SKIN 35.5 → 40.2 °C, status 1. Clean exit. Staged manifest unchanged, still one mission. Restored and verified the Lab template, original trial, old Lab and reference 150. Use the existing call and trip as an independent workload. Resolve the real presentation of the prompt or a trustworthy equivalent game state on the host before another attempt. Keep the positive contact check.

<a id="lab-cascade-share"></a>
## 30 December 2026 · Shared geometry between cascades

Revisited the two [caster frames](#lab-shadow-objects). Of 807 and 1,428 draws passing the High opaque [batch model](#lab-batch-bound), 710 and 1,199 also had a resolved caster. Matched object, model, position tag, geometry and draw arguments, declaration, shaders, recorded viewport and test state, fade, bucket and alpha. The two exact shader programs reference no texture slots. Including stale vertex texture bindings would hide 413 of the second frame's candidate matches.

* Frame 12,386. At most 268 repeat submissions across views, 124 of them in both C3 and C4. The order of matching occurrences agrees in each adjacent pair.
* Frame 21,309. 520 repeats, with 311 between C3 and C4 in the same order. No proof of immutable geometry, equal constants or equivalent projections. Each view still needs the correct transformed geometry and depth.

Naive [Vulkan multiview](https://docs.vulkan.org/spec/latest/chapters/renderpass.html#renderpass-multiview) over the union of the four observed lists would submit 381,632 vs 227,374 triangle instances in the first subset and 604,184 vs 369,706 in the second. These counts do not measure vertex work or GPU time. Keep views selective. Look for reusable command preparation at the moment the game emits a shared span. Preserve separate visibility decisions and buffers until actual dependencies justify a change.

<a id="lab-z-abba"></a>
## 30 December 2026 · Alternate depth clears with R32 active throughout

Fold8 USB Lab `r3trace32`, `4f3c5c9`, APK SHA-256 `aae318ec80b548b6a0960684352a062f2e7e39212c06e04938d471318458600c`. Main IV, High, Clip Capture off, PS12, Turnip, 60 Hz layer, absolute sleep, reserve, copied slot. The [R32 replacement](#lab-clear-abba) stayed on. A retained the ordinary depth-only clear. B repeated the [known zero](#lab-z-proof) on the paired stencil plane. No comparison reader. 72 quick, 756/759 extended with three private skips and native checks passed.

**Cost.** 12,228 paired clears. 22 complete 255-Present blocks after the initial boundary. Exclude transition blocks 1 and 2, with 0 and 252 eligible frames. Of 100 windows, 62 had both display and meter endpoints inside a phase with 150 ms clearance. Across the four complete A–B–B–A groups, 1,223 / 1,273 intervals, **8.138 → 7.765 estimated GPU Mcycles per display (−4.58%)**, 25.395 → 25.392 active ms, 320.46 → 305.83 MHz. Each group favored B (−4.49%, −2.39%, −6.28%, −4.39%). Same schedule on six fixed controls 25–28 and 30–31 gave −2.43% to +2.50%. Process CPU 52.02 → 52.54 ms. Draws −0.50%, constants +2.86%. Independent check gave −1.63% GPU while moving with 8.33% more draws, −4.39% in the stopped group. **Only 546 m in 190 s**, much slower traffic than the other drives. No estimate of energy savings or thermal equilibrium.

**Stalls.** 5,099 intervals in 170 s, 29.992 FPS, p99 37.50 ms, two layer replacements. All three gaps over 49.9 ms occurred in B, well away from switches. The six displays around each real or sham switch stayed within 41.67 ms.

* Block 6, 108.15 ms. Direct reclaim on dxvk-cs overlapped by 59.69 ms. Queue 2,486 had no display. For 2,487, Queue +65.62, Acquire +104.25 ms. In blocks 5–20 direct reclaim totaled 23.95 / 74.15 ms. Allocation timing also favored A on fixed controls. Keep the failure, do not infer a cause from phase alone.
* Block 14, 149.68 ms. Render waited 112.85 ms for Main. Main's 126.61 ms episode included two 50 ms timeouts and wakes from worker 2017 after 11.83 and 14.40 ms. Ten worker sleeps overlapped the episode by 98.97 ms. No switch stacks or [caller witness](#lab-nav-witness) in this build. The lock remains unconfirmed.
* Block 19, 50.00 ms while stationary. Render consumed 23.80 ms of CPU and spent 8.41 ms runnable. Acquire +38.94 ms. No direct reclaim.

Live SKIN 33.6 → 40.2 °C, status 1. Audio count stayed at one. No failed or skipped Presents. Exit, settings, slot, original trial, old Lab and reference 150 verified. Retain the paired clear as a separate test option. Check sustained delivery, CPU, pressure and both causes of long gaps on the integrated candidate.

<a id="lab-size-lookup"></a>
## 30 December 2026 · Resolve the Android size callback once

Revisited the [profiled drive](#lab-mix-cpu) on the host. Verified the recorded APK, the packaged DXVK library and the unstripped input. Its entire executable text matched the packaged text. **224 of 66,832** CPU samples had a linker leaf and a `dlsym` stack through the SDL2 window-size query under Present. 212 still showed the WSI helper. Even deleting all 224 amounts to roughly 0.18 ms of Render CPU per display under proportional sampling. Other linker samples include thread-local storage. Keep those separate.

[Android's loader](https://android.googlesource.com/platform/bionic/+/refs/heads/main/linker/dlfcn.cpp#167) takes its shared lock during lookup. Use the process-lifetime callback pattern already used for [window ownership](../tools/android/apply_dxvk_android_patch.py), with a retry after missing exports. `e370144` retains live size calls, generation checks and the native reference on each call. No cached window or dimensions.

Mac TSan, eight callers after one missing export and one recovery. Control and candidate both called the size function 80,009 times with changing results. Lookups 80,010 → 2. Checked clean and previously patched DXVK sources, the rotation case and reapplying the patch. NDK ARM64 DXVK build, 74 quick, 761/764 extended with three private skips and native checks passed. No phone result on this revision yet.

<a id="lab-z-proof"></a>
## 30 December 2026 · Compare paired clears through the fourth cascade

Fold8 USB Lab `r3zread01`, `e6ea57f`, APK SHA-256 `2d5a9d367e863383b4b4beafb71ad3945cd38fcaeda54cf720f6e7ef3c97aab5`, [same setup](#lab-z-known). Only the private comparison read of a known 2048² single-level INTZ surface can consume the initial full dirty box. Read-only, full image, no other mapping. Leave guest maps and unknown accesses on the original path. The earlier failed replay remains part of the evidence. Host checks 72 quick, 755/758 extended with three private skips and native checks.

On parked frames **1,817 and 1,818**, four confirmed pairs on the same color and depth targets per frame. Each processed 242, 301, 532 and 666 geometry draws. Original and optimized R32F, depth and stencil matched bit for bit after geometry on all eight passes, as did the four atlas stripes at the end of both frames. Nine read-only initializations witnessed including the eight temporary controls. Live SKIN 34.6 → 37.7 °C, status 0. Exit, settings, copied slot, trial, old Lab and reference 150 unchanged. These two stationary frames establish no performance or motion result. For cost, alternate the paired stencil clear alone with R32 on throughout and all comparison readers removed.

<a id="lab-nav-witness"></a>
## 30 December 2026 · Identify the navigation lock at the time Main waits

Fold8 USB Lab, `0c03c1d` on [the integrated candidate](#lab-joint-hit) with Performance `ac2bc78` and Runtime `57d9b42`, APK SHA-256 `7ec8a2dd9b6ae332e7ff4b65cc259bae6716598361e5cf7525a4f94e3879555b`. Main IV, High, Clip Capture off, PS12, R32, Turnip, 60 Hz layer, sleep, reserve, copied slot. Retain the longest 16 real waits at exit. Only interrupt the [navigation delay](#lab-nav-signal) during contention on `02048FA4`. Keep both locks, cancellation and search. No change to generic Win32 waits. Native checks, TSan and ASan/UBSan on the host, 72 quick, 757/760 extended with three private skips. Each 190 s drive includes a 170 s sample, scheduler, switch stacks for Main and 2017, SurfaceFlinger and GPU clocks.

* A `r3trace30`, off. Live SKIN 34.3 → 40.3 °C, status 1. 1,133 m. 103 search delays, one contention. At +69.126 s Main waited **0.112 ms** for the first lock from `015B3E79` in the grid load. No overlapping search delay. Nearby displays 33.33 ms. Of 5,101 intervals, p99 37.50 ms, one 50 ms interval at display index 4,288, far from that wait. Request +27.28, Queue +25.92, ready +37.03, latch +42.31 ms from the prior display. Next 16.67 ms. Command-thread direct reclaim peak 1.04 ms.
* B `r3trace31`, on. Live SKIN 32.0 → 40.2 °C, status 1. 942 m. 72 search delays, one bypass. At +118.259 s, same lock and caller. Worker 2017, one delay, 13.49 µs overlap in a **72.19 µs** Main wait. Switch stack through `015B3E30` and `015B3E60` into EnterCriticalSection, next Present 5,276. Nearby displays 33.33 ms. 5,101 intervals, p99 33.33 ms, maximum 37.50 ms. Command-thread direct reclaim peak 2.32 ms.

Both 30.00 FPS. No skipped, repeated or failed Presents. Audio counts stayed at four and seven respectively. Both exits, copied slots, settings, original trial, old Lab and reference 150 verified. The targeted wake operated on the intended path. Neither run reproduced the long waits on [24](#lab-separate-use) or [27](#lab-high-clear). Different starts and traffic. No causal estimate of avoided stalls or heat. Carry the witness into a useful long drive instead of repeating short drives for a rare event.

<a id="lab-z-known"></a>
## 30 December 2026 · Preserve known stencil values without a separate depth read

Host check on both pairs of High descents and four earlier 1024² road frames. **12,912 cascade draws, zero with stencil enabled**. The four passes in each frame reuse one depth target. Each starts with a depth-only clear and the atlas draw separates the passes. The graph linked no texture samples to this depth target. It cannot rule out every other reader. Preserve the final depth and stencil.

[DXVK](https://github.com/doitsujin/dxvk/blob/19ed75f/src/dxvk/dxvk_context.cpp#L2345-L2379) already avoids stores when a covering clear is known before the prior render pass ends. It also [combines depth and stencil access](https://github.com/doitsujin/dxvk/blob/19ed75f/src/dxvk/dxvk_context.cpp#L2612-L2631) when separate access is unavailable. In [Turnip](https://chromium.googlesource.com/external/gitlab.freedesktop.org/mesa/mesa/+/f5b314d7e32c9c501700d54cb0204f39627680d0/src/freedreno/vulkan/tu_device.cc#1542), [D24S8 couples both planes](https://chromium.googlesource.com/external/gitlab.freedesktop.org/mesa/mesa/+/f5b314d7e32c9c501700d54cb0204f39627680d0/src/freedreno/vulkan/tu_pass.cc#996). A depth discard alone can still leave a load and a store. Test the load first. On a private single-level, single-sample 2048² INTZ resource initialized to zero, extend the exact full depth clear to repeat the known stencil zero. Retire that knowledge on any stencil operation or unknown access. Leave stock paths alone. No assumption about GMEM selection, compression, physical bytes or speed.

Fold8 USB Lab `r3z2401`, `e9237d5`, SHA-256 `539938f845d10d9bc1d7dcb4f7f05130c170dbf94c5f7834d2441223dba57771`. Main IV, High, Clip Capture off, PS12, R32, Turnip, 60 Hz layer, sleep, reserve and copied slot. The [paired replay](#lab-clear-proof) requires both the depth optimization and the color replacement on the same target. **Incomplete**. Parked frame 1,785, cascade one matched R32F, depth and stencil after 242 geometry draws. The second pass failed the proof and the next frame did not qualify. No atlas result. The first read-only unlock in DXVK can upload the constructor's full dirty box. That write invalidates the lifetime condition. Isolate the private reader before retesting. Keep ordinary guest mappings unchanged. Live SKIN 35.7 → 38.0 °C, status 0. Exit, settings, Lab copy and protected originals verified. 72 quick, 755/758 extended with three private skips and native checks passed.

<a id="lab-clear-abba"></a>
## 30 December 2026 · Alternate the High fill inside one drive

Fold8 USB Lab `r3trace29`, Performance `faadcbf` on [the High comparison](#lab-high-clear), APK SHA-256 `60bb884da502e1e97951036a5bacfed87f0921545ff9e82d9aeda29ebab8e163`. Main IV, High, Clip Capture off, PS12, Turnip, 60 Hz layer, absolute sleep, reserve, copied slot. A checks coverage and draws. B checks the same coverage and uses the typed clear. Switch only after 255 successful swapchain Presents. This is the earlier trained CPU control. 72 quick, 755/758 extended with three private skips and native checks passed.

After the initial boundary, 22 of 24 blocks were complete. Exclude the two transition blocks with 0 and 205 eligible frames. Of 100 display windows, 80 lay inside a single phase with both display and meter endpoints at least 150 ms from either boundary. Each B block used 1,020 clears. No observed gap over 33.34 ms in the first six displays at the ten real and ten sham switches in the measured interval.

| Subset | A / B intervals | A / B GPU Mcycles per display | A / B active ms | A / B GPU MHz | A / B process CPU ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Contained windows | 2,043 / 2,040 | 8.339 / 7.729 | 25.38 / 25.58 | 328.6 / 302.2 | 55.07 / 55.29 |
| Four complete A–B–B–A groups | 1,635 / 1,633 | 8.356 / 7.797 | 25.42 / 25.57 | 328.7 / 305.0 | 55.23 / 55.37 |

The four group changes were −10.27%, −8.13%, −5.26% and −2.50%. The pooled estimate is **−6.69%** with 0.3% more draws. The same phase on the four earlier fixed-mode drives gave −1.34% to +2.21%. These groups share one session. Most of the difference comes from clock selection. No direct energy or thermal claim.

* Over those four complete groups (68 s each), direct reclaim on `dxvk-cs` took 3.46 / 13.79 ms. Counts of positive 128 or 256 KiB steps were 50 / 91. The corresponding portions also had more reclaim and more steps on **all four fixed-mode controls**. Route phase confounds the attribution.
* Full route 941 m. 5,100 intervals at 30.000 FPS, p99 37.50 ms, one over 49.9 ms, none over 66.5 ms. On #5647, inside B, 27.79 ms elapsed from the previous Present return to entry. Queue at +20.58 ms relative to the previous display, Latch +25.27, request +27.08, true Acquire +42.27, display +50.00. The third SurfaceFlinger column reported Queue. No direct reclaim overlap. The next two display intervals were 25 ms each. The same 50 / 25 / 25 rhythm can occur even when the request is on time. This does not identify the fence status in [the sustained run](#lab-joint-heat).
* SKIN live 35.4 → 40.8 °C, status 1. Audio counter six throughout. Clean exit, settings, copied slot and protected originals verified. Retain the clear in integrated trials. Keep the display phase unchanged. Recheck motion, image and sustained headroom before any default change.

<a id="lab-joint-heat"></a>
## 30 December 2026 · The combined CPU and shadow changes still reach the heat stop

Fold8 USB Lab `r3joint03`, [same binary as the contact check](#lab-joint-hit), `c095c94`, SHA-256 `8614499de7702c95880a3123e5143348c59d2d7a7acada3846d7a72959684e6c`. Main IV, 2040×1540 High, Clip Capture off, Turnip, 60 Hz layer, PS12, R32F clear, absolute sleep, reserve, separate training, copied save. No readback or Perfetto. The run started at live SKIN 33.7 °C, 35.7 °C at motion. **Stopped at 44.0 °C, status 2.** F10 at about +1,123 s of driving. The 1,123.2 s recording ends before goal 4 on the fourth approach. No completion record. Clean shutdown, unchanged trial copy, original trial, old Lab and reference 150 verified. The early exit skipped the final config export. A separate idle check confirmed the exact High/off settings hash and shutdown sequence.

* **Delivery.** 657 consecutive windows, 33,507 display intervals in 1,116.9 s. 30.000 FPS, p99 37.50 ms, 17 over 49.9 ms (0.51 per 1,000), two over 66.5 ms. All Presents completed. The audio underrun counter stayed at two through 588 samples. The 91.56 and 133.33 ms events near +205 and +213 s preceded the heat limit. At the 14 roughly 50 ms intervals, Present returns were 32.87–34.40 ms apart. Three consecutive displays spanning each event covered 100 ms. Check actual latch and acquisition before changing the display phase.
* **Work.** 54.14 process CPU ms per display through window 654. Whole GPU estimate 8.116 Mcycles per display, 76.39% active. Process RSS 1,524 → 2,113 MiB, peak 2,114. CPU0–5 ceilings first reached 1,785.6 and 1,555.2 MHz at +271.9 and +795.5 s of driving. The [closest control](#lab-mix-scene) started colder. In 181 moving pairs with similar position, direction, speed, lap, CPU cap and draw/state/constant counts within 5%, GPU 8.561 → 8.145 Mcycles, active time 25.59 → 25.45 ms, Render CPU 12.89 → 12.69 ms. Only seven longer pairs for process CPU, 57.37 → 55.99 ms. No direct energy measurement.
* **Repeat visits.** Three full descents. Draw medians 4–2 seconds before goal 4 were 2,999 / 3,622 / 4,476 and before goal 6 were 2,860 / 3,427 / 3,630. The first two 4–6 legs matched 57 and 56 motion windows with `r3scene01`. Only 44 matched on the third. The next return to goal 2 spent 45.9 s outside confirmed motion versus 10.9 and 14.1 s in the earlier runs. No independent camera or weather data in this session. Across 58 first/third moving pairs within this run, draws rose 2,811 → 3,605, Render CPU 11.32 → 14.11 ms and GPU 7.85 → 8.88 Mcycles.

Keep the [three-visit increase](#lab-shadow-objects) as the current steady-work target. Compare actual visibility, geometry and preparation per visit. Separate the wait before Present from display-side pacing. This attempt fails sustained acceptance even though the average rate and gap count met their targets.

<a id="lab-joint-hit"></a>
## 30 December 2026 · Integrated Lab collision with the trained lift and High clear

Fold8 USB Lab `r3joint02`, `c095c94`, SHA-256 `8614499de7702c95880a3123e5143348c59d2d7a7acada3846d7a72959684e6c`. [Separately trained CPU](#lab-separate-use), [recursive drawable cleanup](#lab-link-callers), [High clear](#lab-clear-proof) and inactive campaign probes. IV High, Clip Capture off, Turnip, 60 Hz layer, PS12, sleep, reserve, copied slot. The signed private package passed both dispatch and all six direct caller checks. 72 quick, 757/760 host, three private skips, native checks and CE story and impact probes under ASan/UBSan. `r3joint01` was refused before launch by the 60 s idle check. Last activity matched the prior Lab exit.

**Functional regression check.** One collision against the [previously repeated cue](#lab-mix-impact), no trace or readback. 450 polls, contact once at 263 game ms (previous 262 and 261), separation 4.45 m, closing speed 20.96 m/s, loss 20.74 m/s. Both cars lost 64 health. Seven vehicles observed. 510 intervals, 30.0 FPS, max 41.67 ms, 7.518 estimated GPU Mcycles per display. No change in audio counters during the trial. A single run cannot isolate cost. SKIN 34.3 → 37.8 °C, status 0. Exit chain, settings, slot copy, old Lab, original trial and reference 150 verified.

Next test the full 21-minute loop without readbacks or deep tracing. Look for delivery through 20 minutes, thermal headroom at matched work, stable memory, sound and a clean exit. Preserve the 44 °C early stop for this experiment. Record shorter trials in full.

<a id="lab-clear-proof"></a>
## 30 December 2026 · Compare shadows and atlas after geometry in two live frames

Fold8 USB Lab `r3proof01`, Graphics `c9a1aa6`, SHA-256 `1d75f8a24c04d929d4f8ad37ae77c0253a152cc771dc86ba91c8a81ad76e078a`. Main IV, High, Clip Capture off, Turnip, 60 Hz layer, PS12, sleep, reserve, copied slot. The [typed clear](#lab-high-clear) runs on the real surface. Replay the original negative fill, geometry and conversion on private targets. No readback before the first caster. Host 72 quick, 754/757 extended with three private skips and native checks passed.

On the stationary daytime street, frames 1825 and 1826 each completed all four cascades, 242 / 301 / 538 / 671 geometry draws. Exactly one clear per pass. **Zero differing R32F, Z24 or stencil values** across the eight non-empty 2048² comparisons. Both 4096×1024 R16F atlases matched exactly, with variation in all four stripes. This checks the downstream result beyond [the initial fill](#lab-high-init) for this view. The extra draws and readbacks invalidate timing comparisons. Verify motion and memory independently. Live SKIN 36.8 → 38.4 °C, status 0. Normal exit, isolated profile restored, user files and reference 150 unchanged.

<a id="lab-shadow-objects"></a>
## 30 December 2026 · A repeat descent adds ready casters as well as new objects

Fold8 USB Lab `r3caster01`, `0fec85f` on [the two earlier views](#lab-high-cascades), APK `be44889b47fbf84616dd6264b9b87aadb9a4480feed41149f99cd82854214f3f`. Same IV High, Clip Capture off, PS12, Turnip, 60 Hz layer, sleep, reserve, copied slot and stock driving. Targeted command attribution at creation and execution in the two capture windows. 72 quick, 753/756 extended and native checks passed, three private skips.

| View | Goal 6 camera → captured frame | All draws | Shadow geometry, near → far | Draws attributed / geometry |
| --- | --- | --- | --- | --- |
| First | 12384 → 12386 | 2826 | 142 / 164 / 302 / 677 | 1026 / 1285 |
| Return | 21307 → 21309 | 3606 | 201 / 245 / 569 / 1061 | 1643 / 2076 |

Two full captures, no lost events. Camera distance 0.33 m and 0.05°, minute 889, weather 0, FOV 45°. All 21,464 draw counts agreed between profiler and trace. The four initial fills were unchanged. **+791 geometry draws** (+651 in the far pair), +214,724 triangles. Remaining passes net −11. This reproduces the earlier +787. Commands and triangles have different costs. Neither gives GPU duration.

* Of +791, +174 remain unattributed. Of the rest, 118 newly observed keys contributed 794 draws, 29 departing keys removed 267 and the 137 retained keys gained 90. Keys combine pool, index, seven-bit generation, model and a position hash. Wrap or collision is possible. Across the retained keys, 27 changed cascade membership. No change in draw count for an object in a cascade shared between visits, no repeated identical geometry binding and arguments for that object in the same cascade. Captured fade and command alpha were full throughout.
* **92 of 118** new keys already had a nonzero drawable field at the first snapshot, accounting for 472 of 794 draws. Changed generation or model accounts for 294 draws, previously free slots for 28. No new key had a matching generation and model with a zero drawable field. This is a CPU snapshot near the first view. GPU residency and earlier visibility are unknown. Only 12 new draws linked to a parent observed in an earlier shadow pass.
* One model (19503 in this process) rose from one to eleven instances, eight draws each in both far cascades, **+160**. Keep the instances. Check the visibility decision before submission and whether identical mesh preparation can be shared. [Binding changes](#lab-batch-bound) still rule out naive multi-draw. No basis to suppress a caster using a zero main-camera mask or presumed LOD duplication.

Planned end after the second capture, startup SKIN 34.3 °C, peak 42.0 °C, status 2. 19,583 intervals in 384 windows, seven >49.9 ms, max 99.84 ms. Captures perturb the run. No speed or sustained claim. Clean exit, settings, Lab copy, original trial, old Lab and reference 150 verified.

<a id="lab-block-return"></a>
## 30 December 2026 · A 64 MiB change on the same road, with no long display

Host revisit of 29 completed Lab traces with allocation counters, including partial drives. In eight (`r3trace06/10/11/12/13/15/20/28`) the process GPU counter fell by 64 MiB on dxvk-submit between −805 and +397 ms from the first display boundary, then rose by 64 MiB on Render 53.39–83.57 s into the window. All eight increases were near x 1191–1195, y −568…−536, goal 1. The surrounding Present starts were 36.6–50.9 ms apart. The covering display interval and next three never exceeded 37.5 ms. This repeats [the earlier timing caveat](#lab-pool). No evidence to cap block size again.

The [DXVK submission loop](https://github.com/doitsujin/dxvk/blob/19ed75f1c86109b3a4b9dddf1937d12fc32230e3/src/dxvk/dxvk_queue.cpp#L196-L199) invokes [periodic allocator cleanup](https://github.com/doitsujin/dxvk/blob/19ed75f1c86109b3a4b9dddf1937d12fc32230e3/src/dxvk/dxvk_memory.cpp#L1839-L1898), including a 20 s idle policy. Counter changes cannot identify the pool, resource or allocation latency. In [A28](#lab-high-clear) CS was already spending about 35 ms in reclaim in the four seconds before the display sample. Both high and low reclaim totals occur in the eight trials. Use the same process and sham switches to separate the clear from initial memory state.

<a id="lab-link-callers"></a>
## 30 December 2026 · Check the actual callers of the link pool

Host only. The [self-lock fix](#lab-link-pool) needs all six direct calls and both dispatch entries. [An internal call can bypass --wrap](https://sourceware.org/binutils/docs/ld/Options.html). In a small Android ARM64 test Clang inlined the original in all six same-file builds (O1/O2/O3, native and ThinLTO). Separate compilation reached the wrapper in all six. Core `5fee1cb` now requires external references from the CE callers and the table before linking and the exact hook pair afterwards. Eight private archives passed. Merged, missing and extra imports were rejected in host tests. Use `--lab --entity-links` to try it. Default builds keep original locking.

Two **host builds only** from this commit and the same trained archive. Stock `823f73a7eb9c7f0556eb378c28f11f6cf6ffb86b6868ac3220f12b227b720616`, enabled `939ace0aaebb0ae038aa2be664ab7825666fef737c31b757262edde4e9494fe1`. Rejected mismatched private DXVK recipe, then used the matching dependency tree and verified cached jars. Only the game library changed inside the payload. Checked both dispatch relocations, three callers per wrapper and no direct bypass in the packaged ARM64 text. Runtime ThinLTO on, lifted archive ThinLTO off. 74 quick, 760/763 host, three private skips and native checks passed. Includes `da81586` with [the Roman2 checkpoints](checks/README.md) verified separately with CE handlers under ASan/UBSan. The independent Lab3 device build has its own identity.

<a id="lab-high-clear"></a>
## 30 December 2026 · A typed High shadow clear in both road orders

Fold8 USB Lab. Signed `888418e` on [the integrated control](#lab-mix-heat), APK SHA-256 `1502e3c45b3326492ffaa335e5057635d6376e209643e01bccdae49dace99659`. Main IV, 2040×1540 High, Clip Capture off, PS12, Turnip, 60 Hz layer, sleep and reserve, separate processes with a copied control save. Same APK. Only B replaces [the first full R32F draw](#lab-high-init) with a typed clear, gated by the shader pair, resources, state, full coverage and query state. A keeps the original draw with diagnostic code installed. Host 72 quick, 754/757 with three private skips and native checks passed.

| Run | SKIN live / peak °C | m / moving s | Intervals / >49.9 / max ms | CPU ms / Mcycles per display | GPU Mcycles per display | dxvk-cs direct reclaim ms / GPU peak MiB |
| --- | --- | --- | --- | --- | --- | --- |
| r3trace25 A | 35.9 / 40.4 | 940 / 123 | 5100 / 1 / 54.17 | 53.72 / 85.88 | 8.222 | 81.7 / 1567.6 |
| r3trace26 B | 35.9 / 40.2 | 1139 / 156 | 5099 / 2 / 91.55 | 53.70 / 86.61 | 7.640 | 193.7 / 1574.4 |
| r3trace27 B | 35.9 / 40.7 | 817 / 128 | 5099 / 3 / 99.84 | 53.80 / 86.82 | 7.945 | 140.5 / 1553.5 |
| r3trace28 A | 35.9 / 40.3 | 939 / 126 | 5101 / 0 / 41.67 | 53.75 / 86.77 | 8.244 | 21.9 / 1540.0 |

**Steady work.** 190 s drives, 170 s consecutive display histories. No trace loss, full scheduler frequency coverage, p99 37.5 ms each. Both B logs reached 20,480 clears, both A had zero. A25 failed the strict FoldDrive clock check. Do not waive it. Diagnostic [Present alignment](#lab-separate-use) gave 21 and 25 matched moving pairs across the two orders (100–600 m, same goal, 10 m, 3 m/s, 10°). GPU Mcycles per display A → B 8.320 → 7.955 and 8.559 → 7.956. Shifting either Present key by one frame preserved the sign. Strict clock alignment on the reverse pair alone gave 8.550 → 7.968.

With draws, states and constants within 5%, 10 and 14 pairs remained. GPU 8.296 → 7.847 (−5.4%, 10/10) and 8.518 → 8.007 (−6.0%, 12/14). Active GPU 25.03 → 25.21 and 25.18 → 25.49 ms at 331 → 311 and 338 → 314 MHz. CPU Mcycles 88.34 → 87.71 and 88.14 → 87.04. Requiring similar CPU and GPU frequencies left only two and one pairs. These are estimates under natural clocks. Neither joules nor a heat improvement established.

**Hitches.** A25's 54.17 ms and both B gaps around 91.54 ms contained respectively 20.68, 39.24 and 51.11 ms of direct reclaim on `dxvk-cs`. The latter two include single stalls of 37.89 and 40.02 ms followed by +128 KiB on the same thread after 1.003 and 0.153 ms. Each first Queue went undisplayed. B27’s 99.84 ms gap had zero CS reclaim. Main slept 96.70 ms overlapping eight delays on 2017 for 75.20 ms. Render waited 81.65 ms. Keep looking for the navigation lock at the switch. No single cause covers the two remaining 50 ms gaps.

**Decision.** B spent more time reclaiming in both orders. CS positive growth (55.66, 57.95, 51.76, 50.04 MiB) and peak allocations do not establish why. Take the clear into a guarded combined Lab trial. Keep default draws until after-caster depth, atlas and downstream equality, allocation behaviour and sustained delivery are checked. Thermal status peaked at 1. Stable audio counters during the road, normal exit, isolated profile restored and protected hashes matched after each trial.

<a id="lab-batch-bound"></a>
## 30 December 2026 · Bound the return from batching before touching High

Host only. No additional device trials. The 1024² guard in FoldBatch excludes all four 2048² cascades in the [two High descents](#lab-high-cascades). Replay of the recorded states with only the target size widened in the model found at most 556 of 3,020 and 857 of 3,868 scene draws combinable under the tested grouping rule. It requires the shader pair, layout, one 36-byte stream, R32F/INTZ, the matching depth and blend state, 16-bit indices, bounded runs, and only indices then stream setters between draws. Every joined boundary changes the binding pair. Merely emitting [multi-draw](https://docs.vulkan.org/refpages/latest/refpages/source/vkCmdDrawMultiIndexedEXT.html) with the old buffers cannot implement that grouping. [DXVK already groups compatible commands](https://github.com/doitsujin/dxvk/blob/19ed75f1c86109b3a4b9dddf1937d12fc32230e3/src/dxvk/dxvk_context.cpp#L1600-L1670).

The two frames gave 222 and 361 groups. Deduplicating runs by recorded IDs, layouts and counts within a frame would still involve about 5.3 and 6.7 MB of packed geometry. The records cannot prove immutable bytes, resource lifetimes or eligibility. Four older road frames at 1024² gave limits of 762–777. The [separate fixed-view trial](evidence/README.md) actually saved 728 draws per frame on average at **+0.705 ms** render CPU. In [the CPU profile](#lab-mix-cpu) the draw, index and stream paths through `00DB6180` together account for 2,242 of 66,832 samples across **all** passes, including driver work. Only a fraction is avoidable here.

Keep the size guard. Prefer eliminating redundant submissions before D3D9. Revisit packing if asset lifetime and reuse justify the memory and whole-frame cost. `ec030c9` computes [stage CPU per saved draw](https://github.com/LibreCityIV/LibreCityIV/issues/4) across the same retained samples including unsuccessful work. Synthetic check 6,000 ns / 48 = 125 ns. Zero savings gives no estimate. Core quick 74, extended 758/761 with three private skips and native checks passed.

<a id="lab-lookout"></a>
## 30 December 2026 · IV recognizes a replay skip and reaches the lookout

Fold8 USB Lab, `r3save35`, `d786d43` (Benchmarks through `0564b16`), APK `f8e51d6fe1fbcd74f843ce44b47c9ec5e9a1678354b2cb50e369c749e04d6e5c`. Main IV High, Clip Capture off, PS12, Turnip, 60 Hz layer, reserve and absolute sleep. One disposable copy after the first mission. No physical pad or IVPilot. `back2` tried the whole episode with stock tasks, script observations and discrete pad responses. The host rechecked [the ride](#lab-story-ride) and [the call](#lab-story-call) before arming. 3,202 rows to 341.333 s. Live SKIN at startup 35.0 °C, peak 40.0 °C and status 1.

* Six stock foot targets verified. One A after 1,521 ms of cinematic time. The game acknowledged the skip on the next poll. The 500 ms neutral loading gap spanned 15 Presents. Fresh control before boarding at 93.533 s, down from 216.7 s in the unskipped call trial. The cab drove 722.53 m to 2.27 m from the objective. Roman got out. The phone rang after 58.07 s, both speakers and both lines observed.
* Same script, one Willard. Tracked the two occupants from 55.46 m away, stopped at 20.44 m, both out on foot. Sent Up. **FAIL warn-no-menu**. The phone script became active and six fresh labels were present, but none identified the expected menu. No blind contact selection or retry. Warning, return, mission completion, new save and reload remain unverified.

Clean guest exit. Staged and final slot sets identical. Template restored, settings, old Lab, original trial and reference 150 unchanged. Check how IV identifies phone screens and selected contacts on the host. Keep this failure and use the earlier confirmed portion for independent checks.

<a id="lab-link-pool"></a>
## 30 December 2026 · A reproducible CE self-lock when drawable links run out

**Host and signed package only.** Followed the [FusionFix lead](https://github.com/ThirteenAG/GTAIV.EFLC.FusionFix/blob/b142d82fb045b32851191438950f9438a26b1c16/source/memory.ixx#L604-L631) with the private CE image. In `01484710`, eviction for an empty pool or a full cleanup list can call `01484820` before releasing the same spin word. The unmodified x86 and both ordered lifts retry their own lock. The reproducer stops after twelve retries. The live lists are consistent at each nested release. No eviction in either training profile. No connection established to the [navigation wait](#lab-separate-use) or to a hang on the phone.

Runtime `90a5c0d` holds the existing recursive cleanup section over both operations. It admits the nested release while preserving the original list logic. Core reran seven cases on both lifts, with and without the wrappers. Normal insertion, both eviction paths, refusal and reuse matched the reference list, entity and reference-count states with recursive entry. Contention and shutdown unwind covered on the host. The first APK check rejected both unexpected hooks. Required the exact pair on the full CE trial and tested absent and partial pairs. Older archives and empty fixtures keep their original inventory.

USB Lab `bd83101`, SHA-256 `6b233e3b0107062f5af72fa91a9e1ba833f033dd3429c1bd49f5a28fe7f2ff1f`, uses the trained `precise-separate` archive. Verified the packaged ARM64 text and relocation targets against the unstripped library. Three direct callers and one dispatch entry per wrapper. Only the wrappers enter the original code. Clang emitted separate calls for the nested and non-nested paths. 72 quick checks, 756/759 host tests plus native checks, three private fixtures skipped. Check normal play, return and exit before deciding on the shared build.

<a id="lab-separate-use"></a>
## 30 December 2026 · A smaller guest CPU cost in both road orders

Fold8 USB Lab. A is [the trained chain](#lab-mix-heat) `f3511c3`, SHA-256 `aa1a9ee529844d93128dccfa43c97ad55a7634a92b9084ecc4422ff8881288e7`. B is the [separately trained lift](#lab-separate-train) `d93dd0f`, SHA-256 `7f263af1c0a609ad25673bb661261d3b85937d85d06767f5cfc1faf6a339f009`. Same offline main IV, High, Clip Capture off, PS12, Turnip, 60 Hz layer, reserve and absolute sleep. Fresh process and copied control slot per 190 s drive. Perfetto scheduler, clocks and SurfaceFlinger over 100 consecutive 1.7 s windows per drive, no reported loss and full CPU frequency coverage.

| Run | Live SKIN launch / peak °C | Route m / moving s | Intervals / >49.9 ms / max ms | Process CPU ms / Mcycles per display | GPU Mcycles per display |
| --- | --- | --- | --- | --- | --- |
| r3trace21 A | 36.1 / 41.1 | 799 / 111 | 5100 / 0 / 33.334 | 54.11 / 84.72 | 8.281 |
| r3trace22 B | 36.1 / 40.8 | 939 / 128 | 5101 / 0 / 37.500 | 53.89 / 83.17 | 8.173 |
| r3trace23 B | 36.0 / 40.9 | 924 / 139 | 5100 / 0 / 33.334 | 53.19 / 82.20 | 8.187 |
| r3trace24 A | 36.5 / 40.9 | 1136 / 153 | 5099 / 2 / 79.088 | 55.33 / 85.50 | 8.085 |

**Diagnostic motion match only.** Both A runs failed the strict FoldDrive endpoint clock check by showing 4 and 3 ms of drift against a 2 ms limit. B passed both times. Align route observations to Present numbers instead. Within 100–600 m, same goal, 10 m, 3 m/s and 10° gates, 24 moving pairs out of 30/29 and 34/29 windows. A → B estimated process Mcycles per display 87.43 → 84.93 and 89.59 → 85.25 (−2.9% and −4.8%). Moving either frame key forward by one keeps the sign. Within 5% CPU/GPU clocks, draws, states and constants, eight and fourteen pairs remain, 90.50 → 86.71 and 87.84 → 83.03. Performance independently matched 28 and 29 pairs, −1.9% and −4.4%. Under a common 1,785.6 MHz ceiling Main saved 1.0% and 4.9%, Render used 1.9% and 1.3% more with about 2% more draws. Traffic and training differ. No separate effect for the compiler assumption, heat or energy.

**A24 tail.** Queue 5209 arrived 83.23 ms after 5208. Main slept 50.05 and 11.78 ms with wakes from 2017. Render waited 50.09 ms for Main. Display gap 79.09 ms. Queue 5210 had no latch or display. Queue 5211 took 31.52 ms to become ready and the display gap was 50 ms. No command-thread direct reclaim in the first interval, maximum 0.156 ms in the second. Collect switch stacks for [the navigation hypothesis](#lab-nav-signal) before naming the lock.

Peak status 1 throughout. Stable audio counters 4, 1, 1, 6. No failed or skipped guest Presents. All four exits clean, copied slot, settings, original trial, old Lab and reference 150 unchanged. `176b7bc` keeps B opt-in. Six standalone register cases at O1/O2, 74 quick checks and 758 of 761 host tests plus native checks passed, three private fixtures skipped. Check a combined build outside the training route and at sustained clock limits.

<a id="lab-lit-cost"></a>
## 30 December 2026 · Keep the original daylight shader after a timed comparison

[Three HDR pairs matched](#lab-lit). Timed without readbacks on Fold8, USB, offline IV Lab3, High 2040×1540, Clip Capture off, PS12, Turnip, 60 Hz layer, sleep and reserve, profile use. Signed `d852b94`, SHA-256 `b0834235215b9fe354d9984b400af65c141c67699e4d10424e4627570df7fdfe`. Both sides checked the same state and cached the same shader objects. Only B bound the new shader around the eligible draw. Host passed 72 quick, 753/756, native and a separate 46-dispatch ASan/UBSan model covering fallback, faults and teardown.

| Run | Start / peak °C | Eligible draws | Route m / moving s | Display intervals | >49.9 / >66.5 ms | Worst ms | Scheduled CPU ms / display | GPU Mcycles / display |
| --- | --- | ---: | --- | ---: | --- | ---: | ---: | ---: |
| `r3trace18` A | 35.6 / 40.5 | 5951 | 939 / 125.5 | 5100 | 2 / 2 | 112.311 | 54.57 | 8.219 |
| `r3trace20` B | 34.9 / 40.5 | 5946 | 939 / 125.0 | 5100 | 0 / 0 | 33.334 | 54.18 | 8.142 |

The intervening B attempt `r3trace19` saw the apartment without a recognized loading frame. Stopped before movement. All three exits clean with copied slot unchanged, launcher restored, profile and reference 150 checks passed. Both completed 190 s drives had 170 s of Perfetto and display history, p99 33.333 ms, status ≤1 and no further audio underruns in the sample. In A, dxvk-cs spent 58.81 ms in order-6 reclaim before a 256 KiB increase during the first gap. The 91.561 ms second gap had no reclaim. Main slept and woke from 2017, Render spent 12.9 ms runnable. No stack identifying a specific lock. Neither delay is credited to shader selection.

**Stop this variant.** Both direct route clocks missed the strict check by 3 ms. Diagnostic alignment by Present number in the 100–600 m moving section matched 21 of 33 and 29 windows at 10 m, 3 m/s, 10° and equal goal. GPU 8.361 to 8.295 Mcycles per display. Keeping draws, state and constant counts within 5% left 15 pairs, 8.428 to 8.385. Independent alignment of 25 moving pairs found 0.2% lower GPU work and queue to display p99 of 32.19 vs 32.34 ms. One order only. The small differences are within [prior variation](#lab-control) and give no evidence for the 5% target or better sustained heat. Keep native resolution and redirect work to the cascades.

<a id="lab-lit"></a>
## 30 December 2026 · Skip shadow sampling when the daylight term vanishes

The [resolution diagnostic](#lab-pixel-cost) held up in a second analysis. In twelve moving pairs with the same CPU ceiling and draws, states and constants within 5%, estimated GPU work fell from 8.353 to 7.314 Mcycles per display. Busy frequency fell from 331.6 to 290.9 MHz, active time 25.19 to 25.14 ms. Median queue to display 28.40 to 28.44 ms. Keep 2040×1540. These short observations do not measure energy.

The large daylight pass samples the shadow atlas twelve times. Try branching around those samples and highlights where both the decoded material specular term and the original saturated sun factor are zero. Keep ambient light, albedo and alpha. Inspect the actual material after updates. Four earlier road snapshots suggested about 41% of pixels meet this condition. The group count and branch cost on Adreno are separate questions. Require exact shader digests, matching vertex program, one R16F mip and identical point or linear filters with no bias or FETCH4. Use [explicit LOD](https://learn.microsoft.com/en-us/windows/win32/direct3dhlsl/texldl---ps) inside divergent flow. Checked the coordinate swizzles and Vulkan 1.3 validation of both programs through the pinned compiler. The bytecode transformation passed ASan/UBSan with 3,096 mutated inputs and the matched program.

Fold8 offline Lab3, original IV, copied slot, High, Clip Capture off, PS12, Turnip, profile use. Private `43c9232`, APK SHA-256 `f4337722e1b79b3ca508ee78c6068ffedfa66351035ee40e4ced7cfc01a7ed5a`. Native tests passed, 72 quick and 753/756 host checks with three fixture skips. `r3lit01` completed 190 s, live SKIN 32.6 to 39.7 °C maximum, status 0. Frames 2529, 3809 and 5641 covered two moving goals and a red light. The original drew to the game target. Replaying the alternative on a separate full-size HDR target gave **0 differing 64-bit pixels out of 9,424,800**. Point sampling, a single 4096×1024 atlas mip and zero bias confirmed each time. Clean exit, slot set unchanged, launcher and protected profiles including reference 150 verified.

These samples establish equality in three views only. Time the guarded variant separately without readbacks. Drop it if divergent work, register pressure or the extra state operations consume the gain.

<a id="lab-high-init"></a>
## 30 December 2026 · First fill of each High shadow map

Fold8 offline Lab3, original IV, copied parked save, High 2040×1540, Clip Capture off, PS12, Turnip Adreno 840. Diagnostic build `ff9c06d` (Graphics `fde069f` on the isolated High probe, precise, no profile use), APK SHA-256 `951b238fce0f687d79dc3c17c308a6384d4cd1a2f9307ce8e35f733e461515e5`. Native tests passed, 72 quick checks and 746/749 host cases, three fixture skips.

* `r3high01` and `02` stopped before sampling. The diagnostic build expected the shader selector in its trace setting. After correcting that, the controller treated the non-recording selector as an active capture. Scope the exception to the exact APK, verified selector and active PS12. Peak SKIN 38.3 and 37.9 °C.
* `r3high03` started at 35.4 °C. On frame 1849 all four first draws wrote the expected negative R32F constant over 2048² pixels each. The replay on a contrasting clone and an exact typed clear after resetting the clone each matched the original at all 16,777,216 pixels. Depth and stencil writes were disabled. Peak 38.0 °C, status 0. All three exits clean, copied slots unchanged, launcher restored, protected profiles and reference 150 unchanged.

The readbacks test coverage at this viewpoint only. Before replacing a draw, prove coverage and state on that invocation or keep the original. Check the cost of the clear and transitions on the road. No claim about frame time, later casters or heating.

<a id="lab-pixel-cost"></a>
## 30 December 2026 · Cost of guest resolution on the ordinary road

Fold8 USB Lab, `a37114d5`, APK `98ba48efc97589d37b6a90827828e2d49506f665ad46cb050446ec474839edc1`. Same integrated `f3511c3` code, driver and PS12. Only a Lab marker changes the guest width and height at launch. IV High, Clip Capture off, Turnip, Legacy, reserve, absolute sleep, 60 Hz. The surface stayed 2040×1540. **Diagnostic only.** At 1632×1232 IV renders 36% fewer pixels, including its HUD. This changes image quality.

`r3pxshot01` stopped before launch. The test settings folder had four files, including a backup and two data files. Staged verified read-only copies of all four and restored the original directory on close. `02` stopped because the first device was still 2040×1540. IV changed the size in its next main swap-chain reset. `03` did not launch during the post-exit idle check. `04` verified the second reset, 778/778 four-target draws and viewports with matching INTZ, HDR, full-screen PS12, final target and PPM at 1632×1232, no source or destination rectangle at Present. The final radar viewport was smaller. High cascades remained at 2048². No game assets or personal data in Git.

Two fresh IV launches with the same copied slot and 170 s of Perfetto and display history inside each 190 s drive. No image captures in timed runs. A started at 33.1 °C and moved at 35.3 °C. B started at 33.7 °C and moved at 35.9 °C.

| Trial | Guest | Route m / moving s | Display intervals | Max ms | GPU Mcycles / display | GPU active ms / display | Busy MHz | SKIN at 175 s |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| A `r3pxdrive01` | 2040×1540 | 925 / 130.1 | 5,101 | 33.334 | 8.195 | 25.54 | 320.8 | 39.6 °C |
| B `r3pxdrive02` | 1632×1232 | 938 / 148.0 | 5,100 | 33.334 | 7.182 | 25.03 | 286.9 | 39.0 °C |

At 100–600 m, 28 moving pairs with the same goal, 10 m, 3 m/s and 10° tolerances gave 8.397 → 7.295 Mcycles per display (−13.1%), process CPU 53.04 → 52.04 ms and estimated 87.26 → 86.55 Mcycles. Aligning by Present number gave 29 pairs, all lower for GPU, 8.407 → 7.295–7.297 across the one-frame choices. Within 5% on draws, state requests and constants, 23 pairs remained, 8.417 → 7.319. Only one pair matched CPU and GPU clocks within 5%. The device spent 76.1 → 10.7 GPU-active seconds at 342 MHz and 49.4 → 116.0 at 282 MHz across the full windows.

This clears the exploratory target of one GPU Mcycle per display under natural frequency control. One order, different traffic and no energy counter. Pixel count alone cannot predict joules, latency or long-session temperature. Keep the original size. Check early termination of the lighting shader and avoid unnecessary [High shadow work](#lab-high-cascades). Both drives held 30 FPS with flat DMA underrun counts, complete Presents, clean exit and identical restored files. Verified old Lab, trial and reference 150.

<a id="lab-high-cascades"></a>
## 30 December 2026 · Four High shadow cascades account for 787 of 848 extra draws

Fold8 USB Lab, `r3capture01`, Graphics `8c32c18` on [the repeated descent](#lab-mix-scene), APK `99ea49adbafa60fe873175f6e302064368eb89f1111b1243bda692cdc8e85fd3`. Main IV, High, Clip Capture off, PS12, Turnip, 60 Hz, reserve, absolute sleep, copied slot and IV driving. Two complete captures. **Incomplete series.** Stopped at live SKIN 44.0 °C, status 2, before the third descent. Started at 34.5 °C, about 37 °C at motion. No change to thermal limits.

The camera sampled Presents 15,180 and 25,099. The writer armed the next complete frames 15,182 and 25,101. Poses 1.51 m and 0.14° apart, FOV 45°, weather 0, minute 889, other vehicle slots 37 and 34. Both traces complete, 43,546 and 54,112 events. Draws and per-frame differences of cumulative state, hit and constant counts agree with the profiler on all 28,994 frames. The 15-frame medians around the captures were 3,045 and 3,868 draws.

| Draws | First | Second | Change |
|---|---:|---:|---:|
| Cascades 1 / 2 | 159 / 186 | 210 / 285 | +150 |
| Cascades 3 / 4 | 375 / 809 | 681 / 1,140 | +637 |
| Secondary 1024² / 512² | 49 / 66 | 49 / 66 | 0 |
| Main four targets | 1,096 | 1,066 | −30 |
| HDR pass 28 | 181 | 272 | +91 |
| Other | 99 | 99 | 0 |
| Total | 3,020 | 3,868 | +848 |

Shadow triangles 555,364 → 752,801. The four cleared R32F/INTZ passes are **2048²** on High. The [analyzer](checks/scene_passes.py) previously recognized only 1024². `3bb79fb` accepts four consistent targets of either observed size, rejects mixed sizes and reproduced all 252 archived rows byte for byte. 74 quick checks and 758 of 761 extended checks passed, three private inputs skipped. No game change.

27,130 display intervals over 532 windows, seven above 49.9 ms. Two overlapped readback completion and another followed the first immediately. The worst was 149.69 ms around the second capture. Peak sampled RSS 2,079 MiB, swap 404 MiB. DMA underruns stayed at five. This diagnostic cannot establish ordinary frame timing, thermal endurance or the GPU cost of the new casters. F10 closed cleanly. Verified settings, profile, slots, old Lab, trial and reference 150. Next distinguish caster membership from repeated submission and verify visibility before eliminating any work.

<a id="lab-pool-chunks"></a>
## 30 December 2026 · Keeping secondary command storage in 32 KiB chunks

Two isolated offline Fold8 Lab APKs on [the pool diagnostic](#lab-returned-pool), ordinary DXVK without FoldReuse, PS12, Legacy, High, Clip Capture off, reserve, absolute sleep, 60 Hz, copied IV slot and the same 170 s display and Perfetto collection. Only the packaged Turnip library differed. No system driver change. A is the rebuilt [Banners A8xx](https://github.com/The412Banner/Banners-Turnip/releases/tag/v27.0.0-20261222) control. Its 8,886,160 bytes match the pin apart from the 20-byte GNU build ID. B retains up to 16 read-only chunks per secondary draw or sub-stream on reset. It leaves primary streams alone. Same ABI and 14 embedded SPIR-V modules. Both passed host checks and offline ARM64 exercises with a substitute allocator. Lab only.

* A `r3trace16` revision `8bf077e`, APK SHA-256 `0524d691d401c2bdeb497db9f22603dee0cf07913116a02582b0b011e43fb2b0`, driver `85bb3b31c976`. 809.78 m. 5,100 intervals at 30 FPS, maximum 41.667 ms. No late displays over 49.9 ms. 175 positive GPU increments ≥128 KiB from dxvk-cs, 100 at 32 KiB and 112 at 64 KiB. 42.91 MiB total positive, 192 direct reclaims totaling 25.35 ms, maximum 1.59 ms. Process GPU memory 1,523.34 to 1,547.15 MiB, peak 1,547.21. Steady audio counter 5. Live SKIN 34.9 to 41.3 °C, status 1.
* B `r3trace17` revision `4a6b5a9`, APK SHA-256 `ee4f2dcefec9b50556cefd5b4d209e53c8bec23b5b979f46fb5d17a14ee31c86`, driver `20639d61573d`. 763.01 m. 5,098 intervals at 29.994 FPS, two over 49.9 ms, one replaced buffer. Six positive GPU increments ≥128 KiB from dxvk-cs, 673 at 32 KiB and 19 at 64 KiB. 27.34 MiB total positive, 25 direct reclaims totaling 93.84 ms, maximum 39.21 ms. Process GPU memory 1,544.63 to 1,570.17 MiB, peak 1,570.17. Steady audio counter 6. Live SKIN 35.5 to 41.2 °C, status 1. Both trials had p99 33.333 ms, clean exit, no failed or skipped Presents and intact profiles, settings, old Lab, trial and reference 150.

**What the player saw.** In B, 100.00 ms between displays at +83.17 s. The command thread entered direct reclaim at +11.70 ms and returned after 39.21 ms, 115 µs before a 32 KiB increase. Submit woke at +51.46 ms. Queue 4258 at +52.61 ms fell 27.4 ms after its CPU Present returned and was replaced. Queue 4259 at +58.29 ms, latch +59.01 ms, acquire +97.98 ms, display +100.00 ms. At +96.57 s a 54.17 ms display gap included 22.84 ms of order-4 reclaim and Queue 4660 also arrived after its CPU Present. The next 64 KiB step came 2.57 ms after reclaim, too far for the 1 ms attribution. No stack samples in this pair. Shader-thread reclaim of 37.46 ms later coincided with a normal 33.33 ms display.

**Keep the stock driver.** All display timestamps matched, Perfetto reported zero loss and scheduler frequency coverage was 100%. Rejected aggregate A CPU ticks at 106.34% coverage. Full process scheduler cost 56.42/55.44 ms, GPU estimates 8.374/8.312 Mcycles per display. Strict log-clock matching failed on the older diagnostic builds. As a sensitivity check, keep both late Queues and use the adjacent measured Presents for position. All four choices gave the same 22 moving window pairs between 100 and 600 m within 10 m, 3 m/s, 10° and the same goal. Mean draws 3,158/3,190. Large dxvk-cs increments 63/3, positive volume 15.65/15.95 MiB, reclaim 10.02/80.48 ms. Only six pairs within 5% on CPU and GPU clocks. No thermal or throughput claim. This single order rules out eliminating the stall class by capping chunk size. It cannot establish an increased stall rate. Revisit when a variant can avoid fresh allocation on reused streams without adding a retained tail in every pool.

<a id="lab-separate-train"></a>
## 30 December 2026 · A separate profile for the storage assumption

Fold8 USB Lab, `r3sep01`, Runtime `d93dd0f` on [the integrated baseline](#lab-mix-heat). APK SHA-256 `cae43980990022490d9795dd0cc58019552c1c5e184b74b36e542fda0561aae8`. Main IV, High, Clip Capture off, PS12, Turnip, 60 Hz, reserve, absolute sleep, copied single slot. The opt-in `precise-separate` trial tells [Clang](https://clang.llvm.org/docs/LanguageExtensions.html#builtin-assume-separate-storage) that the CE CPU object and guest memory are distinct allocations. Checked [Main](../runtime/composition/guest_runtime.cpp), [worker dispatch](../runtime/win32/kernel32_shim.c) and the [mapped window](../runtime/core/mem.c). No change to the default lift.

**Training only.** One uninterrupted 190 s drive, 938.91 m. In 5,100 display intervals, 30 FPS, p99 33.333 ms, one 50 ms interval, no replacements or failed Presents. The instrumented binary cost 72.25 ms of process CPU per display. Live SKIN 36.2 °C at startup, peak 42.3 °C and status 2. Underrun count steady at seven in the log. Clean exit, protected installs and copied profile verified. Host matched the LLVM raw profile to this GEN build, 10,084,200 bytes. Compare only the corresponding USE build against the current trained control and recheck off the training route before promotion.

<a id="lab-returned-pool"></a>
## 30 December 2026 · Large allocations on returned command buffers

Fold8 USB Lab, `7ec20df`, APK SHA-256 `ee7e1e943c478e86f7f2abd875b51db0d07d280ae21b1acc1f9039047544909a`. Extended the [earlier attribution](#lab-origin) across wait and reset. Sparse [device address binding reports](https://docs.vulkan.org/refpages/latest/refpages/source/VK_EXT_device_address_binding_report.html) from Turnip, `7e0686a` diagnostics, same offline main IV High, Clip Capture off, PS12, Legacy, reserve, absolute sleep, 60 Hz. FoldDrive with independent fresh processes and copied slot. The 170 s display window uses SurfaceFlinger fences, scheduler, CPU and GPU clocks, GPU memory deltas and direct reclaim. No stack sampling. Match positive dxvk-cs GPU memory steps of exactly 128, 256 or 512 KiB to subsequent bindings on the same thread, same size and within 1 ms. The callback records pool, slot, generation and rendering scope. A completed wait, reset, offer and checkout precede the bind. A previously allocated slot need not have been active in the preceding generation.

* A `r3trace14` ordinary DXVK. 939.78 m. 5,100 intervals at 30 FPS, worst 37.50 ms, none over 49.9 ms. 230 records without loss, 182 in the display window. 180 previously allocated secondary slots including 168 with four color targets. Two outside a tracked secondary. 42 pairs of 128 then 256 KiB in the same slot and epoch. The scope cannot separate individual internal Turnip streams. Of 180, 51 also used the same slot number in the immediately preceding pool generation. dxvk-cs positive increments 45.875 MiB, 125 at 32 KiB and 133 at 64 KiB. GPU process counter 1,522.0 to 1,547.3 MiB, peak 1,547.5 MiB. 306 dxvk-cs direct reclaims totaling 79.24 ms. Longest 23.19 ms within a 33.33 ms display interval. Live SKIN 35.2 to 40.9 °C, status 1.
* B `r3trace15` FoldReuse MRT returned with no fallback. **Rejected for performance comparison**. `not-in-car` after 130.667 s at goal 2, about 553 m traveled, near the [earlier blockage](#lab-desc). Cause unknown. Kept all 5,100 intervals including the stationary tail, worst 33.334 ms. Live SKIN 34.9 to 40.9 °C, status 1. 69 records without loss, 39 in the display window. 38 on existing secondary slots including 22 on the four-target pool, four pairs of 128 then 256 KiB in the same slot and epoch. One outside a tracked secondary. 38 of 42 GPU steps paired within 1 ms. dxvk-cs positive increments 12.164 MiB, 50 at 32 KiB and 42 at 64 KiB. GPU process counter 1,446.2 to 1,518.3 MiB, peak 1,518.3 MiB. 54 dxvk-cs direct reclaims totaling 5.19 ms, maximum 0.236 ms.

Graphics independently confirmed the 182 matches in A. All display timestamps matched, one A Queue outside its Present at frame 1,695. Between the first samples beyond 100 and 500 m, both choices of adjacent Present gave 50 four-target binds in A and 10 in B. Durations 48.77 and 75.47 s. These counts establish that growth persists on **reused** slots under both policies. They do not measure a gain. A binding can reflect an internal allocation. Its record alone cannot identify the cause of a slow display. Both trials closed cleanly. The copied slot, profile, original trial, old Lab and reference 150 were verified.

**Next.** Test the lifetime of storage inside returned secondary buffers with ordinary DXVK. Compare the source-matched stock and a bounded Turnip variant in the isolated app only. Count all dxvk-cs positive bytes, smaller steps too, total and peak memory, reclaim, GPU work and actual display gaps. Dropping the large events by replacing them with many smaller ones alone would fail. Keep the pinned driver as rollback.

<a id="lab-story-call"></a>
## 30 December 2026 · IV reaches the first call on Dillon Street

`r3save34` on Fold8, `2d42eb6` (`5ce0880` on [the combined Lab build](#lab-story-ride)), APK SHA-256 `16f8c3bab17c3a3a4c73c01a7b464d47b0e2a9d268d4f572e1a29e0cbf35fff1`. Same offline IV High settings, Clip Capture off, PS12, Turnip, 60 Hz, reserve, absolute sleep, fresh process and disposable single-slot copy. No manual steering or IVPilot. The [mission sequence](https://www.grandtheftwiki.com/It%27s_Your_Call/Walkthrough) separates the first conversation from the subsequent warning and escape.

* `pick2`. 315.04 m to the east point by 79.933 s, six matching navigation tasks and 323.07 m on foot including the scripted P1 approach. Neutral stick from 85.433 s. One 566 ms script gap with 16 more Presents in the final transition. A fresh observation confirmed control and boarding at 216.699 s, Roman in the passenger seat at 221.933 s. New mission, cab, passenger and destination handles compared with 33. Same ownership checks passed.
* IV's vehicle task took the actual goal at 222.933 s. Initial range 541.04 m. 722.71 m of sampled road travel through arrival. Entered 8 m at 362.933 s. By 367.167 s the original marker was gone and the cab was stationary 2.87 m from its destination. Verified the same living Roman on foot, 1.42 m away. Control was off at exit and returned at 390.467 s.
* Incoming ring at 424.967 s. One mapped A request at 425.533 s, released 100 ms later. The in-game conversation began at 426.733 s. Both participant checks, two lines in order with different speaker IDs and a normal end at 435.533 s. Latest observation `ended` at 436.066 s, 4,093 rows. The game state proves the conversation, with no acoustic or physical pad claim. No outbound warning, escape, second mission completion or autosave yet.

Live SKIN 35.9 to 41.1 °C, status 1. Clean shutdown, identical profile, still one passed mission, restored disposable template and unchanged original trial, old Lab and reference 150. Performance independently confirmed the exit, both lines, 433 consecutive observations with player control after its return, and a maximum 134 ms sample gap during the trip and call. Integrated opt-in Lab probes in `2e96c40` for the standard Lab suffix. 72 portable checks, 756 of 759 extended, three unavailable trace fixtures, native checks and CE handler replay under ASan and UBSan passed on Mac.

<a id="lab-story-ride"></a>
## 30 December 2026 · A real Roman2 taxi ride on the combined build

Fold8 USB Lab, IV High, Clip Capture off, PS12, Turnip, 60 Hz, reserve, absolute sleep, fresh process and one disposable copy of the apartment slot. No IVPilot or physical pad. `r3save33` used `5c74c72` (Benchmarks through `e562736` plus the audio, exit and clock changes), SHA-256 `c455f56681da704291482230a22dfe46bc5f7bbee7d82bcce8bc80a9d680252e`. The [withheld approach](#lab-story-depot) and [failed cinematic transition](#lab-story-gap) are on the earlier build.

* All six short IV navigation tasks matched their targets. Sampled path 307.68 m. Reached the east point at 72.700 s. Automatic P1 for the last approach, then neutral from 78.100 s. Script and mission flag confirmed as the first segment advanced 1,044 ms. No mission script launched by Lab.
* At 205.734 s the single `load-gap` spans 566 ms and 17 Present intervals after two observations of the cut clock at 40,723 ms. The two endpoints and 16 intervening Presents all succeeded with zero draws. Largest interval between starts 34.314 ms. Display content and cadence during the gap are unverified. No position or input inferred. First fresh sample at 206.066 s. Returned control and boarding at 209.366 s. The same mission owned the cab, passenger and destination.
* IV seated the player and Roman by 214.600 s. The stock driving task took the mission waypoint at 215.500 s. After 62 road samples it reached 20.41 m displacement at 6.43 m/s. All motion samples had active control, one Roman2, the mission flag and neutral stick. **Reached `moved`**, 2,080 rows. No arrival or mission completion credit. Check the passenger leaving at the original marker, then the call, subsequent objectives and a fresh load independently.

Live SKIN 36.0 to 40.2 °C, status 1. Normal exit, identical profile, restored template, old Lab, original trial and reference 150 unchanged. Runtime independently verified all 122 observations from boarding through motion, the mission entities and a clean exit. Integrated the opt-in Lab probes in `1afc54f`, sharing the isolated path check with the impact probe. The Lab package suffix on the phone differs from Core. 72 portable checks, 756 of 759 extended, CE handler tests under ASan and UBSan, and native checks on Mac. Supplied the Vulkan headers from the pinned DXVK tree for all eight capability cases. Two private a5 tests lack their trace. Explicitly pointing the remaining test at the archived rate1 directory failed because the separate layer file is missing. No reconstruction used.

<a id="lab-desc"></a>
## 30 December 2026 · Descriptor traffic on the profiled Turnip drive

Fold8 USB Lab, High, Clip Capture off, PS12, reserve, 60 Hz, absolute sleep, fresh processes and copied slot. The [DXVK binding models](https://github.com/doitsujin/dxvk/releases/tag/v2.7) are on the **same APK**, `d93c102` (`7eaa2d8` on `f3511c3`), SHA-256 `f92c8f866c55c05088651238111ed6df230f7dc55a2393700e3c50b7ab317689`. A is Legacy. B requests Descriptor Buffer with a private marker, keeping all DXVK feature checks. Verified each model at device creation. No cache clears. The first B can still compile new variants. Count every DXVK thread, including descriptor and shader workers. [Perfetto clocks](https://perfetto.dev/docs/concepts/clock-sync), scheduler, CPU samples, KGSL and SurfaceFlinger over 170 s. No direct energy reading.

* B `r3trace10`. 939 m, 5,100 intervals, maximum 37.50 ms, none over 49.9 ms. Live SKIN 33.5 to 39.9 °C, status 0. 53.53 ms scheduled process CPU, 90.43 estimated CPU Mcycles and 8.346 GPU Mcycles per display. The split includes 5.639 ms in dxvk-cs, 0.428 in dxvk-descriptor, 0.514 in dxvk-shader-l. 53.64 ms total direct reclaim on dxvk-cs, 19.30 ms maximum.
* A `r3trace11`. **Rejected for performance comparison**. `road-blocked` after 174.583 s near goal 2. Live SKIN 34.1 to 41.3 °C, status 1. Kept the whole capture, 5,098 display intervals, six over 49.9 ms. During the 137.22 ms gap, dxvk-cs spent 86.92 ms in direct reclaim. Submission waited 94.23 ms until that thread woke it. Render then woke from a 58.62 ms wait on submission. Main waited 54.18 ms for Render. These waits overlap. The 108.15 ms gap overlapped a second reclaim lasting 63.99 ms. All 51 samples across the four long reclaim episodes landed in `kgsl_bo_init`. Use FrameTracer for real Acquire times. The third history timestamp matched Queue instead of Acquire in 50 cases. The 104.00 ms case had a ready buffer by +17.85 ms, latch +25.26 and request +27.08. Treat it separately.
* A `r3trace12`. 939.08 m, 5,101 display intervals, maximum 41.667 ms, none over 49.9. Live SKIN 34.1 to 40.7 °C, status 1. Per display 54.559 ms scheduled process CPU, 88.437 estimated CPU Mcycles, 8.180 GPU Mcycles. dxvk-cs 6.375 ms, shader worker 0.040. GPU allocation peak in the window 1,530.9 MiB. 98 direct reclaims on dxvk-cs, 11.66 ms total, 0.252 ms maximum.
* B `r3trace13`. 818.19 m, 5,101 intervals, maximum 33.334 ms, none over 49.9. Live SKIN 34.2 to 41.1 °C, status 1. Per display 54.876 ms scheduled CPU, 86.987 CPU Mcycles, 8.554 GPU Mcycles. dxvk-cs 5.698 ms plus descriptor 0.440 and shader 0.056. GPU allocation peak 1,532.8 MiB. 170 direct reclaims on dxvk-cs, 21.55 ms total, 1.342 ms maximum. All four exits and profile checks passed. Original trial, old Lab and reference 150 unchanged.

**Keep Legacy.** Failed the strict route comparison because the earlier build anchored the start to a log message. On 12 the timestamps span 190,127 ms for 190,131 ms of motion. The integrated [monotonic anchor](../runtime/win32/fold8_drive.h) is for new runs. As a sensitivity check, bracketed the movement samples using the recorded Present index and the following one. Over 100–600 m, same goal, within 10 m, 10° and 3 m/s, all four endpoint combinations matched 24 moving windows of 35 and 36 in 12 and 13. Average draws per Present 3,187 and 3,185. Estimated DXVK CPU Mcycles per display fell from 14.129 to 12.765, total from 92.296 to 90.457, scheduled process CPU rose from 54.862 to 57.774 ms and GPU Mcycles from 8.441 to 8.647. With CPU and GPU frequencies also within 5%, only seven pairs remained. Total CPU 89.668 to 89.395, GPU 8.540 to 8.761 Mcycles. On 12 versus the first B the comparable moving pairs also cost more GPU work in all four alignments. These are exploratory comparisons. No sustained or energy benefit established. Revisit for a descriptor-bound scene or a lower GPU cost. Next follow the large allocations across completed command pool lifetimes.

<a id="lab-story-gap"></a>
## 30 December 2026 · A gap at the third Roman2 transition

`r3street03`, same Fold8, [build, copied checkpoint and settings](#lab-story-depot), `ride2`. 34.9 to 39.5 °C live, status 0. Six matching goals, 309.56 m, east point at 74.700 s. The last nonzero P1 stick sample was at 80.100 s. A second real intro followed. All 1,137 cinema samples had one Roman2, the mission flag and neutral input. The cutscene clock runs **per segment**. At 123.133 s it changed from 36,883 to 123 ms, at 166.101 s from 42,986 to 113 ms. Require a continuous advancing second for the intro, then observe each segment independently.

**Failed** `story-gap` after 1,959 rows. Last row at 207.167 s, frame 7,475, third segment at 40,700 ms. The two previous intervals were 266 and 334 ms. The next interval hit the 500 ms script sampling guard before a row was written. Present progressed from 7,452 to 7,482 in a second and 7,500 recorded zero draws. A script gap does not establish a display freeze. No return of control, boarding or later checkpoint proved. Normal guest exit, identical slot and settings hashes, original trial, old Lab and reference 150 unchanged. Test a bounded handoff during the neutral cinematic only. Keep strict gaps during input and all driving, preserve the gap as evidence, and require the live mission and a fresh player observation afterwards.

<a id="lab-story-depot"></a>
## 30 December 2026 · IV starts Roman2 through the depot trigger

Fold8 USB Lab, IV High, Clip Capture off, PS12, Turnip, 60 Hz, reserve, absolute sleep, fresh processes, copied manual slot, no IVPilot or physical pad. `af5acee` (`ef0507e` on [the second attempt](#lab-story-retry)), APK `21f2e415df1ca38fc6809a8fb40d290ce8ab4b2f493006011e0ecbe38d91a275`. Short steps through two observed points and pavement returned by IV. Query the actual task and target, keep control, distance, gap and time checks. No change to the mission flag or position. 72 portable checks, 754 of 757 extended tests (three skips), native checks and CE handler replay on Mac.

* `r3street01` reached the withheld control. Six requested, accepted and reported goals matched to the logged precision. No retries. 317.82 m sampled path, 253.84 m displacement. Arrival at 78.767 s within 0.24 m of the east point. Stayed there for 3.033 s. 802 samples, maximum gap 133 ms. Control on, stick neutral, no mission, Roman2 or cutscene. The expected `FAIL story-withheld` proves that approaching without entering was insufficient. Live SKIN 34.8 to 39.5 °C, status 0.
* `r3street02` crossed the same six checkpoints. 308.06 m to the east point in 74.133 s, 0.13 m from the target. An automatic camera-relative P1 input approached the trigger from +74.233 to +79.333 s. All 38 intro samples had neutral stick. Mission flag and exactly one Roman2 coexisted over 24 samples. The cutscene clock advanced from 1 to 1,115 ms. 801 rows, largest gap 336 ms. **Real intro, no completion claim.** Live SKIN 35.0 to 39.5 °C, status 0.

Both exits clean, identical profile hashes, user installation and reference 150 unchanged. Test the same live script after the intro. Require the mission cab, Roman as passenger, player driving, then a later mission event. Test gamepad handling and save progression separately.

<a id="lab-story-retry"></a>
## 30 December 2026 · Resuming a partial IV route to Roman

Fold8 USB Lab, `ab69558` (`8c5eec7` + `178e86c` onto [the first walk](#lab-story-walk)), APK `01e3d462355d74582c4d0412852d757bcbaae3ed47693f631484ea44513d8f21`. Same IV High, Clip Capture off, PS12, Turnip, 60 Hz, reserve, absolute sleep, fresh processes, copied manual slot, no IVPilot or physical pad. Adopted the idea of staged checks in [crmntt's second-mission test](https://github.com/crmntt/gta-iv-coop/blob/main/tools/roman2-test.sh#L236). The [IV navigation task](https://wiki.gtaconnected.com/Client/Natives/IV/All) and script state come from the installed game. The check never writes mission state. Up to four navigation renewals after a net gain of 12 m toward the same checkpoint and a 6 s lull. The 12 s stuck limit and total timeout remain in force. Host checks passed including 72 portable checks, 754 of 757 extended tests (three skips), native checks and real CE handlers in a simulated approach with three renewals.

`r3ride01`, **failed control**. A different path reached (883.207, −405.305, 16.833) after 134.06 m, net 94.99 m from the same home. The game reported task status 1 at 41.634 s. Reissuing the same target after a 92.82 m gain did not move the character. 160.79 m still to go. 460 rows through 47.533 s, maximum gap 175 ms. Control stayed on, Roman2, mission and cutscene indicators off. The guard ended the test with `story-stuck`. No credit for withholding the trigger. Did not start the positive arms. Prefer a different approach to the garage over extending the timeout.

Live SKIN 30.8 to 36.0 °C, status 0. Clean guest exit, identical profile, protected installations and reference 150 unchanged. In a separate review of [the cold load](#lab-replay-save), matching three substrings could accept a negated success message. Rechecked the actual image with the entire IV prompt on one frame. It passed, nine incomplete or negative controls failed. The new slot still held one completed mission.

<a id="lab-early-exit"></a>
## 30 December 2026 · Bound a stuck exit during the CE startup sequence

Fold8 USB Lab, IV High, Clip Capture off, PS12, Turnip, 60 Hz, reserve, absolute sleep, fresh processes, copied slot. Neither IVPilot nor an external pad present. Repeated the early exit from [the replay trial](#lab-replay-save) with F10 about 1.2 s after Present 60. Same 11 s app-scoped scheduler and stack trace. Both handled WM_CLOSE within 1 ms of its request. Both exceeded the 3 s limit and both correctly **failed** clean shutdown validation.

* `r3exit01` (`f3511c3`, APK `aa1a9ee529844d93128dccfa43c97ad55a7634a92b9084ecc4422ff8881288e7`). Render stopped. More than five seconds after the last worker and render exits in the trace, Main was still repeating `nanosleep ← k32_Sleep ← L_00F2D550`. Frame 185 held until the guard stopped Lab. No guest return. Live SKIN 29.3 to 30.0 °C.
* `r3exit02` (`81bae83`, APK `6d88d35db6c7e05394f8398c12154f4bfa51bbd95d2030cff353ceb1cdefabe2`). Return to the existing guest entry only on the CE Main splash retry at `00F2D602` with shutdown already requested. Guest returned 1 ms after the supervisor timeout, teardown complete another 212 ms later. `forced=1`, no slow workers, surface or section failure. Live SKIN 29.5 to 30.4 °C. This prevents a second indefinite wait after the worker is gone. It does not shorten normal startup, avoid the timeout or explain the separate pre-menu stall in `r3save31`.
* `r3exit03`, same APK as 02, ordinary startup, loaded the apartment, no deep trace. F10 to STOP_COMPLETE 778 ms. Clean exit, guest code 0, forced=0. Live SKIN 29.5 to 31.9 °C.

Performance independently counted 4,623 Main sleeps after worker 2009 exited in 01 and one in 02. Status 0 in all three trials. Unchanged slot sets, profile hashes, protected packages and reference 150. The integrated source `5d0e6ff` passed 72 portable checks, 754 of 757 extended tests (three skips), worker shutdown including a wrong return address, and native session and resource controls. Keep the existing timeout and clean-exit checks. If startup still blocks, capture Main and the two successive audio writers from the first second.

<a id="lab-replay-save"></a>
## 30 December 2026 · IV save and cold-load replay on the profiled build

Fold8 USB Lab, [integrated build](#lab-mix-heat) `f3511c3`, APK `aa1a9ee529844d93128dccfa43c97ad55a7634a92b9084ecc4422ff8881288e7`, High, Turnip, 60 Hz, PS12, absolute sleep, reserve, Clip Capture off. Isolated offline app-only instrumentation, no physical pad. Each run used a separate profile with one copied save. Reloaded the template after each exit. Replayed Android events through the app and inspected only its own surface. Independent checks of a physical controller and player feel remain open.

* `r3save22` requested a [surface copy](https://developer.android.com/reference/android/view/PixelCopy#ERROR_SOURCE_NO_DATA) before the first Present. IVPilot reported IOException, so the test requested an early exit. Main dispatched WM_CLOSE within 1 ms, then the 3 s shutdown timeout fired. All 174 Presents succeeded before rendering stopped. The process did not finish during the 13 s exit watch. The guard stopped only this Lab process. Live SKIN 35.8 °C, status 0. No load or save. Kept the failed exit for reproduction without instrumentation.
* `r3save23` waited for Present 60. The two recorded menu presses led to the successful load message, apartment and $25. Short movement did not produce the save prompt. The controller withheld confirmation. `r3save24` was refused before launch on the idle check. `r3save25` replayed two longer holds (2,380 and 920 ms). IV showed the save prompt. The controller sent Y and observed the animation. No slot was selected. Live SKIN at startup 33.7 and 32.7 °C in the two launches, status 0, clean exits.
* `r3save26` reached the slot list from 32.4 °C. Its wording differed from the provisional matcher. Withheld A. The active copy changed ProfileSettings and its backup, with the original manual slot unchanged. Restored the separate template. The host now checks IV's actual wording, all 11 empty rows, first-row highlight and the occupied last row, plus the slot manifest before selecting. Both real frames passed. An absent row, conflicting overwrite label, duplicate slot number and unrelated frames failed.
* `r3save27` missed the prompt. After the same first movement the camera could be facing either the door or the bed. The next replay used the current view to choose at most one short correction. `r3save28` reached the first empty slot and stopped at a question whose text differed from the provisional confirmation check. The replacement accepts the exact first-slot question, rejects the other slot and overwrite text, and rechecks the template and current slot list immediately before the final press. Live SKIN at startup 32.0 and 31.9 °C, status 0. No new save in either trial.
* `r3save29` missed the prompt at a pose close to the bed. The next control waited for a settled picture before any small correction. `r3save30` recognized the prompt after the first hold, selected the first empty slot and confirmed the exact question. Fresh `SGTA400`, 1,982,878 bytes, one mission, distinct from `SGTA411`. The new file matched its recorded hash after exit and the source retained its original hash. Live SKIN at startup 31.7/31.6 °C, peaks 33.7/34.3 °C. Both status 0, clean exits.
* `r3save31` started with only the new slot present. **Stuck before the menu** on the legal screen. No controller key was sent. The first DMA report showed 156 underruns, final count 12,738. Only three textures by Present 60 versus four on the successful control. 4,475 successful Presents despite no gameplay. WM_CLOSE was requested, with no dispatch line. The guest returned 6 ms after the supervisor timeout, followed by teardown with forced=1. The source and copied slot stayed byte-identical and the template was restored. Live SKIN at startup 31.6 °C, peak 31.9 °C, status 0. No load credit.
* `r3save32` used the **same four input hashes** as `r3save31` and a new process. Added a 34.49 s startup Perfetto trace and started the observer earlier. Seven initial DMA underruns and four textures by Present 60. The game confirmed a successful load. Verified the apartment and $25 independently and replayed the two menu choices and the first 1,250 ms movement from `r3m21`. The character opened the door. Clean exit, unchanged sole slot, 1,384 successful Presents, live SKIN 30.3 to 32.5 °C, status 0. The profile alone is insufficient to reproduce the stall. Capture the blocked Main and producer waits on a recurrence.

Verified the protected installations and settings, including reference 150. Removed the signed test instrumentation and checked its absence. The replay verifies Android input handling. No timing inference about a physical controller.

<a id="lab-story-walk"></a>
## 30 December 2026 · IV walked out of the apartment and stopped on the way to Roman

Fold8 USB Lab, `r3story01`, `0b03c09` (Benchmarks `06ba6dd` on [the integrated build](#lab-mix-heat)), APK `0209d8bd241b419f5713f243ae4d3da134a22b610fa93635011125234fbfbb09`, High, Turnip, 60 Hz, PS12, absolute sleep, reserve, Clip Capture off. Cold load of the copied manual IV slot. No controller, IVPilot, position edits or quest-state edits. The host checks including CE handlers and the simulated approach passed.

The `near2` control asked IV for one walking task toward the depot. Left the apartment with the stick neutral and moved about 102 m along the sampled path, net displacement 58.6 m. Stationary at (863.55, −449.07, 14.24) from 28.73 s. The progress guard ended the trial at 40.03 s (`story-stuck`). 389 walk samples, gaps at most 133 ms. Control stayed on, mission, Roman2 and cutscene indicators stayed off. **Failed approach.** A withheld entry counts only at the destination. Did not run the positive arm. Check the task status at the end of partial paths and bound reissue by observed progress.

Live SKIN 36.3 to 39.8 °C, status 0. Clean guest exit, identical profile and settings, protected packages and reference 150 unchanged.

<a id="lab-mix-scene"></a>
## 30 December 2026 · Three passes through the same descent with scene observations

Fold8 USB Lab, `r3scene01`, `17ceb0a`, APK `416823d0fcae90fb3501e5a7ac9fcfe4fe20517ab47ced8ce7ce2dece7d8af6f`. Same IV High, Clip Capture off, PS12, Turnip, 60 Hz, reserve, absolute sleep and copied slot as the [earlier drive](#lab-mix-heat). Added sparse camera, weather and occupancy observations and FoldTrace frame counters on `lap21`. No Perfetto. The signal never held for the requested 3.2 s, so no frame capture was requested. The 33,892 per-frame draw counts agree with the profiler including startup.

* Planned diagnostic stop at 628 consecutive 1.7 s windows. 32,029 display intervals in 1,067.63 s, 30.000 FPS, p99 33.333 ms. Five over 49.9 ms, maximum 58.313 ms. No failed or skipped Presents. Audio counter stayed at six. Process 55.56 CPU ms per display, GPU 77.02% active, estimated 8.50 Mcycles per display. Live SKIN 31.6 °C at startup, peak 43.8 °C. Status 1 and 2 at +256 and +656 s from driving. Different initial temperature and CPU ceilings from `r3lap01`. This was a shorter diagnostic than the 21 min test. No thermal pass or efficiency claim.
* The three ends of goal 6 match at six camera samples each within 0.68 m and 0.12° of the first, with weather 0, minute 889 and FOV 45°. Other occupied vehicle slots 38–41, 31–33 and 37–40. Corresponding 17 s windows each had 510 displays, maximum 33.334 ms. GPU 8.17/8.36/9.07 Mcycles per display. Median draws over the 510 frames ending at the last camera samples 2,751/2,954/3,043. No repeat of the earlier large first-descent stall.
* At goal 4 near +506 and +783 s, camera positions 0.41 m apart with angles within 0.08°, median draws over 15 frames 4,228 and 5,620, other occupied vehicle slots 42 and 40. GPU estimates reached 13.41 Mcycles per display in the third turn. A global vehicle count cannot establish visibility or pass cost. Compare frame contents at matched camera positions without waiting for a long red light.

Both drives reached CPU0–5 limits of 1,785.6 and 1,555.2 MHz at live SKIN 40.2 and 42.1 °C. That happened at +88.3 and +526.9 s in `r3lap01`, +273.6 and +695.2 s in `r3scene01`, relative to driving. Compare initial conditions at the game launch **and** the first motion. Across 17 moving windows matched by Performance within 5% on draws, state calls and constants, CPU time rose from 52.03 to 55.45 ms per display at the lower ceiling. Render accounted for 0.71 ms of the 3.42 ms difference. Clock limits are distinct from measured frequency or energy.

Clean exit. Checked for owner activity and verified the protected profile, High settings, old Lab, original trial and reference 150. The private preflight now distinguishes an empty cached reference container left by a package event from a live session. It checks the package identity, sole process and stable empty state twice without waking or closing the reference.

<a id="lab-campaign-control"></a>
## 30 December 2026 · Use game state to drive campaign checks

Fold8 USB Lab, same [integrated build](#lab-mix-heat) `f3511c3`, APK `aa1a9ee529844d93128dccfa43c97ad55a7634a92b9084ecc4422ff8881288e7`, High, Turnip, 60 Hz, PS12, absolute sleep, reserve, Clip Capture off. Main IV, isolated signed app-only gamepad, no physical pad, copied manual slot only.

* `r3m20` stopped before play when the host stopped advancing during console input. No command reached the game. Last retained live SKIN 32.0 °C, status 0. First recovery attempt rejected for recent activity. Verified the four profile entries and settings and cleared only trial signals and output when idle. Gave the controller sole ownership of the terminal and verified its child sees EOF.
* `r3m21` reached the load confirmation, apartment and $25. Walked out into traffic and climbed a wall. The test stopped before mission entry. 54 movement sequences, 159.790 s of requested input. Median gap from the scheduled end of a sequence to the next dispatch 4.474 s (53 gaps, range 3.750–8.944). This measures host interaction, not gamepad latency. Live SKIN at startup 30.5 °C, peak 40.7 °C, status 1. Clean game exit, same slots, settings and protected installs. Removed only the test instrumentation after checking its identity, verified absence and rechecked the original trial, old Lab and reference 150.
* Keep remote manual input for a short response check. Use stock tasks and the real mission script in Lab, starting with a confirmed mission transition and a negative control. Verify genuine progress through a fresh process and an isolated copy. No mission pass, save creation, physical-controller or performance credit here.

<a id="lab-mix-impact"></a>
## 30 December 2026 · One collision repeats against a stationary control

Fold8 USB Lab, same signed `r3mix` APK and settings as [the long drive](#lab-mix-heat) (`f3511c3`, SHA-256 `aa1a9ee529844d93128dccfa43c97ad55a7634a92b9084ecc4422ff8881288e7`). Main IV High, Clip Capture off, Turnip, 60 Hz, PS12, reserve and absolute sleep. Fresh process and copied slot for each run. No physical gamepad or Perfetto. The [Lab collision cue](checks/lab_impact.md) used two empty Sultans, a stationary player, matching camera, weather 0 and 14:49 game time. 450 polls over 15 s per run.

* `r3imp01` (still) had zero contacts or damage. `r3imp02` and `r3imp03` (crash, same build twice) each had one contact poll at 262 and 261 game ms after the cue, centers 4.45 m apart. Combined approach 20.94 and 20.96 m/s, loss at contact 20.70 and 20.74 m/s. Both cars were already below 0.5 m/s at that poll and each lost 64 health in both launches. Vehicle counts including the pair were 9, 9 and 8. Both checker invocations passed.
* Each 17 s metered window had 510 display intervals, maximum 33.333 ms, no failed or skipped Presents. GPU active 77.34/77.32/77.40%, estimated Mcycles per display 7.904/7.899/7.879. No rise in audio counters. Live SKIN at startup 35.9/35.2/34.7 °C, peak 38.1/37.9/37.9 °C, status 0. Clean exits, cleared signals, verified profiles, settings, original trial, old Lab and reference 150.
* Accepted the repeatable single hit in `4ccf48a`. Host checks passed including 72 portable checks, 754 of 757 extended tests (three skips), native checks and the impact checker with the missing-contact negative. No inference about sustained physics cost or visible damage. Next check a mission with a real chase outside training.

<a id="lab-mix-cpu"></a>
## 29 December 2026 · Where the profiled ARM64 build still spends CPU time

[Integrated build and settings](#lab-mix-heat) on Fold8, `r3trace09`, separate 190 s drive from the copied slot. Short route, 1,133 m. Started at live SKIN 33.7 °C, peak 40.1 °C, status 1. On the contiguous 170 s sample all 5,100 display intervals were at most 33.334 ms. No missed or skipped Presents. Audio stayed at six. Clean exit, trial settings, copied slot and protected installations unchanged.

Perfetto with 251 Hz process CPU sampling, scheduler, clock limits and FrameTracer. Reported loss zero, clock spread 52 ns. Process ticks 51.44 ms per display, scheduler 52.69 ms, estimated 86.19 Mcycles. Device GPU active 76.46%, 8.01 Mcycles per display. Of 135 direct reclaims on dxvk-cs the longest took 1.26 ms, total 23.91 ms. This route did not exercise the long [first descent](#lab-mix-heat).

In 66,832 CPU samples, 62,597 had no reported unwind error. Inclusive counts overlap. `01225A00` 2,662 (3.98%), `0123F600` 2,034 (3.04%) and `0123DB80` 844 (1.26%) all came from worker 2009. Geometry `01153270` 1,111 (1.66%), sector traversal `01477990` 961 (1.44%), grid `0146BA40` 323 (0.48%), ADPCM `01227440` 62 (0.09%). Defer the grid and ADPCM on this evidence. Look across the sound update and command submission paths. Test code placement separately on the same trained archive. No isolated PGO effect or thermal pass from this run.

<a id="lab-resume-dma"></a>
## 29 December 2026 · Resume in fullscreen while the audio output starts

[Previous gap](#lab-launcher-pause) reproduced with the [combined build](#lab-mix-heat). A is `f3511c3`, B is `74f102d` (`2a78555525f6b6f8604bd7f302e58e250e430390162b7a05ebf96b4f497b94b5`). Only the game library changed inside the signed payload. Same apartment, IV High, Clip Capture off, Turnip, 60 Hz, PS12, reserve and absolute sleep on the Fold8. BACK to the launcher menu, BACK again to resume. Measured 10.2/30.6/10.2 s, plus 3.55 s of Perfetto around resume.

| Order | SKIN at startup °C | Audio start returned ms | Fullscreen latch ms | First matching display ms | Longest display gap ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| 03 A | 36.0 | 132 | 148.52 | 168.98 | 95.83 |
| 04 B | 35.4 | 152 | 19.30 | 54.88 | 33.33 |
| 05 B | 34.8 | 133 | 18.48 | 52.05 | 33.33 |
| 06 A | 34.1 | 132 | 149.71 | 169.60 | 95.83 |

All offsets start at native resume. Match the SurfaceView position transaction to root frame 25 and the identical game Latch. Confirm that game's present fence in SurfaceFlinger history. No clock drift or trace loss. The first two A displays predate the change of geometry. The gap column includes every distinct valid display in the first two seconds. Input travel and acoustic onset remain unknown.

Until now opening the audio output held the DirectSound lock on the UI thread. The existing DMA worker now restarts the output while sources wait, keeping queued samples on cancellation. Active streams and other playing sources keep the synchronous path. A loopback cancellation moved the muted source by 192 samples in the first attempt. The corrected test keeps its position during start, cancellation and another resume. No new thread or silent playback in the paused menu.

Zero game layer updates in each 30.6 s menu. 76–78 process CPU ms/s, 0.01–0.02% GPU activity. Worker 2009 accounted for 218–226 of 247–252 thread ticks there. Underrun counters stayed at 7/1/1/1. No failed or skipped Presents. All four exits, copied profiles, controls and protected installations checked. Integrated `24e95c9` in `192c04c` after 72 portable checks, 751/754 Mac checks, native tests and sanitizer runs. Three private traces unavailable. Test dialogue, a quick second pause and surface recreation separately.

<a id="lab-mix-heat"></a>
## 29 December 2026 · The integrated build reached the thermal stop after three descents

[USB Lab](#lab-guard) on Fold8, `r3lap01`, `f3511c3`, APK `aa1a9ee529844d93128dccfa43c97ad55a7634a92b9084ecc4422ff8881288e7`. IV High, Clip Capture off, Turnip, 60 Hz, PS12, reserve and absolute sleep. [Ordered arithmetic](#lab-ordered), the new [training run](#lab-chain-training), drained audio and the launcher pause fix together. No Perfetto. The copied slot and `lap21` reached goal 6 three times, returning to goal 2 each time. Recorded 6,663 m through 1,027.33 s, still moving toward goal 4. **Failed the sustained test.** The thermal guard stopped the app before the planned 1,260 s. Last retained SKIN 44.9 °C and status 2. The failing sample itself was not written.

* 601 consecutive windows of 1.7 s, 30,644 display intervals. 29.993 FPS, p99 33.333 ms, 14 over 49.9 ms, eight over 66.5 ms, worst 145.54 ms. Eleven of the 14 fell in windows 122–192 on the first approach, the last in window 265. No more in the remaining 336 windows. Retain the gaps in the result. The end of the run had less clock headroom and no comparable burst of misses.
* Live SKIN at startup 35.0 °C. Status 1 at 40.0 °C about 77 s after driving started, status 2 at 42.0 °C after 510 s. CPU policy ceilings started at 2,227.2 MHz, reached 1,785.6/1,747.2 MHz at 88 s and 1,555.2/1,497.6 MHz at 527 s. Process CPU 56.71 ms per display through window 600. Device GPU 77.04% active, 8.56 estimated Mcycles per display. These are work counters on USB. Peak sampled RSS 2,087 MiB, last 2,067 MiB. Audio counter stayed at seven.
* The profiler ended without a footer. No failed or skipped Presents in the available rows. The route checker rejected the incomplete recording. After cooling, the first recovery request was too early for the idle check. The next one verified the four trial profile files, High settings, old Lab, original trial and reference 150. Retrieved both partial CSVs and removed only the test signals and outputs. No clean exit credit.

Use the same route to localize first-visit stalls separately from thermal drift. Keep matched motion and starting temperature for the next comparison. A single stopped run cannot measure the effect of profile use.

<a id="lab-launcher-pause"></a>
## 29 December 2026 · Stop rendering behind the launcher's pause menu

[USB Lab](#lab-guard), Fold8, apartment from the same copied slot, IV High, Clip Capture off, PS12, reserve, absolute sleep, Turnip, 60 Hz. A is `83b0530` (`6292a40b6897cc75b2b6dc5e3e07ea8ab8a4488cfd89241da035015c38a318ac`), B is `02ebb4c` (`5efdb5a1aa3096f6f2c4da812db36015afc677f988f89ec912cbf2e112a4e017`). Only classes.dex differed in the signed payload. Use BACK from gameplay and again from the menu. Wait 2.5 s after each transition. Sample the game layer and KGSL for 10.2, 30.6 and 10.2 s, bracket each phase with process ticks. No scheduler trace.

| Build and phase | Layer updates | Process CPU ms/s | Device GPU active % | GPU Mcycles/s |
| --- | ---: | ---: | ---: | ---: |
| A play | 307 | 906.54 | 70.96 | 192.59 |
| A menu | 918 | 905.94 | 71.66 | 193.20 |
| A return | 306 | 951.40 | 71.81 | 189.72 |
| B play | 307 | 894.91 | 71.26 | 192.76 |
| B menu | 0 | 126.26 | 0.01 | 0.03 |
| B return | 305 | 907.30 | 70.77 | 192.87 |

A never requested a native pause. B requested exactly one pause and one resume. One Present entered 24.7 ms after pause and blocked for 35.54 s. In the settled menu B used 86% less process CPU time per second. SKIN rose during A's menu and fell during B's. Live start → peak was 36.6 → 40.5 °C (status 1) and 36.5 → 39.1 °C (0). This fixes the hidden render loop. It does not establish zero simulation time, watts or the effect during play.

**Return hitch.** On B two Presents began 7.3 and 17.6 ms after resume. The next started at 146.7 ms. Two distinct displays 75.5 and 179.7 ms after resume were 104.2 ms apart. Exclude the duplicate first timestamp with a zero ready time. Keep this gap outside the steady phase table and inspect it on the combined build. Audio counters stayed at six and seven respectively. Both exits clean, copied slots, settings and protected installs unchanged. Check physical controller return and recreation separately.

[Integrated](../RECOMP-PLAN.md#play) the lifecycle repair from `3952ad2` after 72 portable checks, 750/753 Mac checks and the native suite. Three private traces unavailable. A separate read of the [PowerStats HAL](https://android.googlesource.com/platform/hardware/google/pixel/+/refs/tags/android-mainline-12.0.0_r3%5E1..refs/tags/android-mainline-12.0.0_r3/#11685) outside the runs returned no readable, labeled CPU, GPU or memory meter lines in the reference format. This leaves total energy unknown over USB.

<a id="lab-chain-training"></a>
## 29 December 2026 · Training the integrated IV candidate

Fold8 [USB Lab](#lab-guard), `c04c767`, APK SHA-256 `3a5640d3098d6290c6d2f9ee2e79fe3c9d7eae7e04ace28bfe393f773268a1ef`, ordered transfers and precise-chain. High textures, Clip Capture off, PS12, reserve, absolute sleep, Turnip, 60 Hz. Standard 190 s drive from the copied slot, light collection without Perfetto. The instrumented binary drove 1,147 m, 150 s in motion, through goal 4. Over 5–175 s, 5,100 display intervals, one over 49.9 ms at 58.33 ms. Live SKIN 34.6 → 41.9 °C, max status 1. Audio underruns stayed at six. Clean exit with one 10,084,928 byte LLVM profile. The ELF build ID matched. Copied profile, settings, other packages and reference 150 unchanged. Use this route to exclude trained sections. Do not rank the instrumented build.

**Pair for [sustained trials](../RECOMP-PLAN.md#sustained).** In `f3511c3` keep the same generated ARM64 inputs. Add the refill repair, launcher pause, `lap21` and the optional parked collision. The unprofiled APK `98e6e6689aa8a21882b157b965c6de6746a0499ec7735f8c055ba46239f08707` matches the previous plain lift and the pause build's Android classes. An initial host run caught a fixture in the wrong Lab namespace. Corrected both sides, then verified the CE calls, stationary control, miss and impact on the host. 72 portable checks, 753/756 Mac checks and native checks passed, three private traces unavailable.

Keep [the descent comparison](#lab-lap-use). For the whole combination, prioritize late-session display and thermal margin under the same load. Compare when each CPU policy first loses clock headroom and the last five minutes of SKIN separately. Keep the 45 °C and status 3 stops throughout. On USB, report work counters and observed temperatures. A change in the battery charging current cannot establish joules per display.

<a id="lab-nav-signal"></a>
## 29 December 2026 · A wake inside the IV navigation search

[Lab 3](#lab-guard) build `cf8aa83`, APK SHA-256 `21fb3e5d9cc4974f0135376b76fe51b2f78632f4bff08280b042488101e13a2c`. Same IV High route as [the split trial](#lab-split), Clip Capture off, PS12, reserve, absolute sleep, Turnip, 60 Hz. `da295dc` compares counting only (A) with `fold-nav` (B) on one binary. The worker must hold IV’s navigation section and reach the verified 10 ms sleep from `0174D6A0`. Wake it only while Main needs that section. Keep cancellation, the job queue and the ordinary Win32 waits. Perfetto takes user stacks at blocking switches of Main and worker 2017, scoped to this process. Exclude interrupt wakes even when the interrupted thread belongs to IV.

| Run | Route m | Intervals | >49.9 / max ms | Main collisions / eligible delays / shortened | SKIN start → peak °C / status |
| --- | ---: | ---: | ---: | ---: | ---: |
| 05c A | 930 | 5,100 | 0 / 33.33 | 0 / 83 / 0 | 34.8 → 42.2 / 2 |
| 06 B | 825 | 5,100 | 1 / 54.17 | 2 / 91 / 2 | 36.1 → 42.4 / 2 |
| 07 B | 818 | 5,100 | 1 / 58.31 | 1 / 64 / 1 | 36.4 → 42.5 / 2 |
| 08 A | 940 | 5,099 | 1 / 91.67 | 0 / 54 / 0 | 36.6 → 42.5 / 2 |

**One confirmed load.** Counts cover each process, including startup and exit. On 06 at +51.0925 s of display history Main woke worker 2017 after 5.223 ms in the search delay. 39 µs later Main slept for 65 µs and 2017 woke it. Main waited another 311 µs to run. In the exact library (`d1c43827`), relative PC `0x13599b4` calls the first lock from `015B3E60`, at `02048FA4`. The second call is at `0x13599f0`. Nearby displays were 33.33 ms. The nearest poll was at goal 1. The [166 ms stall](#lab-split) was near goal 2. That earlier trace has no switch stacks. The only 54.17 ms gap on 06 instead overlapped 34.29 ms of dxvk-cs direct reclaim, followed within 0.50 ms by a +256 KiB change.

**Keep the stock wake in the combination.** On 07 the one visible 274 µs sleep of Main ending in a wake by 2017 came from WaitForSingleObject. The process count alone cannot identify a contested acquisition in the comparison window. The gaps on 07 and 08 overlapped dxvk-cs direct reclaim of 33.70 and 37.39 ms (orders 5 and 4). GPU memory grew by 128 KiB within 1.0 and 0.17 ms respectively. Only 08 replaced a frame. No trace loss. Audio starvation counters started at 6, 1, 5 and 5 and stayed flat during motion. The worker did shorten real delays, but the routes diverged and none of these drives reproduced the long lock stall. Revisit on recurrence with a stack. AI behavior and a whole-session benefit remain unproven.

**Interference.** In [the split series](#lab-split), periods between the first and last scheduled slice of short-lived dumpsys and cmd processes covered 10.6–11.3% of the inner 169 s. They overlapped 34.8–37.4% of Render runnable delay in waits of at least 0.5 ms, including preemption. Shifting every period by 1–14 display intervals either way gave medians of 9.4–10.2%. This association alone does not establish cause. Keep every safety check. A single combined regular expression cost 169.9 ms of grep CPU per second on 05c. Literal filters reduced it to 12.0 on 06. Both used about 150 ms/s of tracing CPU. Do not rank energy or heat from these diagnostic runs.

**Exclusions.** 05 stopped before collection when the host could not confirm the thread name. Verify identity inside the trace. 05a failed the temperature gate before launch. 05b stopped on pointer activity before driving, without a clean exit. After 90 s idle all four profile entries matched. Removed only known signals and preserved the recording. The four measured launches exited cleanly. The original profiles, earlier Lab and reference 150 were unchanged.

<a id="lab-split"></a>
## 29 December 2026 · Does splitting command buffers save frame time?

Isolated [Lab 3](#lab-guard) build `4efefb5`, APK SHA-256 `9481408af61ed90efdbd63ff05451e599b109ad89777f768812d61a2a1c6860f`, DXVK `d88e73cd2bc32f4c`. Same High route and settings as [the USB control](#lab-usb-aa). Turnip, 60 Hz, PS12, reserve, absolute sleep, Clip Capture off. A uses the usual DXVK secondary commands. B starts another secondary at eligible 112-draw boundaries within one MRT rendering. Confirmed the selected path in each process. Perfetto scheduling, GPU memory, direct reclaim and SurfaceFlinger stages cover each 170 s sample. CPU uses scheduled time times the current CPU frequency. KGSL gives device-wide active GPU cycles. Both are estimates per displayed interval. A positive change of GPU memory contributes to turnover. It gives no peak or allocation-site attribution.

| Run | Distance m | Display intervals | >49.9 / max ms | CPU / GPU Mcycles | Steps ≥128 KiB / all positive MiB | dxvk-cs direct reclaim count / total / max ms | Peak SKIN °C / status |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 01 A | 940 | 5,100 | 1 / 50.00 | 108.12 / 8.16 | 190 / 45.62 | 456 / 88.14 / 2.29 | 42.0 / 2 |
| 02 B | 939 | 5,101 | 1 / 58.31 | 109.07 / 8.16 | 44 / 27.08 | 226 / 125.36 / 17.35 | 42.1 / 2 |
| 03 B | 1,142 | 5,100 | 2 / 166.30 | 108.22 / 8.11 | 55 / 28.82 | 235 / 130.36 / 16.81 | 42.3 / 2 |
| 04a A | 927 | 5,100 | 0 / 37.50 | 112.63 / 8.36 | 187 / 43.76 | 236 / 47.84 / 18.55 | 41.7 / 1 |

**Keep splitting out of the default.** Compare A to B in both orders. Of 56 and 53 moving windows on 01/02, 47 matched by goal, position within 10 m, speed within 3 m/s and course within 10°. Across 2,397 and 2,398 intervals both had zero long displays. Large steps fell from 138 to 41 but total direct reclaim across all IV threads rose from 56.84 to 104.32 ms. On 04a/03 only 32 of 59 and 66 windows matched, 91 to 26 large steps and 35.78 to 93.20 ms. Between 100 and 600 m, 26 of 30 and 29 windows matched on motion and within 5% on mean CPU and active GPU clocks in the first pair. CPU 109.16 to 109.09 Mcycles, GPU 8.44 to 8.40, reclaim 31.93 to 100.90 ms. Only 6 of 28 and 32 passed in reverse. No consistent evidence of smoother play or energy savings. Check reuse of finished command pools without splitting.

**Separate stall.** On 03 at +112.73 s, the gap before Present 5,212 was 157.07 ms. Render used 12.34 ms CPU and spent 122.88 ms asleep until Main woke it. Main slept 50.05, 10.55, 39.31 and 32.47 ms. Worker 2017 woke it on the second and fourth occasions and slept ten times for about 10 ms in this episode. No direct reclaim there. Test [the targeted wake](#lab-nav-stalls) with both switch stacks. The other three traces each had less than 1 ms total Main sleep ending in a wake by 2017.

**Validity.** No replacements or trace data loss in the four drives. Starting live SKIN 36.4, 36.2, 36.6 and 35.9 °C. Excluded 04 before motion. IV consumed the start signal before the host verified it. The first loaded row survived. Now verify its bytes before atomic rename. All five guest exits clean, copied slot and protected installs unchanged. Lab host checks passed with the three private trace skips.

<a id="lab-usb-aa"></a>
## 29 December 2026 · Matched build, different kinds of pause

Fold8, [USB Lab control](#lab-guard) `83b0530`, APK `6292a40b6897`, High, Clip Capture off, PS12, reserve and absolute sleep confirmed, Turnip, 60 Hz. After 90 s of idle the aborted first launch still had the copied slot intact. Removed only its signals and preserved the partial trace. Two fresh processes drove the ordinary route. Each reached goal 4. Each display window covers 5–175 s. The CPU column divides process user and system ticks by actual display intervals, over all cores. The largest offset between process and system readings was 75 ms.

| Run | Distance / moving time | Intervals / FPS | >49.9 / >66.5 ms | Worst ms | Replaced | CPU ms per interval | KGSL Mcycles per interval | Peak SKIN / status |
|---|---|---|---|---|---|---|---|---|
| r3road02 | 1,146 m / 158.3 s | 5,098 / 29.988 | 4 / 1 | 141.37 | 2 | 65.47 | 8.08 | 41.1 °C / 1 |
| r3road03 | 1,130 m / 155.1 s | 5,099 / 29.995 | 3 / 3 | 166.30 | 1 | 66.04 | 8.12 | 41.9 °C / 1 |

Both p99s were 33.33 ms. The full-window CPU difference was 0.88%. KGSL includes other system work. No power inference. The first run recorded the higher of cached and live SKIN, initially 37.2 °C. The second started at 36.5 °C live, 37.8 °C cached. No matched thermal comparison.

* In r3road02 all four gaps occurred between 52.15 and 54.36 s of collection. The 141.37 ms gap overlapped 119.71 ms between Present starts #3546–3547, with 96.11 ms of Render CPU. Only 20.86 ms elapsed in the first backend call.
* In r3road03, intervals #3943–3944 and #4507–4508 instead took 179.89 and 123.18 ms with 14.57 and 13.27 ms of Render CPU. Their first backend calls lasted 20.96 and 21.76 ms. Check scheduler wakeups, graphics memory and allocation stalls on the same timeline before assigning a cause.
* Clean exits, complete profiler records, no failed or skipped Presents. Audio counts stayed at 6 and 7. IV created its settings, backup and control map in the fresh test profile on the first successful load. All prior entries, copied slot and High settings matched. The next launch kept all four profile files unchanged. Verified old Lab, owner settings, original trial and reference 150 on release.

**Audio on the host.** At `b7f3b76`, discard only buffers queued before refill when the mixer drains during refill. In the 24 OpenAL Soft schedules the old block repeated in 16 before the change and none after. The newly appended block can still repeat in eight schedules when the mixer already consumed it. Do not infer audible improvement in IV from this. Three ASan/UBSan and three TSan loopback runs passed, 72 portable checks, 746/749 Mac and native checks passed, three private traces unavailable. Neither road run included this change.

<a id="lab-guard"></a>
## 29 December 2026 · Protect the phone if the host goes away

The [recovered drive](#lab-transfer) shows why the phone needs an independent stop. The new USB-only test install on Fold8 uses a different package and key. It checks a short, atomically replaced host timestamp against Android elapsed time and stops itself on expiry or severe thermal status. The host still checks reservation, focus, activity, offline state, temperatures and stop requests. No playback test without both guards.

* Private Lab `83b0530`, ARM64 control without PGO from `ad8c2f9`, APK SHA-256 `6292a40b6897cc75b2b6dc5e3e07ea8ab8a4488cfd89241da035015c38a318ac`. Offline, Turnip, DXVK `cdaafaf5a237`. The app could not read system uptime directly. The host now supplies it over USB. Deliberately stopped the updates in the launcher with **no guest loaded**. The timeout fired 6.331 s after the last update, the PID disappeared and the host stopped on the return to Home. This validates loss of contact in the launcher only.
* Staged 5,017 IV files in 74 batches, verified every SHA-256, copied one test slot and the High, Clip Capture off settings. `r3road01` requested PS12, reserve and sleep. Stopped in the menu before any scripted input after the user activity timestamp changed. Peak SKIN 37.2 °C, status 0. No clean guest exit or road sample. Original trial, earlier Lab, settings and the 18 reference 150 file hashes still match. Leave the existing installs in place.

<a id="lab-chain"></a>
## 29 December 2026 · Reproduce ARM64 on the second host

* At `cc7aaf0`, use the configured Java 17 for packaging, launcher and slot checks. The registry check admits the exact SDK metadata injected by Apple Clang. A foreign file with the same name still fails. 72 portable checks, 746 of 749 Mac checks and the native suite passed. Three private traces unavailable.
* `5816c67` includes ordered vector transfers and optional `precise-chain`. Compared with `911090a`, the default recipe produced identical contents for 258 generated files and 257 ARM64 objects across all 47,333 functions. The changed recipe signature still requires fresh profile training.
* On the NDK and Unicorn checks, both ordered and precise arithmetic matched the Intel result in all 80 stress cases. The older operation order differed in 21. The decode and geometry comparisons passed, including 47 additional post-initialization inputs. These are host observations. Keep the gain in work per displayed frame an open question.

<a id="lab-transfer"></a>
## 29 December 2026 · Recover the interrupted 21-minute drive

Earlier Fold8 [ordinary control](#lab-lap-use) `03fc895`, installed APK SHA-256 `0241dd5868482129f0b90ed538162dc2fdcf23445a8157db607b3ffbffc7f578`. Read the previous Lab without launching it. High and Clip Capture off matched byte for byte. Sleep, reserve, PS12 and profiler files remained present. Their active state cannot be verified without the startup log. The 108,000-row trace reached its hour limit although the drive ended at 1,260.224 s. The trace alone cannot verify thermal safety, displayed frames or shutdown. Exclude the separate short trace.

* The drive finished 21 goals over 7,565.9 m, with 947.95 s at or above 3 m/s. Only 50 of 81 windows matched on three descents, below 54 required. The third covered 127 m in 17 s against about 201 m on each of the first two. Keep the gate. The route alone cannot explain the slowdown.
* Across 37,807 Present start intervals in the drive, six exceeded 49.9 ms, three exceeded 66.5 ms and one exceeded 100 ms. At 911 s, 139.18 ms of the 155.20 ms gap before #29,059 occurred in the preceding backend call with 0.29 ms of CPU. The 95.11 ms gap near 423 s included just 3.29 ms there. Capture the two kinds of delay separately. No proof of the offending wait or what reached the display.
* `ad8c2f9` uses the recorded FoldDrive boundaries even across a long frame. Retain the full trajectory and separately test the first descent outside training. Repeat with live temperature, process CPU and display history.

<a id="lab-ir-profile"></a>
## 27 December 2026 · Reject stale optimizer counters at compilation

An NDK 28.2 two-way branch gave a warning but still produced an object after changing the control-flow hash (19 counts discarded). Keeping the correct hash but omitting the indirect call site did the same. `-Werror=profile-instr-out-of-date` alone missed both. Both diagnostics came through [Clang's backend warning group](https://clang.llvm.org/docs/DiagnosticsReference.html#wbackend-plugin). Make that group fatal for CE USE compilation only. It also rejects other backend warnings. A matching synthetic profile produced identical ARM64 objects. The [PGO test](checks/pgo_probe.py) changes the branch after training and requires an actual hash mismatch failure.

* 72/72 portable, 744/747 Mac plus native checks, three private traces missing. The two-root synthetic Android test reproduced all 11 outputs with ThinLTO on and off, including the compiler runtime exercised under Unicorn. The optional local-register reuse test rejected a rewritten input at `010BEBB0`. The unmodified baseline passed all 12 leaves.
* The ordinary checkout rejected the experimental generator and the strict script rejected a profile from the old script. Expected provenance checks. **Rebuild and retrain for a new recipe.** For the already built [combined comparison](#lab-lap-use), kept its original scripts and recompiled all 257 ARM64 objects individually with the added warning flag. All 257 matched byte for byte. All 771 compiler logs for the three device USE builds were empty.
* The [combined](#lab-lap-use) USE archive `ec41b0fd3542` has 82,553,122 bytes. APK `686864e20003`, build ID `21e6a3265680b755bf2d041efa1b828ab463fc92`. Only the game library changed among 13 payloads. Compare the signed pair from `03fc895` on device separately.

<a id="lab-lap-use"></a>
## 27 December 2026 · Run the combined build beyond the training district

On `03fc895`, combine the [vector transfers and ordered arithmetic](#lab-xm-use), audio fixes through [the sample mixer](#lab-wave), the current texture bindings and the [traffic stop guard](#lab-cycling). Rebuilt the CE translation with 47,333 functions. Confirmed all 258 generated files and 257 plain ARM64 objects match the arithmetic experiment. Plain archive 81,938,416 bytes. The training signature changed after the flag-liveness correction. Use a new profile for this source. Reserve and sleep, Turnip, PS12, High and Clip Capture off on each trial. The four-buffer audio option, manual launcher pause and the newer notification recheck are separate.

**Before the first lap.** The Lab-only `lap21` request turns back to goal 2 after reaching goal 6 within the normal 23 m. Keep traffic, signals, the first district and the rest of the 21-minute session. Retain every failed attempt. Stop a local loop that cannot travel beyond 23 m for 78 s. Keep the existing route and controls for comparison. Host checks covered 13 driving and eight parked scenarios, actual slow-traffic sequences, native registration and the five CE entry points, 72 portable checks and 744/747 Mac plus native checks. Three private traces unavailable.

The primary profile test is process CPU time per displayed frame during a 17 s descent before the first arrival at goal 6. Check actual distance from training and match position, direction and speed. Use the same process counter every 1.7 s near that section and every 10.2 s otherwise. Seek at least 3% less work beyond A/A variation. Keep the entire display series, CPU frequency limits, late laps, stops, audio, memory, temperature and worst gaps visible. If cars do not reach the same section or the samples cannot bracket it, withhold that comparison. No default decision from a training run.

**`jttrain01`.** New signed GEN `95ea9e8ad7be`, build ID `7ff29c0b4dc19815e5deccf9b5971a1f75068b6c`. Ordinary 190 s drive, 893 m, reached goal index 2. Live SKIN 36.9 → peak 42.5 °C, status 2. Five long intervals in 5,100, maximum 58.32 ms, audio stable at 6. Confirmed reserve at frame 31, sleep and all 96 PS12 reports. Guest exit, slot and settings checks passed. One 10,084,000-byte profile `ce3655579398`, merged to `60d7f37efa3d`. Counts from this instrumented run train the build only. The ordinary control APK is `0241dd586848`, build ID `7bcb3be75722e394837fe2c6182d8cbfee3554cf`, packaged DXVK `035e9ad4efcb`.

<a id="lab-vkroad"></a>
## 27 December 2026 · Sample the command thread on both drivers

Same [local clock](#lab-localclock), new processes, driver-specific cache directories, no resets. Check physical ID, local fallback, reserve, sleep and PS12 off. Add 251 Hz app CPU sampling to the 170 s scheduler, device memory and reclaim capture. Both drivers advertise graphics pipeline libraries. Both reported 627 cached shaders on the second road launch. That count alone says nothing about pipeline creation during play.

* **Reject `vkdq02`.** Lost the `IS_CHAR_IN_CAR` predicate at 21.563 s. The heading changed by about 62° and speed fell below 0.1 m/s before the failure. No pause, rotation or thermal stop. Reason for leaving undetermined. Only 16.20 s / 484 display intervals before the last good sample. Exclude **all** later data from driving. Clean guest close and Lab restore.
* Five intervals exceeded 49.9 ms in that short prefix. From one Queue to the next, 18/27 command-thread samples during the 137.22 ms gap (#2,185 → 2,187) passed through Qualcomm's `vkCreateGraphicsPipelines`. No direct reclaim there. Another 9/11, 5/8 and 5/9 on three smaller gaps. At #1,925 → 1,927, 91.55 ms, 28.91 ms reclaim, 7/9 in ioctl. Two different mechanisms with the same clock. Sampling cannot provide exact subcall durations.
* **`vkdt02` Turnip** covered 928 m, 5,101 intervals in 170.033 s. Like `vkdt01`, 30 FPS, p99 33.33 ms, max 37.50 ms and zero long intervals. SKIN 35.8 → 41.4 °C, status 1, audio stable at 6. 554 positive memory changes (41.41 MiB) and 51.9 ms direct reclaim on the command thread. Estimated process Mcycles per display without → with sampling 96.477 → 96.386. 17 matched windows 95.534 → 94.623. Do not compare Turnip and system symbol counts directly. Unwinding stopped in 3,677 of 8,957 Turnip command-thread stacks.

**Complete sampled pair.** `vkdq03` confirmed Qualcomm driver ID 8, `0x8034a013`, and the same 627 cached shaders. 939.6 m, actual SKIN 36.5 → 42.3 °C, status 2. Underruns stayed at 7. Both completed and restored the Lab copy and protected files. 251 Hz samples on both. Turnip first. This ranks the two available stacks for this device and workload, including their different Vulkan capabilities. One order cannot estimate energy or thermal benefit.

| 170 s | Display intervals | FPS | p99 / max ms | >49.9 / >66.5 / >100 ms | CPU ms / Mcycles per display | Command CPU ms per display |
| --- | ---: | ---: | --- | --- | --- | ---: |
| vkdt02 | 5,101 | 30.00 | 33.33 / 37.50 | 0 / 0 / 0 | 66.55 / 96.39 | 7.21 |
| vkdq03 | 5,053 | 29.72 | 58.32 / 404.17 | 67 / 48 / 18 | 70.06 / 107.19 | 11.70 |

**What stalled.** 21,979 positive command-thread GPU memory changes for 1,366.77 MiB cumulative on Qualcomm, 20,829 at 64 KiB, 654.5 ms direct reclaim. Only six long Queue intervals overlapped more than 5 ms of reclaim. Of 14,771 command-thread CPU samples, 803 were in `vkCreateGraphicsPipelines`. 792 of those fell between Queue calls bracketing the 67 late displays. All 18 gaps over 100 ms had a majority of samples there (435 of 606 across the 18). The longest, #5,998 → 6,000, had 345.33 ms command CPU in a 366.91 ms Queue step, 0.14 ms of reclaim and 63 of 86 samples in pipeline creation. This explains a recurring cost on the system stack. No inference about the earlier unsampled #3,307. There is also regular descriptor work, 3,400 samples under `vkAllocateDescriptorSets`, 2,435 of those in Scudo.

**Location cross-check.** At #5,999 the log-to-route interpolation was 225 ms off the median inside a 538 ms sample interval. The 251 ms range failed the 150 ms check, so discard that alignment. Use the independent end of Present (`start_ns + backend_ns`) for every sampled route frame minus elapsed time. Range 8.68 ms on `vkdq03`. Median within 0.85 ms of the direct start log on both, log duration within 1 ms of elapsed. In 41 moving pairs at the same goal, within 10 m, 3 m/s and 10°, there were 0/2,091 → 36/2,080 long intervals. Active GPU clocks 348 → 399 MHz, no equal-clock claim. Keep Turnip and prioritize its command allocations. Leave the alternative and its clock change in Lab.

<a id="lab-pause-credit"></a>
## 27 December 2026 · Preserve a pending audio notification across pause

The DMA thread drops the OpenAL lock before it asks Win32 about pending events. The buffer can still be valid when the app has paused or shutdown has begun. Recheck both under the same lock as the credit and index. Keep the system calls outside the lock. The [Wine mixer](https://github.com/wine-mirror/wine/blob/master/dlls/dsound/mixer.c) ties notifications to playback progress. This race is in our split check, after accounting for progress.

* With the production DMA loop, synchronous OpenAL Soft 1.24.3 and a pause inside the Win32 query, the old path admitted one signal while paused and spent the last credit. Now zero and one credit held. Both reached 24 notifications in order after resume.
* [Loopback test](checks/dma_play.c) failed on the old check and passed with the new one, including shutdown, under ASan and UBSan. ARM64 ThinLTO compiled. 72/72 portable, 744/747 Mac plus native checks, three private traces unavailable.

This does not recall a signal already admitted before pause. No claim about glitches on device. The previously built combined image and its four-buffer experiment predate this change.

<a id="lab-localclock"></a>
## 27 December 2026 · Use presentation-stage times directly in both driver trials

**Boot and apartment.** Keep first-pixel timing reports, omit the conversion to host time and run the already-tested local fallback explicitly for both drivers. This experiment on `d5504df` changes the diagnostic DXVK library and the game library that checks its digest. Same CE, DEX and 11/13 APK payloads as [the driver test](#lab-vkclock), signed APK `887d15844720`, build ID `ea31597f6c3e5fa791c0449a48d6705576acc7ad`, packaged DXVK `5110753db6bd`. The two drivers still report 4,084 MiB to D3D9. The Qualcomm stack uses the fallback budget.

* `vkbq02` Qualcomm, SKIN 35.8 → 37.8 °C. Local fallback at 26, reserve at 34. No unknown domains or future targets, down from 1,280,888 and 3,244. The complete app log fell from 163,314,739 to 219,724 bytes.
* `vkbt02` Turnip, 34.9 → 37.4 °C. Local fallback at 24, reserve at 31. Zero of both errors. Both reached apartment, closed cleanly, stayed at thermal status 0 and restored the profile. 72/72 portable, 744/747 Mac checks with three missing traces, native checks and both driver identity controls passed. Measure sustained behaviour separately.

**Do not count `vkdq01`.** The first system drive left the controlled state at 144.252 s, x 1,214.29 y −147.55, 2.45 m from the earlier [Turnip failure](#lab-wait-mask) at 144.265 s. The exact world predicate remains unknown. No rotation or lifecycle pause. All 7,079 CPU Presents succeeded. Clean exit, slot intact, no post-exit settings export for this failed drive. The Lab copy was restored and protected data verified.

Through the last successful drive sample, before the state change, 64 of 4,130 intervals exceeded 49.9 ms. 29 of those were in the first 30 s. During 138.86 s the command thread spent 6.454 s in direct reclaim and recorded 17,878 positive GPU memory changes (1,112 MiB cumulative, 16,904 of 64 KiB). Only 18 of 64 delayed Queue spans overlapped over 5 ms of reclaim. **The six largest gaps each overlap less than 5 ms of reclaim**. The longest gap (340.72 ms, #3,307 → 3,308) had a 337.70 ms Queue step, with 315.91 ms of command thread CPU and just 2.30 ms of reclaim. Repeated allocation is expensive, but cannot account for this spike. Check a fresh process with a warm cache and CPU samples.

**First complete drive.** `vkdt01`, Turnip, same image, High, reserve and sleep on, PS12 off on both drivers. 1,100.5 m. 5,099 intervals in 169.967 s, 30.00 FPS, p99 33.33 ms, maximum 37.50 ms. No replacements, recording, thermal stop or rise in the underrun counter (4). Live SKIN 35.9 → peak 41.2 °C, status 1. Command thread 38.813 s running, 36.4 ms in direct reclaim, 691 positive GPU memory changes for 45.03 MiB. Keep the rejected system trip out of a paired comparison. Repeat with stack sampling on both drivers.

<a id="lab-nav-stalls"></a>
## 27 December 2026 · A long critical-section wait can include several timed sleeps

**Why the apparent 50 ms timeout is misleading.** In [xmm01](#lab-freq) the two sleeps belong to a 63.68 ms episode with only 76 µs between them. Five 10 ms sleeps on worker 2017 overlap it by 47.22 ms. A second example, `cue03` #3,492, shows Main woken by 2017 after 34.66 ms, waiting again after 2.09 ms and hitting the original deadline 50.14 ms from the first wait. The full episode was 120.33 ms with 0.11 ms Main CPU. This is consistent with retrying the same lock in `cs_wait_contended`. Shortening its shutdown poll would leave the owner asleep.

Across 69 completed scheduler traces with a verified time mapping, 23 episodes had at least 1 ms of waiting with a direct wake from 2017. Eleven exceeded 10 ms and five of those coincided with a display interval over 49.9 ms. Of 407.11 ms in the eleven, 281.94 ms overlap 2017's timed sleeps. All eleven begin within 1 ms of a wake from workers 2004–6. On separate samples this phase aligns with navigation unload. In the two traces with worker switch stacks, 42/42 and 67/67 IRQ-terminated 9.95–10.35 ms sleeps in this thread lead to `0174D6A0` with return `0174E41D`. The short load path has an additional 1 ms sleep after unlock. No direct stack proves the unload caller on #4,719.

Keep the general lock and cancellation protocol. Test the existing `26a275a` IV Lab trial that signals just this delay while Main waits for the same critical section. Neither a missing collision in a run nor a change in total wake count can prove the stalls are fixed.

<a id="lab-precache"></a>
## 27 December 2026 · Does IV need to create thousands of resources at load?

**Use the engine switch first.** Applied Runtime's `d9dca05` trial to Core `fa7ef95`. A private, empty Lab file selects IV's `-noprecache` switch. One APK `0f863f8fa9a5`, commit `ec440cc`, build ID `95ff0bb89373d476dd1b5621384111f29cdcd4c0`. High textures, ordered guest, aligned DXVK, PS12, sleep, reserve, Clip Capture off. Verify the argument was requested and parsed, and that stock pool initialization started (A 0/0/1) or did not (B 1/1/0). This includes the [new sample mixer](#lab-wave), without attributing differences between these runs to it.

**First A/B.** The app could read RSS but not uptime in `pre01`. The host sampler aborted before the menu and the early shutdown was unconfirmed. Excluded it. Switched that sampler only to host monotonic time. The driver memory snapshots are per-process GPU totals in Perfetto, separate from RSS. Do not add them on unified memory. `pre02` and `pre03` confirmed both switch states, finished the route and shut down cleanly. The B car travelled 1,145 m vs 939 m on A. The 19 matched moving windows show 97.696 → 95.038 estimated Mcycles per display and no long gaps, but the **whole session** includes two B gaps outside those matches.

| Fresh process | D3D9 textures / vertex / index buffers at exit | RSS at drive start / last sample, MiB | GPU near start / end, MiB | >49.9 ms / max ms | SKIN start → peak °C |
|---|---|---|---|---|---|
| pre02 A | 9,903 / 12,888 / 7,658 | 1,511 / 1,992 | 1,522 / 1,551 | 0 of 5,100 / 33.33 | 33.5 → 40.1 |
| pre03 B | 4,553 / 5,837 / 5,711 | 1,375 / 1,995 | 839 / 1,515 | 2 of 5,099 / 91.55 | 35.6 → 40.4 |

**The two +256 MiB events on B coincide with both long gaps.** On Render at +22.605 and +75.602 s these events occurred just 3.45 and 3.55 ms before Presents 2,557 and 4,146. Render used 48.84 and 79.63 ms of CPU before submission. The first frame was replaced, with 83.24 ms between its neighbours. The second showed after 91.55 ms. In contrast +64 MiB twice on B coincided with 33.33 and 37.5 ms. A had no such increases in the observed window. At the end B retained only 36 MiB of the initial 683 MiB GPU difference. Monitor status reached 1, p99 was 33.33 ms and DMA counts remained flat (7 / 6). Protected files matched after all three runs. Keep normal preloading while testing the reverse order. A GPU counter change alone does not measure allocator duration.

<a id="lab-vkclock"></a>
## 27 December 2026 · A driver can load IV and still break presentation timing

**Reject the first comparison.** Lab `8bc0770`, APK `f53cca885d23`, game build ID `918bcf1f7aa5f7f2fbe978d08d2247d3c90c3b33`, diagnostic DXVK `f715084fe9e2`. Same offline package and lifted archive as the [ordered, aligned control](#lab-alignment), an explicit driver choice per fresh process and separate app caches. The driver trial leaves PS12 off on both paths. Both loaded the same IV apartment with High textures and Clip Capture off, accepted the shutdown chain and restored the Lab profile. Both created Vulkan devices on the expected GPU (ID `0x44050a31`). Device creation alone does not qualify the driver.

* `vkbt01`, Mesa driver ID 18. Reports memory budget and multi-draw. Calibration actually failed with −1. Local fallback at frame 24, reserve active at 31. SKIN 35.7 → 38.5 °C.
* `vkbq01`, Qualcomm driver ID 8, `0x8034a013`. Neither memory budget nor multi-draw. Despite the same local fallback message at 24, no active reserve. The app log contains **1,280,888** unknown-domain reports and 3,244 rejected future targets in a single short session. Domain `0x3b9df680` is [VK_TIME_DOMAIN_PRESENT_STAGE_LOCAL_EXT](https://docs.vulkan.org/spec/latest/chapters/synchronization.html), the per-stage clock. DXVK could keep trying to calibrate across domains when the local report alone was sufficient. SKIN 35.4 → 38.0 °C. Do not rank the drivers by this run.

The next comparison uses only stage-local presentation times in **both** variants. Reject any repeated domain errors, future targets or missing reserve. Device and owner protections, the normal driver and all non-Lab packages remain unchanged.

<a id="lab-xm-use"></a>
## 27 December 2026 · Break down the ordered transfers, arithmetic and profile

**One forward pass.** Same High IV route, bundle and markers as [training](#lab-xm-train), 5,100 display intervals in 170 s per new run, 30 fps and p99 33.33 ms. The two new register variants use the ordered ARM64 guest path, with no change to default builds. Vector transfers avoid volatile stack copies in the compiler. The arithmetic variant shares NaN checks in chains whose intermediate scalar values cannot escape. Compared to the ordered control the lifted archive shrank from 86,710,080 bytes to 83,487,352 with transfers, 81,938,416 with both and 82,564,730 with both plus the profile. NDK O1/O2 ordered checks passed 12,288 and 13,836 cases respectively by variant, including known Intel/Unicorn differences. All 203 guest access and arithmetic probes passed for each.

| Trial / revision / APK prefix | Change | Process CPU ms / estimated Mcycles per display | >49.9 ms / max ms | SKIN start → peak °C / status |
|---|---|---|---|---|
| [align02](#lab-profile-use) | ordered control | 65.438 / 92.855 | 0 / 41.67 | 35.5 → 40.6 / 1 |
| lean01 / `2a5135b` / `33d23b7a54c9` | vector transfers | 63.361 / 91.553 | 0 / 37.5 | 36.5 → 40.9 / 1 |
| xmm01 / `7d6ce44` / `b5dbe9f7f57d` | add scalar chains | 62.809 / 88.894 | 2 / 91.56 | 36.9 → 40.8 / 1 |
| xmuse01 / `7d6ce44` / `8c764ebe3839` | add one training profile | 59.615 / 86.899 | 1 / 50.0 | 33.0 → 39.5 / 0 |

In matched moving windows with mean CPU and active GPU clocks within 5%, cycles went 93.363 → 93.242 (14 windows), 91.483 → 89.321 (12) and 88.405 → 85.484 (12) in the three adjacent pairs. No matches remain in the middle pair when also matching Main and Render clocks and big-core shares. With that restriction the final pair retained eight windows, 60.572 → 58.137 CPU ms and 87.978 → 84.046 Mcycles. Versus the previous profile `use02`, 11 strict matches yielded 92.269 → 88.063 Mcycles. Different training recordings and start temperatures, no independent route and no reverse order yet. The colder run stayed above 2.1 GHz in sampled ceilings throughout. Treat this as a candidate for extended play, with no energy, cooling or pacing verdict. No rotation or slot changes. Audio counters stayed flat at 6, 7 and 7. Restored Lab settings and verified protected data.

<a id="lab-freq"></a>
## 27 December 2026 · Direct CPU limits and the wait behind a 91.56 ms frame

**The ceiling itself changes.** Added the existing `power/cpu_frequency_limits` event and two [policy limits](https://docs.kernel.org/admin-guide/pm/cpufreq.html) to the same 1.7 s meter snapshots. On the idle launcher the two policy maxima equalled the hardware maxima of 3,628.8 and 4,742.4 MHz. During the 170 s moving window of `lean01`, with WALT, the observed limits were initially 2,496 and 2,438.4. They moved both ways, fell to 1,996.8 and 1,977.6 at +63.16 s and stayed at 1,785.6 and 1,747.2 from +69.43 s. The first status 1 sample was at +64 s. The same final limits appeared by +68 s on `xmm01` after status 1 at +51.6 s. These are imposed limits. Actual frequency can be lower. The data do not identify the limiter, energy or why status and caps move at different times.

**Frame 4,719 of `xmm01`.** The largest displayed gap of 91.56 ms spans 70.22 ms between the end of one Present and the start of the next. Render spent 54.05 ms asleep until Main woke it. The command thread slept 74.90 ms until Render woke it. Main had started a 50.14 ms sleep 23.26 ms before that Present returned, then slept another 13.47 ms until worker 2017 woke it. The first wake was in interrupt context. A 50 ms timeout during a longer critical-section wait could yield that pattern. The worker has 10 ms sleeps here. Look for an equivalent sampled wait before changing the timeout. A [busy kernel allocation](#lab-origin) on the command thread would not explain this one.

<a id="lab-wave"></a>
## 27 December 2026 · Correct an eight-sample mix and remove scalar work

**CE, ARM64 emulation and host only.** At `01213F30` the [scalar version](https://github.com/haha2345/gta4-recomp/blob/529148e/runtime/native_overrides/rage_hash_math.cpp#L859) could contract a multiply and add. Even with contraction disabled a write could change another input in the block. The [OpenAL Soft mixer](https://github.com/kcat/openal-soft/blob/1.24.3/core/mixer/mixer_neon.cpp#L92) uses a different gain progression and multiply-accumulate policy. Keep IV's progression and padded rows, copy both halves before writing, reuse the existing four-lane type and keep [strict rounding and operand order](https://clang.llvm.org/docs/LanguageExtensions.html#extensions-to-specify-floating-point-behavior) local. [The regression](checks/wave_mix.cpp) failed first on rounding, then on overlap even with contraction disabled. It now passes including an unaligned buffer, stereo ramps and a padded ninth sample.

Against CE across 144 ordinary cases the original differed on 1,930 of 10,152 output words, the replacement on zero. For 160 extreme cases 638 of 17,472 differences remain, all invalid-operation NaN sign. Handling that separately grew one ARM64 build from 324 to 824 bytes and cost about 20% at 128 × 2 on Mac. Leave it out for now. This checks output data, not temporary registers or the three scratch argument words. In the NDK comparison the function shrank 392 → 324 bytes and executed 1,384 → 541 emulated instructions at 128 × 2. A separate ThinLTO check found no fused operations in this function. ASan and UBSan passed. Mac checks passed 72/72 and 744/747 with three unavailable trace fixtures, plus native tests. Measure its share again in the combined game. Neither audio latency nor Fold speed follows from these counts.

<a id="lab-xm-train"></a>
## 27 December 2026 · Independent training for vector transfers and arithmetic chains

**One valid profile.** Used the existing [Clang workflow](#lab-training) on Lab revision `7d6ce44`, with the [command alignment fix](#lab-alignment), High textures, PS12, sleep, reserve and Clip Capture off. This is the ordered lift with short, proven-dead register intermediates kept local and packed transfers expressed as vector loads and stores. The instrumented archive (194,903,020 bytes) had SHA-256 `4fcc11248228e672aaf36dc50fba865e9485a1496ec6fbd4ef867123a22aba69`. APK SHA-256 `70b8c2336031a3e3ce3fdc4c3d1e41ade7b56e99b5f7e02b6629b4e47b410bd7`, game library build ID `674e4802ed23f732349e4fe3e656448fe66a6d3d`.

* Excluded `xmtrain01`. The user activity guard stopped Lab at 00:26:29 UTC, last drive row at 76.264 s. SKIN 35.2 → 40.2 °C. No orderly guest exit. After the idle and reservation checks, collected the partial trial and verified the restored preset and slot at 00:27:51 UTC.
* `xmtrain02` completed 190.068 s and exited cleanly. SKIN 33.8 → 41.2 °C. Exactly one new 10,085,888-byte profile from the closing process matched the training APK, build ID and recipe. Merged profile SHA-256 `4cf0d449b99ad56a91e9222973dbb2b0abf8f908fcbe82975787fffcf8581101`. No other runs in the merge. Both trials had maximum status 1, no rotation or pause and a mixer count of five throughout. Protected data unchanged. No timing comparisons with instrumented code.

<a id="lab-play-empty"></a>
## 27 December 2026 · An empty DirectSound queue can also be a resumed stream

**Mac.** [The first correction](#lab-play-end) closes replay while completed blocks are still attached. Removing all those blocks before another Play exposed the other side. The code treated zero queue depth as a new stream. It reset the pull position and credits, and primed eight silent blocks. Require zero previous completed bytes as well. This existing counter resets on entering streaming and includes the initial queued silence.

The extended [loopback test](checks/dma_play.c) failed 3/3 on `86bc5d6`, then passed 3/3 with ASan and UBSan and 3/3 under TSan. Across 462 paired schedules covering seven positions and Stop, table replacement and Play, an additional Play changed the result in 42 pairs before and none after. Still open if the mixer drains exactly while the DMA thread is appending a block. This is separate from changing the queue clock on Fold.

All 72 project tests passed. On the prepared Mac 744 of 747 tests and all native checks passed, with three private traces unavailable. The training build predates these fixes.

<a id="lab-shot-end"></a>
## 27 December 2026 · A shot reached only part of its intended path

**Rejected.** Fold IV Lab `31c2702` from `ef374e7`, APK SHA-256 `889fcfc7cdf028ba16f1d9c987a5396c49a2f7793443b3b02f7b6467451fc16f`, game library build ID `e7a8be2a0e611264fd084e530a31becac4adf5e7`. Same High preset and [parked test](#lab-action), sleep, reserve, PS12, no Clip Capture. Includes [mixer control A](#lab-mixer). 72 project tests, 749 of 752 on the prepared Mac with the same three unavailable traces and all native checks passed.

* `evt06` reached the apartment without a recognized loading frame. The route guard ended the trial before parking. Live SKIN 36.9 → 37.5 °C.
* `evt07` at 5,025 ms, row 154, issued once and found one segment without an actor. It began at (962, −630, 16) and ended at (965.823, −626.908, 14.724), about 48% of the way to (970, −623.5, 13.3). The check correctly returned `shot-end`. No identification of the obstruction. Keep the 1 m endpoint limit and choose a different segment. The 475 display intervals included the recovery after the rejection. None exceeded 33.34 ms. Six missing slots at startup stayed flat. Live SKIN 36.0 → 38.7 °C.

Maximum status 0 in both. Clean guest exits, original and reference checks unchanged, Lab settings restored. No cost or repeatability claim for gunfire.

<a id="lab-mixer"></a>
## 27 December 2026 · Tie the IV stream to mixer progress

**What changed.** The DirectSound bridge generates events independently of the OpenAL timeline, with an initial eight silence buffers and five event credits. After a Stop and a new table at the old cursor the lead can persist anywhere from one to seven pulls. At 44.1 kHz stereo with 512 frames per slot, one slot is **11.61 ms**. The first event's index matters because the writer waits on any of seven auto-reset events, ignores its preceding index (initially 1), then writes to the slot before the signalled one. [Wine's cursor model](https://github.com/wine-mirror/wine/blob/master/dlls/dsound/mixer.c) suggested anchoring to the position. That alone kept the long, independently clocked queue.

In B, keep four buffers including the one being mixed. Reclaim with AL_BUFFERS_PROCESSED and observe the beginning of a slot with AL_SAMPLE_OFFSET. Notify at most once per slot, with a credit also for a slot that passed entirely between polls. The regular 1.5 ms poll still runs. This trial applies only to the observed aligned IV ring. A seek or incompatible setup retains the original clock path. This replaces speculative startup work for the experiment. No change to music, effects or volume.

**Experiment.** Three local Lab APKs on the same ordered lift, DXVK `035e9ad4efcb`. Only the DirectSound object differed among the 39 compiled objects. Same High IV drive with sleep, reserve, PS12, no Clip Capture, no stack sampling. Each fresh launch counts complete slot writes from Unlock until OpenAL reports the queued buffer processed. This includes the remainder of the block, polling and scheduling delay. It excludes downstream hardware latency. No claim about time to the speaker. Starting at the first two-second report, target ≥99.5% reaching the queue on the third pull, ≥15 ms less mean delay, no new misses or source stops and unchanged display p99. Keep all early misses.

| Build | Revision | APK SHA-256 | Game library build ID |
| --- | --- | --- | --- |
| A · queue control | `dc26d78` | `a5ca626b543e76c7eb270c287bb9fc3e2958b27ac44654257bca107ec3491832` | `a5c8e0bc7acdc029337f988f1c4b2fd6b1a53c37` |
| B · mixer cursor | `45659f1` | `b80caec9a4459ec8d1f5fdfa953216e5e58a9b6c2bc1a2967a04708f1f4f9ac2` | `bbff9f55868d1702f61d340dc1ab08f790f50ede` |
| C · completion hints | `a33e3c2` | `af3ca53d1b8d32ca9dcdbff7a5fab3d0a5dfea2e6a1cc0570f9a344fbebeaf3b` | `917cc0051983cfad8928f89033cf6ae4224f0c38` |

**Counterexample.** On Mac OpenAL Soft 1.24.3 loopback, a synthetic marker first appeared after 86–156 ms in A and 67–70 ms in B over seven phases. Delaying the writer by 16.5 ms caused a miss and overwrite in 3/21 A schedules and 0/21 B. A 33 ms delay produced 6/21 and 0/21. At 36 ms that reversed to 7/21 and 12/21. A 40 ms stall of the DMA thread showed the same trade-off (7/21 and 11/21). These are artificial stalls with a single delayed operation. The marker time is distinct from the whole-buffer measurement on Fold.

**B → C question.** Use [AL_SOFT_events](https://openal-soft.org/openal-extensions/SOFT_events.txt) only to wake DMA, following [OpenAL Soft's example](https://github.com/kcat/openal-soft/blob/1.24.3/examples/alffplay.cpp#L923-L934). Keep the same consumption check. Fall back to polling on a lost hint or an existing callback. Target at least half the combined wakeups of the helper and DMA thread, lower CPU time and no additional misses. Count the AAudio mixer separately. On Mac all 15 lifecycle cases passed both ASan/UBSan and TSan. Loss of every eleventh callback increased signal delay in loopback. A shorter queue and less frequent waking need a combined check on the phone.

**Fold8 results.** In run order, after the first report per launch. The lead count includes writes still waiting for the mixer at the end. N counts completions. Run mix02 had one lead of five pulls in addition to the 21,027 at six. Run mix03 had one at four alongside 20,855 at five. Two mix04 writes arrived one pull later than intended. The shorter queue met the write and delay targets in both orders.

| Run | Build | Cursor at replacement (bytes) | Third pull / all pulls with new writes | N | Mean / last minute (ms) | All misses (start → end) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| mix01 | B | 10,240 | 20,854 / 20,854 | 20,854 | 80.04 / 79.87 | 9 → 9 |
| mix02 | A | 0 | 0 / 21,028 | 21,027 | 174.98 / 175.70 | 6 → 6 |
| mix03 | A | 2,048 | 0 / 20,856 | 20,854 | 163.39 / 164.18 | 5 → 5 |
| mix04 | B | 8,192 | 20,852 / 20,854 | 20,854 | 80.08 / 79.92 | 10 → 10 |
| mix05 | C | 6,144 | 20,931 / 20,932 | 20,932 | 80.09 / 79.95 | 9 → 9 |

**Why the difference is large.** The inherited queue-depth comment assumes ten blocks take 58 ms. On this IV stream ten blocks take **116.10 ms**. A reported 8–10 blocks on two-second polls. B and C reported four. There is also the time between the title writing its slot and the bridge pulling it, which changes by 11.61 ms for each slot of lead. Swapping the two-second report with the instantaneous queue at the second Set would hide this distinction.

**Starting the stream.** In A the initial eight silent blocks bypass the missing-write counter. In both B launches four unfilled slots were counted together on the first tick before a writer had been notified, then one at about 12 and 24 ms. Three more were observed in the first B and four in the second after the stopped table replacement. All were within 241 ms of the first batch. All five or six counted misses in A were within 58 ms of the first miss. No subsequent counter growth in these four trials. An initial pending write was overwritten once on each A, never on B. No stopped source, ordering fault, reported deadlock or AL error. The only AAudio xrun count in the log was at stream creation. This does not establish audible startup or in-game continuity.

**Completion hints on Fold.** In C after the first two-second report, 20,932 new notifications, 20,932 waits, 81 timeouts and 550 fallback polls. One write took two pulls and the rest took three. All nine missing slots were in the first 203 ms. The two launches differed by 0.01 ms in mean delay. The OpenAL event worker inherited the name `GTA4_Main`. We separated it by TID from the main game thread. It was created beside the AAudio thread and was the dominant recorded DMA waker. Count all its work against C. The regular polling runs had no such active worker.

| 170 s sample | Helper + DMA runnable wakes/s | Helper + DMA CPU ms/s | AAudio CPU ms/s | All app CPU ms/display | Over 49.9 ms / intervals | Max ms | Live start → peak SKIN °C |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| mix01 B | 674.98 | 9.24 | 29.02 | 65.27 | 2 / 5,099 | 108.15 | 35.7 → 40.5 |
| mix02 A | 674.77 | 9.02 | 29.29 | 65.48 | 0 / 5,101 | 33.33 | 36.0 → 40.8 |
| mix03 A | 674.38 | 9.05 | 30.59 | 65.08 | 0 / 5,101 | 37.50 | 35.8 → 41.0 |
| mix04 B | 673.67 | 8.93 | 28.84 | 64.09 | 1 / 5,100 | 108.15 | 32.3 → 39.5 |
| mix05 C | 184.72 | 5.34 | 29.55 | 64.08 | 2 / 5,100 | 54.17 | 34.8 → 40.1 |

In mix04 → mix05 wakeups fell by 72.6% and CPU by 40.2% for DMA plus the event helper. The combined saving was only 3.60 ms each second, about 0.12 ms per displayed frame. AAudio rose by 0.72 ms/s. There was no visible whole-process CPU improvement. This is one B → C pair.

**Limits.** All five runs covered the moving sector and showed 29.99–30.00 FPS rounded to two decimals, p99 33.33 ms. The two A runs had zero long intervals. In both B runs the worst was 108.15 ms. The three B long intervals coincided with three replaced buffers. For each of those buffers Present returned around 25 ms after the preceding display, Queue arrived at 48–67 ms and `dxvk-cs` ran for 49–69 ms in the interval since the preceding Queue. No stack or reclaim trace to attribute these stalls. In C the two gaps were 50.00 and 54.17 ms with no replacements. CPU on 11 and 8 frequency-matched moving window pairs A → B was 65.57 → 65.52 and 65.98 → 64.09 ms/display. Temperatures differed at launch. Maximum status was 1 except mix04 at 0. No pacing, thermal or energy claim. All five exited cleanly with Lab settings restored, original and reference checks unchanged.

**Decision.** Retest the mixer clock under load and pause with the [drained queue correction](#lab-play-end). Keep completion hints experimental. Both local candidates passed 72 project tests, 744 of 747 on the prepared Mac with three missing traces and all native checks. Only the DirectSound object differed between B and C among the 39 checked.

<a id="lab-play-end"></a>
## 27 December 2026 · Repeated Play after the last sample

**Mac.** A second case beyond [Play on an active source](#lab-dma). A drained OpenAL queue still contains the processed buffers. Calling Play before the next DMA tick restarts the queued audio. The [OpenAL Soft implementation](https://github.com/kcat/openal-soft/blob/1.24.3/al/source.cpp) and a loopback marker confirmed the repeat. With one marker in a running eight-block stream, 160 ms of mixer progress without DMA and another Play, all 557 marked output samples repeated. No extra underrun was counted. Without Play there were zero repeats.

Allow a direct start on a fresh or paused DMA source. For a stopped source with queued buffers, leave retirement and restart to DMA without changing its clock. [Loopback test](checks/dma_play.c) failed 3/3 on `e00c861` and passed 3/3 after the change with ASan and UBSan, then 3/3 under TSan. The marker replay disappeared in the host probe. The ordinary pause and resume still returned offset 384. This covers Play before a tick. Exhaustion inside a tick and overwriting a paused ring need separate checks. No Fold attribution. The mixer trials used earlier APKs.

The project check passed 72 tests. The prepared Mac passed 744 of 747 tests with three private trace skips. All native checks passed.

<a id="lab-system-vulkan"></a>
## 27 December 2026 · System Vulkan can enter a separate Lab trial

A read-only feature query on the offline Fold8 used the [Android loader](https://developer.android.com/games/develop/vulkan/native-engine-support) in a fresh shell process. No game, profile, display surface, logical device or command submission. The NDK 28.2 API 28 PIE was independently rebuilt to SHA-256 `470bec30880f65deecb0d722348f0dcbecc21b8e17f242687756000cdec79005`. The host mock covered 68 cases with 49 mandatory features extracted from the Android build of DXVK `19ed75f`, including failures with each feature removed. The temporary file and directory were removed. The app, reference and settings still matched.

* Loader 1.4.0, device Adreno 840, Vulkan 1.4.295, vendor `0x5143`, Qualcomm driver ID 8, version `0x8034a013`, build `2e66171171`. Four graphics queues in family 0 with 48 valid timestamp bits.
* The feature check, WSI entry points and four simultaneous color target limits passed. All 26 tested optimal image format and usage combinations were reported, including BC1–5, FP16, 10-bit color, D24S8 and D32S8 with depth and sampling. Address binding reports were advertised.

Compare in isolated Lab with separate caches and a verified driver ID. Both implementations have a tiled path. Keep command recording policy fixed first. Watch actual startup, rendering, presentation and direct reclaim. [A Qualcomm report on other games](https://github.com/doitsujin/dxvk/issues/5899) motivates a short trial. Compatibility and frame time on IV are still open. Keep the production Turnip selection intact.

<a id="lab-interval"></a>
## 26 December 2026 · Interrupted before the target sector

**Exclude `wide03` from sustained comparisons.** This used the [WaitAll B](#lab-wait-mask) APK `946f0b9b7b29` on Fold, High, Clip Capture off, PS12, sleep and reserve. The guard stopped Lab on a change in the user activity timestamp at 23:47:04 UTC. No display rotation or pause in the recorded segment. The last drive entry was at 553.000 s, goal 11, 5.95 m/s. The planned 96 s trace at goal 14 never started, so the [long06 wait](#lab-blocked) remains open.

The 322 complete display windows covered 547.4 s, 16,422 intervals, 30.00 FPS, p99 33.33 ms, one gap above 49.9 ms (58.32 ms), zero replacements. Audio stayed at six over 304 reports. Live SKIN started at 30.0 °C, peak 41.5 °C, maximum status 1. This was an interrupted exit without F10. After the idle and reservation checks the isolated slot and preset were verified, temporary signals collected, the Lab preset restored, and the original settings and reference checked again at 23:48:23 UTC.

**Separately on Mac.** [Geometry checks](checks/ce_geometry.py) now replay the relevant CE initializers before interpreting the collision paths. `a62315c` preserves the old 80 controls separately. Repeating on the existing ordered lift passed all 47 additional initialized cases including memory access order. No change to the running game. Together with [SetFormat](#lab-format), 72 project tests passed and the prepared Mac ran 744 of 747 tests with three unavailable private traces. All native checks passed.

<a id="lab-format"></a>
## 26 December 2026 · Keep the existing format of secondary buffers

A synthetic change from 44.1 kHz stereo to 48 kHz or mono with data already queued produced incompatible OpenAL submissions. The old shim reported success and changed its bookkeeping. [DirectSound](https://learn.microsoft.com/en-us/previous-versions/windows/desktop/ee418077%28v=vs.85%29) reserves SetFormat for the primary buffer. Return DSERR_INVALIDCALL for a secondary as [Wine does](https://github.com/wine-mirror/wine/blob/master/dlls/dsound/buffer.c#L155-L167), before touching the guest format or the queue.

On the Mac the added [loopback case](checks/dma_play.c) failed before the change. ASan/UBSan and TSan passed after it. The same 44.1 kHz mono request changed the primary and left the already playing 48 kHz stereo secondary intact. Play and resume both kept sample 384 and the seek still wrapped after four bytes. This fixes an interface error. No evidence that this operation caused any missed audio during play.

<a id="lab-texture-state"></a>
## 26 December 2026 · Drop unused texture state in the CE bridge

The non-CE anisotropic override was the only reader of the render-target, depth and single-level texture flags. Exclude its tracking in CE. This drops 116 KiB of static bitset capacity, a render-target scan and texture tag reads. CE also needs just one cache lookup because no glyph substitution occurs between the two. Keep all backend calls and the success-only state update. The [DXVK sampler path](https://github.com/doitsujin/dxvk/blob/19ed75f1c86109b3a4b9dddf1937d12fc32230e3/src/d3d9/d3d9_device.cpp#L7299-L7313) and game texture settings stay unchanged.

**Mac check.** The original and revised shims produced identical 13,363,320-byte event and state streams with ASan/UBSan and with optimized ThinLTO. This includes 87,943 state hits and 14,278 simulated backend errors. Non-CE preprocessor output matched byte for byte. `tools/check.py` passed 72/72. `verify.py --host` passed 744 of 747 tests with three private trace skips. Native checks passed.

**Ceiling.** Six earlier Fold traces (`slot01–04`, `origin01–02`, 251 Hz) sampled the Render thread in the texture setter itself 547 times, roughly 0.07 ms per frame including work retained here. The separate fast-device check accounted for about 0.09 ms. Leave broader binding changes out for now. Grouping all twelve sampler comparisons before a fallback callback can miss later writes. No device gain claimed for this revision.

<a id="lab-action"></a>
## 26 December 2026 · Does the event actually happen?

**Setup.** Two local Lab experiments on Fold. High textures, base IV only, Clip Capture off in the disposable profile, absolute sleep, reserve and PS12 active at 2040×1540. Same DXVK `035e9ad4efcb`. Each trial used a fresh process, the same copied slot and a fixed street view. Neither package is a release candidate.

* `d82a200` with Benchmarks `abbc116`, APK SHA-256 `c871b6b5fcfbd364a7dc723bb9a42395d1242b4d7b0b3e11f48c7e818970e8f9`, build ID `080160930247fb87630f8244c269411e02fc7076`. The no-command control `evt01` failed as intended at 5.022 s with no event. `evt02` and `evt03` **each issued one command and observed one explosion** in the requested area. The same pool entry persisted for 5 and 6 polls (167 and 195 ms of game time). Both returned to zero and completed 451 polls over 15 s. Camera positions within 2.8 cm, yaw within 0.30°, 45° field of view, dry, minute 889, six other vehicle slots. The command polls took 5.68 and 4.29 ms including observation.
* `dbac2d1` with Benchmarks `e0cd5ce` and audio probes, APK SHA-256 `cee9de0f369e116fa235c420ce08aec78eec7c57b75675de7473258ce285bdf6`, build ID `402b8676629a732e0294498cfaa3644dd0f07a38`. `evt04` correctly rejected a missing shot. **Reject** `evt05` too. A single shot command at 5.031 s returned −1 from the line validator. The generic `event-extra` label also covers a changed list, invalid entry or segment outside the expected geometry. No proof of a second shot. Locate the failed condition before testing bursts.

| Test | Surface intervals | Longest ms | Render CPU ms/frame, second before → after | Launch → peak skin °C |
| --- | ---: | ---: | --- | --- |
| Withheld explosion | 475 | 33.33 | 10.048 → 9.966 | 36.4 → 38.7 |
| Explosion A | 473 | 37.50 | 10.046 → 10.772 | 36.0 → 38.2 |
| Explosion A repeat | 475 | 33.33 | 10.444 → 11.173 | 34.8 → 37.7 |

Each display capture started about 0.5–0.7 s after the first observation and included time after the last poll. Within −1 to +3 s of each positive command, all 120 intervals were at most 33.34 ms. CPU uses 30 Present intervals per side excluding the preceding backend and diagnostic time. This includes other world work. The sample supports a repeatable, short-lived event. It does not test a busy firefight, confirm the rendered effect or measure GPU cost or audible delay. Both host scenario suites passed on the local CE input. All five trials closed cleanly, with the original profile, settings and reference checks unchanged.

**Audio cross-check.** In both `evt04` and `evt05` the stopped DirectSound stream installed its second seven-entry notification table without a seek, with eight buffers still in OpenAL. It kept the pull cursor at byte 0 or 12,288 respectively, while the shim restarted event numbering at 0. Across the two short sessions, 6,527 fresh writes reached the queue on the sixth pull in the first case, 6,182 on the seventh in the second. Both had one pending write overwritten during startup. The existing underrun counts stayed at 6 and 7 respectively. No source stopped. The local base IV code and 430 sampled waits on ten drives put WaitAny in the audio writer (`L_01211C10`). A notification selects the preceding slot modulo seven, ignoring a repeated index. This explains how the startup phase can persist. It does not by itself explain [later misses](#lab-wait-mask). Test a queue paced by OpenAL consumption against the same writer. Measure first-write lead, late writes, stops and time until mixer consumption separately. Keep the early misses in the record.

<a id="lab-wait-mask"></a>
## 26 December 2026 · Let the last outstanding event wake Main

**Question.** How much of the [worker traffic](#lab-training) do we actually need? Use a missing-event mask only for infinite event-only WaitAll. Register under all the same locks. After every wake check the complete set again before consuming auto-reset events. Keep finite deadlines, mixed-object waits, WaitAny and shutdown. An intervening reset may generate one early recheck. The hint never authorizes success. [Win32 semantics](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-waitformultipleobjects) and the [Wine waiter](https://github.com/wine-mirror/wine/blob/master/server/thread.c) informed this experiment.

**Build.** Experimental `bda002b` on top of `b325aeb`. The two isolated Lab builds differ in one compiler define for kernel32_shim.c. Only that object changed out of 39 compared and only libgta4recomp.so in the signed payload. The corrected [tail handling](#lab-mutex) produced byte-identical ordered output and ARM64 objects for this input (258 files and 257 objects). Default A `a480b3d` SHA-256 `454776a2174f0b467d070534ed1fac93abfdd0508f66bacba2aa0f5cc437e0ef`. B `9c8aa0c` SHA-256 `946f0b9b7b29724a09ded1407c902fd1a1bf41c73e244d3702d9c3a6b3e1d37e`. Mac peer waits including the 64-event case passed under ASan/UBSan and TSan with both settings. High, recording off, sleep, reserve, PS12, ordered, no PGO. Main runnable events below use the same positive-duration `R` states woken by 2004–06 within the process.

**Excluded attempt.** B ran first. The first A attempt `wait02` left the controlled world at 144.265 s near goal 2, x=1216.54 y=−146.61. `world-changed` combines several player, mission, pause and wanted checks. The exact branch is unknown. The full SurfaceFlinger collection includes time after the failure (2/5,100 over 49.9 ms, max 83.23 ms), so exclude it from the comparison. No rotation or lifecycle pause, audio stable at 6, 36.0 → 40.8 °C. Normal guest exit, original Lab preset restored, protected files unchanged. No post-exit settings export for this failed run.

**B then A.** The repeat `wait03` and `wait01` started within 0.3 °C. In control → experiment order Main wakes from these workers fell from **25.18 to 3.31 per display** (−86.8%). Time runnable before scheduling on those wakes summed to 0.782 → 0.058 ms per display, p99 per wake 318 → 112 µs. A worker can wake Main before the rest are ready. Removing those wakeups does not save that entire delay on the critical path.

| A → B | wait03 | wait01 |
| --- | ---: | ---: |
| Road m | 1,136 | 940 |
| Intervals over 49.9 ms / all | 0 / 5,102 | 0 / 5,101 |
| Queue to display p50 / p90 ms | 26.54 / 29.80 | 26.66 / 30.17 |
| CPU ms / estimated Mcycles per display | 66.02 / 95.20 | 65.00 / 94.54 |
| CPU ms at ≥2 GHz first 30 s / last 80 s | 11.35 / 0.00 | 9.68 / 4.15 |
| CPU6–7 share of Main / Render | 35.18 / 0.02% | 0.06 / 40.29% |
| Live SKIN start → peak °C | 35.6 → 40.8 | 35.3 → 40.4 |

Both at 30 FPS, p99 33.33 ms. No replacements, trace loss, pause, rotation, shader fallback or exit failure. Stable audio counters 7 / 6. 39 matched moving windows, no gaps over 49.9 ms on either side. Of 22 spatial pairs in 100–600 m, 13 also matched mean CPU and active GPU rates within 5%. **65.72 → 66.04 ms CPU, 96.07 → 97.12 Mcycles** there. Main and Render changed cores. Keep the wake reduction as a candidate. No demonstrated gain in application CPU, energy, heat or end-to-end delay. Require an independent order with a sustained build before adoption.

**A predictor to test on a fresh start.** Before adding `wait03`, checked the first and last two-second DMA reports in 80 available drive logs with a FoldDrive start, a CSV, at least 20 reports and a monotonic counter. Keep different revisions and failed attempts for this diagnostic screen only. Of 13 launches starting at **one**, 11 had further increases (+37 over 2,498 subsequent reports). In all other 67, no increase over 9,462 reports. Of the 35 in round two at that point, all six starting at one had later misses (32 in total). In two earlier instrumented starts (`wide01/02`) all 13 initial misses were for missing guest slices, no source stops. Test whether initial credits, notification order and write position leave a different lead until the next pull. Keep startup and gameplay separate. No claim about audibility.

<a id="lab-origin"></a>
## 26 December 2026 · Trace the buffer request through the missed display

**A real internal allocation.** In [the list experiment](#lab-slots) we could see memory increases but could not attribute them to graphics commands or image uploads. A Lab build of `7022644` pairs the separate secondary pool experiment for [DXVK command lists](https://github.com/doitsujin/dxvk/blob/19ed75f/src/dxvk/dxvk_cmdlist.cpp) `04a0f1a` with the [existing Vulkan binding report](https://docs.vulkan.org/refpages/latest/refpages/source/VK_EXT_device_address_binding_report.html). Record size, object type, pass and a monotonic timestamp on the recording thread, defer logging to submission, omit addresses. GPU memory increases below are positive steps, not retained bytes. Same offline IV High, clips off, sleep, reserve, PS12, ordered guest, aligned DXVK. Lab APK SHA-256 `c20698800587e28484a4e7da34e6f8b5e96e6100c65f43fc3905f6e9f3a3ace3`.

**Control origin01.** During the 170 s display window all 184 increments of exactly 128 or 256 KiB from dxvk-cs matched a unique callback at that size within 1 ms. Observed lag 2.9–80.7 µs, no lost records. All were internal (type 3). 115 of 129 at 128 KiB and all 55 at 256 KiB came while recording a secondary with four color targets, first format A2R10G10B10_UNORM_PACK32, depth D24_UNORM_S8_UINT. This identifies the recording scope, not the particular internal stream.

**Worst two gaps.** Both inside already used secondary buffers at index 6, both the four-target pass. Order-5 direct reclaim on dxvk-cs took 44.951 and 25.864 ms just before 128 KiB increases. All 11 and seven samples inside the respective intervals were at the Turnip allocation ioctl (`kgsl_bo_init+0xe8`). For #3992 the Present backend returned at previous display +25.21 ms. Queue followed at +52.74 ms. #3992 was replaced. #3993 appeared at +91.53 ms. For #5422 Queue came at +34.95 ms, shown at +58.31 ms. A separate 50.00 ms interval had no direct reclaim. The two stalls explain a specific failure mode. They do not account for every late frame.

**Separate pools, origin02.** Route matching found 36 moving pairs (same goal, within 10 m, 3 m/s and 10°). There were 1,834 → 1,835 display intervals, 3 → 1 gaps over 49.9 ms, 121 → 36 positive changes of at least 128 KiB and 33.53 → 11.00 MiB in positive GPU memory steps. Average command-thread time fell from 8.033 to 7.513 ms. Reclaim in the same windows took 93 → 98 ms. Over the whole display window 40/43 increases of 128 or 256 KiB matched a unique callback within 1 ms (1.6–240.3 µs). Of 41 callbacks, 34 were in the same four-target scope, 29 using the new pool and 5 on fallback. No reported record loss.

For #3987, command recording was in a reused buffer in the new pool. Direct reclaim (order 6) from previous display +5.56 to +97.60 ms took 92.04 ms including 91.18 ms of running time. All 22 samples were in the same allocation ioctl. The 256 KiB increment followed at +99.72 ms. The interval lasted 133.09 ms. Reusing a secondary did not prevent its internal storage from growing. Check whether the heavy pass can record with its working set already available. Include first-use time, memory, fallbacks and teardown.

**Reverse pair without callbacks or CPU sampling.** Keep scheduler, GPU memory, direct reclaim and display records. `origin03` and `origin04` used the same APK. Compare control → scene in both orders. The heavy pair used 251 Hz sampling and the binding report. Counts and durations for allocations cover successive Queue boundaries, including intervening replaced frames. CPU is scheduled application time per displayed interval.

| Run | Scene pool | Road m | Over 49.9 ms / intervals | Max ms | CPU ms | ≥128 KiB | MiB | Reclaim ms | SKIN start → peak °C |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| origin01 | off | 813 | 3 / 5,099 | 91.53 | 66.32 | 188 | 50.04 | 105.65 | 36.2 → 41.6 |
| origin02 | on | 940 | 1 / 5,101 | 133.09 | 65.32 | 48 | 13.97 | 99.49 | 36.1 → 41.6 |
| origin03 | on | 939 | 1 / 5,100 | 50.00 | 64.72 | 34 | 8.94 | 4.87 | 36.1 → 41.7 |
| origin04 | off | 939 | 1 / 5,100 | 50.00 | 64.03 | 199 | 47.36 | 51.92 | 31.2 → 39.5 |

On 41 matched moving pairs in the lighter comparison, 132 → 19 large increases, 30.52 → 5.08 MiB, 46.20 → 2.71 ms reclaim. Neither side had a long interval in these pairs. The two 50 ms gaps elsewhere had no reclaim on this thread. All four drives around 30 FPS, p99 33.33 ms, no surface changes, reset errors or reported trace loss. One replacement in origin01. Audio counter stable in the first three drives, 1 → 2 during origin04. No stated cause. Guest closed, settings restored and protected files unchanged each time. The light controls started 4.9 °C apart. Large growth fell in both orders. There is no consistent reduction in CPU cost, pauses or heat.

**Decision.** Leave this off. Compare the same pass with storage prepared before use. Look for fewer stalls over 25 ms inside reclamation, check for displacement to other passes and larger sizes, first use, retained footprint, missed or replaced displays and exit. Stop if it merely relocates the growth.

<a id="lab-profile-use"></a>
## 26 December 2026 · A real drive makes the next one cheaper on the CPU

**A–B–B–A.** The signed [control](#lab-alignment) and [profile-guided](#lab-training) build `d0e8f4990a096465e97cd1bc41754c54956bb2f99580c68ddfc5344709ba36b6` differ only in the game library. Both use `5cc0d0f`, the same ordered lift, O2 guest, native runtime ThinLTO and aligned DXVK. No counters in the timed builds. Same IV Lab slot, High, sleep, reserve, PS12, clips off, 190 s, unfolded Fold8 offline, USB power. The first control predates training and other experiments. Warm sections of 170 s, process CPU summed across threads per displayed interval. Clocks from Perfetto. Estimated cycles include scheduling and frequency variation.

| Run | m | CPU ms / Mcycles | Main / Render ms | CPU ms ≥2 GHz | Q→display p50 ms | >49.9 ms / intervals | Live SKIN start / peak °C |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| align01 A | 971 | 66.78 / 95.60 | 15.59 / 13.49 | 2.95 | 26.32 | 1 / 5,100 | 36.8 / 41.4 |
| use01 B | 939 | 62.34 / 89.65 | 13.72 / 12.80 | 6.87 | 27.52 | 2 / 5,101 | 34.7 / 40.3 |
| use02 B | 1,134 | 62.37 / 90.47 | 13.93 / 12.65 | 8.08 | 27.66 | 0 / 5,100 | 34.4 / 40.1 |
| align02 A | 925 | 65.44 / 92.86 | 15.41 / 13.44 | 4.69 | 26.85 | 0 / 5,100 | 35.5 / 40.6 |

**Signal and limits.** B cut CPU time by 6.64% and 4.69% against 2.01% between controls. Estimated cycles fell 6.23% and 2.57% against 2.88% A/A. Nine and 16 moving window pairs on the first 100–600 m matched within 10 m, 3 m/s and 5% on mean process and active GPU clocks. There, CPU cycles fell 9.19% and 3.30%, against 3.21% between the 11 matched control pairs. Adding Main and Render clock tolerances of 5% and placement within 10 percentage points on cores 6–7 left just six and nine pairs. Cycles fell 8.56% and 3.36%. Four A/A pairs differed by 4.94%. The second result is marginal. Both B runs spent longer at high frequency even though the CPU did less total work.

All four held 30.00 FPS, p99 33.33 ms without replacements. No new mixer misses during measurement. Exit, settings, slot and protected files checked, no orientation change or pause. B queued earlier relative to display. This alone cannot tell us button-to-screen latency. The tested route was also the training route. Keep PGO as a candidate. Try another scene with a different workload, then compare the strongest combination under sustained load before changing any default. No energy or cooling claim.

<a id="lab-training"></a>
## 26 December 2026 · Let one real drive guide the compiler

**Training only.** Used the existing [Clang IR profile workflow](https://clang.llvm.org/docs/UsersManual.html#profile-guided-optimization) and [llvm-profdata](https://llvm.org/docs/CommandGuide/llvm-profdata.html) on the [aligned control](#lab-alignment) and ordered guest code. The instrumented Lab APK `fea74ed00b09d1ece3eb18557b8aac436a19efe64d9567b0c31410b2307c9f7f` trained on one 190 s drive (`train01`, High, sleep, reserve, PS12, clips off, offline). SKIN 34.6→40.6 °C, no pause or rotation. The mixer counter moved from one to four. Clean exit yielded one 10,561,040-byte profile, checked against the exact APK, build ID and training recipe. The profile and game data stay private. Settings and protected files checked after restoring Lab. Do not compare the training run's timings.

**What the profile says.** 17,719 guest bodies executed. For the 256 instrumented chunks, matched Clang 19 IR counts on the two indirect branches back to the same parent block and checked their sums. At 8,133 active sites the fast path ran 1,108,805,264 times and the slow path 310,557,206 times. The recorded indirect target list alone omits slow calls. At 807 sites agreeing with an absolute PE import, zero hits and 161,525,728 slow calls, including 43.8M InterlockedExchange and 35.1M GetCurrentThreadId. The target must still be read on every invocation, including redirections.

**Why stop here.** A separate direct path for recognized imports reduced a synthetic NDK ARM64 call from about 71 to 50 instructions before the handler. Yet short and long chains on the Mac varied between −1.8% and +1.5% and the more aggressive version cost 6–15% extra. Across [four Fold traces](#lab-slots) the two slow dispatch functions together occupied an estimated 0.38–0.44 ms of self CPU per display at 251 Hz, including other kinds of calls. Leave the dispatcher alone. Revisit only if a broader change removes the work behind the calls.

**Power and pauses to check.** The same traces show much more activity than the number of job groups would suggest. Main became runnable from workers 2004–2006 **25.71 and 23.92 times per display** in the two controls and 25.09 in `align01` (same process, Perfetto thread_state, R with positive duration). Test [WaitAll](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-waitformultipleobjects) on infinite event-only groups. Track missing events without consuming them. Recheck the full set while holding all locks, as in [Wine's check and satisfy steps](https://github.com/wine-mirror/wine/blob/master/server/thread.c). Require at least half the wakes gone, with CPU, high clocks, display delay, exit and sound checked separately. For general heap merges look for at least 30% less repeated page advice and test actual Render stalls. For [Turnip](#lab-slots), pair the existing [binding callback](https://docs.vulkan.org/refpages/latest/refpages/source/VK_EXT_device_address_binding_report.html) with the kernel events and compare grouping secondary pools by scene with the unmodified selection. Measure performance again without the callback. These are screens. Counts alone never justify a change.

<a id="lab-cycling"></a>
## 26 December 2026 · A green light too short to detect a blocked road

**Reject the full route.** `long07` ran the [aligned Lab APK](#lab-alignment) for 1,260 s on the unfolded Fold8 offline with High textures, sleep, reserve, PS12 and Clip Capture off. It covered 3.658 km. At 595.9 s the car was still 135 m from goal 11 and then stayed within 0.29 m until exit. The signal alternated between about 15 s red and 10 s clear. The drive allowed 12 s after each red before checking for a blockage. It never even retried. The game kept running. Why the driver stayed there is unknown.

**Separate load from driving.** 39,590 successful Presents. In 1,241 s of display coverage at 60 Hz, 37,226 intervals averaged 29.997 FPS. The 99th percentile was 33.33 ms. 19 exceeded 49.9 ms, four exceeded 66.5 ms, four buffers were replaced. Worst 145.54 ms at 23.53 s near (973, −572), including 64.49 ms in the nearby Present. No scheduler trace. The mixer counter stayed at seven over 659 samples. SKIN 36.2→44.9 °C, status 2. CPU time rose from about 64 ms per display in the first two 204 s sections to 78–81 ms late in the standstill. Different work. No thermal comparison. Exit, settings, slot, reference 150 and protected profiles checked.

**Before the stop.** Compared with [long06](#lab-blocked) up to 3.658 km, 194 matched moving windows of 1.7 s at the same goal, within 10 m, 3 m/s and 10°, had 5→3 long intervals, 37.43→34.64% system CPU and 8.56→8.50 estimated GPU Mcycles per display. In seven moving 10.2 s blocks matching at all five positions, sampled process CPU fell from 72.20 to 62.49 ms per display, lower in all seven. One long interval in each set. APKs also differ in command alignment. This supports the [earlier CPU result](#lab-ordered) but cannot isolate it or establish sustained gains.

**Stop the test when travel ceases.** Both drive simulators reproduced a false success with the alternating lights. Both drivers now fail after the equivalent of three 26 s attempts continuously stopped in one place, even with no chance to retry. Keep normal light waits, the two non-signal retries and the 23 m target. Replaying the stop rule over 74 saved complete or failed logs flagged only `long07` at 674.03 s. The synthetic CE and reference drivers both reject the pattern and still accept the long light that clears. ASan/UBSan passed 13 drive and eight parked scenarios, including a separate run with the ordered lift's five actual CE thunks and synthetic endpoints after including the existing flag and register helpers. This protects experiments only. No driver or traffic changes in ordinary play.

<a id="lab-mutex"></a>
## 26 December 2026 · Correct failure results at two call boundaries

**Mutex ownership.** While measuring guest calls, found that [ReleaseMutex](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-releasemutex) returned success to a nonowner without releasing anything. Reproduced the wrong return on a second real thread. Use the existing ownership check under the object lock, return false with [ERROR_NOT_OWNER](https://learn.microsoft.com/en-us/windows/win32/debug/system-error-codes--0-499-) as in [Wine’s tests](https://github.com/wine-mirror/wine/blob/master/dlls/kernel32/tests/sync.c#L318-L320), or INVALID_HANDLE for closed or mismatched handles. The [wait test](checks/peer_wait.c) passed under ASan/UBSan and TSan, including the owner's subsequent release, recursion, a second release after unlocking and WaitAll / WaitAny. No new lock or polling.

**Flags.** The lift could drop the caller’s demand for ZF across a tail jump to a native replacement. The new synthetic test fails on `0ac9c79` and passes with [the fix](../tools/lift/gta4_lift.py) in `8866a33`. Also passed 36,000 randomized checks. Regenerated the private CE input with precise-ordered. All 258 files including 256 code chunks were byte-identical to the previous lift. Neither fix explains a measured pause.

<a id="lab-slots"></a>
## 26 December 2026 · Reuse by command-list position

**Fold8 IV Lab.** [Registered comparison](#lab-later) on the ordinary route. Experimental `f3b468a04` from [the aligned build](#lab-alignment), APK SHA-256 `13f657e71d52abc4d36860d049934f763b7531328a9b74c0a56f71129ca16ff2`, DXVK `325d5c3983e0bcc04b798b64f97e758877a68dec9733c76c15401792d4dd84b8`. Same High, Clip Capture off, PS12 centre, reserve, absolute sleep, [stock secondary passes](#lab-primary). B prefers a list returned from the same position in a previous frame. Only chooses among recycled lists. No new pools or forced waits. `fold-slot` off / on / on / off. At frame 4,096 the two B runs had changed 24,097 and 23,252 selections. Perfetto with 251 Hz app samples, GPU memory, scheduler, SurfaceFlinger and direct reclaim. Zero trace loss, clock drift ≤52 ns. No rotation or pause. Each row covers 170 s of a 190 s drive.

| Run | m | Large rises / all positive MiB | CS reclaims / total ms | Gaps >49.9 ms / intervals | Max ms / replaced | Median Queue to display ms | App CPU ms / GPU Mcycles per display | Live start → peak °C |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| slot01 A | 942 | 184 / 45.01 | 124 / 59.05 | 2 / 5,100 | 58.32 / 0 | 26.37 | 66.24 / 8.37 | 37.7 → 42.2 |
| slot02 B | 928 | 75 / 22.59 | 55 / 55.99 | 2 / 5,100 | 108.16 / 1 | 26.89 | 67.29 / 8.24 | 35.9 → 41.1 |
| slot03 B | 942 | 53 / 13.88 | 23 / 56.40 | 1 / 5,100 | 91.67 / 1 | 27.11 | 65.01 / 8.25 | 34.6 → 40.4 |
| slot04 A | 818 | 202 / 53.42 | 166 / 105.75 | 3 / 5,099 | 108.15 / 1 | 28.04 | 61.34 / 8.27 | 29.9 → 38.8 |

**Proxy passed.** Between successive displayed buffers’ Queue timestamps, count positive `gpu_mem_total` deltas ≥128 KiB from dxvk-cs. Include intervening replaced buffers. These events can aggregate smaller allocations. Matching 36 of 64 / 62 and 34 of 45 / 59 moving windows, A → B gave 93 → 33 over 1,835 / 1,836 intervals and 96 → 22 over 1,736 / 1,733 (−65% and −77% per interval). Total positive MiB 23.17 → 9.52 and 27.15 → 5.76. Mean command CPU ms 7.778 → 7.662 and 7.254 → 7.576. Whole-system CPU coverage failed in the matched slot04 subset. App scheduler data remained available. Matched long intervals 2 → 1 and 0 → 0. Both B maxima were outside the matches. All four complete samples held 29.99–30.00 FPS, p99 33.33 ms. The mixer counter stayed at 4 / 7 / 7 / 7. Clean guest exits, settings restored, original and reference checks passed.

**Why keep investigating?** A reclaim on dxvk-cs coincided with the largest or joint-largest gap in **every drive**. Against [the matching Turnip symbols](#lab-pool), 7 / 12 / 10 / 21 samples *inside those slices* were in `kgsl_bo_init+0xe8`. Order 6 in slot01 #5283, slot02 #2343 and slot03 #2155 took 29.46 / 47.67 / 39.90 ms before +256 KiB. The latter two frames were replaced. In slot04 #4893, order 5 ran from 5.60 to 88.17 ms after the preceding display, +128 KiB at 89.04, Queue at 90.98, display at 108.15 ms. The CPU Present had returned at 25.21 ms. The next frame #4894 was replaced. Identify what requests this memory before changing retention. No demonstrated pacing, energy or thermal benefit from selecting lists by position. Keep the experiment off.

**Other delays.** In slot01 #5280, Render waited runnable for 11.80 ms at priority 125 before Present. In slot02 #2369 it ran for 32.04 of 32.17 ms. Two samples in a DXVK Unlock copy, two in heap `madvise` under `L_00DBA290`. Separate these paths. Across all four runs, repeated symbol lookups appeared in 1,081 of 1,301 complete Render samples in the Present implementation.

**Next controlled comparisons.** Use [High](#lab-high), sleep, reserve and centre PS12. Fit an instrumentation profile to one drive and remove collection from the timed build. Try scalar grouping, profile-guided optimization and code layout independently on top of the [aligned control](#lab-alignment). Screen for at least 3% less application CPU time per display, above the [A/A spread](#lab-control), supported by scheduled cycles on matched road sections. A short screen can reject a candidate. Repeat promising results in reverse order and outside the training route. For the individual window-size lookup, look for a reduction of at least 100 µs in mean CPU time inside the backend Present and disappearance of the repeated lookup. Keep live size and recreation behavior. Track actual display gaps, queue delay, audio, thermal limits and memory along with cost. No route-specific promotion.

<a id="lab-afp"></a>
## 26 December 2026 · Hardware floating-point mode or fewer checks?

**Fold8, standalone.** Following [FEX's AFP work](https://fex-emu.com/FEX-2311/), checked [Arm's alternate handling](https://support.arm.com/documentation/111108/2026-09/Shared-Pseudocode/shared-functions-float) against the [current SSE result bits](../runtime/core/lifted_sse.h). Two isolated NDK 28.2 programs with synthetic inputs, O2, no fast math or contraction. No game code. The Fold reported HWCAP2_AFP, FPCR 0 on entry and 2 after enabling AH. For each of four rounding modes, both with and without flushing, compared 96 × 96 ordered operand pairs × four scalar operations in FP32 and FP64. Included infinities, signed zeros, subnormals, quiet and signalling NaNs. With AH and FIZ matched to the flush setting, all 589,824 results matched. In ordinary mode without repair, 116 differences per type per rounding mode without flushing and 325 / 296 with flushing. This checks our masked result policy, not all x86 instructions or exception flags.

**Cost.** Group an expression's NaN checks at its final result or use AH locally and restore the caller's state. Two and three operations per expression, 48, 96, 192, 384 and 768 scalar operations per call. Four paths in rotating order, two warm-ups and 13 measured rounds. Zero differences across 38,400 word comparisons. The grouped version beat both per-call mode switches in all ten median comparisons. At 192 operations and three per expression, the individual checks, grouped checks, AH with barriers and AH without barriers took 24.5 / 19.1 / 49.7 / 39.2 ns per call. Clocks varied across shapes. Verified FPCR and FPSR restoration, probe removal and protected device state after each. Prefer portable grouping. Revisit AH only for long arithmetic stretches with a safe boundary before native calls. No whole-game performance claim.

<a id="lab-later"></a>
## 26 December 2026 · A second mission on the ordered build

**Cold load and retry.** Same signed [`5cc0d0f` IV Lab APK](#lab-alignment), unfolded Fold8 offline, High textures, sleep, reserve, centre PS12 and Clip Capture off. m18 stopped on an activity check before launch. Verified the restored template and waited for idle. In m19 only the [new manual slot](#lab-first-save) was present. Saw the load confirmation, apartment and $25. Walked to the taxi depot, watched the dialogue and drove Roman’s car. The first attempt ended in vehicle damage. The game played the failure scene and returned control. Walked back into the mission, skipped the intro and reached Dillon Street. Answered the in-game call, warned Roman through the contacts menu and started the chase. Niko died. The game resumed outside the hospital with $23. **It’s Your Call remains incomplete.** No new checkpoint or autosave.

**Inputs and timing.** Used Android key events and test joystick events through the activity, including 42 command groups combining steering and throttle or brake. One guest start, no rotation or pause. 49,281 CPU Presents over 1,642.55 s, none failed or skipped. Four start-to-start gaps above 66.5 ms, worst 123.97 ms near the hospital transition. No display trace. Mixer underruns held at five over 821 reports, with no reported ordering, deadlock or OpenAL errors. No listening or physical controller test. Live SKIN 32.8 °C at launch, peak 44.7 °C at status 2. Intermittent frame previews and time parked rule this out as a sustained driving comparison.

**Shutdown.** The previous controller could still be attached when cleanup stopped the app. [Android can report this as a crash](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/services/core/java/com/android/server/am/ActivityManagerService.java). On this run the controller received its finish request only after the clean guest stop. It [returned](https://developer.android.com/reference/android/app/Instrumentation#finish(int,%20android.os.Bundle)) its own success marker and result code −1 before cleanup. Neither success depended on the save check. This does not resolve the cause of the earlier report. An Android graphics thread reported a shader/pipeline error at the first preview, as on m15. Check against a normal launch. Verified unchanged profile and manual slot, full Lab restoration, original settings and reference 150. Removed and verified removal of the temporary input package.

**Next experiment.** Keep A stock selection on the experimental DXVK, B fold-slot. Run A–B–B–A. On matching moving windows with equal goals, position within 10 m, heading within 10° and speed within 3 m/s, look for a 30% reduction of positive dxvk-cs GPU memory increments at least 128 KiB per presented interval in both orders. Also compare summed increments, direct reclaim, command thread cost, display gaps, queueing, CPU, GPU and audio across all windows. A proxy alone cannot promote the change.

<a id="lab-blocked"></a>
## 26 December 2026 · More CPU headroom, two incomplete High drives

**One source, one changed library.** Ran B then A on the [two signed builds of `9054e94`](#lab-ordered). Same Fold8 and copied IV Lab slot, High textures, Clip Capture off, stock road, absolute sleep, reserve and centre PS12 verified in both. The guest archives use O2 without ThinLTO or PGO. The native runtime uses ThinLTO throughout. Natural cooling and USB power. The first number below is live SKIN. No rotation or pause. Both drives were scheduled for 21 minutes.

| Run | Last route sample | End | SKIN °C start / peak | Display seconds | Intervals above 49.9 ms / all | Worst ms |
| --- | --- | --- | --- | ---: | ---: | ---: |
| B · long05, ordered | 484.10 s, 2.84 km | Road blocked, goal 8 | 36.5 / 43.1 | 479.400 | 3 / 14,382 | 83.23 |
| A · long06, original | 934.57 s, 5.92 km | Thermal stop, goal 19 | 36.7 / 45.0 | 928.204 | 12 / 27,846 | 191.21 |

**Different failures.** B stopped at (1732.92, 848.72) with no signal, within 2 cm of the [earlier stop](#lab-long) at recorded precision. Its best approach was 27.64 m from the goal. Two retries failed. A crossed at 22.38 m moving at 7.1 m/s. Keep the 23 m test. B closed cleanly. The guard stopped A at status 3. Its profiler ended 22 frames before the last route sample. After cooling, recovered the partial files and restored the Lab template. Both copies of the slot, the original profile, settings and build 150 passed verification. Neither attempt counts for endurance.

**Common path.** Both held 30.00 FPS, p99 33.33 ms. Over the first 2.84 km, 149 of 202 and 184 moving windows matched by goal, heading within 10°, position within 10 m and speed within 3 m/s. A → B, system CPU 38.30 → 34.29%, GPU 8.40 → 8.32 estimated Mcycles per display. Three gaps in 7,598 intervals and one in 7,599. In the separate 10.2 s process tick samples, only 9 of 25 moving blocks per arm matched at the midpoint. App CPU fell in all nine, 73.66 → 63.81 ms per display summed across threads. Requiring all five positions to match left just two blocks, 67.57 → 59.54 ms. Sampling boundaries differ by up to a fraction of a second. One pair, different stops, no heat or energy conclusion.

**Investigate.** A's 191.21 ms gap near goal 15 coincided with 166.76 ms before Present 23,991, only 12.19 ms of Render CPU and 0.16 ms in Present. No scheduler trace in this light run. A's VmSwap grew from 20.9 to 140.8 MiB peak, mostly several minutes earlier. B's stayed at 20.8 MiB through the shorter run. The audio counter stayed at six on B and rose from two at drive start to eleven on A. Retain the ordered build for the campaign, a repeat at High and a bounded trace near a large wait.

<a id="lab-reclaim"></a>
## 26 December 2026 · Direct reclaim on the graphics command thread

**Control.** Signed IV Lab experiment `26a275a`, SHA-256 `e8ec34e75a68739cc913cb650d471249df463e8a8485553aaa79a1846278c4ef`. Earlier code generation, [High](#lab-high), same slot and offline Fold. Clip Capture off, absolute sleep, reserve and centre PS12 verified. Direct recording and the navigation wake experiment were disabled. Recorded only the first 64 audio anomalies at most. [Android Perfetto](https://perfetto.dev/docs/concepts/buffers) rejected the first streaming configuration (wide01, zero bytes). The guest exited cleanly. The lab template and protected hashes were verified. Exclude that incomplete drive.

**wide02.** With bounded buffers, Perfetto reported zero data loss. 828 m, 30.00 FPS, 0 of 5,100 display intervals above 49.9 ms, max 41.67 ms. SKIN 35.8 → 41.7 °C, status 1. No rotation or pause. Six missing audio slices occurred during startup, none during the drive. Main had 144,171 switch samples, Render 14,906 and worker 2017 another 6,690. Found 67 worker sleeps in navigation search, totalling 672 ms. No paired Main lock wait in this sample. The single wake of Main by this worker lasted 9 µs in a different call chain. Keep the wake change disabled pending a matching caller.

**Memory.** 136 of 147 `mm_vmscan_direct_reclaim` slices ran on dxvk-cs. Total 34.80 ms, maximum 12.05 ms. For each end, find the next positive `gpu_mem_total` change on this thread. All 136 fell within 5 ms, 91 within 1 ms. The 136 mapped to 104 distinct increases, covering 43 of 45 increases by 256 KiB and 60 of 105 by 128 KiB. Only two reclaim ends had a subsequent positive change 5–10 ms later when repeating the search from +5 ms. The longest reclaim ended 3.45 ms before an increase by 256 KiB. The [earlier 100 ms gaps](#lab-primary) had no reclaim tracing. This association warrants testing allocation reuse, but cannot attribute those gaps. Check both events during a large gap and keep caller, GPU completion and driver build identifiable. No change to memory limits.

**Allocation size.** The Fold reports a 4 KiB page. Perfetto recorded `order=6` for all 43 associated increases of 256 KiB. For 32 of them the same thread next entered reclaim at order 5 before the increase. The other 11 had only order 6. All 60 paired increases of 128 KiB had only order 5. The 32 intervals between reclaims totalled 15.91 ms, maximum 3.08 ms. This fits an attempt to allocate a large contiguous block followed by a smaller one. The raw events contained only `order`. The zero flags in parsed slices cannot establish the kernel flags, and no compaction events were available. Check allocation counts, reclaim time and display gaps independently when testing command storage reuse.

<a id="lab-alignment"></a>
## 26 December 2026 · Align the next DXVK command after indexed draws

**A reproducible correctness defect.** IV sends indexed draws through DXVK D3D9. In the pinned 19ed75f allocator an array containing an odd number of 20-byte records could leave the next command aligned to four bytes when it requires eight. The [alignment test](checks/dxvk_cs_test.py) with the actual DXVK chunk failed at construction under Clang's alignment sanitizer on arm64 macOS. [D9MT #232](https://github.com/jdrly/d9mt/issues/232) and [PR #235](https://github.com/jdrly/d9mt/pull/235) describe the same class of failure.

**Fix `5cc0d0f`.** Align each new header to its type, leave inline records densely packed, and commit the offset only when the command fits. The test now passes after odd and even runs, a failed allocation, dispatch, destruction and reuse. Nine display clock tests and all 72 portable checks passed. Host verification passed 744 of 747 tests plus native probes, with the three private trace skips. Built the actual pinned Android dependencies and signed the local IV Lab APK `db9920aa9f88e7d4d83bb413c99514927ae76864cd3f7f3f8790317ccf7c0f9b`. Relative to [ordered Core](#lab-ordered), the two changed payloads are DXVK and the game library. Of 39 game objects, 38 match byte for byte. The JNI object's LLVM IR matches after substituting the recorded DXVK digest. No attribution to a stall.

**First Fold8 check.** The signed `5cc0d0f` build above, with the [ordered archive](#lab-ordered), the combined input and audio fixes, High textures, sleep, reserve and centre PS12 verified in IV Lab. Same copied slot and Clip Capture off. In align01, 970.8 m, 30.00 FPS over 170 s, p99 33.33 ms, one 50 ms interval in 5,100, no replacements. CPU 66.78 ms and 95.60 estimated Mcycles per display. GPU 8.19 estimated Mcycles. Live SKIN 36.8 → 41.4 °C, status 1. No increase in audio misses, no rotation or pause. Clean exit, settings, slot and protected files verified. With 15 moving windows matched by position, speed and CPU/GPU clocks on the 100–600 m stretch, ordered01 → align01 cost 96.24 → 97.96 estimated CPU Mcycles. Input and sound changed too. This is a compatibility check, with no speed gain attributed to the alignment fix.

<a id="lab-ordered"></a>
## 26 December 2026 · Register promotion and guest access order on the Fold8

**Experiment.** Compare [High](#lab-high) on `449e9bd` (A) with Runtime's `0ac9c79` (B) in A–B–B–A order. Same copied slot, Clip Capture off, private IV Lab, ordinary route, sleep, reserve, exact centre PS12, warm cache, guest O2 without PGO or ThinLTO, native runtime ThinLTO enabled. [CE lift](checks/lift.py) with `--promote-registers=precise-ordered` localizes guest state and orders guest memory operands in the generated C. It also retains loads when dropping a result, and stores stack data before publishing ESP. It does not implement full x86 memory ordering or reconstruct every register at a fault. Compare with the [ten-function attempt](#lab-ten).

**Build.** 22,545 promoted among 47,333 guest functions. 32,791 of 47,400 C function bodies including wrappers differed. The archive grew from 73,767,128 to 86,710,080 bytes. Of 13 APK payloads only libgta4recomp.so changed. B SHA-256 `ae33efd550b188bac73473a01a06a87ac8f863e1776009d22cdad142b3601a31`, native ID `1167f412357f5cf9607381cbd7538b23f990ade4`. Rebuilding with the option omitted reproduced all 258 generated files and 257 ARM64 objects byte for byte. Only the recipe-bound table member name changed in the archive. The [differential checks](checks/ce_precise.py) passed 16 kernels, 80 geometry cases, 80 stress cases and 27 decodes. They cover a small part of the game.

**Fold8.** Each launch drove 190 s. Use a contiguous 170 s sample of new displays. CPU time is the sum of running time for all Lab threads. Estimated Mcycles integrate Perfetto scheduler time at each reported CPU frequency. Both costs are per displayed interval. Each run held 30.00 FPS at p99 33.33 ms.

| Run | Route m | >49.9 ms / count | Max ms | Queue to display p50 ms | CPU ms / Mcycles | GPU Mcycles | Live start / peak °C |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A · quality01 | 826 | 1 / 5,098 | 50.00 | 27.29 | 73.55 / 106.73 | 8.403 | 36.2 / 40.8 |
| B · ordered01 | 727 | 0 / 5,101 | 37.50 | 26.68 | 65.81 / 96.05 | 8.396 | 36.0 / 40.7 |
| B · ordered02 | 1,126 | 0 / 5,101 | 41.67 | 27.28 | 66.57 / 96.31 | 8.182 | 35.5 / 40.4 |
| A · quality02 | 939 | 0 / 5,100 | 41.67 | 27.46 | 72.81 / 109.16 | 8.427 | 32.4 / 39.8 |

B used 10.5% and 8.6% less CPU time, 10.0% and 11.8% fewer estimated cycles than its paired control. The two A estimates differed by 2.3%. On moving sections between 100 and 600 m, 22 and 19 pairs of windows matched within 10 m and 3 m/s. Restricting mean app CPU and active GPU clocks to within 5% left 15 and 10 pairs. Estimated CPU Mcycles A → B were 106.78 → 94.78 and 108.93 → 99.13. No long intervals on these subsets. Windows share a run, so only two comparisons.

**Limits.** Workers 2004–06 together used 22.2% and 19.5% fewer estimated cycles, 2009 used 25.9% and 32.8% fewer. Main and Render switched places on CPU6–7 in the first pair. Main cycles rose 0.5% there and fell 10.6% in the other pair. Process time at ≥2 GHz moved in opposite directions, 4.40 → 5.48 and 11.90 → 6.71 ms per displayed interval. Starting SKIN differed by 3.1 °C in the reverse pair. The phone was on USB, traffic differed and the audio underrun counter stayed flat in each sample. No claim about energy, heat, stalls or response. No rotations, unexpected pauses or protected file changes.

**Next.** Keep the mode opt-in. Repeat at sustained load with [the input](#lab-pad) and [DMA](#lab-dma) fixes together in `9054e94`. Same DXVK, profile and markers. Compare default generation A (`23f2f7e4e67c51423302bd5c2eaad22e4eccaf32d919e7f7b3dbfa9078d02d55`) with ordered B (`dc9a06edfc3b56b3393ed3c0ea2047dfb70836421869f0e6a74b39e064436d68`). Only the game library changed. 72 portable checks, 743 of 746 host tests and native probes passed. Two A5 captures and one rate trace unavailable. Look for at least 5% less CPU time per display with no regression in cadence, audio, input, saves or stability. Keep separate results for unmatched starts and routes. Exercise the campaign before any default change.

<a id="lab-high"></a>
## 26 December 2026 · First drive with High textures on the ordinary route

**quality01.** Same Fold8, [combined IV Lab APK](#lab-combination), warm shader cache, absolute sleep, reserve and centre PS12 as comb01. Same copied slot, Clip Capture off. Only byte 584 of game.cfg changed (0 → 2), matching [vis03](#lab-visual) exactly. No surface, rotation or pause event after startup. 826 m. Independent launches with scheduler and FrameTracer. Restored Lab settings and verified protected data.

| Texture | >49.9 ms / intervals | New FPS | p99 / max ms | Queue to display p50 ms | CPU ms / Mcycles | GPU active ms / Mcycles |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Low · comb01 | 1 / 5,100 | 30.00 | 33.33 / 50 | 26.80 | 73.94 / 105.46 | 25.32 / 8.396 |
| High · quality01 | 1 / 5,098 | 30.00 | 33.33 / 50 | 27.29 | 73.55 / 106.73 | 25.33 / 8.403 |

Costs per displayed interval. High started at 36.2 °C live SKIN, peaked at 40.8, status 1. Audio counter stayed at 7. The 100–600 m section matched 21 of 30 and 35 moving windows within 10 m and 3 m/s. CPU time 77.92 / 74.72 ms, long gaps zero / one. Across the whole route, adding the same goal and headings within 10° gave 29 of 42 and 52 moving windows, GPU 8.31 / 8.37 Mcycles. Limited coverage. A single pair cannot establish equivalence or sustained cost.

**Decision.** Use High for the next comparisons. Check traffic, viewing distances and the full reference profile independently. Keep the Low control and the owner's graphics settings intact.

<a id="lab-primary"></a>
## 26 December 2026 · Slow Turnip allocations between displayed frames

**Reproduce the turn.** Start a 190 s drive on the approach to goal 5 (1,374.75 / 486.875 / 25.5). Rotate the same targets, retain the slot, car and camera. Keep these diagnostic drives out of the ordinary route series. Same [Lab settings as long04](#lab-21), Low textures, Clip Capture off, absolute sleep, reserve and centre PS12. Added FrameTracer, GPU process memory and CPU stacks at 251 Hz. Count time on the command thread (`dxvk-cs`) from the Queue of the previous displayed frame to the Queue of the next displayed frame. Include commands for any buffers replaced in between. Require the number of skipped IDs to equal the independently observed replacements.

**six01.** Local `d4e209378`, APK SHA-256 `8b6455195f5e74a6dfa030266e1fb7cac269a1c9d484a643527dbc73a11796ee`. 1,553.5 m, 3/5,099 gaps above 49.9 ms, 1 replacement. Live SKIN 36.3 to 41.9 °C. At 67.5 s of measurement (72.5 s of driving), the gap before 3,763 was 104.00 ms. Between those two queues the command thread used 91.00 ms of CPU (median 6.59), including 76.60 of the 76.66 ms from Present to Queue. GPU memory rose by 32 KiB at +26.72 ms. **21 consecutive samples** across +28.14 to +108.68 ms in `__ioctl` through [Turnip's allocation path](#lab-pool), `kgsl_bo_init+0xe8`, relative PC `0x4f7694`. Then +128 and +64 KiB at +110.26 and +110.76 ms. The queue thread released 64, 16 and 32 KiB 6.35–6.50 ms after Queue. The order fits [command stream growth](#lab-secondary). Sampling cannot time a specific allocation or tie a free to a particular handle.

**Change one decision.** Lab `ffb7e5548` with `1ae3a6d`, APK SHA-256 `9113b4b801ec9d970d259c1c7106234ddd0fe23e280af86bdb3226e3820a059f`, DXVK `9ebf1bcacadfbd5158fb34c4dd46e27f91a1d65406f57a1e6fb8da7e53959155`. A keeps the usual secondary command buffers. B (`fold-primary`) records directly for single-layer, single-sample depth clears with R32F, RGBA16F or four colour slots. Verified all three choices in both B runs. Keep other passes untouched. Each row represents 170 s. Positive process GPU memory deltas attributed to the command thread measure additions before frees. Sampling of ioctls is biased towards the slowest calls.

| Order | m | Intervals | >49.9 ms | Max ms | Replaced | CS increases / MiB | CS mean / max CPU ms | Queue to display p50 ms | Live start / peak °C |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| six02 A | 1,182 | 5,098 | 3 | 108.16 | 2 | 841 / 77.65 | 6.73 / 75.66 | 27.93 | 36.6 / 42.2 |
| six03 B | 1,347 | 5,100 | 4 | 50.00 | 0 | 571 / 52.66 | 6.98 / 26.13 | 26.84 | 36.8 / 42.1 |
| six04 B | 1,564 | 5,100 | 2 | 66.62 | 0 | 587 / 41.91 | 6.74 / 17.09 | 27.63 | 35.2 / 41.9 |
| six05 A · excluded | 1,549 | 5,099 | 4 | 91.55 | 1 | 1,086 / 86.51 | 6.81 / 74.28 | 27.45 | 36.6 / 42.1 |
| six06 A | 1,352 | 5,101 | 0 | 41.67 | 0 | 699 / 60.86 | 6.81 / 19.95 | 27.53 | 36.4 / 40.9 |

**six02.** All three long intervals included groups of 16, 6 and 11 samples at that same Turnip allocation call. Each ended in +256 KiB followed 7.4–9.2 ms later by −128 KiB. Frames 4,980 and 6,612 were replaced. Counting only the last Queue interval for visible frames 4,981 and 6,613 would miss the costly work. At 5,060 there were no other memory changes from 1 ms before the previous Queue until 105 ms after this one.

**six04.** The 66.62 ms gap at frame 2,964 involved a different wait. Of 49.77 ms before Present, Render spent 39.20 asleep until Main woke it. Main was asleep at the start of the interval and waited another 25.67 ms for worker 2017. Two worker sleeps overlapped the wait for 9.22 and 10.05 ms. Worker CPU samples at −4.23, +11.71 and +23.66 ms fell in the [pedestrian search](#lab-navigation), `L_0174D6A0`. Need switch stacks to identify what Main waited for on this occasion. Keep the lock intact.

**six05.** Restoring A brought back a 91.55 ms gap (3,406) with 17 allocation samples and a single increase of 256 KiB. At 3,433 a gap of 66.62 ms coincided with nine samples during a sequence from 16 to 256 KiB. No command thread interval above 25 ms coincided with a long display gap on B. In six03 one reached 26.13 ms with no missed display.

**Moving sections.** Match windows in order within 10 m, 3 m/s, 10° and the same target. Align allocation and CPU totals from Queue to Queue, including replacements. A → B in each comparison.

| Pair and overlap | Intervals | >49.9 ms | Positive MiB | Increases ≥128 KiB | ioctl samples | CS mean / maximum ms | GPU Mcycles per display |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| six02 / six03 · 65 of 73 / 72 | 3,313 → 3,311 | 2 → 2 | 70.52 → 39.38 | 257 → 147 | 116 → 62 | 6.88 / 75.66 → 6.89 / 20.11 | 8.31 → 8.37 |
| six06 / six04 · 62 of 76 / 89 | 3,160 → 3,161 | 0 → 2 | 51.77 → 34.43 | 182 → 120 | 60 → 61 | 6.76 / 19.95 → 6.81 / 16.46 | 8.34 → 8.37 |

**Exclude six05 from comparisons.** The app reported two orientation changes at drive times 154.13 and 156.03 s. Both sent a surface change at 2040×1540. The fourth gap of 50 ms coincided with the first turn. No pause, preset change or process restart. The two slow allocation events above occurred around 55 s, well before either turn. Retain the raw outcome for diagnosis. Repeated A as six06 after a separate [texture trial](#lab-high). Verified one 2040×1540 surface, no rotation and no pause in each retained run. The two pairs were independent launches with an intervening test before six06.

**Decision.** B cut new bytes by 44% and 33.5% on matched stretches, with smaller worst command thread intervals in both orders. Yet **the repeated A drive had zero long gaps**. Mean command CPU and GPU cycles did not consistently improve. Traffic and starting temperatures varied. Keep B selectable in Lab. Try lighter tracing and high textures before spending more time on driver memory management. All six launches had clean exits, unchanged slots and verified restoration. All five on the same APK had zero reported trace loss, median request lead 6.25 ms and no increase of the audio counter during the drive.

<a id="lab-visual"></a>
## 26 December 2026 · M1 visual check against reference 150

**Matched daylight view.** Personally compared the Hove Beach crosswalk, storefront and road surface on the [same Lab APK](#lab-combination) with archived Winlator 150 frames w1 and w2. Their original comparison tables match the [archived evidence](evidence/README.md). The reference had the same graphics settings in all four archived runs. Both rendered at 2040×1540. Copied slot, same outdoor location and viewing direction. Reference clock 12:52, Lab menus 12:59 and 12:56 after the captures. Street traffic, animation and cloud shadows varied. Used stock PS12, absolute sleep, no reserve, Clip Capture off. No screenshot was taken during performance measurements.

| Lab launch | Textures / filtering | View / detail / traffic in menu | Reflection / water / shadows | Menu estimate |
|---|---|---|---|---|
| vis01 · fresh Lab graphics | Low / 2× | 17 / 9 / 11 | High / Very High / High | 393 / 4,084 MB |
| vis02 · reference graphics | High / 16× | 25 / 31 / 40 | High / High / Medium | 720 / 4,084 MB |
| vis03 · only texture quality changed from vis01 | High / 2× | Unchanged in file | Unchanged in file | Not sampled |

The first two rows are observations in the game menu. Three other display fields in the reference (4/8/6) returned to 5/5/5 by exit. The seven graphics differences persisted. Visiting the pause menu also rotated Lab's ProfileSettings and its backup. Restored the exact known Lab template from a verified duplicate after vis01. Used disposable copies for vis02 and vis03. Settings, slots and protected files checked after each test. No reference installation was launched or changed.

**Finding.** On the same street, vis01 loses grain, paint wear, brickwork and lettering. Changing **only texture quality** in vis03 recovered all four. Confirmed the single-byte difference from vis01 after exit. As a secondary check, mean absolute luma difference between adjacent pixels in the same near-road patch (x 610–839, y 1,410–1,589 on the 2448×1848 display) was 0.33 on both vis01 captures and 1.83 on both vis03 captures. Vis02 gave 1.85 and 2.04. This measures local detail only.

At the reference graphics settings, the skyline, wires, shadow placement, curb and car highlights looked broadly similar. Some shadowed areas appeared darker on Lab. Near detail improved more than the receding road with 2× filtering. No matching 150 camera for the specific parked-car observation. Stills cannot qualify motion, wet reflections or exact colour. The evidence explains the sampled blur without establishing a regression or why a fresh profile chose Low.

**Decision.** Keep earlier low-texture controls reproducible. Measure High on its own and the full reference graphics block separately. Compare optimizations within a profile. No forced changes on launch.

<a id="lab-dma"></a>
## 26 December 2026 · Preserve a playing DMA buffer and guarantee progress

**Host reproducer.** In [the DirectSound shim](../runtime/audio/dsound_openal_shim.c) another Play could rewind an active OpenAL source. [DirectSound](https://learn.microsoft.com/en-us/previous-versions/windows/desktop/mt708933%28v%3Dvs.85%29) allows updating the flags without a restart. Another call, SetCurrentPosition at byte 7,167 of a 7,168 byte stereo buffer, left less than one frame. A due pull could keep the audio lock indefinitely without consuming bytes. Align to the preceding complete sample frame as in [Wine](https://github.com/wine-mirror/wine/blob/master/dlls/dsound/buffer.c#L491-L513) and leave the pull loop if there is no progress.

The [synthetic test](checks/dma_play.c) uses OpenAL Soft 1.24.3 loopback. Three repeat pairs with ASan and UBSan gave a Play offset of 384 → 0 before, 384 → 384 after. Pause via Stop followed by Play also kept 384. Seek landed at 7,164 and the final four bytes were consumed. A missing queue slot preserved the fresh data. 72 portable checks, 742 of 745 tests and the native suite passed. Three optional traces were absent. This test needs a separate [OpenAL Soft build](checks/README.md).

**Do not generalize to [long04](#lab-21).** The counter alone cannot tell which audio deadline was missed. A synthetic delayed retry reduced silence under short delays but delivered stale data during longer stalls. Checking the stopped state ahead of submissions could lose a fresh buffer in a different mixer interleaving. Dropped both. Check scheduler gaps on the mixer, DMA and guest audio workers before changing queue depth or priority.

<a id="lab-21"></a>
## 26 December 2026 · First complete 21-minute IV drive on the combined build

**long04.** Same [Lab APK, two switches and Fold8 setup as comb01](#lab-combination). Lighter observation with 730 contiguous SurfaceFlinger windows and FoldProfiler. From a separate launch, drove **8,270 m in 1,260 s**, reaching 26 goals. All 39,553 process Presents completed. Clean exit. Slot, original settings, protected packages and files verified. Absolute sleep active, reserve from frame 31. All 598 periodic PS12 reports through draw 38,208 selected centre. No forced fallback.

| Measured driving | New FPS | Display intervals | p50 / p95 / p99 ms | >49.9 / >66.5 ms | Worst ms | Replacements |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,240.99 s | 29.999 | 37,229 | 33.33 / 33.33 / 33.33 | 33 / 5 | 149.68 | 1 |

**0.89 long gaps per thousand**, all isolated, 862 ms excess above 33.33 ms on those gaps. The replacement coincided with the 120.62 ms gap at 325.72 s. Two larger gaps at 614.52 and 1,048.07 s followed request steps of 141.89 and 127.90 ms. Near them Render spent 140.33 and 126.79 ms before Present 20,256 and 33,263 with just 23.00 and 15.06 ms of thread CPU. Similar to [long03](#lab-continuous) in two more districts. No exact frame join or scheduler evidence on this drive. Test the first cluster near goals 6–7 with stack sampling and check the later non-CPU spans separately.

**Margin.** Live SKIN 35.8 °C at start, cached 37.8. Peak **44.8 °C**, status 2. GPU 8.643 estimated Mcycles per display, 25.65 active ms at 337 MHz. No valid energy measurement. RSS went from 1,382 to 1,741 MiB in the first 204 s and to 1,866 MiB at the end on a changing route. Swap stayed at 20.8 MiB. The DMA underrun counter rose from 1 to 15 across 658 reports, queue depth 8–10. No ordering, deadlock or OpenAL errors reported. Audible impact unknown.

**No causal heat claim.** The previous run stopped hot. Through 5.82 km shared with long03, matching moving windows in order within 10 m, 3 m/s, 10° and the same goal kept 315 of 388 and 400. Long03 had 4/16,073 long intervals and long04 had 10/16,060. GPU active time 25.60 and 25.59 ms. Traffic, timing and builds differ. Only one session meets the duration target so far. Check the baseline quality, audio and a repeat on the selected configuration before [acceptance](../RECOMP-PLAN.md#sustained).

<a id="lab-combination"></a>
## 26 December 2026 · First combined trial on the ordinary IV Lab build

**`449e9bd86`** combines Graphics' `50f0474`, Performance's `cab5470` and the [packet fix](#input-snapshot). Lab APK SHA-256 `072ad5ddeab875337267a9ac7909427d8e784de52bc412a14664450161497743`, DXVK `f042f576cf85`, Turnip `bea4a64ad6bf`, same guest archive as [M1](#lab-control). No diagnostic GPU build. Same offline Fold8, unfolded, brightness 1, USB attached. Use Clip Capture off, worker wake on and absolute sleep. The empty Lab-only `fold-reserve` marker aims for a fixed 6.25 ms request lead and allows Render another 2 ms. `fold-ps12` selects the exact [centre sample](#lab-blocks) when the shader, constant and bindings agree. Both switches are off by default. Exit the process and remove each marker to restore its control.

**[comb01](evidence/lab-drive.csv).** Fresh drive, both enabled. Active from frame 33 for pacing. All 96 periodic shader reports through draw 6,080 selected centre with c79.w exactly one and no forced fallback. Live SKIN 36.3 to peak 41.2 °C, status 1. In 170 s, 30.00 displayed FPS, one gap of 50 ms in 5,100 intervals. No replacements, DMA counter unchanged. Clean exit, slot, settings and protected files verified. The one miss at buffer 1751 followed 37.05 ms between the last backend return and Present. Its buffer became ready 9.25 ms after the nominal display time.

Request lead 6.253 ms, Queue to display p50 **26.80 ms** against 31.01 and 31.46 ms on M1. CPU 73.94 ms and 105.46 Mcycles per display. GPU 8.396 estimated Mcycles per display at 331.6 MHz, 25.32 active ms. The route covered 713 m. This checks activation and coexistence. The single drive cannot attribute gains to individual changes, measure input response or establish energy savings. The new Lab settings and previous Winlator controls differ. Compare quality at the [M1 visual check](../RECOMP-PLAN.md#graphics).

**Host.** 72 portable checks, 742 of 745 tests and the native suite passed on the combination and again with the [joystick change](#lab-pad). Three private trace replays were unavailable. Separate `72e27e5` Lab APK SHA-256 `8d5e0cbe3d47e1d8cc04c0d76de7b87cea1666d97fa369deae4cf8d0d242df28` linked all 27 JNI methods with matching descriptors. It was not the APK used for comb01.

<a id="lab-pad"></a>
## 26 December 2026 · Deliver a joystick sample together

The [packet fix](#input-snapshot) still allowed a poll between the separate stick, trigger and hat updates from a single Android event. Pass [one MotionEvent](https://developer.android.com/games/sdk/game-controller/controller-input) through one [JNI call](https://developer.android.com/ndk/guides/jni-tips) and update all its fields under the existing lock. Keep trigger ownership, noise filters, hysteresis, button edges and D-pad ordering. Increment the packet once per accepted motion, including a repeat. Individual key events remain separate.

**Host only.** A synthetic replay through Kotlin, JNI and C accepted 1,835 motions among 2,451 events. JNI calls for those motions fell from 10,772 to 1,835. On a poll at the first unlock, incomplete first-pad states fell from 1,520 to zero. End states, DirectInput, FIFO events and trace values matched. Rapid alternating samples gave 314,006 mixed observations in 600,000 reads before and zero after. This is a stress case. It cannot estimate a player's error rate or explain a missed turn.

The [deterministic regression](checks/xinput_packet.c) failed 12/12 with the split writer and passed 12/12 with the change. Core's first separate compile omitted `GTA4_FOLD8_CE` and tested another stick response curve. With the CE flag and a one-increment check, five repeats each passed ASan/UBSan and TSan. Exercise the new path on a later campaign build. No physical gamepad or latency claim.

<a id="lab-ten"></a>
## 26 December 2026 · Ten CPU hot functions on the common build

[Earlier sampled driving](#lab-navigation), drive12, 87,526 process samples. Ten collision and sound routines accounted for 8,415 direct samples, including 4,786/15,361 on three physics workers and 3,586/7,345 on the audio worker. Only 43/21,793 on Main and none on Render. Expect a possible reduction in CPU work. Whether another thread finishes sooner depends on what waits for it.

**Mac.** Local `e451a57e6` combines `449e9bd` with Runtime's `2831852` and an opt-in selective register promotion. Fresh generation from the same private input changed exactly 10 of 47,400 function bodies including wrappers. Checked 47,333 guest functions in 257 objects, NDK 28.2, -O2, PGO and ThinLTO off. Across 16 synthetic paths the dynamic ARM64 instruction count went from 23,778 to 18,031. ADPCM fell from 1,879 to 818 while unpack rose from 70 to 86. The 80 stress, 80 geometry and 27 decode comparisons passed. Runtime's additional fault tests found a changed access order in `plane` and 13 new ESP differences across 97 interrupted stack boundaries. Do not select this mode for users. Correctness under faults is unresolved.

The first package comparison assumed both training IDs would match. PGO is off. Each ID must equal its own archive signature. Verified both with the existing PGO reader, the source and artifact hashes, identical build options and all 13 packaged payloads. Only `libgta4recomp.so` changed. Lab APK SHA-256 `1995c8b624215ceb91bd1a691c2116cc4ad386228754f07dacb82452e3aaa953`. Test alongside the unchanged guest in a disposable profile only if it can inform a safer general mechanism.

<a id="lab-shortcut"></a>
## 26 December 2026 · Enter the expensive district early

**near01.** Local experiment `5a297ff09`, Lab APK SHA-256 `e1c7be49594c483624e71584b0243de4bb1ac684b97b9435b8d037f4498d6985`. [M1 conditions](#lab-control) except the diagnostic vehicle starts near the position at 664 s of [long03](#lab-continuous) and targets its goal 15. The campaign and normal route do not use this change. Travelled 1,498 m, reached goal 17 within about a minute. Sampled 170 s, 30.00 displayed FPS, p99 33.33 ms, two gaps above 66.5 ms in 5,100 intervals. Live SKIN 36.4 to peak 41.2 °C, status 1. No replacements. Clean exit, settings, slot and protected files verified.

**Different misses.** Goal 17 had 0/2,016 long intervals here and 11/1,885 late in long03. Counted by nearest drive record. Over goals 16–18, 50 of 62 and 66 moving windows matched within 10 m, 3 m/s, 10° heading and the same destination. They had 1/2,551 and 4/2,547 long intervals. Coverage, camera, heat, shader, clock and start history limit the comparison. A short drive cannot substitute for late-session validation.

**Before Queue.** At 10.5 and 138.2 s, display gaps of 66.62 and 70.78 ms. Render used 11.10 and 10.43 ms before Present. Present to Queue took 52.48 and 55.25 ms. In that time `dxvk-cs` ran for 52.43 and 53.45 ms, recreating the [earlier pattern](#lab-road-sleep). The DMA underrun counter advanced from 1 to 4. Only the first increase was in a two-second sample containing one of these gaps. No stack or allocation events in this trace. Repeat this entrance with both enabled to distinguish recording, memory and pipeline costs.

<a id="lab-control"></a>
## 26 December 2026 · M1 control on the Fold8

**One signed [0d9bc27 Lab APK](#lab-r2)** completed the [opening mission, isolated cold loads and suspend/resume](#lab-first-save) and two independent warm drives. Same offline phone, unfolded, brightness 1, USB attached, 60 Hz layer, 30 FPS limiter, stock shader, absolute sleep, worker wake, Clip Capture off. Both drives used the same copied control slot and settings. Fresh processes, 190 s route, 100 consecutive 1.7 s windows each. FoldProfiler, Perfetto scheduler and SurfaceFlinger FrameTracer. No reported trace loss. Every fence timestamp matched a display sample within the measured clock offsets. No buffer replacements. Each process exited cleanly. Template, settings, original trial and reference 150 checks passed.

| [Control](evidence/lab-drive.csv) | Live SKIN at launch / end of sample / peak °C | Intervals above 49.9 ms | Queue to display p50, ms | CPU ms / Mcycles per display | GPU Mcycles / active ms per display |
| --- | --- | --- | --- | --- | --- |
| r2road03 | 35.4 / 40.9 / 41.0 | 1 / 5,100 | 31.01 | 74.36 / 108.50 | 8.827 / 25.61 |
| r2road04 | 34.9 / 41.3 / 41.6 | 1 / 5,100 | 31.46 | 75.66 / 109.23 | 8.991 / 25.85 |

Each measured 30.00 displayed FPS, p99 33.33 ms and maximum 50.00 ms. At frame 5689 in r2road03 the buffer and request were 14.72 and 2.49 ms early relative to the preceding display plus 33.33 ms. Latch was 4.41 ms late. At frame 5180 in r2road04 the buffer was 7.80 ms early, request 0.51 ms late and latch 8.76 ms late. Neither observation establishes why the latch missed. No Render off-CPU span exceeded one refresh. The audio counter stayed at 6 and 7 respectively. Peak thermal status 1. The idle rumble thread slept near 50 ms **3,392 times in each run**. Removing all its scheduled CPU time could save only 0.0085 ms per display here. Defer that change unless wake costs matter separately.

**Variation.** The car covered 939.5 and 724.4 m. The planned 100–750 m comparison rejected the shorter trajectory. Exploratory 100–600 m comparison at 10 m and 3 m/s tolerances matched 25 of 38 and 33 moving windows. CPU time per display was 74.38 and 75.13 ms there, no long gaps. Full-run CPU time differed by 1.8%, estimated CPU cycles by 0.7% and GPU cycles by 1.9%. This pair does not bound variation across startup phases, traffic, weather or hot sessions. USB power leaves energy unknown.

**M2.** Keep both controls. For new comparisons use the same warm sample, a 100–600 m moving section and whole runs. Keep 10 m and 3 m/s thresholds. Report unmatched runs separately. Check actual start temperatures and display phase. Try the ordinary Lab combination on the road and at sustained load, then isolate shader and pacing effects. Look for at least 5% fewer GPU cycles for the exact shader and at least 4 ms less median Queue to display for pacing, in both orders. Reject a deterioration past the [sustained limits](../RECOMP-PLAN.md#sustained) or a reproducible loss of response, stability, sound or visual fidelity. The latter still need independent checks. No change to defaults.

<a id="lab-first-save"></a>
## 26 December 2026 · First IV mission from an empty slot list

**m15.** Same signed [`0d9bc27`](#lab-r2), stock shader and clock, absolute sleep, Clip Capture off. Started with no save files in a disposable copy of the Lab profile. The previous Lab template was kept separately. A temporary offline Android instrumentation package targeted only Lab. It sent keyboard and [joystick events](https://developer.android.com/games/sdk/game-controller/controller-input) to the game's normal input handlers. No scripted mission state, teleport or FoldDrive. This run predates [the input snapshot fix](#input-snapshot).

Observed the new-game text, **The Cousins Bellic** and the drive from the docks. Saw the controller prompts and a response to trigger and steering changes. The first drive tipped the car near the ramp. After the passenger was left behind the mission restarted at the docks. Used keyboard and analog controls, followed the route into Hove Beach and stopped on the destination. Saw the arrival scene, apartment tutorial, $25 and the R icon. Used normal cutscene skips. The game created `SGTA412`. Subsequent movement worked. Verified one mission and 1,982,878 bytes after exit.

At 1,001 s, peak SKIN 44.2 °C, status 2. One guest start, 29,736 CPU Presents, no skipped or failed ones, no two-second interval. The mixer counter stayed at six over 495 samples. F10 returned and the app logged a clean stop. As on [m10](#lab-campaign), Android reported the instrumentation process crashed on exit. This is a limitation of that run. Removed the test package before both cold loads.

**m16.** New process. Only the new `SGTA412` was present. A successful load message, the apartment and $25 were visible after 62 s. Walked back to the bed, used F and confirmed an empty manual slot 1. After the save indicator cleared, the game returned control. The original autosave stayed byte-identical. `SGTA400` was new and distinct from both the autosave and the earlier trial slot. One mission, 1,982,878 bytes, peak 39.4 °C at status 0.

**m17.** Third independent launch with the new manual slot alone. Apartment and $25 visible at 69 s. Walked through the door to the landing, returned to the launcher for a planned 65 s and resumed. Native pause to resume took 67.03 s including transitions. AAudio stop and successful start, same guest process, same landing, then walked back through the door. One pause pair. Peak 38.3 °C at status 0. No slot change. Both uninstrumented launches closed cleanly. The mixer counter stayed at seven over 64 samples in each. We did not listen to the output.

Verified the three entry and exit manifests and the restored settings and template. No transient slot files. The solo slot, visible load result and input response establish the loads. The log does not identify a file read directly. No physical gamepad, fold transition, full touch coverage or later mission claim. These launches cover the first mission and its two cold loads on one APK only.

<a id="lab-r2"></a>
## 26 December 2026 · IV Lab on the atomic Present counter build

**Separate installation.** `0d9bc275e`, signed Lab APK SHA-256 `63b3ee045efbc39f55ce99bf1b517e19ee97ea94ffc58f34fda0590f0f0093d1`, DXVK `9251f1732e19`, pinned Turnip `bea4a64ad6bf`. Same offline Fold8, unfolded, brightness 1, USB connected, 60 Hz. Original application, 13 profile files, reference 150 and its 18 files, and owner settings still matched the [previous session](#lab-finish). Started with Lab and the test runner absent. Verified all 5,017 files, provisioned only the disposable slot and test preferences. IV, stock shader, Clip Capture off, absolute sleep, default worker wake. No Samsung game category, ADPF or alternate clock.

**Initial failure.** I omitted the [original PC dependency](../docs/build.md) in the new installation. r2road01 timed out before the menu. r2init01 showed Social Club code 1. Both closed cleanly. The unmodified, fingerprinted dependency from the owner's PC installation restored the launch. Neither startup counts as gameplay.

**First successful launch, r2road02.** Loaded the apartment and completed the 190 s drive. In the 170 s sample, 5,101 displayed frames matched the SurfaceFlinger trace, with 5,100 intervals at 30.00 Hz and zero gaps above 49.9 ms. Maximum rounded to 33.33 ms. Median request to display 14.37 ms, queue to display 36.83 ms. These are parts of response time. CPU 71.38 ms and 114.62 estimated Mcycles per display. GPU 9.041 Mcycles at 349 MHz, 25.92 ms active. Live SKIN at startup 29.1 °C compared with cached 37.9 °C. Peak 38.6 °C, status 0. Mixer counter stayed at six over 123 samples. Clean F10. The game created three profile files matching the earlier Lab template exactly. The copied slot and preset matched. Keep this cold initialization out of paired results because its entry profile and temperature differ.

<a id="input-snapshot"></a>
## 26 December 2026 · A consistent controller reading

The Android event writer updated the axis and packet under the input mutex. The [XInput reader](../runtime/input/sdl_rp6_input.c) used that mutex for axes and then read the packet number after releasing it. [XInput](https://learn.microsoft.com/en-us/windows/win32/api/xinput/ns-xinput-xinput_state) lets callers skip processing when the number repeats. [Wine](https://github.com/wine-mirror/wine/blob/master/dlls/xinput1_3/main.c#L98-L116) keeps a state and its packet number together. Sample both under the existing lock. No extra lock or change to steering curves.

Mac, CE Android code path, [one injected event](checks/xinput_packet.c) immediately after the reader unlocked. At `f8278c2` the caller observed packet 2 with full right and then packet 2 with full left. Making the number atomic alone left the error in 12/12 deterministic repetitions. Taking a single snapshot passed 12/12. With concurrent updates, ThreadSanitizer reported the original race 12/12 and the fix 0/12. A second build by Core reproduced the mismatched pair and the race 5/5 before and 0/5 after, with 125,000 reads per trial. Neither test measures the phone. Changes to different axes can still arrive through separate calls. Packet increments on repeated inputs and desktop controller behavior remain separate questions. No evidence that this race caused a failed mission.

<a id="round-one"></a>
## 26 December 2026 · What to change after the first round

At `869c2bd`, [42 recorded short drives](evidence/lab-drive.csv) helped find a [real foreground freeze](#query-overlap), an [exit wait](#lab-exit-default) and the limits of [active waiting](#lab-road-sleep). [Save recovery](#lab-save-retry) now has both fault and device evidence. We left the hardest outcomes late. None of the [three long attempts](#lab-continuous) completed the route. Two stopped at the thermal limit. The [first mission](#lab-campaign) still lacks a full fresh save and restart. Without these outcomes, local savings are insufficient for a new default.

Round two reuses the same three worktrees and one device operator. Change the steering method. Make a short path to the expensive section, test the strongest combination early and reject a faster average if response, worst frames or heat get worse. The [within-drive PS12 comparison](#lab-blocks) was more informative than repeated launches with changing clocks. Use an ordinary build, a sham switch and an independent sustained check where applicable. Keep costly instrumentation for a specific unexplained failure.

<a id="lab-finish"></a>
## 26 December 2026 · Fold8 handback

The original IV application and reference 150 remained installed. Confirmed the signed disposable Lab build, its stopped state, separate UID, original test profile and private file inventory before removal. At 15:56 UTC both Lab packages and the disposable external directory were absent. The protected APKs, 13 profile files, 18 reference files and owner settings matched the initial checks. [Samsung and Android settings](#lab-booster) were restored earlier. The shared reservation was released with no pending handoff. No publication.

<a id="present-counter"></a>
## 26 December 2026 · cross-thread frame number

While checking the [long interval](#lab-continuous), we found a separate race. Present incremented `g_d3d9_frames` atomically while the polling getter performed a plain read. The existing [native test](checks/present_runtime.c) now reads during a second thread's Present, verifies the joined value and checks for zero after shutdown. On Mac, `python3 -B fold8/checks/present_test.py --thread` reproduced a ThreadSanitizer race in the real Present hook before the fix. It passed after `0d9bc27`. Use the same relaxed operations for the count, including reset, and sample once for both telemetry averages. The count advances at entry. It does not publish other frame data or guarantee a consistent snapshot of unrelated counters. No attribution of the 133 ms interval to this defect.

**Mac arm64 15.7.9.** 72 portable checks, 740/743 plus native probes and sanitizers passed. Two private A5 tests and one rate1 test skipped. Two independent clean checkouts used separate existing dependency builds and offline compiler caches. Both linked the empty Android fixture. All 12 uncompressed payload members matched, map SHA-256 `a5c6a807e78a6a46da4cc83d70b64d73e02aa313a85dc85293e43ca29bd90470`. Signed APKs differed. Neither fixture was installed. No phone run includes this commit.

**Next private Lab candidate.** Built the ordinary IV variant of `0d9bc27` with the same game archive as [the save retest](#lab-save-retry). APK SHA-256 `63b3ee045efbc39f55ce99bf1b517e19ee97ea94ffc58f34fda0590f0f0093d1`, runtime build ID `8789b1aba50e872176a53b0c50cba08d35d7eef2`. Checked the offline package, signing identity, AArch64 link, 26 JNI methods and 13 hooks. The only changed file among 13 unsigned payload members was `libgta4recomp.so`. Built after handback and kept private. The [campaign tests](#lab-campaign), saved-game tests and drives concern earlier builds.

**Clean integration check.** A separate checkout of `8592370` passed the same 72 portable checks, 740/743 and native probes. It differs from `0d9bc27` only in the plan and this log. Built the same updated `present_runtime.c` test against the bridge sources from clean checkouts of `59aa821` and `8592370` with Apple Clang, `-O1` and ThreadSanitizer. Alternated the order over 12 fresh processes per build. The frame counter race was reported in 12/12 on the earlier code and 0/12 after the fix. This exercises a concurrent read on the host. It does not measure the frequency of that overlap in play.

<a id="lab-continuous"></a>
## 26 December 2026 · IV with the centre path throughout the drive

**long03.** Use the [same isolated APK](#lab-cue) as the [within-drive comparison](#lab-blocks), `ce5ac5780`. Keep the 60 Hz grid, absolute sleep and the exact PS12 substitution active. No block switching, phase recorder, readbacks, hint session or Samsung game category. Main IV, Clip Capture off, warm caches, same copied slot and route. Use FoldProfiler, display history, system counters and memory totals. Keep the 21-minute request and the [thermal stop](#device-rules). Check whether the lower GPU work per display persists without switches. This is a joint test of the clock and shader.

For a workload check, take the common prefix of each pair of routes. Use the existing [chronological matcher](checks/drive_pairs.py) on moving 1.7 s windows against [long02](#lab-heat). Require the same goal, at most 10 m between positions, 3 m/s speed difference and 10° difference in vehicle heading. Intersect the two matches on long02 and apply the same limits between the outer drives. Pool disjoint meter deltas. Do not select on performance. [long01](#lab-long) used the original presenter wait. The two older drives used stock PS12, different APKs and no grid. Even matched windows do not control the camera, traffic or starting temperature.

**Thermal stop after 889.72 s from launch.** Status first reached 1 at 116 s and 2 at 293 s. Live SKIN at startup was 35.9 °C and the cached value 37.9 °C. Both reached 45.0 °C at status 3, ending the run automatically. The 21-minute route did not finish. Do not treat 264 extra seconds vs long02 as an effect of the shader. The starting live temperatures, traffic, camera, timing and builds were not matched.

**483 complete windows, 821.10 s.** 30.00 displayed FPS, 18/24,633 intervals over 49.9 ms, two over 66.5 ms, no consecutive misses or replacements. p99 33.33 ms, max 133.07 ms. Median requested lead 6.257 ms. All 395 periodic shader records through substitution 25,216 reported the centre path, exact constant and no force. Audio counters stayed unchanged across 441 samples. RSS grew from 1,378 to 1,821 MiB, peak 1,823. Swap remained at 21 MiB. No audio listening or power measurement.

The first 360 windows had 4/18,360 long intervals. The last 123 had 14/6,273, all 50 ms, with p99 rising to 37.50 ms. GPU work rose from 8.32 to 8.72 estimated Mcycles per display and the busy-weighted clock from 325 to 340 MHz. Aggregate CPU occupancy across the device went from 36.6% to 38.9%. No matched warm lap identifies how much of this was heat rather than scene load.

**Common route.** The partial log ended at 827.26 s of driving after 5,819 m, approaching goal 18. The marker cleanup after cooling restored the test preset. The copied slot and protected files matched. Profile output from the forced stop is incomplete. Pair drive timestamps to the median difference between the recorded Present return and the elapsed route time. One final drive sample has no profile record. Absolute timing residuals on long03 were 0.25 ms at the median, 2.38 ms at p99 and 83.18 ms at worst.

| Drive | Comparable moving windows / eligible | Display intervals | GPU MHz | Estimated GPU Mcycles / display | Active ms / display |
|---|---:|---:|---:|---:|---:|
| long01 | 95 / 191 | 4,846 | 347.9 | 9.003 | 25.88 |
| long02 | 95 / 205 | 4,846 | 347.8 | 9.010 | 25.91 |
| long03 | 95 / 193 | 4,851 | 321.5 | 8.144 | 25.33 |

The estimated reduction was 9.5–9.6% overall. Both halves favoured long03. Only five triples had a spread of at most 5 MHz. None spent at least 95% of busy time in the same frequency bin. Comparing long02 and long03 alone retained 179/235 windows and gave 9.277 vs 8.390 Mcycles per display. This supports a reduction in GPU work, with low coverage and little evidence at comparable frequencies. The unmatched intervals still count toward session acceptance.

**Worst pause.** The 133.07 ms interval at 297.4 s is absent from both selections with heading constraints. It remains in the 188 pairs matched only by location and speed. The requested time advanced 121.42 ms. Nearby, before Present 10,767, Render spent 99.56 ms outside the backend and profiler, using just 15.58 ms of thread CPU. The preceding drive sample at 10,766 had the largest clock residual. There is no frame-number trace or scheduler stack on this run. Inspect Main, Render and worker waits on a repeat before attributing the pause.

<a id="lab-secondary-grid"></a>
## 26 December 2026 · IV secondary recording on the same display grid

Test the [reuse change](#lab-secondary) with the compact grid and absolute sleep. Isolated IV build `cab522f`, APK SHA-256 `ebdfc3074b9a1a6825d17b8ae0e89576d6b0c6eff8d70859db8f8c19bb7dcba5`, DXVK `63cffef8d280a7e121cb070ce40523d5cc1ff208a4fe39b39c5baa615e373bee`. Stock shader, Clip Capture off, no ADPF. Mac passed 72 portable and 742/745 plus native checks. Same three unavailable traces. The separate empty fixture built from a clean checkout.

Keep FrameTracer, scheduler, GPU process memory and the recording timer. Replace periodic samples with [switch samples](#lab-navigation) to check a different source of long frames. We can still compare positive memory deltas and CPU time within this pair. There is no sampled driver PC for these recording spans.

**B, [secroad04](evidence/lab-drive.csv).** Of 5,100 intervals in 170 s, 12 exceeded 49.9 ms, max 58.31 ms. All 12 buffers entered Queue by the nominal slot but Acquire missed it. The [polling proxy](#lab-fences) alone detected only seven. Median Queue to display was 24.45 ms with 39.42 ms available from the previous backend return. The command thread used 7.41 CPU ms per interval. Its highest between-Queue CPU time was 20.19 ms.

The command thread accounted for 524 increases of 33.10 MiB in total, 27.18 MiB in the first half and 5.92 in the second. GPU memory peaked at 1,409 MiB. All three recordings ≥16 ms were the first scene pass. None contained a positive GPU memory delta on that thread. The longest took 19.78 ms with 12.87 ms of CPU time. Buffer 4236 entered Queue 3.88 ms later and the display interval reached 50 ms. No audio counter growth, live SKIN 36.2 to 42.3 °C. Clean exit with verified settings and files.

**A, secroad05.** Reversed the order on the same APK. The ordinary driver log confirmed reuse off. Trace Processor reported 28 lost perf records (8 on CPU 4, 20 on CPU 5). Reject the trace for cross-thread analysis, memory comparisons and the series CSV. Keep the independent run result. The copied profile, FoldProfiler, audio counters and exit checks passed. Live SKIN 36.9 to 43.3 °C. The car covered 986 m compared with 1,143 m on B.

SurfaceFlinger history had 8/5,096 intervals over 49.9 ms, p99 33.33 ms, max 70.83 ms, no replacements and a 6.252 ms median request lead. The independent timer logged 21.04 and 43.62 ms recordings. The next display after the latter had a 70.83 ms interval. Time proximity cannot assign the stall to a specific allocation. B did not produce fewer missed displays. Keep stock DXVK. If the allocation stalls recur, repeat the reversal with allocation events alone, without stack sampling.

<a id="lab-navigation"></a>
## 26 December 2026 · IV Main blocked while worker 2017 sleeps

**Before collecting stacks.** Revisit cue03, miniroad01/02/04/05, secroad01/02 and adpfroad01. Use Perfetto `thread_state` to select Main sleeps that ended in a direct wake from `GTA4_W32_2017` in the same Lab process. Five lasted over 10 ms in four captures. Worker 2017 slept in 10.04–10.14 ms intervals during all five. Overlap in ms was 24.55/34.66 and 11.86/17.91 on cue03, 10.10/16.00 on miniroad04, 10.25/15.51 on secroad02 and 24.04/36.79 on adpfroad01.

On adpfroad01 frame 5061 Render spent 38.24 ms asleep before Main woke it. The display gap was 70.78 ms. On secroad02 there were zero long display intervals. A stall on Main can fit inside the available budget. Neither a waker nor a 10 ms sleep alone identifies a lock.

Runtime found two ways for Main to request the pedestrian navigation lock while unloading a section, through `L_015B2630` or `L_015B3C60`. Worker 2017 can call `Sleep(10)` inside `L_0174D6A0` during a search. Look for both call paths during the same wait. Do not drop a lock while its polygons are in use.

**Stack check.** The first launch (secroad03) stopped before measurement. Android's thread list enclosed the worker name in brackets. No thread was selected. F10 closed Lab cleanly and the preset was restored. Recognize both spellings and still require one matching thread in the Lab PID. In the [repeat](#lab-secondary-grid) sample at blocking switches only on these two threads. Resolve the saved stacks against the matching runtime build ID. Pair a sleep with a unique sample on that thread in the preceding 60 µs, after its previous wake. Count unmatched sleeps separately.

**secroad04.** Perfetto reported no data loss. Joined stacks for 146,431 of 148,082 sleeps on Main and 6,420 of 6,517 on 2017. Found 42 sleeps totalling 421.11 ms on the search path. No matching Main wait through either expected call site. Only one Main sleep ended in a direct wake from 2017. It lasted 1.482 ms, of which 1.399 ms overlapped the worker sleeping in the search. Main was actually in `L_016EAFF0 → L_015B3E30 → L_015B3E60 → L_00D93FA0 → EnterCriticalSection`. This was the only matched Main critical section wait overlapping those 42 sleeps. The long Main waits seen in earlier sessions did not recur here.

**First lock, loading a section.** Runtime found that this caller takes two locks. The sole matching stack frame inside `L_015B3E60` in the trace has relative PC `0x1359714` in build ID `a0159310810a17b3d4595046249f218318b742c0`. It matches the first call to `L_00D93FA0`. The second is at `0x1359750`. This places the wait on the same section at guest address `0x02048FA4` that protects the worker's search. Loading already requests a search interruption before entering. The worker checks it on the next iteration and can requeue the job. Several full sleeps inside one wait would need another explanation. Ordinary unloading lacks this request. Leave the protected search and sleep unchanged. If longer load waits recur here, try waking only a sleeping search with an existing interruption request.

<a id="lab-adpf"></a>
## 26 December 2026 · IV and Android performance hints

Use the existing session and the optional [power preference](https://developer.android.com/ndk/reference/group/a-performance-hint) on IV Lab only. In `c5aa9ba` the preference is resolved only on request. Creation fails closed if it cannot be applied. Mac normal and error paths passed, including ASan, UBSan and TSan. The packaged library has no new hard API import.

APK SHA-256 `d73d1b2c4a0d25bcf54b57ba6b027064e53f29596d14921d6c41bab6bf97519d`. Same warm drive, Clip Capture off, stock shader, original clock, absolute sleep, no Samsung game category. FrameTracer and scheduler. Compare off, the existing manual hint and manual plus efficiency. The target is 28 ms for Main and Render. Work is the elapsed time between return from the previous Present and entry to the next. It excludes the backend Present and limiter, but can include waits on game jobs. Verify activation, report counts, frequencies during actual app CPU time, missed displays and heat. A single pass per setting can screen for a large penalty. It cannot establish an energy gain.

| Drive | Hint | Reports | MHz on CPU 0–5 | Process ms / interval | Mcycles / interval | Median Queue to display, ms | Gaps >49.9 ms / intervals | Live SKIN start / peak °C |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| adpfroad01 | off | — | 1,440 | 78.59 | 109.16 | 31.00 | 2 / 5,101 | 37.5 / 43.1 |
| adpfroad02 | manual | 7,456 | 1,441 | 76.34 | 106.24 | 31.46 | 16 / 5,100 | 36.7 / 42.7 |
| adpfroad03 | manual + efficiency | 7,457 | 1,447 | 76.31 | 106.68 | 35.17 | 0 / 5,100 | 36.9 / 42.6 |

The preference succeeded on both session creations, first with one thread and then with two. Reports cover the process lifetime. The other timing and cycle columns cover [170 s on the road](evidence/lab-drive.csv). All three peaked at status 2. One audio underrun appeared during adpfroad01, none during the other two. Exits, profiles and protected files checked out.

**Two different budgets inside one drive.** On adpfroad02 the middle 80% of request leads lay between 4.139 and 4.148 ms. Yet the 10th and 90th percentiles of time from the previous backend return to the nominal slot were 31.97 and 48.75 ms. Of 1,495 intervals with at most 34 ms available, 15 were long. Of 3,551 with more than 42 ms, one was long. On adpfroad01 all 5,101 intervals had over 42 ms. This also splits [secroad01](#lab-secondary) into 69 long gaps among 2,730 at ≤34 ms, 7/283 in between and 0/2,087 at >42 ms. These cuts are exploratory. Use the full budget distribution before attributing differences to Android or the renderer.

The median budget was 46.14, 48.63 and 50.28 ms in run order. All 5,100 intervals in the last drive had over 42 ms. Matching position and speed on the moving portion gave 32/40 windows and 77.95 vs 77.05 process ms per interval between the two enabled modes. Only 30/41 windows matched off against efficiency. The zero-gap drive also had the longest Queue to display time. No useful drop in active CPU frequency emerged. Keep hints off by default. A better test would hold phase fixed, isolate the critical work from blocking and measure energy independently.

<a id="lab-secondary"></a>
## 26 December 2026 · which commands grow Turnip buffers?

The [Vulkan sample](https://docs.vulkan.org/samples/latest/samples/performance/command_buffer_usage/README.html) recommends reuse. [DXVK](https://github.com/doitsujin/dxvk/blob/19ed75f/src/dxvk/dxvk_cmdlist.cpp#L181-L221) already recycles the pool and takes secondary buffers by ordinal. [Turnip](https://gitlab.freedesktop.org/mesa/mesa/-/blob/f5b314d7e32c9c501700d54cb0204f39627680d0/src/freedreno/vulkan/tu_cs.cc#L502-588) grows each command stream and retains its last buffer. Changing workloads could thus cause growth at many ordinals. Check whether the [observed KGSL stalls](#lab-pool) even occur inside secondary recording.

Isolated Lab `b6cfe4e`, APK SHA-256 `2124e96e5a92fdf52448331b7dc126a9cebad4a3a8302812dc0b75b489a0ae34`, packaged DXVK `d83940bd13b09dfa6665aedef02c46fdb59783cad9b33eb340b94514ef318216`. Same IV drive, stock shader, Clip Capture off, absolute sleep, original clock, no ADPF. Perfetto scheduler, FrameTracer, GPU process memory and CPU samples at 251 Hz. Time only the secondary recording scope and log spans ≥16 ms. Check runs of ≥3 consecutive ioctl samples on `dxvk-cs` against those spans. A uses the original order. B reuses from the front for passes with depth plus a float or multiple colour targets and from the back for other passes. Keep pass order and the handle count unchanged.

**A, secroad01.** Buffer 2205 was displayed after 54.17 ms. Command recording for the seventh pass (fourth scene pass, existing handle) spanned +28.75 to +57.67 ms from the previous Queue. Inside it, GPU memory increased by 64 KiB at +30.12 ms and 128 KiB at +56.93 ms. All seven consecutive ioctl samples across 23.97 ms resolve to the [same Turnip allocation call](#lab-pool), build ID and relative PC `0x4f7694`. Queue followed at +59.22 ms. The queue thread released 64 and 32 KiB at +63.11 and +63.15 ms. This places a costly allocation inside secondary recording. It does not identify a particular Vulkan allocation or establish pressure on system memory.

Only two spans reached 16 ms inside the 170 s window. Of 76 long gaps, Acquire missed the nominal slot 70 times. Median elapsed time from the previous backend return to Acquire was 27.44 ms with only 30.57 ms available. The [compact clock drives](#lab-road-sleep) typically had about 39.5 ms available. Compare memory changes independently of frame phase.

**B, secroad02.** With the same pool and reuse by pass type, the number of positive process GPU memory deltas attributed to `dxvk-cs` fell from 838 to 642. Their sum fell from 51.35 to 36.67 MiB. These are additions before frees. Total process GPU memory at the start and end was 1,399 to 1,428 MiB on A and 1,382 to 1,403 MiB on B. In 37 moving windows matched by position and speed, A had 501 increases totalling 29.54 MiB and B had 455 totalling 21.13 MiB. Coverage was only 37/57 on the longer moving sample.

The long ioctl sequence did not recur on B. The highest command-thread CPU time between Queue events fell from 33.83 to 24.11 ms. Its mean CPU time per display went from 7.56 to 7.66 ms. Four secondary recordings still reached 16 ms. Median time to Acquire on B was 27.52 ms with 45.50 ms available. Median Queue to display rose from 18.58 to 29.90 ms. This extra margin alone could hide misses. Do not attribute [76 vs zero long intervals](evidence/lab-drive.csv) to the reuse policy.

Live SKIN rose from 37.4 and 36.9 °C to 43.4 °C on both. Both exited cleanly without a change in slots, original settings or the audio underrun counter. Mac checks on this candidate passed 72 portable and 735/738 plus native probes with the usual three unavailable traces. Repeat in reverse order. Look for fewer bytes of growth and fewer command-thread stalls at a common display phase.

<a id="lab-road-sleep"></a>
## 26 December 2026 · IV CPU waiting during a drive

**Conditions.** Isolated candidate `1b31534` includes the save fixes and Graphics' `44b5caf`. APK SHA-256 `e44e3f5848171e1a8b0e55f9f7067cb7aef6da25e2957abbd92aa95ca5e9776c`, packaged DXVK `d634193fc3684f0f81942176935ca0bff981350e0ae1ed582f660207016f0eb2`. Two independent clean fixtures had identical inputs and 12 payload members. 72 portable checks and 742 of 745 Mac checks passed plus native probes. The same three private replays were unavailable.

[IV drive](#lab-cue) on the compact 60 Hz grid with the original shader and no phase recorder. Clip Capture off, warm caches, default exit wake, ADPF off, same APK and profile. Alternate the [parked test](#lab-sleep) waits A–B–B–A. A uses the original DXVK wait. B sleeps to the same absolute deadline. Check actual display phase throughout. A single startup message only proves the first successful use. Use [Perfetto SPAN_JOIN](https://perfetto.dev/docs/analysis/perfetto-sql-getting-started) on scheduler slices per CPU against actual display windows. Cross-check totals with the sum of Running time by thread.

| Drive | Wait | CPU ms per interval, presenter / process | CPU Mcycles per interval | Median Queue to display, ms | Gaps >49.9 ms / intervals | Live SKIN start / peak °C |
|---|---|---:|---:|---:|---:|---:|
| miniroad01 | A | 7.511 / 81.99 | 121.52 | 25.37 | 3 / 5,100 | 36.3 / 42.9 |
| miniroad02 | B | 0.066 / 75.03 | 105.41 | 24.56 | 6 / 5,098 | 36.5 / 42.6 |
| miniroad04 | B | 0.064 / 78.03 | 109.19 | 23.94 | 11 / 5,101 | 36.5 / 42.9 |
| miniroad05 | A | 7.509 / 80.11 | 116.58 | 25.49 | 3 / 5,101 | 36.7 / 42.8 |

**Decision.** Sleep removed over 99% of presenter CPU per displayed interval. Whole-process CPU time fell by 8.50% and 2.59%. However B had more long gaps in both orders. p99 was 33.33 ms on the first pair and 37.50 ms on the second. Request to display stayed at a median 6.25 ms throughout each drive. Median time from the previous backend return to the nominal slot was 39.52, 39.38, 39.38 and 39.52 ms respectively. Do not promote either change on this evidence.

**What changed on the CPU.** The app's time-weighted frequency on cores 0–5 went from 1,557 to 1,444 MHz and from 1,521 to 1,452 MHz (A to B). Across Render spans between Presents, p95 scheduled time rose from 16.70 to 18.30 ms and from 16.86 to 18.96 ms. Corresponding p95 estimated work was 24.49 to 24.09 and 24.09 to 24.87 Mcycles. Removing a busy loop can coincide with less headroom elsewhere. Workload, placement and frequency all changed. These are estimates from scheduled time and reported frequencies, not hardware cycle counts or energy.

**Limits.** Only 27/47 moving windows matched by position and speed over 100–750 m on the first pair. The second pair shared only 747 m on the shorter path. Exploring 100–650 m for both retained 20/38 and 18/36. Process CPU ms per interval A to B was 82.86 to 75.72 and 79.79 to 79.16, with 0 to 1 and 1 to 3 gaps. Both miss the [80% threshold](checks/native_series.py). All four exited cleanly with unchanged slots and restored settings. One DMA underrun increment occurred between 67.47 and 69.47 s of drive 05. No counter growth on the other three. Audibility is unknown.

**Long intervals.** On drive 02, buffers 2403, 2485 and 3770 were displayed after gaps of 104.00, 99.84 and 116.46 ms. Between consecutive Queue events the command thread alone accumulated 68.37, 64.35 and 98.12 ms on CPU, against its 7.31 ms median. The estimated work rose to 130, 121 and 157 Mcycles even at mean running frequencies of 1.90, 1.88 and 1.60 GHz. Queue to Acquire then took 13.66, 15.24 and 15.02 ms. The previous backend end times were still spaced by 33.31, 33.11 and 33.07 ms. All three are expensive before Queue. These traces lack allocation events and stacks. Check [command buffer growth](#lab-pool) separately. Two replaced buffers remain counted in the [full series](evidence/lab-drive.csv).

**Rejected attempt.** miniroad03 (B) ended with `road-blocked` after 176.50 s. The last sample at or above 0.65 m/s was at 97.30 s, on goal 2. Two retries failed. The player process continued to display frames and returned cleanly after F10. The window had 6 gaps in 5,100 intervals, maximum 66.62 ms. Live SKIN at launch was only 34.3 °C. The guard verified the Lab settings on entry and restoration, but the normal end-of-drive copy is absent. Exclude it and repeat B before A.

**One recovery deserves separate attention.** After the large stalls, requested steps on 2498–2501 were 16.67, 33.33, 33.33 and 47.64 ms. The displayed intervals were 16.67, 33.33, 33.33 and 50.00 ms. At 2501 the request lead returned from 3.89 to 6.25 ms. Only 22.73 ms remained from the preceding backend return to the nominal slot, compared with about 39.5 ms before the stalls. Reaching Queue took 18.78 ms and Acquire took another 12.48 ms. Moving only the request earlier would still miss that slot. Test transitions with delayed or missing feedback before relying on the grid.

On drive 04 all eleven gaps were 50 ms. Acquire missed the nominal slot ten times. For 5342, the request preceded the slot by 10.42 ms and Acquire by 5.46 ms. Latch occurred 4.64 ms after the slot, then the next display followed in 12.50 ms. Count that miss even though both the request and buffer were ready. The two request steps over 40 ms on this drive both led to 33.33 ms display intervals.

**A separate lead on CPU work.** In [Drive 12](#drive12), Runtime found all 2,058 sampled stacks containing `L_0123DB80` passed through `L_0123F600` on worker 2009. The two native coordinate transforms together accounted for only 46 of these samples. Reusing the spatial coefficients for the same position is unsafe. In a host probe with synthetic data, changing a nested descriptor or the category changed coefficients. Applying a gain delta after rounding differed in 12 of 1,000 cases. At the two-child caller, even ideal reuse of one equal-cost evaluation per pair would save about 0.31 CPU ms per interval. Leave the cache out unless complete input matches prove common in play.

<a id="lab-blocks"></a>
## 26 December 2026 · IV PS12 with one display phase per drive

[Same diagnostic IV build](#lab-cue) on Fold8, warm, absolute sleep, grid, stock route, Clip Capture off. Use the existing post-pass substitution only on its exact match. Change the shader inside one process to avoid restarting the display clock. Warm both paths first. Alternate stock A and centre B as ABBA four times, 10.2 s each. Omit the first 1.7 s of each block, including the switch. Check every retained display against numbered FrameTracer events and the actual switch boundaries. Sum KGSL busy counters and count only intervals within the retained segments. Use the same positions in time on the two all-stock drives to estimate variation from changing scenery. Keep mixed runs separate from the single-shader CSV.

| Drive | Intervals A / B | Over 49.9 ms A / B | MHz A / B | Mcycles per display A / B | Change | Active ms per display A / B |
|---|---:|---:|---:|---:|---:|---:|
| cue01 stock throughout | 2,044 / 2,039 | 2 / 0 | 343 / 337 | 8.824 / 8.709 | −1.29% | 25.71 / 25.85 |
| cue05 stock throughout | 2,039 / 2,041 | 4 / 0 | 349 / 349 | 9.003 / 8.982 | −0.23% | 25.77 / 25.72 |
| cue06 switching | 2,042 / 2,045 | 1 / 0 | 348 / 318 | 8.902 / 8.126 | −8.72% | 25.61 / 25.54 |
| cue07 switching | 2,039 / 2,041 | 3 / 0 | 346 / 318 | 8.839 / 8.114 | −8.20% | 25.54 / 25.53 |

Both switching runs verified all boundaries, one substitution per B frame, none per A frame and zero trace loss. All eight groups of four blocks favoured B by 6.16–11.96% of the cycle estimate. Median request lead was within 0.002 ms across the retained arms. Median Queue to display increased 24.21 → 24.73 and 24.11 → 24.77 ms. Both reached thermal status 2. Live SKIN 36.0 → 42.3 and 36.0 → 42.2 °C peak. Both exited cleanly and restored the profile.

The change largely went into lower frequencies. Active time decreased by 0.28% and 0.02%. Zero adjacent A/B windows at the same offset spent ≥95% of busy time in the same frequency bin. Fixed route order also favoured B for long gaps in **both all-stock drives**. The earlier gap penalty did not repeat here. No claim of better pacing, watts or sustained performance. Try a full drive without switches at the same phase before choosing a default.

All four long intervals missed Acquire. Two also missed the request. In cue07 frame 2,140 the request step was 45.83 ms and the request was 10.42 ms late. Acquire was 6.60 ms late too. Check the transition into the grid when switching back from the existing clock. An occasional jump could delay a ready frame.

<a id="lab-save-retry"></a>
## 26 December 2026 · IV writes interrupted twice

**Mac.** An existing file opened for writing, an empty write and an unrecognized replacement could clear a failed-save warning. A later recovery could also lose the last complete generation if a stale pending file accompanied an interrupted backup. Applied Runtime's `053f4ad` with Core's additional checks. Ambiguous changes to a slot stay visible as a failure. The banner clears on successful publication of a structurally complete replacement through the game's normal create path. Structural checks alone cannot prove the game will load it.

An independent sweep of 625 synthetic file states included 305 with a structurally complete primary, backup or staged backup. Recovery lost the last complete generation in 64 of those cases on `f34cc2f` and zero on `053f4ad`. A separate failure still replaced the older backup with an eight-byte prefix on retry. It required both a failed copy and a failed unlink. Reproduced through the guest, copy and atomic writers. Preserve the pending marker until the partial backup is gone. The full shutdown test then caught a leftover marker when a directory blocked creation. In that case no partial copy can exist at the path. Remove just our pending file.

**`59aa821`.** All 42 save tests and 72 portable checks passed. Mac verification passed 740 of 743 plus the native probes, including shutdown. The same three private trace replays were unavailable. Ordinary isolated APK SHA-256 `8df58140742cba84108479a7e9f470d8d73feb9525f0bd63b740a2137b11990d`, runtime build ID `6ebf693103619c2e4f348f07c0fa402c271bcb4c`. Repeat the [manual save and failed overwrite](#lab-campaign) on a fresh copy.

Two clean Mac clones of `59aa821` independently rebuilt the Android dependencies and empty fixtures. The 12 payload members matched, map SHA-256 `396b8a81821efc9056ad0a8463ce28784f4722e7c696eed3d76790caefab1cfe`. The two signed containers differed. Neither fixture was installed.

**Fold8 retest on `59aa821`.** Ordinary Lab, IV, Clip Capture off, stock shader, absolute sleep and the default worker wake. No instrumentation package. Two cold processes. In m14, loaded a copy of the pre-existing one-mission autosave alone. Walked to the bed and saved in empty slot 1. Verified the new manual file and the unchanged original copy. In warning02, loaded only that manual file. The apartment and $25 appeared after 64 s. The menu showed The Cousins Bellic only in slot 1.

The same [disposable backup obstruction](#lab-campaign) caused a failed overwrite. At 120 s the two-line red warning was visible beside the game's Russian saving message, without overlap. It stayed visible in the menu through confirmation of empty slot 2 at 163 s. At 171 s the alert was gone. After the clean exit, slot 1 still matched m14 byte for byte. The distinct slot 2 had one mission, 1,982,878 bytes and no leftover transaction files. Verified removal of the test directory and restoration of the template and settings. Peaks 39.3 and 38.9 °C, both status 0. No failed or skipped Presents. Audio counters stayed at startup values. This checks manual progress and retry. A fresh first-mission autosave still needs an end-to-end run.

**Independent recheck of `59aa821`.** In the same 625 synthetic states, 305 started with at least one structurally complete IV generation outside the unpublished `.tmp`. After two recoveries 250 retained one in the primary, 51 only in `.bak` and four only in `.bak.tmp`. A full write before recovery or after both recoveries succeeded in 287/305 cases and refused 18 ambiguous states without losing the last complete generation. These are byte and structure checks. They do not prove automatic or in-game recovery of all 305. All 42 cleanup fault cases passed. A pre-existing eight-byte prefix in `.bak.tmp` with no pending marker can still be mistaken for an opaque previous generation and displace `.bak` while the primary remains complete. The corrected writer no longer creates that state in the reproduced failure.

<a id="lab-cue"></a>
## 26 December 2026 · IV timing against the actual display

Same Fold8, warm IV Lab setup as [mroad](#lab-m1-repeat), stock shader, Clip Capture off, absolute sleep, worker wake, sparse timing log, FrameTracer and scheduler. One diagnostic APK at `ce5ac5780`, SHA-256 `c3f0fba9e349241bccbab579da64b7428cd1a4f4c581757627946ee4c7700624`, packaged DXVK `e110807346910e911c9ac7f5fd859a68fdb4c6108e98c2f1eb46fc8294f21beb`. A fresh process per [drive](evidence/lab-drive.csv). All timings below refer to displayed frames on the game layer. Queue to display covers only part of input latency. The reference for late buffers and requests is the previous display plus 33.333 ms. Use exact Acquire events here, including when the CSV's third timestamp was Queue.

* **Grid** uses the first-pixel reports to align the existing CPU deadline to 6.25 ms before a refresh. After four signals at a three-frame limit, derive the display request from that same deadline. A stale report or incompatible display falls back to the existing clock.
* **Request only** changes just the requested time to 9 ms before the predicted refresh. It leaves the host wake deadline alone. Check both choices against the current v2 clock across launches. A steadier request is useful only if it preserves response and long intervals.

| Run | Policy | Request / Queue to display, median ms | Gaps over 49.9 ms / intervals | Request steps over 40 ms | CPU ms per interval | Live SKIN start / peak °C |
|---|---|---:|---:|---:|---:|---:|
| cue01 | grid | 6.254 / 24.782 | 3 / 5,100 | 0 | 74.53 | 35.8 / 41.7 |
| cue02 | v2 | 10.744 / 30.059 | 1 / 5,100 | 1 | 76.37 | 35.7 / 42.4 |
| cue03 | request only | 9.000 / 26.567 | 31 / 5,099 | 5 | 76.58 | 36.0 / 42.5 |
| cue04 | v2 | 1.810 / 29.547 | 26 / 5,099 | 2 | 75.72 | 36.2 / 42.3 |
| cue05 | grid | 6.253 / 24.492 | 6 / 5,100 | 3 | 77.06 | 36.0 / 42.6 |

**First pair.** Grid was active on all 14 periodic samples. Three long intervals had timely requests and Acquire 2.55–9.85 ms late. All three were followed by a short interval. On v2, the single long interval followed a 48.04 ms request step, 5.92 ms late despite Acquire being 9.28 ms early. Both drives delivered 30 FPS, had complete display histories and exited cleanly. The routes diverged, 1,129 vs 823 m with only 27 of 52 moving windows matched by position and speed. Repeat before interpreting the difference.

**Changing only the request is insufficient.** Active in 12 of 14 periodic samples in cue03. The 10th percentile request lead was 3.84 ms. Acquire missed the next slot in all 31 long intervals, including three where the request was late too. The 145.53 ms outlier included 120.01 ms off CPU on Render before Present. In cue04 on v2, Acquire missed in 21 of 26, both signals arrived on time in five. There were no lost trace packets or replacement history rows. A 9 ms median request lead alone cannot prevent these misses. The second control alone changed by 25 long intervals. Compare the 33 matched moving windows of cue01/04, where the difference falls to two vs four long intervals, before treating the whole-drive difference as a gain.

**Repeat grid.** All 14 periodic samples active. Median request lead differed from cue01 by 0.001 ms, median Queue to display by 0.29 ms. Only 15 intervals in each grid drive had the next frame queued before the previous display, vs 332 and 138 in v2. Acquire was late in all six long gaps, with one late request as well. Only 24 of 50 moving windows matched cue04. They had three vs one long interval. This is a more repeatable phase on this phone. A lower gap rate, energy savings and better input response are still unproven. Try the small Lab variant without the phase recorder. Use the same-process shader switch to separate shader cost from launch phase.

**What changed on the critical path?** Rechecked the Performance analysis on all five launches. Join the numbered buffer to the end of the preceding D3D Present. In the first 58.3 s (before the large cue03 pause) the median time from that point to Acquire was 27.49–27.84 ms. The median time to the display varied much more.

| Same first 58.3 s | cue01 grid | cue02 v2 | cue03 request only | cue04 v2 | cue05 grid |
|---|---:|---:|---:|---:|---:|
| Previous Present return to display, ms | 39.37 | 44.97 | 30.87 | 33.46 | 39.39 |
| Acquire later than previous display + 33.33 ms | 10 | 11 | 101 | 125 | 21 |
| Gaps over 49.9 ms | 1 | 0 | 30 | 26 | 3 |

This explains why the third timestamp and a median request lead alone can mislead. The short headroom on cue04 reproduced the cluster with the original clock. Different traffic still matters. For the separate cue03 frame 3,492, Render slept 119.75 ms before Main woke it. Main slept 118.01 ms in four waits, twice woken by worker 2017. The buffer reached Queue 121.24 ms after the preceding display and Acquire 11.51 ms later. The trace lacks switch stacks. The object blocking Main remains unknown. Look for that stack on a recurrence.

<a id="lab-m1-repeat"></a>
## 26 December 2026 · IV repeatability on the M1 build

[Same APK and switches](#lab-exit-default), stock PS12, absolute sleep, worker wake, Clip Capture off, a fresh process for every drive. Offline Fold8, unfolded, USB, brightness 1, warm caches, 60 Hz. Each drive starts from a copy of the same slot. We measure the actual displays from about 5 to 175 s of the 190 s route. mroad01 stopped **before launch** when profile checks saw the game's new suspension backup after the [mission](#lab-campaign). Verified both files, kept them, restored the preset and allowed the exact backup name.

[Two runs with FrameTracer and scheduler data](evidence/lab-drive.csv) covered the same 899.3 m. Both delivered 30.00 FPS, p99 33.33 ms, maximum 50.00 ms and no replacements. mroad02 had 16 intervals over 49.9 ms out of 5,101, mroad03 had 6 out of 5,100. No consecutive long intervals. In the 100–750 m sector, 34 of at most 44 moving windows matched by position and speed, below the 80% target. The matched subset had 7/1,736 and 0/1,734. The route alone does not reproduce traffic or the view.

| Trace | CPU ms per interval, process / presenter wait | GPU Mcycles per display | Median request to display ms | Queue in corresponding Present |
|---|---:|---:|---:|---:|
| mroad02 | 74.094 / 0.056 | 8.908 | 16.495 | 5,338 / 5,340 |
| mroad03 | 74.575 / 0.057 | 8.919 | 16.339 | 5,341 / 5,341 |

FrameTracer matched all 5,102 and 5,101 display timestamps, including the first endpoints. The third history timestamp was Queue instead of Acquire on 64 and 50 displays. Using actual Acquire, 17 of 22 long intervals had a late requested time with Acquire in time by the slot test. Both were late once. Four had neither late. In the first trace two Queue events fell outside their numbered Present, by 706 and 163 µs. Only frame 6,081 was in the measurement window. Exclude it from guest attribution. Its following display interval lasted 50 ms.

For each of the 22 gaps, we used the preceding display + 33.333 ms as a reference. The compositor must latch earlier.

* Eleven followed a jump of 45.63–49.77 ms between requested times. Acquire preceded the reference by 9.71–17.10 ms, but the request missed it by 0.17–0.32 ms. Latch followed 8.65–8.84 ms after the reference. Try keeping a common phase with the display.
* Seven had unchanged 33.33 ms request spacing. Acquire fell between 3.95 ms early and 1.61 ms late. On a continuous 30 Hz grid from the first observed display, all seven returned from an early display. A slow GPU alone would not explain this pattern.
* Four had both Acquire and Latch before the reference. The following interval was 16.67 ms in all four. Earlier submission alone may not resolve them.

**Temperature matching.** [Android's thermal service](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/services/core/java/com/android/server/power/ThermalManagerService.java#814) prints cached and current readings. Before these two runs the cache showed 37.9 and 37.8 °C while the HAL reported 34.6 and 35.3 °C. Both at status 0. Peaks were 41.8 and 42.0 °C, status 1 and 2. Earlier equal starting maxima alone cannot demonstrate equal cooling. Continue to stop on either reading. Retain the current sensor value separately for comparisons.

**Light collection.** mlite01 used the same APK and profile without FoldProfiler or a system trace. It had 92/5,099 gaps over 49.9 ms, 0 over 66.5 ms, p99 50 ms, maximum 54.17 ms and no replacements at 29.997 FPS. Of the 92, 42 were followed by a gap under 20 ms. None had a request interval over 40 ms. Request to display had a median of 1.33 ms, consistent with [earlier short leads](#lab-road-phases). The car covered 817 m. GPU work was 9.019 Mcycles per display at 351 MHz. The live sensor went from 35.3 to 42.1 °C, status 0 to 2. This rules out a need for deep tracing to see irregular delivery. The different phase and distance preclude an overhead estimate. Across all three launches the initial audio counters stayed flat. Each F10 completed, followed by verified restoration.

**Two sources of frequent wakeups stay unchanged.** Runtime measured about 667 DMA ticks per second and 0.284–0.291 ms of CPU per 30 Hz period in mroad02/03. A 3 ms cadence could delay guest notifications for an estimated saving near 0.10 ms. The W32_2016 dispatcher used about 0.28 ms per period in short timer wakeups. The 1 ms timeout returns to CE queue maintenance, expiry and completion checks. A preliminary wait consumed the needed auto-reset signal in all 32 synthetic trials. Revisit only with evidence of a larger cost or a way to preserve those checks.

<a id="iv-profile-id"></a>
## 26 December 2026 · directory work during an IV profile read

Of 21,793 Main CPU samples during [Drive 12](#drive12), 90 reached `mkdirat`. All 90 came through the profile directory resolver while reading the active ID. The Android launch code already checks the private directory before starting IV. [The ID lookup](../runtime/win32/offline_trilogy_shim.c) now requests the existing read path when Android CE has a directory set by the app. No ID cache. Explicit creation, desktop and environment-only paths retain their behaviour.

On the Mac, 1,000 calls using a synthetic ten-component path went from 10,000 attempts to create a directory to zero. The same test kept 10,000 on desktop and ten on each explicit creation or environment lookup. [The profile check](checks/launch.py) verifies the ID and recovery. Independently moving the test folder out of the way, then issuing a guest write recreated it. Both synthetic slots matched their expected bytes in their respective folders. No recovery of previously deleted files is implied.

On `f93ff49`, two clean fixture builds matched all 12 payload entries (member map SHA-256 `72411083ec02c9f2d9af8aa28cf111686a14f6f7352f38fc31ac55be91defcc3`). Portable checks passed. Host checks passed 735 of 738, with the same three unavailable trace replays. This removes a repeated operation with a small sampled CPU share. Confirm on a new APK. The [M1 control](#host-m0) still uses the previous code.

<a id="lab-road-phases"></a>
## 26 December 2026 · timing across launches

The [driving measurements](evidence/lab-drive.csv) now include the active wait and shader switches, median requested-to-actual display time and GPU work. A retrospective split of 12 Clip Capture off runs through postroad02 found 59 gaps above 49.9 ms in 20,399 intervals when the median was under 6 ms. The eight other runs had 15 in 40,799. This split excludes the [category-on trials](#lab-booster) and the [present-timing pair](#lab-no-timing), where timing was disabled or the phase moved during the run.

The cutoff was selected after seeing the data. Builds, traffic, instrumentation and waits varied. This supports testing a shared phase in the [clock experiment](#lab-display-phase), without predicting an effect size or attributing a single gap. Check actual Queue and Acquire fences independently.

<a id="iv-reflection-readers"></a>
## 26 December 2026 · consumers of the IV reflection targets

Host replay of the [eight older frame captures](evidence/post-frames.csv) from the private archive. All frame hashes matched. [Render graph](checks/render_graph.py) output edges were counted again by draw and sampler, matching the graph totals. The original NV8 program directory identified the reading shaders.

In all four [street frames](evidence/scene-passes.csv), the 1,024² colour target at pass 19 (379 draws, 145,579 triangles) led to 91 draws in pass 28, all using `water.fxc` pixel sampler 1, `ReflectTextureSampler`. The 512² target at 21 (166 draws, 37,506 triangles) had distinct consumers including deferred lighting and vehicles. Do not combine their costs. In the four apartment frames no outside draw was linked to the first group (passes 2–3), but deferred lighting used the second.

The graph has 994–1,008 unresolved sampler uses on the road and 397 in each apartment frame. It cannot establish pixel visibility or history across frames. Retain the passes. Check actual water coverage and whether preparation can be skipped before considering a change. These counts give no timing for the current APK.

<a id="lab-post-road"></a>
## 26 December 2026 · IV shader comparison on the road

Two [control drives and both comparison orders](evidence/lab-drive.csv) with the [rainy check APK](#lab-wet), normal daytime driving, Clip Capture off, absolute sleep and exit wake on. No readbacks or deep traces. Warm caches. All exited cleanly and passed the preset, profile and reference checks. The audio underrun counter grew once in postroad05 and stayed flat elsewhere.

| Run | PS12 | GPU Mcycles / display | GPU active ms / display | Busy MHz | Skin at 120 s / peak °C | p99 ms | >49.9 ms / intervals |
|---|---|---:|---:|---:|---:|---:|---:|
| postroad01 | stock | 8.816 | 25.47 | 346.1 | 41.1 / 42.5 | 37.50 | 30 / 5,099 |
| postroad02 | stock | 8.828 | 25.54 | 345.7 | 41.2 / 42.6 | 33.33 | 2 / 5,100 |
| postroad03 | stock | 8.929 | 25.61 | 348.7 | 41.2 / 42.6 | 50.00 | 56 / 5,100 |
| postroad04 | centre | 8.137 | 25.49 | 319.2 | 39.5 / 41.2 | 50.00 | 97 / 5,101 |
| postroad05 | centre | 8.235 | 25.33 | 325.1 | 40.0 / 41.8 | 37.50 | 34 / 5,100 |
| postroad06 | stock | 8.804 | 25.73 | 342.2 | 40.5 / 42.1 | 33.33 | 9 / 5,100 |

Over 100–750 m, 35 of 36 / 35 moving windows matched by position (10 m) and speed (3 m/s). Mcycles per display were 8.961 / 9.008. Six pairs spent ≥95% of busy time in the same 342 MHz bin, giving 8.720 / 8.692. GPU work differed by under 0.6% in each comparison. The gap count was unstable even at similar GPU load. The median time from requested presentation to display was 3.96 / 6.64 ms. This is a timing clue, with camera, traffic and exact readiness unverified. Use both comparison orders and keep the launch phase visible.

**Fewer GPU cycles, more long gaps.** The guarded PS12 path logged at least 6,080 and 6,144 hits, no fallback. Over 170 s the cycle estimate fell 8.88% and 6.47%. Active time fell just 0.45% and 1.52%. With the same movement filter as above, the reduction was 7.93% (28 of 30 pairs lower) and 8.08% (24 of 27). Long intervals in those subsets were 19 → 33 and 6 → 6, stock to centre. Skin peaks were lower in both orders. These short trials do not measure energy or establish sustained cooling.

Only 30 of 47 / 38 and 27 of 46 / 41 moving windows matched, below 80%. No pair qualified at the same clock. The final control travelled 1,138 m against 942 m on the preceding run. Its aggregate CPU percentage was unavailable. Median request to display was 1.95 / 0.58 / 2.39 / 16.21 ms in launch order. Keep stock as the control. Separate [launch phase](#lab-road-phases) from shader cost with the same APK before another endurance comparison.

<a id="host-m0"></a>
## 26 December 2026 · M0 host checks and reproducibility

Two independent local clones of `d3bb1f4` used different directory names, empty build directories and separate signing keys. Both passed the portable checks, dependency setup, Android link and fixture assembly on the same Mac. [fixture_match.py](checks/fixture_match.py) matched inputs and all 12 payload members. SHA-256 of the sorted member map was `b1f47c90b82c9b2a5ca6baab4aa915349f538731b965d1c8997535f6f3cc40c7`. Signed APK hashes differed. Neither fixture went on the phone.

The [host suite](#lab-exit-default), fault tests and fixture checks close M0 with three unavailable trace replays. The first M1 Lab APK used `f0d1481`, which differs from this integration only in documentation and evidence. [Recovery after two failures](#lab-save-retry) subsequently moved the control to `59aa821`. Keep the older controls separate. A different diagnostic APK can inform the next experiment. It cannot qualify this build.

<a id="lab-heat"></a>
## 26 December 2026 · second sustained IV attempt

**Thermal stop, long02.** Same Fold8 and private [exit build](#lab-exit-default), stock PS12, Clip Capture off, [absolute sleep](#lab-sleep) on, no Samsung game classification. Collected FoldProfiler, display history, system counters and process memory totals without a scheduler trace. The car passed the [previous blockage](#lab-long) and covered 3,324 m in 566.2 s, approaching goal 10. The guard stopped the Lab app at 625.46 s from launch, 45.0 °C and status 3. Status first reached 1 at 121 s and 2 at 293 s. The copied slot was intact. After natural cooling, restored the Lab preset and verified protected data, settings and build 150.

The 330 complete windows covered 560.97 s at 30.00 displayed FPS. Of 16,829 intervals, two exceeded 49.9 ms, none exceeded 66.5 ms, p99 was 33.33 ms and the maximum was 54.17 ms. No replacements or increase in audio error counters. RSS rose from 1,384 to 1,737 MiB, swap from 21 to 89 MiB. The first 204 s and last 153 s averaged 8.85 and 10.29 GPU Mcycles per display at 343 and 386 MHz. They covered different parts of town.

This fails sustained acceptance even with smooth delivery. Neither drive finished a warm lap. The data cannot establish throttling under equal demand, energy use on USB, a memory leak or a thermal effect of sleep. Keep the route and safety limit. Test lower work per frame before repeating the long run.

<a id="lab-exit-default"></a>
## 26 December 2026 · IV exit wake and its rollback

Private Lab `f0d1481`, APK SHA-256 `2fda8eb0cf774286603770f020be4ff87223c7c227a6dd226b9bceb0ad71609a`. Same offline Fold8, original IV with Clip Capture off, stock PS12, stock presenter wait, [query handoff](#query-overlap) and a fresh process for every attempt. F10 during the street transition and once during loading. The [targeted wake](#lab-join) is active without a marker. A private `fold-stop-off` file restores the old behavior for the next process.

| Attempt | Scene / wake | Main waiting on 2000 / 2001, ms | F10 to dispatch / guest return / stop, ms | Outcome |
|---|---|---:|---:|---|
| exittrial01 | door / on | 0.006 / 0.136 | 7 / 1,193 / 1,529 | clean |
| exittrial02 | door / off | 804.23 / 999.57 | 5 / 3,004 / 3,270 | timeout, rejected |
| exittrial03 | door / on | 0.051 / 0.143 | 1 / 1,102 / 1,398 | clean |
| exittrial04 | loading / on | unknown wakers | 25 / 453 / 697 | clean |

Switch samples matched the same CE retirement wait with no reported loss. The rollback reproduced the timeout after dispatch. Switching back cleared both long idle waits. The three-second deadline and normal joins remain intact. The copied slot was unchanged in all four runs. The following cold start loaded the apartment and reached the road. The profile, settings and build 150 passed verification after each trial. Peak skin 37.9–39.0 °C, status 0.

The combined tree passed 72 project tests, 735 of 738 Fold8 tests (three private trace cases skipped), native probes and the stream test under ASan/UBSan and TSan. The independent host review confirmed the targeted predicate and real-permit priority. A synthetic worker returning from an active job while Main holds its pool lock could still block with either policy. Its reachability in IV is unknown. This fix addresses serial idle waits on exit. The separate [foreground stall](#lab-off) remains unconfirmed on this build.

<a id="lab-pool"></a>
## 26 December 2026 · what the 64 MiB increase cost

[Two Lab drives](evidence/lab-drive.csv) on Fold8, [IV setup](#lab-road-clock), Clip Capture off, stock PS12, absolute sleep and exit wake on. Temporary build `62ab3c0`, APK SHA-256 `d24cec146f942c13b6e9e1bebd1f1a369263f87bfdf7947430b9c736756f8e03`, packaged DXVK `0a13e3bb158565beee3b1d68c2d2de27ec7e1109d038c484ceab95a4f2ab86ef`. Added GPU memory events, 251 Hz Lab CPU samples and one record per DXVK pool growth request of at least 16 MiB. Timed device memory allocation before mapping. B stops automatic growth of the host-mapped pool at 16 MiB. Other pools and large explicit requests keep their policy.

**Before B** we looked for at least 5 ms less time allocating mapped blocks on Render within 10 s either side of the display sample start, without a larger spike or higher total allocation time. Both runs started at 37.9 °C and status 0.

| Run | Automatic growth | Mapped chunks ≥16 MiB, count / total MiB / allocation ms | Render near start, ms | All Render requests with flags 6, ms | Gaps >49.9 ms / intervals | Peak °C |
|---|---|---:|---:|---:|---:|---:|
| csprobe01 | stock | 8 / 384 / 36.70 | 16.04 | 16.04 | 1 / 5,101 | 42.1 |
| csprobe02 | up to 16 MiB | 21 / 336 / 39.50 | 7.48 | 20.24 | 6 / 5,100 | 42.7 |

**The visible outcome matters.** A allocated 64 MiB for a 4 MiB request on Render, taking 16.04 ms in frame 1,811. This frame still displayed after 33.33 ms. The sole long interval (#2,025) had Queue 3.64 ms before the previous display, Acquire 10.42 ms after it and Latch at 28.50 ms. It displayed at 50 ms. Even eliminating the entire allocation would not demonstrate a fix for that interval.

**Reject the smaller blocks for now.** B moved two large requests just outside the comparison window at −11.51 and +10.99 s. The last cost 10.57 ms. Mapped allocation time on Render over the full launch rose from 22.27 to 26.89 ms. The two drives peaked at 1,418 and 1,377 MiB in the GPU process counter, with different scenes. Only 32/42 moving windows matched by position and speed. Both p99s were 33.33 ms. The 1 vs 6 long intervals cannot establish a regression. Both had zero increase in reported audio underruns, clean exits and verified profiles, settings and reference 150.

**A stronger lead.** B's two longest gaps were 66.67 and 58.31 ms at #2,124 and #2,531. Between consecutive Queue events the command thread used 48.65 and 39.57 CPU ms, median 7.33. Of 21 samples there, 10 and 8 consecutive samples hit Bionic `__ioctl` across 42.30 and 27.98 ms. There were no such sequences longer than two samples in A or [Drive 12](#drive12). Neither Queue fell inside the same-numbered CPU Present.

**Allocation or waiting?** Matched the [release symbols](https://github.com/The412Banner/Banners-Turnip/releases/tag/v27.0.0-20261222) to the loaded Turnip build ID `536bbb0811563460dc6e15bdc0f1a51199265a38`. All 18 samples came through `kgsl_bo_init+0xe8`, at the call with request `0xc0300934` ([KGSL_GPUMEM_ALLOC_ID](https://gitlab.freedesktop.org/mesa/mesa/-/blob/f5b314d7e32c9c501700d54cb0204f39627680d0/src/freedreno/vulkan/tu_knl_kgsl.cc#L386)). Four samples elsewhere went through a timestamp wait. The spans between samples do not measure the duration of a single call.

The command thread gained 32 then 64 KiB at #2,124. The queue thread released 32 then 16 KiB. At #2,531 the corresponding pairs were +128 / +256 and −128 / −64 KiB. This fits [Turnip command stream growth and retention of the last buffer](https://gitlab.freedesktop.org/mesa/mesa/-/blob/f5b314d7e32c9c501700d54cb0204f39627680d0/src/freedreno/vulkan/tu_cs.cc#L502-588). Unwinding ended at the allocation. The owner of that buffer and the dependency on these frames remain open. Test reuse of secondary command buffers separately from DXVK memory pool size.

<a id="lab-booster"></a>
## 26 December 2026 · separating two game classifications on Fold8

The Android shell rejected the [old game flag](https://developer.android.com/guide/topics/manifest/application-element#isGame) on Lab. Private build `717315b` sets `appCategory="game"` instead. Its APK SHA-256 is `3be82564a5cfc0e08ad5675ecd61731a2e0b3dbd2bca36a9641c615f766d14b5`. Against the `7989080` control APK `778084ced96736396243f0f619a38df4c3d16ad26f5b3e6a9a94eaa4f911ded7`, only the packaged manifest differed. Android recognized it as a game in standard mode. Samsung Game Booster+ 2.0.00.37 still excluded Lab from its clock list after a full launch.

[boostroad01](evidence/lab-drive.csv) used this Android category alone, without Samsung overrides. Same [Fold8 setup](#lab-road-clock), IV, Clip Capture off, stock PS12, absolute sleep and exit wake on. FrameTracer and scheduler. 5,100 intervals at 30 Hz, p99 37.5 ms, 12 above 49.9 ms, max 83.23 ms. Lab used 64.29 CPU ms per interval. Peak 39.8 °C, status 0. No new audio underruns. Clean exit with verified settings, slots and reference. No matched thermal control yet.

The [Samsung category](https://galaxystore.samsung.com/detail/com.samsung.android.game.honeyplayplus?cntyCd=IDN) switch for the exact Lab label opened the per-game panel for `com.gta4recomp.fold8.lab`. Both limits started unchecked. A preview of the CPU slider was discarded. After turning the Samsung category back off, [Android Game Mode](https://developer.android.com/games/optimize/adpf/gamemode/gamemode-api) still said performance. Restored standard on Lab and verified it on the next entry. Compare limits only within the same category, Android mode, APK and launcher settings. Verify actual frequencies from Perfetto and KGSL rather than inferring them from scale position.

### Separate the clock slider from game classification

[Five fresh drives](evidence/lab-drive.csv) in order on the same APK, route, preset, Clip Capture off, stock PS12, absolute sleep and exit wake on. Android recognized the game in all five. With the Samsung category on, Game Mode switched automatically to performance. For caproad03 we explicitly selected standard on Lab and checked it in the foreground at both ends of the sample. Only caproad02 changed a limit. C40 means tapping 40% of the CPU slider travel from Min to Max. The scale gives no MHz reading. The GPU limit stayed unchecked.

| Run | Samsung / Android / CPU limit | CPU 0–5 MHz | App CPU ms / Mcycles | GPU MHz / busy % / Mcycles | p99 ms | >49.9 ms / intervals | Peak skin °C |
|---|---|---:|---:|---:|---:|---:|---:|
| boostroad01 | off / standard / off | 1,820 | 64.29 / 117.04 | 340 / 77.1 / 8.74 | 37.5 | 12 / 5,100 | 39.8 |
| caproad01 | on / performance / off | 1,031 | 98.43 / 101.14 | 305 / 84.6 / 8.70 | 50.0 | 178 / 5,047 | 37.9 |
| caproad02 | on / performance / C40 | 1,059 | 98.18 / 103.46 | 311 / 83.4 / 8.67 | 50.0 | 150 / 5,083 | 37.9 |
| boostroad02 | off / standard / off | 1,593 | 73.28 / 111.73 | 344 / 77.1 / 8.84 | 33.3 | 4 / 5,100 | 39.0 |
| caproad03 | on / standard / off | 1,055 | 97.55 / 102.51 | 310 / 83.3 / 8.67 | 50.0 | 157 / 5,072 | 38.5 |

Frequencies are weighted by Lab execution time on cores 0–5 and by KGSL busy time. App CPU covers every core. Perfetto `cpu_cycles_per_thread_in_interval` agreed with scheduled runtime to 0.00001 ms per displayed interval. CPU ms and both cycle totals use the same interval count. These short USB sessions cannot measure energy savings or establish sustained throttling.

Between 100 and 750 m, matching position within 10 m and speed within 3 m/s gave 0 vs 70 long intervals in 33/41 matched windows for boostroad01 vs caproad01. Both cap runs matched 34/42 windows with 71 vs 40 long intervals. The return pair had 45 vs 1 in 35/47, below 80% coverage. Camera and traffic were uncontrolled. The slider did not reduce the observed CPU frequency or restore pacing. Do not rank the two cap settings from this one pair.

**Where time went.** The two performance-mode runs had 703 and 648 Render spans with over 16.67 ms off CPU between one completed Present and the next entry. Both category-off drives had zero. Perfetto `thread_state` shows Main waking Render after 99.5% of the blocked time in those spans. During that sleep Main ran for 74.7% and 76.7% of the time. Workers 2004–2006 ended most of the remaining Main sleeps and themselves ran for over 93% of that overlap. This is a timing dependency. No stack samples in these runs identify a particular game routine.

**Standard did not rescue this category.** The last drive started at 1,000 MHz on the same cores over 30 s. It had 608 long off-CPU spans with the same Main wake pattern. Only 27/47 moving windows matched boostroad02, with 0 vs 37 long intervals. Leave Samsung classification off. A GPU cap has no demonstrated target here. Prefer testing work reduction on Main and the busy workers. Revisit the limits if a sustained run shows a thermal loss that the clock policy can prevent without introducing these stalls.

**Where the slot slipped.** Match each displayed buffer by its present fence. For caproad01/02/03 only 8/1/4 of the long intervals had Queue later than the previous display plus 33.333 ms. The acquire fence missed that slot in 158/76/76. In another 8/54/74 the buffer was ready but the requested time was late by a median 4.05/1.91/0.40 ms. All of these had consecutive buffer numbers and late latches. Moving the request alone cannot make a late buffer ready.

**How often could a GPU limit bind?** With the Samsung category on, only 0.73%, 0.69% and 1.79% of KGSL busy time exceeded 342 MHz. A lower ceiling risks running out of time in heavier scenes. On the [long stock drive](#lab-heat) outside the category, 18 of 55 disjoint 10.2 s blocks used over 282 million estimated busy cycles per second and one reached 355 million. Sum the [active time at each frequency](checks/versus.py) times its reported MHz and divide by elapsed meter time. This screens for headroom assuming the same work. It cannot predict voltage, heat, scheduling changes or the slider's frequency mapping. We did not apply a GPU limit.

The CPU checkbox first appeared active again after saving the reversal. A fresh list and exact Lab panel confirmed both limits off before any new run. Restored Samsung category and Android standard on Lab. All five drives ended cleanly, with unchanged underrun counters within each run. Profile, settings and reference 150 passed verification.

**A separate Android option is unavailable.** On this Fold8, [PowerManager.isSustainedPerformanceModeSupported()](https://developer.android.com/reference/android/os/PowerManager#isSustainedPerformanceModeSupported()) returned `false` in the [M1 Lab](#lab-campaign) process during m06. The [window request](https://source.android.com/docs/core/power/performance) was left off. This query does not test ADPF or Samsung Game Booster+.

<a id="lab-no-timing"></a>
## 26 December 2026 · driving with and without Vulkan present timing

[Two launches](evidence/lab-drive.csv), same [Fold8 setup](#lab-road-clock), IV, Clip Capture off, stock PS12, exit wake on, 30 Hz cap and FIFO. Private branch `daca006`, APK SHA-256 `52ac78cb48bf66bf4d9e6aadd07b56a3ad0ef4837ae8602b3345ac86263e875d`. Only etroad01 used [DXVK's present timing opt-out](https://github.com/doitsujin/dxvk/blob/19ed75f/src/dxvk/dxvk_device_info.cpp#L635-L661). Both presentTiming and presentWait2 changed together. Both clean exits, unchanged owner settings, profiles and reference.

| 170 s sample | Timing | Gaps >49.9 ms / intervals | Max ms | Queue to display p50 ms | Acquire late, request on time / late | Presenter / app CPU ms per interval | Peak skin °C |
|---|---|---:|---:|---:|---:|---:|---:|
| etroad01 | off | 17 / 5,101 | 58.31 | 20.48 | 16 / 1 | 7.46 / 74.83 | 41.4 |
| etroad02 | on | 27 / 5,099 | 116.45 | 21.38 | 23 / 4 | 7.50 / 74.77 | 41.9 |

37/45 moving windows matched by position and speed. Four vs sixteen long intervals per 1,888 matched intervals. The camera and traffic were uncontrolled. Timing off still missed displays and used similar presenter CPU. Keep the existing default. One history entry was replaced in etroad02. One and ten Queue records respectively fell outside the same-numbered CPU Present, so use display fences independently of CPU attribution.

Perfetto recorded 1,266 and 1,750 Lab GPU memory changes. All increases came from DXVK command or shader threads. The two requested KGSL allocation events returned no rows and there were two ftrace setup errors in each trace. Process memory changes cannot rule out a driver allocation on Render. Keep only the working GPU counter in the next phase probe.

**Two different leads.** Before the measured window, both traces contained a 64 MiB increase on Render. Frames 1,686 and 1,661 reached CPU Present 8.39 and 9.18 ms later. Their display intervals were 50 and 37.5 ms. Test the allocation size and pool separately from the four largest in-window stalls on etroad02. Those four coincided with the four highest `dxvk-cs` CPU times between consecutive Queue events, 41.75–77.71 ms against a 6.96 ms median. Queue to Acquire still took 13.82–16.06 ms. Render had spent no time on cores 6–7 in the preceding 100 ms in any of the 27 long intervals. The [category probe](#lab-booster) also had a 70.55 ms command-thread burst at its worst interval. Profile that thread before changing affinity.

<a id="lab-long"></a>
## 26 December 2026 · first sustained drive attempt

**long01 failed the route.** [Fold8 Lab conditions](#lab-replay), build `e04b2d6`, APK SHA-256 `491f4fff4409b51db7493868dfe89f77b2841adc55d66c71a19abd43cb4803be`. IV, Clip Capture off, stock PS12, [stock wait](#lab-sleep), exit wake on. Enabled two one-shot diagnostics for the [query lock](#query-overlap), FoldProfiler, display history and counters without scheduler tracing.

The 21-minute request reached eight goals and covered 2,843 m. At 452.7 s the car came within 27.66 m of goal 8, outside the 23 m acceptance radius. It remained nearly stationary with no traffic-light flag. Two retries ended in `road-blocked` at 531.6 s. Display and audio continued. Neither query diagnostic fired. F10 closed cleanly. The original profiles, settings and reference passed verification. Keep the route failure and check another run before changing the destination.

Across 530.37 s of polling, including the stop, there were 15,911 intervals, 30 Hz, p99 33.33 ms, four gaps above 49.9 ms, max 62.48 ms, no gaps above 66.5 ms. Audio underruns stayed at the first count of two. RSS grew from 1,392 to 1,803 MiB, mostly anonymous. Peak 1,805 MiB. Skin rose from 37.8 to 43.8 °C, status 2. At the end GPU clocks and busy cycles per display were higher while the car was stopped. Different views preclude a throttling comparison.

<a id="host-precise"></a>
## 26 December 2026 · repeat the compiler comparison before changing gameplay

On Mac, fresh lifts from `d92d714` with the same NDK at -O2 reproduced **all four** [precise](evidence/ce-precise.csv), [stress](evidence/ce-precise-stress.csv), [decode](evidence/ce-precise-decode.csv) and [geometry](evidence/ce-precise-geometry.csv) CSVs byte for byte with [ce_precise.py](checks/ce_precise.py). Plain Unicorn disagreed with the masked Intel result model on 17/80 stress inputs. The ordinary build differed from that model on 21 special inputs and one separate decode case. Ordered SSE alone and precise matched on all 80 + 27 and agreed with each other. The 80 geometry cases passed. No failure in play has been attributed to these synthetic values.

On the 16 paths counted once, ordinary / ordered / precise executed 23,778 / 26,354 / 17,314 ARM64 instructions. Precise cut state accesses from 9,774 to 1,944 while stack accesses rose from 230 to 454. In three otherwise matched Lab packages, the runtime library's text section measured 46,184,104 / 55,083,656 / 56,509,824 bytes. Test device CPU time, memory and missed frames before picking a compiler mode.

**Packed SSE masks.** Applied Runtime's `3f71ed5` alone to the same precise setup (`9053438`). All four CSVs matched byte for byte, including the path counts. The 13-function probe shrank from 23,420 to 10,656 bytes. In the complete 47,333-function package, text shrank by only 102,336 bytes (0.18%). For the 3,827 lifted functions sampled in [Drive 12](#drive12), summed symbol sizes fell from 9,495,184 to 9,474,424 bytes. The physics subset saved 360 bytes. The corresponding ordinary subset across all threads was 6,980,928 bytes. Retain the experiment on its branch. Code footprint alone provides little reason to add the new masks.

**Stopped on Mac.** Moving rare vector NaN handling into [preserve_all](https://clang.llvm.org/docs/AttributeReference.html#preserve-all) helpers saved only 3,348 of 3,906,200 code bytes in the probe objects. Outlining scalar handling too saved 1.7% but raised stack accesses to 700 and added calls rejected by the existing stress check. Keep the original inlining. Revisit if instruction-cache misses show up on a hot path.

**Deferred scalar NaN handling.** Runtime's separate Mac prototype reduced the 16 precise paths from 17,314 to 16,815 instructions. All 203 final states agreed. On 26 GJK inputs it introduced further changes in the order of adjacent guest writes relative to x86. The independent unpack change preserved write order but saved only 0.97% on `gjk_search`. Dropped both. Reconsider if ordering can be preserved on a larger fraction of measured work.

**Repeated stack pointer loads.** In [Drive 12](#drive12), 1,076 of 16,952 Render CPU samples landed in `L_00DB6180`. The app and symbol build IDs matched. Runtime found 545 on loads involving the guest stack pointer. Ordinary / precise ARM64 had 21 / 7 such reads and 30 / 12 writes. This is potential coverage only. Sampling can attribute a stall to a nearby instruction.

Increasing [LLVM capture tracking](https://github.com/llvm/llvm-project/blob/llvmorg-19.1.7/llvm/lib/Analysis/CaptureTracking.cpp#L36-L48) to 512 or providing [separate storage information](https://clang.llvm.org/docs/LanguageExtensions.html#builtin-assume-separate-storage) reduced the summed text of 3,827 sampled lifted functions by 7.72% or 20.65% in isolated recompiles. Both reordered stores in a synthetic interrupted push sequence. A prior write was missing when the fourth push failed. Forcing order saved only 24 bytes in this function and added work to short sequences. Leave these options off. Revisit with a way to preserve completed writes and restore the guest stack pointer on faults. The ordinary and precise paths also need the latter check. No gameplay failure has been traced to this probe.

<a id="lab-display-phase"></a>
## 26 December 2026 · what the two presenter clocks measure

Private diagnostic `c761708` added sparse Vulkan timing records to [the stock wait](#lab-sleep). APK SHA-256 `bae1f9465caafa0c7288adc7a3bfa1a005405331dd013de89bfda25806ea2dc5`, DXVK `a364652b5918ba917a5a5f500630bbbc2267e272b208420f5c9ff2ded0c865d8`. Same offline Fold8, 60 Hz, IV, Clip Capture off, stock PS12, exit wake on. Unmodified reference and original profile checked after three clean exits.

* **Startup.** In phstart01 Perfetto rejected the text config. All 20 local Vulkan stage times still matched the raw SurfaceFlinger history exactly. Fixed the whitespace and repeated. In phstart02 the 20 sampled stage times matched the history to the nanosecond and FrameTracer within 1 ns, accounting for the two clock snapshots. Vulkan IDs 21–38, 512 and 1,024 were exactly 20 ahead of the numbered SurfaceView frames. The first targeted frame was ID 24.
* **Gameplay.** In phpark01 all ten reports inside the measured window matched both sources exactly, with the same ID offset. All ten requested times matched the first history field. The requested timestamp was about 0.56 ms past the preceding nominal refresh on these samples. Request to display was 16.097–16.107 ms. Queue to display was 35.23–39.63 ms. Over the whole 170 s, 5,101 consecutive displays, 30 Hz, max gap 41.67 ms, status 0 and peak 38.3 °C. These are probe runs.
* **Which frame waits.** [DXVK D3D9](https://github.com/doitsujin/dxvk/blob/19ed75f/src/d3d9/d3d9_swapchain.cpp#L1141-L1153) waits for an older ID. On the ten parked samples the presenter wait for N finished 83.23–83.25 ms after N was visible. The CPU Present call for **N+3** returned 37–103 µs after that wait. In phstart02 the same two ranges for the twelve samples from SurfaceView frame 9 onward were 99.90 ms and 29–178 µs. Do not count this offset as player latency.

This agrees with [Android's local timing report](https://android.googlesource.com/platform/frameworks/native/+/refs/heads/android17-release/vulkan/libvulkan/swapchain.cpp#3281) on this device. The host translation still returned zero. Test one phase shared by submit and wake using recent actual display times. Keep the existing fallback for stale reports, unknown domains or different presentation modes. Do not force a global clock conversion.

<a id="lab-road-clock"></a>
## 26 December 2026 · repeated drive with the stock presenter wait

[Two launches](evidence/lab-drive.csv) of the [Drive 12 APK](#drive12), same Fold8, scene and settings, absolute sleep disabled. FrameTracer and scheduler enabled without stack sampling. Clip Capture off, stock PS12, exit wake on. Both exited cleanly and the profile, saves, settings and reference passed verification.

| 170 s sample | Intervals | p99 / max ms | >49.9 ms | Queue to display p50 ms | Acquire to display p50 ms | Presenter / app CPU ms per interval | Peak skin °C |
|---|---:|---:|---:|---:|---:|---:|---:|
| clkdrive01 | 5,099 | 33.33 / 41.67 | 0 | 32.82 | 19.74 | 7.51 / 74.96 | 41.7 |
| clkdrive02 | 5,100 | 33.33 / 58.32 | 12 | 20.45 | 6.83 | 7.49 / 75.31 | 41.6 |

Both have complete, exact [display joins](checks/sf_frames.py). The third latency field equals Queue before Acquire on 31/5,100 and 3,645/5,101 displays. Using it gives only three late buffers on the second drive. On **all 12** long intervals, the display request was within 33⅓ ms of the previous display and the actual acquire fence fell later. Upstream scheduling can do this too. At #4735 Render spent 9.74 ms runnable and Queue to Acquire took 9.28 ms.

Only 32 of 42 and 44 moving windows on the 100–750 m segment matched within 10 m and 3 m/s, below 80%. Those pairs had 0 vs 7 long intervals. Traffic and camera were uncontrolled. Keep both runs as evidence of variation under the same wait. Check the relationship between the initial display phase, the presenter wakeup and actual Queue time.

<a id="query-overlap"></a>
## 26 December 2026 · overlapping spatial queries

The [Drive 10](#lab-off) scheduler trace ends normal work with a handoff from Main to worker 2016, then wakeups of 2015, 2014 and 2014 again. Overlap reached 94 µs in this group versus at most 13 µs in the preceding 31 groups. Main began its 50 ms loop within 8 µs of the final wakeup. Scheduling alone cannot identify the lock.

**Reproduced on Mac.** The first spatial query in a group enters a shared critical section. The last query leaves it. They can run on different workers. The CE runtime tracks ownership by thread and ignores a leave by a different thread. With two live workers, a zero group count and the original owner finishing first, Main stayed blocked in 20/20 trials. Reversing exit order gave 0/20. A second lab test ran the real lifted query entry with a synthetic job barrier under ASan and UBSan and got the same split. Worker shutdown freed the section. These are controlled schedules, not a frequency estimate for play.

**Repair.** [The thread test](../tests/win32_worker_shutdown_test.c) and the lifted entry both passed with `3a15aa3`. Under both ASan/UBSan and TSan, blocking after the count reached zero fell to 0/20 in each order. Only the IV query section tracks a group. The first worker enters on behalf of the group. The paired final decrement and Leave can release it on a second worker while both remain alive. The same leader must wait if it starts the next group before that Leave. Ordinary recursive entries still belong to a thread. No worker unlocks another worker's pthread mutex. [Windows implementation notes](https://learn.microsoft.com/en-gb/windows-hardware/drivers/debugger/displaying-a-critical-section) describe counter behavior but [the Win32 contract](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-leavecriticalsection) requires ownership.

**Remaining risk.** A blocking nested entry by another participant could stall the group. A review of the active handler's direct paths found none. Indirect calls remain possible. The [first long run](#lab-long) with diagnostics on the old behavior did not reproduce the freeze. Keep the Drive 10 cause open and inspect the workers on the next stall.

<a id="lab-campaign"></a>
## 26 December 2026 · opening IV mission, isolated Lab profile

Two launches with the [Drive 12 build and switches](#drive12), a fresh disposable profile with no slots and ordinary keyboard controls. No teleport or driving script. Verified the new game, skipped the remainder of the opening cinematic, drove Roman's car and tested the map. The first run ended after 659 s at the docks with slow sequential steering. In the second, combined steering and throttle reached Hove Beach. The car stuck under pipes. Exiting and re-entering still worked. Stopped after 510 s. Peak skin 42.9 and 42.8 °C, status 2. Audio underrun counters stayed at the first reported 6 and 4 respectively. No deadlocks or audio errors reported by the mixer. Both exited cleanly.

Neither attempt reached a save. The first settings check rejected a one-byte change at offset 296. Clip Capture stayed off. Verified the change in Lab, then restored its exact test preset after cooldown. The second returned unchanged. Rechecked the copied profile, original files, settings and reference after both.

**Third attempt.** Same build and switches, new empty profile. Cleared the ramp and reached the last streets before the apartment. At 665 s opened the full-screen map. At 681.5 s the guard stopped Lab at 45.0 °C and status 3. No save and no clean exit. After cooldown the reserved recovery restored the exact template, removed four trial signals or outputs and checked the preset, original files and reference.

**Fourth attempt.** [Candidate M1 APK](#lab-exit-default), absolute sleep, Clip Capture off, empty Lab profile. Passed the ramp and reached Hove Beach. Exited with F10 at 660.6 s before saving. Peak 44.6 °C, status 2. Underruns stayed at six over 327 reports. All settings, template and reference checks passed. Of 548 s of driving, only 144 s had a key held. Median host delay between keys inside a sequence was 0.94 s. On the ramp the vehicle rolled back between observations. Shorten these gaps and exercise a deliberate suspend and resume separately from sustained testing.

**Fifth attempt and lifecycle.** Same M1 candidate as the fourth. Three deliberate returns to the launcher from the opening drive, then back to the same Lab process. One game thread start. No capture or inputs while suspended. At the ramp, above the ramp and near the apartment, the app retired its surface in 6.256 / 6.467 / 6.339 ms. After pauses of 101.78 / 131.79 / 101.86 s, the first new CPU Present began 134 / 139 / 130 ms after the profiler resume events. These are CPU timings. They exclude the delay to a visible image. Verified the scene, steering and throttle after returning. No physical folding or screen lock.

The third return showed a police encounter, then the game restarted the mission at the docks. The second drive ended inside a warehouse. No completed mission or new slot. F10 closed cleanly. The template, preset and original data matched. Peak 44.0 °C, status 2. All 36,409 CPU Present records were complete with no failures, skips or thread changes. The mixer reported seven underruns throughout 606 reports, no deadlocks or errors. Dialogue subtitles were visible. No listening test. Exclude these interrupted sessions from endurance comparisons.

**Input trial m06.** The same M1 APK ran with a local, offline [Android instrumentation](https://developer.android.com/reference/android/app/Instrumentation) test targeting only Lab. It sent timed combinations to the game's keyboard handler and inspected the game surface through [PixelCopy](https://developer.android.com/reference/android/view/PixelCopy). The test used a new, empty copy of the Lab profile. This tests the game's response to keyboard events, excluding physical input delivery. Confirmed a fresh start, the drive with Roman and dialogue subtitles. An unexpected Android activity timestamp at 165.46 s triggered the guard. The instrumentation process ended during the forced Lab stop. No slot had been saved. Peak 38.1 °C, status 0. After the device was idle again, restored and verified the Lab template, preset and original data. Exclude from exit and endurance results.

**m07.** Same instrumentation. After the car tipped onto its side the game returned to the docks. The second drive reached Delaware Avenue. A planned trip to the launcher produced `nativePause(1)`, followed by an aborted handoff and a recent-activity check failure. No confirmed resume, F10 or slot. The last periodic sample was 42.9 °C at status 2. A separate check read 43.0 °C. After cooling, verified the restored Lab profile, original files and settings. Leave instrumentation out of lifecycle acceptance.

**m08.** An uninterrupted attempt on the same APK. The first drive ended on the wall under the pipes. A retry in the same process passed the ramp and reached the safe house block. Exited with F10 before reaching the marker, peak 44.7 °C at status 2. No new slot. One startup, complete CPU Present history with no failed or skipped Presents, no change from the first audio underrun in 216 reports. The guest logged teardown and `STOP_COMPLETE` before the controller stopped the remaining Lab process. The instrumentation runner reported a process crash on that stop. Do not count this as an independent clean exit of the test runner. Verified the template and all protected fingerprints.

**m09.** The owner-activity timestamp changed 106 s into the process, after the intro and before the first steering command. The controller stopped Lab and confirmed no new slot. After the idle check it restored the preset and template. Originals matched. The timestamp alone does not identify who or what caused it.

**m10.** On the same empty profile and APK, the opening played for over four minutes before the drive. Reached Broker Bridge on the way to the marker. F10 closed the guest before the temperature limit. Peak 44.6 °C at status 2. One startup, 18,286 CPU Presents with no failures or skips. No new slot. As in m08, the instrumentation process reported a crash after the guest stop. The Lab template, preset and original fingerprints matched after exit. Continue with a shorter intro to leave more time for the drive, then verify cold loads independently.

**m11.** Same build, earlier skip of the opening. Hit a dead end near the destination. After 608 s, peak 44.0 °C at status 2. Guest F10 and template restore completed, same instrumentation caveat. No failed or skipped Presents in 18,005 frames, no increase from seven reported underruns in 300 mixer samples. No new save. Stop repeating the same steering trial and test cold load and manual write using an existing verified one-mission copy separately.

**m12, ordinary game without an instrumentation package.** Loaded a fresh copy of the pre-existing `SGTA411` as the sole slot with one completed IV mission. The apartment was visible at 61 s. Walked back to the bed, used the on-screen F prompt and selected the first empty slot. The save menu showed The Cousins Bellic on the old slot. Confirmed the write, waited for the activity indicator to clear and saw control return. `SGTA400` appeared, 1,982,878 bytes with one completed mission and different contents. The input autosave matched byte for byte, no temporary file remained. F10 closed the guest cleanly, 139 s, peak 40.1 °C at status 1. Verified the Lab preset and original data. This tests loading an existing autosave and producing a new manual save.

**m13.** Fresh process, same M1 APK, only the new `SGTA400` copied from m12. The apartment and $25 balance were visible at 70 s. Walked through the door to the landing, turned and came back. Clean F10, 116 s, peak 39.5 °C at status 0. Verified that the manual slot still matched m12 byte for byte, there was no autosave, no temporary files and one mission passed. The two launches had no failed or skipped Presents. Underruns stayed at the first six in each, with no reported audio deadlock, ordering or OpenAL errors. No subjective audio test. The complete chain from a newly finished mission remains open.

**warning01, failed overwrite and successful retry.** Same ordinary APK and manual-only start as m13. In this disposable copy only, an empty directory at the otherwise absent `SGTA400.bak` made publication of a new generation fail. Confirmed overwriting slot 1 in the UI. The game still displayed the saving animation. The Android warning was visible at 116 s and stayed during the return to gameplay, save menu and slot 2 confirmation at 163 s. Its left edge briefly overlapped the game message. After confirming slot 2 the warning cleared by 172 s. Control returned. Clean F10, 185 s, peak 38.4 °C at status 0. Removed only the test directory after checking its identity. Slot 1 was byte-identical to m12, slot 2 different and structurally readable with one completed mission, no temporaries. Lab template, preset and originals verified. This is a real failed publication, with the older warning logic. A separate host trial found that simply reopening for write could clear it. Retest after fixing that case.

**A pause is still expensive.** The last 392 recorded Presents with the map open had medians of 4,239 draws and 109,150 constants per frame. A 429-frame street sample just before the transition had 4,159 and 103,480. The GPU reported 79–81% busy in the last seconds. In m03, five frames with zero draws separated the street and map. From frame 19,799, draws repeated at a lag of 40 frames in 399/399 comparisons. Each period had 26 frames at 4,239 and 14 at 4,238. That stretch accounts for 2.85% of draws in the session. A static world behind animated UI could explain it. To distinguish geometry from the UI, look for continuing shadow draws in a separate FoldBatch capture before removing any work. No thermal attribution.

<a id="drive12"></a>
## 26 December 2026 · IV CPU samples on the road

[Drive 12](evidence/lab-drive.csv) used `d92d714`, Lab APK SHA-256 `0ffa3324efb17bdea7f21459d68f196106aff765a4a037c28f5f98be4944cbd6`, the [same DXVK](#lab-sleep), Clip Capture off, stock PS12, absolute sleep and exit wake on. Same Fold8 and test scene as [Drive 11](#lab-fences). Verified exit, original settings, saves and reference. The 1,105 m route finished normally. The 170 s display sample had one 58.33 ms gap in 5,099 intervals.

**Frame 1,857.** Milliseconds from the previous display were 39.520 at entry to Present, 39.717 at return, 40.465 at Queue, 42.113 requested, 54.082 at Acquire and 58.333 at display. Queue was asynchronous. The [reader](checks/sf_frames.py) originally excluded this exact display because its Queue missed the CPU interval. The two SurfaceFlinger streams agree on all 5,100 consecutive display timestamps. The third latency field matches Queue five times including this frame. Keep the CPU match unresolved for this frame. Eight Render samples between +7.09 and +34.98 ms point to the same [Turnip allocation call](https://gitlab.freedesktop.org/mesa/mesa/-/blob/f5b314d7e3/src/freedreno/vulkan/tu_knl_kgsl.cc#L386). The unwinder stops inside the driver. This locates sampled CPU work. The exact call duration and requesting resource remain unknown.

**Cost.** The presenter used 0.057 CPU ms per interval. Lab used 69.41 in total, including Main 17.11, Render 13.24, workers 2004–06 together 12.08 and worker 2009 another 5.93. Drive 11 had different traffic and tracing. Its 69.06 total is not an A/B control. Perfetto sampled CPU clocks at 251 Hz with the Lab command line selected. Of 87,526 Lab samples in the window, 82,831 had no reported unwind error. Resolve the app with build ID `1c821f72352f30f6fc0ba44531335e03f50da0e0`. The top two leaf functions on 2009 account for 3,326 samples, about 2.6 CPU ms per interval. They and the two busiest collision routines are candidates for the same [register optimization](../RECOMP-PLAN.md#native).

**Spend elsewhere first.** The separate guest streaming arena reported zero current and peak bytes and zero discard calls at both drive boundaries. This rules out repeated discards in that arena on this drive. The unrelated FoldStream wait path ran 1,894 times with nine timeouts and no failed waits. Leave the arena optimization out. Test the compiler switch against both the existing control and ordered SSE alone.

<a id="thread-storage"></a>
## 26 December 2026 · retrying guest thread allocations

On the Mac at `184e476` and `c24cc71`, [the real CE allocators](checks/audit/stacks.c) passed with ASan and UBSan on 16 KiB pages. The old 256-entry return list could lose space. Allocating all 352 minimum stacks twice now preserved each guard and live value. All 256 heap fallbacks returned to the starting heap cursor. Injected failures in the pool, heap and last of 252 thread information blocks allowed the next attempt to succeed. An address alone still cannot identify a stale return after reuse. No evidence connects these defects to the foreground freeze. The host suite passed 734 of 737 tests with three private trace skips. All 72 portable checks passed.

<a id="lab-sleep"></a>
## 26 December 2026 · what the limiter costs at 30 FPS

Two fresh builds of the empty fixture on the same Mac at `6c102dc` [matched](checks/fixture_match.py) on inputs and all 12 payload members. SHA-256 of the sorted member map was `e8d3bfb968e6b1b94bca8587aee18f0999ae3d98d20d8f77748ae23a23f66c62`. Separate paths and debug keys, no fixtures installed. The playable APK for the wait trial has SHA-256 `c7e692af4bd2e08d1061dce8ed1bd7f2c105a140d7b48fa33cc6a23606282bac`, DXVK `9251f1732e19d041430acc2eee1970de502b2a01e12feb571dc78ff3e11dd0f7`.

The [Drive 11 and Park 1/2 traces](#lab-fences) in the same 170 s display windows give 7.514 / 7.488 / 7.514 ms of on-CPU time on `dxvk-frame` per displayed interval. The whole Lab process used 69.06 / 54.68 / 54.17 CPU ms respectively across all cores. Sum the intersection of Lab Running slices with the display range under the measured Perfetto clock offset. No reported data loss. Independent analysis of the longer drive trace found 7.51 ms. The [pinned sleep](https://github.com/doitsujin/dxvk/blob/19ed75f/src/util/util_sleep.cpp#L60-L104) leaves 2 ms plus a sixth of the wait for polling on Linux. At 30 Hz this can occupy about 7.56 ms per frame.

**Decision before testing.** Change only the [presenter](https://github.com/doitsujin/dxvk/blob/19ed75f/src/dxvk/dxvk_presenter.cpp) sleep on IV. Use the same [absolute monotonic deadline](https://man7.org/linux/man-pages/man2/clock_nanosleep.2.html), retry interruptions and fall back to DXVK on error. Use one APK, the same clock, 30 Hz limit, queue, IV preset, warm caches and exit wake, with PS12 and ADPF off. Compare two parked controls then both orders. Seek ≥80% less presenter CPU per displayed interval beyond control variation, lower process CPU, ≥29.7 FPS, no reproducible increase in long gaps, p99, heat or failures. Check the [sustained limits](../RECOMP-PLAN.md#sustained) on the road. Only try a short spin if problems appear.

**Six [parked runs](evidence/lab-wait.csv).** Fresh processes, 5–175 s in each, Clip Capture off. Same camera, position, game time and weather in all 1,700 observations per run. Median vehicles varied from 6 to 18 in A/A and 6 to 7 in A/B/B/A. Verified the wait switch and clean exit on each launch. All 30,607 numbered display times matched the SurfaceFlinger history. The probes include FrameTracer and scheduler tracing throughout.

| CPU ms per displayed interval | A01 | A02 | A03 | B04 | B05 | A06 |
|---|---:|---:|---:|---:|---:|---:|
| Presenter | 7.522 | 7.493 | 7.511 | 0.066 | 0.065 | 7.511 |
| Lab, all threads | 52.37 | 56.07 | 53.79 | 49.42 | 49.03 | 54.28 |

Cross-check with [Perfetto's CPU tables](https://perfetto.dev/docs/analysis/stdlib-docs). Using `cpu_cycles_per_thread_in_interval` over the same display intervals reproduced Lab CPU time to five decimal places. Frequency-weighted CPU estimates were 95.17 / 96.84 / 90.35 / 77.92 / 76.12 / 89.08 Mcycles per display. These estimates use scheduled time and reported frequencies. They do not measure retired instructions or energy.

**Result.** Presenter CPU fell 99.1% and process CPU fell 8.1% and 9.7% in the two orders. The A/A process difference was 7.1%. Main and Render together took 1.41 and 1.23 ms more in B. All six averaged 30 FPS. Only A02 had gaps over 49.9 ms (5). In A/B/B/A, p99 was 37.50 / 33.33 / 33.33 / 33.33 ms. Peak skin rose across the series from 38.6 to 40.3 °C despite similar starting readings. No energy or cooling conclusion.

**Unresolved.** Median Queue to display was 38.14 / 21.57 / 19.38 / 34.86 / 20.07 / 20.43 ms. In A01 and B04, 4,981 and 3,690 buffers respectively queued before the previous display. In each other run at most five did. Both waits show both patterns. This measures a portion of frame latency. Verify the actual presentation clock and startup phase, then test moving and sustained play before changing defaults.

<a id="iv-private-slots"></a>
## 26 December 2026 · protecting the last complete IV save

**Mac, synthetic CE files.** Guest copy, move and delete could bypass the pending writer. Runtime's first fix (`84ac122`) still allowed guest changes to private temporary names. An independent replay found a new loss. Starting with two complete IV files, copying one byte then two bytes over the live slot left only two and one byte. Both prefixes are too short to identify a format. A stop after replacing the live slot could also leave the sole complete copy in `.bak.tmp` and discard it during recovery.

The [integration](../runtime/win32/kernel32_shim.c) at `454d0a8` reserves numbered slot sidecars for the VFS, uses the existing publication path and preserves the complete generation across opaque retries. An unknown live format can remain in place with a complete IV in `.bak`. This preserves data without proving automatic loading. Independent checks retained a complete IV in 66/66 interruption and retry cases and refused 40/40 conflicting operations before the last mapping or writable view closed. All 36 [publication tests](checks/save_commit_test.py), 72 portable checks, 728/731 Mac checks and the extra native probes passed. The same three private inputs were unavailable.

The examined CE save path opens the numbered slot with CREATE_ALWAYS, writes once and checks WriteFile. It ignores CloseHandle's result. Check delayed publication errors separately and validate a real autosave, manual save and both cold loads on a fresh isolated campaign. No observed loss of a player's save. No change to Android import criteria.

<a id="lab-wet"></a>
## 26 December 2026 · IV rainy night PS12 check

Fold8 Lab `ae81958`, SHA-256 `429e341198d7d8e505ce3cd69de20bf293ee110205371a65722731fe6fac87a8`, GPU-post DXVK `8b32d6239eda1649d4c1fb54c8b5ffa2fba967ab8ee14876ed26bda19daff741`. Same [parked camera and check](#lab-post), Clip Capture off, exit wake on, stock wait. Verified weather 4 at 22:49. The stock and guarded outputs agreed at every pixel on frames 1,913, 2,009 and 2,097 (9,424,800 pixels). Peak 40.1 °C, status 1. Clean exit and verified restoration. This checks three post-process outputs, with no conclusion about later stages or performance.

For the next moving comparison, use this APK, absolute sleep and the same route. Compare two controls and both orders with lightweight collection. Confirm actual shader hits. Check the [existing threshold](../RECOMP-PLAN.md#first) on comparable clocks and report full runs, position and speed matches, and the temperature at 120 s. Traffic and camera differences limit the claim.

<a id="lab-post"></a>
## 26 December 2026 · IV post-processing in a parked car

The [offline Lab](#lab-initial-control) used the same copied slot, Clip Capture off, [targeted exit wake](#lab-join) on and a private GPU-post DXVK build, SHA-256 `8335e84c52a1d3af599b4dea4f2c5445741d4c09ef60087f0e2006270a58ea8f`. For the identified PS12 and `c79.w` exactly +1, the center variant executes 3 texture samples in place of 25 including repeats. The driver may eliminate work. Measure the effect on the entire frame.

* **Excluded.** On `92571e7`, APK SHA-256 `8b7712b7ad373b59ca634641eca87b955fc2b4b8fd11e5061280697f14e780ad`, frame 1,913 matched but FoldBatch rejected the frame for missing shadow passes. A Mac probe also showed that replay could double an active occlusion count or cover only a partial scissor. Added a post-only check and [guards](../runtime/d3d9_bridge/fold8_post_check.h) for replay. Kept the original shadow check.
* **Readback.** On `1a2cca2`, APK SHA-256 `ce6cdf41c70b8e746ed18011e38553af34b2ec221a521fa948782f2f344c96da`, frames 1,865, 1,953 and 2,033 matched on all channels of 3,141,600 A8R8G8B8 pixels each. The check compares both draws from the same inputs immediately after PS12. Other scenes and later passes remain open. Both attempts closed with protected files unchanged.

**Timing.** Six [parked runs](evidence/lab-park.csv) in the second APK without deep traces or readback. Same [scene](#parked), warm caches and 1,700 matched position, camera, time and weather samples in each comparison. Traffic varied. The first two controls differed by 0.39% in GPU busy cycles per display, or 0.32% across 68 paired 1.7 s windows with ≥95% of active time at 342 MHz. A uses the original module. B uses guarded selection.

| Pair in run order | GPU Mcycles per display | GPU active ms per display | Gaps >49.9 ms / intervals | Median other vehicles |
| --- | --- | --- | --- | --- |
| A03 → B04 | 8.465 → 7.670 | 24.77 → 26.46 | 3/5,098 → 0/5,100 | 18 → 9 |
| B05 → A06 | 7.666 → 8.390 | 26.39 → 24.57 | 0/5,100 → 1/5,100 | 6 → 6 |

Both orders show fewer whole-run busy cycles on B (−9.39% and −8.63%) and **more** active time (+6.83% and +7.42%). The mean active frequency fell from about 342 to 290 MHz. **Zero** A/B windows qualified at the same frequency. All six held about 30 FPS with no interval over 66.5 ms. Controls 01 and 02 had 5 and 7 gaps over 49.9 ms respectively. SKIN started at a reported 37.7 °C each time, peaked at 40.0 °C and first reached status 1 near the end of 06. Earlier readings stayed flat for long stretches. All stopped cleanly with protected files unchanged. No same-clock, latency, energy or thermal conclusion. Keep B off by default. Change the workload before repeating this comparison.

**Mac countercheck.** The 27 instructions following CMP are identical. The first use of the temporary alpha lane overwrites it, and output alpha comes from the same immediate constant. In the standalone [dxbc-spirv](https://github.com/doitsujin/dxbc-spirv) output, specialize only the identified condition to false for +1. After SPIRV-Tools optimization both modules retain three ordinary samples and three NoContraction decorations. Matching resource names to binding numbers and permitting independent ordered float equality tests to move, the two instruction and operand graphs match (621 nodes, 1,519 edges). Three equality tests moved between basic blocks. Changing a binding, predicate or precision decoration broke the match. This checks dependencies with dynamic exposure and other constants. It cannot certify the linked driver code or final image on every frame.

<a id="lab-join"></a>
## 26 December 2026 · CE queue retirement during a street transition

The [third exit](#lab-off) timed out after two serial idle waits. Tested `28b37ed` on the [same offline Fold8](#lab-initial-control) with the [new DXVK control](#lab-fences), Lab APK SHA-256 `d835ffaac081da9d11bc45c971ab1cdc1ac346aec21d8f7aeeec913b6f3e8721`. Four fresh processes, IV, clips off, F10 at the loaded stage of FoldDrive. In B, `fold-stop-wake` lets Main wake the worker whose stop bit CE has already set. Empty work queues can then return to the game's stop check. Peers keep waiting and real permits take priority.

| Run | Wake | Main blocked until 2000 / 2001 woke it, ms | F10 to WM_CLOSE dispatch / guest return / stop, ms |
| --- | --- | --- | --- |
| 4 | off | 342.03 / 999.86 | 2 / 2,415 / 2,682 |
| 5 | on | 0.182 / 0.143 | 11 / 1,102 / 1,367 |
| 6 | on | 0.005 / 0.072 | 5 / 1,104 / 1,386 |
| 7 | off | 281.68 / 0.515 | 5 / 1,439 / 1,701 |

Switch samples at the CE retirement wait and scheduler wakeups, no reported loss. Both B acknowledgments arrived within 1 ms in both orders. The last control caught a worker near its natural deadline. The three-second limit stayed fixed. All four exits were clean, status 0, peak 37.7 °C. Restored the Lab preset and verified the copied slot and original fingerprints each time. The [Mac test](checks/stream_wait.c) exercises an untimed sleeper, a peer requiring a real permit, late entry and handle reuse under ASan/UBSan and TSan. Repeat in other phases and after sustained play. The separate foreground freeze never dispatched WM_CLOSE.

**Reverse order.** Runs 8–11 repeated the same build and settings inside the apartment in B–A–A–B order. F10 to guest return took 464 / 674 / 1,546 / 467 ms. Stop completion took 739 / 920 / 1,842 / 725 ms. All four fresh loads and exits passed, peak 37.7 °C, status 0. No forced stops in either arm. A second reader independently checked the transition traces, ELF identity, both workers' exits and event timing. The evidence supports removing the idle delay. It gives no estimate of the failure rate under active queue work.

<a id="lab-fences"></a>
## 26 December 2026 · what actually reached the display

**IV, clips off, [same Fold8 setup](#lab-initial-control).** Drive 11 on `d5a63d8` completed 190 s. Its [170 s display sample](evidence/lab-drive.csv) had zero long intervals out of 5,100 and a peak of 39.3 °C, status 0. The separate freeze below remains unresolved.

Park 1 and 2 used `3b6ce5b`, Lab APK SHA-256 `933dc25d326c42605b945df568555ec8bba6457fb0603dbbb0821b40afb69408`, DXVK `5d7772c6970f`, the same Turnip, settings and copied slot. The [parked protocol](#parked) matched 1,700/1,700 observations at 10 Hz. Maximum camera difference 2.1 cm and 0.233°, same car position, time, FOV and weather. Median other loaded vehicles differed, 19 vs 7. Both completed 5,700 samples in 190 s and closed cleanly. The third attempt without Perfetto lost focus during setup. The guard stopped the Lab app before measurement at 37.7 °C, status 0. Once idle, verified the package and slot, recovered only known test outputs and restored the Lab preset. Protected fingerprints matched.

| Sample | Display intervals | >49.9 ms | KGSL busy | GPU MHz | SKIN start → peak | Third latency field matches acquire / Queue |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| Park 1 | 5,100 | 1 | 74.2% | 341.5 | 37.7 → 38.3 °C, status 0 | 2,727 / 2,374 |
| Park 2 | 5,101 | 1 | 74.0% | 341.6 | 37.7 → 38.9 °C, status 0 | 0 / 5,102 |

**Cross-check.** [FrameTracer](checks/sf_frames.sql) queues fell inside same-numbered Presents in 5,340, 5,339 and 5,340 cases respectively. The last five display fences in each trace were missing. The interior windows had exact display matches for 5,101 + 5,101 + 5,102 timestamps, including the initial boundary. Drive 11 also matched every acquire fence. In the two parks the third `--latency` field sometimes matched Queue instead, a median 16.08 and 14.94 ms before acquire for those samples. [Exact fence checks](checks/sf_frames.py) reclassify the second park's 50 ms gap from both on time to late acquire, request on time against the previous display plus 1/30 s. Keep earlier readiness figures as proxies. Compare a lighter control and a different scene before assigning costs. USB telemetry correctly left watts unavailable.

In all 7,476 Queue substitutions the acquire fence signaled after latch, by a median 1.19 and 3.33 ms respectively. The [Android implementation](https://android.googlesource.com/platform/frameworks/native/+/refs/heads/main/services/surfaceflinger/FrameTimeline/FrameTimeline.cpp#378) can store Queue while the fence is pending. The reverse implication is unsafe. In park 1, 197 exact acquire matches were up to 0.296 ms after latch.

<a id="lab-off"></a>
## 26 December 2026 · IV baseline with Clip Capture off

The [Lab control](#lab-initial-control) keeps its original installation, copied slot and settings separate. Use the recording-off setting for all further IV tests. Earlier recording-on conditions remain in the evidence. No further replay investigation is planned.

* **Foreground freeze.** In drive 10 FoldDrive failed its driver/car check 26.666 s after starting, frame 2,406 at a traffic light. The next 69 Presents succeeded. Frame 2,475 was the last. SurfaceFlinger stopped advancing for over 150 s while audio callbacks continued. SKIN peaked at 37.7 °C, status 0. Scheduler tracing recorded 2,989 sleeps of 48–52 ms on Main and repeated four-second sleeps on Render. No later submissions, Vulkan errors or loss of app focus were observed. F10 posted WM_CLOSE without a recorded dispatch. The timeout woke the guest. The app closed with the copied slot and protected installations intact. Count this as a failed trial. Do not compute a tail percentile from just the completed frames.
* **Exit controls.** Two fresh processes at the apartment and just after the same drive marker as run 9 both exited cleanly. [Perfetto switch samples](https://perfetto.dev/docs/case-studies/scheduling-blockages) and scheduling records show Main waiting on a Win32 handle. Worker 2000 woke it after 582 and 175 ms respectively. In the second run it also waited 1,000 ms for worker 2001. The first loss counter summed to 19, the second to zero with a larger buffer. These waits do not identify the cause of the freeze. Test the actual blocked callers before changing wait semantics or the stop timeout.
* **Third exit.** Repeating the transition reproduced the timeout with clips off. WM_CLOSE dispatched after 208 ms. Switch samples without reported loss show Main waiting 889 ms for worker 2000 and another 862 ms for 2001 before forced shutdown. Both had been waiting up to 1 s on the idle work queue. CE sets each stop bit separately and waits for completion before requesting the next stop. Test a targeted wake using the existing condition variable, preserving the permit count, real acknowledgments, thread joins and three-second limit. Compare with the disabled path in the same APK. The [Wine pool](https://github.com/wine-mirror/wine/blob/master/dlls/ntdll/threadpool.c) also wakes workers when retiring them. Here the queue and stop bit belong to the game.
* **Use system events first.** [FrameTimeline](https://perfetto.dev/docs/data-sources/frametimeline) returned no matching Lab rows in drive 10. The next exit probe used SurfaceFlinger's [FrameTracer](https://android.googlesource.com/platform/frameworks/native/+/refs/heads/main/services/surfaceflinger/FrameTracer/FrameTracer.cpp). In `frame_slice`, 114 distinct numbered queues fell inside Present calls with the same number. All had acquire and latch observations. Only 109 had presentation fences. Inspect the missing tail independently. This is a consistency check on one surface, not a universal mapping of game frames to buffer IDs. Keep the optional ticket experiment outside the active build. Preserve the Turnip retry fix and its own test.
* **Transition exit.** In run 9 the game consumed the one-shot drive marker before the host rechecked it. The CSV confirms the loaded stage. F10 during that transition dispatched WM_CLOSE after 158 ms but reached the three-second stop timeout. The guest then exited, with no late workers, surface timeout or change to the copied slot or original fingerprints. This is a real shutdown failure under an interrupted setup. Check the game state at exit before changing a timeout. The controller now checks exclusive creation and observed progress instead of requiring a consumed marker to remain.
* **Excluded attempts.** In run 8 simpleperf counted 44,101 samples without reported loss. The file failed the transfer size check, so no CPU attribution or complete drive result is available. Both 8 and 9 had recording on.
* **Energy.** A separate idle [Perfetto power probe](https://perfetto.dev/docs/data-sources/battery-counters) at 500 ms intervals yielded 45 current and charge samples and an empty power-rail packet. A repeat requesting [energy breakdown](https://perfetto.dev/docs/reference/trace-config-proto) also returned an empty rail packet. Only battery and CPU frequency tracks had samples. USB connected, battery 89%, status 4. Leave total energy unknown. Neither battery current nor GPU activity estimates total power under these conditions.

<a id="lab-replay"></a>
## 26 December 2026 · separating periodic waits from display jitter

The [Lab control](#lab-initial-control) ran FoldDrive from the same copied slot with a warm shader cache. Each drive covers 190 s, including traffic stops. The [display samples](evidence/lab-drive.csv) cover about 170 s from second 5, using 101 overlapping histories. The initial setting was Clip Capture on. Changing just that setting in the disposable profile left one byte different. The game retained it through exit. Restored the Lab preset and checked the original fingerprints after each test.

* With clips on, the first two runs had 19 and 41 gaps over 49.9 ms in 5,101 intervals each. In the first, the 133.106 ms maximum coincided with 109.638 ms between return from Present (after diagnostics) and the next entry, of which the render thread consumed 11.915 ms of CPU time. In the second, the late bursts recurred about every three seconds.
* In the separate third run with [scheduler tracing](https://perfetto.dev/docs/data-sources/cpu-scheduling), the main thread woke Render in all 50 Present intervals over 49.9 ms covered by the trace. In 49 cases Main spent at least 30 ms on CPU without sleeping. Median CPU time was 46.60 ms. In the remaining case (#5201), Render slept for 91.86 ms while Main itself waited, including 40.71 ms before a worker wakeup. Its role remains unknown.
* With clips off, runs 4 and 5 had 1 and 5 long display gaps in 5,100 intervals each. In both runs Render spent less than one refresh off CPU between any two Present calls in the measured window. The corresponding counts exceeding one refresh were 34 and 43 in the first two runs. Short 37.5/29.2 ms pairs still occurred. The earlier [on](evidence/clip-on.json) and [off](evidence/clip-off.json) samples and a [Windows report](https://github.com/ThirteenAG/GTAIV.EFLC.FusionFix/issues/1513) support testing the replay buffer on this APK.
* Restoring recording in run 6 brought back 47 long display gaps in 5,100 intervals, including 28 over 66.5 ms. All 47 had an increased step in requested display time. Render spent over one refresh off CPU in 91 gaps and over 25 ms in 46. Run 5 had nearly the same distance (939.5 vs 939.8 m). Its requests advanced by exactly 33,333,333 ns throughout, including 210 pairs of 37.5/29.2 ms displays within 1 µs. This is a separate timing question.

These are diagnostic runs. Distances and traffic differed, the camera was unobserved, and the 100 ms meter-to-display alignment check failed in runs 2 and 3. Their motion fields are empty. Run 7 stopped before sampling because the thread lookup was ambiguous. F10 closed it cleanly. The launch record and live task list resolved the lookup in run 8.

<a id="parked"></a>
## 26 December 2026 · parked scene and surface retirement

The parked control in `cecd46e` passed the 64 CE registration checks, five thunk probes and 15 synthetic scenarios. Preselect a single parked car, no mission, no gap of 500 ms or more and the first 170 s of display measurements starting 5 s after seating. Match the same weather, game time within 2 minutes, position and camera within 1 m, angles within 2°, FOV within 1°, speed below 0.3 m/s, initial SKIN within 0.5 °C and status 0. Compare loaded vehicle counts separately. They do not measure visible traffic. Use unmatched views for diagnosis only.

The launcher now logs window generation, wait for borrowers, D3D9 query outcome and release time separately (`4b80a33`). A signaled event covers only GPU work before the query. A failed query is a warning. A timed-out borrower still triggers the existing forced stop and blocks release until the borrower returns. Seven Present tests, ASan/UBSan and TSan guest stop tests and the Android fixture passed. 72 portable checks and 725 of 728 Mac checks passed, with the same three private skips as below.

<a id="lab-initial-control"></a>
## 26 December 2026 · first isolated Fold8 control

**Setup.** Offline Galaxy Z Fold8, unfolded, USB power, fixed brightness setting 1, natural cooling. Lab package `com.gta4recomp.fold8.lab`, commit `d5a63d8`, APK SHA-256 `e5ea2ab996f35a8f624e8547302f921f39b15abd928ed746037cc146979c1c07`. Verified 5,017 IV files and one copied slot. The old guest archive did not match the generator, so this build uses a fresh lift from the verified CE input, ThinLTO, PGO off. Turnip `bea4a64ad6bf`, DXVK `c269ca36fb38`, FIFO 30, 1540×2040, 60 Hz, FoldStream and FoldProfiler on. Installed alongside the original trial and Winlator reference 150.

**Cold loads.** The first attempt drew a startup error (Social Club code 1) while reporting 30 CPU Presents/s. With the [original local prerequisite](../docs/build.md) in the private profile, two fresh processes loaded the copied save, reached the apartment and street checkpoint and completed F10 → WM_CLOSE → clean stop. The copied slot and original fingerprints were unchanged. SKIN peaked at 37.9 °C, status 0. No new mission or save was verified. DXVK reported calibration failure −1 and local fallback at frame 24. A wrapped layer name first failed validation, then returned only a display period. One exact layer history yielded 126 intervals in 4.2 s, maximum 33.334 ms rounded up. Next, look for clustered misses under motion.

## 26 December 2026 · host integration through `1de381c`

The Mac suite passed 723 of 726 tests plus the extra native probes, with the two private a5 tests and one rate1 test skipped. All 71 portable checks passed. The save path now retains mapped ranges through the last writable view. Boundary probes cover 4,095–4,097 allocations and 511–513 views, including rejection on failed growth. A mapping with 512 views used one shared backing descriptor instead of 513. Immediate single-handle polls can skip a clock read. There is no session-level performance estimate for either result.

The CPU Present window now retains a 1 s foreground interval (23.26 rather than 30 FPS in the 100-interval probe) and separates pauses. The battery sentinel formerly appeared as 8,589.93 W. The replacement counts observed, unplugged discharge only, reports coverage and leaves plugged or missing power unavailable. Sanitizer and Android fixture checks passed. This meter is **absent** from the Lab control above. The optional D3D9 and DXVK event hooks and synthetic reader from this experiment were later parked in the local branch `experiments/frame-tickets-20261226` after measuring native SurfaceFlinger events.

<a id="slot-retest"></a>
## 26 December 2026 · repeated IV import and recovery on Mac ARM64

- [Android transfers](checks/audit/slots.py) now validate the whole stream before publication and export a snapshot of a numbered slot. After the first fix, importing over a damaged slot following TLAD still lost its valid backup. At `c9399e4` two attempts preserved the backup after each of IV, TLAD and TBoGT. An existing recognized episode remained untouched. These are synthetic bytes, a simulated Activity and the real JNI import and native publisher. A cold load and the gameplay checksum remain unverified.
- Fault tests covered temporary publication, rename, sync and recovery. Restarts at `6bf0669` kept the staged IV copy through two recoveries, including truncated CE headers and an older or opaque backup. A writable view can still outlive the file handle. Which close should publish and what happens on failed writeback?
- The v2 [clock report](checks/deadline_audit.py) reads explicit decisions. The default analysis stays available for old logs. The Android HUD still reported 30.0 FPS after 99 intervals of 33,333,333 ns and a 1 s pause in CPU Present completions. A 400 ms tail instead gave p99 of 400 ms at exactly 100 samples. Preserve the maximum separately and test a pending Present across a real pause.
- At `c9399e4`, 71 portable tests passed. The macOS host suite passed 688 of 691 tests and the extra native probes. Two private a5 tests and one rate1 test skipped. An empty ARM64 APK linked 25 JNI methods and 13 hooks. No installation, phone or game inputs.

## 26 December 2026 · reproducing the empty Android package

Two independent local clones of `661894e` with different directory names and signing keys produced identical build inputs and 12 identical uncompressed payload members, including all nine arm64 libraries. The [comparison](checks/fixture_match.py) uses the [two build records](../docs/build.md) and checks the corresponding APKs. SHA-256 of the sorted member map was `ec165afacb43a596eed4029dd071165ef9e3ed151bef54a438bc0660d54fb8a8`. It rejected a repeated path, an earlier payload and mismatched records. Each build used a fresh native directory with the same verified source cache on the same Mac. No installation or game inputs.

Earlier builds unexpectedly differed in SDL and OpenAL. CMake gave Clang the shorter macOS path to the sources. A probe of `__FILE__` reproduced the leak. Adding [both equivalent prefixes](checks/android_deps.sh) fixed it without relaxing the recipe checks. The independent DXVK patch change also changed the library hash embedded in JNI as expected. Will the integrated code reproduce with the same recipe on a different host?

<a id="first-integration"></a>
## 26 December 2026 · first M0 integration on Mac ARM64

- **Player progress.** The old JNI call wrote a 94-byte text marker for a synthetic 4% warning and claimed an emergency save. At `6b2ae08` the warning asks the player to save in-game. The background diagnostic uses `fold-suspend.txt` outside the profile. The JVM launcher tests, native session probe with ASan and UBSan, and empty JNI package passed. No existing marker was removed.
- **Blocking failure.** The [JVM slot audit](checks/audit/slots.py) reproduced six failures before the import fix. Empty and one-byte-short inputs replaced the slot. An interrupted read left three bytes which the exporter then selected. It also chose stale import and backup temporary files. Repeating a truncated import lost both complete generations. Independently, a simulated process exit after the first native rename left the only complete 6,995-byte synthetic slot in `.bak.tmp`. Recovery removed it. Can both paths retain the previous generation through repeated interruption, recovery and another failed attempt?
- **Timing and graphics.** The opt-in [p99](checks/cadence_test.py) and [scheduler breakdown](checks/deadline_runqueue_test.py) passed at `807962c`, including a single `ready_only` with a 1 ns miss. The [DXVK probe](checks/dxvk_handle_test.py) on `19ed75f` reproduced handles 1/0/2 and then 1/1/2 with `038d0a8`. Both patch orders matched. This does not establish a cause for any earlier stall.
- **Build.** A fresh local clone of `747321d` passed the 66 portable checks. Initial setup lacked Meson, pkg-config and glslangValidator. Retried with Meson 1.13.1, pkgconf 3.0.11, glslang 16.7.0 and the [reference SDK](../docs/build.md). Rebuilt 15 hash-checked archives, checked seven Kotlin JARs and linked 30 runtime objects, 24 JNI methods and 13 hooks. The arm64-v8a test-only APK used an empty dispatch table, SDK 29/34, ThinLTO and no PGO. Its local SHA-256 was `3f1885500caf3665f90c712d6741824b890af131254e659b1e15b27dbec7c485`. The signing key affects this value. A second clone at `fe3bc7b` passed the Mac host probes and 643 of 646 discovered tests. Two private a5 traces and one rate1 test were unavailable.

No private game build, installation or device run in this series. The [synthetic events](checks/frame_events_v1.json) still need a working recorder and a verified link to display feedback.

<a id="decision-review"></a>
## 26 December 2026 · what would change our next experiment?

**Question.** Would a good display p99 and average rate rule out a bad session? Would a large buffer wait explain most long display gaps? Rechecked the [display report](checks/display_cost.py) on Mac against `d9cbc6d` with synthetic timestamps and historical aggregates. No new APK or phone run.

- **One freeze.** Give `summarize` a single window of 36,000 intervals of 33,333,333 ns with pacing enabled. Replace one interval with 1 s. The resulting 29.976 Hz, p99 of 33.333 ms and 0.028 long gaps per 1,000 look good. The one-second maximum fails the foreground stall check. In a separate regular stream, increasing ready-to-display time from 4 to 70 ms leaves the interval distribution unchanged. This measures buffer age, not physical input latency.
- **Earlier drive.** In the [40 paired ARM64 windows](evidence/display-cost.csv), 74 waits exceeded 50 ms, all in three windows. Of those, 55 accompanied regular display intervals. At most 19 could coincide with a long interval. At least 50 of the 69 gaps over 49.9 ms therefore ended on a buffer whose wait was at most 50 ms. This bound says nothing about earlier frames causing a later delay.
- **Separate control.** The [fixed-view FoldBatch blocks](evidence/engine-plain.csv) saved 25.37% of draws while mean render-thread CPU between Present calls rose by 0.705 ms. Neither number establishes a device energy gain. Keep batching optional.

**Decision.** A1–A3 must preserve the longest stall, buffer age and display gaps independently. Replace the assumption of a global queue adjustment with an M1 check for recurring backlog versus short bursts. Record the lead-in to each burst and compare another location. Reopen a queue-limit trial if repeated, matched drives show a persistent delay or a repeatable queue buildup before a burst. If the delay starts before submission, investigate the blocking dependency first.

## 26 December 2026 · parallel work rehearsal

On Mac ARM64, five [team checks](../RECOMP-PLAN.md#team) ran in temporary Git repositories against the working changes over `d9cbc6d`. They covered three and four roles, dirty inputs, overlapping paths, missing workers, wrong ownership, stale submissions and review after a prerequisite. On an isolated project snapshot the four worktrees shared one revision. Core merged a synthetic edit by exact SHA, passed the 66 portable checks and reverted to the original tree. The original checkout correctly refused a start with pending changes. No project branches, phone or APK were used in the rehearsal. Can a second clean checkout reproduce the C1 fixture on the integrated revision?

<a id="host-probes"></a>
## 26 December 2026 · timing, dependency and physics probes

Synthetic Mac ARM64 checks against `d9cbc6d`. No APK, device run or change to runtime behavior.

- **Clock.** A C++17 probe called the [present clock](../tools/android/fold8_clock.h) twice with consecutive IDs, fresh feedback and a 33,333,333 ns period. Submitting 3, 2, 1 or 0 ms before the next nominal target produced steps of 33,333,333, 33,333,333, 34,333,333 and 35,333,333 ns respectively. The [audit](checks/deadline_audit.py) labels the last two `other` because its `large` threshold of 52,333,333 ns assumes a restart. At exactly 2 ms the late branch looks regular. Record the version and branch at the source.
- **Comparison.** The strict [series validator](checks/drive_series.py) accepted synthetic control runs starting at 39 and 44 °C. It rejected two different native builds in the comparison series because it expects one build per platform and Winlator in the middle. Diagnostic mode relaxes checks. A matched native comparison still needs an explicit contract.
- **Dependencies.** With publication just after the first read, an isolated C++17 test of the pinned DXVK `19ed75f` handle selection returned 1/0/2 for base, concurrent and fast cases. The [upstream correction](https://github.com/doitsujin/dxvk/commit/1970773e61a605666504394a4c6205d1c801bf33) gave 1/1/2. Both orders of applying it and the Android changes gave the same source. This does not explain the earlier stalled run. The [SGSR1 Vulkan sample](https://github.com/SnapdragonGameStudios/adreno-gpu-vulkan-code-sample-framework/tree/60a13ff4bfa2eb4e5b293babbeccb9be9e4bfc4f/samples/sgsr/shaders) shader pair linked unchanged with glslang 16.7.0 targeting Vulkan 1.1. The standalone mobile shader needed changes. The three generated Oboe configuration keys were absent from OpenAL Soft 1.24.3's `alc` sources. Verify actual stream settings.
- **Physics.** A separate checkout on an M1 Pro tested support-vertex selection with a shared decoder. Preserving direction normalization matched 129/129 XYZ results bitwise and 128/128 requested indices. Omitting it gave two counterexamples. With 32 vertices, one hot shape, 256 directions and 12 rounds, median index search took 39.34 ns for native scalar, 16.83 ns for packed NEON, 9.15 ns for pre-expanded coordinates and 23.92 ns rebuilding them each time. Rebuilding lost to packed at all nine sizes. Expansion adds 12 bytes per vertex. Timings exclude guest calls, normalization, result writes, cache lookup and synchronization. This tree has no such harness or game integration.

The plan review passed 66 portable tests and the Mac native probes. Of 638 tests discovered by `verify.py`, 635 passed. Two private `a5` trace tests and one `rate1` test were unavailable. The synthetic probes above still need permanent regression coverage.

Which lost intervals can we explain on a repeated native drive? How often does the same shape get queried before it changes?

## 26 December 2026 · host stress checks

On `d9cbc6d` (macOS 15.7.9 ARM64, Apple Clang 17, CE, `-O2` and `-O1` with UBSan), allocate 4 KiB blocks simultaneously, then release them in reverse order. At 4,096 VirtualAlloc blocks or 512 anonymous MapViewOfFile views, heap usage returned to baseline. With one extra entry in either [tracking table](../runtime/win32/kernel32_shim.c) every release reported success but 8,208 bytes including overhead remained. Do real drives approach either limit?

With synthetic inputs the [HUD](../android/app/src/main/cpp/frame_times.h) reported 30 FPS after 128 regular 30 Hz intervals and a one-second stall. With sysfs unavailable, 4,000 mV and an unsupported current reading (`INT32_MIN`), the [power fallback](../android/app/src/main/cpp/jni_bridge.cpp) reported 8,590 W. Count foreground stalls separately and reject missing power samples before comparing energy. A host test of the pinned DXVK wait also showed that replacing polling with sleep can delay wakeups. Measure both CPU time and missed display deadlines on Android. No device or APK run in this series.

## 26 December 2026 · standalone sources

The Android launcher, runtime, static recompiler and tests are tracked directly. Clone this repository and run `python3 -B tools/check.py`. Local game analysis now comes from [your own CE input](../docs/build.md). If you used the earlier setup, save local edits to ignored sources before switching to a fresh clone. Rebuild native dependencies after the script changes. Use a new directory for the trial installation because its verification report changed.

[Results and failed attempts](evidence/checkout.md) · [Android link checks](evidence/android.txt) · [Linux workflow](https://github.com/LibreCityIV/LibreCityIV/actions/workflows/checks.yml). No device work in this series. The experimental FusionFix port and renderer remain separate.

## Earlier results

- **24 December · Mac.** Controlled weather and movement probes, Kotlin and ARM64 link checks on an earlier archive. Stock recovery after falling remains the reference. Footstep ripples and local gusts remain optional. [Example run records](evidence/mac-visual-runs.json).
- **22 December · Fold8.** First mission, two cold loads, display gaps, shadow comparisons and a failed control run. [Build IDs, evidence and limits](evidence/README.md). The runs used different builds.
- **Winlator 150 · reference only.** Old settings, timings and mod inventories help interpret earlier measurements. Keep the installation and its files intact.

<a id="device-rules"></a>
## Device rules for every test

A log entry never reserves a phone. Check current use, the owner’s changes, active sessions, reservations, pending users and stop markers first. Do not overlap another test. Record the original package, settings and file hashes. Use a separate offline installation, copies of saves and natural cooling only. Stop on owner activity, loss of focus, thermal status 3 or higher, or SKIN at 45 °C. Restore and verify the profile and package before releasing a shared device.

For a new series record the date, revision, APK hash, device, graphics and driver settings, scene, conditions, outcome and failures. Separate host tests, previous builds and new device observations. Link only sanitized evidence. State what was restored and what should be repeated.
