# Project log

[Roadmap](../RECOMP-PLAN.md) · [Device evidence](evidence/README.md) · [Tests](checks/README.md) · [Active issues](https://github.com/LibreCityIV/LibreCityIV/issues)

**Next independent result wanted** · Run [the clean checkout checks](../CONTRIBUTING.md). For Android, start with the empty fixture, then reproduce the mission and both cold loads on one identified build.

## 26 December 2026 · source transition, Mac only

The active project moved from the Winlator installer to the Android ARM64 work based on the private development snapshot `1e32365`. The public history starts from the old LibreCity IV repository. Unrelated chat exports, personal paths, local game materials and the old installer were excluded from the new tree. [The source loader](../upstream/README.md) reconstructs the base locally from a fixed revision.

[Host checks and unsuccessful attempts](evidence/checkout.md). The [Linux workflow](https://github.com/LibreCityIV/LibreCityIV/actions/workflows/checks.yml) passed. [Three starting tasks](https://github.com/LibreCityIV/LibreCityIV/issues?q=is%3Aissue%20label%3A%22help%20wanted%22) cover saves, shadow classification and p99. No Android package was built here and no phone was used. The Android mod port, experimental renderer and other parallel work have not been merged into this baseline.

## Earlier results

- **24 December · Mac.** Controlled weather and movement probes, Kotlin and ARM64 link checks on an earlier archive. Stock recovery after falling remains the reference. Footstep ripples and local gusts remain optional. [Example run records](evidence/mac-visual-runs.json).
- **22 December · Fold8.** First mission, two cold loads, display gaps, shadow comparisons and a failed control run. [Build IDs, evidence and limits](evidence/README.md). The runs used different builds.
- **Winlator 150 · reference only.** Old settings, timings and mod inventories help interpret earlier measurements. Keep the installation and its files intact.

## Device rules

A log entry never reserves a phone. Check current use, the owner’s changes, active sessions, reservations, pending users and stop markers first. Do not overlap another test. Record the original package, settings and file hashes. Use a separate offline installation, copies of saves and natural cooling only. Stop on owner activity, loss of focus, thermal status 3 or higher, or SKIN at 45 °C. Restore and verify the profile and package before releasing a shared device.

For a new series record the date, revision, APK hash, device, graphics and driver settings, scene, conditions, outcome and failures. Separate host tests, previous builds and new device observations. Link only sanitized evidence. State what was restored and what should be repeated.
