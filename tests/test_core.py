import tempfile
import threading
import unittest
from dataclasses import replace
from pathlib import Path

from clickflow.core import (Engine, MAX_MS, Settings, Store, click_count, cps_text, from_cps,
                            from_parts, interval_parts)


class ConversionTests(unittest.TestCase):
    def test_parts_range(self):
        for ms in (1, 999, 1000, 60_000, MAX_MS - 1, MAX_MS):
            self.assertEqual(from_parts(interval_parts(ms)), ms)
            self.assertEqual(from_cps(cps_text(ms)), ms)

    def test_all_integer_interval_and_cps_roundtrips(self):
        for ms in range(1, 3_600_001):
            self.assertEqual(from_cps(cps_text(ms)), ms)
            self.assertEqual(from_parts(interval_parts(ms)), ms)
        self.assertEqual(from_cps("3"), 333)
        self.assertEqual(from_cps("16"), 63)
        self.assertEqual(cps_text(1), "1000")

    def test_invalid_inputs(self):
        for parts in [(0,0,0,0),(MAX_MS,0,0,1),(0,60,0,0),(0,0,60,0),(0,0,0,1000),(0,0,0,"x")]:
            with self.assertRaises(ValueError):
                from_parts(parts)
        for value in ("-1","0","1000.001","0.00000000000000001","","nan","inf","1e999999","2.3.4"):
            with self.assertRaises(ValueError):
                from_cps(value)
        for value in ("0", "-1", "1.1", str(2**63), ""):
            with self.assertRaises(ValueError):
                click_count(value)


class PersistenceTests(unittest.TestCase):
    def test_full_settings_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "nested" / "settings.json")
            cfg = Settings(button="Right", interval=1, limited=True, limit=42, theme="Dark",
                           tray=True, input_mode="CPS", toggle="Ctrl+F7", emergency="F9")
            store.save(cfg)
            self.assertEqual(store.load(), (cfg, ""))
            self.assertEqual(store.path.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(ValueError):
                store.save(replace(cfg, interval=0))
            self.assertEqual(store.load(), (cfg, ""))

    def test_invalid_and_partial_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "settings.json")
            self.assertEqual(store.load(), (Settings(), ""))
            for raw in ('{', '[]', '[' * 1200 + ']' * 1200, ' ' * 17000, '{"interval":false}', '{"button":[]}', '{"tray":1}'):
                store.path.write_text(raw)
                cfg, warning = store.load()
                self.assertEqual(cfg, Settings())
                self.assertTrue(warning)
            store.path.write_text('{"button":"Middle","future_option":true}')
            self.assertEqual(store.load(), (Settings(button="Middle"), ""))


class EngineTests(unittest.TestCase):
    def test_backend_failure_closes_and_reports(self):
        exited = threading.Event()
        class BrokenPointer:
            def __enter__(self):
                return self
            def __exit__(self, *_):
                exited.set()
            def click(self, button):
                raise OSError("pointer disconnected")
        worker = Engine()
        worker.start(Settings(), BrokenPointer)
        worker.thread.join(1)
        stats = worker.stats()
        self.assertTrue(exited.is_set())
        self.assertFalse(stats.active)
        self.assertIn("disconnected", stats.error)
        self.assertEqual(stats.total, 0)

    def test_stopping_during_an_inflight_pair(self):
        entered, finish = threading.Event(), threading.Event()
        class SlowPointer:
            def __enter__(self):
                return self
            def __exit__(self, *_):
                return False
            def click(self, button):
                entered.set()
                finish.wait(1)
        worker = Engine()
        worker.start(Settings(interval=1), SlowPointer)
        self.assertTrue(entered.wait(1))
        self.assertFalse(worker.start(Settings(), SlowPointer))
        worker.stop()
        finish.set()
        worker.close()
        self.assertEqual(worker.stats().total, 1)
        self.assertFalse(worker.thread.is_alive())
