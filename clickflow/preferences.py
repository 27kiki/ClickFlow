"""Profile management, files, appearance and session monitoring."""

from copy import deepcopy
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
import time

from gi.repository import Gdk, Gtk
from .design import add, box, label, style, Trace
from .forms import choices, field, hint, row, tool, card
from .library import Library
from .storage import document, read, unpack, write
from .themes import Theme, THEMES


class Preferences:
    def guard(self, callback):
        self.notice = ""
        try:
            return callback()
        except (ValueError, TypeError, OSError, RecursionError, OverflowError) as exc:
            self.message(str(exc))

    def confirm(self, text):
        dlg = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            buttons=Gtk.ButtonsType.OK_CANCEL,
            message_type=Gtk.MessageType.QUESTION,
            text=text,
        )
        try:
            return dlg.run() == Gtk.ResponseType.OK
        finally:
            dlg.destroy()

    def choose_file(self, title, suggest=None):
        dialog = Gtk.FileChooserDialog(
            title=title,
            transient_for=self,
            modal=True,
            action=Gtk.FileChooserAction.SAVE if suggest else Gtk.FileChooserAction.OPEN,
        )
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("Save" if suggest else "Open", Gtk.ResponseType.OK)
        if suggest:
            dialog.set_current_name(suggest)
            dialog.set_do_overwrite_confirmation(True)
        try:
            if dialog.run() == Gtk.ResponseType.OK:
                path = Path(dialog.get_filename())
                if suggest and path.resolve().parent == self.store.path.parent.resolve():
                    raise ValueError("Choose a location outside the live configuration directory.")
                return path
        finally:
            dialog.destroy()

    def bind_keys(self, cfg, library):
        library.validate(cfg)
        if self.hotkeys:
            self.hotkeys.bind(cfg.toggle, cfg.emergency, library.shortcuts)
            self.bound = self.hotkeys.conn.has_extension("XTEST")

    def set_library(self, new):
        if self.library_blocked:
            raise ValueError("Original library retained. Restore a backup before saving.")
        self.bind_keys(self.cfg, new)
        try:
            new.save(self.libpath)
        except Exception:
            self.bind_keys(self.cfg, self.library)
            raise
        self.library = new
        self.refresh_library()
        self.refresh_profiles()

    def settings_page(self, page):
        pane = card(page, "Appearance")
        self.theme_choice = row(pane, "Theme", choices("Theme", THEMES, self.cfg.theme))
        self.theme_choice.connect("changed", self.change_theme)
        line = add(pane, box(gap=6))
        tool(line, "Customize", lambda: self.guard(self.edit_theme))
        tool(line, "Import", lambda: self.guard(self.import_theme))
        tool(line, "Export", lambda: self.guard(self.export_theme))
        tool(line, "Reset", self.default_theme)
        self.switches = {}
        for key, title in [
            ("compact", "Compact layout"),
            ("above", "Always on top"),
            ("sound", "Start and stop sounds"),
        ]:
            sw = row(pane, title, Gtk.Switch(active=getattr(self.cfg, key)))
            self.switches[key] = sw
            sw.connect("notify::active", self.change_switch, key)
            if key == "above" and self.session != "X11":
                sw.set_sensitive(False)
                add(pane, hint("Use your compositor’s window menu to pin this window."))
        pane = card(page, "Shortcuts and tray")
        tool(pane, "Global shortcuts and tray preferences", self.preferences, "input-keyboard-symbolic")
        self.capabilities = add(pane, hint(""))
        pane = card(page, "Profiles and backups")
        self.profiles = row(pane, "Saved profile", choices("Profiles", []))
        self.refresh_profiles()
        line = add(pane, box(gap=6))
        self.pname = add(line, field("Profile name"), True)
        for title, fn in [
            ("Save", self.save_profile),
            ("Load", self.load_profile),
            ("Delete", self.delete_profile),
        ]:
            tool(line, title, lambda f=fn: self.guard(f))
        line = add(pane, box(gap=6))
        tool(line, "Back up", lambda: self.guard(self.backup))
        tool(line, "Restore file", lambda: self.guard(self.restore_backup))
        tool(line, "Previous files", lambda: self.guard(self.recover_previous))
        add(
            pane,
            hint(
                "Backups include local settings, profiles and routine contents. Restoring a backup clears routine shortcuts."
            ),
        )

    def refresh_profiles(self):
        if not hasattr(self, "profiles"):
            return
        self.profiles.remove_all()
        for name in sorted(self.library.profiles):
            self.profiles.append(name, name[:35])
        self.profiles.set_active(0)

    def save_profile(self):
        name = self.pname.get_text().strip()
        if not name:
            raise ValueError("Enter a profile name first.")
        new = deepcopy(self.library)
        if name in new.profiles and not self.confirm("Replace this profile?"):
            return
        cfg = deepcopy(self.cfg)
        if hasattr(self, "keyboard_form"):
            cfg.keyboard = self.keyboard_form.read().data()
        cfg.mouse().check()
        cfg.validate()
        new.profiles[name] = cfg
        self.set_library(new)
        self.profiles.set_active_id(name)
        self.message("Profile saved.")

    def delete_profile(self):
        key = self.profiles.get_active_id()
        if key and self.confirm(f"Delete profile {key}?"):
            new = deepcopy(self.library)
            del new.profiles[key]
            self.set_library(new)

    def load_profile(self):
        key = self.profiles.get_active_id()
        if not key:
            raise ValueError("Select a saved profile.")
        self.pname.set_text(key)
        self.apply_config(deepcopy(self.library.profiles[key]), self.library)

    def apply_config(self, cfg, library):
        cfg.validate()
        self.bind_keys(cfg, library)
        self.library, self.cfg = library, cfg
        self.load_controls()
        if hasattr(self, "keyboard_form"):
            self.load_keyboard()
        self.refresh_library()
        self.refresh_profiles()
        self.theme_choice.set_active_id(cfg.theme)
        for k, w in self.switches.items():
            w.set_active(getattr(cfg, k))
        self.apply_theme()
        self.apply_layout()
        self.save_later()
        self.message("Preferences loaded.")

    def backup(self):
        path = self.choose_file("Back up local data", "clickflow-backup.json")
        if path:
            self.library.backup(path, self.cfg)

    def restore_backup(self):
        path = self.choose_file("Restore local data")
        if path:
            self.restore(*Library.restore(path))

    def recover_previous(self):
        from .core import Store

        pref = self.store.path.with_suffix(".previous.json")
        lib = self.libpath.with_suffix(".previous.json")
        if not (pref.exists() or lib.exists()):
            raise ValueError("No previous files yet. Choose Restore file to open a backup.")
        cfg, warning = Store(pref).load() if pref.exists() else (self.cfg, "")
        if warning:
            raise ValueError(warning)
        library = Library.load(lib, cfg) if lib.exists() else self.library
        self.restore(cfg, Library.parse(library.data(), cfg, imported=True))

    def restore(self, cfg, library):
        if not self.confirm("Replace preferences and the library? A local recovery copy will be kept."):
            return
        self.bind_keys(cfg, library)
        stamp = str(time.time_ns())
        try:
            for path in [self.libpath, self.store.path]:
                if path.exists():
                    copy = path.with_suffix("." + stamp + ".recovery")
                    with copy.open("xb") as f:
                        copy.chmod(0o600)
                        f.write(path.read_bytes())
            write(self.libpath, document("library", library.data()))
            write(self.store.path, document("settings", asdict(cfg)))
        except Exception:
            self.bind_keys(self.cfg, self.library)
            raise
        self.store.blocked = self.library_blocked = False
        self.apply_config(cfg, library)

    def change_theme(self, widget):
        self.cfg.theme = widget.get_active_id()
        self.apply_theme()
        self.save_later()

    def change_switch(self, widget, _, key):
        setattr(self.cfg, key, widget.get_active())
        self.apply_layout()
        self.save_later()

    def set_custom(self, theme):
        self.cfg.custom = asdict(theme.validate())
        self.theme_choice.set_active_id("Custom")
        self.apply_theme()
        self.save_later()

    def default_theme(self):
        self.cfg.custom = asdict(Theme())
        self.theme_choice.set_active_id("Light")
        self.apply_theme()
        self.save_later()

    def export_theme(self):
        path = self.choose_file("Export current theme", "theme.json")
        if path:
            write(path, document("theme", asdict(self.current_theme)))

    def import_theme(self):
        path = self.choose_file("Open theme")
        if path:
            self.set_custom(Theme.parse(unpack(read(path, 16384), "theme")))

    def edit_theme(self):
        dialog = Gtk.Dialog(title="Custom theme", transient_for=self, modal=True, use_header_bar=True)
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("Apply", Gtk.ResponseType.OK)
        style(dialog, "cf")
        pane = card(dialog.get_content_area(), "Live preview")
        fields = {}
        error = hint("", "error")
        draft = {}

        def preview(*_):
            try:
                data = {}
                for k, w in fields.items():
                    if isinstance(w, Gtk.ColorButton):
                        c = w.get_rgba()
                        data[k] = "#%02x%02x%02x" % tuple(round(x * 255) for x in (c.red, c.green, c.blue))
                    elif isinstance(w, Gtk.Entry):
                        data[k] = w.get_text()
                    else:
                        data[k] = w.get_value_as_int()
                draft["theme"] = Theme.parse(data)
                self.paint(draft["theme"])
                error.set_text("")
                dialog.set_response_sensitive(Gtk.ResponseType.OK, True)
            except ValueError as exc:
                error.set_text(str(exc))
                dialog.set_response_sensitive(Gtk.ResponseType.OK, False)

        for k, v in asdict(self.current_theme).items():
            if k == "font":
                w = field("Font family", v)
                w.connect("changed", preview)
            elif isinstance(v, int):
                w = Gtk.SpinButton.new_with_range(*dict(radius=(0, 30), density=(2, 12), size=(9, 20))[k], 1)
                w.set_value(v)
                w.connect("value-changed", preview)
            else:
                c = Gdk.RGBA()
                c.parse(v)
                w = Gtk.ColorButton.new_with_rgba(c)
                w.connect("color-set", preview)
            fields[k] = row(pane, k.capitalize(), w)
        add(pane, error)
        dialog.show_all()
        preview()
        try:
            if dialog.run() == Gtk.ResponseType.OK:
                self.set_custom(draft["theme"])
        finally:
            dialog.destroy()
            self.apply_theme()

    def stats_page(self, page):
        pane = card(page, "Input rate")
        self.graph = add(pane, style(Trace(), "trace"))
        self.graph.set_size_request(-1, 95)
        self.detail = add(pane, hint("Waiting for the first run.", "label"))
        add(
            pane,
            hint(
                "Last 12 seconds of clicks and key presses. Rates count requests sent to the backend. "
                "The target application may receive fewer events."
            ),
        )
        pane = card(page, "Recent runs")
        self.history_view = add(pane, hint(""))
        tool(pane, "Clear history", lambda: self.guard(lambda: self.save_history([])))
        self.show_history()

    def show_history(self):
        self.history_view.set_text("\n\n".join(self.history[:12]) or "No runs yet.")

    def save_history(self, items):
        self.history = items[:100]
        write(self.history_path, document("history", {"runs": self.history}))
        self.show_history()

    def log_run(self, s):
        total, keys, inputs = self.before
        status = "Error" if s.error else "Stopped" if self.engine.cancel.is_set() else "Done"
        item = (
            f"{datetime.now():%d %b %H:%M}    {status}    {s.runtime:.2f} s    "
            f"{max(0,s.total-total):,} clicks    {max(0,s.keys-keys):,} keys    "
            f"{max(0,s.inputs-inputs):,} events"
        )
        self.save_history([item] + self.history)
