"""Thread boundary, bounded telemetry and recovery for quick jobs and routines."""

from collections import deque
from copy import deepcopy
from dataclasses import dataclass
import threading
import time

from .model import analyze
from .scheduler import Scheduler


@dataclass(frozen=True)
class Stats:
    active: bool
    total: int
    elapsed: float
    cps: float
    error: str
    keys: int
    kps: int
    inputs: int
    current: str
    step: int
    steps: int
    iteration: int
    remaining: float | None
    mean: float
    jitter: float
    late: int
    runtime: float


class Engine:
    def __init__(self):
        self.lock = threading.Lock()
        self.cancel = threading.Event()
        self.thread = self.started = self.length = None
        self.error = self.current = ""
        self.step = self.steps = self.iteration = self.runtime = 0
        self.recent = deque(maxlen=101)
        self.reset()

    def start(self, cfg, open_pointer, finished=lambda: None):
        cfg.validate()
        return self.play([cfg.mouse()], {}, open_pointer, finished)

    def play(self, actions, library, opener, finished=lambda: None, *, standalone=False):
        # Do not deep-copy the entire library for every quick click.
        needed = {}

        def include(a):
            if a.kind == "call" and a.target in library:
                needed[a.target] = library[a.target]

        length = analyze(actions, library, include, standalone=standalone)
        actions, library = deepcopy((actions, needed))
        with self.lock:
            if self.thread and self.thread.is_alive():
                return False
            self.cancel.clear()
            self.recent.clear()
            self.recent_keys = self.recent_clicks = 0
            self.error = ""
            self.current = "Preparing"
            self.length, self.steps = length, len(actions)
            self.step = self.iteration = self.samples = self.gaps = self.errors = self.late = 0
            self.started = self.run_start = time.monotonic()
            self.thread = threading.Thread(
                target=self._run,
                args=(actions, library, opener, finished, standalone),
                name="ClickFlow pointer",
            )
            self.thread.start()
            return True

    def _run(self, actions, library, opener, finished, standalone):
        try:
            with opener() as backend:

                def check(a):
                    if self.cancel.is_set():
                        raise InterruptedError()
                    if hasattr(backend, "check"):
                        backend.check(a)

                analyze(actions, library, check, standalone=standalone)
                Scheduler(backend, self.cancel, self._progress, self._event).execute(actions, library)
        except Exception as exc:
            with self.lock:
                if not (self.cancel.is_set() and isinstance(exc, InterruptedError)):
                    self.error = f"Stopped. {exc}"
        finally:
            with self.lock:
                now = time.monotonic()
                self.accumulated += now - self.started
                self.runtime = now - self.run_start
                self.started = None
                self.recent.clear()
            finished()

    def _progress(self, a, index, iteration):
        with self.lock:
            self.current, self.step, self.iteration = a.kind, index, iteration

    def _event(self, kind, value):
        with self.lock:
            if kind == "timing":
                gap, expected = value
                self.gaps += gap
                self.errors += abs(gap - expected)
                self.samples += 1
                self.late += gap > expected * 1.1 + 100000
                return
            self.inputs += 2 if kind == "click" else 1
            click = kind == "click" or (kind == "button" and not value)
            key = kind == "key" and value
            if click or key:
                self.total += int(click)
                self.keys += int(key)
                now = time.monotonic()
                self._prune(now)
                tick = int(now * 100)
                if not self.recent or self.recent[-1][0] != tick:
                    self.recent.append([tick, 0, 0])
                self.recent[-1][1 if click else 2] += 1
                self.recent_clicks += int(click)
                self.recent_keys += int(key)

    def _prune(self, now):
        cutoff = int(now * 100) - 100
        while self.recent and self.recent[0][0] <= cutoff:
            _, clicks, keys = self.recent.popleft()
            self.recent_clicks -= clicks
            self.recent_keys -= keys
        if not self.recent:
            self.recent_keys = self.recent_clicks = 0

    def stop(self):
        self.cancel.set()

    def close(self):
        self.stop()
        if self.thread:
            self.thread.join()

    def reset(self):
        with self.lock:
            self.total = self.keys = self.inputs = self.recent_clicks = self.recent_keys = (
                self.accumulated
            ) = 0
            self.samples = self.gaps = self.errors = self.late = 0
            self.recent.clear()
            if self.started is not None:
                self.started = time.monotonic()

    def stats(self):
        with self.lock:
            now = time.monotonic()
            self._prune(now)
            active = self.started is not None
            elapsed = self.accumulated + (now - self.started if active else 0)
            runtime = now - self.run_start if active else self.runtime
            remaining = (
                None
                if self.length is None or self.length.bit_length() > 1023
                else max(0, self.length / 1000 - runtime)
            )
            divisor = max(1, self.samples) * 1e6
            return Stats(
                active,
                self.total,
                elapsed,
                self.recent_clicks,
                self.error,
                self.keys,
                self.recent_keys,
                self.inputs,
                self.current,
                self.step,
                self.steps,
                self.iteration,
                remaining,
                self.gaps / divisor,
                self.errors / divisor,
                self.late,
                runtime,
            )
