# Building and testing ClickFlow

Use the distribution’s Python on Linux Mint 22.x or Ubuntu 24.04. Install the following build and test dependencies on a development machine.

```sh
sudo apt install python3-gi-cairo gir1.2-gtk-3.0 python3-xlib python3-six \
  gir1.2-ayatanaappindicator3-0.1 xdg-desktop-portal librsvg2-common \
  adwaita-icon-theme gsettings-desktop-schemas fonts-dejavu-core dpkg \
  desktop-file-utils libgtk-3-bin xvfb xauth x11-xkb-utils metacity dbus-daemon fakeroot
```

From the repository root, `./launch.py` opens the development version. Build and verify the release artifacts with these commands.

```sh
/usr/bin/python3 -I packaging/build.py dist
CLICKFLOW_RELEASE_DIR="$PWD/dist" tests/run-tests
(cd dist && sha256sum --check SHA256SUMS)
```

The build produces `clickflow_1.0.0_all.deb`, `ClickFlow.pyz`, and `SHA256SUMS`. The portable build copies the libraries and license notices installed by the distribution. Library versions can change package bytes across machines. The Debian build honors `SOURCE_DATE_EPOCH` and uses the release date by default.

The test runner starts a private Xvfb server, window manager, session bus and settings directory. An independent window counts XTEST press and release events. Package tests use a temporary dpkg database and fakeroot, exercise both executables and the installed menu entry, and remove the Debian package. Running `tests/run-tests` without `CLICKFLOW_RELEASE_DIR` builds fresh packages for those tests.

The GitHub Actions workflow runs on pushes, pull requests, and manual dispatch. Successful jobs save both tested packages and their checksum manifest as the **clickflow-linux** workflow artifact.

## Checks requiring a desktop

Automated tests use a controlled D-Bus service for the Wayland protocol. Check permission dialogs, global shortcut assignments, and pointer input on each intended Wayland compositor. On Cinnamon, check the panel’s tray appearance and the graphical package installer. The one-hour test interrupts the wait after the first click. Actual click acceptance and achieved speed depend on the target application and system load.
