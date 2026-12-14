"""Focus-scoped recording. No system hooks, log files or input polling."""

from time import monotonic_ns
from copy import deepcopy
from .model import Action, analyze


class Recorder:
    def __init__(self, clock=monotonic_ns):
        self.clock = clock
        self.discard()

    def discard(self):
        self.active = self.paused = False
        self.steps = []
        self.pending = {}
        self.last = None

    def begin(self):
        if self.active:
            raise ValueError("A recording is already open.")
        self.discard()
        self.active = True

    def push(self, kind, value):
        if not self.active or self.paused:
            return
        now = self.clock()
        gap = max(0, round((now - self.last) / 1e6)) if self.last is not None else 0
        if kind == "move":
            a = Action(kind, x=value[0], y=value[1])
        elif kind == "scroll":
            a = Action(kind, steps=value[0], horizontal=value[1])
        else:
            is_key = kind in ("down", "up")
            token = is_key, value
            if kind in ("down", "press"):
                if token in self.pending:
                    return
                self.pending[token] = len(self.steps)
            else:
                index = self.pending.pop(token, None)
                if index is None:
                    return
                if index == len(self.steps) - 1:
                    a = self.steps[index]
                    a.kind = "key" if is_key else "click"
                    a.hold = gap
                    self.last = now
                    return
            a = Action(kind, **({"key": value} if is_key else {"button": value}))
        a.delay = gap
        self.steps.append(a)
        self.last = now

    def pause(self):
        if self.active and not self.paused:
            for is_key, value in reversed(list(self.pending)):
                self.push("up" if is_key else "release", value)
            self.paused = True
            self.last = None

    def resume(self):
        if self.active:
            self.paused = False

    def stop(self):
        self.pause()
        self.active = self.paused = False

    def convert(self, first=1, last=None, speed=1, simplify=True):
        if not 0.01 <= speed <= 100:
            raise ValueError("Use a playback speed from 0.01× to 100×.")
        if first < 1 or (last is not None and not first <= last <= len(self.steps)):
            raise ValueError("Choose a valid range of steps.")
        result = []
        for step in deepcopy(self.steps[first - 1 : last]):
            if step.kind == "move" and simplify and result and result[-1].kind == "move":
                prev = result[-1]
                if (prev.x, prev.y) == (step.x, step.y) or prev.delay + step.delay < 12:
                    step.delay += result.pop().delay
            for key in ("delay", "hold", "duration", "interval"):
                value = getattr(step, key)
                if value:
                    setattr(step, key, max(1, round(value / speed)))
            result.append(step)
        if result:
            result[0].delay = 0
        analyze(result)
        return result
