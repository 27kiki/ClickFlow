"""A separate receiving X client. Only run on the private display from run-tests."""
import os
from Xlib import X, XK, display, error
from Xlib.ext import xtest


class Receiver:
    def __init__(self):
        if not os.environ.get("CLICKFLOW_PRIVATE_XVFB") == os.environ.get("DISPLAY") or not os.environ.get("DISPLAY"):
            raise RuntimeError("Use tests/run-tests to create a private X server.")
        self.d = display.Display()
        self.root = self.d.screen().root
        self.win = self.root.create_window(4, 4, 110, 100, 0, X.CopyFromParent,
                       event_mask=X.ButtonPressMask | X.ButtonReleaseMask | X.KeyPressMask | X.KeyReleaseMask,
                       override_redirect=True)
        self.win.set_wm_name("ClickFlow input receiver")
        self.focus()

    def focus(self):
        self.win.map()
        self.win.configure(stack_mode=X.Above)
        self.win.set_input_focus(X.RevertToParent, X.CurrentTime)
        self.win.warp_pointer(30, 30)
        self.d.sync()

    def events(self):
        self.d.sync()
        out = []
        while self.d.pending_events():
            e = self.d.next_event()
            if e.type in (X.ButtonPress, X.ButtonRelease):
                out.append((e.type, e.detail))
        return out

    def key(self, name, down):
        code = self.d.keysym_to_keycode(XK.string_to_keysym(name))
        xtest.fake_input(self.d, X.KeyPress if down else X.KeyRelease, code)
        self.d.sync()

    def tap(self, name):
        self.key(name, True)
        self.key(name, False)

    def can_grab(self, name):
        code = self.d.keysym_to_keycode(XK.string_to_keysym(name))
        catcher = error.CatchError()
        self.root.grab_key(code, 0, False, X.GrabModeAsync, X.GrabModeAsync, onerror=catcher)
        self.d.sync()
        success = catcher.get_error() is None
        if success:
            self.root.ungrab_key(code, 0)
            self.d.sync()
        return success

    def close(self):
        self.win.destroy()
        self.d.close()
