import threading
import time
import unittest

from clickflow.engine import Engine
from clickflow.model import Action as A, MAX_MS, analyze, example, milliseconds
from clickflow.scheduler import Scheduler


class Device:
    def __init__(self):
        self.events = []
        self.ready = threading.Event()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def key(self, k, v):
        self.events.append((k, v))
        self.ready.set()

    button = key

    def click(self, b):
        self.key(b, True)
        self.key(b, False)

    def move(self, x, y):
        self.events.append(("move", (x, y)))

    def position(self):
        return 0, 0

    def character(self, c):
        return [c]


class Clock:
    ns = 0

    def wait(self, seconds):
        self.ns += round(seconds * 1e9)

    def is_set(self):
        return False


class EngineTests(unittest.TestCase):
    def simulate(self, actions, library=None):
        d, clock = Device(), Clock()
        changes = []
        analyze(actions, library)
        Scheduler(
            d, clock, lambda *args: None, lambda *args: changes.append(clock.ns), lambda: clock.ns
        ).execute(actions, library or {})
        return d.events, clock.ns // 1000000, changes

    def test_example_as_saved_and_reloaded(self):
        seq = [A.parse(a.data()) for a in example()]
        events, duration, times = self.simulate(seq)
        self.assertEqual(duration, 699000)
        self.assertEqual(analyze(seq), duration)
        self.assertEqual(events.count((1, True)), 300)
        self.assertEqual(events.count(("space", False)), 10)
        self.assertEqual(events.count(("move", (400, 300))), 10)
        self.assertEqual([k for k, v in events if v and k in list("abc")], list("abc" * 50))
        self.assertEqual(times[:2], [0, 100000000])

    def test_parallel_nested_and_call(self):
        block = A("parallel", children=[A("key", hold=200), A("click", delay=10, hold=30)])
        actions = [A("loop", count=2, children=[A("call", target="inner")])]
        events, duration, _ = self.simulate(actions, {"inner": [A("loop", count=3, children=[block])]})
        self.assertEqual(duration, 1200)
        self.assertEqual(events, [("space", True), (1, True), (1, False), ("space", False)] * 6)

    def test_validation(self):
        for seq in (
            [A("key", count=0, hold=201)],
            [A("up")],
            [A("press")],
            [A("move", x=-1)],
            [A("wait", duration=MAX_MS + 1)],
            [A("loop")],
            [A("parallel", children=[A("key", key="Ctrl+a"), A("key", key="a")])],
            [A("parallel", children=[A("click"), A("drag")])],
        ):
            with self.assertRaises(ValueError):
                analyze(seq)
        call = A("call", target="A")
        with self.assertRaisesRegex(ValueError, "Recursive"):
            analyze([call], {"A": [call]})
        self.assertEqual(milliseconds("1.5", "days"), 129600000)
        with self.assertRaises(ValueError):
            milliseconds("0.001", "ms")

    def test_stop_during_extreme_wait_and_forever(self):
        for seq in (
            [A("key", hold=MAX_MS)],
            [A("drag", duration=MAX_MS)],
            [A("loop", count=0, children=[A("click")])],
            [A("down"), A("wait", duration=MAX_MS), A("up")],
        ):
            e, d = Engine(), Device()
            e.play(seq, {}, lambda: d)
            self.assertTrue(d.ready.wait(1))
            now = time.monotonic()
            e.close()
            self.assertLess(time.monotonic() - now, 0.3)
            self.assertFalse(d.events[-1][1])
            self.assertFalse(e.stats().error)

    def test_partial_chord_failure(self):
        d, e = Device(), Engine()

        def fail(k, down):
            d.events.append((k, down))
            if k == "a" and down:
                raise RuntimeError("denied")

        d.key = fail
        e.play([A("key", key="Ctrl+a")], {}, lambda: d)
        e.thread.join(1)
        self.assertIn("denied", e.stats().error)
        self.assertEqual(d.events[-2:], [("a", False), ("Control_L", False)])

    def test_high_rate_and_drift(self):
        d, e = Device(), Engine()
        e.play([A("click", count=201, interval=1)], {}, lambda: d)
        e.thread.join(2)
        self.assertEqual(e.stats().total, 201)
        self.assertTrue(0.19 < e.stats().runtime < 1)
        self.assertLess(e.stats().mean, 5)
        self.assertGreaterEqual(e.stats().jitter, 0)

    def test_large_rate_buckets_and_reset(self):
        e = Engine()
        for _ in range(5000):
            e._event("key", True)
        self.assertEqual(e.stats().kps, 5000)
        self.assertLessEqual(len(e.recent), 101)
        e.reset()
        self.assertEqual(e.stats().kps, 0)
