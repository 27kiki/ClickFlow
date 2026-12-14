import tempfile
from pathlib import Path
from importlib import resources
from dataclasses import replace

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk

from .core import Engine, Store, click_count, cps_text, from_cps, from_parts, interval_parts
from .design import CSS, MouseGlyph, Trace, add, app_icon, box, button, icon, label, pad, rule, style
from .portal import Portals
from .forms import (
    Parameters,
    TimeField,
    choices,
    field as form_field,
    row as form_row,
    tool,
    hint,
    card,
    read_points,
    format_points,
)
from .model import Action, KINDS, positions
from .themes import Theme, THEMES, PALETTES
from .library import Library
from .recorder import Recorder
from .storage import read, unpack
from .preferences import Preferences
from .routines import Routines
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


class Window(Gtk.ApplicationWindow, Preferences, Routines):
    def __init__(self, app):
        super().__init__(application=app, title="ClickFlow 2.0")
        self.store = Store()
        self.cfg, warning = self.store.load()
        self.engine = Engine()
        self.recorder = Recorder()
        self.libpath = self.store.path.with_name("library.json")
        self.history_path = self.store.path.with_name("history.json")
        self.library_blocked = self.held_run = self.pending_finish = False
        self.history = []
        self.section = "Autoclicker"
        self.key_error = ""
        self.before = (0, 0, 0)
        try:
            self.library = Library.load(self.libpath, self.cfg)
        except (ValueError, TypeError, OSError) as exc:
            self.library = Library()
            self.library_blocked = True
            warning += f" Library unavailable. Restore a backup. {exc}"
        try:
            if self.history_path.exists():
                items = unpack(read(self.history_path, 1024 * 1024), "history").get("runs")
                if not isinstance(items, list) or not all(isinstance(v, str) for v in items):
                    raise ValueError("Invalid history.")
                self.history = items[:100]
        except (ValueError, OSError) as exc:
            warning += f" Could not load history. {exc}"
        self.hotkeys = self.portal = self.tray = self.indicator = None
        self.bound = self.dead = self.editing = False
        self.validation = self.notice = ""
        self.save_id = self.tick_id = self.tray_check_id = 0
        self.indicator_icons = None
        self.initializing = True
        self.session = session_type(Gdk.Display.get_default())
        self.set_default_size(875, 720)
        self.set_size_request(390, 380)
        self.set_icon(app_icon(64))
        style(self, "cf")
        self.css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(
            self.get_screen(), self.css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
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
        self.navigate("Autoclicker")
        self.apply_layout()
        self.connect("key-press-event", self.key_press)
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
        system_dark = (
            "dark" in (gtk.props.gtk_theme_name or "").lower() or gtk.props.gtk_application_prefer_dark_theme
        )
        if self.desktop and "color-scheme" in self.desktop.props.settings_schema.list_keys():
            preference = self.desktop.get_string("color-scheme")
            if preference in ("prefer-dark", "prefer-light"):
                system_dark = preference == "prefer-dark"
        if name == "System":
            name = "Dark" if system_dark else "Light"
        self.paint(Theme.parse(self.cfg.custom) if name == "Custom" else PALETTES[name])

    def paint(self, theme):
        self.dark = theme.dark
        self.current_theme = theme
        self.css.load_from_data(CSS.format(**theme.colors()).encode())

    def apply_layout(self):
        self.set_keep_above(self.cfg.above and self.session == "X11")
        compact = self.cfg.compact
        expanded = self.section in ("Autoclicker", "Keyboard", "Statistics") and not compact
        self.metrics_area.set_visible(expanded)
        self.monitor_rule.set_visible(expanded)
        for text in self.rail_text:
            text.set_visible(not compact)
        if compact:
            self.resize(590, 590)
        elif self.get_size().width < 700:
            self.resize(875, 720)

    def key_press(self, widget, event):
        if event.keyval == Gdk.KEY_Escape and self.engine.stats().active:
            self.action("emergency")
            return True
        if not self.recorder.active and event.state & Gdk.ModifierType.CONTROL_MASK:
            n = event.keyval - Gdk.KEY_1
            if 0 <= n < len(self.navigation):
                self.navigate(list(self.navigation)[n])
                return True
        return False

    def ensure_page(self, name):
        builder = self.builders.pop(name, None)
        if builder:
            page = self.pages[name]
            builder(page)
            page.show_all()

    def navigate(self, name):
        if self.recorder.active and name != "Recorder":
            self.pause_recording()
            self.message("Stop or discard the paused recording to switch sections.")
            return
        self.ensure_page(name)
        self.section = name
        self.stack.set_visible_child_name(name)
        show_metrics = name in ("Autoclicker", "Keyboard", "Statistics") and not self.cfg.compact
        self.metrics_area.set_visible(show_metrics)
        self.monitor_rule.set_visible(show_metrics)
        for page, b in self.navigation.items():
            style(b, "selected", page == name)
        self.title_text.set_text(name)
        self.update()

    def build_rail(self, layout):
        rail = add(layout, style(box(True), "rail"))
        menu = add(rail, pad(box(True, 5), 10, 18), True)
        self.navigation, self.rail_text = {}, []
        for name, glyph in [
            ("Autoclicker", "input-mouse-symbolic"),
            ("Keyboard", "input-keyboard-symbolic"),
            ("Routines", "view-list-symbolic"),
            ("Recorder", "media-record-symbolic"),
            ("Statistics", "utilities-system-monitor-symbolic"),
            ("Settings", "preferences-system-symbolic"),
        ]:
            if name in ("Autoclicker", "Recorder"):
                self.rail_text.append(
                    add(menu, pad(label("AUTOMATE" if name == "Autoclicker" else "TOOLS", "sub"), 10, 7))
                )
            b = add(menu, button(name, glyph))
            self.navigation[name] = b
            b.get_child().set_halign(Gtk.Align.START)
            b.get_child().set_spacing(12)
            self.rail_text.append(b.get_child().get_children()[-1])
            b.set_tooltip_text(f"{name}   Ctrl+{len(self.navigation)}")
            b.connect("clicked", lambda _, n=name: self.navigate(n))
        add(menu, box(), True)
        self.rail_text.append(add(menu, pad(label("Version 2.0.0", "sub"), 10, 5)))
        self.pages = {}
        self.stack = Gtk.Stack(
            homogeneous=False, transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=145
        )
        for name in self.navigation:
            sc = Gtk.ScrolledWindow()
            sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
            page = pad(box(True, 13), 20, 10)
            sc.add(page)
            self.stack.add_named(sc, name)
            self.pages[name] = page

    def build(self):
        header = Gtk.HeaderBar(show_close_button=True)
        identity = box(gap=8)
        add(identity, Gtk.Image.new_from_pixbuf(app_icon(28)))
        add(identity, label("ClickFlow 2.0", "brand"))
        header.pack_start(identity)
        self.prefs = style(Gtk.Button(), "flat")
        self.prefs.add(icon("preferences-system-symbolic", 18))
        self.prefs.set_tooltip_text("Preferences")
        self.prefs.get_accessible().set_name("Preferences")
        self.prefs.connect("clicked", lambda *_: self.preferences())
        header.pack_end(self.prefs)
        self.set_titlebar(header)

        layout = box()
        self.add(layout)
        self.build_rail(layout)
        shell = add(layout, box(True), True)
        self.hero = style(box(True), "hero")
        add(shell, pad(self.hero, 20, 10))
        monitor = pad(box(True, 8), 17, 11)
        add(self.hero, monitor)
        top = add(monitor, box(gap=10))
        self.title_text = add(top, label("Autoclicker", "title"))
        self.badge = add(top, label("●  Idle", "badge"))
        self.reset = button("Reset", "edit-clear-symbolic")
        self.reset.set_tooltip_text("Reset total clicks, elapsed time and measured rate")
        self.reset.connect("clicked", self.reset_stats)
        top.pack_end(self.reset, False, False, 0)
        self.monitor_rule = add(monitor, rule())
        self.metrics_area = metrics = box(gap=12)
        metrics.set_homogeneous(True)
        add(monitor, metrics)
        self.metrics = []
        for name in ["Total clicks", "Elapsed time", "Measured CPS"]:
            col = add(metrics, box(True, 1), True)
            add(col, label(name, "caption"))
            row = add(col, box(gap=8))
            self.metrics.append(add(row, label("0", "metric")))
            if name == "Measured CPS":
                self.trace = style(Trace(), "trace")
                add(row, self.trace, True)

        add(shell, self.stack, True)
        body = self.pages["Autoclicker"]
        panel = style(box(True), "panel")
        add(body, panel)
        self.controls = pad(box(True, 11), 18, 14)
        add(panel, self.controls)
        add(self.controls, label("Click settings", "heading"))
        add(self.controls, label("Mouse button", "label"))
        picks = add(self.controls, box(gap=7))
        picks.set_homogeneous(True)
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
            self.buttons[name] = add(picks, pick, True)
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
            field = entry(name, 3, 19)
            field.connect("changed", self.input_changed)
            add(area, field)
            add(area, label(name, "sub"))
            self.parts.append(field)
        self.timing_stack.add_named(fields, "Interval")
        cps_area = box(True, 3)
        self.rate = entry("Clicks per second", 14, 48, False)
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
        for item in ("Until stopped", "Click count", "Timed"):
            self.repeat.append_text(item)
        self.repeat.get_accessible().set_name("Repeat mode")
        self.repeat.connect("changed", self.repeat_changed)
        self.limit = entry("Number of clicks", 7, 19)
        self.limit.connect("changed", self.input_changed)
        repeat.pack_end(self.limit, False, False, 0)
        repeat.pack_end(self.repeat, False, False, 0)
        self.duration = form_row(
            self.controls, "Run for", TimeField("Run for", self.cfg.duration, self.input_changed)
        )
        self.more = add(self.controls, Gtk.Expander(label="Hold, delay and positions"))
        extras = pad(box(True, 9), 4, 8)
        self.more.add(extras)
        self.hold = form_row(extras, "Hold per click", TimeField("Hold", self.cfg.hold, self.input_changed))
        self.delay = form_row(
            extras, "Starting delay", TimeField("Starting delay", self.cfg.delay, self.input_changed)
        )
        self.trigger = form_row(extras, "Shortcut mode", choices("Shortcut mode", ["Toggle", "Hold to run"]))
        self.trigger.connect("changed", self.input_changed)
        self.positioned = form_row(extras, "Click saved positions", Gtk.Switch())
        self.positioned.connect("notify::active", self.input_changed)
        self.points = form_row(extras, "Sequence", form_field("x,y; x,y", width=24))
        self.points.connect("changed", self.input_changed)
        if self.session == "X11":
            self.pick_button = tool(
                extras, "Add cursor position in 3 seconds", self.pick_position, "list-add-symbolic"
            )
        add(
            extras,
            hint("Cycle through x,y pairs such as 120,80; 240,90. Switch off to follow the live cursor."),
        )
        if self.session != "X11":
            add(extras, hint("Saved coordinates and absolute travel require X11."))
        self.pending_tree = self.pick_id = 0
        self.builders = {
            "Keyboard": self.keyboard_page,
            "Routines": self.routines_page,
            "Recorder": self.recorder_page,
            "Settings": self.settings_page,
        }
        self.stats_page(self.pages["Statistics"])
        self.banner = add(shell, pad(wrap_label("error"), 20, 5))
        self.platform_button = button("Request pointer and keyboard access")
        self.platform_button.connect(
            "clicked", lambda *_: self.portal and self.portal.enable_pointer(keyboard=True)
        )
        add(shell, self.platform_button)
        self.run_info = add(shell, pad(hint("", "label"), 20, 5))
        self.progress_bar = add(shell, pad(Gtk.ProgressBar(), 20, 3))
        self.progress_bar.get_accessible().set_name("Estimated run progress")

        self.footer = footer = style(box(True), "footer")
        add(shell, footer)
        actions = pad(box(True, 9), 20, 12)
        add(footer, actions)
        row = add(actions, box(gap=9))
        row.set_homogeneous(True)
        self.start_btn = style(
            style(button("Start", "media-playback-start-symbolic"), "start"), "footerbutton"
        )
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

    def pick_position(self):
        if self.pick_id:
            return
        self.pick_button.set_sensitive(False)
        self.message("Move the pointer to your target. Its position will be saved in three seconds.")

        def capture():
            self.pick_id = 0
            self.pick_button.set_sensitive(True)
            if self.dead or self.recorder.active or self.section != "Autoclicker":
                self.message("Position selection cancelled.")
                return False
            try:
                with XPointer() as pointer:
                    x, y = pointer.position()
                values = read_points(self.points.get_text()) + [[x, y]]
                self.points.set_text(format_points(values))
                self.positioned.set_active(True)
                self.message(f"Saved position {x}, {y}.")
            except Exception as exc:
                self.message(str(exc))
            return False

        self.pick_id = GLib.timeout_add(3000, capture)
        self.update()

    def keyboard_page(self, page):
        keys = card(page, "Keyboard automation")
        self.key_mode = form_row(keys, "Action", choices("Keyboard action", ["Key or chord", "Type text"]))
        self.key_area = add(keys, box(True))
        self.key_mode.connect("changed", self.key_mode_changed)
        self.load_keyboard()
        add(
            keys,
            hint(
                "Choose a starting delay to focus the target. Global shortcuts work while ClickFlow is in the background."
            ),
        )

    def load_keyboard(self):
        self.loading_keys = True
        action = Action.parse(self.cfg.keyboard)
        self.key_mode.set_active(int(action.kind == "text"))
        self.make_keyboard(action)
        self.loading_keys = False

    def make_keyboard(self, action):
        for widget in self.key_area.get_children():
            widget.destroy()
        self.keyboard_form = add(self.key_area, Parameters(action, changed=self.key_changed))
        self.keyboard_form.show_all()
        self.key_changed()

    def key_mode_changed(self, *_):
        if not getattr(self, "loading_keys", False):
            self.make_keyboard(
                Action("text", delay=1500)
                if self.key_mode.get_active()
                else Action("key", count=0, delay=1500)
            )

    def key_changed(self):
        try:
            a = self.keyboard_form.read()
            self.key_error = ""
            # Quick text lives only in memory unless explicitly saved as a profile.
            if a.kind == "key" and not self.initializing:
                self.cfg.keyboard = a.data()
                self.save_later()
        except ValueError as exc:
            self.key_error = str(exc)
        self.update()

    def load_controls(self):
        self.editing = True
        for field, val in zip(self.parts, interval_parts(self.cfg.interval)):
            field.set_text(str(val))
        self.rate.set_text(cps_text(self.cfg.interval))
        self.limit.set_text(str(self.cfg.limit))
        self.repeat.set_active(2 if self.cfg.duration else int(self.cfg.limited))
        for w in ("hold", "duration", "delay"):
            getattr(self, w).set(getattr(self.cfg, w))
        self.trigger.set_active(int(self.cfg.hold_mode))
        self.positioned.set_active(self.cfg.positioned)
        self.points.set_text(format_points(self.cfg.points))
        self.more.set_expanded(
            bool(self.cfg.hold or self.cfg.delay or self.cfg.positioned or self.cfg.hold_mode)
        )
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
        self.editing = True
        for key, w in self.modes.items():
            w.set_active(key == name)
            style(w, "selected", key == name)
        self.timing_stack.set_visible_child_name(name)
        self.editing = False
        self.input_changed()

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
        timed = self.repeat.get_active() == 2
        self.duration.get_parent().set_visible(timed)
        try:
            self.cfg.hold_mode = self.trigger.get_active() == 1
            self.cfg.hold = self.hold.get()
            self.cfg.delay = self.delay.get()
            self.cfg.duration = self.duration.get() if timed else 0
            if timed and not self.cfg.duration:
                raise ValueError("Enter a positive run time.")
            self.cfg.positioned = self.positioned.get_active()
            self.points.set_sensitive(self.cfg.positioned)
            if self.cfg.positioned:
                points = positions(read_points(self.points.get_text()))
                if not points:
                    raise ValueError("Add at least one x,y pair.")
                self.cfg.points = points
            self.cfg.mouse().check()
        except ValueError as exc:
            self.validation = self.validation or str(exc)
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
                self.portal = Portals(
                    self.action, self.portal_update, self.engine.stop, self.trigger_released
                )
            except GLib.Error as exc:
                self.message(exc.message)
            return
        if self.session != "X11":
            self.message("Open ClickFlow in an X11 or Wayland desktop session.")
            return
        try:
            self.hotkeys = XHotkeys(self.action, self.backend_failed, self.trigger_released)
            if not self.hotkeys.conn.has_extension("XTEST"):
                raise RuntimeError("This X server does not provide XTEST.")
            self.bind_keys(self.cfg, self.library)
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
        self.guard(self.start_section)

    def start_section(self):
        if self.section == "Keyboard":
            steps = [self.keyboard_form.read()]
        elif self.section == "Routines":
            self.sync_tree()
            steps = self.editor.steps
        elif self.section == "Autoclicker":
            steps = [self.cfg.mouse()]
        else:
            return
        self.launch_steps(steps)

    def launch_steps(self, steps, standalone=False):
        if (
            self.dead
            or self.pick_id
            or self.recorder.active
            or self.pending_finish
            or not (self.portal.access if self.portal else self.bound)
        ):
            raise ValueError("Stop recording or check desktop input access first.")
        self.notice = ""
        backend = self.portal.open_pointer if self.portal else XPointer
        s = self.engine.stats()
        self.before = (s.total, s.keys, s.inputs)
        if self.hotkeys:
            self.hotkeys.reserve_stop(steps, self.library.actions, standalone)
        try:
            started = self.engine.play(
                steps,
                self.library.actions,
                backend,
                lambda: GLib.idle_add(self.finished),
                standalone=standalone,
            )
        except Exception:
            if self.hotkeys:
                self.hotkeys.restore_stop()
            raise
        if started:
            self.pending_finish = True
            if self.cfg.sound:
                self.get_display().beep()
            self.update()
            if not self.tick_id:
                self.tick_id = GLib.timeout_add(250, self.tick)

    def finished(self):
        self.pending_finish = self.held_run = False
        if not self.dead:
            s = self.engine.stats()
            if self.hotkeys and self.hotkeys.io:
                try:
                    self.hotkeys.restore_stop()
                except (ValueError, OSError) as exc:
                    self.backend_failed(str(exc))
            self.guard(lambda: self.log_run(s))
            if s.error:
                self.notice = s.error
            elif s.late:
                self.notice = f"{s.late:,} intervals exceeded the timing tolerance. Try a slower rate."
            if self.cfg.sound:
                self.get_display().beep()
            self.update()
        return False

    def trigger_released(self):
        if self.held_run:
            self.engine.stop()
            self.held_run = False

    def action(self, name):
        if name == "emergency" or self.engine.stats().active:
            self.engine.stop()
            if self.recorder.active:
                self.record_action("Stop")
        elif (
            self.recorder.active
            or getattr(self, "pref_open", False)
            or any(
                w.get_visible() and w.get_modal()
                for w in Gtk.Window.list_toplevels()
                if isinstance(w, Gtk.Dialog)
            )
        ):
            return
        elif name == "toggle":
            self.start_run()
            self.held_run = self.cfg.hold_mode and self.section == "Autoclicker" and self.pending_finish
        elif name.startswith("run:") and name in self.library.shortcuts:
            if self.portal and self.portal.requested.get(name) != self.library.shortcuts[name]:
                self.message("Reconfigure desktop shortcuts in Preferences.")
                return
            self.guard(lambda: self.launch_steps(self.library.routines[name[4:]].steps))

    def tick(self):
        stats = self.engine.stats()
        if stats.active:
            self.trace.values = (self.trace.values + [stats.cps])[-48:]
            self.graph.values = (self.graph.values + [stats.cps + stats.kps])[-48:]
            if self.get_visible():
                self.update()
            return True
        self.tick_id = 0
        self.update()
        return False

    def reset_stats(self, *_):
        self.engine.reset()
        self.trace.values.clear()
        self.graph.values.clear()
        self.before = (0, 0, 0)
        self.update()

    def update(self):
        if not hasattr(self, "start_btn") or self.dead:
            return
        s = self.engine.stats()
        ready = self.portal.access if self.portal else self.bound
        recording = self.recorder.active
        issue = (
            self.validation
            if self.section == "Autoclicker"
            else self.key_error if self.section == "Keyboard" else ""
        )
        playable = self.section in ("Autoclicker", "Keyboard", "Routines")
        self.start_btn.set_sensitive(
            bool(
                ready
                and playable
                and not self.pick_id
                and not self.pending_finish
                and not recording
                and not issue
                and not getattr(self, "pref_open", False)
            )
        )
        self.stop_btn.set_sensitive(s.active or recording)
        self.footer.set_visible(playable or s.active or recording)
        style(self.stop_btn, "live", s.active or recording)
        if getattr(self, "_running", None) != s.active:
            self._running = s.active
            for name, page in self.pages.items():
                if name != "Statistics":
                    page.set_sensitive(not s.active)
        self.prefs.set_sensitive(not s.active and not recording)
        state = (
            ("Paused" if self.recorder.paused else "Recording")
            if recording
            else (
                "Running"
                if s.active
                else "Error" if issue or (s.error and self.notice == s.error) else "Idle"
            )
        )
        self.badge.set_text("●  " + state)
        style(self.badge, "running", s.active)
        style(self.badge, "recording", recording)
        left = "∞" if s.remaining is None else f"{s.remaining:,.1f} s left"
        progress = (
            f"{KINDS.get(s.current,s.current)}    Step {s.step}/{s.steps}    "
            f"Iteration {s.iteration:,}    {s.runtime:.1f} s    {left}"
        )
        self.run_info.set_text(progress)
        self.run_info.set_visible(s.active)
        self.progress_bar.set_visible(s.active and s.remaining is not None)
        if s.active and s.remaining is not None:
            self.progress_bar.set_fraction(min(1, s.runtime / max(0.001, s.runtime + s.remaining)))
        self.detail.set_text(
            f"{s.kps} keys/s    {s.keys:,} presses    {s.inputs:,} events    "
            f"Mean interval {s.mean:.2f} ms    Mean error {s.jitter:.2f} ms"
        )
        self.graph.queue_draw()
        if self.section == "Settings":
            tray = "Tray connected" if self.tray_available() else "Tray unavailable"
            platform = "X11 with XTEST" if self.bound else "Check X11 bindings"
            if self.portal:
                platform = "Wayland portal. Absolute paths unavailable. Configure shortcuts after changing a routine."
            elif self.session != "X11":
                platform = "Desktop input unavailable"
            self.capabilities.set_text(platform + "    " + tray)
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
            elif self.portal.access and not {"toggle", "emergency"}.issubset(self.portal.descriptions):
                portal_hint = "Global keys are unassigned. Use Preferences or bind clickflow --stop in desktop settings."
            elif self.portal.pointer_supported and not self.portal.access:
                portal_hint = "Allow pointer access to click in this Wayland session."
        note = issue or self.notice or portal_hint
        self.banner.set_text(note)
        self.banner.set_visible(bool(note))
        self.platform_button.set_visible(
            bool(self.portal and self.portal.available and not self.portal.access)
        )
        self.platform_button.set_sensitive(bool(self.portal and not self.portal.busy))
        if hasattr(self, "tray_start"):
            self.tray_start.set_sensitive(self.start_btn.get_sensitive())
            self.tray_stop.set_sensitive(s.active or recording)

    def setup_tray(self):
        self.menu = Gtk.Menu()
        for title, callback in [
            ("Open ClickFlow 2.0", self.present_window),
            ("Start", self.start_run),
            ("Stop", lambda: self.action("emergency")),
            ("Quit", self.quit_app),
        ]:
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

                self.indicator = AI.Indicator.new(
                    "clickflow", "app.clickflow.ClickFlow", AI.IndicatorCategory.APPLICATION_STATUS
                )
                self.indicator_icons = tempfile.TemporaryDirectory(prefix="clickflow-icons-")
                (Path(self.indicator_icons.name) / "app.clickflow.ClickFlow.svg").write_bytes(
                    resources.files(__package__).joinpath("icon.svg").read_bytes()
                )
                self.indicator.set_icon_theme_path(self.indicator_icons.name)
                self.indicator.set_menu(self.menu)
                self.indicator.set_status(AI.IndicatorStatus.ACTIVE)
            except (ValueError, ImportError):
                pass
        else:
            self.tray = Gtk.StatusIcon.new_from_pixbuf(app_icon(24))
            self.tray.set_title("ClickFlow 2.0")
            self.tray.set_tooltip_text("ClickFlow 2.0")
            self.tray.connect("activate", lambda *_: self.present_window())
            self.tray.connect(
                "popup-menu",
                lambda obj, btn, ts: self.menu.popup(None, None, Gtk.StatusIcon.position_menu, obj, btn, ts),
            )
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
        if (
            self.cfg.tray
            and self.tray_available()
            and event.changed_mask & Gdk.WindowState.ICONIFIED
            and event.new_window_state & Gdk.WindowState.ICONIFIED
        ):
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
        self.recorder.discard()
        if self.pending_tree:
            GLib.source_remove(self.pending_tree)
        if self.pick_id:
            GLib.source_remove(self.pick_id)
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
        if self.engine.stats().active or self.recorder.active or getattr(self, "pref_open", False):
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
            configure.connect("clicked", lambda *_: self.portal.enable_keys(draft, self.library.shortcuts))
            add(content, configure)
            info = wrap_label("sub")
            info.set_text("Choose both shortcuts in the desktop permission dialog.")
            add(content, info)
        else:
            info = wrap_label("sub")
            info.set_text(
                "Global shortcuts are unavailable here. In desktop keyboard settings, bind clickflow --toggle and clickflow --stop."
            )
            add(content, info)
        add(content, rule())
        add(content, label("Appearance", "heading"))
        theme = Gtk.ComboBoxText()
        for name in THEMES:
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
        note.set_text(
            "When a tray is available, keep ClickFlow running in the panel. Choose Quit from its menu to exit."
        )
        add(content, note)
        add(content, error_label)
        dialog.show_all()
        error_label.hide()
        while dialog.run() == Gtk.ResponseType.OK:
            draft.theme, draft.tray = theme.get_active_id(), switch.get_active()
            try:
                draft.validate()
                if self.hotkeys:
                    self.bind_keys(draft, self.library)
                    self.bound = self.hotkeys.conn.has_extension("XTEST")
                self.cfg = draft
                if hasattr(self, "theme_choice"):
                    self.theme_choice.set_active_id(draft.theme)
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
                self.bind_keys(self.cfg, self.library)
                self.bound = self.hotkeys.conn.has_extension("XTEST")
            except ValueError as exc:
                self.backend_failed(str(exc))
