# Compatibility matrix for ClickFlow 2.0

Results through 14 December 2026. A package build alone does not establish support. All actual input tests used an isolated virtual display. No login desktop received test input.

| Distribution or environment | Architecture | Desktop and session | Features and package checks | Status |
|---|---|---|---|---|
| Linux Mint 22.3 Zena | x86-64 | Metacity on private Xvfb with XTEST | Buttons, keys, text, held Ctrl emergency stop, motion, drag, scroll, hotkeys, focused recorder, profiles, tray and themes. Debian install, launch, remove in temporary dpkg root. Portable launch and stop | Passed in virtual X11 |
| Linux Mint 22.3 | x86-64 | Private D-Bus service on the Xvfb harness | Simulated RemoteDesktop and GlobalShortcuts for buttons, keyboard, scrolling, consent, revocation and routine assignments | Protocol tests passed. No real Wayland session |
| Linux Mint 22.3 | x86-64 | Shell and GNOME 50 runtime | Tar installation, version, launcher validation and removal. AppImage extract-and-run. RPM digest and executable extraction. Flatpak isolated installation, dependency/version checks and removal | Smoke checks only |
| Linux Mint 22.3 | x86-64 | Cinnamon X11 and Wayland | Debian, portable, tar, AppImage. Panel, permission prompts, live targets and graphical installation | Untested |
| Ubuntu 24.04 | x86-64 | GNOME X11 and Wayland | Debian, portable, tar, Flatpak. CI configuration uses virtual X11 | CI uses Xvfb. Real desktops untested |
| Debian 13 | x86-64 | XFCE, MATE, LXQt on X11, GNOME Wayland | Debian, portable, tar | Untested |
| Fedora 43 | x86-64 | GNOME and KDE Plasma Wayland | RPM and Flatpak. Native package resolution and desktop portals | Untested |
| Arch Linux rolling | x86-64 | KDE Plasma and Hyprland Wayland, XFCE X11 | Local PKGBUILD syntax and checksum checked on Mint. No makepkg build | Untested on Arch |
| Pop!_OS 24.04 | x86-64 | COSMIC Wayland | Debian and portable | Untested |
| Manjaro and EndeavourOS rolling | x86-64 | XFCE X11, KDE Plasma Wayland | Local Arch recipe, tar | Untested |
| openSUSE Tumbleweed | x86-64 | KDE Plasma X11 and Wayland | Tar and Flatpak. Fedora RPM dependency names may differ | Untested |
| Zorin OS 18 | x86-64 | GNOME-based X11 and Wayland | Debian, tar | Untested |
| NixOS 26.05 | x86-64 | GNOME or Plasma Wayland | Flatpak candidate. Native Python launcher expects /usr/bin/python3 | Untested |
| All target distributions | ARM64 | Any desktop and session | Pure Python code is portable in principle. Native GTK, runtime and packaging need separate builds | Untested, no support claim |

The distribution versions in untested rows are test targets. They are not verified installations. No VM engine, KVM or Arch makepkg was available on the build host. Check the [GitHub Actions runs](https://github.com/27kiki/ClickFlow/actions) for the latest Ubuntu build status.

## Session rules

- X11 requires XTEST and an available keyboard binding for start and emergency stop. Input and hotkeys are disabled if initial registration fails. Change the shortcuts and retry. A compositor or a competing grab can intercept events. Text depends on layout and lock state.
- Wayland uses only the desktop's permission interfaces. Buttons, keys and scroll require the corresponding grant. A missing or denied grant produces a message. The portal may assign different shortcuts or decline them. Missing shortcut support leaves the desktop command and visible Stop available. ClickFlow never falls back to XWayland injection in a detected Wayland session.
- The recording pad is focus-scoped everywhere. Only X11 records absolute positions. Wayland uses the live pointer. The app does not capture input from another program or obtain a screen stream. It cannot provide absolute paths or drags there. Always-on-top on Wayland is delegated to the compositor.
- XEmbed on X11 and an optional Ayatana indicator on Wayland depend on a working panel host. A missing tray falls back to normal window behavior. GTK 3 emits legacy StatusIcon deprecation warnings. Test keyboard navigation, large fonts and screen readers on the intended desktop before claiming accessibility coverage.
