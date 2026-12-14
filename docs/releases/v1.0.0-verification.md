# v1.0.0 release verification

The final local suite ran on Linux Mint 22.3 with Python 3.12 and GTK 3.24. **29 tests passed in 48.267 seconds**, including launch tests against both release files. The desktop tests used an isolated Xvfb display, Metacity, a private session bus, and a separate X client to observe the emitted mouse events.

| Area | Result |
| --- | --- |
| Emergency stop | Eight continuous runs at the 1 ms setting each completed at least 100 clicks before F8. The hidden app stopped within the test’s 500 ms deadline. The receiver observed matching press/release pairs, no stuck button, and no subsequent clicks in the observation window. |
| Overlapping hotkeys | Reproduced a missed F8 after releasing F6 before F8 during an earlier stop. The regression test passes with the fix. Held-toggle suppression, conflicts, keyboard locks, and recording were also exercised. |
| Timing and controls | Every whole-millisecond interval from 1 to 3,600,000 round-tripped through both CPS and time-field conversion. Tested all three buttons, finite counts, invalid values, an interruptible one-hour wait, and reset during a run. |
| Resources and settings | Fifty repeated finite runs left no click worker alive and file-descriptor counts within one of the baseline. Shutdown disconnected theme handlers and released global grabs. Malformed, deeply nested, and oversized settings files fell back to defaults. |
| Desktop | Exercised light, dark, and live system-theme switching, background clicking, tray embedding, hiding and restoring, and loss of the tray host. Captured both README screenshots from the app. |
| Wayland protocol | A controlled portal service exercised all three button codes, global shortcuts, consent cancellation and retry, revocation during a run, and a late permission reply after revocation. Removing the assigned emergency shortcut stopped an ongoing run. |
| Distribution | Installed the actual Debian file into a fresh temporary dpkg root using host dependency records, launched the menu entry, exercised clicks and single-instance controls, and removed the executable, launcher, icon, and documentation. Launched and stopped the portable build separately. |
| Build integrity | A second local build produced byte-identical release packages with the same dependencies. Both release checksums verified. |

## Security and dependencies

The review covered input validation and settings I/O, X11 grabs, D-Bus request and session lifetimes, worker cancellation, GUI callbacks, packaging, test isolation, and the GitHub workflow. The Wayland portal and indicator packages are recommended dependencies for their respective features. The X11 build uses distribution-provided libraries.

Bandit scanned the first-party Python application, builder, and tests. It reported no medium- or high-severity findings. All 11 low-severity advisories concerned importing subprocess, running named tools from PATH, or passing argument lists to subprocess in the builder and tests. Those tools run in the developer’s environment with explicit argument lists. The application runtime had no Bandit findings.

The two bundled libraries were also checked by upstream PyPI name and version. OSV returned no matching advisories for Python-Xlib 0.33 or six 1.16.0 on November 30, 2026. Operating-system libraries are maintained through distribution updates. [OSV database](https://osv.dev/)

The public source tree, screenshot metadata, Debian metadata and payload, and nested executable archives were checked for local home paths, private build paths, credential files, common secret formats, and unintended author details. Upstream license credits are retained. The workflow pins its two actions to commit IDs, requests read-only repository access, and builds CI artifacts. Publication is a separate manual action.

## Scope

These checks cover the reviewed source and the tested environment. They do not prove the absence of all vulnerabilities or leaks. The automated Wayland checks use a protocol test service. Actual Wayland authorization dialogs, target-application behavior, the graphical Mint package installer, and panel appearance require desktop verification. The one-hour wait was interrupted before the second click. The workflow configuration was validated locally. A GitHub-hosted run requires uploading the repository.
