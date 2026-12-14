import signal
import sys
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gio, GLib, Gtk

from .window import Window


class Application(Gtk.Application):
    def __init__(self):
        super().__init__(
            application_id="app.clickflow.ClickFlow", flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE
        )
        self.window = None

    def do_activate(self):
        if self.window is None:
            self.window = Window(self)
        else:
            self.window.present_window()

    def do_command_line(self, cmd):
        args = cmd.get_arguments()[1:]
        if not args:
            self.activate()
        elif args == ["--stop"]:
            if self.window:
                self.window.action("emergency")
        elif args == ["--toggle"]:
            if self.window:
                self.window.action("toggle")
            else:
                self.activate()
        else:
            return 2
        return 0

    def do_shutdown(self):
        if self.window:
            self.window.shutdown()
        Gtk.Application.do_shutdown(self)


def main():
    args = sys.argv[1:]
    if args in (["--help"], ["-h"]):
        print(
            "Usage: clickflow [--toggle | --stop | --check | --version]\nOpen ClickFlow, toggle an existing session, or stop clicking."
        )
        return 0
    if args == ["--version"]:
        print("ClickFlow 2.0.0")
        return 0
    if args not in ([], ["--toggle"], ["--stop"]):
        print("Unknown arguments. Use clickflow --help.", file=sys.stderr)
        return 2
    GLib.set_application_name("ClickFlow 2.0")
    GLib.set_prgname("app.clickflow.ClickFlow")
    if not Gtk.init_check()[0]:
        print(
            "ClickFlow needs a graphical Linux desktop. Open it inside your desktop session.", file=sys.stderr
        )
        return 1
    app = Application()

    def terminate():
        if app.window:
            app.window.quit_app()
        else:
            app.quit()
        return False

    for sig in (signal.SIGTERM, signal.SIGINT):
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, sig, terminate)
    return app.run(sys.argv)
