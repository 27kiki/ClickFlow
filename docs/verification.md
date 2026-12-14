# ClickFlow 2.0 validation report

**ClickFlow 2.0, 14 December 2026.** The source is based on 27kiki/ClickFlow v1.0.0 at 03c985e. All 53 test cases passed in two local groups on Linux Mint 22.3 x86-64, Python 3.12, GTK 3.24.41 and Python-Xlib 0.33. A private Metacity, Xvfb and session bus isolated desktop input. [Compatibility and remaining platform checks](compatibility.md)

## Evidence

| Area | Observed result |
|---|---|
| Baseline | Original 29 cases passed in 55.143 s. Both v1 release artifacts verified. The [original release notes on verification](releases/v1.0.0-verification.md) are historical. |
| Core, scheduler and data | 19 cases passed in 52.911 s. Coverage includes every legacy millisecond interval through an hour, boundary round-trips through 2⁶³−1 ms, invalid time and count inputs, simulated drift, 5,000 rapid key samples, interrupted delays, partial chord failure, cleanup, parallel branches, recursion, saved profiles, backup, import validation and recorder edits. |
| Practice sequence | The simulated clock measured 699 seconds for all ten passes. Each pass has 30 left clicks spaced two seconds apart during 60 seconds with 100 ms holds, a 500 ms move to (400,300), 15 characters at 100 ms intervals, five seconds of waiting and three seconds holding Space. The last character is emitted at 1.4 seconds. No trailing character interval is added. Exactly 300 presses, 50 copies of abc and ten Space releases were observed by the mock. |
| Desktop and release | 34 cases passed together in 24.780 s during integration. The independent receiver checked real XTEST button pairs, keys and text, saved positions, drag endpoint, scrolling, routine shortcut, hold-to-run release, 48-hour entry, timed run, exclusive recording, capture pad focus loss, pointer conversion, validation before playback, preference edits, tray removal and shutdown. Tests also checked desktop menu launch, single-instance commands and clean package removal. |
| Emergency | The initial Ctrl+a hold test reproduced an F8 miss. Temporary X11 modifier combinations and refusal on a conflicting variant fixed it. The regression verifies Ctrl clears and the receiver sees a release for a. The existing eight-run 1 ms emergency test passed within its 500 ms deadlines. Controlled shutdown, long waits and injected exceptions also released owned inputs. |
| Wayland | Six tests used a private protocol service to exercise consent and retry, revocation and stale responses, three buttons, keyboard keysym, discrete scroll, unsupported coordinate preflight, shortcut revocation and per-routine assignment. No compositor input delivery is inferred. |
| Packaging | Debian install in a disposable dpkg root with host dependency records, menu launch, stop, shutdown and removal. Portable single-instance launch and input. Tar install, desktop validation and removal in a private prefix. AppImage extract-and-run checks. RPM digest and extracted executable comparison. Arch recipe syntax and source hash. Flatpak isolated installation, version, SVG/dependency check and removal on GNOME 50. |

The full test command is documented in [development](development.md). To split the run, invoke the headless group in that document, then run the same private harness with only test_automation, test_desktop, test_portal and test_release. The groups cover all seven test modules. An earlier combined run ended before the last tests, so both groups were verified separately. GTK 3 emits legacy tray API deprecation warnings. A missing optional host xapp module emitted a Flatpak message. Neither blocked these checks.

## Three paired benchmark runs

The measured 2.0 engine was labeled 6.3.0 during development. The raw CSV retains that label. Only naming, packaging metadata and documentation changed after this benchmark. Each pair starts the original tag and then the candidate on separate fresh private displays, using the same tests/benchmark and tests/benchmark.py files. The app is visible at its default size. Each workload lasts three seconds. The table shows medians across the three runs for each cell. The [raw paired measurements](results/paired.csv) include receiver counts and the [first audit sample](results/1.0.0.csv) is separate. This is a short local comparison, not a long-duration stability test.

| Setting | Version | CPU, one core | RSS MiB | CPS | Mean gap ms | Gap SD ms | p95 absolute error ms | Stop and join ms |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Idle | 1.0.0 | 2.15% | 65.43 | 0 | — | — | — | — |
| Idle | 2.0.0 | 3.08% | 70.70 | 0 | — | — | — | — |
| 100 ms | 1.0.0 | 3.72% | 65.95 | 9.9991 | 100.0089 | 0.0951 | 0.1853 | 0.3459 |
| 100 ms | 2.0.0 | 2.03% | 71.16 | 9.9994 | 100.0062 | 0.0793 | 0.1651 | 0.6175 |
| 1 ms | 1.0.0 | 23.76% | 66.68 | 999.5716 | 1.0004 | 0.0504 | 0.1284 | 0.3640 |
| 1 ms | 2.0.0 | 16.31% | 71.56 | 999.9702 | 1.0000 | 0.0584 | 0.1174 | 0.4254 |

Active CPU fell in these samples. Idle CPU increased 0.93 percentage points, RSS increased by 4.88–5.26 MiB and high-rate gap variability increased slightly. The additional UI and monitoring have a cost. Measurements include GTK and the receiver client in the benchmark process. The X server and window manager are separate processes. Stop and join is measured at the worker boundary. It excludes keyboard event handling and is distinct from the F8 test. CPS uses the reciprocal of mean monotonic time between backend starts. An independent X window counted a pair for every attempted click in the recorded benchmark samples. Other applications can filter or miss input.

## Requirement review

| Specification | State | Scope and remaining work |
|---|---|---|
| 1. Existing project | Complete | Full repository and history, release branch, audit, baseline and incremental commits. |
| 2. Quick workflow | Implemented | Original click controls, commands, shortcuts, themes, tray and settings retained. Tests cover original behavior except intentionally extended timing/count ranges. |
| 3. Engine | Partial performance goal | Monotonic scheduling, cancellation, bounded telemetry and held-input recovery implemented. Active CPU improved. Idle CPU and RAM reduction targets remain open. No multi-day soak or forced hardware disconnect tests. |
| 4. Direct automation | Implemented on virtual X11 with limits | Counts, duration, holds, delays, shortcut modes, text, combinations and position lists. Smooth speed uses travel duration. Chords and layout-sensitive text need testing beyond the virtual keymap. Absolute motion unavailable on Wayland. |
| 5. Routines | Implemented | Editable groups, sequence editing, drag reordering, undo and redo, calls, recursion and conflict checks, finite step test, preview, running progress and Stop. No playback pause. Automated checks exercised the model and GTK reordering. Human drag and accessibility evaluation remains open. |
| 6. Recording | Partial | Explicit focused pad only, with pause, stop, discard, trim, speed, simplification and conversion. No capture of workflows in other apps. No absolute path capture on Wayland. |
| 7. Interface | Implemented, partially verified | Six sections, light and dark plus four themed palettes, system and custom modes, live contrast validation, import and export, compact mode, always-on-top request, sounds, keyboard focus and tray. No full screen-reader, high-DPI, sound or compositor evaluation. |
| 8. Monitoring | Implemented | Click and key rates, counts, elapsed and estimated remaining time, current top-level step and iteration, timing errors, graphs and local history. Delivery to arbitrary apps cannot be verified. |
| 9. Profiles and recovery | Implemented | Named profiles, folders and tags as searchable labels, import, export, shortcut checks, private writes and recovery copies. Imported routine dependencies must already exist by name. |
| 10. Linux and distribution | Partial, native tests outstanding | See the matrix. No native RPM install, Arch build, AppImage FUSE launch, real Wayland session, ARM64 or distribution VM sweep. |
| 11. Engineering | Implemented locally | Modular core, typed actions, mock device, clock, isolated integration and CI configuration. See GitHub Actions for hosted CI status. Long-run desktop qualification is untested. |
| 12. Delivery | Ready for review | The source, packages, test evidence, migration guide, changelog and release notes are prepared. The packages are unsigned. |
