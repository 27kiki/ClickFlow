"""Configuration, precise conversions, and the interruptible click worker."""
import json
import os
import re
import tempfile
import threading
import time
from collections import deque
from dataclasses import asdict, dataclass, fields, replace
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
from pathlib import Path

MAX_MS = 3_600_000
MAX_COUNT = 2_147_483_647
BUTTONS = {"Left": 1, "Middle": 2, "Right": 3}


def interval_parts(ms):
    seconds, millis = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return hours, minutes, seconds, millis


def from_parts(values):
    units = []
    for value, upper in zip(values, (1, 59, 59, 999), strict=True):
        value = str(value).strip()
        if not re.fullmatch(r"[0-9]{1,4}", value) or int(value) > upper:
            raise ValueError("Use 0–1 hours, 0–59 minutes and seconds, and 0–999 milliseconds.")
        units.append(int(value))
    h, m, s, ms = units
    total = ((h * 60 + m) * 60 + s) * 1000 + ms
    if not 1 <= total <= MAX_MS:
        raise ValueError("Choose an interval between 1 millisecond and 1 hour.")
    return total


def cps_text(ms):
    rate = (Decimal(1000) / ms).quantize(Decimal("0.00000000000001"), rounding=ROUND_CEILING)
    return format(rate, "f").rstrip("0").rstrip(".")


def from_cps(value):
    value = str(value).strip()
    if len(value) > 32 or not re.fullmatch(r"(?:[0-9]+(?:[.][0-9]*)?|[.][0-9]+)", value):
        raise ValueError("Enter a positive number of clicks per second.")
    rate = Decimal(value)
    if rate * MAX_MS < 1000 or rate > 1000:
        raise ValueError("Choose a rate from 1 click per hour up to 1,000 clicks/s.")
    return int((Decimal(1000) / rate).to_integral_value(rounding=ROUND_HALF_UP))


def click_count(value):
    if not re.fullmatch(r"[0-9]{1,10}", str(value)) or not 1 <= int(value) <= MAX_COUNT:
        raise ValueError("Choose a click count between 1 and 2,147,483,647.")
    return int(value)


@dataclass
class Settings:
    button: str = "Left"
    interval: int = 100
    input_mode: str = "Interval"
    limited: bool = False
    limit: int = 100
    toggle: str = "F6"
    emergency: str = "F8"
    theme: str = "System"
    tray: bool = False

    def validate(self):
        if (self.button not in BUTTONS or self.theme not in ("System", "Light", "Dark")
                or self.input_mode not in ("Interval", "CPS")):
            raise ValueError("Unknown setting.")
        if type(self.interval) is not int or not 1 <= self.interval <= MAX_MS:
            raise ValueError("Invalid interval.")
        if type(self.limit) is not int or type(self.limited) is not bool or type(self.tray) is not bool:
            raise ValueError("Invalid count or switch setting.")
        click_count(self.limit)
        if any(not isinstance(s, str) or not 1 <= len(s) <= 120 for s in (self.toggle, self.emergency)):
            raise ValueError("Invalid shortcut.")
        if self.toggle == self.emergency:
            raise ValueError("Choose different shortcuts for toggle and emergency stop.")


class Store:
    def __init__(self, path=None):
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        self.path = path or base / "clickflow" / "settings.json"

    def load(self):
        try:
            with self.path.open("rb") as source:
                data = source.read(16_385)
            if len(data) > 16_384:
                raise ValueError("Settings file is too large.")
            raw = json.loads(data.decode("utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("Expected a settings object.")
            cfg = Settings(**{f.name: raw[f.name] for f in fields(Settings) if f.name in raw})
            cfg.validate()
            return cfg, ""
        except FileNotFoundError:
            return Settings(), ""
        except (OSError, ValueError, TypeError, RecursionError) as exc:
            return Settings(), f"Could not read settings. Using defaults. {exc}"

    def save(self, cfg):
        cfg.validate()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(dir=self.path.parent, prefix=".settings-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                json.dump(asdict(cfg), out, indent=2)
                out.write("\n")
                out.flush()
                os.fsync(out.fileno())
            os.replace(temp, self.path)
        finally:
            Path(temp).unlink(missing_ok=True)


@dataclass(frozen=True)
class Stats:
    active: bool
    total: int
    elapsed: float
    cps: float
    error: str


class Engine:
    """One worker per run. A completed pair is counted even if Stop arrived in flight."""
    def __init__(self):
        self.lock = threading.Lock()
        self.cancel = threading.Event()
        self.thread = None
        self.started = None
        self.accumulated = 0.0
        self.total = 0
        self.recent = deque()
        self.error = ""

    def start(self, cfg, open_pointer, finished=lambda: None):
        cfg = replace(cfg)
        cfg.validate()
        with self.lock:
            if self.thread and self.thread.is_alive():
                return False
            self.cancel.clear()
            self.recent.clear()
            self.error = ""
            self.started = time.monotonic()
            self.thread = threading.Thread(target=self._run, args=(cfg, open_pointer, finished),
                                           name="ClickFlow pointer")
            self.thread.start()
            return True

    def _run(self, cfg, open_pointer, finished):
        period = cfg.interval * 1_000_000
        sent = 0
        try:
            with open_pointer() as pointer:
                deadline = time.monotonic_ns()
                while not self.cancel.is_set():
                    pointer.click(BUTTONS[cfg.button])
                    now = time.monotonic()
                    with self.lock:
                        self.total += 1
                        self.recent.append(now)
                        self._prune(now)
                    sent += 1
                    if cfg.limited and sent >= cfg.limit:
                        break
                    deadline += period
                    now_ns = time.monotonic_ns()
                    if deadline < now_ns:
                        # Resume at capacity. Do not replay a backlog after a stall.
                        deadline = now_ns
                    self.cancel.wait((deadline - now_ns) / 1e9)
        except Exception as exc:
            with self.lock:
                self.error = f"Clicking stopped. {exc}"
        finally:
            with self.lock:
                self.accumulated += time.monotonic() - self.started
                self.started = None
                self.recent.clear()
            finished()

    def _prune(self, now):
        while self.recent and self.recent[0] <= now - 1:
            self.recent.popleft()

    def stop(self):
        self.cancel.set()

    def close(self):
        self.stop()
        if self.thread:
            self.thread.join()

    def reset(self):
        with self.lock:
            self.total = 0
            self.recent.clear()
            self.accumulated = 0
            if self.started is not None:
                self.started = time.monotonic()

    def stats(self):
        with self.lock:
            now = time.monotonic()
            self._prune(now)
            active = self.started is not None
            elapsed = self.accumulated + (now - self.started if active else 0)
            return Stats(active, self.total, elapsed, float(len(self.recent)), self.error)
