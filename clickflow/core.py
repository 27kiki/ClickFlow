"""Versioned preferences and precise time conversions."""

import os
import re
from dataclasses import asdict, dataclass, fields, field
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP, localcontext
from pathlib import Path

from .model import BUTTONS, MAX_COUNT, MAX_MS, Action, integer, positions, chord
from .engine import Engine as Engine, Stats as Stats
from .themes import Theme, THEMES
from .storage import read, write, unpack, document


def interval_parts(ms):
    seconds, millis = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return hours, minutes, seconds, millis


def from_parts(values):
    units = []
    for value, upper in zip(values, (MAX_MS // 3600000, 59, 59, 999), strict=True):
        value = str(value).strip()
        if not re.fullmatch(r"[0-9]{1,19}", value) or int(value) > upper:
            raise ValueError("Use nonnegative hours, 0–59 minutes and seconds, and 0–999 milliseconds.")
        units.append(int(value))
    h, m, s, ms = units
    total = ((h * 60 + m) * 60 + s) * 1000 + ms
    if not 1 <= total <= MAX_MS:
        raise ValueError("Choose an interval from 1 ms to the signed 64-bit millisecond limit.")
    return total


def cps_text(ms):
    if ms <= 3600000:
        rate = (Decimal(1000) / ms).quantize(Decimal("1e-14"), rounding=ROUND_CEILING)
        return format(rate, "f").rstrip("0").rstrip(".")
    with localcontext() as ctx:
        ctx.prec = 48
        rate = (Decimal(1000) / ms).quantize(Decimal("1e-36"), rounding=ROUND_CEILING)
    return format(rate, "f").rstrip("0").rstrip(".")


def from_cps(value):
    value = str(value).strip()
    if len(value) > 48 or not re.fullmatch(r"(?:[0-9]+(?:[.][0-9]*)?|[.][0-9]+)", value):
        raise ValueError("Enter a positive number of clicks per second.")
    rate = Decimal(value)
    if rate * MAX_MS < 1000 or rate > 1000:
        raise ValueError("Choose a rate from a representable interval up to 1,000 clicks/s.")
    return int((Decimal(1000) / rate).to_integral_value(rounding=ROUND_HALF_UP))


def click_count(value):
    if not re.fullmatch(r"[0-9]{1,19}", str(value)) or not 1 <= int(value) <= MAX_COUNT:
        raise ValueError("Choose a click count between 1 and 9,223,372,036,854,775,807.")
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
    above: bool = False
    compact: bool = False
    sound: bool = False
    hold_mode: bool = False
    hold: int = 0
    delay: int = 0
    duration: int = 0
    points: list = field(default_factory=list)
    positioned: bool = False
    custom: dict = field(default_factory=lambda: asdict(Theme()))
    keyboard: dict = field(default_factory=lambda: Action("key", count=0, delay=1500).data())

    def mouse(self):
        return Action(
            "click",
            button=self.button,
            interval=self.interval,
            count=self.limit if self.limited else 0,
            hold=self.hold,
            duration=self.duration,
            delay=self.delay,
            points=self.points if self.positioned else [],
        )

    @classmethod
    def parse(cls, raw, legacy=False):
        names = {f.name for f in fields(cls)}
        if not isinstance(raw, dict) or (not legacy and raw.keys() - names):
            raise ValueError("Unknown settings format.")
        cfg = cls(**{k: v for k, v in raw.items() if k in names})
        cfg.validate()
        return cfg

    def validate(self):
        if (
            not isinstance(self.button, str)
            or self.button not in BUTTONS
            or self.theme not in THEMES
            or self.input_mode not in ("Interval", "CPS")
        ):
            raise ValueError("Unknown setting.")
        if type(self.interval) is not int or not 1 <= self.interval <= MAX_MS:
            raise ValueError("Invalid interval.")
        if type(self.limit) is not int or type(self.limited) is not bool or type(self.tray) is not bool:
            raise ValueError("Invalid count or switch setting.")
        click_count(self.limit)
        for flag in (self.above, self.compact, self.sound, self.hold_mode, self.positioned):
            if type(flag) is not bool:
                raise ValueError("Invalid switch.")
        for n in (self.hold, self.delay, self.duration):
            integer(n, "time")
        positions(self.points)
        if self.positioned and not self.points:
            raise ValueError("Select at least one saved position.")
        self.mouse().check()
        Theme.parse(self.custom)
        if Action.parse(self.keyboard).kind not in ("key", "text"):
            raise ValueError("Expected a keyboard action.")
        chord(self.toggle)
        chord(self.emergency)
        if any(not isinstance(s, str) or not 1 <= len(s) <= 120 for s in (self.toggle, self.emergency)):
            raise ValueError("Invalid shortcut.")
        if self.toggle == self.emergency:
            raise ValueError("Choose different shortcuts for toggle and emergency stop.")


class Store:
    def __init__(self, path=None):
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        self.path = path or base / "clickflow" / "settings.json"

    def load(self):
        self.blocked = False
        try:
            raw = read(self.path)
            if "clickflow" not in raw:
                if self.path.stat().st_size > 16384:
                    raise ValueError("Legacy settings file is too large.")
                return Settings.parse(raw, legacy=True), ""
            return Settings.parse(unpack(raw, "settings")), ""
        except FileNotFoundError:
            return Settings(), ""
        except (OSError, ValueError, TypeError, RecursionError) as exc:
            self.blocked = True
            return (
                Settings(),
                f"Could not read settings. Original retained. Restore a backup in Settings. {exc}",
            )

    def save(self, cfg):
        if getattr(self, "blocked", False):
            raise ValueError("Restore settings from a backup first.")
        cfg.validate()
        write(self.path, document("settings", asdict(cfg)), backup=True)
