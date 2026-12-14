"""No-code tree editor, search and capture pages."""

from copy import deepcopy
from gi.repository import Gdk, GLib, Gtk, Pango

from .design import add, box, label, style
from .editor import Editor
from .forms import choices, edit_action, field, hint, row, tool, card
from .library import Routine
from .model import Action, GROUPS, KINDS, analyze, example
from .storage import read, write, unpack, document


class Routines:
    def routines_page(self, page):
        self.editor = Editor()
        self.pending_tree = 0
        self.refreshing = False
        lib = card(page, "Routine library")
        line = add(lib, box(gap=6))
        self.search = add(line, field("Search name, folder or tag", width=18), True)
        self.search.connect("changed", self.refresh_library)
        self.saved = add(line, choices("Saved routines", []), True)
        tool(line, "Load", lambda: self.guard(self.load_routine))
        tools = add(lib, box(gap=6))
        for title, fn in [
            ("New", lambda: self.new_routine([])),
            ("Example", lambda: self.new_routine(example(), "Practice")),
            ("Copy", self.copy_routine),
            ("Delete", self.delete_routine),
            ("Import", self.import_routine),
            ("Export", self.export_routine),
        ]:
            tool(tools, title, lambda f=fn: self.guard(f))
        self.refresh_library()
        panel = card(page, "Sequence")
        line = add(panel, box(gap=7))
        self.rname = add(line, field("Routine name", width=15), True)
        self.rfolder = add(line, field("Folder", width=9), True)
        self.rtags = add(line, field("Tags", width=8), True)
        tool(line, "Save", lambda: self.guard(self.save_routine), "document-save-symbolic")
        line = add(panel, box(gap=6))
        self.rshortcut = add(line, field("Optional shortcut", width=16), True)
        self.rshortcut.set_tooltip_text(
            "Example Ctrl+F9. On Wayland configure desktop shortcuts in Preferences."
        )
        self.action_kind = add(line, choices("Step type", KINDS.values()), True)
        tool(line, "Add step", lambda: self.guard(self.append_step), "list-add-symbolic")
        self.tree_model = Gtk.TreeStore(bool, str, object)
        self.tree = Gtk.TreeView(model=self.tree_model, headers_visible=False, reorderable=True)
        self.tree.get_accessible().set_name("Sequence steps")
        self.tree.connect("row-activated", lambda *_: self.guard(lambda: self.edit_step("edit")))
        toggle = Gtk.CellRendererToggle()
        toggle.connect(
            "toggled", lambda _, path: self.edit_step("switch", tuple(Gtk.TreePath.new_from_string(path)))
        )
        self.tree.append_column(Gtk.TreeViewColumn("On", toggle, active=0))
        cell = Gtk.CellRendererText(ellipsize=Pango.EllipsizeMode.END, ypad=8)
        self.tree.append_column(Gtk.TreeViewColumn("Action", cell, text=1))
        self.tree_model.connect("row-deleted", self.tree_changed)
        sc = add(panel, Gtk.ScrolledWindow())
        sc.set_size_request(-1, 188)
        sc.add(self.tree)
        add(
            panel,
            hint("Select a loop or Together to add children. Drag rows to reorder. Double-click to edit."),
        )
        for options in [
            [("Edit", "edit"), ("Duplicate", "duplicate"), ("Remove", "remove"), ("↑", "up"), ("↓", "down")],
            [("Undo", "undo"), ("Redo", "redo"), ("Test step", "test"), ("Preview", "preview")],
        ]:
            line = add(panel, box(gap=5))
            for title, op in options:
                tool(line, title, lambda op=op: self.guard(lambda: self.edit_step(op)), expand=True)
        self.new_routine([])

    def refresh_library(self, *_):
        if not hasattr(self, "search"):
            return
        query = self.search.get_text().casefold()
        self.saved.remove_all()
        for name, r in sorted(self.library.routines.items()):
            if query in f"{name} {r.folder} {r.tags}".casefold():
                self.saved.append(name, ((r.folder + " / " if r.folder else "") + name)[:32])
        self.saved.set_active(0)

    def new_routine(self, steps, name="", folder="", tags="", shortcut=""):
        self.ensure_page("Routines")
        self.rname.set_text(name)
        self.rfolder.set_text(folder)
        self.rtags.set_text(tags)
        self.rshortcut.set_text(shortcut)
        self.editor.load(steps)
        self.render_steps()

    def active_routine(self):
        self.sync_tree()
        routine = Routine(
            self.rname.get_text().strip(),
            self.editor.steps,
            self.rfolder.get_text(),
            self.rtags.get_text(),
            self.rshortcut.get_text().strip(),
        )
        return Routine.parse(routine.data())

    def save_routine(self):
        routine = self.active_routine()
        if routine.name in self.library.routines and not self.confirm(
            "Replace the saved routine with this version?"
        ):
            return
        self.set_library(self.library.put(routine, self.cfg))
        self.saved.set_active_id(routine.name)
        self.message("Routine saved.")

    def selected_saved(self):
        name = self.saved.get_active_id()
        if not name:
            raise ValueError("Choose a saved routine first.")
        return self.library.routines[name]

    def load_routine(self):
        r = self.selected_saved()
        self.new_routine(r.steps, r.name, r.folder, r.tags, r.shortcut)

    def copy_routine(self):
        r = deepcopy(self.selected_saved())
        r.name = self.unique_name(r.name)
        r.shortcut = ""
        self.set_library(self.library.put(r, self.cfg))
        self.saved.set_active_id(r.name)
        self.load_routine()

    def unique_name(self, base):
        name, i = base, 2
        while name in self.library.routines:
            name = f"{base} ({i})"
            i += 1
        return name

    def delete_routine(self):
        r = self.selected_saved()
        if self.confirm(f"Delete {r.name} from the library?"):
            new = deepcopy(self.library)
            del new.routines[r.name]
            self.set_library(new)

    def import_routine(self):
        path = self.choose_file("Open routine")
        if path:
            routine = Routine.parse(unpack(read(path, 64 * 1024**2), "routine"))
            routine.name = self.unique_name(routine.name)
            self.set_library(self.library.put(routine, self.cfg, imported=True))
            self.saved.set_active_id(routine.name)
            self.load_routine()
            self.message("Imported without a shortcut. Review all steps before starting.")

    def export_routine(self):
        routine = self.active_routine()
        self.library.put(routine, self.cfg)
        path = self.choose_file("Export routine", "routine.json")
        if path:
            write(path, document("routine", routine.data()))

    def tree_changed(self, *_):
        if not self.refreshing and not self.pending_tree:
            self.pending_tree = GLib.idle_add(self.sync_tree)

    def sync_tree(self):
        if not self.pending_tree:
            return False
        GLib.source_remove(self.pending_tree)
        self.pending_tree = 0

        def convert(rows):
            result = []
            for r in rows:
                a = deepcopy(r[2])
                a.children = convert(r.iterchildren())
                if a.children and a.kind not in GROUPS:
                    raise ValueError("Drop inside a loop or Together, or between steps.")
                result.append(a)
            return result

        try:
            self.editor.replace(convert(self.tree_model))
        except ValueError as exc:
            self.message(str(exc))
        self.render_steps()
        return False

    def render_steps(self, path=()):
        self.refreshing = True
        self.tree_model.clear()

        def render(seq, parent):
            for a in seq:
                node = self.tree_model.append(parent, [a.enabled, a.summary(), a])
                render(a.children, node)

        render(self.editor.steps, None)
        self.tree.expand_all()
        if path:
            self.tree.set_cursor(Gtk.TreePath.new_from_indices(path))
        self.refreshing = False

    def selected_path(self):
        model, it = self.tree.get_selection().get_selected()
        return tuple(model.get_path(it)) if it else ()

    def append_step(self):
        path = self.selected_path()
        name = self.action_kind.get_active_id()
        k = next(k for k, v in KINDS.items() if v == name)
        draft = Action(k, duration=1000 if k == "wait" else 0, count=2 if k == "loop" else 1)
        a = edit_action(self, draft)
        if a:
            self.editor.change("append", path, a)
            self.render_steps(path)

    def edit_step(self, op, path=None):
        self.sync_tree()
        path = path or self.selected_path()
        if op in ("undo", "redo"):
            self.editor.history(op == "undo")
            path = ()
        elif op == "preview":
            self.preview()
            return
        elif not path:
            raise ValueError("Select a step first.")
        elif op == "test":
            a = deepcopy(self.editor.item(path))
            a.enabled = True
            if a.kind in ("up", "release"):
                raise ValueError("Test the matching press and release together.")
            if analyze([a], self.library.actions, standalone=True) is None:
                raise ValueError("Choose a finite step for a test.")
            self.launch_steps([a], standalone=True)
            return
        elif op == "edit":
            result = edit_action(self, self.editor.item(path))
            if not result:
                return
            self.editor.change(op, path, result)
        elif op in ("up", "down"):
            delta = -1 if op == "up" else 1
            if 0 <= path[-1] + delta < len(self.editor.level(path[:-1])):
                self.editor.change("move", path, delta)
                path = path[:-1] + (path[-1] + delta,)
        else:
            self.editor.change(op, path)
            if op == "remove":
                path = ()
        self.render_steps(path)

    def preview(self):
        seq = self.editor.steps
        length = analyze(seq, self.library.actions)
        lines = ["Until stopped" if length is None else f"Estimated duration {length/1000:,.3f} seconds"]

        def walk(steps, level):
            for i, a in enumerate(steps, 1):
                lines.append("    " * level + str(i) + ". " + ("" if a.enabled else "[off] ") + a.summary())
                if a.kind == "text":
                    lines.append("    " * (level + 1) + repr(a.text))
                walk(a.children, level + 1)

        walk(seq, 0)
        dialog = Gtk.Dialog(title="Sequence preview", transient_for=self, modal=True)
        dialog.add_button("Close", Gtk.ResponseType.CLOSE)
        dialog.set_default_size(620, 450)
        scroll = add(dialog.get_content_area(), Gtk.ScrolledWindow(), True)
        text = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        text.get_buffer().set_text("\n\n".join(lines))
        scroll.add(pad(text, 14))
        dialog.show_all()
        dialog.run()
        dialog.destroy()

    def recorder_page(self, page):
        pane = card(page, "Record a sequence")
        add(
            pane,
            hint(
                "Capture only inside the pad. Press Esc to pause before entering sensitive information. "
                "Switching focus pauses capture. Recordings stay in memory until you save a routine."
            ),
        )
        line = add(pane, box(gap=5))
        self.rec_buttons = {}
        for title in ("Record", "Pause", "Stop", "Discard"):
            self.rec_buttons[title] = tool(line, title, lambda t=title: self.record_action(t), expand=True)
        # A click on Pause must not steal focus and immediately resume a paused pad.
        self.rec_buttons["Pause"].set_focus_on_click(False)
        self.rec_status = add(pane, label("Ready", "label"))
        if self.session != "X11":
            add(pane, hint("Wayland recording uses live-cursor clicks. Absolute paths are unavailable."))
        self.pad = add(pane, style(Gtk.EventBox(can_focus=True), "capture"))
        self.pad.set_size_request(-1, 152)
        self.pad.get_accessible().set_name("Recording pad")
        self.pad.add(label("Mouse, wheel and keyboard capture area", "label", 0.5))
        self.pad.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
            | Gdk.EventMask.SCROLL_MASK
            | Gdk.EventMask.KEY_PRESS_MASK
            | Gdk.EventMask.KEY_RELEASE_MASK
            | Gdk.EventMask.FOCUS_CHANGE_MASK
        )
        self.pad.add_events(Gdk.EventMask.SMOOTH_SCROLL_MASK)
        self.pad.connect("event", self.capture_event)
        self.pad.connect("focus-out-event", lambda *_: self.pause_recording())
        self.connect("focus-out-event", lambda *_: self.pause_recording())
        pane = card(page, "Edit playback")
        self.first = row(pane, "First step", field("First step", 1))
        self.last = row(pane, "Last step", field("Last step"))
        self.speed = row(pane, "Speed multiplier", field("Speed", 1))
        self.simplify = row(pane, "Simplify pointer paths", Gtk.Switch(active=True))
        self.convert_btn = tool(
            pane, "Open in routine editor", lambda: self.guard(self.convert_recording), "go-next-symbolic"
        )
        self.rec_update()

    def rec_update(self):
        r = self.recorder
        for key, w in self.rec_buttons.items():
            w.set_sensitive(
                (r.active if key in ("Pause", "Stop") else not r.active and not r.steps)
                if key != "Discard"
                else bool(r.steps or r.active)
            )
        self.rec_buttons["Pause"].get_accessible().set_name("Resume" if r.paused else "Pause")
        self.rec_buttons["Pause"].get_child().get_children()[-1].set_text("Resume" if r.paused else "Pause")
        self.convert_btn.set_sensitive(bool(r.steps) and not r.active)
        self.rec_status.set_text(
            ("Paused" if r.paused else "Recording" if r.active else "Ready") + f"    {len(r.steps):,} steps"
        )
        style(self.pad, "armed", r.active and not r.paused)
        self.update()

    def pause_recording(self):
        if self.recorder.active and not self.recorder.paused:
            self.recorder.pause()
            self.rec_update()
        return False

    def record_action(self, title):
        r = self.recorder
        if self.engine.stats().active:
            return
        if title == "Record":
            self.wheel = [0.0, 0.0]
            r.begin()
            self.pad.grab_focus()
        elif title == "Pause":
            if r.paused:
                r.resume()
                self.pad.grab_focus()
            else:
                r.pause()
        elif title == "Stop":
            r.stop()
            self.last.set_text(str(len(r.steps)))
        elif title == "Discard":
            r.discard()
            self.last.set_text("")
        self.rec_update()

    def capture_event(self, widget, event):
        r = self.recorder
        if not r.active or r.paused or self.engine.stats().active:
            return False
        t = event.type
        E = Gdk.EventType
        if t == E.FOCUS_CHANGE and not widget.has_focus():
            return self.pause_recording()
        if not widget.has_focus():
            return False
        if t in (E.KEY_PRESS, E.KEY_RELEASE):
            if event.keyval == Gdk.KEY_Escape:
                self.pause_recording()
                return True
            ok, keys, vals = Gdk.Keymap.get_for_display(self.get_display()).get_entries_for_keycode(
                event.hardware_keycode
            )
            sym = (
                next(
                    (v for loc, v in zip(keys, vals) if loc.group == event.group and loc.level == 0),
                    event.keyval,
                )
                if ok
                else event.keyval
            )
            name = Gdk.keyval_name(sym)
            if name:
                r.push("down" if t == E.KEY_PRESS else "up", name)
        elif t in (E.BUTTON_PRESS, E.BUTTON_RELEASE, E.MOTION_NOTIFY, E.SCROLL):
            if self.session == "X11" and t != E.BUTTON_RELEASE:
                scale = self.get_scale_factor()
                point = [round(event.x_root * scale), round(event.y_root * scale)]
                if min(point) >= 0:
                    r.push("move", point)
            if t == E.SCROLL:
                D = Gdk.ScrollDirection
                if event.direction == D.SMOOTH:
                    ok, dx, dy = event.get_scroll_deltas()
                    if ok and (dx or dy):
                        horizontal = abs(dx) > abs(dy)
                        delta = dx if horizontal else dy
                        self.wheel[horizontal] += delta
                        steps = int(self.wheel[horizontal])
                        if steps:
                            self.wheel[horizontal] -= steps
                            r.push("scroll", (steps, horizontal))
                else:
                    r.push(
                        "scroll",
                        (
                            -1 if event.direction in (D.UP, D.LEFT) else 1,
                            event.direction in (D.LEFT, D.RIGHT),
                        ),
                    )
            elif t in (E.BUTTON_PRESS, E.BUTTON_RELEASE) and 1 <= event.get_button()[1] <= 3:
                r.push(
                    "press" if t == E.BUTTON_PRESS else "release",
                    ("Left", "Middle", "Right")[event.get_button()[1] - 1],
                )
        else:
            return False
        if t != E.MOTION_NOTIFY or len(r.steps) % 16 == 0:
            self.rec_status.set_text(f"Recording    {len(r.steps):,} steps")
        return True

    def convert_recording(self):
        seq = self.recorder.convert(
            int(self.first.get_text()),
            int(self.last.get_text()),
            float(self.speed.get_text()),
            self.simplify.get_active(),
        )
        self.new_routine(seq, self.unique_name("Recording"))
        self.navigate("Routines")
        self.message("Review the steps. Move ClickFlow away from recorded coordinates before replay.")
