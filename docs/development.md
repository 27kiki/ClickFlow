# Build and test ClickFlow

Use a clean checkout of the v2.0.0 tag or the release/2.0 branch. The baseline tag is v1.0.0. Commands run at the repository root with the distribution Python. On Mint 22.3 or an Ubuntu 24.04 build machine, install the following as build dependencies.

```sh
sudo apt install python3-gi-cairo gir1.2-gtk-3.0 python3-xlib python3-six \
  gir1.2-ayatanaappindicator3-0.1 xdg-desktop-portal librsvg2-common \
  adwaita-icon-theme gsettings-desktop-schemas fonts-dejavu-core dpkg \
  desktop-file-utils libgtk-3-bin xvfb xauth x11-xkb-utils metacity dbus-daemon fakeroot
./launch.py --check
/usr/bin/python3 -I packaging/build.py dist
/usr/bin/python3 -I packaging/formats.py dist
tests/check-formats dist
CLICKFLOW_RELEASE_DIR="$PWD/dist" tests/run-tests
(cd dist && sha256sum --check SHA256SUMS)
tests/benchmark
```

Launch a source checkout with `./launch.py`. The app uses Python 3.10 or later. No virtualenv, compiler, privileged runtime or service is required. The version check and dependency check do not send input. The first builder uses desktop-file-validate and dpkg-deb. It creates a Debian file, a portable executable containing the distribution Python-Xlib and six files, and checksums. The second builder adds a tar archive and a matching Arch PKGBUILD. Use a fresh output directory for each release. The checksum list covers all regular files in that directory.

For two independent local builds, run the first builder in two different output folders and compare the two Debian files and both executables with cmp. The byte comparison assumes the same Python, library files, system notices, documentation, dpkg and SOURCE_DATE_EPOCH. The build timestamp defaults to 1795996800. No reproducibility claim is made for native RPM or OSTree metadata.

## Additional package builds

Use a Mint or Debian-family packaging host with RPM tools, cpio, squashfs-tools and Flatpak. The GNOME 50 runtime must be available to Flatpak. The AppImage builder expects the upstream [type 2 runtime](https://github.com/AppImage/type2-runtime/releases/tag/continuous) for x86-64. The exact runtime SHA-256 is pinned in packaging/formats.py. The continuous download can change. If a mismatch occurs, verify the upstream release independently before updating that pin. The build never executes an unverified runtime.

```sh
/usr/bin/python3 -I packaging/build.py dist
/usr/bin/python3 -I packaging/formats.py dist --rpm --runtime /path/to/runtime-x86_64 --flatpak
tests/check-formats dist
```

Omit individual flags for formats without prerequisites. The RPM spec targets Fedora-style dependency names. It packages the portable tar payload. The Arch template embeds the generated tar digest for a local makepkg build. Replace the local source with a real, versioned release URL and generate .SRCINFO before an AUR submission. The local recipe has not been submitted to the AUR. The Flatpak build uses the installed GNOME platform for both build initialization and runtime. It copies prebuilt Python sources, requests Wayland, fallback X11 and IPC, and uses the portal for Wayland input. It does not request host device or home access. Its smoke test creates a separate temporary Flatpak user installation. An AppImage still needs system Python, GTK and Cairo. Its smoke test uses extract-and-run mode.

## Automated checks

The test runner creates a private Xvfb display, Metacity instance, session bus and configuration directory. An independent X client observes keyboard and mouse events. Run desktop tests only through that harness. The release cases use a disposable dpkg root with host dependency records. Tests without a display can be run separately.

```sh
PYTHONPATH=.:tests /usr/bin/python3 -m unittest -v test_core test_engine test_library
```

The timing conversion regression includes all 3,600,000 previously accepted millisecond intervals. It takes longer than the desktop tests. A virtual clock exercises the ten-cycle practice sequence. The benchmark script measures real XTEST traffic, not the virtual clock. Do not compare benchmark times across unrelated hosts. The CI workflow builds and verifies the Debian, portable, tar and recipe files and runs the desktop suite on Ubuntu. See the [GitHub Actions runs](https://github.com/27kiki/ClickFlow/actions) for current hosted CI results.

## Manual checks before publishing

Use [the matrix](compatibility.md) to track an isolated VM, disposable desktop or explicitly authorized test account. Start with a three-click count in a scratch window. Verify each mouse button, shortcut release, F8 while holding Ctrl, scrolling, a simple text action, pause on recorder focus loss, backup restore, large fonts, panel loss and clean removal. On Wayland, deny and re-request access, verify the displayed shortcut labels, revoke access during a hold, and check the target receives paired events. Re-test on the intended compositor. Never point tests at a login screen or sensitive application.
