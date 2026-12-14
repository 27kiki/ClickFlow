# ClickFlow 2.0 — Editable mouse and keyboard routines for Linux

ClickFlow now lets you build a sequence from clicks, drags, typed text, key combinations and waits. For a single repeated click, choose a button and interval, then use F6 to start and F8 to stop on X11. The app always opens idle.

## What you can do

- **Autoclicker** adds a start delay, separate hold time, timed runs, hold-to-run shortcuts and lists of saved positions. Choose live-cursor clicks or pick positions with a three-second countdown on X11.
- **Keyboard** repeats individual keys, shortcuts or text. Set character spacing, hold duration and repetition limits. Combine individual press and release actions in a routine.
- **Routines** supports drag reordering, duplication, disabling, undo, redo, nested loops, simultaneous actions and calls to saved routines. Add smooth or instant movement, scrolling, dragging and waits. Preview a sequence without sending input or test one finite step. Try the editable ten-pass example.
- **Recorder** captures only the focused pad after you press Record. Pause before sensitive input, trim the range, change playback speed and simplify movement. Open the result in the editor. Switching focus pauses capture. Other application windows are outside the recording area.
- **Statistics** shows live click and keyboard rates, progress, time remaining, timing errors and recent local summaries. Counts reflect requests to the backend. A receiving app can ignore synthetic input.
- **Settings** adds Midnight, Nordic, Emerald and Crimson alongside Light, Dark and system mode. Customize colors, font, rounding, size and density with live preview. Share a theme, switch to compact layout, request always-on-top, or enable sounds. Save profiles, search tagged routines, assign shortcuts and back up your library.

## Performance and fixes

In pre-release tests on Linux Mint 22.3 x86-64 with Xvfb, median process CPU dropped from 3.72% to 2.03% at 10 clicks/s and from 23.76% to 16.31% at the 1 ms setting. Observed rates were 9.9994 and 999.9702 clicks/s. Idle CPU rose from 2.15% to 3.08%. Memory was about 5 MiB higher. Three short paired runs are documented in the [benchmark report](docs/verification.md). Performance depends on hardware, desktop and target application.

The scheduler now interrupts long delays, accepts intervals beyond one hour, checks overlapping holds and recursive calls, and releases owned inputs when playback stops. X11 reserves additional emergency bindings while a routine holds modifiers. An unavailable required binding blocks the job. The 53 local tests included emergency cancellation, paired inputs, recording, portal revocation, package installation and removal.

## Install and upgrade

Download a matching file and SHA256SUMS from the release assets. Run `sha256sum --check --ignore-missing SHA256SUMS`. On Mint, install with `sudo apt install ./clickflow_2.0.0_all.deb` and open ClickFlow from the menu. For a portable copy, run `chmod +x ClickFlow.pyz` and `./ClickFlow.pyz`. The portable file requires Python 3.10+, GTK 3, PyGObject, Cairo and SVG support.

Back up your existing ClickFlow configuration folder before opening the new version. V1 preferences load automatically. Use Settings to export a full backup. Imports do not run automatically. Review saved text and key actions before sharing. [Migration guide](docs/migration.md) and [source builds](docs/development.md)

## Known limits

Desktop input was tested on a private X11 server. The Wayland tests used a simulated portal. Real compositor access depends on permission grants and supported interfaces. Wayland has no absolute paths or drags in this version. X11 text depends on the active keymap. A missing tray host, revoked portal, forced process termination or desktop disconnect can limit recovery.

The Debian and portable builds went through launch and input tests. Tar, AppImage, RPM and Flatpak have narrower smoke checks. The Arch recipe still needs a native build. No ARM64 or broad distribution support claim is made. See the [compatibility matrix](docs/compatibility.md) before deploying.
