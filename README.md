# ClickFlow 2.0

[Download for Linux Mint and Debian](https://github.com/27kiki/ClickFlow/releases/download/v2.0.0/clickflow_2.0.0_all.deb) · [Portable executable](https://github.com/27kiki/ClickFlow/releases/download/v2.0.0/ClickFlow.pyz) · [All builds](https://github.com/27kiki/ClickFlow/releases/tag/v2.0.0) · [Release notes](RELEASE_NOTES.md)

ClickFlow automates mouse and keyboard input on Linux. Start with one repeated click or build a sequence of typed text, keyboard shortcuts, pointer paths and waits. The application opens idle, stores its data locally and has no telemetry.

![ClickFlow mouse controls in dark mode](docs/screenshots/dark.png)

## Start safely

1. Open **Autoclicker**. Select Left, Middle or Right. The default is one click every 100 ms. For a first test, choose **Click count** and enter 3.
2. Place the pointer over a safe target. On X11, **F6** starts or toggles the selected job and **F8** stops it. Settings lets you change both shortcuts. The window has Start and Stop controls. Esc stops playback while ClickFlow has focus.
3. For hold-to-run, expand **Hold, delay and positions** and change the shortcut mode. Hold the toggle shortcut while you want clicks. The Start button remains a toggle-style start. A saved position uses absolute X11 screen coordinates. Add them with the three-second picker or enter pairs such as `120,80; 240,90`. One click advances one position, wrapping around the list.
4. Mouse and keyboard repeats accept a count, a run time or Until stopped. Timing is in whole milliseconds. CPS rounds to the nearest millisecond. A repeated hold cannot exceed its interval. A timed action releases the last hold at the deadline. The starting delay comes before the timed portion.

**Wayland** needs an approved desktop portal session. Use **Request pointer and keyboard access** and review the desktop prompt. In Preferences configure shortcuts and verify an emergency binding before unattended use. Reconfigure after assigning routine shortcuts. If no shortcut portal exists, bind the desktop commands `clickflow --toggle` and `clickflow --stop`. The latter stops an existing instance. Toggle opens a closed app idle. Without a stop shortcut, keep the Stop button accessible and use finite actions. Absolute paths, drags and stored coordinates require X11 in this build.

## Install or remove

Get the [ClickFlow 2.0 downloads and checksums](https://github.com/27kiki/ClickFlow/releases/tag/v2.0.0). See the [test matrix](docs/compatibility.md) before choosing a package. Check downloaded files with `sha256sum --check --ignore-missing SHA256SUMS`. Run the app as your normal desktop user.

- **Debian or Mint**. In the folder containing the package run `sudo apt install ./clickflow_2.0.0_all.deb`. Open ClickFlow in the application menu or run `clickflow`. Uninstall with `sudo apt remove clickflow`.
- **Portable**. Run `chmod +x ClickFlow.pyz` followed by `./ClickFlow.pyz --check` and `./ClickFlow.pyz`. Delete the file to remove it. Python-Xlib and six are bundled. On Mint install runtime dependencies with `sudo apt install python3-gi-cairo gir1.2-gtk-3.0 librsvg2-common adwaita-icon-theme`.
- **Tar archive**. Run `tar xf clickflow-2.0.0.tar.gz` and `cd clickflow-2.0.0`. Run `./clickflow` directly or `./install-user.sh install` for a per-user launcher in ~/.local. Keep the matching archive and run `./install-user.sh uninstall` to remove it.
- **AppImage**. On x86-64, make the file executable and run `./ClickFlow-2.0.0-x86_64.AppImage`. Without FUSE use `--appimage-extract-and-run`. Delete the file to remove it. The tar and AppImage builds have the same host dependencies as the portable executable.
- **RPM candidate**. On a Fedora test machine use `sudo dnf install ./clickflow-2.0.0-1.noarch.rpm` and `sudo dnf remove clickflow`. Native installation remains unverified.
- **Arch recipe**. Place the generated PKGBUILD and tarball together. Review the recipe and run `makepkg -si` as a regular user on an Arch test system. Remove with `sudo pacman -R clickflow-bin`. This is a local recipe, pending Arch validation and publication.
- **Flatpak candidate**. Requires the GNOME 50 runtime. Run `flatpak install --user --bundle ./ClickFlow-2.0.0.flatpak`, then `flatpak run app.clickflow.ClickFlow`. Remove with `flatpak uninstall --user app.clickflow.ClickFlow`. Portal and panel integration depend on the session. Flatpak uses its own private configuration directory.

## Keyboard and routines

Use **Ctrl+1** through **Ctrl+6** for the six pages. The Keyboard page accepts names such as `space`, `Return`, `F5` and `Ctrl+Shift+a`. Use lowercase base keys with explicit modifiers. Text entry sends characters at the selected interval, including across repetitions. Set a delay before focusing the target. Check the keyboard layout and lock keys. The X11 text adapter accepts base and Shift levels on the first keyboard group. Avoid secrets in saved content.

![The practice routine open in the sequence editor](docs/screenshots/routines.png)

On **Routines**, choose **Example** for a ten-pass editable demonstration. Check its coordinates and target application before running it. Use **Preview** to inspect the steps and estimated duration without sending input. **Test step** sends real input for a finite selection. Press F8 to cancel. A standalone press is released at test completion. Test explicit releases with their matching press.

Choose an action and **Add step**. Select a loop or Together to insert children. Drag to reorder, or use the arrow buttons. Double-click to edit. Use the checkbox to skip a step. Save a named routine, optionally add folder and tag labels and a shortcut, and find it later with search. Use Run routine to call another saved sequence. Exported files reference subroutines by name. Import dependencies first. Imports strip routine shortcuts and never start playback. Review contents and local references before running them. Save edits before switching drafts.

**Recorder** only accepts input in its own focused pad after Record. It does not listen to other windows. Press Esc or Pause before leaving the pad. Loss of focus pauses recording and closes open holds. Resume starts a new timing segment. Stop, choose the first and last steps, set playback speed and simplify movement if desired. Open the result in Routines. Move ClickFlow away from recorded points before replay. Discard clears capture memory. Editor drafts remain until replaced or closed.

## Statistics, appearance and storage

Statistics shows issued events, click and key rates, an estimated time remaining, timing errors and recent runs. Target applications can reject input. Stop also works through the tray when available. Choose Settings to customize colors, fonts, density and rounding, switch to compact layout, save profiles, turn on sounds or restore a backup. Always-on-top requests depend on the window manager.

Keep a backup before upgrading. Existing v1 preferences load from `$XDG_CONFIG_HOME/clickflow/settings.json` or `~/.config/clickflow/settings.json`. The first preferences write retains the old file as `settings.previous.json`. The previous copy rotates on subsequent saves. Profiles and routines live in `library.json`. History retains the latest 100 numeric run summaries and timestamps. Quick text is kept in memory unless explicitly saved in a profile or routine. Saved data, exported JSON and backups can contain plaintext. Package removal leaves user files in place. [Migration and recovery](docs/migration.md)

## Development

[Build and test](docs/development.md) · [Architecture](docs/architecture.md) · [Verification](docs/verification.md) · [Changes](CHANGELOG.md) · [MIT license](LICENSE) · [Third-party notices](THIRD-PARTY.md)

ClickFlow was developed with AI assistance. Copyright © 2026 27_kiki.
