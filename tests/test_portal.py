"""Exercise the real GDBus client against a controlled implementation of the protocol."""
import os
import unittest

from gi.repository import Gio, GLib
from clickflow.core import Engine, Settings
from clickflow.portal import BUS, KEYS, PREFIX, REMOTE, ROOT, Portals
from test_desktop import until, pump

V = GLib.Variant


def method(name, incoming, outgoing=None):
    inputs = "".join(f'<arg type="{sig}" direction="in"/>' for sig in incoming)
    output = f'<arg type="{outgoing}" direction="out"/>' if outgoing else ""
    return f'<method name="{name}">{inputs}{output}</method>'


class PortalTests(unittest.TestCase):
    def setUp(self):
        if os.environ.get("CLICKFLOW_PRIVATE_XVFB") != os.environ.get("DISPLAY") or not os.getenv("DISPLAY"):
            self.fail("Use tests/run-tests to create a private bus.")
        self.bus = Gio.DBusConnection.new_for_address_sync(os.environ["DBUS_SESSION_BUS_ADDRESS"],
                        Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
                        None, None)
        self.bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                           "RequestName", V("(su)", (BUS, 4)), None, Gio.DBusCallFlags.NONE, 1000, None)
        self.events, self.actions, self.messages, self.closed_sessions = [], [], [], []
        self.deny = False
        self.defer_start = False
        self.delayed = None
        self.engine = Engine()
        self.infos = []
        self.addCleanup(self.bus.close_sync, None)
        self.add_iface(REMOTE, [method("CreateSession", ["a{sv}"], "o"), method("SelectDevices", ["o","a{sv}"], "o"),
               method("Start", ["o","s","a{sv}"], "o"), method("NotifyKeyboardKeysym", ["o","a{sv}","i","u"]), method("NotifyPointerAxisDiscrete", ["o","a{sv}","u","i"]), method("NotifyPointerButton", ["o","a{sv}","i","u"])],
               '<property name="AvailableDeviceTypes" type="u" access="read"/>')
        self.add_iface(KEYS, [method("CreateSession", ["a{sv}"], "o"),
               method("BindShortcuts", ["o","a(sa{sv})","s","a{sv}"], "o")],
               '<property name="version" type="u" access="read"/>')
        self.client = Portals(self.actions.append, self.messages.append, self.engine.stop)
        self.addCleanup(self.client.close)
        self.addCleanup(self.engine.close)
        until(lambda: self.client.pointer_supported and self.client.shortcuts_version)

    def add_iface(self, name, methods, props="", path=ROOT):
        node = Gio.DBusNodeInfo.new_for_xml(f'<node><interface name="{name}">{"".join(methods)}{props}</interface></node>')
        self.infos.append(node)
        self.bus.register_object(path, node.interfaces[0], self.handle,
                                 lambda *args: V("u", 2 if args[4] == "AvailableDeviceTypes" else 1), None)

    def handle(self, con, sender, path, iface, name, params, reply):
        args = params.unpack()
        if name.startswith("Notify"):
            self.events.append(tuple(args[2:]))
            reply.return_value(None)
            return
        if name == "Close":
            self.closed_sessions.append(path)
            reply.return_value(None)
            return
        opts = args[-1]
        request = ROOT + "/request/" + sender[1:].replace(".", "_") + "/" + opts["handle_token"]
        data = {}
        if name == "CreateSession":
            session = ROOT + "/session/test/" + opts["session_handle_token"]
            self.add_iface(PREFIX + "Session", [method("Close", [])], path=session)
            data["session_handle"] = V("s", session)
        elif name == "SelectDevices":
            self.assertEqual(opts["types"], getattr(self, "device_types", 2))
        elif name == "Start":
            data["devices"] = V("u", getattr(self, "device_types", 2))
        elif name == "BindShortcuts":
            items = [(key, {"trigger_description": V("s", meta["preferred_trigger"])}) for key, meta in args[1]]
            data["shortcuts"] = V("a(sa{sv})", items)
        # Respond immediately, including before the method reply is delivered.
        response = (sender, request, PREFIX + "Request", "Response",
                    V("(ua{sv})", (1 if self.deny and name == "Start" else 0, data)))
        if self.defer_start and name == "Start":
            self.delayed = response
        else:
            self.bus.emit_signal(*response)
        reply.return_value(V("(o)", (request,)))

    def test_pointer_pairs_revocation_and_shortcut_signals(self):
        p = self.client
        p.enable_pointer()
        until(lambda: p.access)
        self.assertEqual(self.events, [])
        for name, code in [("Left",0x110),("Middle",0x112),("Right",0x111)]:
            self.engine.start(Settings(button=name, limited=True, limit=1), p.open_pointer)
            until(lambda: not self.engine.stats().active)
            self.assertEqual(self.events[-2:], [(code,1),(code,0)])
        p.enable_keys(Settings())
        until(lambda: len(p.descriptions) == 2)
        self.assertEqual(p.descriptions, {"toggle":"F6", "emergency":"F8"})
        for signal, key in [("Activated","toggle"),("Activated","toggle"),("Deactivated","toggle"),
                            ("Activated","toggle"),("Activated","emergency")]:
            self.bus.emit_signal(None, ROOT, KEYS, signal, V("(osta{sv})", (p.keys_session,key,1,{})))
        until(lambda: len(self.actions) >= 3)
        self.assertEqual(self.actions, ["toggle","toggle","emergency"])
        self.engine.start(Settings(interval=3_600_000), p.open_pointer)
        until(lambda: self.engine.stats().total == 4)
        self.bus.emit_signal(None, p.pointer_session, PREFIX + "Session", "Closed", V("(a{sv})", ({},)))
        until(lambda: not self.engine.stats().active and not p.access)

    def test_cancelled_permission_can_retry(self):
        self.deny = True
        self.client.enable_pointer()
        until(lambda: any("declined" in msg for msg in self.messages))
        self.assertFalse(self.client.access)
        self.assertFalse(self.client.busy)
        until(lambda: bool(self.closed_sessions))
        self.deny = False
        self.client.enable_pointer()
        until(lambda: self.client.access)

    def test_revocation_while_consent_is_pending(self):
        self.defer_start = True
        self.client.enable_pointer()
        until(lambda: self.delayed is not None)
        self.bus.emit_signal(None, self.client.pointer_session, PREFIX + "Session", "Closed", V("(a{sv})", ({},)))
        until(lambda: not self.client.busy)
        self.bus.emit_signal(*self.delayed)
        pump(.04)
        self.assertFalse(self.client.access)
        self.assertFalse(self.client.pending)
        self.assertIsNone(self.client.pointer_session)

    def test_removing_emergency_binding_stops_run(self):
        p = self.client
        p.enable_pointer()
        until(lambda: p.access)
        p.enable_keys(Settings())
        until(lambda: "emergency" in p.descriptions)
        self.engine.start(Settings(interval=1), p.open_pointer)
        until(lambda: self.engine.stats().total >= 10)
        remaining = [("toggle", {"trigger_description": V("s", "F6")})]
        self.bus.emit_signal(None, ROOT, KEYS, "ShortcutsChanged",
                             V("(oa(sa{sv}))", (p.keys_session, remaining)))
        until(lambda: not self.engine.stats().active)
        n = len(self.events)
        pump(.05)
        self.assertEqual(len(self.events), n)
        self.assertEqual(self.events[-1], (0x110, 0))

    def test_keyboard_permission_and_horizontal_scroll(self):
        from clickflow.model import Action
        self.client.available = self.device_types = 3
        self.client.enable_pointer(keyboard=True)
        until(lambda: self.client.access)
        self.engine.play([Action("text", text="a"), Action("scroll", steps=-1, horizontal=True)],
                         {}, self.client.open_pointer)
        until(lambda: not self.engine.stats().active)
        self.assertFalse(self.engine.stats().error)
        self.assertEqual(self.events, [(97,1),(97,0),(1,-1)])
        self.engine.play([Action("click"), Action("move", x=1)], {}, self.client.open_pointer)
        until(lambda: not self.engine.stats().active)
        self.assertIn("screen stream", self.engine.stats().error)
        self.assertEqual(len(self.events),3)

    def test_routine_requires_explicit_binding_and_assigned_id(self):
        p = self.client
        p.enable_keys(Settings(),{"run:Sample":"Ctrl+F10"})
        until(lambda:len(p.descriptions)==3)
        key = next(k for k in p.key_ids if k.startswith("routine_"))
        for trigger in ["unknown",key,key]:
            self.bus.emit_signal(None,ROOT,KEYS,"Activated",V("(osta{sv})",(p.keys_session,trigger,1,{})))
        pump(.05)
        self.assertEqual(self.actions,["run:Sample"])
