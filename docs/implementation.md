# ClickFlow 2.0 implementation plan

The release baseline is 27kiki/ClickFlow main, tag v1.0.0, commit 03c985e. That tag was the only commit and branch tip at checkout. MIT. Python 3.10+, PyGObject, GTK 3, Cairo and python-xlib. Retain the single-instance command line, settings path, numeric conversions, XTEST and portal connections, key grab rollback, tray recovery, GTK widgets, icon, packaging and private desktop tests. The original engine could only issue complete click pairs at the live cursor. The settings file lacked versioning and the UI imposed a one-hour interval limit. No recorder or routine format existed.

| Order | Objective and dependency | Exit check |
|---|---|---|
| 1 | Rebuild original code and establish costs | Verify both checksums, existing tests, private idle, 10 and 1,000 CPS runs |
| 2 | Replace the click-only worker after baseline | Monotonic waits, cancellation, resource cleanup and failure tests |
| 3 | Connect validated input actions to platform adapters | Mock and private display checks for key, pointer, position and timing |
| 4 | Compose the actions and record into the same representation | Editable example, loops, parallel conflict and recursion tests, focus loss and replay checks |
| 5 | Bind the engine to the GTK pages and local library | UI exercise, migration, import, palette, history and profile checks |
| 6 | Package and validate the integrated app | Repeat suite and benchmark, compare builds, publish only observed support in the matrix |

The original source built with /usr/bin/python3 -I packaging/build.py dist. Both hashes verified. All 29 original tests passed in 55.143 s with a private Xvfb, Metacity and D-Bus on Linux Mint 22.3 x86-64. The benchmark script measures three seconds per workload after opening a fresh window and a private receiver. Copy tests/benchmark and tests/benchmark.py into a clean v1.0.0 checkout to repeat the baseline. Each sample records process CPU including GTK, resident pages before draining the receiver, start-to-start monotonic gaps at the backend, and worker stop and join time. External clients, server and window manager CPU are excluded. The click count comes from the receiver. Short samples are sensitive to host load.
