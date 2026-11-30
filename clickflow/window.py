import tempfile
from pathlib import Path
from importlib import resources
from dataclasses import replace

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk

from .core import Engine, Store, click_count, cps_text, from_cps, from_parts, interval_parts
from .design import (CSS, DARK, LIGHT, MouseGlyph, Trace, add, app_icon, box, button, icon,
                     label, pad, rule, style)
from .portal import Portals
from .x11 import XHotkeys, XPointer, record_shortcut, session_type


def entry(name, size, maximum, number=True):
    field = Gtk.Entry()
    field.set_width_chars(size)
    field.set_max_width_chars(size)
    field.set_max_length(maximum)
    field.set_input_purpose(Gtk.InputPurpose.DIGITS if number else Gtk.InputPurpose.NUMBER)
    field.get_accessible().set_name(name)
    return field


def wrap_label(cls):
    widget = label("", cls)
    widget.set_line_wrap(True)
    widget.set_max_width_chars(68)
    return widget


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="ClickFlow")
        self.store = Store()
        self.cfg, warning = self.store.load()
        self.engine = Engine()
        self.hotkeys = self.portal = self.tray = self.indicator = None
        self.bound = self.dead = self.editing = False
        self.validation = self.notice = ""
        self.save_id = self.tick_id = self.tray_check_id = 0
        self.indicator_icons = None
        self.initializing = True
        self.session = session_type(Gdk.Display.get_default())
        self.set_default_size(656, 650)
        self.set_size_request(390, 380)
        self.set_icon(app_icon(64))
        style(self, "cf")
        self.css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(self.get_screen(), self.css,
                                               Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.theme_signals = []
        self.desktop = None
        source = Gio.SettingsSchemaSource.get_default()
        if source and source.lookup("org.gnome.desktop.interface", True):
            self.desktop = Gio.Settings.new("org.gnome.desktop.interface")
            if "color-scheme" in self.desktop.props.settings_schema.list_keys():
                handler = self.desktop.connect("changed::color-scheme", lambda *_: self.apply_theme())
                self.theme_signals.append((self.desktop, handler))
        gtk = Gtk.Settings.get_default()
        for prop in ("gtk-theme-name", "gtk-application-prefer-dark-theme"):
            handler = gtk.connect("notify::" + prop, lambda *_: self.apply_theme())
            self.theme_signals.append((gtk, handler))
        self.apply_theme()
        self.build()
        self.show_all()
        self.load_controls()
        self.initializing = False
        self.setup_backend()
        self.setup_tray()
        self.connect("delete-event", self.on_delete)
        self.connect("window-state-event", self.on_window_state)
        if warning:
            self.message(warning)
        self.update()

    def apply_theme(self, preview=None):
        name = preview or self.cfg.theme
        gtk = Gtk.Settings.get_default()
        system_dark = ("dark" in (gtk.props.gtk_theme_name or "").lower()
                       or gtk.props.gtk_application_prefer_dark_theme)
        if self.desktop and "color-scheme" in self.desktop.props.settings_schema.list_keys():
            preference = self.desktop.get_string("color-scheme")
            if preference in ("prefer-dark", "prefer-light"):
                system_dark = preference == "prefer-dark"
        self.dark = name == "Dark" or (name == "System" and system_dark)
        self.css.load_from_data(CSS.format(**(DARK if self.dark else LIGHT)).encode())

    def build(self):
        header = Gtk.HeaderBar(show_close_button=True)
        identity = box(gap=8)
        add(identity, Gtk.Image.new_from_pixbuf(app_icon(28)))
        add(identity, label("ClickFlow", "brand"))
        header.pack_start(identity)
        self.prefs = style(Gtk.Button(), "flat")
        self.prefs.add(icon("preferences-system-symbolic", 18))
        self.prefs.set_tooltip_text("Preferences")
        self.prefs.get_accessible().set_name("Preferences")
        self.prefs.connect("clicked", lambda *_: self.preferences())
        header.pack_end(self.prefs)
        self.set_titlebar(header)

        shell = box(True)
        self.add(shell)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        add(shell, scroll, True)
        body = pad(box(True, 14), 20, 16)
        scroll.add(body)
        hero = style(box(True), "hero")
        add(body, hero)
        monitor = pad(box(True, 12), 18, 14)
        add(hero, monitor)
        top = box(gap=9)
        add(monitor, top)
        add(top, label("Session monitor", "heading"))
        self.badge = add(top, label("●  Idle", "badge"))
        self.reset = button("Reset", "edit-clear-symbolic")
        self.reset.set_tooltip_text("Reset total clicks, elapsed time and measured rate")
        self.reset.connect("clicked", self.reset_stats)
        top.pack_end(self.reset, False, False, 0)
        add(monitor, rule())
        metrics = box(gap=12)
        metrics.set_homogeneous(True)
        add(monitor, metrics)
        self.metrics = []
        for name in ["Total clicks", "Elapsed time", "Measured CPS"]:
            col = add(metrics, box(True, 1), True)
            add(col, label(name, "caption"))
            row = add(col, box(gap=8))
            self.metrics.append(add(row, label("0", "metric")))
            if name == "Measured CPS":
                self.trace = Trace()
                add(row, self.trace, True)

        panel = style(box(True), "panel")
        add(body, panel)
        self.controls = pad(box(True, 11), 18, 14)
        add(panel, self.controls)
        add(self.controls, label("Click settings", "heading"))
        add(self.controls, label("Mouse button", "label"))
        choices = add(self.controls, box(gap=7))
        choices.set_homogeneous(True)
        self.buttons = {}
        for name in ("Left", "Middle", "Right"):
            pick = Gtk.ToggleButton()
            inner = box(gap=7)
            inner.set_halign(Gtk.Align.CENTER)
            add(inner, MouseGlyph(name))
            add(inner, label(name))
            pick.add(inner)
            pick.get_accessible().set_name(name + " mouse button")
            pick.connect("clicked", self.choose_button, name)
            self.buttons[name] = add(choices, pick, True)
        add(self.controls, rule())
        timing = add(self.controls, box(gap=6))
        add(timing, label("Click timing", "label"))
        modes = style(box(gap=3), "mini")
        timing.pack_end(modes, False, False, 0)
        self.modes = {}
        for name in ("Interval", "CPS"):
            pick = Gtk.ToggleButton(label=name)
            pick.connect("clicked", self.choose_mode, name)
            self.modes[name] = add(modes, pick)
        self.timing_stack = Gtk.Stack()
        self.timing_stack.set_homogeneous(False)
        add(self.controls, self.timing_stack)
        fields = box(gap=8)
        fields.set_homogeneous(True)
        self.parts = []
        for name in ("Hours", "Minutes", "Seconds", "Milliseconds"):
            area = add(fields, box(True, 3), True)
            field = entry(name, 3, 8)
            field.connect("changed", self.input_changed)
            add(area, field)
            add(area, label(name, "sub"))
            self.parts.append(field)
        self.timing_stack.add_named(fields, "Interval")
        cps_area = box(True, 3)
        self.rate = entry("Clicks per second", 14, 32, False)
        self.rate.connect("changed", self.input_changed)
        self.rate.connect("focus-out-event", self.normalize_rate)
        add(cps_area, self.rate)
        add(cps_area, label("Clicks per second", "sub"))
        self.timing_stack.add_named(cps_area, "CPS")
        self.equivalent = add(self.controls, label("", "sub"))
        add(self.controls, rule())
        repeat = add(self.controls, box(gap=8))
        add(repeat, label("Repeat", "label"))
        self.repeat = Gtk.ComboBoxText()
        for item in ("Until stopped", "Click count"):
            self.repeat.append_text(item)
        self.repeat.get_accessible().set_name("Repeat mode")
        self.repeat.connect("changed", self.repeat_changed)
        self.limit = entry("Number of clicks", 7, 10)
        self.limit.connect("changed", self.input_changed)
        repeat.pack_end(self.limit, False, False, 0)
        repeat.pack_end(self.repeat, False, False, 0)
        self.banner = wrap_label("error")
        add(body, self.banner)
        self.platform_button = button("Enable pointer access")
        self.platform_button.connect("clicked", lambda *_: self.portal and self.portal.enable_pointer())
        add(body, self.platform_button)

        footer = style(box(True), "footer")
        add(shell, footer)
        actions = pad(box(True, 9), 20, 12)
        add(footer, actions)
        row = add(actions, box(gap=9))
        row.set_homogeneous(True)
        self.start_btn = style(style(button("Start", "media-playback-start-symbolic"), "start"), "footerbutton")
        self.stop_btn = style(style(button("Stop", "media-playback-stop-symbolic"), "stop"), "footerbutton")
        self.start_btn.connect("clicked", lambda *_: self.start_run())
        self.stop_btn.connect("clicked", lambda *_: self.action("emergency"))
        add(row, self.start_btn, True)
        add(row, self.stop_btn, True)
        shortcuts = add(actions, box(gap=6))
        self.toggle_hint = add(shortcuts, label("", "shortcut"))
        add(shortcuts, label("Start / stop", "sub"))
        self.emergency_hint = add(shortcuts, label("", "shortcut"))
        self.emergency_hint.set_margin_start(7)
        add(shortcuts, label("Emergency stop", "sub"))
        shortcuts.pack_end(label(self.session, "sub"), False, False, 0)

    def load_controls(self):
        self.editing = True
        for field, val in zip(self.parts, interval_parts(self.cfg.interval)):
            field.set_text(str(val))
        self.rate.set_text(cps_text(self.cfg.interval))
        self.limit.set_text(str(self.cfg.limit))
        self.repeat.set_active(int(self.cfg.limited))
        for name, w in self.buttons.items():
            w.set_active(name == self.cfg.button)
            style(w, "selected", w.get_active())
        for name, w in self.modes.items():
            w.set_active(name == self.cfg.input_mode)
            style(w, "selected", w.get_active())
        self.timing_stack.set_visible_child_name(self.cfg.input_mode)
        self.limit.set_visible(self.cfg.limited)
        self.editing = False
        self.input_changed()

    def choose_button(self, widget, name):
        if self.editing:
            return
        self.cfg.button = name
        self.editing = True
        for key, w in self.buttons.items():
            w.set_active(key == name)
            style(w, "selected", key == name)
        self.editing = False
        self.save_later()

    def choose_mode(self, widget, name):
        if self.editing:
            return
        self.cfg.input_mode = name
        self.load_controls()

    def repeat_changed(self, *_):
        if not self.editing:
            self.cfg.limited = self.repeat.get_active() == 1
            self.limit.set_visible(self.cfg.limited)
            self.input_changed()

    def input_changed(self, *_):
        if self.editing:
            return
        self.editing = True
        self.validation = ""
        inputs = self.parts if self.cfg.input_mode == "Interval" else [self.rate]
        try:
            if self.cfg.input_mode == "Interval":
                ms = from_parts([v.get_text() for v in self.parts])
                self.rate.set_text(cps_text(ms))
            else:
                ms = from_cps(self.rate.get_text())
                for field, val in zip(self.parts, interval_parts(ms)):
                    field.set_text(str(val))
            self.cfg.interval = ms
            actual = format(float(cps_text(ms)), ".8g")
            self.equivalent.set_text(f"{ms:,} ms per click   ·   {actual} clicks/s")
        except ValueError as exc:
            self.validation = str(exc)
            self.equivalent.set_text("Enter a valid click interval.")
        for w in inputs:
            style(w, "invalid", bool(self.validation))
        try:
            if self.cfg.limited:
                self.cfg.limit = click_count(self.limit.get_text())
            style(self.limit, "invalid", False)
        except ValueError as exc:
            self.validation = self.validation or str(exc)
            style(self.limit, "invalid")
        self.editing = False
        if not self.validation and not self.initializing:
            self.save_later()
        self.update()

    def normalize_rate(self, *_):
        if not self.validation:
            self.rate.set_text(cps_text(self.cfg.interval))
        return False

    def save_later(self):
        if self.save_id:
            GLib.source_remove(self.save_id)
        self.save_id = GLib.timeout_add(250, self.save)

    def save(self):
        self.save_id = 0
        try:
            self.store.save(self.cfg)
        except (OSError, ValueError) as exc:
            self.message(f"Could not save settings. {exc}")
        return False

    def message(self, value):
        self.notice = value
        self.update()

    def setup_backend(self):
        if self.session == "Wayland":
            try:
                self.portal = Portals(self.action, self.portal_update, self.engine.stop)
            except GLib.Error as exc:
                self.message(exc.message)
            return
        if self.session != "X11":
            self.message("Open ClickFlow in an X11 or Wayland desktop session.")
            return
        try:
            self.hotkeys = XHotkeys(self.action, self.backend_failed)
            if not self.hotkeys.conn.has_extension("XTEST"):
                raise RuntimeError("This X server does not provide XTEST.")
            self.hotkeys.bind(self.cfg.toggle, self.cfg.emergency)
            self.bound = True
        except Exception as exc:
            self.backend_failed(str(exc))

    def backend_failed(self, msg):
        self.engine.stop()
        self.bound = False
        self.message(msg)

    def portal_update(self, msg):
        if msg:
            self.notice = msg
        elif self.portal and self.portal.access:
            self.notice = ""
        self.update()

    def start_run(self):
        if not self.start_btn.get_sensitive() or self.dead:
            return
        self.notice = ""
        pointer = self.portal.open_pointer if self.portal else XPointer
        if self.engine.start(self.cfg, pointer, lambda: GLib.idle_add(self.finished)):
            self.update()
            if not self.tick_id:
                self.tick_id = GLib.timeout_add(250, self.tick)

    def finished(self):
        if not self.dead:
            if self.engine.stats().error:
                self.notice = self.engine.stats().error
            self.update()
        return False

    def action(self, name):
        if name == "emergency" or self.engine.stats().active:
            self.engine.stop()
        elif name == "toggle":
            self.start_run()

    def tick(self):
        stats = self.engine.stats()
        if stats.active:
            self.trace.values = (self.trace.values + [stats.cps])[-48:]
            if self.get_visible():
                self.update()
            return True
        self.tick_id = 0
        self.update()
        return False

    def reset_stats(self, *_):
        self.engine.reset()
        self.trace.values.clear()
        self.update()

    def update(self):
        if not hasattr(self, "start_btn") or self.dead:
            return
        s = self.engine.stats()
        ready = self.portal.access if self.portal else self.bound
        self.start_btn.set_sensitive(bool(ready and not s.active and not self.validation and not getattr(self, "pref_open", False)))
        self.stop_btn.set_sensitive(s.active)
        style(self.stop_btn, "live", s.active)
        self.controls.set_sensitive(not s.active)
        self.prefs.set_sensitive(not s.active)
        self.badge.set_text("●  Active" if s.active else "●  Idle")
        style(self.badge, "running", s.active)
        seconds = int(s.elapsed)
        h, remain = divmod(seconds, 3600)
        m, sec = divmod(remain, 60)
        for w, v in zip(self.metrics, [f"{s.total:,}", f"{h:02d}:{m:02d}:{sec:02d}", f"{s.cps:.0f}"]):
            w.set_text(v)
        self.trace.queue_draw()
        hints = (self.cfg.toggle, self.cfg.emergency) if self.bound else ("—", "—")
        if self.portal:
            hints = tuple(self.portal.descriptions.get(key, "—") for key in ("toggle", "emergency"))
        for w, value in zip((self.toggle_hint, self.emergency_hint), hints):
            w.set_text(value)
        portal_hint = ""
        if self.portal:
            if self.portal.busy:
                portal_hint = "Waiting for desktop permission…"
            elif self.portal.access and len(self.portal.descriptions) < 2:
                portal_hint = "Global keys are unassigned. Use Preferences or bind clickflow --stop in desktop settings."
            elif self.portal.pointer_supported and not self.portal.access:
                portal_hint = "Allow pointer access to click in this Wayland session."
        note = self.validation or self.notice or portal_hint
        self.banner.set_text(note)
        self.banner.set_visible(bool(note))
        self.platform_button.set_visible(bool(self.portal and self.portal.pointer_supported and not self.portal.access))
        self.platform_button.set_sensitive(bool(self.portal and not self.portal.busy))
        if hasattr(self, "tray_start"):
            self.tray_start.set_sensitive(self.start_btn.get_sensitive())
            self.tray_stop.set_sensitive(s.active)

    def setup_tray(self):
        self.menu = Gtk.Menu()
        for title, callback in [("Open ClickFlow", self.present_window), ("Start", self.start_run),
                                ("Stop", self.engine.stop), ("Quit", self.quit_app)]:
            if title == "Quit":
                self.menu.append(Gtk.SeparatorMenuItem())
            item = Gtk.MenuItem(label=title)
            item.connect("activate", lambda _, cb=callback: cb())
            self.menu.append(item)
            if title == "Start":
                self.tray_start = item
            elif title == "Stop":
                self.tray_stop = item
        self.menu.show_all()
        if self.session == "Wayland":
            try:
                gi.require_version("AyatanaAppIndicator3", "0.1")
                from gi.repository import AyatanaAppIndicator3 as AI
                self.indicator = AI.Indicator.new("clickflow", "app.clickflow.ClickFlow",
                                                  AI.IndicatorCategory.APPLICATION_STATUS)
                self.indicator_icons = tempfile.TemporaryDirectory(prefix="clickflow-icons-")
                (Path(self.indicator_icons.name) / "app.clickflow.ClickFlow.svg").write_bytes(
                    resources.files(__package__).joinpath("icon.svg").read_bytes())
                self.indicator.set_icon_theme_path(self.indicator_icons.name)
                self.indicator.set_menu(self.menu)
                self.indicator.set_status(AI.IndicatorStatus.ACTIVE)
            except (ValueError, ImportError):
                pass
        else:
            self.tray = Gtk.StatusIcon.new_from_pixbuf(app_icon(24))
            self.tray.set_title("ClickFlow")
            self.tray.set_tooltip_text("ClickFlow")
            self.tray.connect("activate", lambda *_: self.present_window())
            self.tray.connect("popup-menu", lambda obj, btn, ts: self.menu.popup(
                None, None, Gtk.StatusIcon.position_menu, obj, btn, ts))
            self.tray.set_visible(True)
            self.tray.connect("notify::embedded", lambda *_: self.recover_tray())
        if self.indicator:
            self.indicator.connect("connection-changed", lambda *_: self.recover_tray())

    def tray_available(self):
        if self.indicator:
            return self.indicator.get_property("connected")
        if not self.tray or not self.tray.is_embedded():
            return False
        if self.hotkeys and self.hotkeys.io:
            # GTK can briefly retain the dead panel's embedding state.
            d = self.hotkeys.conn
            atom = d.intern_atom(f"_NET_SYSTEM_TRAY_S{d.get_default_screen()}")
            return bool(d.get_selection_owner(atom))
        return True

    def hide_to_tray(self):
        self.hide()
        if not self.tray_check_id:
            self.tray_check_id = GLib.timeout_add(1000, self.check_hidden_tray)

    def check_hidden_tray(self):
        self.recover_tray()
        if self.dead or self.get_visible():
            self.tray_check_id = 0
            return False
        return True

    def recover_tray(self):
        if not self.dead and not self.get_visible() and not self.tray_available():
            self.present_window()

    def on_window_state(self, widget, event):
        if (self.cfg.tray and self.tray_available() and event.changed_mask & Gdk.WindowState.ICONIFIED
                and event.new_window_state & Gdk.WindowState.ICONIFIED):
            self.hide_to_tray()
        return False

    def on_delete(self, *_):
        if self.cfg.tray and self.tray_available():
            self.hide_to_tray()
        else:
            self.quit_app()
        return True

    def present_window(self):
        self.show()
        self.deiconify()
        self.present()

    def quit_app(self):
        self.engine.stop()
        for top in Gtk.Window.list_toplevels():
            if isinstance(top, Gtk.Dialog):
                top.response(Gtk.ResponseType.CANCEL)
        self.get_application().quit()

    def shutdown(self):
        if self.dead:
            return
        self.dead = True
        for obj, handler in self.theme_signals:
            obj.disconnect(handler)
        self.theme_signals.clear()
        Gtk.StyleContext.remove_provider_for_screen(self.get_screen(), self.css)
        self.engine.close()
        if self.save_id:
            GLib.source_remove(self.save_id)
            self.save()
        if self.tick_id:
            GLib.source_remove(self.tick_id)
        if self.tray_check_id:
            GLib.source_remove(self.tray_check_id)
        if self.hotkeys:
            self.hotkeys.close()
        if self.portal:
            self.portal.close()
        if self.tray:
            self.tray.set_visible(False)
        if self.indicator:
            from gi.repository import AyatanaAppIndicator3 as AI
            self.indicator.set_status(AI.IndicatorStatus.PASSIVE)
        if self.indicator_icons:
            self.indicator_icons.cleanup()

    def preferences(self):
        if self.engine.stats().active or getattr(self, "pref_open", False):
            return
        self.pref_open = True
        self.update()
        dialog = Gtk.Dialog(title="Preferences", transient_for=self, modal=True, use_header_bar=True)
        style(dialog, "cf")
        dialog.set_default_size(455, -1)
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("Apply", Gtk.ResponseType.OK)
        content = pad(box(True, 13), 18)
        add(dialog.get_content_area(), content)
        draft = replace(self.cfg)
        add(content, label("Global shortcuts", "heading"))
        error_label = wrap_label("error")
        if self.hotkeys:
            for key, description in [("toggle", "Start / stop"), ("emergency", "Emergency stop")]:
                row = add(content, box(gap=12))
                add(row, label(description, "label"), True)
                edit = Gtk.Button(label=getattr(draft, key))
                edit.set_tooltip_text("Record a new shortcut")
                def record(widget, prop=key):
                    result = self.record(dialog)
                    if result:
                        setattr(draft, prop, result)
                        widget.set_label(result)
                edit.connect("clicked", record)
                add(row, edit)
        elif self.portal and self.portal.shortcuts_version:
            configure = button("Configure desktop shortcuts", "input-keyboard-symbolic")
            configure.connect("clicked", lambda *_: self.portal.enable_keys(draft))
            add(content, configure)
            info = wrap_label("sub")
            info.set_text("Choose both shortcuts in the desktop permission dialog.")
            add(content, info)
        else:
            info = wrap_label("sub")
            info.set_text("Global shortcuts are unavailable here. In desktop keyboard settings, bind clickflow --toggle and clickflow --stop.")
            add(content, info)
        add(content, rule())
        add(content, label("Appearance", "heading"))
        theme = Gtk.ComboBoxText()
        for name in ("System", "Light", "Dark"):
            theme.append(name, name if name != "System" else "Follow system theme")
        theme.set_active_id(draft.theme)
        theme.connect("changed", lambda w: self.apply_theme(w.get_active_id()))
        add(content, theme)
        add(content, rule())
        row = add(content, box(gap=12))
        add(row, label("Minimize and close to tray", "label"), True)
        switch = Gtk.Switch()
        switch.set_active(draft.tray)
        switch.set_valign(Gtk.Align.CENTER)
        add(row, switch)
        note = wrap_label("sub")
        note.set_text("When a tray is available, keep ClickFlow running in the panel. Choose Quit from its menu to exit.")
        add(content, note)
        add(content, error_label)
        dialog.show_all()
        error_label.hide()
        while dialog.run() == Gtk.ResponseType.OK:
            draft.theme, draft.tray = theme.get_active_id(), switch.get_active()
            try:
                draft.validate()
                if self.hotkeys:
                    self.hotkeys.bind(draft.toggle, draft.emergency)
                    self.bound = self.hotkeys.conn.has_extension("XTEST")
                self.cfg = draft
                self.save_later()
                if self.bound:
                    self.notice = ""
                break
            except (ValueError, OSError) as exc:
                error_label.set_text(str(exc))
                error_label.show()
        dialog.destroy()
        self.pref_open = False
        self.apply_theme()
        self.update()

    def record(self, parent):
        capture = Gtk.Dialog(title="Record shortcut", transient_for=parent, modal=True, use_header_bar=True)
        style(capture, "cf")
        capture.add_button("Cancel", Gtk.ResponseType.CANCEL)
        help_text = pad(label("Press and release a key or combination.", "label"), 22)
        add(capture.get_content_area(), help_text)
        captured = {}
        def key_down(_, event):
            combo = record_shortcut(event)
            if combo and not captured:
                captured.update(value=combo, code=event.hardware_keycode)
                help_text.set_text(combo)
            return True
        def key_up(_, event):
            if captured.get("code") == event.hardware_keycode:
                capture.response(Gtk.ResponseType.OK)
            return True
        capture.connect("key-press-event", key_down)
        capture.connect("key-release-event", key_up)
        seat = self.get_display().get_default_seat()
        grabbed = False
        def take_keyboard(widget, event):
            nonlocal grabbed
            result = seat.grab(widget.get_window(), Gdk.SeatCapabilities.KEYBOARD, False)
            grabbed = result == Gdk.GrabStatus.SUCCESS
            if not grabbed:
                help_text.set_text("Keyboard capture is busy. Cancel and try again.")
            return False
        capture.connect("map-event", take_keyboard)
        self.hotkeys.pause_grabs()
        capture.show_all()
        try:
            if capture.run() == Gtk.ResponseType.OK:
                return captured["value"]
        finally:
            if grabbed:
                seat.ungrab()
            capture.destroy()
            try:
                self.hotkeys.bind(self.cfg.toggle, self.cfg.emergency)
                self.bound = self.hotkeys.conn.has_extension("XTEST")
            except ValueError as exc:
                self.backend_failed(str(exc))
