# Third-party notices

The portable ClickFlow.pyz contains the unmodified Python source files for Python-Xlib and six. Open the executable with a ZIP reader to inspect or extract those sources and the included notices.

| Component | License | Files inside the portable executable |
| --- | --- | --- |
| Python-Xlib | LGPL-2.1-or-later | `Xlib/`, `licenses/python3-xlib.txt`, `licenses/LGPL-2.1.txt`, `licenses/GPL-2.txt` |
| six | MIT (Expat) | `six.py`, `licenses/python3-six.txt` |
| ClickFlow | MIT | `clickflow/`, `__main__.py`, `licenses/ClickFlow.txt` |

The builder copies the distribution’s full copyright notices, including upstream author credits, with the bundled source. The Debian package loads both libraries from system packages. Python, GTK, GLib, Cairo, the system icon theme, and the desktop integration libraries are supplied by the operating system under their respective licenses.

Upstream projects maintain their license and attribution records. [Python-Xlib](https://github.com/python-xlib/python-xlib) · [six](https://github.com/benjaminp/six)

The tar, RPM, Flatpak, AppImage and Arch recipe use the same portable application payload. The x86-64 AppImage additionally uses the upstream [AppImage type 2 runtime](https://github.com/AppImage/type2-runtime) with a pinned digest recorded in packaging/formats.py. The [runtime source and build scripts](https://github.com/AppImage/type2-runtime/tree/fedfad51acc2860b2916a1eef32ba4a500ff31ef) correspond to the [upstream build](https://github.com/AppImage/type2-runtime/actions/runs/39320578745). The upstream notice follows.

## AppImage runtime notice

MIT License

Copyright (c) 2004-23 probonopd

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

The AppImage runtime executable contains statically linked code from
the following third party libraries, which are licensed under
the following terms:

* musl libc, licensed under the terms of
  https://git.musl-libc.org/cgit/musl/tree/COPYRIGHT
* libfuse, licensed under the terms of
  https://github.com/libfuse/libfuse/blob/master/LGPL2.txt
* squashfuse, licensed under the terms of
  https://github.com/vasi/squashfuse/blob/master/LICENSE
* libzstd, licensed under the terms of
  https://github.com/facebook/zstd/blob/dev/LICENSE
* zlib, licensed under the terms of
  https://zlib.net/zlib_license.html
