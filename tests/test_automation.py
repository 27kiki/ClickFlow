"""Integration with an independent receiver, never the login session."""

import os
import tempfile
import unittest

from Xlib import X, XK
from test_desktop import pump, until, Window, desktop_application
from xclient import Receiver
from clickflow.model import Action as A, example
from clickflow.forms import Parameters


class AutomationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = desktop_application()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.environ.__setitem__, "XDG_CONFIG_HOME", os.environ["XDG_CONFIG_HOME"])
        os.environ["XDG_CONFIG_HOME"] = tmp.name
        self.rx = Receiver()
        self.addCleanup(self.rx.close)
        self.w = Window(self.app)
        self.addCleanup(self.w.destroy)
        self.addCleanup(self.w.shutdown)
        pump(0.06)
        self.rx.focus()

    def received(self):
        d = self.rx.d
        d.sync()
        data = []
        while d.pending_events():
            e = d.next_event()
            if e.type in (X.KeyPress, X.KeyRelease):
                data.append((e.type, d.keycode_to_keysym(e.detail, 0)))
        return data

    def test_quick_text_and_privacy(self):
        w = self.w
        w.navigate("Keyboard")
        w.key_mode.set_active(1)
        w.keyboard_form.inputs["delay"].set(0)
        w.keyboard_form.inputs["interval"].set(10)
        w.keyboard_form.text.get_buffer().set_text("abc")
        self.assertTrue(w.start_btn.get_sensitive(), w.banner.get_text())
        w.start_run()
        until(lambda: not w.pending_finish)
        self.assertFalse(w.engine.stats().error)
        self.assertEqual(
            self.received(), [(edge, ord(k)) for k in "abc" for edge in (X.KeyPress, X.KeyRelease)]
        )
        self.assertEqual(w.engine.stats().keys, 3)
        w.save()
        self.assertNotIn("abc", w.history_path.read_text())
        self.assertNotIn("abc", w.store.path.read_text())

    def test_routine_shortcut_and_position(self):
        w = self.w
        w.new_routine(
            [
                A("move", x=27, y=30),
                A("click", points=[[31, 32], [50, 44]], interval=10, count=2),
                A("drag", duration=40, x=80, y=70, path="Arc"),
                A("scroll", steps=-2),
            ],
            "check",
            "work",
            "test",
            "F10",
        )
        w.save_routine()
        w.search.set_text("work")
        self.assertEqual(w.saved.get_active_id(), "check")
        self.rx.tap("F10")
        until(lambda: w.history)
        self.assertFalse(w.engine.stats().error)
        self.assertEqual(
            self.rx.events(),
            [(kind, b) for b in (1, 1, 1, 4, 4) for kind in (X.ButtonPress, X.ButtonRelease)],
        )
        p = self.rx.root.query_pointer()
        self.assertEqual((p.root_x, p.root_y), (80, 70))

    def test_hold_to_run(self):
        w = self.w
        w.trigger.set_active(1)
        w.hold.set(90)
        self.rx.key("F6", True)
        until(lambda: w.engine.stats().inputs >= 1)
        self.rx.key("F6", False)
        until(lambda: not w.pending_finish, 0.5)
        self.assertEqual(self.rx.events(), [(X.ButtonPress, 1), (X.ButtonRelease, 1)])

    def test_emergency_while_chord_held(self):
        w = self.w
        w.launch_steps([A("key", key="Ctrl+a", hold=60000)])
        until(lambda: w.engine.stats().keys == 2)
        self.rx.tap("F8")
        until(lambda: not w.pending_finish, 0.5)
        self.assertFalse(self.rx.root.query_pointer().mask & X.ControlMask)
        self.assertIn((X.KeyRelease, ord("a")), self.received())

    def test_focus_pad_and_pause(self):
        w = self.w
        w.navigate("Recorder")
        w.present_window()
        pump(0.25)
        w.record_action("Record")
        pump(0.05)
        self.assertTrue(w.pad.has_focus())
        self.rx.key("a", True)
        pump(0.025)
        self.rx.key("a", False)
        pump(0.05)
        self.assertEqual(w.recorder.steps[-1].kind, "key")
        self.assertGreater(w.recorder.steps[-1].hold, 10)
        self.rx.focus()
        until(lambda: w.recorder.paused)
        self.rx.tap("b")
        pump()
        w.record_action("Stop")
        w.convert_recording()
        self.assertEqual([a.key for a in w.editor.steps if a.kind == "key"], ["a"])
        self.assertEqual(w.section, "Routines")
        self.assertFalse(w.engine.stats().active)

    def test_profile_and_parameters(self):
        w = self.w
        for a in (
            example()
            + example()[0].children
            + [A("parallel"), A("scroll"), A("drag"), A("down"), A("call", target="test")]
        ):
            form = Parameters(a, ["test"])
            form.show_all()
            self.assertEqual(a, form.read())
            form.destroy()
        w.navigate("Settings")
        w.pname.set_text("my profile")
        w.theme_choice.set_active_id("Emerald")
        w.save_profile()
        w.theme_choice.set_active_id("Light")
        w.load_profile()
        self.assertEqual(w.cfg.theme, "Emerald")
        w.new_routine(example(), "Example")
        w.tree_model.swap(w.tree_model.get_iter("0:0"), w.tree_model.get_iter("0:1"))
        w.tree_changed()
        pump()
        self.assertEqual(w.editor.item((0, 0)).kind, "move")
        w.edit_step("undo")
        self.assertEqual(w.editor.steps, example())

    def test_bounds_checked_before_input(self):
        w = self.w
        w.launch_steps([A("click"), A("move", x=65000)])
        until(lambda: not w.pending_finish)
        self.assertIn("outside", w.notice)
        self.assertEqual(self.rx.events(), [])

    def test_conflict_for_stop_variant_refuses_run(self):
        root, d = self.rx.root, self.rx.d
        code = d.keysym_to_keycode(XK.string_to_keysym("F8"))
        root.grab_key(code, X.ControlMask, False, X.GrabModeAsync, X.GrabModeAsync)
        d.sync()
        with self.assertRaisesRegex(ValueError, "already in use"):
            self.w.launch_steps([A("key", key="Ctrl+a", hold=60000)])
        self.assertFalse(self.w.engine.stats().active)
        self.assertFalse(self.rx.can_grab("F8"))

    def test_record_pointer_and_replay_conversion(self):
        from Xlib.ext import xtest

        w = self.w
        w.navigate("Recorder")
        w.present_window()
        pump(0.25)
        w.record_action("Record")
        pump(0.05)
        x, y = w.pad.translate_coordinates(w, 24, 24)
        _, rx, ry = w.get_window().get_origin()
        self.rx.root.warp_pointer(rx + x, ry + y)
        self.rx.d.sync()
        pump(0.03)
        for button in (1, 4):
            for edge in (X.ButtonPress, X.ButtonRelease):
                xtest.fake_input(self.rx.d, edge, button)
                self.rx.d.sync()
                pump(0.03)
        w.record_action("Pause")
        self.assertTrue(w.recorder.paused)
        w.record_action("Stop")
        steps = w.recorder.convert()
        self.assertIn("move", [a.kind for a in steps])
        self.assertIn("click", [a.kind for a in steps])
        self.assertIn("scroll", [a.kind for a in steps])

    def test_loop_run_recording_exclusion_and_time_fields(self):
        w = self.w
        w.parts[0].set_text("48")
        self.assertEqual(w.cfg.interval, 172800100)
        w.parts[0].set_text("0")
        w.repeat.set_active(2)
        w.duration.set(260)
        w.start_run()
        self.assertTrue(w.pending_finish)
        w.navigate("Recorder")
        w.record_action("Record")
        self.assertFalse(w.recorder.active)
        until(lambda: not w.pending_finish)
        self.assertEqual(len(self.rx.events()), 6)
        self.assertTrue(0.25 <= w.engine.stats().runtime <= 0.5)
