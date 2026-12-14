"""User-authorized Wayland pointer and shortcut sessions via XDG Desktop Portal."""

from uuid import uuid4
from hashlib import sha256

from gi.repository import Gio, GLib
from .keys import symbol, character_symbol, check_keys

BUS = "org.freedesktop.portal.Desktop"
ROOT = "/org/freedesktop/portal/desktop"
PREFIX = "org.freedesktop.portal."
REMOTE = PREFIX + "RemoteDesktop"
KEYS = PREFIX + "GlobalShortcuts"
V = GLib.Variant
FLAGS = Gio.DBusCallFlags.NONE


class PortalPointer:
    def __init__(self, bus, session, devices=2):
        self.devices = devices
        self.bus, self.session = bus, session
        self.down = None

    def __enter__(self):
        if not self.session:
            raise RuntimeError("Enable pointer access in ClickFlow first.")
        return self

    def send(self, code, state):
        args = V("(oa{sv}iu)", (self.session, {}, code, state))
        self.bus.call_sync(BUS, ROOT, REMOTE, "NotifyPointerButton", args, None, FLAGS, 1500, None)

    def check(self, action):
        if action.kind in ("move", "drag") or action.points:
            raise ValueError("Absolute movement needs a screen stream. Choose the live pointer on Wayland.")
        if action.kind in ("key", "down", "up", "text"):
            if not self.devices & 1:
                raise ValueError("The desktop has not granted keyboard input access.")
            check_keys(action, symbol, self.character)
        elif action.kind in ("click", "press", "release", "scroll") and not self.devices & 2:
            raise ValueError("The desktop has not granted pointer access.")

    def character(self, char):
        code = character_symbol(char)
        if not code:
            raise ValueError("Unsupported text character.")
        return [code]

    def key(self, key, down):
        value = key if isinstance(key, int) else symbol(key)
        args = V("(oa{sv}iu)", (self.session, {}, value, int(down)))
        self.bus.call_sync(BUS, ROOT, REMOTE, "NotifyKeyboardKeysym", args, None, FLAGS, 1500, None)

    def scroll(self, step, horizontal):
        args = V("(oa{sv}ui)", (self.session, {}, int(horizontal), step))
        self.bus.call_sync(BUS, ROOT, REMOTE, "NotifyPointerAxisDiscrete", args, None, FLAGS, 1500, None)

    def button(self, button, down):
        self.send({1: 0x110, 2: 0x112, 3: 0x111}[button], int(down))

    def click(self, button):
        self.down = {1: 0x110, 2: 0x112, 3: 0x111}[button]
        self.send(self.down, 1)
        self.send(self.down, 0)
        self.down = None

    def __exit__(self, *_):
        if self.down is not None:
            self.send(self.down, 0)


class Portals:
    def __init__(self, action, update, lost, released=None):
        self.released = released
        self.available = self.devices = 0
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.action, self.update, self.lost = action, update, lost
        self.pointer_session = self.keys_session = None
        self.access = False
        self.descriptions = {}
        self.key_ids = {}
        self.requested = {}
        self.held = set()
        self.pending = {}
        self.closed = False
        self.operation = None
        self.pointer_supported = self.shortcuts_version = 0
        self.subscriptions = [
            self.subscribe(PREFIX + "Request", "Response", self._response),
            self.subscribe(PREFIX + "Session", "Closed", self._closed),
            self.subscribe(KEYS, None, self._shortcut_signal),
        ]
        self.watch = Gio.bus_watch_name_on_connection(
            self.bus, BUS, Gio.BusNameWatcherFlags.NONE, None, self._vanished
        )
        self.probe()

    @property
    def busy(self):
        return self.operation is not None

    def _vanished(self, *_):
        if self.access or self.keys_session or self.busy:
            self.access = False
            self.operation = None
            self.held.clear()
            self.pointer_session = self.keys_session = None
            self.pending.clear()
            self.descriptions.clear()
            self.lost()
            self.update("The desktop portal disconnected. Reopen ClickFlow to reconnect.")

    def subscribe(self, interface, signal, cb):
        return self.bus.signal_subscribe(BUS, interface, signal, None, None, Gio.DBusSignalFlags.NONE, cb)

    def call(self, path, iface, method, args, callback=None):
        def done(bus, res):
            try:
                out = bus.call_finish(res).unpack()
            except GLib.Error as exc:
                out, err = (), exc.message
            else:
                err = ""
            if callback and not self.closed:
                callback(out, err)

        self.bus.call(BUS, path, iface, method, args, None, FLAGS, 5000, None, done)

    def probe(self):
        def found_remote(out, err):
            self.available = out[0].get("AvailableDeviceTypes", 0) & 3 if out else 0
            self.pointer_supported = bool(self.available & 2)
            self.update(
                ""
                if self.available
                else "This Wayland session has no pointer-control portal. Use Cinnamon on Xorg to click."
            )

        def found_keys(out, err):
            self.shortcuts_version = out[0].get("version", 0) if out else 0
            self.update("")

        for iface, callback in [(REMOTE, found_remote), (KEYS, found_keys)]:
            self.call(ROOT, "org.freedesktop.DBus.Properties", "GetAll", V("(s)", (iface,)), callback)

    def request(self, iface, method, signature, args, options, success):
        token = "cf" + uuid4().hex
        sender = self.bus.get_unique_name()[1:].replace(".", "_")
        path = f"{ROOT}/request/{sender}/{token}"
        self.pending[path] = (iface, success)
        options = dict(options, handle_token=V("s", token))

        def issued(out, err):
            if path not in self.pending:
                return
            if err:
                del self.pending[path]
                self._fail(iface, err)
            elif out[0] != path:
                self.pending[out[0]] = self.pending.pop(path)

        self.call(ROOT, iface, method, V(signature, (*args, options)), issued)

    def _response(self, bus, sender, path, iface, signal, parameters):
        request = self.pending.pop(path, None)
        if request:
            operation, cb = request
            code, data = parameters.unpack()
            if code:
                self._fail(operation, "Desktop permission was cancelled or declined.")
            else:
                cb(data)

    def _fail(self, operation, message):
        self.operation = None
        if operation == REMOTE and self.pointer_session and not self.access:
            self.end_session(self.pointer_session)
            self.pointer_session = None
        if operation == KEYS and self.keys_session and not self.descriptions:
            self.end_session(self.keys_session)
            self.keys_session = None
        self.update(message)

    def create(self, iface, cb):
        def created(data):
            handle = data.get("session_handle")
            if not handle:
                self._fail(iface, "The desktop returned an invalid session.")
            else:
                cb(handle)

        self.request(
            iface,
            "CreateSession",
            "(a{sv})",
            (),
            {"session_handle_token": V("s", "cf" + uuid4().hex)},
            created,
        )

    def enable_pointer(self, keyboard=False):
        requested = self.available if keyboard else 2
        if self.busy or self.access:
            return
        self.operation = REMOTE
        self.update("")

        def created(handle):
            self.pointer_session = handle
            self.request(
                REMOTE, "SelectDevices", "(oa{sv})", (handle,), {"types": V("u", requested)}, selected
            )

        def selected(data):
            self.request(REMOTE, "Start", "(osa{sv})", (self.pointer_session, ""), {}, started)

        def started(data):
            self.devices = data.get("devices", 0) & requested
            if not self.devices:
                self._fail(REMOTE, "The desktop did not grant input access.")
                return
            self.access, self.operation = True, None
            self.update("")

        self.create(REMOTE, created)

    def enable_keys(self, cfg, routines=None):
        if self.busy or not self.shortcuts_version:
            return
        shortcuts = dict(toggle=cfg.toggle, emergency=cfg.emergency, **(routines or {}))
        if self.keys_session and self.shortcuts_version >= 2 and self.requested == shortcuts:
            self.call(
                ROOT,
                KEYS,
                "ConfigureShortcuts",
                V("(osa{sv})", (self.keys_session, "", {})),
                lambda out, err: self.update(err),
            )
            return
        if self.keys_session:
            self.end_session(self.keys_session)
            self.keys_session = None
            self.descriptions.clear()
            self.held.clear()
        self.requested = shortcuts
        self.key_ids = {
            (
                name
                if name in ("toggle", "emergency")
                else "routine_" + sha256(name.encode()).hexdigest()[:24]
            ): name
            for name in shortcuts
        }
        self.operation = KEYS
        self.update("")

        def created(handle):
            self.keys_session = handle
            triggers = []
            for identifier, name in self.key_ids.items():
                title = {"toggle": "Start or stop automation", "emergency": "Emergency stop"}.get(
                    name, "Run " + name[4:]
                )
                mods = shortcuts[name].split("+")
                trigger = "+".join([m.upper() if m != "Super" else "LOGO" for m in mods[:-1]] + mods[-1:])
                triggers.append(
                    (identifier, {"description": V("s", title), "preferred_trigger": V("s", trigger)})
                )
            self.request(KEYS, "BindShortcuts", "(oa(sa{sv})sa{sv})", (handle, triggers, ""), {}, bound)

        def bound(data):
            self.operation = None
            self._labels(data.get("shortcuts", ()))

        self.create(KEYS, created)

    def _labels(self, items):
        had_stop = "emergency" in self.descriptions
        self.descriptions = {
            self.key_ids[key]: opts["trigger_description"]
            for key, opts in items
            if key in self.key_ids and opts.get("trigger_description")
        }
        if had_stop and "emergency" not in self.descriptions:
            self.lost()
        self.update(
            ""
            if len(self.descriptions) == len(self.key_ids)
            else "The desktop left a shortcut unassigned. Open Preferences to configure it."
        )

    def _shortcut_signal(self, bus, sender, path, iface, signal, params):
        args = params.unpack()
        if not args or args[0] != self.keys_session:
            return
        if signal == "ShortcutsChanged":
            self._labels(args[1])
        elif signal == "Deactivated":
            self.held.discard(args[1])
            if args[1] == "toggle" and self.released:
                self.released()
        elif signal == "Activated" and args[1] == "emergency":
            self.action("emergency")
        elif signal == "Activated" and args[1] not in self.held:
            action = self.key_ids.get(args[1])
            if action and action in self.descriptions:
                self.held.add(args[1])
                self.action(action)

    def _closed(self, bus, sender, path, iface, signal, params):
        if path in (self.pointer_session, self.keys_session):
            closed_iface = REMOTE if path == self.pointer_session else KEYS
            if closed_iface == REMOTE:
                self.pointer_session, self.access = None, False
            else:
                self.keys_session = None
                self.descriptions.clear()
                self.held.clear()
            if self.operation == closed_iface:
                self.operation = None
                for request, (operation, _) in list(self.pending.items()):
                    if operation == closed_iface:
                        self.pending.pop(request)
                        self.call(request, PREFIX + "Request", "Close", None)
            self.lost()
            self.update("The desktop closed the permission session.")

    def open_pointer(self):
        return PortalPointer(self.bus, self.pointer_session if self.access else None, self.devices)

    def end_session(self, path):
        self.call(path, PREFIX + "Session", "Close", None)

    def close(self):
        self.closed = True
        Gio.bus_unwatch_name(self.watch)
        for sub in self.subscriptions:
            self.bus.signal_unsubscribe(sub)
        for path in self.pending:
            self.call(path, PREFIX + "Request", "Close", None)
        for handle in (self.pointer_session, self.keys_session):
            if handle:
                self.end_session(handle)
        self.pending.clear()
