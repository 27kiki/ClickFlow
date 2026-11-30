"""Install and remove the actual .deb in a disposable dpkg root and launch both builds."""
import os
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from gi.repository import Gio, GLib
from Xlib import X

from test_desktop import until, pump
from xclient import Receiver

ROOT = Path(__file__).resolve().parents[1]
APP = "app.clickflow.ClickFlow"


class ReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.base = Path(cls.temp.name)
        cls.dist = Path(os.environ.get("CLICKFLOW_RELEASE_DIR", cls.base / "dist")).resolve()
        if "CLICKFLOW_RELEASE_DIR" not in os.environ:
            subprocess.run([sys.executable, str(ROOT / "packaging/build.py"), str(cls.dist)], check=True)

    def setUp(self):
        self.rx = Receiver()
        self.addCleanup(self.rx.close)
        self.options = dict(os.environ, XDG_CONFIG_HOME=str(self.base / self._testMethodName),
                            GIO_USE_VFS="local", GTK_USE_PORTAL="0")
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

    def owner_pid(self):
        try:
            return self.bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                            "GetConnectionUnixProcessID", GLib.Variant("(s)", (APP,)), None,
                            Gio.DBusCallFlags.NONE, 1000, None).unpack()[0]
        except GLib.Error:
            return None

    def run_cmd(self, cmd):
        return subprocess.run(cmd, env=self.options, capture_output=True, text=True, check=True, timeout=10)

    def exercise(self, executable):
        until(self.owner_pid, 6)
        # Complete a command round trip before probing the installed hotkeys.
        # Probing with a competing grab during startup would create a real conflict.
        self.run_cmd([str(executable)])
        self.assertFalse(self.rx.can_grab("F6"))
        pid = self.owner_pid()
        def stop_owner():
            if self.owner_pid() == pid:
                os.kill(pid, signal.SIGTERM)
                until(lambda: self.owner_pid() is None, 4)
        self.addCleanup(stop_owner)
        self.rx.focus()
        pump(.12)
        self.assertEqual(self.rx.events(), [])
        self.rx.tap("F6")
        observations = []
        def receiver_active():
            observations.extend(self.rx.events())
            return len(observations) >= 4
        until(receiver_active)
        self.assertEqual(observations[:4], [(X.ButtonPress, 1), (X.ButtonRelease, 1)] * 2)
        self.run_cmd([str(executable), "--stop"])
        pump(.12)
        self.rx.events()
        pump(.15)
        self.assertEqual(self.rx.events(), [])
        self.assertEqual(self.owner_pid(), pid)
        self.run_cmd([str(executable)])
        self.assertEqual(self.owner_pid(), pid)
        self.rx.focus()
        self.run_cmd([str(executable), "--toggle"])
        observations.clear()
        until(receiver_active)
        stop_owner()
        self.assertTrue(self.rx.can_grab("F6"))
        self.assertTrue(self.rx.can_grab("F8"))
        self.assertFalse(self.rx.root.query_pointer().mask & (X.Button1Mask | X.Button2Mask | X.Button3Mask))

    def test_debian_install_menu_launch_and_removal(self):
        root = self.base / "install-root"
        admin = root / "var/lib/dpkg"
        admin.mkdir(parents=True)
        # Copy Mint's installed-package records to resolve dependencies in the isolated DB.
        installed = Path("/var/lib/dpkg/status").read_text().split("\n\n")
        (admin / "status").write_text("\n\n".join(record for record in installed
                                                  if "Package: clickflow" not in record.splitlines()))
        self.options["FAKEROOTDONTTRYCHOWN"] = "1"
        dpkg = ["fakeroot", "dpkg", f"--root={root}", f"--log={root}/dpkg.log"]
        self.run_cmd([*dpkg, "--install", str(self.dist / "clickflow_1.0.0_all.deb")])
        program = root / "usr/bin/clickflow"
        desktop = root / "usr/share/applications" / (APP + ".desktop")
        self.run_cmd(["desktop-file-validate", str(desktop)])
        self.assertTrue((root / "usr/share/icons/hicolor/scalable/apps" / (APP + ".svg")).is_file())
        installed_status = self.run_cmd(["dpkg-query", f"--admindir={admin}", "-W",
                                         "-f", "${Status}", "clickflow"])
        self.assertEqual(installed_status.stdout, "install ok installed")
        self.assertEqual(self.run_cmd([str(program), "--version"]).stdout.strip(), "ClickFlow 1.0.0")
        self.options["PATH"] = str(program.parent) + ":" + self.options["PATH"]
        self.options["XDG_DATA_DIRS"] = str(root / "usr/share") + ":/usr/local/share:/usr/share"
        # The GUI inherits launcher output; use a file so capture_output doesn't wait for its exit.
        with (self.base / "launcher.log").open("w") as log:
            subprocess.run(["gtk-launch", APP], env=self.options, stdout=log, stderr=log, check=True, timeout=10)
            self.exercise(program)
        self.assertNotIn("Traceback", (self.base / "launcher.log").read_text())
        self.run_cmd([*dpkg, "--remove", "clickflow"])
        self.assertFalse(program.exists())
        self.assertFalse(desktop.exists())
        self.assertFalse((root / "usr/share/doc/clickflow").exists())
        self.assertFalse((root / "usr/share/icons/hicolor/scalable/apps" / (APP + ".svg")).exists())

    def test_single_file_launch_and_shutdown(self):
        program = self.dist / "ClickFlow.pyz"
        self.assertEqual(self.run_cmd([str(program), "--version"]).stdout.strip(), "ClickFlow 1.0.0")
        with (self.base / "portable.log").open("w") as log:
            proc = subprocess.Popen([str(program)], env=self.options, stdout=log, stderr=log)
            try:
                self.exercise(program)
                self.assertEqual(proc.wait(timeout=4), 0)
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=4)
        self.assertNotIn("Traceback", (self.base / "portable.log").read_text())
