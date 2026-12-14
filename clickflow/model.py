"""Portable, inert action documents. Validation always precedes playback."""

from dataclasses import dataclass, field
from decimal import Decimal
import re

BUTTONS = {"Left": 1, "Middle": 2, "Right": 3}
MAX_MS = 2**63 - 1
MAX_COUNT = MAX_MS
UNITS = {"ms": 1, "sec": 1000, "min": 60000, "hr": 3600000, "days": 86400000}
KINDS = {
    "click": "Mouse click",
    "key": "Key or chord",
    "text": "Type text",
    "wait": "Wait",
    "move": "Move pointer",
    "drag": "Drag",
    "scroll": "Scroll",
    "down": "Key down",
    "up": "Key up",
    "press": "Button down",
    "release": "Button up",
    "loop": "Loop",
    "parallel": "Together",
    "call": "Run routine",
}
MODS = {"Ctrl": "Control_L", "Shift": "Shift_L", "Alt": "Alt_L", "Super": "Super_L"}
GROUPS = ("loop", "parallel")
PATHS = ("Linear", "Ease", "Arc")
COMMON = {"kind", "enabled", "delay"}
REPEAT = {"interval", "hold", "count", "duration"}
PARAMS = {
    "click": REPEAT | {"button", "points"},
    "key": REPEAT | {"key"},
    "text": {"text", "interval", "count", "duration"},
    "wait": {"duration"},
    "move": {"x", "y", "duration", "path"},
    "drag": {"button", "x", "y", "duration", "path"},
    "scroll": {"steps", "horizontal"},
    "down": {"key"},
    "up": {"key"},
    "press": {"button"},
    "release": {"button"},
    "loop": {"children", "count"},
    "parallel": {"children"},
    "call": {"target"},
}


def milliseconds(value, unit):
    if not re.fullmatch(r"[0-9]{1,19}(?:\.[0-9]{1,9})?", value.strip()):
        raise ValueError("Enter a nonnegative time, for example 0.5 seconds.")
    result = Decimal(value.strip()) * UNITS[unit]
    if result != int(result) or result > MAX_MS:
        raise ValueError(f"Use whole milliseconds up to {MAX_MS:,}.")
    return int(result)


def integer(value, name, minimum=0, maximum=MAX_MS):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"Choose {name} between {minimum} and {maximum}.")
    return value


def string(value, name, empty=False):
    if (
        not isinstance(value, str)
        or "\x00" in value
        or (not empty and not value.strip())
        or any(0xD800 <= ord(c) <= 0xDFFF for c in value)
    ):
        raise ValueError(f"Invalid {name}.")
    return value


def chord(value):
    keys = [MODS.get(k, k) for k in string(value, "key").split("+")]
    if (
        any(not re.fullmatch(r"[a-zA-Z0-9_]{1,80}", k) for k in keys)
        or len(keys) != len(set(keys))
        or len(keys) > 8
    ):
        raise ValueError("Use distinct key names, for example Ctrl+Shift+a or space.")
    return keys


def positions(points):
    if not isinstance(points, list):
        raise ValueError("Expected a list of positions.")
    for pair in points:
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError("Use x,y pairs.")
        for n in pair:
            integer(n, "a screen coordinate", 0, 2**31 - 1)
    return points


@dataclass
class Action:
    kind: str
    enabled: bool = True
    delay: int = 0
    interval: int = 100
    hold: int = 0
    count: int = 1  # zero means until stopped, or until duration expires
    duration: int = 0
    button: str = "Left"
    key: str = "space"
    text: str = ""
    x: int = 0
    y: int = 0
    path: str = "Linear"
    points: list = field(default_factory=list)
    steps: int = 1
    horizontal: bool = False
    target: str = ""
    children: list = field(default_factory=list)

    def data(self):
        result = {k: getattr(self, k) for k in sorted(COMMON | PARAMS[self.kind])}
        if self.kind in GROUPS:
            result["children"] = [c.data() for c in self.children]
        return result

    @classmethod
    def parse(cls, raw, depth=0):
        if depth > 48:
            raise ValueError("Reduce nesting to 48 levels.")
        if not isinstance(raw, dict) or not isinstance(raw.get("kind"), str) or raw["kind"] not in KINDS:
            raise ValueError("Unknown action type.")
        if raw.keys() - COMMON - PARAMS[raw["kind"]]:
            raise ValueError("Unexpected action parameters.")
        a = cls(**raw)
        if not isinstance(a.children, list):
            raise ValueError("Expected a list of steps.")
        a.children = [cls.parse(c, depth + 1) for c in a.children]
        a.check()
        return a

    def check(self):
        if self.kind not in KINDS or type(self.enabled) is not bool or type(self.horizontal) is not bool:
            raise ValueError("Invalid action or switch.")
        for name in ("interval", "hold", "count", "duration", "delay"):
            integer(getattr(self, name), name)
        if self.interval == 0:
            raise ValueError("Interval must be at least 1 ms.")
        if self.kind in ("click", "key", "text"):
            if self.duration and self.count:
                raise ValueError("Choose count or duration, not both.")
            if (self.count != 1 and self.hold > self.interval) or (
                self.duration and self.hold > self.duration
            ):
                raise ValueError("A repeated hold cannot exceed its interval or total time.")
        if self.kind == "wait" and not self.duration:
            raise ValueError("Wait must be at least 1 ms.")
        if not isinstance(self.button, str) or self.button not in BUTTONS or self.path not in PATHS:
            raise ValueError("Unknown mouse button or movement path.")
        positions(self.points)
        positions([[self.x, self.y]])
        if self.kind == "text":
            string(self.text, "text", True)
            if not self.text:
                raise ValueError("Enter some text.")
        if self.kind in ("down", "up", "key"):
            if len(chord(self.key)) != 1 and self.kind != "key":
                raise ValueError("Press or release one key at a time.")
        if not integer(self.steps, "scroll steps", -2147483647, 2147483647):
            raise ValueError("Scroll must be nonzero.")
        if self.kind == "call":
            string(self.target, "routine name")

    def summary(self):
        k = self.kind
        info = {
            "click": self.button,
            "key": self.key,
            "text": f"{len(self.text)} characters",
            "wait": f"{self.duration:,} ms",
            "down": self.key,
            "up": self.key,
            "press": self.button,
            "release": self.button,
            "call": self.target,
            "scroll": f"{self.steps:+d} {'horizontal' if self.horizontal else 'vertical'}",
            "move": f"{self.x}, {self.y}",
            "drag": f"{self.button} to {self.x}, {self.y}",
            "loop": f"× {self.count or '∞'}",
            "parallel": f"{len(self.children)} branches",
        }[k]
        if k in ("key", "click", "text"):
            info += f"  /  {self.duration:,} ms total" if self.duration else f"  × {self.count or '∞'}"
            if self.count != 1 or k == "text":
                info += f"  /  every {self.interval:,} ms"
            if self.hold:
                info += f"  /  hold {self.hold:,} ms"
            if self.points:
                info += f"  /  {len(self.points)} positions"
        if k in ("move", "drag"):
            info += f"  /  {self.path} {self.duration:,} ms"
        if self.delay:
            info += f"  /  after {self.delay:,} ms"
        return f"{KINDS[k]}    {info}"


def analyze(actions, library=None, inspect=None, *, standalone=False):
    """Validate references and balanced ownership. Return nominal length in ms or None."""
    library = library or {}
    cache = {}

    def series(seq, stack, depth):
        if depth > 48:
            raise ValueError("Reduce nesting to 48 levels.")
        total, used, held = 0, set(), set()
        for index, a in enumerate(seq, 1):
            try:
                a.check()
                if not a.enabled:
                    continue
                k = a.kind
                if inspect:
                    inspect(a)
                resources = set()
                length = 0
                if k == "call":
                    if a.target in stack:
                        raise ValueError(f"Recursive call to {a.target}.")
                    if a.target not in library:
                        raise ValueError(f"Missing routine {a.target}.")
                    if a.target not in cache:
                        cache[a.target] = series(library[a.target], stack + (a.target,), depth + 1)
                    length, resources = cache[a.target]
                elif k in GROUPS:
                    if not any(c.enabled for c in a.children):
                        raise ValueError("Add at least one enabled child step.")
                    if k == "loop":
                        length, resources = series(a.children, stack, depth + 1)
                        if length is not None:
                            length = length * a.count if a.count else None
                    else:
                        for branch in a.children:
                            if not branch.enabled:
                                continue
                            duration, keys = series([branch], stack, depth + 1)
                            if resources & keys or (
                                "text" in resources | keys
                                and any(key.startswith("key:") for key in resources | keys)
                            ):
                                raise ValueError("Parallel steps share a key, text input or pointer.")
                            resources |= keys
                            length = None if length is None or duration is None else max(length, duration)
                else:
                    if k in ("key", "down", "up"):
                        resources = {"key:" + key.lower() for key in chord(a.key)}
                    elif k == "text":
                        resources = {"text"}
                    elif k != "wait":
                        resources = {"pointer"}
                    if k in ("click", "key", "text"):
                        number = a.count * (len(a.text) if k == "text" else 1)
                        length = a.duration or ((number - 1) * a.interval + a.hold if number else None)
                    elif k in ("move", "drag", "wait"):
                        length = a.duration
                if k in ("up", "release", "press", "down"):
                    token = "button:" + a.button if k in ("press", "release") else next(iter(resources))
                    if k in ("up", "release"):
                        if token not in held and not standalone:
                            raise ValueError("Release needs a matching press in this block.")
                        held.discard(token)
                    elif token in held:
                        raise ValueError("Already held.")
                    else:
                        held.add(token)
                elif (
                    held & resources
                    or ("text" in resources and any(h.startswith("key:") for h in held))
                    or ("pointer" in resources and k != "move" and any(h.startswith("button:") for h in held))
                ):
                    raise ValueError("Release held inputs before reusing them.")
                used |= resources
                total = None if total is None or length is None else total + a.delay + length
            except ValueError as exc:
                raise ValueError(f"Step {index} — {exc}") from exc
        if held and not standalone:
            raise ValueError("Add a release for " + ", ".join(sorted(held)))
        return total, used

    if not any(a.enabled for a in actions):
        raise ValueError("Add an enabled step first.")
    return series(actions, (), 0)[0]


def example():
    return [
        Action(
            "loop",
            count=10,
            children=[
                Action("click", interval=2000, hold=100, duration=60000, count=0),
                Action("move", x=400, y=300, path="Ease", duration=500),
                Action("text", text="abc", count=5, interval=100),
                Action("wait", duration=5000),
                Action("key", key="space", hold=3000),
            ],
        )
    ]
