"""XTEST injection and passive keyboard grabs on separate X connections."""

import os
from itertools import combinations

import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib
from Xlib import X, XK, display, error
from Xlib.ext import xtest
from .keys import character_symbol, check_keys, symbol
from .model import analyze, chord

MODS = ("Ctrl", "Alt", "Shift", "Super")
MOD_KEYS = {
    "Control_L",
    "Control_R",
    "Shift_L",
    "Shift_R",
    "Super_L",
    "Super_R",
    "Alt_L",
    "Alt_R",
    "Meta_L",
    "Meta_R",
    "ISO_Level3_Shift",
    "Caps_Lock",
    "Num_Lock",
    "Scroll_Lock",
    "Mode_switch",
}


def session_type(gdk_display):
    session = os.environ.get("XDG_SESSION_TYPE", "").lower()
    if (
        "Wayland" in type(gdk_display).__name__
        or session == "wayland"
        or (session != "x11" and os.environ.get("WAYLAND_DISPLAY"))
    ):
        return "Wayland"
    return "X11" if "X11" in type(gdk_display).__name__ else "Unsupported"


def split_shortcut(shortcut):
    *mods, key = shortcut.split("+")
    if any(m not in MODS for m in mods) or len(set(mods)) != len(mods):
        raise ValueError(f"Invalid modifiers in {shortcut}.")
    keyval = Gdk.keyval_from_name(key)
    if key in MOD_KEYS or keyval in (0, Gdk.KEY_VoidSymbol):
        raise ValueError(f"Choose a key for {shortcut}.")
    return mods, keyval


def record_shortcut(event):
    if event.is_modifier or Gdk.keyval_name(event.keyval) in MOD_KEYS:
        return None
    keymap = Gdk.Keymap.get_for_display(Gdk.Display.get_default())
    ok, keys, vals = keymap.get_entries_for_keycode(event.hardware_keycode)
    base = Gdk.keyval_to_lower(event.keyval)
    if ok:
        for loc, sym in zip(keys, vals):
            if loc.group == event.group and loc.level == 0:
                base = sym
                break
    name = Gdk.keyval_name(base)
    if not name or name in MOD_KEYS:
        return None
    masks = (
        Gdk.ModifierType.CONTROL_MASK,
        Gdk.ModifierType.MOD1_MASK,
        Gdk.ModifierType.SHIFT_MASK,
        Gdk.ModifierType.SUPER_MASK | Gdk.ModifierType.MOD4_MASK,
    )
    return "+".join([mod for mod, mask in zip(MODS, masks) if event.state & mask] + [name])


class XPointer:
    def __enter__(self):
        self.conn = display.Display()
        if not self.conn.has_extension("XTEST"):
            self.conn.close()
            raise RuntimeError("This X server does not provide XTEST.")
        self.pressed = None
        self.pairs = 0
        self.root = self.conn.screen().root
        self.codes, self.characters = {}, {}
        return self

    def code(self, key):
        if key not in self.codes:
            code = self.conn.keysym_to_keycode(symbol(key))
            if not code:
                raise ValueError(f"{key} is unavailable on this keyboard layout.")
            self.codes[key] = code
        return self.codes[key]

    def character(self, char):
        if char not in self.characters:
            for code, level in self.conn.keysym_to_keycodes(character_symbol(char)):
                if level in (0, 1):
                    base = Gdk.keyval_name(self.conn.keycode_to_keysym(code, 0))
                    if base:
                        self.codes[base] = code
                        self.characters[char] = (["Shift_L"] if level else []) + [base]
                        break
            else:
                raise ValueError("Text contains a character unavailable on the active base keyboard layout.")
        return self.characters[char]

    def check(self, a):
        check_keys(a, self.code, self.character)
        for x, y in [(a.x, a.y)] if a.kind in ("drag", "move") else a.points:
            screen = self.conn.screen()
            if x >= min(32768, screen.width_in_pixels) or y >= min(32768, screen.height_in_pixels):
                raise ValueError(f"Point {x},{y} is outside the X11 screen.")

    def position(self):
        point = self.root.query_pointer()
        return point.root_x, point.root_y

    def move(self, x, y):
        xtest.fake_input(self.conn, X.MotionNotify, root=self.root.id, x=x, y=y)
        self.conn.flush()

    def key(self, key, down):
        xtest.fake_input(self.conn, X.KeyPress if down else X.KeyRelease, self.code(key))
        self.conn.flush()

    def button(self, button, down):
        xtest.fake_input(self.conn, X.ButtonPress if down else X.ButtonRelease, button)
        self.conn.flush()

    def scroll(self, step, horizontal):
        self.click((6 if horizontal else 4) + int(step > 0))

    def click(self, button):
        self.pressed = button
        xtest.fake_input(self.conn, X.ButtonPress, button)
        xtest.fake_input(self.conn, X.ButtonRelease, button)
        self.pairs += 1
        # Flush every pair, bound outstanding requests without a round trip per click.
        if self.pairs % 32:
            self.conn.flush()
        else:
            self.conn.sync()
        self.pressed = None

    def __exit__(self, *_):
        try:
            if self.pressed is not None:
                xtest.fake_input(self.conn, X.ButtonRelease, self.pressed)
            self.conn.sync()
        finally:
            self.conn.close()


class XHotkeys:
    def __init__(self, action, failed, released=None):
        self.on_release = released
        self.release_id = 0
        self.toggle_code = None
        self.action = action
        self.failed = failed
        self.conn = display.Display()
        self.root = self.conn.screen().root
        self.bindings = {}
        self.names = None
        self.grab_key = None
        self.held = set()
        self.released = {}
        self.io = GLib.io_add_watch(
            self.conn.fileno(), GLib.PRIORITY_HIGH, GLib.IO_IN | GLib.IO_ERR | GLib.IO_HUP, self._io
        )

    def _modifier_masks(self):
        mapping = self.conn.get_modifier_mapping()

        def mask_for(names):
            codes = {self.conn.keysym_to_keycode(XK.string_to_keysym(n)) for n in names}
            return [1 << i for i, row in enumerate(mapping) if (codes - {0}).intersection(row)]

        ignored = {X.LockMask, *mask_for(["Num_Lock", "Scroll_Lock"])}
        masks = {"Ctrl": X.ControlMask, "Shift": X.ShiftMask}
        for label, names in [("Alt", ["Alt_L", "Alt_R"]), ("Super", ["Super_L", "Super_R"])]:
            matches = mask_for(names)
            if matches:
                masks[label] = matches[0]
        variants = {sum(group) for n in range(len(ignored) + 1) for group in combinations(ignored, n)}
        return masks, variants

    def reserve_stop(self, actions, library, standalone=False):
        """Keep stop reachable while the job itself changes the X modifier mask."""
        modifiers = set()
        reserved = {code for code, mask in self.bindings if mask == 0}
        aliases = {"Control": "Ctrl", "Alt": "Alt", "Shift": "Shift", "Super": "Super", "Meta": "Alt"}

        def inspect(a):
            if a.kind == "text":
                modifiers.add("Shift")
            if a.kind in ("key", "down"):
                for key in chord(a.key):
                    if self.conn.keysym_to_keycode(symbol(key)) in reserved:
                        raise ValueError(
                            f"{key} is a global shortcut. Choose another key or change the shortcut."
                        )
                    prefix = key.split("_")[0]
                    if prefix in aliases:
                        modifiers.add(aliases[prefix])

        analyze(actions, library, inspect, standalone=standalone)
        if modifiers:
            self.bind(*self.names[:3], held_mods=tuple(sorted(modifiers)))

    def restore_stop(self):
        if self.names and self.names[3]:
            self.bind(*self.names[:3])

    def bind(self, toggle, emergency, extra=None, held_mods=()):
        desired = {}
        masks, variants = self._modifier_masks()
        shortcuts = dict(toggle=toggle, emergency=emergency, **(extra or {}))
        for action, shortcut in shortcuts.items():
            mods, sym = split_shortcut(shortcut)
            code = self.conn.keysym_to_keycode(sym)
            if not code or any(m not in masks for m in mods):
                raise ValueError(f"{shortcut} is unavailable on this keyboard layout.")
            mask = 0
            for m in mods:
                mask |= masks[m]
            if action == "toggle":
                toggle_code = code
            locks_and_mods = set(variants)
            if action == "emergency":
                for mod in held_mods:
                    if mod in masks:
                        locks_and_mods |= {locks | masks[mod] for locks in locks_and_mods}
            for value in {mask | locks for locks in locks_and_mods}:
                pair = code, value
                if pair in desired:
                    raise ValueError("Choose two different shortcuts.")
                desired[pair] = action
        added = []
        try:
            for pair in desired.keys() - self.bindings.keys():
                catcher = error.CatchError()
                self.root.grab_key(*pair, False, X.GrabModeAsync, X.GrabModeAsync, onerror=catcher)
                self.conn.sync()
                if catcher.get_error():
                    name = shortcuts[desired[pair]]
                    raise ValueError(f"{name} is already in use. Record another shortcut.")
                added.append(pair)
        except Exception:
            for pair in added:
                self.root.ungrab_key(*pair)
            self.conn.sync()
            raise
        for pair in self.bindings.keys() - desired.keys():
            self.root.ungrab_key(*pair)
        self.bindings = desired
        self.names = toggle, emergency, extra, held_mods
        self.toggle_code = toggle_code
        self.conn.sync()
        GLib.idle_add(self._drain)

    def _released(self):
        self.release_id = 0
        if self.on_release:
            self.on_release()
        return False

    def _io(self, fd, condition):
        if condition & (GLib.IO_ERR | GLib.IO_HUP):
            self.io = 0
            self.failed("The X11 connection closed. Reopen ClickFlow to reconnect.")
            return False
        return self._drain(keep=True)

    def _drain(self, keep=False):
        if not self.io:
            return False
        try:
            while self.conn.pending_events():
                event = self.conn.next_event()
                if event.type == X.MappingNotify:
                    self.conn.refresh_keyboard_mapping(event)
                    if self.names and event.request in (X.MappingKeyboard, X.MappingModifier):
                        try:
                            self.bind(*self.names)
                        except ValueError as exc:
                            self.failed(str(exc))
                elif event.type == X.KeyRelease:
                    if event.detail == self.toggle_code and self.on_release:
                        if self.release_id:
                            GLib.source_remove(self.release_id)
                        self.release_id = GLib.timeout_add(15, self._released)
                    if event.detail == self.grab_key:
                        # Secondary releases can go to the focused client after the grab ends.
                        self.held.clear()
                        self.grab_key = None
                    self.held.discard(event.detail)
                    self.released[event.detail] = event.time
                elif event.type == X.KeyPress:
                    repeat = event.detail in self.held or self.released.pop(event.detail, None) == event.time
                    if self.release_id and event.detail == self.toggle_code and repeat:
                        GLib.source_remove(self.release_id)
                        self.release_id = 0
                    self.held.add(event.detail)
                    action = self.bindings.get((event.detail, event.state & 0xFF))
                    if action and self.grab_key is None:
                        self.grab_key = event.detail
                    # Stop is idempotent and must work even after a missed release.
                    if action == "emergency" or (action and not repeat):
                        self.action(action)
        except (OSError, error.ConnectionClosedError) as exc:
            if self.io and not keep:
                GLib.source_remove(self.io)
            self.io = 0
            self.failed(str(exc))
            return False
        return keep

    def close(self):
        if self.release_id:
            GLib.source_remove(self.release_id)
            self.release_id = 0
        if self.io:
            GLib.source_remove(self.io)
            self.io = 0
        # Closing the owner connection atomically releases every passive grab.
        try:
            self.conn.close()
        except (OSError, error.ConnectionClosedError):
            pass  # The server already released this connection.

    def pause_grabs(self):
        self.names = None
        for pair in self.bindings:
            self.root.ungrab_key(*pair)
        self.bindings.clear()
        self.grab_key = None
        self.held.clear()
        self.released.clear()
        self.conn.sync()
