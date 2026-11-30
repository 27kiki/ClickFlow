# ClickFlow

ClickFlow is a free, open-source autoclicker for Linux Mint Cinnamon. Place your pointer over a target, press **F6** to start, and press **F8** for an emergency stop. ClickFlow starts idle every time you open it.

| Light mode | Dark mode |
|:---:|:---:|
| ![ClickFlow in light mode, showing mouse buttons, timing controls and session statistics](docs/screenshots/light.png) | ![The same ClickFlow controls in dark mode](docs/screenshots/dark.png) |

## Install

Download **clickflow_1.0.0_all.deb** from the repository’s **Releases** page. Double-click it in Mint’s file manager and choose **Install Package**, or run the following command in your download directory.

```sh
sudo apt install ./clickflow_1.0.0_all.deb
```

Open **ClickFlow** from the application menu or run `clickflow`. The package manager handles dependencies. Installing the package uses administrator privileges. ClickFlow itself runs as your desktop user.

**Portable option.** Download **ClickFlow.pyz** from the same release. It includes the application, Python-Xlib, and six. It uses Mint’s system Python 3.10 or later, GTK 3, PyGObject, Cairo bindings, and SVG loader.

```sh
chmod +x ClickFlow.pyz
./ClickFlow.pyz
```

**Check a download.** Save `SHA256SUMS` beside your downloaded package and run `sha256sum --check --ignore-missing SHA256SUMS`. Look for `OK` next to the file you intend to use.

## Use ClickFlow

1. Choose **Left**, **Middle**, or **Right**. Each click sends a complete press and release at the current pointer position.
2. Enter an interval in hours, minutes, seconds, and milliseconds, or select **CPS** and enter clicks per second. The default is **100 ms** or **10 CPS**.
3. Leave **Repeat** on **Until stopped**, or choose **Click count** and enter the number of clicks to send.
4. Move the pointer to the target. **F6** toggles clicking and **F8** stops it. The window and tray also have Start and Stop controls.

On X11, open **Preferences**, select a shortcut, press and release your desired key combination, then choose **Apply**. The app checks for conflicting bindings. On Wayland, shortcut assignment is handled by the desktop.

### Timing and statistics

Every whole millisecond from **1 ms to 1 hour** is supported. CPS input rounds to the nearest whole millisecond. For example, 3 CPS gives a 333 ms interval. The first click is sent as soon as the input connection is ready. A monotonic timer schedules subsequent clicks.

The session monitor shows completed click pairs, accumulated active time, and clicks completed in the preceding second. **Reset** clears those statistics and preserves the stopping count for the current run. At the fastest setting, 1,000 CPS is the *requested* rate. Server load and the receiving application affect the result. An emergency stop interrupts the timer and lets a click already in progress finish releasing the button.

### Appearance and tray

Choose **Light**, **Dark**, or **Follow system theme** in Preferences. Enable **Minimize and close to tray** to keep clicking with the window hidden. Use **Open ClickFlow** in the tray to restore the window or **Quit** to exit. If the panel has no tray host, minimizing uses the taskbar and closing exits.

## Compatibility and limitations

| Session | Support |
| --- | --- |
| Linux Mint Cinnamon on X11 | Primary target. The X server must provide XTEST. Global shortcuts work while ClickFlow is unfocused or hidden. An existing global binding can prevent a key from being assigned. |
| Wayland | Choose **Enable pointer access** and approve the desktop permission dialog. Clicking requires a RemoteDesktop portal that supports pointer button notifications. Global shortcuts require the GlobalShortcuts portal or shortcuts assigned in desktop settings. Tray support depends on an indicator host. |

When the desktop provides pointer control but lacks a shortcut portal, assign shortcuts in its keyboard settings to `clickflow --toggle` and `clickflow --stop`. For the portable build, use its full executable path. With ClickFlow closed, `--toggle` opens it idle and `--stop` exits. If there is no compatible pointer portal, use the Cinnamon Xorg session at login. Some applications filter synthetic input.

## Settings and removal

Settings are stored locally in `$XDG_CONFIG_HOME/clickflow/settings.json`, which defaults to `~/.config/clickflow/settings.json`. Both distributions share the same settings. ClickFlow runs locally, with no telemetry, ads, account, or payment requirement.

Quit the app, then run `sudo apt remove clickflow` to uninstall the Debian package. To remove the portable version, delete `ClickFlow.pyz`. To clear your preferences as well, delete the settings file after quitting.

## Development and license

ClickFlow was developed with AI assistance. The source, build scripts, and automated tests are included in this repository. [Build and test instructions](docs/development.md)

ClickFlow is released under the MIT License, copyright © 2026 27_kiki. Bundled libraries retain their own licenses. [MIT license](LICENSE) · [Third-party notices](THIRD-PARTY.md)
