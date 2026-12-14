from dataclasses import asdict
from pathlib import Path
import tempfile
import unittest

from clickflow.core import Settings, Store
from clickflow.editor import Editor
from clickflow.library import Library, Routine
from clickflow.model import Action, example
from clickflow.recorder import Recorder
from clickflow.storage import read, write, unpack, document
from clickflow.themes import Theme, PALETTES


class LibraryTests(unittest.TestCase):
    def test_migrate_and_recover(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            write(path, {"interval": 123, "toggle": "F7", "theme": "Dark"})
            store = Store(path)
            cfg, err = store.load()
            self.assertFalse(err)
            store.save(cfg)
            self.assertEqual(read(path.with_suffix(".previous.json"))["interval"], 123)
            self.assertEqual(store.load()[0].toggle, "F7")
            write(path, document("settings", {"interval": -1}))
            self.assertTrue(store.load()[1])
            with self.assertRaises(ValueError):
                store.save(cfg)
            self.assertEqual(read(path)["data"]["interval"], -1)

    def test_backup_profiles_import_and_bindings(self):
        cfg = Settings()
        r = Routine("Demo", example(), "Examples", "test", "Ctrl+F10")
        lib = Library().put(r, cfg)
        lib.profiles["Work"] = cfg
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "data.json"
            lib.save(p)
            self.assertEqual(Library.load(p, cfg), lib)
            lib.backup(p, cfg)
            cfg2, restored = Library.restore(p)
            self.assertEqual(cfg, cfg2)
            self.assertFalse(restored.shortcuts)
            self.assertEqual(restored.profiles, lib.profiles)
            write(p, document("routine", r.data()))
            r2 = Routine.parse(unpack(read(p), "routine"))
            self.assertFalse(Library().put(r2, cfg, imported=True).shortcuts)
            r2.shortcut = "F6"
            with self.assertRaisesRegex(ValueError, "Conflicting"):
                lib.put(r2, cfg)
            for raw in (
                [],
                {},
                dict(r.data(), steps=[{"kind": "shell"}]),
                dict(r.data(), steps=[{"kind": "wait", "duration": True}]),
            ):
                with self.assertRaises(ValueError):
                    Routine.parse(raw)

    def test_palette_validation(self):
        for theme in PALETTES.values():
            self.assertEqual(Theme.parse(asdict(theme)), theme)
        for override in (dict(accent="#ffffff"), dict(font='X"; }'), dict(size=0)):
            with self.assertRaises(ValueError):
                Theme.parse(dict(asdict(Theme()), **override))

    def test_nested_edits(self):
        e = Editor(example())
        e.change("duplicate", (0, 0))
        e.change("switch", (0, 1))
        e.change("move", (0, 1), 1)
        self.assertFalse(e.item((0, 2)).enabled)
        e.history(True)
        self.assertFalse(e.item((0, 1)).enabled)
        e.history(False)
        e.change("remove", (0, 2))
        self.assertEqual(e.steps, example())

    def test_record_pause_trim_speed_and_motion(self):
        now = 0
        rec = Recorder(lambda: now * 1000000)
        rec.push("down", "a")
        self.assertEqual(rec.steps, [])
        rec.begin()
        for now, k, v in [
            (0, "move", (1, 1)),
            (2, "move", (2, 1)),
            (12, "press", "Left"),
            (52, "release", "Left"),
            (62, "down", "a"),
            (162, "up", "a"),
            (202, "scroll", (-1, True)),
        ]:
            rec.push(k, v)
        rec.pause()
        rec.push("down", "b")
        rec.resume()
        now = 3000
        rec.push("down", "space")
        now += 10
        rec.stop()
        result = rec.convert(speed=2)
        self.assertEqual([a.kind for a in result], ["move", "click", "key", "scroll", "key"])
        self.assertEqual(result[1].hold, 20)
        self.assertEqual(result[-1].delay, 0)
        self.assertEqual(result[-1].hold, 5)
        self.assertEqual(rec.convert(3, 4)[1].hold, 100)
        rec.discard()
        self.assertFalse(rec.steps)
