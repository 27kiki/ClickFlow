"""Accessible native parameter controls shared by quick jobs and the editor."""

from copy import deepcopy
from gi.repository import Gtk
from .design import add, box, button, label, pad, style
from .model import BUTTONS, KINDS, PARAMS, PATHS, UNITS, milliseconds


def hint(text, cls="sub"):
    w = label(text, cls)
    w.set_line_wrap(True)
    w.set_max_width_chars(62)
    return w


def field(title, text="", width=14):
    w = Gtk.Entry()
    w.set_width_chars(width)
    w.set_text(str(text))
    w.get_accessible().set_name(title)
    w.set_placeholder_text(title)
    return w


def choices(title, values, active=None):
    w = Gtk.ComboBoxText()
    for item in values:
        w.append(item, item)
    w.set_active(0)
    if active is not None:
        w.set_active_id(active)
    w.get_accessible().set_name(title)
    return w


def row(parent, title, widget):
    line = add(parent, box(gap=10))
    caption = add(line, label(title, "label"), True)
    caption.set_mnemonic_widget(widget)
    add(line, widget)
    return widget


def tool(parent, title, fn, glyph=None, expand=False):
    b = button(title, glyph)
    b.connect("clicked", lambda *_: fn())
    return add(parent, b, expand)


def card(parent, title):
    panel = add(parent, style(box(True), "panel"))
    body = add(panel, pad(box(True, 11), 18, 16))
    add(body, label(title, "heading"))
    return body


class TimeField(Gtk.Box):
    def __init__(self, title, value, changed=None):
        super().__init__(spacing=5)
        self.value = add(self, field(title, width=9), True)
        self.unit = add(self, choices(title + " unit", UNITS))
        self.set(value)
        if changed:
            for w in (self.value, self.unit):
                w.connect("changed", lambda *_: changed())

    def set(self, value):
        unit = next((k for k in reversed(UNITS) if value and value % UNITS[k] == 0), "ms")
        self.value.set_text(str(value // UNITS[unit]))
        self.unit.set_active_id(unit)

    def get(self):
        return milliseconds(self.value.get_text(), self.unit.get_active_id())


def format_points(points):
    return "; ".join(f"{x},{y}" for x, y in points)


def read_points(text):
    if not text.strip():
        return []
    try:
        pairs = [list(map(int, p.split(","))) for p in text.split(";")]
        if not all(len(pair) == 2 for pair in pairs):
            raise ValueError()
        return pairs
    except ValueError:
        raise ValueError("Use x,y pairs separated by semicolons.") from None


class Parameters(Gtk.Box):
    def __init__(self, action, library=(), changed=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.action = deepcopy(action)
        self.inputs = {}
        kind = action.kind
        params = PARAMS[kind]
        if "key" in params:
            self.inputs["key"] = row(self, "Key name", field("Key", action.key, 20))
            add(self, hint("Use a key name such as space, Return, F5 or Ctrl+Shift+a."))
        if "text" in params:
            self.text = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR)
            self.text.get_buffer().set_text(action.text)
            self.text.get_accessible().set_name("Text to type")
            sc = add(self, Gtk.ScrolledWindow())
            sc.set_size_request(-1, 85)
            sc.add(self.text)
            add(self, hint("Text is stored locally when you save a routine or profile. Avoid secrets."))
        if "button" in params:
            self.inputs["button"] = row(self, "Button", choices("Button", BUTTONS, action.button))
        if "target" in params:
            self.inputs["target"] = row(self, "Routine", choices("Routine", sorted(library), action.target))
        if "x" in params:
            for name in ("x", "y"):
                self.inputs[name] = row(self, name.upper(), field(name, getattr(action, name)))
            self.inputs["path"] = row(self, "Path", choices("Path", PATHS, action.path))
            add(
                self,
                hint("Set travel time to zero for instant movement. Drag starts at the current pointer."),
            )
        if "points" in params:
            self.inputs["points"] = row(
                self, "Positions", field("x,y pairs", format_points(action.points), 23)
            )
            add(self, hint("Leave blank for the live cursor. Example 120,80; 240,90"))
        if "steps" in params:
            self.inputs["steps"] = row(self, "Steps (+ down or right)", field("Steps", action.steps))
            self.inputs["horizontal"] = row(self, "Horizontal", Gtk.Switch(active=action.horizontal))
        for key, title in [
            ("interval", "Character interval" if kind == "text" else "Interval"),
            ("hold", "Hold"),
            ("delay", "Start delay"),
        ]:
            if key in params or key == "delay":
                self.inputs[key] = row(self, title, TimeField(title, getattr(action, key)))
        if "count" in params:
            modes = ["Count", "Until stopped"]
            if "duration" in params:
                modes.append("Timed")
            mode = "Timed" if action.duration else "Count" if action.count else "Until stopped"
            self.mode = row(self, "Repeat", choices("Repeat", modes, mode))
            self.inputs["count"] = row(self, "Repetitions", field("Repetitions", action.count or 1))
            self.mode.connect("changed", self.repetition)
        if "duration" in params:
            title = "Travel time" if kind in ("move", "drag") else "Duration"
            self.inputs["duration"] = row(self, title, TimeField(title, action.duration))
        if "count" in params:
            self.repetition()
        if changed:
            for w in self.inputs.values():
                if isinstance(w, TimeField):
                    w.value.connect("changed", lambda *_: changed())
                    w.unit.connect("changed", lambda *_: changed())
                elif isinstance(w, (Gtk.Entry, Gtk.ComboBoxText)):
                    w.connect("changed", lambda *_: changed())
            if hasattr(self, "mode"):
                self.mode.connect("changed", lambda *_: changed())
            if hasattr(self, "text"):
                self.text.get_buffer().connect("changed", lambda *_: changed())

    def repetition(self, *_):
        for key, mode in [("count", "Count"), ("duration", "Timed")]:
            if key in self.inputs:
                parent = self.inputs[key].get_parent()
                parent.set_no_show_all(True)
                parent.set_visible(self.mode.get_active_id() == mode)
                for widget in parent.get_children():
                    widget.show_all()

    def read(self):
        a = deepcopy(self.action)
        if hasattr(self, "text"):
            buf = self.text.get_buffer()
            a.text = buf.get_text(*buf.get_bounds(), True)
        for key, w in self.inputs.items():
            if key in ("count", "duration") and hasattr(self, "mode") and not w.get_parent().get_visible():
                value = 0
            elif isinstance(w, TimeField):
                value = w.get()
                if key == "duration" and hasattr(self, "mode") and not value:
                    raise ValueError("Choose a positive duration.")
            elif isinstance(w, Gtk.ComboBoxText):
                value = w.get_active_id() or ""
            elif isinstance(w, Gtk.Switch):
                value = w.get_active()
            elif key == "points":
                value = read_points(w.get_text())
            elif key in ("steps", "x", "y", "count"):
                try:
                    value = int(w.get_text())
                except ValueError:
                    raise ValueError(f"Enter a whole number for {key}.") from None
                if key == "count" and value < 1:
                    raise ValueError("Enter a positive count or choose Until stopped.")
            else:
                value = w.get_text()
            setattr(a, key, value)
        a.check()
        return a


def edit_action(window, action):
    dialog = Gtk.Dialog(title=KINDS[action.kind], transient_for=window, modal=True, use_header_bar=True)
    style(dialog, "cf")
    dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
    dialog.add_button("Apply", Gtk.ResponseType.OK)
    dialog.set_default_size(485, 490)
    sc = add(dialog.get_content_area(), Gtk.ScrolledWindow(), True)
    form = Parameters(action, window.library.routines)
    sc.add(pad(form, 18))
    error = add(dialog.get_content_area(), pad(hint("", "error"), 12, 4))
    dialog.show_all()
    try:
        while dialog.run() == Gtk.ResponseType.OK:
            try:
                return form.read()
            except ValueError as exc:
                error.set_text(str(exc))
    finally:
        dialog.destroy()
