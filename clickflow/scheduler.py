"""One monotonic clock per run. Generators yield absolute nanosecond deadlines."""

import heapq
import math
import time

from .model import BUTTONS, chord

MS = 1_000_000


class Stopped(Exception):
    pass


class Scheduler:
    def __init__(self, backend, cancel, progress, event, now=time.monotonic_ns):
        self.io, self.cancel = backend, cancel
        self.progress, self.event, self.now = progress, event, now
        self.held = {}
        self.iteration = 0

    def execute(self, actions, library):
        self.library = library
        try:
            for deadline in self.sequence(actions, self.now(), root=True):
                while True:
                    if self.cancel.is_set():
                        raise Stopped()
                    left = deadline - self.now()
                    if left <= 0:
                        break
                    if self.cancel.wait(min(left, 3600 * 10**9) / 1e9):
                        raise Stopped()
        except Stopped:
            pass
        finally:
            failures = []
            for token in reversed(list(self.held)):
                for attempt in range(2):
                    try:
                        self.edge(*token, False)
                        break
                    except Exception as exc:
                        if attempt:
                            failures.append(str(exc))
            if failures:
                raise RuntimeError("Could not release all held inputs. " + failures[0])

    def edge(self, kind, value, down):
        token = kind, value
        if down:
            if token in self.held:
                raise ValueError(f"{value} already held.")
            # Keep ownership even if sending partially succeeds before an exception.
            self.held[token] = True
        elif token not in self.held:
            raise ValueError("No matching synthetic press.")
        getattr(self.io, kind)(value, down)
        if not down:
            del self.held[token]
        self.event(kind, down)

    def sequence(self, actions, t, root=False):
        for i, a in enumerate(actions, 1):
            if not a.enabled:
                continue
            if root:
                self.index = i
            yield t
            self.progress(a, self.index, self.iteration)
            t += a.delay * MS
            yield t
            if a.kind == "loop":
                outer_iteration = self.iteration
                n = 0
                while not a.count or n < a.count:
                    n += 1
                    self.iteration = n
                    begin = t
                    t = yield from self.sequence(a.children, t)
                    if t == begin and (not a.count or n < a.count):
                        t = max(t + MS, self.now())
                        yield t
                self.iteration = outer_iteration
            elif a.kind == "parallel":
                # Interleave independent branches on one connection; no thread fan-out.
                queue = [(t, j, self.sequence([c], t)) for j, c in enumerate(a.children) if c.enabled]
                end = t
                while queue:
                    due, j, task = heapq.heappop(queue)
                    yield due
                    try:
                        heapq.heappush(queue, (next(task), j, task))
                    except StopIteration as done:
                        end = max(end, done.value)
                t = end
            elif a.kind == "call":
                t = yield from self.sequence(self.library[a.target], t)
            elif a.kind in ("click", "key", "text"):
                t = yield from self.repeat(a, t)
            elif a.kind == "wait":
                t += a.duration * MS
                yield t
            elif a.kind in ("move", "drag"):
                t = yield from self.move(a, t)
            elif a.kind == "scroll":
                for _ in range(abs(a.steps)):
                    yield t
                    self.io.scroll(1 if a.steps > 0 else -1, a.horizontal)
                    self.event("scroll", True)
            elif a.kind in ("press", "release"):
                self.edge("button", BUTTONS[a.button], a.kind == "press")
            else:
                self.edge("key", chord(a.key)[0], a.kind == "down")
            # Never accelerate subsequent steps to catch up with a slow device.
            if self.now() - t > MS:
                t = self.now()
        return t

    def repeat(self, a, t):
        n = 0
        period, hold = a.interval * MS, a.hold * MS
        until = t + a.duration * MS if a.duration else None
        number = a.count * (len(a.text) if a.kind == "text" else 1)
        keys = chord(a.key) if a.kind == "key" else []
        previous = None
        while not number or n < number:
            if until and t >= until:
                break
            yield t
            actual = self.now()
            if until and actual >= until:
                break
            if previous is not None:
                self.event("timing", (actual - previous, period))
            previous = actual
            if not self.iteration:
                self.progress(a, self.index, n + 1)
            if a.points:
                self.io.move(*a.points[n % len(a.points)])
                self.event("move", True)
            button = BUTTONS[a.button]
            if a.kind == "click" and not hold:
                self.io.click(button)
                self.event("click", True)
            else:
                if a.kind == "text":
                    keys = self.io.character(a.text[n % len(a.text)])
                tokens = [("button", button)] if a.kind == "click" else [("key", k) for k in keys]
                for token in tokens:
                    self.edge(*token, True)
                if hold:
                    release = self.now() + hold
                    yield min(until, release) if until else release
                for token in reversed(tokens):
                    self.edge(*token, False)
            n += 1
            if number and n >= number:
                return t + hold
            t = max(t + period, self.now())
        if until:
            yield until
        return until or t

    def move(self, a, start):
        drag = a.kind == "drag"
        if drag:
            self.edge("button", BUTTONS[a.button], True)
        end = start + a.duration * MS
        if a.duration:
            x, y = self.io.position()
            t = start
            last = (x, y)
            while t < end:
                t = min(end, max(t + 16 * MS, self.now()))
                yield t
                p = (t - start) / (end - start)
                u = p * p * (3 - 2 * p) if a.path == "Ease" else p
                bend = math.sin(p * math.pi) * 0.18 if a.path == "Arc" else 0
                point = round(x + (a.x - x) * u), round(y + (a.y - y) * u * (1 - bend))
                if point != last:
                    self.io.move(*point)
                    self.event("move", True)
                    last = point
        else:
            self.io.move(a.x, a.y)
            self.event("move", True)
        if drag:
            self.edge("button", BUTTONS[a.button], False)
        return end
