import os
import tempfile
import time
import unittest

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk
from Xlib import X, XK
from Xlib.protocol import event

from clickflow.core import MAX_MS
from clickflow.window import Window
from xclient import Receiver


def pump(seconds=.04):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        while GLib.MainContext.default().pending():
            GLib.MainContext.default().iteration(False)
        time.sleep(.001)


def until(pred, seconds=2):
    end = time.monotonic() + seconds
    while not pred() and time.monotonic() < end:
        pump(.005)
    if not pred():
        raise AssertionError("GUI condition timed out")


def children(widget):
    yield widget
    if isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            yield from children(child)


def desktop_application():
    if not hasattr(desktop_application,"app"):
        app = Gtk.Application(application_id="app.clickflow.Tests", flags=Gio.ApplicationFlags.NON_UNIQUE)
        app.register(None)
        desktop_application.app = app
    return desktop_application.app


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = desktop_application()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(os.environ.__setitem__, "XDG_CONFIG_HOME", os.environ["XDG_CONFIG_HOME"])
        os.environ["XDG_CONFIG_HOME"] = self.tmp.name
        self.rx = Receiver()
        self.w = Window(self.app)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.rx.close)
        self.addCleanup(self.close_window)
        pump()
        self.rx.focus()
        self.assertTrue(self.w.start_btn.get_sensitive(), self.w.notice)
        self.assertFalse(self.w.engine.stats().active)

    def close_window(self):
        if not self.w.dead:
            self.w.shutdown()
        self.w.destroy()
        pump(.01)

    def test_three_buttons_minimum_and_count(self):
        w = self.w
        w.parts[3].set_text("1")
        w.repeat.set_active(1)
        w.limit.set_text("16")
        for i, name in enumerate(("Left", "Middle", "Right"), 1):
            w.buttons[name].clicked()
            self.rx.focus()
            w.start_btn.clicked()
            until(lambda: not w.engine.stats().active)
            pump()
            self.assertEqual(self.rx.events(), [(X.ButtonPress, i), (X.ButtonRelease, i)] * 16)
        self.assertEqual(w.engine.stats().total, 48)

    def test_max_interval_and_emergency_background(self):
        w = self.w
        w.parts[3].set_text("0")
        w.parts[0].set_text("1")
        self.assertEqual(w.cfg.interval, 3_600_000)
        w.hide()
        self.rx.tap("F6")
        until(lambda: w.engine.stats().total == 1)
        pump(.1)
        self.assertEqual(w.engine.stats().total, 1)
        self.rx.tap("F8")
        until(lambda: not w.engine.stats().active, .5)
        self.assertEqual(self.rx.events(), [(X.ButtonPress, 1), (X.ButtonRelease, 1)])
        self.rx.tap("F8")
        pump()
        self.assertFalse(w.engine.stats().active)

    def test_held_key_and_repeated_toggling(self):
        w = self.w
        w.parts[3].set_text("20")
        self.rx.d.change_keyboard_control(auto_repeat_mode=X.AutoRepeatModeOn)
        self.rx.key("F6", True)
        until(lambda: w.engine.stats().active)
        # Xvfb sends real repeating release/press pairs while the key is down.
        pump(1.15)
        self.assertTrue(w.engine.stats().active)
        self.assertGreater(w.engine.stats().total, 35)
        self.assertGreater(w.engine.stats().cps, 25)
        self.rx.key("F6", False)
        pump(.02)
        for _ in range(4):
            self.rx.tap("F6")
            until(lambda: not w.engine.stats().active)
            pump(.015)
            self.rx.tap("F6")
            until(lambda: w.engine.stats().active)
            pump(.015)
        self.rx.tap("F8")
        until(lambda: not w.engine.stats().active)
        count = w.engine.stats().total
        pump(.12)
        self.assertEqual(w.engine.stats().total, count)

    def test_shortcut_conflict_rollback_and_custom_combo(self):
        d = self.rx.d
        code = d.keysym_to_keycode(XK.string_to_keysym("F9"))
        self.rx.root.grab_key(code, 0, False, X.GrabModeAsync, X.GrabModeAsync)
        d.sync()
        with self.assertRaisesRegex(ValueError, "already in use"):
            self.w.hotkeys.bind("F7", "F9")
        self.assertTrue(self.rx.can_grab("F7"))
        self.assertFalse(self.rx.can_grab("F6"))
        self.w.hotkeys.bind("Ctrl+F7", "F8")
        self.assertTrue(self.rx.can_grab("F6"))
        self.rx.key("Control_L", True)
        self.rx.tap("F7")
        self.rx.key("Control_L", False)
        until(lambda: self.w.engine.stats().active)
        self.rx.tap("F8")
        until(lambda: not self.w.engine.stats().active)

    def test_preferences_keyboard_recording_and_restart(self):
        w = self.w
        result = []
        def send_combo():
            capture = next(d for d in Gtk.Window.list_toplevels() if d.get_title() == "Record shortcut")
            capture.get_window().focus(Gdk.CURRENT_TIME)
            Gdk.Display.get_default().sync()
            self.rx.key("Control_L", True)
            self.rx.tap("F7")
            self.rx.key("Control_L", False)
            return False
        def interact():
            try:
                prefs = next(d for d in Gtk.Window.list_toplevels() if d.get_title() == "Preferences")
                record = next(b for b in children(prefs) if isinstance(b, Gtk.Button) and b.get_label() == "F6")
                GLib.timeout_add(100, send_combo)
                record.clicked()
                result.append(record.get_label())
                theme = next(c for c in children(prefs) if isinstance(c, Gtk.ComboBoxText))
                theme.set_active_id("Dark")
                self.assertTrue(w.dark)
                prefs.response(Gtk.ResponseType.OK)
            except Exception as exc:
                result.append(exc)
                for top in Gtk.Window.list_toplevels():
                    if isinstance(top, Gtk.Dialog):
                        top.response(Gtk.ResponseType.CANCEL)
            return False
        GLib.timeout_add(80, interact)
        def dismiss():
            for top in Gtk.Window.list_toplevels():
                if isinstance(top, Gtk.Dialog):
                    top.response(Gtk.ResponseType.CANCEL)
            return False
        timeout = GLib.timeout_add(3000, dismiss)
        w.preferences()
        GLib.source_remove(timeout)
        self.assertEqual(result, ["Ctrl+F7"])
        self.assertEqual(w.cfg.toggle, "Ctrl+F7")
        w.shutdown()
        w.destroy()
        self.w = Window(self.app)
        self.assertEqual(self.w.cfg.theme, "Dark")
        self.assertEqual(self.w.cfg.toggle, "Ctrl+F7")
        self.assertFalse(self.w.engine.stats().active)
        self.w.apply_theme("Light")
        self.assertFalse(self.w.dark)
        self.w.apply_theme("System")
        self.assertIsInstance(self.w.dark, bool)

    def test_entry_validation_and_alternate_mode(self):
        w = self.w
        w.modes["CPS"].clicked()
        w.rate.set_text("3")
        self.assertEqual(w.cfg.interval, 333)
        self.assertEqual(w.parts[3].get_text(), "333")
        for text in ("0", "1001", "x", ""):
            w.rate.set_text(text)
            self.assertFalse(w.start_btn.get_sensitive())
            self.assertTrue(w.banner.get_visible())
        w.rate.set_text("1000")
        self.assertTrue(w.start_btn.get_sensitive())
        w.modes["Interval"].clicked()
        self.assertEqual(w.parts[3].get_text(), "1")
        w.repeat.set_active(1)
        w.limit.set_text("0")
        self.assertFalse(w.start_btn.get_sensitive())
        w.limit.set_text("1")
        self.assertTrue(w.start_btn.get_sensitive())

    def test_statistics_reset_preserves_run_limit(self):
        w = self.w
        w.repeat.set_active(1)
        w.limit.set_text("12")
        w.parts[3].set_text("25")
        w.start_run()
        until(lambda: w.engine.stats().total >= 3)
        w.reset.clicked()
        until(lambda: not w.engine.stats().active)
        self.assertEqual(len(self.rx.events()), 24)
        self.assertLess(w.engine.stats().total, 12)
        self.assertGreater(w.engine.stats().elapsed, .05)
        w.reset.clicked()
        self.assertEqual(w.engine.stats().elapsed, 0)
        self.assertEqual(w.engine.stats().total, 0)

    def test_tray_embed_hide_open_actions_and_panel_loss(self):
        w, d = self.w, self.rx.d
        # Minimal XEmbed tray manager on the private server. GTK supplies the socket.
        traywin = Gtk.Window()
        socket = Gtk.Socket()
        traywin.add(socket)
        traywin.show_all()
        pump()
        owner = self.rx.root.create_window(0, 0, 1, 1, 0, X.CopyFromParent)
        selection = d.intern_atom("_NET_SYSTEM_TRAY_S0")
        owner.set_selection_owner(selection, X.CurrentTime)
        self.rx.root.send_event(event.ClientMessage(window=self.rx.root, client_type=d.intern_atom("MANAGER"),
                                data=(32, [X.CurrentTime, selection, owner.id, 0, 0])), event_mask=X.StructureNotifyMask)
        d.sync()
        def docked():
            while d.pending_events():
                msg = d.next_event()
                if msg.type == X.ClientMessage and msg.client_type == d.intern_atom("_NET_SYSTEM_TRAY_OPCODE"):
                    socket.add_id(msg.data[1][2])
            return w.tray_available()
        until(docked)
        w.tray.emit("popup-menu", 3, Gtk.get_current_event_time())
        until(w.menu.get_mapped)
        w.menu.popdown()
        w.cfg.tray = True
        w.iconify()
        until(lambda: not w.get_visible())
        self.rx.focus()
        w.tray_start.activate()
        until(lambda: w.engine.stats().total > 0)
        w.tray_stop.activate()
        until(lambda: not w.engine.stats().active)
        w.menu.get_children()[0].activate()
        until(w.get_visible)
        self.assertTrue(w.on_delete())
        self.assertFalse(w.get_visible())
        owner.destroy()
        d.sync()
        traywin.destroy()
        until(w.get_visible)
        self.assertEqual([i.get_label() for i in w.menu.get_children() if not isinstance(i, Gtk.SeparatorMenuItem)],
                         ["Open ClickFlow 2.0", "Start", "Stop", "Quit"])

    def test_clean_shutdown_while_clicking(self):
        self.w.start_run()
        until(lambda: self.w.engine.stats().total > 0)
        self.w.shutdown()
        self.assertFalse(self.w.engine.thread.is_alive())
        self.assertTrue(self.rx.can_grab("F6"))
        self.assertTrue(self.rx.can_grab("F8"))
        self.assertFalse(self.rx.root.query_pointer().mask & (X.Button1Mask | X.Button2Mask | X.Button3Mask))

    def test_start_button_under_pointer_respects_count(self):
        from Xlib.ext import xtest
        w = self.w
        w.repeat.set_active(1)
        w.limit.set_text("1")
        w.present_window()
        pump(.1)
        x, y = w.start_btn.translate_coordinates(w, 8, 8)
        _, root_x, root_y = w.get_window().get_origin()
        self.rx.root.warp_pointer(root_x + x, root_y + y)
        xtest.fake_input(self.rx.d, X.ButtonPress, 1)
        xtest.fake_input(self.rx.d, X.ButtonRelease, 1)
        self.rx.d.sync()
        pump(.4)
        self.assertEqual(w.engine.stats().total, 1)
        self.assertFalse(w.engine.stats().active)

    def test_shortcuts_with_keyboard_locks(self):
        for lock in ("Num_Lock", "Caps_Lock"):
            self.rx.tap(lock)
            self.rx.tap("F6")
            until(lambda: self.w.engine.stats().active)
            self.rx.tap("F8")
            until(lambda: not self.w.engine.stats().active)
            self.rx.tap(lock)
            pump(.02)

    def test_system_theme_changes_live(self):
        w = self.w
        before = w.desktop.get_string("color-scheme")
        try:
            w.desktop.set_string("color-scheme", "prefer-dark")
            until(lambda: w.dark)
            w.desktop.set_string("color-scheme", "prefer-light")
            until(lambda: not w.dark)
            w.cfg.theme = "Dark"
            w.apply_theme()
            self.assertTrue(w.dark)
        finally:
            w.desktop.set_string("color-scheme", before)

    def test_record_shortcut_already_owned_by_another_client(self):
        d = self.rx.d
        code = d.keysym_to_keycode(XK.string_to_keysym("F9"))
        self.rx.root.grab_key(code, 0, False, X.GrabModeAsync, X.GrabModeAsync)
        d.sync()
        def send():
            self.rx.tap("F9")
            return False
        def cancel():
            for widget in Gtk.Window.list_toplevels():
                if isinstance(widget, Gtk.Dialog):
                    widget.response(Gtk.ResponseType.CANCEL)
            return False
        GLib.timeout_add(200, send)
        fallback = GLib.timeout_add(1800, cancel)
        key = self.w.record(self.w)
        if key:
            GLib.source_remove(fallback)
        self.assertEqual(key, "F9")
        with self.assertRaisesRegex(ValueError, "already in use"):
            self.w.hotkeys.bind(key, self.w.cfg.emergency)
        self.assertFalse(self.rx.can_grab("F6"))

    def test_emergency_stop_at_maximum_rate(self):
        w = self.w
        w.parts[3].set_text("1")
        w.hide()
        self.rx.focus()
        self.assertEqual(w.cfg.interval, 1)
        for _ in range(8):
            w.reset_stats()
            self.rx.tap("F6")
            until(lambda: w.engine.stats().total >= 100)
            self.rx.tap("F8")
            until(lambda: not w.engine.stats().active, .5)
            events = self.rx.events()
            self.assertEqual(events, [(X.ButtonPress, 1), (X.ButtonRelease, 1)] * w.engine.stats().total)
            self.assertFalse(self.rx.root.query_pointer().mask & X.Button1Mask)
            pump(.04)
            self.assertEqual(self.rx.events(), [])

    def test_emergency_after_overlapping_hotkey_releases(self):
        w = self.w
        w.parts[3].set_text("1")
        self.rx.key("F6", True)
        until(lambda: w.engine.stats().total >= 20)
        self.rx.key("F8", True)
        until(lambda: not w.engine.stats().active)
        # Releasing the key that activated the passive grab ends the grab.
        self.rx.key("F6", False)
        self.rx.key("F8", False)
        pump(.04)
        self.rx.tap("F6")
        until(lambda: w.engine.stats().active)
        self.rx.tap("F8")
        until(lambda: not w.engine.stats().active, .5)

    def test_repeated_runs_release_resources(self):
        from pathlib import Path
        import threading
        from gi.repository import GObject
        w = self.w
        w.parts[3].set_text("1")
        w.repeat.set_active(1)
        w.limit.set_text("2")
        def finite_run():
            w.start_run()
            until(lambda: not w.engine.stats().active)
            pump(.015)
            self.assertFalse(w.engine.thread.is_alive())
        finite_run()
        fd_dir = Path("/proc/self/fd")
        before = len(list(fd_dir.iterdir()))
        for _ in range(50):
            finite_run()
        self.assertLessEqual(len(list(fd_dir.iterdir())), before + 1)
        self.assertFalse(any(t.name == "ClickFlow pointer" for t in threading.enumerate()))
        signals = list(w.theme_signals)
        w.shutdown()
        self.assertTrue(all(not GObject.signal_handler_is_connected(obj, handler)
                            for obj, handler in signals))
