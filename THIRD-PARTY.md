# Third-party notices

The portable ClickFlow.pyz contains the unmodified Python source files for Python-Xlib and six. Open the executable with a ZIP reader to inspect or extract those sources and the included notices.

| Component | License | Files inside the portable executable |
| --- | --- | --- |
| Python-Xlib | LGPL-2.1-or-later | `Xlib/`, `licenses/python3-xlib.txt`, `licenses/LGPL-2.1.txt`, `licenses/GPL-2.txt` |
| six | MIT (Expat) | `six.py`, `licenses/python3-six.txt` |
| ClickFlow | MIT | `clickflow/`, `__main__.py`, `licenses/ClickFlow.txt` |

The builder copies the distribution’s full copyright notices, including upstream author credits, with the bundled source. The Debian package loads both libraries from system packages. Python, GTK, GLib, Cairo, the system icon theme, and the desktop integration libraries are supplied by the operating system under their respective licenses.

Upstream projects maintain their license and attribution records. [Python-Xlib](https://github.com/python-xlib/python-xlib) · [six](https://github.com/benjaminp/six)

The tar, RPM, Flatpak, AppImage and Arch recipe use the same portable application payload. The x86-64 AppImage additionally uses the upstream [AppImage type 2 runtime](https://github.com/AppImage/type2-runtime) with a pinned digest recorded in packaging/formats.py. Retain the upstream runtime notices and review its distribution materials before public release.
