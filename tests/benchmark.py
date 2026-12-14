"""Measure the visible app with a private XTEST target. Never use a login display."""

import os
import statistics
import time
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk
from clickflow.window import Window, XPointer
from xclient import Receiver


def spin(seconds):
    loop = GLib.MainLoop()
    GLib.timeout_add(int(seconds * 1000), lambda: loop.quit())
    loop.run()


def main():
    receiver = Receiver()
    app = Gtk.Application(application_id="app.clickflow.Benchmark", flags=Gio.ApplicationFlags.NON_UNIQUE)
    app.register(None)
    window = Window(app)
    spin(0.4)
    receiver.focus()
    times = []
    original = XPointer.click

    def measure(self, button):
        times.append(time.monotonic_ns())
        return original(self, button)

    XPointer.click = measure
    print("interval_ms,CPU_percent,RSS_MiB,pairs,rate,mean_ms,stdev_ms,p95_abs_error_ms,stop_ms")
    for interval in (0, 100, 1):
        times.clear()
        if interval:
            window.parts[3].set_text(str(interval))
            spin(0.4)
        cpu, start = time.process_time(), time.monotonic()
        if interval:
            window.start_run()
        spin(3)
        end = time.monotonic()
        window.engine.close()
        stop = (time.monotonic() - end) * 1000
        pct = (time.process_time() - cpu) * 100 / (end - start)
        rss = int(Path("/proc/self/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 2**20
        pairs = len(receiver.events()) // 2
        assert pairs == len(times) and (not interval or pairs > 2), window.engine.stats()
        gaps = [(b - a) / 1e6 for a, b in zip(times, times[1:])] or [0]
        avg = statistics.mean(gaps)
        p95 = sorted(abs(x - interval) for x in gaps)[int(0.95 * len(gaps))]
        print(
            ",".join(
                str(round(x, 4))
                for x in (
                    interval,
                    pct,
                    rss,
                    pairs,
                    1000 / avg if avg else 0,
                    avg,
                    statistics.pstdev(gaps),
                    p95,
                    stop,
                )
            ),
            flush=True,
        )
        spin(0.35)
    window.shutdown()
    window.destroy()
    receiver.close()


if __name__ == "__main__":
    main()
